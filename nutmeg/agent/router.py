"""路由（类 Super-agent S2，2026-11-17）：读事件账 → 按规则起作业或推消息；业务日历到点也是事件。

一轮 `tick`：内核桥 → 定时器 → 新事件逐条过规则 → 派发（作业表唯一键保证同一件事只做一次）
→ 收作业结局 → 写心跳。常驻 `run` 每 30 秒一轮（launchd com.nutmeg.agent，KeepAlive）。
第一次跑游标落在当前最新，不重放历史事件。现有 cron 保留作兜底：路由动作与 cron 动作都幂等。

一张卡读不出、一条规则炸了、一个动作派不出去，都只记进本轮 errors，游标照走，不会卡死在一条
事件上。心跳的 errors 跨轮留最近三条、每条带时刻，12 小时后才淡出（一次失败不会下一轮就看不见）。
推送失败（通知账回 failed、或推送器抛错）记错、进 `agent/pending-pushes.json`，之后每轮补推，
推出去或过了 12 小时为止（通知账按键去重，补推不会重复发）。
`dry_run` 只读、什么都不写：不桥内核、不建库、不响定时器（到点的列成「[dry] timer …」
并照样过规则）、不起作业、不推、不补推、不前移游标、不写心跳、不拿锁。
"""
from __future__ import annotations

import fcntl
import json
import os
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.agent import bridge, calendar, events, jobs, outbound, rules
from nutmeg.agent.cards import Card, card_for
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.files import read_json

CONSUMER = "router"
HEARTBEAT = "heartbeat.json"
LOCK = "router.lock"
PENDING = "pending-pushes.json"
KEEP_ERRORS = 3
ERROR_TTL = timedelta(hours=12)
PUSH_RETRY_FOR = timedelta(hours=12)
PUSHED = frozenset({"sent", "deduplicated", "dry_run", outbound.SANDBOX})
_UNSET = object()


@dataclass
class TickReport:
    timers: int = 0
    events: int = 0
    started: list[str] = field(default_factory=list)
    notified: list[str] = field(default_factory=list)
    finished: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def push(action: rules.Action, data_dir) -> str:
    """推一条（经通知账：同一键只推一次，失败的下一次同键再试）。返回通知账的结局；
    数据根不是生产根 → 不发，回 "sandbox"（`outbound.is_production`）。"""
    return outbound.push(f"agent.{action.rule}", action.key, action.text, data_dir)


def _err(where: str, exc: BaseException) -> str:
    return f"{where}: {type(exc).__name__}: {exc}"[:200]


def _write_json(path: Path, body) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)                       # 原子替换：看门狗、运行页读不到半截


def _try_push(notifier, action: rules.Action, root: Path) -> str | None:
    """推一条；推出去 → None，否则返回失败原因。推送器返回 None 当作推出去了。"""
    try:
        status = notifier(action, root)
    except Exception as exc:  # noqa: BLE001 —— 推送器抛错与回 failed 一样：记错、留着补推
        return _err("push", exc)
    return None if status is None or status in PUSHED else f"push: {status}"


def _retry_pending(root: Path, now: datetime, notifier, report: TickReport) -> None:
    """补推上几轮没推出去的；推出去的、过了 PUSH_RETRY_FOR 的移出待推表。"""
    path = root / "agent" / PENDING
    pending = read_json(path, [])
    if not pending:
        return
    keep = []
    for row in pending:
        try:
            action = rules.Action(row["rule"], row["thread"], row["key"], text=row["text"])
            since = datetime.fromisoformat(row["since"])
        except (KeyError, TypeError, ValueError) as exc:    # 一行坏了不挡其余待推
            report.errors.append(f"待推表有一行读不出，已丢弃：{_err('pending', exc)}"[:200])
            continue
        if now - since > PUSH_RETRY_FOR:
            report.errors.append(f"{action.key}: 推送 {PUSH_RETRY_FOR} 没推出去，放弃"
                                 f"（最后一次：{row.get('error')}）"[:200])
            continue
        error = _try_push(notifier, action, root)
        if error is None:
            report.notified.append(action.key)
        else:
            report.errors.append(f"{action.key}: 补推没成（{error}）"[:200])
            keep.append({**row, "error": error})
    _write_json(path, keep)


def _hold_push(root: Path, now: datetime, action: rules.Action, error: str) -> None:
    path = root / "agent" / PENDING
    pending = [row for row in read_json(path, []) if row.get("key") != action.key]
    pending.append({"rule": action.rule, "thread": action.thread, "key": action.key,
                    "text": action.text, "since": now.isoformat(timespec="seconds"),
                    "error": error})
    _write_json(path, pending)


def _route(root: Path, rows: list[events.Event], *, now: datetime, busy: set[str],
           report: TickReport, dispatch: Callable[[rules.Action], None],
           refused: Callable[[events.Event, str], None] | None = None) -> None:
    """逐条事件：读卡（每条线程一轮读一次）→ 过规则 → 派发。哪一步炸了只记 errors。
    派发请求复核不过的，原因进本轮 errors，再交给 `refused`（真跑时记一条事件）。"""
    cards: dict[str, Card | None] = {}
    for e in rows:
        if e.thread not in cards:
            try:
                cards[e.thread] = card_for(root, e.thread, now=now)
            except Exception as exc:  # noqa: BLE001 —— 卡读不出当没有卡：规则什么都不做
                cards[e.thread] = None
                report.errors.append(_err(f"card {e.thread}", exc))
        try:
            ctx = rules.Context(str(root), now, frozenset(busy))
            actions = rules.evaluate(e, cards[e.thread], ctx)
            reason = rules.dispatch_refusal(e, cards[e.thread], ctx)
        except Exception as exc:  # noqa: BLE001 —— 一条规则炸了不挡其余事件
            report.errors.append(_err(f"{e.topic}#{e.sequence}", exc))
            continue
        if reason:
            report.errors.append(
                f"派发被拒：{e.payload.get('verb')} {e.thread}（{reason}）"[:200])
            if refused is not None:
                refused(e, reason)
        for action in actions:
            try:
                dispatch(action)
            except Exception as exc:  # noqa: BLE001 —— 一个动作派不出去不挡其余动作
                report.errors.append(_err(action.key, exc))


def _carried_errors(path: Path, now: datetime) -> list[dict]:
    """上一份心跳里还没过 ERROR_TTL 的错误（旧格式的纯字符串没有时刻，不带）。"""
    beat = read_json(path, {})
    out = []
    for row in (beat.get("errors") or []) if isinstance(beat, dict) else []:
        try:
            if isinstance(row, dict) and now - datetime.fromisoformat(row["at"]) <= ERROR_TTL:
                out.append(row)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _heartbeat(root: Path, now: datetime, report: TickReport) -> None:
    path = root / "agent" / HEARTBEAT
    at = now.isoformat(timespec="seconds")
    errors = _carried_errors(path, now) + [{"at": at, "error": e} for e in report.errors]
    _write_json(path, {"at": at, "pid": os.getpid(), "cursor": events.cursor(root, CONSUMER),
                       "running": [job.key for job in jobs.running(root)],
                       "errors": errors[-KEEP_ERRORS:]})


def _dry_tick(root: Path, *, now: datetime, limit: int) -> TickReport:
    """只读：游标没有就当在最新（不落库）；到点没响的定时器当成事件过规则、但不写。"""
    report = TickReport()
    start = 0
    if events.db_path(root).exists():
        current = events.cursor(root, CONSUMER)
        start = events.latest(root) if current is None else current
    rows = events.after(root, start, limit=limit)
    report.events = len(rows)
    timers = calendar.due(root, calendar.zucai_timers(root, now=now), now=now)
    report.timers = len(timers)
    report.started += [f"[dry] timer {t.kind} {t.thread}" for t in timers]
    rows += [events.Event(0, "dry-run", "agent.timer", t.thread, "calendar", calendar.payload(t))
             for t in timers]
    busy = {job.rule for job in jobs.running(root)}
    seen: set[str] = set()

    def dispatch(action: rules.Action) -> None:
        if action.key in seen or (not action.text and jobs.exists(root, action.key)):
            return                          # 真跑时作业表唯一键会挡掉的，这里也不列
        seen.add(action.key)
        if action.text:
            report.notified.append(f"[dry] push {action.rule} {action.key}")
        else:
            report.started.append(f"[dry] {action.rule} {action.key}")
            busy.add(action.rule)

    _route(root, rows, now=now, busy=busy, report=report, dispatch=dispatch)
    return report


def tick(data_dir, *, now: datetime, spawner=None, notifier=push, sync: bool = True,
         dry_run: bool = False, limit: int = 500) -> TickReport:
    """一轮。`spawner` / `notifier` 可注入（测试一律注入假的：绝不真起作业、绝不真推）。"""
    root = Path(data_dir).absolute()        # 作业在仓库根下跑：数据目录一律给绝对路径
    if dry_run:
        return _dry_tick(root, now=now, limit=limit)
    report = TickReport()
    if sync:
        try:
            bridge.sync(root)
        except Exception as exc:  # noqa: BLE001 —— 内核读不出不挡路由
            report.errors.append(_err("bridge", exc))
    start = events.cursor(root, CONSUMER)
    if start is None:                       # 第一次：从当前最新开始，不重放历史
        start = events.latest(root)
        events.advance(root, CONSUMER, start)
    try:
        report.timers = calendar.fire(root, calendar.zucai_timers(root, now=now), now=now)
    except Exception as exc:  # noqa: BLE001 —— 日历算不出不挡已有事件
        report.errors.append(_err("calendar", exc))
    try:
        _retry_pending(root, now, notifier, report)
    except Exception as exc:  # noqa: BLE001 —— 待推表坏了不挡路由
        report.errors.append(_err("pending", exc))
    rows = events.after(root, start, limit=limit)
    report.events = len(rows)
    busy = {job.rule for job in jobs.running(root)}
    stamp = now.isoformat(timespec="seconds")

    def dispatch(action: rules.Action) -> None:
        if action.text:
            error = _try_push(notifier, action, root)
            if error is None:
                report.notified.append(action.key)
            else:                           # 游标会走过触发它的事件：失败的留进待推表，下一轮补推
                report.errors.append(f"{action.key}: {error}"[:200])
                _hold_push(root, now, action, error)
            return
        job = jobs.start(root, rule=action.rule, thread=action.thread, key=action.key,
                         commands=[list(argv) for argv in action.commands], now=stamp,
                         spawner=spawner)
        if job is None:
            return                          # 同一件事已经做过（作业表唯一键）
        if job.status == "running":
            report.started.append(action.key)
            busy.add(action.rule)
        else:
            report.errors.append(
                f"{action.key}: 作业没起来（{job.status}，原因见 agent.job.failed）")

    def refused(e: events.Event, reason: str) -> None:
        # 前台已经回了「已转路由」：拒绝要在线程时间线上看得到（同一条请求只记一次）
        events.emit(root, "agent.dispatch.rejected", e.thread,
                    {"verb": e.payload.get("verb"), "key": e.payload.get("key"),
                     "origin": e.payload.get("origin"), "seq": e.sequence,
                     "reason": reason[:200]},
                    source="router", dedupe_key=f"dispatch-rejected:{e.sequence}")

    _route(root, rows, now=now, busy=busy, report=report, dispatch=dispatch, refused=refused)
    if rows:
        events.advance(root, CONSUMER, rows[-1].sequence)
    try:
        report.finished = [job.key for job in jobs.poll(root, now=stamp)]
    except Exception as exc:  # noqa: BLE001 —— 收不了结局也要写心跳
        report.errors.append(_err("poll", exc))
    _heartbeat(root, now, report)
    return report


def acquire_lock(data_dir):
    """单实例：`agent/router.lock` 上的排他 flock；拿不到 → None。进程一退出系统自动放锁。"""
    path = Path(data_dir) / "agent" / LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+", encoding="utf-8")     # 不用 "w"：抢锁失败不能清掉持锁者写的 PID
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    handle.seek(0)
    handle.truncate()
    handle.write(f"{os.getpid()}\n")
    handle.flush()
    return handle


def _on_sigterm(handler):
    try:
        return signal.signal(signal.SIGTERM, handler)
    except ValueError:                      # 不在主线程：装不了，只靠 Ctrl-C 与进程退出
        return _UNSET


def _restore_sigterm(previous) -> None:
    if previous is _UNSET or previous is None:
        return
    try:
        signal.signal(signal.SIGTERM, previous)
    except ValueError:
        pass


def _wait(seconds: int, stop: dict, sleep: Callable[[float], None]) -> None:
    """按秒睡：收到 SIGTERM 一秒内醒（launchd 停作业等不了一整轮）。"""
    for _ in range(max(1, int(seconds))):
        if stop["flag"]:
            return
        sleep(1)


def _dry_lines(now: datetime, report: TickReport) -> list[str]:
    jobs_n = sum(1 for line in report.started if not line.startswith("[dry] timer "))
    return [*report.started, *report.notified, *(f"[dry] 错 {e}" for e in report.errors),
            f"{now:%m-%d %H:%M} [dry] 新事件 {report.events} 条、"
            f"到点未响的定时器 {report.timers} 个：会起 {jobs_n} 个作业、"
            f"推 {len(report.notified)} 条"
            "（只读：没起作业、没推、没写账、游标没动）"]


def run(data_dir, *, interval: int = 30, once: bool = False, dry_run: bool = False,
        echo: Callable[[str], None] = print, sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], datetime] | None = None, spawner=None, notifier=push) -> int:
    """常驻：每 `interval` 秒一轮。单实例（锁被占 → 1）；一轮失败只打一行、下一轮照跑；
    SIGTERM → 0、Ctrl-C → 130，退出前总放锁。
    dry-run 不拿锁、什么都不写（与在跑的路由并存无妨）。"""
    lock = None
    if not dry_run:
        lock = acquire_lock(data_dir)
        if lock is None:
            echo("另一个路由在跑（agent/router.lock 被占），退出")
            return 1
    clock = clock or (lambda: datetime.now(BJ))
    stop = {"flag": False}
    previous = _on_sigterm(lambda *_: stop.update(flag=True))
    try:
        if not dry_run:
            echo(f"{clock():%m-%d %H:%M} 路由启动（pid {os.getpid()}，每 {interval} 秒一轮）")
        spoke = None                        # 安静时每小时报一次在线，日志不会「久未更新」
        while not stop["flag"]:
            now = clock()
            try:
                report = tick(data_dir, now=now, spawner=spawner, notifier=notifier,
                              dry_run=dry_run)
            except Exception as exc:  # noqa: BLE001 —— 一轮炸了下一轮再来；看门狗看心跳
                echo(f"⚠️路由这一轮失败：{type(exc).__name__}: {exc}"[:300])
            else:
                if dry_run:
                    for line in _dry_lines(now, report):
                        echo(line)
                elif report.started or report.notified or report.finished or report.errors:
                    echo(f"{now:%m-%d %H:%M} 起 {report.started} 推 {report.notified} "
                         f"完 {report.finished} 错 {report.errors}")
                    spoke = f"{now:%Y-%m-%d %H}"
                elif spoke != f"{now:%Y-%m-%d %H}":
                    echo(f"{now:%m-%d %H:%M} 路由在线（本轮新事件 {report.events} 条）")
                    spoke = f"{now:%Y-%m-%d %H}"
            if once:
                break
            _wait(interval, stop, sleep)
        return 0
    except KeyboardInterrupt:
        echo("路由收到中断（Ctrl-C），退出")
        return 130
    finally:
        _restore_sigterm(previous)
        if lock is not None:
            lock.close()
