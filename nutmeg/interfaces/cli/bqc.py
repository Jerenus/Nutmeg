"""6 场半全场 CLI：在售期取数（`--save` 只写 `<data>/bqc/issues/`）与 BQ1 纸面跟踪
（出票 / 结账 / 一览，只写 `<data>/bqc/paper/`）。

登记走 `betslip register`，结算走 `retro encode --bqc-issue`。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import nutmeg.interfaces.cli as _cli

bqc_app = _cli.typer.Typer(help="半全场：在售期取数与 BQ1 纸面跟踪（不下注、不进净值）")
_cli.app.add_typer(bqc_app, name="bqc")

_DATA_DIR = _cli.typer.Option(Path(".nutmeg-data"), "--data-dir")
_JSON = _cli.typer.Option(False, "--json", help="输出 JSON")
_SAVE = _cli.typer.Option(
    False, "--save", help="存成 bqc/issues/<期>.json（登记归期与标自由票要读）")
_DAY = _cli.typer.Option(..., "--day", help="义务业务日（sweep 渲染 {day}）")
_NOW = _cli.typer.Option(None, "--now", help="测试用；默认当前时刻（北京时间）")
_NO_FULFILL = _cli.typer.Option(False, "--no-fulfill", help="只出票 / 结账，不登记义务履行")


@bqc_app.command("insale")
def insale(data_dir: Path = _DATA_DIR, as_json: bool = _JSON, save: bool = _SAVE) -> None:
    """当前在售期：期号、六场对阵与开球、停售时刻。"""
    from nutmeg.decision import bqc_insale
    from nutmeg.decision.bj_time import BJ

    page = bqc_insale.fetch(now=datetime.now(BJ))
    _cli.typer.echo(json.dumps(page, ensure_ascii=False, indent=1) if as_json
                    else bqc_insale.render(page))
    if page is None:
        raise _cli.typer.Exit(code=1)
    if save:
        path = bqc_insale.save(data_dir, page)
        _cli.typer.echo(f"已存 {path}", err=as_json)


@bqc_app.command("paper")
def paper(day: str = _DAY, data_dir: Path = _DATA_DIR, now: str | None = _NOW,
          no_fulfill: bool = _NO_FULFILL) -> None:
    """BQ1 义务一轮（`rsi sweep` 每小时带着跑）：先结已开奖的纸面票，再给停售业务日＝--day 的
    在售期出两张纸面票（各 ≤192 注，只写一次）。六场体彩半全场价不齐且下一次巡检还来得及 →
    打印 deferred、不履行；来不及 → 记缺并履行。重跑幂等。"""
    from nutmeg.decision import bqc_paper
    from nutmeg.interfaces.cli.jqc import _fulfill, _now
    from nutmeg.interfaces.cli.rsi import _kernel
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    at = _now(now)
    due_at = None
    try:
        with OntologyUnitOfWork(_kernel(data_dir).engine) as uow:
            inst = uow.rsi.duty_instance(f"{bqc_paper.EXP_ID}:{bqc_paper.DUTY_NAME}", day, "")
        due_at = inst.due_at if inst is not None else None
    except Exception:  # noqa: BLE001 —— 读不到内核也照样出票（截止当作停售）
        due_at = None
    summary = bqc_paper.run_day(data_dir, day=day, now=at, due_at=due_at,
                                view=bqc_paper.insale_view(data_dir, now=at))
    if summary["ticketed"]:
        t = summary["ticketed"]
        rates = "  ".join(f"{zh} {t['p_hit'][k]:.2%}" for k, zh in bqc_paper.TICKETS.items())
        _cli.typer.echo(f"bqc-paper ticketed {t['issue']}  {rates}  → {t['path']}")
    for one in summary["settled"]:
        _cli.typer.echo(f"bqc-paper settled {one}")
    if summary["skipped"]:
        sk = summary["skipped"]
        _cli.typer.echo(f"bqc-paper skipped {sk.get('issue', '-')}：{sk['why']}")
        for m in sk.get("missing") or []:
            _cli.typer.echo(f"    {m}")
    if summary["status"] == "deferred":
        _cli.typer.echo(f"{bqc_paper.DEFER_TOKEN} {summary['skipped']['issue']}")
        return
    artifact = bqc_paper.write_run(data_dir, summary)
    if not no_fulfill:
        _cli.typer.echo(_fulfill(data_dir, exp_id=bqc_paper.EXP_ID,
                                 duty_name=bqc_paper.DUTY_NAME, day=day, artifact=artifact,
                                 at=at, summary=summary))


@bqc_app.command("settle")
def settle(data_dir: Path = _DATA_DIR, now: str | None = _NOW) -> None:
    """把停售已过、官方已开奖的纸面票结掉（幂等；没开奖的留到下次）。实票走 `retro encode`。"""
    from nutmeg.decision import bqc_paper
    from nutmeg.interfaces.cli.jqc import _now

    done = bqc_paper.settle_pending(data_dir, now=_now(now))
    _cli.typer.echo("bqc-paper settled " + (" ".join(done) if done else "（无）"))


@bqc_app.command("status")
def status(data_dir: Path = _DATA_DIR) -> None:
    """纸面票逐期表；累计满门槛前只写期数。"""
    from nutmeg.decision import bqc_paper

    _cli.typer.echo(bqc_paper.render_status(data_dir))
