"""进球彩（4 场进球）CLI：在售期取数（只读）与 JQ1 纸面跟踪（出票 / 结账 / 一览）。

纸面票只写 `<data>/jqc/paper/`，不碰 `betslips.jsonl`、净值与判断层。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import nutmeg.interfaces.cli as _cli

jqc_app = _cli.typer.Typer(help="进球彩：在售期取数（只读）与 JQ1 纸面跟踪（不下注、不进净值）")
_cli.app.add_typer(jqc_app, name="jqc")

_DATA_DIR = _cli.typer.Option(Path(".nutmeg-data"), "--data-dir")
_JSON = _cli.typer.Option(False, "--json", help="输出 JSON")
_DAY = _cli.typer.Option(..., "--day", help="义务业务日（sweep 渲染 {day}）")
_ISSUE = _cli.typer.Option(None, "--issue", help="只给这一期出票（须是当前在售期、停售未过）")
_NOW = _cli.typer.Option(None, "--now", help="测试用；默认当前时刻（北京时间）")
_OFFLINE = _cli.typer.Option(False, "--offline", help="不连体彩在线计算器，只读本地快照")
_NO_FULFILL = _cli.typer.Option(False, "--no-fulfill", help="只出票 / 结账，不登记义务履行")


def _now(now: str | None) -> datetime:
    from nutmeg.decision.bj_time import BJ

    if now:
        at = datetime.fromisoformat(now)
        return at if at.tzinfo else at.replace(tzinfo=BJ)
    return datetime.now(BJ)


@jqc_app.command("insale")
def insale(data_dir: Path = _DATA_DIR, as_json: bool = _JSON, offline: bool = _OFFLINE,
           now: str | None = _NOW) -> None:
    """当前在售期：期号、四场、停售时刻、四场体彩赛前价（拿不到的写 unknown）。只读。"""
    from nutmeg.decision import jqc_insale

    view = jqc_insale.insale_view(data_dir, now=_now(now), live=not offline)
    _cli.typer.echo(json.dumps(view, ensure_ascii=False, indent=1) if as_json
                    else jqc_insale.render(view))


def _fulfill(data_dir: Path, *, exp_id: str, duty_name: str, day: str, artifact: Path,
             at: datetime, summary: dict) -> str:
    """纸面票义务（JQ1:jqc-paper、BQ1:bqc-paper）当天实例 → 履行。没排过 / 已履行都不是错误
    （手跑、补跑）。"""
    from nutmeg.decision.bj_time import BJ
    from nutmeg.interfaces.cli.rsi import _SYSTEM, _kernel
    from nutmeg.ontology.actions.rsi_actions import FulfillDutyRequest
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    k = _kernel(data_dir)
    with OntologyUnitOfWork(k.engine) as uow:
        inst = uow.rsi.duty_instance(f"{exp_id}:{duty_name}", day, "")
    if inst is None:
        return f"义务 {exp_id}:{duty_name}@{day} 没排过：不登记履行"
    if inst.fulfilled_at is not None:
        return f"义务 {exp_id}:{duty_name}@{day} 已履行（{inst.fulfilled_at}）"
    ticketed = summary.get("ticketed")
    # 前瞻的界：出了票就是这期停售时刻（北京时间），否则是这条义务自己的截止
    deadline = datetime.fromisoformat(summary["insale"]["sale_end"] if ticketed else inst.due_at)
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=BJ)
    raw = artifact.read_bytes()
    outcome = k.rsi_actions.fulfill_duty(FulfillDutyRequest(
        exp_id=exp_id, duty_name=duty_name, day=day, artifact_path=str(artifact),
        artifact_bytes=raw, n_rows=1 if ticketed else 0, population_stratum=None,
        judgment_tier_hist={"price_only": 1 if ticketed else 0}, captured_at=at,
        earliest_kickoff=deadline.isoformat(timespec="seconds"),
        idempotency_key=(f"rsi-ful:{exp_id}:{duty_name}:{day}::"
                         f"{hashlib.sha256(raw).hexdigest()[:16]}"),
        requested_at=at, **_SYSTEM))
    return f"已登记 {exp_id}/{duty_name}@{day}（{outcome.status.value}）"


@jqc_app.command("paper")
def paper(day: str = _DAY, issue: str | None = _ISSUE, data_dir: Path = _DATA_DIR,
          now: str | None = _NOW, offline: bool = _OFFLINE,
          no_fulfill: bool = _NO_FULFILL) -> None:
    """JQ1 义务一轮（`rsi sweep` 每小时带着跑）：先结已开奖的纸面票，再给停售业务日＝--day 的
    在售期出 R2 / R2E / E2 三张纸面票（¥384 档，写一次）。四场价不齐且下一次巡检还来得及 →
    打印 deferred、不履行；来不及 → 记缺口并履行。重跑幂等。"""
    from nutmeg.decision import jqc_insale, jqc_paper
    from nutmeg.interfaces.cli.rsi import _kernel
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    at = _now(now)
    due_at = None
    try:
        k = _kernel(data_dir)
        with OntologyUnitOfWork(k.engine) as uow:
            inst = uow.rsi.duty_instance(f"{jqc_paper.EXP_ID}:{jqc_paper.DUTY_NAME}", day, "")
        due_at = inst.due_at if inst is not None else None
    except Exception:  # noqa: BLE001 —— 读不到内核也照样出票（义务截止当作停售）
        due_at = None
    view = jqc_insale.insale_view(data_dir, now=at, live=not offline)
    # JQ1 修订 2026-12-16：本来要记缺票的那一次，体彩缺价的场用国际盘补价（--offline 不联网，不补）
    intl = None
    if not offline:
        from nutmeg.decision import jqc_intl

        intl = jqc_intl.fill_missing
    summary = jqc_paper.run_day(data_dir, day=day, now=at, due_at=due_at, view=view,
                                force_issue=issue, intl=intl)
    if summary.get("ticketed"):
        t = summary["ticketed"]
        p = t["p_hit"]
        rates = "  ".join(f"{k} {(p.get(k) or 0):.2%}" for k in ("R2", "R2E", "E2"))
        tag = (f"（含补价：场 {'、'.join(str(n) for n in t['intl_filled'])} 用国际盘）"
               if t.get("intl_filled") else "")
        _cli.typer.echo(f"jqc-paper ticketed {t['issue']}{tag}  {rates}  → {t['path']}")
    for one in summary["settled"]:
        _cli.typer.echo(f"jqc-paper settled {one}")
    if summary.get("skipped"):
        sk = summary["skipped"]
        _cli.typer.echo(f"jqc-paper skipped {sk.get('issue', '-')}：{sk.get('why')}")
        for m in sk.get("missing") or []:
            _cli.typer.echo(f"    {m}")
    if summary["status"] == "deferred":
        _cli.typer.echo(f"{jqc_paper.DEFER_TOKEN} {summary['skipped']['issue']}")
        return
    artifact = jqc_paper.write_run(data_dir, summary)
    if not no_fulfill:
        _cli.typer.echo(_fulfill(data_dir, exp_id=jqc_paper.EXP_ID,
                                 duty_name=jqc_paper.DUTY_NAME, day=day, artifact=artifact,
                                 at=at, summary=summary))


@jqc_app.command("settle")
def settle(data_dir: Path = _DATA_DIR, now: str | None = _NOW) -> None:
    """把停售已过、官方已开奖的纸面票结掉（幂等；没开奖的留到下次）。"""
    from nutmeg.decision import jqc_paper

    done = jqc_paper.settle_pending(data_dir, now=_now(now))
    _cli.typer.echo("jqc-paper settled " + (" ".join(done) if done else "（无）"))


@jqc_app.command("status")
def status(data_dir: Path = _DATA_DIR, as_json: bool = _JSON) -> None:
    """纸面票一览：每期三张票的事前命中率、开奖后中几格、①读数与 0 球格数；汇总 ① 与 ③。"""
    from nutmeg.decision import jqc_paper

    doc = jqc_paper.status(data_dir)
    if as_json:
        _cli.typer.echo(json.dumps(doc, ensure_ascii=False, indent=1))
        return
    names = ("R2", "R2E", "E2")
    lines = ["期号 | 停售 | 停售前出票 | 价源 | 事前命中 R2/R2E/E2 | 开出 | ①读数 | 0 球格 | "
             "中格 R2/R2E/E2"]
    for r in doc["rows"]:
        ph = "/".join(f"{(r['p_hit'].get(k) or 0):.1%}" for k in names)
        right = "/".join(str(r["right"].get(k, "-")) for k in names) if r["settled"] else "-"
        if r["reading"] is not None:
            reading = f"{r['reading']:+.3f}"
        else:
            reading = (r["why_no_reading"] or "未结") if r["settled"] else "未结"
        zeros = "-" if r["zero_cells"] is None else r["zero_cells"]
        src = ("全体彩价" if r["pricing"] == jqc_paper.PRICING_SPORTTERY else
               f"含补价（场 {'、'.join(str(n) for n in r['intl_filled'])}）")
        lines.append(" | ".join([r["issue"], str(r["sale_end"]),
                                 "是" if r["prospective"] else "否", src, ph, r["combo"] or "-",
                                 reading, str(zeros), right]))
    s = doc["summary"]
    mean = f"{s['mean_reading']:+.3f}" if s["mean_reading"] is not None else "—"
    kappa = f"{s['kappa']:+.3f}" if s["kappa"] is not None else "—（不足 5 期）"
    lines.append(f"①有效读数 {s['n_readings']} 期，均值 {mean}（冻结基准 {s['reference']:+.3f}）；"
                 f"③非 0 格系数 κ {kappa}（>0＝大众仍少买 0 球格）")
    parts = []
    for g in s["by_pricing"].values():
        gm = f"均值 {g['mean']:+.3f}" if g["mean"] is not None else "—"
        parts.append(f"{g['label']} {g['n']} 期 {gm}")
    lines.append("  分组（修订 2026-12-16，只展示、判决不分组）：" + "；".join(parts))
    _cli.typer.echo("\n".join(lines))
