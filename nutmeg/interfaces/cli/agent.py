"""`nutmeg agent …`：线程状态卡与事件账（类 Super-agent，2026-11-17 起）。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import nutmeg.interfaces.cli as _cli

typer = _cli.typer
agent_app = typer.Typer(help="线程状态卡与事件账：现在到哪了、缺什么、谁在等")
_cli.app.add_typer(agent_app, name="agent")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")
_THREAD = typer.Argument(..., help="zucai:<期> / jczq:<日> / inbox / ops / wallet:<月>")
_JSON = typer.Option(False, "--json")
_LIMIT = typer.Option(50, "--limit")
_ONCE = typer.Option(False, "--once", help="只跑一轮")
_INTERVAL = typer.Option(30, "--interval", min=1, help="两轮之间隔几秒")
_DRY_RUN = typer.Option(False, "--dry-run",
                        help="只打印会做什么：不起作业、不推、不写账、不前移游标、不拿锁")
_JOBS_LIMIT = typer.Option(30, "--limit")


def _now() -> datetime:
    from nutmeg.decision.bj_time import BJ

    return datetime.now(BJ)


def _sync(data_dir: Path) -> int:
    from nutmeg.agent.bridge import sync

    try:
        return sync(data_dir)
    except Exception as exc:  # noqa: BLE001 —— 内核读不出不挡读卡
        typer.echo(f"⚠️内核桥没跑成：{type(exc).__name__}: {exc}", err=True)
        return 0


@agent_app.command("card")
def card(thread: str = _THREAD, as_json: bool = _JSON, data_dir: Path = _DATA_DIR) -> None:
    """一条线程的状态卡。"""
    from nutmeg.agent.cards import _safe, card_for, render

    found = _safe(thread, thread, lambda: card_for(data_dir, thread, now=_now()))
    if found is None:
        typer.echo(f"{thread}：没有这条线程（期次文件不存在或线程键写错）")
        raise typer.Exit(1)
    typer.echo(json.dumps(found.to_dict(), ensure_ascii=False, indent=1) if as_json
               else render(found))


@agent_app.command("brief")
def brief(data_dir: Path = _DATA_DIR) -> None:
    """所有在跑的线程，一线程一卡。"""
    from nutmeg.agent.cards import brief as build
    from nutmeg.agent.cards import render

    typer.echo("\n\n".join(render(found) for found in build(data_dir, now=_now())))


@agent_app.command("timeline")
def timeline(thread: str = _THREAD, limit: int = _LIMIT, data_dir: Path = _DATA_DIR) -> None:
    """一条线程最近的事件（先把内核新动作桥过来）。"""
    from nutmeg.agent.events import thread_events

    _sync(data_dir)
    rows = thread_events(data_dir, thread, limit=limit)
    if not rows:
        typer.echo(f"{thread}：事件账里还没有这条线程的事件")
        return
    for e in rows:
        typer.echo(f"{e.occurred_at[5:16]} {e.topic} "
                   f"{json.dumps(e.payload, ensure_ascii=False)[:120]}")


@agent_app.command("sync")
def sync_cmd(data_dir: Path = _DATA_DIR) -> None:
    """把内核新提交的动作桥进事件账（第一次只记下内核最新序号）。"""
    typer.echo(f"内核桥：新转入 {_sync(data_dir)} 条事件")


@agent_app.command("run")
def run_cmd(once: bool = _ONCE, interval: int = _INTERVAL, dry_run: bool = _DRY_RUN,
            data_dir: Path = _DATA_DIR) -> None:
    """常驻路由（launchd com.nutmeg.agent）：事件与业务日历 → 白名单作业或推送；--once 跑一轮。"""
    from nutmeg.agent.router import run

    raise typer.Exit(run(data_dir, interval=interval, once=once, dry_run=dry_run,
                         echo=typer.echo))


@agent_app.command("jobs")
def jobs_cmd(limit: int = _JOBS_LIMIT, data_dir: Path = _DATA_DIR) -> None:
    """路由起过的作业（新的在前）。"""
    from nutmeg.agent.jobs import recent

    rows = recent(data_dir, limit=limit)
    if not rows:
        typer.echo("还没有作业")
        return
    for j in rows:
        typer.echo(f"#{j.job_id} {j.status:7} {j.started_at[5:16].replace('T', ' ')} {j.rule} "
                   f"{j.key}" + (f" exit={j.exit}" if j.exit is not None else ""))


_WATCH_DRY = typer.Option(False, "--dry-run", help="只列发现：不记账、不推")


@agent_app.command("watchdog")
def watchdog_cmd(dry_run: bool = _WATCH_DRY, data_dir: Path = _DATA_DIR) -> None:
    """看门狗一轮（launchd com.nutmeg.agent.watchdog 每 30 分钟）。

    查时限、路由心跳、连续失败、钱包对账，周一出待签清单。"""
    from nutmeg.agent.watchdog import run
    from nutmeg.decision.ops_status import launchctl_list

    rows = run(data_dir, now=_now(), launchctl_text=launchctl_list(), dry_run=dry_run)
    if not rows:
        typer.echo("看门狗：没有发现")
    for r in rows:
        mark = "dry" if dry_run else ("新" if r["new"] else "·")
        typer.echo(f"[{mark}] {r['kind']} {r['key']}"
                   + (f" 推送={r['pushed']}" if r["pushed"] else "")
                   + (f" ⚠️{r['error']}" if r.get("error") else "")
                   + f"\n    {r['text'][:160]}")
    if any(r.get("error") for r in rows):
        raise typer.Exit(1)                 # 让 ops-run 把这一轮记成失败段


_WEEKS = typer.Option(2, "--weeks", min=1, max=26, help="看最近几周（含本周）")


@agent_app.command("metrics")
def metrics_cmd(weeks: int = _WEEKS, as_json: bool = _JSON, data_dir: Path = _DATA_DIR) -> None:
    """门 B 周度量：心跳缺口、时限失守、重复副作用、日均推送（只读）。"""
    from nutmeg.agent.metrics import render, weekly

    rows = weekly(data_dir, now=_now(), weeks=weeks)
    typer.echo(json.dumps(rows, ensure_ascii=False, indent=1) if as_json else render(rows))


@agent_app.command("topics")
def topics() -> None:
    """事件目录。"""
    from nutmeg.agent.events import TOPICS

    for name, text in TOPICS.items():
        typer.echo(f"{name}\t{text}")


# ---- 慢路径（S4，默认关闭）----------------------------------------------------

CHANNELS = ("telegram", "claude", "codex", "web")
slow_app = typer.Typer(help="慢路径开关（默认关闭；开要 Jun 签过的、专为这份配置起草的提案）")
agent_app.add_typer(slow_app, name="slow")
_SAY_TEXT = typer.Option(..., "--text", help="Jun 的原话")
_SAY_CHANNEL = typer.Option(..., "--channel", help="telegram / claude / codex / web")
_SAY_OBJ = typer.Option("", "--obj", help="相关对象（可空）")
_VERB = typer.Argument(..., help="research-run / refresh / fact-check")
_DISPATCH_THREAD = typer.Argument(..., help="zucai:<五位期号>")
_DISPATCH_DRY = typer.Option(False, "--dry-run", help="只校验并打印，不写事件")
_SEQ = typer.Option(..., "--seq", help="事件序号")
_TRIAGE_DRY = typer.Option(False, "--dry-run", help="打印这一批的输入与 argv，不调模型、不落账")
_REPLIES_LIMIT = typer.Option(10, "--limit")
_SLOW_MODE = typer.Option("on", "--mode", help="on / rules")
_SLOW_CLASSES = typer.Option("human,news", "--classes", help="human,news,watchdog,dispatch 的子集")
_SLOW_SHADOW = typer.Option("watchdog", "--shadow", help="只记录不落地的分类（可空）")
_PROPOSAL = typer.Option(..., "--proposal", help="Jun 签过的「开慢路径」提案 id")


def _split(text: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in text.split(",") if x.strip())


@agent_app.command("say")
def say(text: str = _SAY_TEXT, channel: str = _SAY_CHANNEL, obj: str = _SAY_OBJ,
        data_dir: Path = _DATA_DIR) -> None:
    """把前台答不了的一句 Jun 的话记成 human.message（不调模型；这不是签字）。"""
    from nutmeg.agent import slow
    from nutmeg.agent.events import append

    if channel not in CHANNELS:
        typer.echo(f"channel 须为 {' / '.join(CHANNELS)}")
        raise typer.Exit(2)
    if not text.strip():
        typer.echo("text 不能为空")
        raise typer.Exit(2)
    e = append(data_dir, "human.message", "chat",
               {"text": text[:2000], "channel": channel, "who": f"jun@{channel}", "obj": obj},
               source=f"say:{channel}")
    note = ("分诊开着：约 1 分钟后看 nutmeg agent replies 或 /day"
            if slow.enabled(data_dir, "human") else "慢路径关闭：只记账，不会自动回复")
    typer.echo(f"#{e.sequence} 记下了。{note}")


@agent_app.command("dispatch")
def dispatch_cmd(verb: str = _VERB, thread: str = _DISPATCH_THREAD, dry_run: bool = _DISPATCH_DRY,
                 data_dir: Path = _DATA_DIR) -> None:
    """白名单派发：只写一条请求，由路由复核后起作业（开关没有 dispatch 分类时只能 --dry-run）。"""
    from nutmeg.agent.dispatch import DispatchError, request

    try:
        action = request(data_dir, verb, thread, origin="cli", now=_now(), dry_run=dry_run)
    except DispatchError as exc:
        typer.echo(f"不派：{exc}")
        raise typer.Exit(1) from None
    cmds = " && ".join(" ".join(c) for c in action.commands)
    typer.echo(("[dry] " if dry_run else "请求已记：") + f"{action.key}\n  {cmds}\n"
               "路由复核后才起作业；路由没在跑时不会开工（nutmeg agent jobs 看进度）")


@agent_app.command("triage")
def triage_cmd(seq: int = _SEQ, dry_run: bool = _TRIAGE_DRY, data_dir: Path = _DATA_DIR) -> None:
    """慢路径分诊一批事件（路由起；手动跑也要开关开着，关着一律拒跑，没有绕过开关的旗标）。"""
    from nutmeg.agent import triage
    from nutmeg.decision.ops_run import _AUTH_CLI_MARK

    now = _now()
    if dry_run:
        items, stdin, known = triage.preview(data_dir, seq, now=now)
        typer.echo(f"这一批：{[e.sequence for e in items]}  可派线程：{sorted(known)}")
        typer.echo("argv 尾：" + " ".join(repr(a) for a in triage.TRIAGE_ARGV[:-1]) + " <schema>")
        typer.echo(stdin)
        return
    try:
        report = triage.run(data_dir, seq, now=now)
    except (PermissionError, LookupError) as exc:
        typer.echo(str(exc))
        raise typer.Exit(1) from None
    for v in report.verdicts:
        typer.echo(" ".join(x for x in (f"#{v.seq}", v.kind, v.verb, v.reply, v.reason) if x))
    if report.failure == "auth":
        # ops-run 认这句话，沿用它已有的每日一条 ops.claude-auth 提醒，不另起推送
        typer.echo(f"{_AUTH_CLI_MARK}（慢路径分诊）：终端 claude setup-token 后跑 "
                   "nutmeg claude-auth-check", err=True)
        raise typer.Exit(1)


@agent_app.command("replies")
def replies(limit: int = _REPLIES_LIMIT, data_dir: Path = _DATA_DIR) -> None:
    """最近的分诊结局（只读）。"""
    from nutmeg.agent.events import recent

    rows = recent(data_dir, "triage.done", limit=limit)
    if not rows:
        typer.echo("还没有分诊回复")
        return
    for e in rows:
        p = e.payload
        typer.echo(f"{e.occurred_at[5:16]} #{p.get('seq')} {p.get('kind')} "
                   f"{p.get('reply') or p.get('reason') or ''} {p.get('note') or ''}"[:200])


@agent_app.command("budget")
def budget_cmd(data_dir: Path = _DATA_DIR) -> None:
    """慢路径今天的预算与闸门（只读）。"""
    from nutmeg.agent import budget

    now = _now()
    doc = budget.load(data_dir, now=now)
    gate = budget.gate(data_dir, now=now)
    typer.echo(f"{doc['date']} 已用 {doc['used']}/{doc['cap']} 次（每小时 ≤{doc['hourly_cap']}）"
               f" · ${float(doc['cost_usd']):.2f}/{float(doc['cost_cap_usd']):.2f}"
               "（标价估值，占 Jun 交互会话共用的订阅额度）")
    typer.echo("可调用" if gate.ok else f"不调用：{gate.label}")


@slow_app.command("status")
def slow_status(data_dir: Path = _DATA_DIR) -> None:
    """开关现状（只读）。"""
    from nutmeg.agent import slow

    s = slow.state(data_dir)
    label = {"off": "关闭", "rules": "只走规则", "on": "开启"}[s["mode"]]
    typer.echo(f"{label}｜分类 {','.join(s['classes']) or '无'}"
               f"｜影子 {','.join(s['shadow']) or '无'}｜提案 {s['proposal'] or '无'}"
               f"｜{s['changed_at'] or ''}")


@slow_app.command("propose")
def slow_propose(mode: str = _SLOW_MODE, classes: str = _SLOW_CLASSES, shadow: str = _SLOW_SHADOW,
                 data_dir: Path = _DATA_DIR) -> None:
    """起草「开慢路径」提案（只起草、到期不做；签字只在 /inbox 由 Jun 本人）。"""
    from nutmeg.agent import slow

    try:
        pid = slow.propose(data_dir, mode=mode, classes=_split(classes), shadow=_split(shadow),
                           now=_now())
    except ValueError as exc:
        typer.echo(str(exc))
        raise typer.Exit(1) from None
    typer.echo(f"已起草 {pid}（待签，到期不做）：Jun 在 /inbox 签后，用同样的 --mode/--classes/"
               "--shadow 跑 nutmeg agent slow enable --proposal " + pid)


@slow_app.command("enable")
def slow_enable(proposal: str = _PROPOSAL, mode: str = _SLOW_MODE, classes: str = _SLOW_CLASSES,
                shadow: str = _SLOW_SHADOW, data_dir: Path = _DATA_DIR) -> None:
    """开慢路径（只在 Jun 签过提案、并且当次要求时跑；配置须与提案逐字相同）。"""
    from nutmeg.agent import slow

    try:
        doc = slow.enable(data_dir, proposal=proposal, mode=mode, classes=_split(classes),
                          shadow=_split(shadow), now=_now())
    except (PermissionError, ValueError) as exc:
        typer.echo(str(exc))
        raise typer.Exit(1) from None
    typer.echo(f"已开：{doc['mode']}｜分类 {','.join(doc['classes'])}"
               f"｜影子 {','.join(doc['shadow']) or '无'}")


@slow_app.command("disable")
def slow_disable(data_dir: Path = _DATA_DIR) -> None:
    """关慢路径（随时可以，立即生效）。"""
    from nutmeg.agent import slow

    slow.disable(data_dir, now=_now())
    typer.echo("已关：下一轮路由起不再起分诊")


@slow_app.command("resume")
def slow_resume(data_dir: Path = _DATA_DIR) -> None:
    """手动解除登录失效 / 额度用尽的降级（重写凭据后）。"""
    from nutmeg.agent import budget

    previous = budget.resume(data_dir, now=_now())
    typer.echo(f"已解除：{previous['reason']}" if previous else "本来就没在降级")
