"""`nutmeg rsi nominate freeze|run|status`：预筛批量提名（类 Super-agent S5.3）。

开启：Jun 本人在 .env 设 NUTMEG_AGENT_NOMINATE=true；目录冻结：Jun 本人
`freeze --by jun --proposal <他签过的族口径提案号>`（代码查提案账，不认空口的 --by）。
`run --dry-run` 不看开关、冻结前也能跑：只算开发段、不揭留出段、一个字不写。
路由只许 `run --week <本周> --data-dir <绝对路径>`；freeze 永不进白名单。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import typer

nominate_app = typer.Typer(help="预筛批量提名：每周一批，只进展示道候选清单")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")
_FD_ROOT = typer.Option(None, "--fd-root",
                        help="默认 <data-dir>/external/football-data"
                             "（跟着 --data-dir 走，沙盒不读生产）")


def _fd(fd_root: Path | None, data_dir: Path) -> Path:
    return fd_root or data_dir / "external" / "football-data"


def _now() -> datetime:
    from nutmeg.decision.bj_time import BJ

    return datetime.now(BJ)


@nominate_app.command("freeze")
def freeze_cmd(by: str = typer.Option(..., "--by"),
               proposal: str = typer.Option(..., "--proposal", help="Jun 签过的族口径提案号"),
               fd_root: Path | None = _FD_ROOT, data_dir: Path = _DATA_DIR) -> None:
    """冻结候选目录（Jun 本人）：记目录 sha 与 fd 数据指纹；指纹变了不许重冻。"""
    from nutmeg.decision import nominate as nm
    from nutmeg.decision.prescreen import fd_fingerprint

    try:
        doc = nm.freeze(data_dir, by=by, proposal=proposal,
                        fingerprint=fd_fingerprint(_fd(fd_root, data_dir)), now=_now())
    except nm.Refused as exc:
        typer.echo(f"拒绝：{exc}")
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(doc, ensure_ascii=False))


@nominate_app.command("run")
def run_cmd(week: str | None = typer.Option(None, "--week"),
            dry_run: bool = typer.Option(False, "--dry-run", help="只算开发段，不揭留出段、不写账"),
            by: str = typer.Option("", "--by", help="补跑非本周只许 jun"),
            propose: bool = typer.Option(True, "--propose/--no-propose"),
            fd_root: Path | None = _FD_ROOT, data_dir: Path = _DATA_DIR) -> None:
    """跑本周一批：先占位后跑、逐个查揭示预算、诱饵、批量族 BH；存活者起草待签提案。"""
    from nutmeg.config.settings import AppSettings
    from nutmeg.decision import nominate as nm
    from nutmeg.decision.prescreen import fd_cells, fd_fingerprint

    now = _now()
    if not AppSettings().agent_nominate and not dry_run:
        typer.echo("未启用（NUTMEG_AGENT_NOMINATE=false）")
        return
    current = nm.iso_week(now)
    week = week or current
    if week != current and by != "jun":
        typer.echo(f"只许本周 {current}；补跑别的周要 Jun 本人 --by jun")
        raise typer.Exit(2)
    fd_root = _fd(fd_root, data_dir)
    try:
        out = nm.run_batch(data_dir, week=week, cells=fd_cells(fd_root),
                           fingerprint=fd_fingerprint(fd_root), now=now, dry_run=dry_run)
    except nm.Refused as exc:
        typer.echo(f"拒绝：{exc}")
        raise typer.Exit(1) from exc
    if out.get("status") == "done" and propose:
        out["proposed"] = nm.propose_survivors(
            data_dir, json.loads((nm.root(data_dir) / "candidates.json").read_text("utf-8")),
            now=now)
    typer.echo(json.dumps(out, ensure_ascii=False))


@nominate_app.command("status")
def status_cmd(data_dir: Path = _DATA_DIR) -> None:
    """冻结状态、跑过的周、揭示预算、批量族存活者、诱饵校准（只读）。"""
    from nutmeg.decision import nominate as nm

    typer.echo(json.dumps(nm.status(data_dir), ensure_ascii=False, indent=1))
