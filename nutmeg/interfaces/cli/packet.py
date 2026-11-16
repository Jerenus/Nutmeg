"""`nutmeg packet draft|drafts|promote|draft-stats`：分析包起草员（类 Super-agent S5.1）。

`draft` 是唯一可能进路由白名单的子命令（且只在开关不为 off 时、参数精确匹配）；
`promote` 只给人（或会话在 Jun 要求时）用，永不进白名单。开关 off 时 `draft` 一律不真调模型，
`--manual` 也不例外（只能 `--dry-run` 零成本预演）。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import nutmeg.interfaces.cli as _cli

typer = _cli.typer
packet_app = typer.Typer(help="分析包起草员：只写草稿目录；转正由人做")
_cli.app.add_typer(packet_app, name="packet")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")
_ISSUE = typer.Option(..., "--issue")
_MODE = typer.Option(None, "--mode", help="shadow|live，不高于设置")
_DRY_RUN = typer.Option(False, "--dry-run", help="不调模型、不写盘：只报最坏次数与标价")
_MANUAL = typer.Option(False, "--manual",
                       help="Jun 手动校准：最高 shadow、计入每期次数；开关 off 时同样拒调")
_CONFIRM_USD = typer.Option(None, "--confirm-usd",
                            help="--manual 真调用必填：当次肯花的上限（≥ 预演给出的 usd_cap）")
_REVEAL = typer.Option(False, "--reveal", help="停售前显示 shadow 草稿路径（盲测作废，记事件）")
_RUN = typer.Option(..., "--run")


def _now() -> datetime:
    from nutmeg.decision.bj_time import BJ

    return datetime.now(BJ)


@packet_app.command("draft")
def draft_cmd(issue: str = _ISSUE, mode: str | None = _MODE, dry_run: bool = _DRY_RUN,
              manual: bool = _MANUAL, confirm_usd: float | None = _CONFIRM_USD,
              data_dir: Path = _DATA_DIR) -> None:
    """起草一期分析包到 `zucai/drafts/<期>/<run>/`（永不写 live 包）。"""
    from nutmeg.agent.workers import packet_drafter as pd

    if mode is not None and mode not in pd.MODES[1:]:
        typer.echo("--mode 只许 shadow / live")
        raise typer.Exit(2)
    eff = pd.effective_mode(mode, manual=manual)
    if eff == "off" and not dry_run:
        typer.echo("未启用（NUTMEG_AGENT_PACKET_DRAFTER=off）：不真调模型，--manual 也一样；"
                   "开启由 Jun 本人改 .env。零成本预演用 --dry-run")
        raise typer.Exit(2)
    root, now = data_dir.resolve(), _now()
    run_mode = "shadow" if eff == "off" else eff
    if manual and not dry_run:
        # 手动真调用要当次写明花多少：先零成本预演拿最坏成本，再比 --confirm-usd。
        # 路由的 ARG_SCHEMA 不含 --manual / --confirm-usd，路由永远走不到这里。
        preview = pd.run(root, issue, now=now, mode=run_mode, dry_run=True, manual=True)
        cap = preview.get("usd_cap")
        if cap is None:
            typer.echo(json.dumps(preview, ensure_ascii=False))
            raise typer.Exit(0)
        if confirm_usd is None or confirm_usd + 1e-9 < cap:
            typer.echo(f"--manual 真调用最坏 ${cap}（list price，占订阅额度）：确认就加 "
                       f"--confirm-usd {cap}")
            raise typer.Exit(2)
    report = pd.run(root, issue, now=now, mode=run_mode, dry_run=dry_run, manual=manual)
    shown = {k: report.get(k) for k in ("status", "reason", "detail", "run_id", "mode",
                                        "input_hash", "calls_max", "usd_cap", "check_ok",
                                        "calls", "cost_usd", "failure")}
    typer.echo(json.dumps({k: v for k, v in shown.items() if v is not None}, ensure_ascii=False))
    if report.get("status") == "failed":
        raise typer.Exit(1)


@packet_app.command("drafts")
def drafts_cmd(issue: str = _ISSUE, reveal: bool = _REVEAL, data_dir: Path = _DATA_DIR) -> None:
    """列出草稿；shadow 草稿停售前只显示状态、不显示路径（`--reveal` 作废盲测并记事件）。"""
    from nutmeg.agent import events
    from nutmeg.agent.workers import packet_drafter as pd
    from nutmeg.decision.bj_time import parse_bj

    now = _now()
    for m in pd.runs(data_dir, issue):
        hidden = m.get("mode") == "shadow" and now < (parse_bj(m.get("deadline")) or now)
        if hidden and reveal:
            path = Path(m["dir"]) / "manifest.json"
            doc = json.loads(path.read_text("utf-8")) | {"revealed": now.isoformat()}
            path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
            events.emit(data_dir, "packet.draft.revealed", f"zucai:{issue}",
                        {"run_id": m["run_id"]}, source="packet-cli")
            hidden = False
        where = "（shadow 盲测中，停售后可见）" if hidden else m["dir"]
        typer.echo(f"{m['run_id']} {m.get('mode')} {m.get('status')} check="
                   f"{m.get('check_ok')} ${m.get('cost_usd')} {where}")


@packet_app.command("promote")
def promote_cmd(issue: str = _ISSUE, run: str = _RUN, data_dir: Path = _DATA_DIR) -> None:
    """把一份草稿转成 live 包（原子；live 已存在、输入已变、shadow 盲测期一律拒）。"""
    from nutmeg.agent.workers.packet_stats import PromoteRefused, promote

    try:
        out = promote(data_dir, issue, run, now=_now())
    except PromoteRefused as exc:
        typer.echo(f"拒绝：{exc}")
        raise typer.Exit(1) from exc
    typer.echo(f"已转正 {run}：{'、'.join(out['copied'])}。接着照 zucai-sop 做人工内容与页面验收")


@packet_app.command("draft-stats")
def draft_stats_cmd(issue: str = _ISSUE, data_dir: Path = _DATA_DIR) -> None:
    """停售后：草稿 vs live 包的盲测一致率与按赛果的人改对 / 人改错。"""
    from nutmeg.agent.workers.packet_stats import PromoteRefused, draft_stats

    try:
        out = draft_stats(data_dir, issue, now=_now())
    except PromoteRefused as exc:
        typer.echo(f"不能算：{exc}")
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(out, ensure_ascii=False))
