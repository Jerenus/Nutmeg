"""看门狗（类 Super-agent S3，2026-11-17）：独立于路由的定时检查（launchd 每 30 分钟）。

只观察、记账、推送，不起作业（能重试的由路由规则 `retry_after_watchdog` 接 `watchdog.alert`）：
- 在售期次的时限：截止前 10 小时研究未齐（记账、可重试）、前 6 小时仍未齐（推）；
  前 6 小时核验未完（记账、可重试）、前 3 小时仍未完（推）；前 6 小时分析包未过 packet-check（推）；
- 路由心跳：com.nutmeg.agent 装载着、心跳超过 10 分钟没写（推）；
- 作业：同一作业当天 ≥2 段失败（推）；路由起的作业跑了 >2 小时（推）；
- 钱包：最近两次快照对不上（推）；
- 结账（2026-11-20）：已停售的期官方奖金在缓存里、记分牌没结——缓存最近一次刷新过了 1 小时
  （记账、可重试），开奖日次日 09:00 仍没结（推）；
- 周一 09:00 后：本周待签决定清单（推，一周一次）。
「前 30 分钟审过未登记」由现有截止播报（day.broadcast）推，这里不重复。
每条发现记一条 `watchdog.alert`（去重键＝发现键，同一件事只记一次）；推送每轮都交给通知账：
发出过的按键去重、失败的下一轮重试，条件不再成立就不再推。一项检查炸了只记一条
`check_failed`，不挡其余检查。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.agent import events
from nutmeg.agent.cards import active_issues, zucai_card
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

SLA = (("研究", "research_late", ((10, False), (6, True))),
       ("核验", "factcheck_late", ((6, False), (3, True))),
       ("分析包", "packet_late", ((6, True),)))
RETRYABLE = frozenset({"research_late", "factcheck_late"})
# 结账迟到：奖金缓存每天 09:45 / 15:45 刷新，路由接到奖金事件 30 秒内起结账、一两分钟跑完；
# 1 小时后还没结＝那一次没成（或路由没在跑）。只看停售 10 天内的期（更老的不追）。
SETTLE_GRACE = timedelta(hours=1)
SETTLE_PUSH_HOUR = 9
SETTLE_LOOKBACK = timedelta(days=10)
HEARTBEAT_STALE = timedelta(minutes=10)
JOB_STUCK = timedelta(hours=2)
FAIL_REPEAT = 2
DIGEST_WEEKDAY, DIGEST_HOUR = 0, 9
ROUTER_LABEL = "com.nutmeg.agent"


@dataclass(frozen=True)
class Finding:
    kind: str
    thread: str
    key: str
    text: str
    push: bool
    retry: bool = False


def issue_findings(data_dir, *, now: datetime) -> list[Finding]:
    out = []
    for issue in active_issues(data_dir, now=now):
        card = zucai_card(data_dir, issue, now=now)
        deadline = parse_bj(card.deadline) if card and card.deadline else None
        if card is None or deadline is None or deadline <= now:
            continue
        left = (deadline - now).total_seconds() / 3600
        state = {name: (ok, note) for name, ok, note in card.steps}
        for step, kind, tiers in SLA:
            ok, note = state.get(step, (True, ""))
            if ok:
                continue
            for i, (hours, push) in enumerate(tiers):
                if left <= hours:
                    out.append(Finding(
                        kind, card.thread, f"{kind}:{issue}:{hours}h",
                        f"{card.title} 离停售 {left:.1f} 小时，{step}还没就位：{note}"
                        + _draft_hint(data_dir, issue, kind),
                        push=push, retry=kind in RETRYABLE and i == 0))
    return out


def settle_findings(data_dir, *, now: datetime) -> list[Finding]:
    """结账迟到：已停售、官方奖金已出、记分牌没结（判据同状态卡的「结账」一步）。

    官方奖金缓存不记每期到的时刻，宽限从缓存最近一次刷新（`fetched_at`）起算——下午再刷一次
    会把第一档往后推，只会晚报不会早报；早报的坏处是提醒撞上路由自己那一次结账、被当成
    「同类在跑」吃掉。第二档按缓存行的开奖日算，但同样要过宽限：官方奖金常在开奖日次日
    09:45 才进缓存，那一刻次日 09:00 已过，不等就会在路由结账的同一分钟推给 Jun——所以推送
    要等两个宽限：头一次与看门狗触发的那次重试都有过机会、仍没结，才推。"""
    from nutmeg.agent.cards import zucai_settled
    from nutmeg.gym.prizes import CACHE, has_prizes, load_prizes

    zdir = Path(data_dir) / "zucai"
    fetched = parse_bj((read_json(zdir / CACHE, {}) or {}).get("fetched_at"))
    out = []
    for issue, row in sorted(load_prizes(zdir).items()):
        if not has_prizes(row):
            continue
        deadline = parse_bj((read_json(zdir / f"{issue}-issue.json", {}) or {})
                            .get("sale_deadline"))
        if deadline is None or not now - SETTLE_LOOKBACK <= deadline <= now:
            continue
        done, note = zucai_settled(data_dir, issue)
        if done:
            continue
        thread, prize = f"zucai:{issue}", row["renjiu"]["stake_amount"]
        if fetched is not None and now - fetched < SETTLE_GRACE:
            continue        # 奖金刚进缓存：路由自己那一次还算数，两档都先不报
        out.append(Finding("settle_late", thread, f"settle_late:{issue}:1h",
                           f"足彩 {issue} 官方奖金入库已过 1 小时，记分牌还没结账：{note}",
                           push=False, retry=True))
        drawn = parse_bj(row.get("draw_date")) or deadline
        retried = fetched is None or now - fetched >= 2 * SETTLE_GRACE   # 重试也有过机会了
        if retried and now >= (drawn + timedelta(days=1)).replace(
                hour=SETTLE_PUSH_HOUR, minute=0, second=0, microsecond=0):
            out.append(Finding(
                "settle_late", thread, f"settle_late:{issue}:next-day",
                f"足彩 {issue} 官方奖金已出（开奖日 {drawn:%m-%d}），到次日还没结账：{note}。"
                f"手工补：nutmeg zucai-official --issue {issue}，再 nutmeg retro encode "
                f"--issue {issue} --prize-per-note {prize}", push=True))
    return out


def _draft_hint(data_dir, issue: str, kind: str) -> str:
    """S5.1：`packet_late` 只在有 live 档草稿时多一句去哪看（草稿号与 check 已在状态卡的注里）；
    shadow 一律不提（盲测）。不新增推送种类，草稿失败只进状态卡。"""
    if kind != "packet_late":
        return ""
    from nutmeg.agent.workers.packet_drafter import live_ready

    if live_ready(data_dir, issue) is None:
        return ""
    return f"（看 nutmeg packet drafts --issue {issue}，转正 nutmeg packet promote）"


def router_findings(data_dir, *, now: datetime, launchctl_text: str) -> list[Finding]:
    from nutmeg.decision.ops_status import parse_launchctl

    if ROUTER_LABEL not in parse_launchctl(launchctl_text):
        return []
    beat = read_json(Path(data_dir) / "agent" / "heartbeat.json", None) or {}
    at = parse_bj(beat.get("at"))
    if at is not None and now - at <= HEARTBEAT_STALE:
        return []
    since = str(beat.get("at") or "从未")
    return [Finding("router_down", "ops", f"router_down:{since}",
                    f"智能体路由心跳断了（最后一次 {since[5:16] if at else since}）：装载着但超过 "
                    "10 分钟没写心跳，cron 兜底照跑；看 logs/agent.err.log", push=True)]


def job_findings(data_dir, *, now: datetime) -> list[Finding]:
    from nutmeg.agent import jobs
    from nutmeg.decision.ops_run import failed_segments

    day = now.date().isoformat()
    out = [Finding("job_failing", "ops", f"job_failing:{label}:{day}",
                   f"作业 {label} 今天已失败 {len(rows)} 段，最近一段：{rows[-1][:120]}", push=True)
           for label, rows in sorted(failed_segments(Path(data_dir), day=day).items())
           if len(rows) >= FAIL_REPEAT]
    # 一条线程上同时卡住的作业合成一条：多半是同一个原因（模型停摆、数据源挂了），
    # 逐个推只是把同一件事说三遍（2026-11-17 沙盒演练）。键取最早那个作业号——
    # 之后又有作业卡在同一条线程上，还是同一件事，不再推。
    stuck: dict[str, list[tuple[int, str, float]]] = {}
    for job in jobs.running(data_dir):
        started = parse_bj(job.started_at)
        if started is not None and now - started > JOB_STUCK:
            hours = (now - started).total_seconds() / 3600
            stuck.setdefault(job.thread, []).append((job.job_id, job.rule, hours))
    for thread, rows in sorted(stuck.items()):
        rows.sort()
        names = "、".join(f"#{job_id} {rule}" for job_id, rule, _ in rows)
        longest = max(hours for _, _, hours in rows)
        text = (f"路由作业 {names} 跑了 {longest:.1f} 小时还没完" if len(rows) == 1 else
                f"{thread} 有 {len(rows)} 个路由作业卡住（{names}），最久 {longest:.1f} 小时")
        out.append(Finding("job_stuck", thread, f"job_stuck:{rows[0][0]}", text, push=True))
    return out


def wallet_findings(data_dir, *, now: datetime) -> list[Finding]:
    from nutmeg.agent.wallet import stamp_label, status

    check = status(data_dir)["check"]
    if not check or check["ok"]:
        return []
    return [Finding("wallet_mismatch", f"wallet:{str(check['to'])[:7]}",
                    f"wallet_mismatch:{check['to']}",
                    f"钱包对不上：{stamp_label(check['to'])} 实报 ¥{check['balance']:,.2f}，应有 "
                    f"¥{check['expected']:,.2f}（差 {check['diff']:+,.2f}）。补登或派奖在途也会"
                    "这样；明细 nutmeg wallet status", push=True)]


def digest_findings(data_dir, *, now: datetime, dry_run: bool = False) -> list[Finding]:
    if now.weekday() != DIGEST_WEEKDAY or now.hour < DIGEST_HOUR:
        return []
    from nutmeg.decision.proposals import digest, inbox

    today = now.date().isoformat()
    text = digest(inbox(data_dir, settle_due=not dry_run), today=today)
    if not text:
        return []
    year, week, _ = now.isocalendar()
    return [Finding("digest", "inbox", f"digest:{year}-W{week:02d}", text, push=True)]


def check(data_dir, *, now: datetime, launchctl_text: str,
          dry_run: bool = False) -> list[Finding]:
    out: list[Finding] = []
    checks = (("issues", lambda: issue_findings(data_dir, now=now)),
              ("router", lambda: router_findings(data_dir, now=now,
                                                 launchctl_text=launchctl_text)),
              ("jobs", lambda: job_findings(data_dir, now=now)),
              ("wallet", lambda: wallet_findings(data_dir, now=now)),
              ("settle", lambda: settle_findings(data_dir, now=now)),
              ("digest", lambda: digest_findings(data_dir, now=now, dry_run=dry_run)))
    for name, run_check in checks:
        try:
            out += run_check()
        except Exception as exc:  # noqa: BLE001 —— 一项检查炸了不挡其余检查
            out.append(Finding("check_failed", "ops", f"check_failed:{name}:{now:%Y-%m-%d}",
                               f"看门狗的 {name} 检查读不出：{type(exc).__name__}: {exc}"[:200],
                               push=False))
    return out


def push(finding: Finding, data_dir) -> str:
    """数据根不是生产根 → 不发，回 "sandbox"（`outbound.is_production`）。"""
    from nutmeg.agent import outbound

    return outbound.push(f"watchdog.{finding.kind}", finding.key, finding.text, data_dir)


def run(data_dir, *, now: datetime, launchctl_text: str, notifier=push,
        dry_run: bool = False) -> list[dict]:
    """一轮：每条发现记一条事件（只记一次），要推的交给通知账。dry-run 只列，什么都不写。"""
    out = []
    for finding in check(data_dir, now=now, launchctl_text=launchctl_text, dry_run=dry_run):
        new = pushed = error = None
        if not dry_run:
            try:
                new = events.append(data_dir, "watchdog.alert", finding.thread,
                                    {"kind": finding.kind, "key": finding.key,
                                     "text": finding.text, "push": finding.push,
                                     "retry": finding.retry},
                                    source="watchdog", dedupe_key=f"watchdog:{finding.key}")
            except Exception as exc:  # noqa: BLE001 —— 一条记不进账不挡后面的发现与推送
                error = f"记账失败：{type(exc).__name__}: {exc}"[:200]
            if finding.push:
                try:
                    pushed = notifier(finding, data_dir)
                except Exception as exc:  # noqa: BLE001 —— 推不出去下一轮通知账会重试
                    pushed = f"failed: {type(exc).__name__}"
        out.append({"kind": finding.kind, "key": finding.key, "new": new is not None,
                    "pushed": pushed, "text": finding.text,
                    **({"error": error} if error else {})})
    return out
