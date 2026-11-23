"""`nutmeg retro encode`：复盘编码器——事实进记分牌，判断留给人（Jun 2026-09-30）。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import typer

import nutmeg.interfaces.cli as _cli

retro_app = typer.Typer(help="复盘编码：把实票结果与判断记分写进 scoreboard.json（只写事实）")
_cli.app.add_typer(retro_app, name="retro")
_DATE = typer.Option(None, "--date", help="竞彩板面日 YYYY-MM-DD")
_ISSUE = typer.Option(None, "--issue", help="足彩期号（需 official-results.json 已有开奖串）")
_PRIZE = typer.Option(None, "--prize-per-note", help="足彩官方单注奖金；缺则派奖留空")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")


def _ensure_issue_prizes(data_dir: Path, issue: str) -> None:
    """胜负彩的两档奖金取自官方奖金缓存，官方刚开奖时缓存里还没有这一期——26168 按
    official → encode 的顺序跑，任九结了、胜负彩票留在待结。已开奖而缓存里没有就先刷新一次；
    抓不到照旧记账，票留待结。"""
    from nutmeg.decision.files import read_json
    from nutmeg.gym import prizes

    zdir = Path(data_dir) / "zucai"
    if str(issue) not in (read_json(zdir / "official-results.json", {}) or {}):
        return
    if prizes.has_prizes(prizes.load_prizes(zdir).get(str(issue))):
        return
    try:
        prizes.build_prize_cache(zdir)
    except Exception as exc:  # noqa: BLE001 — 抓取失败不该拦住记账
        typer.echo(f"retro warn: 官方奖金缓存刷新失败（{exc}）；胜负彩票留待结", err=True)


@retro_app.command("encode")
def encode(
    date: str | None = _DATE,
    issue: str | None = _ISSUE,
    prize_per_note: float | None = _PRIZE,
    data_dir: Path = _DATA_DIR,
) -> None:
    from nutmeg.decision.retro_encoder import encode_jczq_day, encode_zucai_issue

    if not date and not issue:
        typer.echo("retro error: 给 --date 或 --issue", err=True)
        raise typer.Exit(code=1)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    out = {}
    if date:
        out["jczq"] = (encode_jczq_day(data_dir, date, now=now)
                       or {"date": date, "status": "no_results"})
    if issue:
        _ensure_issue_prizes(data_dir, issue)
        out["zucai"] = (encode_zucai_issue(data_dir, issue, prize_per_note=prize_per_note, now=now)
                        or {"issue": issue, "status": "no_official_draw"})
    typer.echo(json.dumps(out, ensure_ascii=False))


tally_app = typer.Typer(help="期计数账：每期每个计数项一条记录，累计现算（只计数不拦票）")
retro_app.add_typer(tally_app, name="tally")
_LEDGER = typer.Option(Path("experiments/issue-tallies.jsonl"), "--ledger")
_T_ISSUE = typer.Option(..., "--issue", help="足彩期号")
_ZUCAI_DIR = typer.Option(Path(".nutmeg-data/zucai"), "--zucai-dir")


@tally_app.command("auto")
def tally_auto(issue: str = _T_ISSUE, zucai_dir: Path = _ZUCAI_DIR,
               ledger: Path = _LEDGER) -> None:
    """机械重算并排形 9/9 与 B/b 档六条件分档，写进计数账（官方开奖后跑）。"""
    from nutmeg.decision import issue_tallies as it

    records = it.mechanical(zucai_dir, issue)
    if not records:
        typer.echo(f"{issue}：官方开奖串未出或缺机读包，没有可重算的计数")
        raise typer.Exit(code=1)
    it.upsert(ledger, *records)
    typer.echo(it.render(records, issue=issue))


@tally_app.command("add")
def tally_add(issue: str = _T_ISSUE,
              counter: str = typer.Option(..., "--counter", help="计数项键（retro tally keys）"),
              hits: int | None = typer.Option(None, "--hits"),
              total: int | None = typer.Option(None, "--total"),
              note: str = typer.Option("", "--note", help="这一期这一格的原话"),
              ledger: Path = _LEDGER) -> None:
    """记一条手工计数；同一期同一计数项重记即覆盖。"""
    from nutmeg.decision import issue_tallies as it

    try:
        rec = it.record(issue, counter, hits=hits, total=total, note=note,
                        source=f"{issue}-packet.md §5")
    except ValueError as exc:
        typer.echo(f"retro error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    it.upsert(ledger, rec)
    typer.echo(it.render(it.load(ledger), counter=counter))


@tally_app.command("show")
def tally_show(counter: str | None = typer.Option(None, "--counter"),
               issue: str | None = typer.Option(None, "--issue"),
               ledger: Path = _LEDGER) -> None:
    """累计一览；给 --counter 或 --issue 时展开逐期明细。"""
    from nutmeg.decision import issue_tallies as it

    typer.echo(it.render(it.load(ledger), counter=counter, issue=issue))


@tally_app.command("keys")
def tally_keys() -> None:
    """计数项词表。"""
    from nutmeg.decision.issue_tallies import COUNTERS

    for key, label in COUNTERS.items():
        typer.echo(f"{key}  {label}")

