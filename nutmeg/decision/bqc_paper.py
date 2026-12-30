# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 BQ1「半全场大众押法和冻结模型说的一样吗」：出纸面票、开奖后读数、结账（Jun 2026-12-30「60 个有效读数」）。

登记原文只有一份：`experiments/registry/BQ1.json`。`rsi grade --exp BQ1` → 本模块 `grade_bq1`。做法照进球彩 JQ1
（`jqc_paper`），三处不同：六场体彩半全场价不齐就记缺、不用别的价补；满门槛前遮住累计；没有「命中率减半换期望回报」那张票。

**纸面票只是文件：不进 `betslips.jsonl`、不进月净值、不占本期合计 ¥1,024。** 落盘在 `<data>/bqc/paper/`：
- `tickets/<期>.json`：停售前出的两张票，连同六场九格价、去水概率、预测占比和模型指纹。只写一次。
- `settled/<期>.json`：开奖后的读数。由票与官方开奖算出，重跑得同一份。
- `runs/<日>.json`：义务 `BQ1:bqc-paper` 每天一次的产物：结了哪些期、出了哪期、为什么没出。

有效读数：停售业务日在窗口里、停售前出的票、指纹对得上、没有作废场、有人中一等奖。
读数 r＝ln(实际占比 ÷ 预测占比)，实际占比＝官方一等奖注数 ÷（销量 ÷ 2）。
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

from nutmeg.decision import bqc_model as M
from nutmeg.decision.jqc_paper import (
    SWEEP_GAP,
    _after_tax,
    _bj_naive,
    _num,
    _write,
    business_day_of,
)

EXP_ID = "BQ1"
DUTY_NAME = "bqc-paper"
DEFER_TOKEN = "bqc-paper deferred"
STRATUM = "bqc"
DATE_FROM = "2027-01-01"
"""停售业务日起点（按停售日期，不按期号）。"""
N_MIN = 60
"""门槛（有效读数；Jun 2026-12-30「60 个有效读数」）。"""
REFERENCE_LOGRATIO = -0.056903
"""冻结基准：冻结模型在 122 期里 99 个有人中奖的期上的 r 均值（`experiments/bqc_paper_clue.py`，样本内）。"""
TICKETS = {"rect": "复式", "value": "单式"}


def paper_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "bqc" / "paper"


def _docs(data_dir: Path, kind: str) -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text("utf-8")) for p in sorted((paper_dir(data_dir) / kind).glob("*.json"))}


# ── 取价与出票 ────────────────────────────────────────────────────────────────
def insale_view(data_dir: Path, *, now: datetime, page: dict | None = None, live: bool = True,
                live_fetch=None) -> dict | None:
    """在售期六场 + 体彩半全场九格价。对场同进球彩：开球时刻相同、队名互为前缀，唯一才算；缺的写原因，不补。"""
    from nutmeg.decision import bqc_insale, jqc_insale

    page = page if page is not None else bqc_insale.fetch(now=now)
    if page is None:
        return None
    sale_day = date.fromisoformat(page["sale_end"][:10])
    days = sorted({(sale_day + timedelta(days=d)).isoformat() for d in (-1, 0, 1, 2)} | {now.date().isoformat()}, reverse=True)
    rows, notes = jqc_insale.board_rows(data_dir, days=days, live=live, live_fetch=live_fetch)
    matches = []
    for m in page["matches"]:
        row, why = jqc_insale.match_board(m, rows)
        fair = M.fair_cells(row["hafu"]) if row else None
        entry = {**m, "fair": fair}
        if fair is None:
            entry["why"] = why if row is None else "体彩没开半全场（或九格不齐）"
        else:
            entry["board"] = {k: row.get(k) for k in ("match_id", "match_num", "business_date", "source", "source_time")}
            entry["odds"] = {c: row["hafu"][c] for c in M.CELLS}
            entry["odds_time"] = " ".join(str(row["hafu"].get(k) or "") for k in ("updateDate", "updateTime")).strip() or None
        matches.append(entry)
    return {"issue": page["issue"], "sale_end": page["sale_end"], "matches": matches, "notes": notes,
            "fetched_at": now.isoformat(timespec="seconds"), "missing": [f"{m['no']}. {m['home']}-{m['away']}：{m['why']}" for m in matches if m["fair"] is None]}


def build_ticket(view: dict, *, created_at: datetime) -> dict:
    """六场价齐的在售期 → 纸面票文档。价不齐或已过停售抛 ValueError。"""
    if view["missing"]:
        raise ValueError("六场价不齐，不出票")
    if _bj_naive(created_at) >= _bj_naive(view["sale_end"]):
        raise ValueError("已过停售，不出票")
    fair = [m["fair"] for m in view["matches"]]
    shares = M.crowd_shares(fair)
    return {"exp_id": EXP_ID, "issue": view["issue"], "sale_end": view["sale_end"],
            "created_at": created_at.isoformat(timespec="seconds"), "fetched_at": view["fetched_at"],
            "model_hash": M.model_hash(), "model": M.frozen_model(),
            "matches": [{**m, "crowd_share": [round(float(x), 6) for x in s]} for m, s in zip(view["matches"], shares, strict=True)],
            "tickets": M.build_tickets(fair),
            "paper_only": "纸面票：不进 betslips.jsonl、不进月净值、不占本期合计"}


# ── 结账 ──────────────────────────────────────────────────────────────────────
def parse_official(item: dict) -> dict | None:
    """官方 gameNo=98 列表的一条；开奖串不是 12 格 → None。"""
    from nutmeg.decision.betslip import BetslipError, parse_half_full_draw

    try:
        draw = parse_half_full_draw(item.get("lotteryDrawResult"))
    except BetslipError:
        return None
    first = next((p for p in item.get("prizeLevelList") or [] if p.get("prizeLevel") == "一等奖"), {})
    count = _num(first.get("stakeCount"))
    return {"issue": str(item.get("lotteryDrawNum")), "draw": draw, "first_prize_count": None if count is None else int(count),
            "prize_per_note": _num(first.get("stakeAmount")), "sales": _num(item.get("totalSaleAmount"))}


def fetch_official_list(*, fetcher=None) -> dict[str, dict]:
    from nutmeg.decision.zucai_official import BQC_GAME_NO, fetch_history

    items = ((fetch_history(page_size=50, fetcher=fetcher, game_no=BQC_GAME_NO).get("value") or {}).get("list") or [])
    return {p["issue"]: p for p in map(parse_official, items) if p}


def settle_ticket(ticket: dict, official: dict) -> dict:
    """一期纸面票 + 官方开奖 → 读数。作废场的期两张票也不计对错。"""
    draw, count, sales = official["draw"], official["first_prize_count"], official["sales"]
    out = {"exp_id": EXP_ID, "issue": ticket["issue"], "sale_end": ticket["sale_end"], "ticket_created_at": ticket["created_at"],
           "prospective": _bj_naive(ticket["created_at"]) < _bj_naive(ticket["sale_end"]), "model_hash": ticket["model_hash"],
           "draw": " ".join(draw), "first_prize_count": count, "prize_per_note": official["prize_per_note"], "sales": sales,
           "reading": None, "expected_count": None, "tickets": {}}
    if "*" in draw:
        return {**out, "why_no_reading": "有作废场"}
    idx = M.cell_index(draw)
    fair = [m["fair"] for m in ticket["matches"]]
    for name, t in ticket["tickets"].items():
        right, hit = M.ticket_hits(t, draw)
        prize = (official["prize_per_note"] or 0.0) if hit else 0.0
        out["tickets"][name] = {"right_cells": right, "hit": hit, "notes": t["notes"], "stake_yuan": 2 * t["notes"], "p_hit": t["p_hit"],
                                "prize_pre_tax": prize, "prize_after_tax": _after_tax(prize)}
    if not sales or count is None:
        return {**out, "why_no_reading": "官方缺销量或一等奖注数"}
    log_pred = M.log_of(M.crowd_shares(fair), idx)
    out.update(log_p=M.log_of(fair, idx), log_share_pred=log_pred, expected_count=sales / 2 * math.exp(log_pred))
    if not count:
        return {**out, "why_no_reading": "无人中一等奖"}
    return {**out, "reading": math.log(count / (sales / 2)) - log_pred}


def settle_pending(data_dir: Path, *, now: datetime, official: dict[str, dict] | None = None) -> list[str]:
    """停售已过、还没结的票结掉；官方没开奖、或开了奖还缺销量与注数的留到下次。返回这次结掉的期号。"""
    settled = _docs(data_dir, "settled")
    pending = [t for i, t in _docs(data_dir, "tickets").items() if i not in settled and _bj_naive(t["sale_end"]) <= _bj_naive(now)]
    if not pending:
        return []
    official = fetch_official_list() if official is None else official
    done = []
    for ticket in pending:
        got = official.get(ticket["issue"])
        if got is None or not got["sales"] or got["first_prize_count"] is None:
            continue
        _write(paper_dir(data_dir) / "settled" / f"{ticket['issue']}.json", settle_ticket(ticket, got))
        done.append(ticket["issue"])
    return done


# ── 每天一次的义务 ────────────────────────────────────────────────────────────
def run_day(data_dir: Path, *, day: str, now: datetime, due_at: str | None, view: dict | None,
            official: dict[str, dict] | None = None) -> dict:
    """先结账，再给停售业务日＝day 的在售期出票。价不齐而下一次巡检赶得上 → deferred；赶不上 → 记缺，不补价。"""
    out: dict = {"day": day, "ran_at": now.isoformat(timespec="seconds"), "status": "done", "ticketed": None, "skipped": None,
                 "settled": settle_pending(data_dir, now=now, official=official)}
    if view is None:
        return {**out, "skipped": {"why": "500 在售页没解析出在售期"}}
    issue, sale_end = view["issue"], view["sale_end"]
    out["insale"] = {"issue": issue, "sale_end": sale_end}
    path = paper_dir(data_dir) / "tickets" / f"{issue}.json"
    if (closes := business_day_of(sale_end)) != day:
        return {**out, "skipped": {"issue": issue, "why": f"在售期停售业务日是 {closes}，不是 {day}"}}
    if path.exists():
        return {**out, "skipped": {"issue": issue, "why": "已出过票（只写一次）"}}
    if _bj_naive(sale_end) <= _bj_naive(now):
        return {**out, "skipped": {"issue": issue, "why": "已过停售"}}
    if view["missing"]:
        limit = min(_bj_naive(sale_end), _bj_naive(due_at)) if due_at else _bj_naive(sale_end)
        wait = _bj_naive(now) + SWEEP_GAP < limit
        why = "六场价不齐，下一次巡检再试" if wait else "截止前六场体彩半全场价仍不齐：本期不出票、记缺"
        return {**out, "status": "deferred" if wait else "done", "skipped": {"issue": issue, "why": why, "missing": view["missing"]}}
    doc = build_ticket(view, created_at=now)
    _write(path, doc)
    return {**out, "ticketed": {"issue": issue, "path": str(path), "p_hit": {k: t["p_hit"] for k, t in doc["tickets"].items()}}}


def write_run(data_dir: Path, summary: dict) -> Path:
    path = paper_dir(data_dir) / "runs" / f"{summary['day']}.json"
    _write(path, summary)
    return path


# ── 读数 ──────────────────────────────────────────────────────────────────────
def collect(data_dir: Path, *, date_from: str = DATE_FROM, date_to: str | None = None, model_hash: str | None = None) -> list[dict]:
    """窗口里停售前出票、指纹对得上的结账记录，按停售时刻排序（含没有读数的期）。"""
    want = model_hash or M.model_hash()
    recs = [r for r in _docs(data_dir, "settled").values() if r["prospective"] and r["model_hash"] == want
            and date_from <= business_day_of(r["sale_end"]) <= (date_to or "9999")]
    return sorted(recs, key=lambda r: (r["sale_end"], r["issue"]))


def progress(recs: Sequence[dict], *, n_min: int = N_MIN) -> dict:
    """满门槛前只许看这个：期数，不碰读数。"""
    n = sum(r["reading"] is not None for r in recs)
    why: dict[str, int] = {}
    for r in recs:
        if r["reading"] is None:
            why[r["why_no_reading"]] = why.get(r["why_no_reading"], 0) + 1
    return {"n": n, "gate": n_min, "left": max(0, n_min - n), "settled": len(recs), "why": why}


def progress_text(p: dict) -> str:
    why = "、".join(f"{k} {v}" for k, v in p["why"].items())
    return f"有效读数 {p['n']}/{p['gate']} 个（已结 {p['settled']} 期{'，没有读数的：' + why if why else ''}）；满门槛前累计遮住"


def _take(recs: Sequence[dict], n_min: int) -> tuple[list[dict], list[dict]]:
    """(前 n_min 个有效读数, 到最后那个读数为止的全部期)。旁读用后者，无人中奖的期也在里面。"""
    valid = [r for r in recs if r["reading"] is not None][:n_min]
    last = (valid[-1]["sale_end"], valid[-1]["issue"]) if valid else ("", "")
    return valid, [r for r in recs if (r["sale_end"], r["issue"]) <= last]


def side(seen: Sequence[dict], *, seed: int = 7, boots: int = 4000) -> list[str]:
    """并排只作参照：注数之和之比（空奖期也算）、两张票的命中次数对该中次数。"""
    import numpy as np

    pair = np.array([(r["first_prize_count"], r["expected_count"]) for r in seen if r["expected_count"] is not None], float)
    if not len(pair):
        return []
    draws = pair[np.random.default_rng(seed).integers(0, len(pair), (boots, len(pair)))].sum(axis=1)
    lo, hi = np.percentile(draws[:, 0] / draws[:, 1], [2.5, 97.5])
    out = [f"一等奖注数之和 ÷ 期望注数之和 {pair[:, 0].sum() / pair[:, 1].sum():.2f} [{lo:.2f}, {hi:.2f}]（{len(pair)} 期，含无人中奖的）"]
    for name, zh in TICKETS.items():
        got = [r["tickets"][name] for r in seen if r["tickets"]]
        out.append(f"{zh}票中 {sum(t['hit'] for t in got)} 次，按概率该中 {sum(t['p_hit'] for t in got):.1f} 次")
    return out


def grade_bq1(data_dir: Path, *, window: dict, falsifier: dict, today: str):
    """(GradeResult | None, 说明)。没满门槛且没到期 → None、只报期数；到期没满 → 用已有的写一份，内核判到期。"""
    from nutmeg.decision.rsi_grading import GradeResult, _boot_mean_ci

    n_min, date_to = int(falsifier["n_min"]), str(window["date_to"])
    recs = collect(data_dir, date_from=str(window["date_from"]), date_to=date_to, model_hash=str(falsifier["model_hash"]))
    valid, seen = _take(recs, n_min)
    if len(valid) < n_min and today <= date_to:
        return None, f"{EXP_ID} [prospective] {progress_text(progress(recs, n_min=n_min))}，不写 grade；{date_to} 到期"
    values = [100 * (r["reading"] - float(falsifier["reference_logratio"])) for r in valid]
    mean, lo, hi = _boot_mean_ci(values) if len(values) > 1 else (values[0] if values else 0.0, -1000.0, 1000.0)
    if len(valid) < n_min:
        note = f"{EXP_ID} 到期没满 {n_min} 个有效读数（{len(valid)} 个），不判方向"
    else:
        note = f"{EXP_ID} 读数（前 {n_min} 个有效读数）；并排只作参照：" + "；".join(side(seen))
    raw = json.dumps([[r["issue"], r["reading"], r["first_prize_count"], r["log_share_pred"]] for r in valid], ensure_ascii=False)
    return GradeResult(stratum=STRATUM, n_cum=len(valid), metric_value_pp=mean, ci_low_pp=lo, ci_high_pp=hi, cost_axis_pp=None,
                       as_of_policy="paper_ticket_before_sale_end+official_first_prize",
                       inputs_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(), computed_by="nutmeg.decision.bqc_paper.grade_bq1",
                       selected_keys=tuple(r["issue"] for r in valid)), note


def status_line(data_dir: Path, *, window: dict, falsifier: dict) -> tuple[int, str]:
    """`rsi status` 用：(有效读数个数, 旁注一行)，只有期数。"""
    recs = collect(data_dir, date_from=str(window["date_from"]), date_to=window.get("date_to"), model_hash=str(falsifier["model_hash"]))
    p = progress(recs, n_min=int(falsifier["n_min"]))
    return p["n"], f"  {EXP_ID} {progress_text(p)}"


def render_status(data_dir: Path) -> str:
    """`bqc status`：逐期表照常给；累计只写期数，满门槛后的读数只从 `rsi grade --exp BQ1` 出。"""
    settled = _docs(data_dir, "settled")
    lines = ["期号 | 停售 | 事前命中 复式/单式 | 开出 | 读数 | 对几格 复式/单式"]
    for issue, t in sorted(_docs(data_dir, "tickets").items(), key=lambda x: x[1]["sale_end"]):
        s = settled.get(issue)
        cells = [issue, t["sale_end"], "/".join(f"{t['tickets'][k]['p_hit']:.1%}" for k in TICKETS)]
        if s is None:
            cells += ["-", "未结", "-"]
        else:
            reading = s["why_no_reading"] if s["reading"] is None else f"{s['reading']:+.3f}"
            cells += [s["draw"], reading, "/".join(str(s["tickets"][k]["right_cells"]) + ("中" if s["tickets"][k]["hit"] else "") for k in TICKETS)
                      if s["tickets"] else "-"]
        lines.append(" | ".join(cells))
    gaps = [r["skipped"] for r in _docs(data_dir, "runs").values() if (r.get("skipped") or {}).get("missing")]
    lines += [f"缺：{g['issue']} {g['why']}（{'；'.join(g['missing'])}）" for g in gaps]
    lines.append(progress_text(progress(collect(data_dir))))
    return "\n".join(lines)

