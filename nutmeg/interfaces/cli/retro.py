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
_JQC_ISSUE = typer.Option(None, "--jqc-issue", help="进球彩期号（官方 gameNo=94）")
_JQC_DRAW = typer.Option(None, "--jqc-draw", help="进球彩开奖串 8 格；不给就抓官方")
_JQC_DAY = typer.Option(None, "--jqc-day", help="进球彩停售日 YYYY-MM-DD；不给就抓官方")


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
    jqc_issue: str | None = _JQC_ISSUE,
    jqc_draw: str | None = _JQC_DRAW,
    jqc_day: str | None = _JQC_DAY,
) -> None:
    from nutmeg.decision.retro_encoder import encode_jczq_day, encode_zucai_issue

    if not date and not issue and not jqc_issue:
        typer.echo("retro error: 给 --date、--issue 或 --jqc-issue", err=True)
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
    if jqc_issue:
        out["jqc"] = _encode_jqc(data_dir, jqc_issue, jqc_draw, jqc_day,
                                 None if issue else prize_per_note, now)
    typer.echo(json.dumps(out, ensure_ascii=False))


def _encode_jqc(data_dir: Path, issue: str, draw: str | None, day: str | None,
                prize: float | None, now: str) -> dict:
    """进球彩一期入账（P-08b2406b）：开奖串与停售日没给就抓官方 gameNo=94。"""
    from nutmeg.decision import zucai_official
    from nutmeg.decision.betslip import BetslipError, jqc_issue_no
    from nutmeg.decision.retro_encoder import encode_jqc_issue

    issue = jqc_issue_no(issue)                # `jqc-26242` 也收；官方接口只认裸期号
    if not (draw and day):
        official = zucai_official.fetch_jqc_official(issue)
        if official is None and not draw:
            return {"issue": issue, "status": "no_official_draw"}
        if official is None:
            return {"issue": issue, "status": "error: 官方取不到这一期，开奖串已给，"
                                              "还缺停售日：加 --jqc-day YYYY-MM-DD"}
        draw, day = draw or official["draw"], day or official["day"]
        prize = prize if prize is not None else official["prize_per_note"]
    try:
        return (encode_jqc_issue(data_dir, issue, draw=draw, day=day, prize_per_note=prize,
                                 now=now)
                or {"issue": issue, "status": "no_slips"})
    except BetslipError as exc:
        return {"issue": issue, "status": f"error: {exc}"}


tally_app = typer.Typer(help="期计数账：每期每个计数项一条记录，累计现算（只计数不拦票）")
retro_app.add_typer(tally_app, name="tally")
_LEDGER = typer.Option(Path("experiments/issue-tallies.jsonl"), "--ledger")
_T_ISSUE = typer.Option(..., "--issue", help="足彩期号")
_ZUCAI_DIR = typer.Option(Path(".nutmeg-data/zucai"), "--zucai-dir")


@tally_app.command("auto")
def tally_auto(issue: str = _T_ISSUE, zucai_dir: Path = _ZUCAI_DIR,
               ledger: Path = _LEDGER) -> None:
    """机械重算并排形 9/9、B/b 档条件分档、条件逐条与底部警告格，整期替换进计数账
    （官方开奖后跑）。"""
    from nutmeg.decision import issue_tallies as it

    records = it.mechanical(zucai_dir, issue)
    if not records:
        typer.echo(f"{issue}：官方开奖串未出或缺机读包，没有可重算的计数")
        raise typer.Exit(code=1)
    it.replace_mechanical(ledger, issue, records)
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

