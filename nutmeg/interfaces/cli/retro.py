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
_PRIZE = typer.Option(None, "--prize-per-note",
                      help="任九官方单注奖金；不给就取官方奖金缓存，缓存也没有才留待结")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")
_JQC_ISSUE = typer.Option(None, "--jqc-issue", help="进球彩期号（官方 gameNo=94）")
_JQC_DRAW = typer.Option(None, "--jqc-draw", help="进球彩开奖串 8 格；不给就抓官方")
_JQC_DAY = typer.Option(None, "--jqc-day", help="进球彩停售日 YYYY-MM-DD；不给就抓官方")
_BQC_ISSUE = typer.Option(None, "--bqc-issue", help="半全场期号（官方 gameNo=98）")
_BQC_DRAW = typer.Option(None, "--bqc-draw",
                         help="半全场开奖串 12 格（每场先半场后全场）；不给就抓官方")
_BQC_DAY = typer.Option(None, "--bqc-day", help="半全场停售日 YYYY-MM-DD；不给就抓官方")


@retro_app.command("encode")
def encode(
    date: str | None = _DATE,
    issue: str | None = _ISSUE,
    prize_per_note: float | None = _PRIZE,
    data_dir: Path = _DATA_DIR,
    jqc_issue: str | None = _JQC_ISSUE,
    jqc_draw: str | None = _JQC_DRAW,
    jqc_day: str | None = _JQC_DAY,
    bqc_issue: str | None = _BQC_ISSUE,
    bqc_draw: str | None = _BQC_DRAW,
    bqc_day: str | None = _BQC_DAY,
) -> None:
    from nutmeg.decision.retro_encoder import (
        encode_bqc_from_official,
        encode_jczq_day,
        encode_jqc_from_official,
        encode_zucai_issue,
        ensure_issue_prizes,
    )

    if not date and not issue and not jqc_issue and not bqc_issue:
        typer.echo("retro error: 给 --date、--issue、--jqc-issue 或 --bqc-issue", err=True)
        raise typer.Exit(code=1)
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    out = {}
    if date:
        out["jczq"] = (encode_jczq_day(data_dir, date, now=now)
                       or {"date": date, "status": "no_results"})
    if issue:
        if warn := ensure_issue_prizes(data_dir, issue):
            typer.echo(f"retro warn: {warn}", err=True)
        out["zucai"] = (encode_zucai_issue(data_dir, issue, prize_per_note=prize_per_note, now=now)
                        or {"issue": issue, "status": "no_official_draw"})
    if jqc_issue:
        # --prize-per-note 同时给了 --issue 时是任九单注，不拿它当进球彩的一等奖
        out["jqc"] = encode_jqc_from_official(
            data_dir, jqc_issue, draw=jqc_draw, day=jqc_day,
            prize_per_note=None if issue or bqc_issue else prize_per_note, now=now)
    if bqc_issue:
        out["bqc"] = encode_bqc_from_official(
            data_dir, bqc_issue, draw=bqc_draw, day=bqc_day,
            prize_per_note=None if issue or jqc_issue else prize_per_note, now=now)
    typer.echo(json.dumps(out, ensure_ascii=False))


tally_app = typer.Typer(help="期计数账：每期每个计数项一条记录，累计现算（只计数不拦票）")
retro_app.add_typer(tally_app, name="tally")
_LEDGER = typer.Option(Path("experiments/issue-tallies.jsonl"), "--ledger")
_T_ISSUE = typer.Option(..., "--issue", help="足彩期号")
_ZUCAI_DIR = typer.Option(Path(".nutmeg-data/zucai"), "--zucai-dir")


@tally_app.command("auto")
def tally_auto(issue: str = _T_ISSUE, zucai_dir: Path = _ZUCAI_DIR,
               ledger: Path = _LEDGER,
               only: str | None = typer.Option(
                   None, "--only", help="只重算并替换这一族（键前缀，如 view.；回填用）")) -> None:
    """机械重算并排形 9/9、B/b 档条件分档、条件逐条与底部警告格、14 场看法稿（view.*）、
    翻车形状（upset_shape.*，26161 起），整期替换进计数账（官方开奖后跑）。丢光 C 档形
    2026-12-14 起不再记，历史行保留；手记过的 AUTO_KEYS 不覆盖。

    计数前先拿旁车与停售指纹比对（26190 起），对不上只提醒，不改数。"""
    from nutmeg.decision import issue_tallies as it
    from nutmeg.decision.packet_seal import check_lines

    records = it.mechanical(zucai_dir, issue)
    prefixes = (only,) if only else it.MECHANICAL_PREFIXES
    if only:
        if not (only.startswith(it.MECHANICAL_PREFIXES)
                or any(k.startswith(only) for k in it.AUTO_KEYS)):
            fams = "、".join(it.MECHANICAL_PREFIXES + ("upset_shape.",))
            typer.echo(f"retro error: --only 要是机械计数族的前缀（{fams}）", err=True)
            raise typer.Exit(code=1)
        records = [r for r in records if r["counter"].startswith(only)]
    if not records:
        typer.echo(f"{issue}：官方开奖串未出或缺机读包，没有可重算的计数")
        raise typer.Exit(code=1)
    typer.echo("\n".join(check_lines(zucai_dir, issue)))
    it.replace_mechanical(ledger, issue, records, prefixes=prefixes)
    typer.echo(it.render(records, issue=issue, gate_rows=it.load(ledger)))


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


@retro_app.command("loop")
def loop(data_dir: Path = _DATA_DIR,
         as_json: bool = typer.Option(False, "--json", help="输出结构化 JSON")) -> None:
    """迭代回路现在卡在哪（只读）：没记账或没计数的期、到读数门槛的计数项、已签未执行的提案、
    判了而出口没人处理的实验、按现速到期前到不了样本量的实验。"""
    from nutmeg.decision.iteration_loop import loop_status, render

    status = loop_status(data_dir)
    typer.echo(json.dumps(status, ensure_ascii=False, default=str) if as_json else render(status))
