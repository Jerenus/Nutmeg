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
                   + f"\n    {r['text'][:160]}")


@agent_app.command("topics")
def topics() -> None:
    """事件目录。"""
    from nutmeg.agent.events import TOPICS

    for name, text in TOPICS.items():
        typer.echo(f"{name}\t{text}")
