"""进球彩 30 期纸面跟踪（JQ1）：出票、结账、结账适配器。

Jun 2026-12-15「开，并登记成正式的前瞻实验」。

纸面票只是文件：**不进 `betslips.jsonl`、不进净值、不下注**。

落盘（`<data>/jqc/paper/`）：
- `tickets/<期>.json`：停售前出的三张票（R2 / R2E / E2，192 注＝¥384 档），连同所用的四场体彩价、
  λ、冻结模型指纹与预测的大众占比。**写一次**：已存在就不再改（重跑幂等）；
- `settled/<期>.json`：开奖后的三样读数——①开出组合「实际大众占比 ÷ 预测占比」的对数；
  ②三张票各中几格、是否命中（纸面奖金，税前 / 税后）；③开出组合里 0 球格的个数（累计重拟的
  0 球格方向在 `status` 与结账适配器里算）。由票与官方开奖确定性算出，重跑得同一份；
- `runs/<日>.json`：义务（`JQ1:jqc-paper`）每天一次的履行产物：这一轮结了哪些期、出了哪期、
  为什么没出。
- `examples/`：赛后回放的示例票（不计入实验）。

实际大众占比＝官方一等奖注数 ÷（当期销量 ÷ 2）。作废格（官方串里的 `*`）与一等奖无人中的期没有
①读数（照记②，注明原因）。
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision import jqc_model as M

EXP_ID = "JQ1"
DUTY_NAME = "jqc-paper"
TAX_LINE = 10_000.0
TAX_RATE = 0.20
DEFER_TOKEN = "jqc-paper deferred"
SWEEP_GAP = timedelta(minutes=65)
# 历史基准：冻结模型在专题 714 期（2020–2026，四场对上赛前价、一等奖有人中）上的
# ln(实际占比) − ln(预测占比) 的均值。与 experiments/registry/JQ1.json 的 falsifier 一致
# （测试守卫）。
REFERENCE_LOGRATIO = -0.112523


def paper_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "jqc" / "paper"


def _write(path: Path, doc: dict) -> None:
    from nutmeg.decision.files import write_text_atomic

    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def _read(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _bj_naive(at: datetime | str) -> datetime:
    """北京时间的无时区时刻（500 页与官方接口的时刻都是北京时间、不带时区）。"""
    from nutmeg.decision.bj_time import BJ

    at = datetime.fromisoformat(at) if isinstance(at, str) else at
    return at.astimezone(BJ).replace(tzinfo=None) if at.tzinfo else at


def business_day_of(stamp: str) -> str:
    """停售时刻 → 业务日（07:00 前算前一天，同 `rsi_duties.business_day`）。"""
    at = _bj_naive(stamp)
    return (at - timedelta(days=1) if at.hour < 7 else at).date().isoformat()


# ── 出票 ──────────────────────────────────────────────────────────────────────
def build_ticket(view: dict, *, created_at: datetime, notes: int = M.NOTES_384) -> dict:
    """在售期取数（四场价齐）→ 纸面票文档。价不齐抛 ValueError（不补数）。"""
    if view.get("status") != "ok" or not view.get("complete"):
        raise ValueError("四场体彩价不齐，不出票")
    lams = [tuple(m["price"]["lambda"]) for m in view["matches"]]
    tables = [M.joint(lh, la) for lh, la in lams]
    shares = M.crowd_match_tables(tables)
    tickets = M.build_tickets(tables, notes)
    sale_end = _bj_naive(view["sale_end"])
    return {
        "exp_id": EXP_ID, "issue": view["issue"], "sale_end": view["sale_end"],
        "created_at": created_at.isoformat(timespec="seconds"),
        "prospective": _bj_naive(created_at) < sale_end,
        "notes": notes, "stake_yuan": 2 * notes,
        "model_hash": M.model_hash(), "model": M.frozen_model(),
        "matches": [{
            "no": m["no"], "home": m["home"], "away": m["away"], "league": m["league"],
            "kickoff": m["kickoff"], "board": m["board"], "how": m["price"]["how"],
            "odds": m["price"]["odds"], "lambda": list(m["price"]["lambda"]),
            "table": [[round(float(x), 6) for x in row] for row in t],
            "crowd_share": [[round(float(x), 6) for x in row] for row in s],
        } for m, t, s in zip(view["matches"], tables, shares, strict=True)],
        "tickets": tickets,
        "paper_only": "纸面票：不进 betslips.jsonl、不进净值、不下注",
    }


def ticket_path(data_dir: Path, issue: str) -> Path:
    return paper_dir(data_dir) / "tickets" / f"{issue}.json"


def write_ticket_once(data_dir: Path, doc: dict) -> tuple[Path, bool]:
    """写一次：已有票（无论内容）就不动，返回 (路径, 是否新写)。"""
    path = ticket_path(data_dir, doc["issue"])
    if path.exists():
        return path, False
    _write(path, doc)
    return path, True


def tables_of(ticket: dict) -> list:
    """票上记的 λ → 4 张表（确定性重算，和出票时一致）。"""
    return [M.joint(*m["lambda"]) for m in ticket["matches"]]


# ── 结账 ──────────────────────────────────────────────────────────────────────
def _num(raw) -> float | None:
    try:
        return float(str(raw).replace(",", ""))
    except (TypeError, ValueError):
        return None


def parse_official(item: dict) -> dict | None:
    """官方 gameNo=94 列表的一条 → {issue, draw_raw, cells|None, void, count, prize, sales}。"""
    toks = str(item.get("lotteryDrawResult") or "").split()
    if len(toks) != 8:
        return None
    cells, void = [], False
    for t in toks:
        t = t.replace("＋", "+")
        if t == "*":
            void = True
            cells.append(None)
        elif t in ("0", "1", "2"):
            cells.append(int(t))
        elif t in ("3", "3+"):
            cells.append(3)
        else:
            return None
    first = next((p for p in item.get("prizeLevelList") or []
                  if p.get("prizeLevel") == "一等奖"), {})
    count = _num(first.get("stakeCount"))
    return {"issue": str(item.get("lotteryDrawNum")), "draw_raw": item.get("lotteryDrawResult"),
            "cells": None if void else cells, "void": void,
            "first_prize_count": int(count) if count is not None else None,
            "prize_per_note": _num(first.get("stakeAmount")),
            "sales": _num(item.get("totalSaleAmount")),
            "sale_end": item.get("lotterySaleEndtime"), "draw_time": item.get("lotteryDrawTime")}


def fetch_official_list(*, fetcher=None, page_size: int = 50) -> dict[str, dict]:
    from nutmeg.decision.zucai_official import JQC_GAME_NO, fetch_history

    payload = fetch_history(page_size=page_size, fetcher=fetcher, game_no=JQC_GAME_NO)
    out = {}
    for item in ((payload.get("value") or {}).get("list") or []):
        parsed = parse_official(item)
        if parsed is not None:
            out[parsed["issue"]] = parsed
    return out


def _after_tax(x: float) -> float:
    return x * (1 - TAX_RATE) if x > TAX_LINE else x


def settle_ticket(ticket: dict, official: dict) -> dict:
    """一期纸面票 + 官方开奖 → 三样读数（确定性）。"""
    out: dict = {
        "exp_id": EXP_ID, "issue": ticket["issue"], "sale_end": ticket["sale_end"],
        "ticket_created_at": ticket["created_at"], "prospective": bool(ticket["prospective"]),
        "model_hash": ticket["model_hash"], "draw_raw": official["draw_raw"],
        "first_prize_count": official["first_prize_count"],
        "prize_per_note": official["prize_per_note"], "sales": official["sales"],
        "paper_only": "纸面读数：不进 betslips.jsonl、不进净值",
    }
    if official["void"]:
        out.update({"cells": None, "reading": None, "why_no_reading": "有作废格（官方串含 *）",
                    "tickets": {}})
        return out
    cells = official["cells"]
    tables = tables_of(ticket)
    log_p = M.log_p_of(tables, cells)
    log_pred = M.log_share_of(tables, cells)
    count, sales = official["first_prize_count"], official["sales"]
    out["cells"] = cells
    out["combo"] = M.fmt_combo(cells)
    out["zero_cells"] = sum(1 for c in cells if c == 0)
    out["log_p"] = log_p
    out["log_share_pred"] = log_pred
    if count and sales:
        log_actual = math.log(count / (sales / 2))
        out["log_share_actual"] = log_actual
        out["reading"] = log_actual - log_pred
        out["ratio_actual_over_pred"] = math.exp(log_actual - log_pred)
    else:
        out["reading"] = None
        out["why_no_reading"] = "一等奖无人中（实际占比为 0，对数无定义）" if sales else "缺销量"
    prize = official["prize_per_note"] or 0.0
    tk = {}
    for name, t in (ticket.get("tickets") or {}).items():
        if t is None:
            tk[name] = None
            continue
        right, hit = M.ticket_hits(t, cells)
        tk[name] = {"right_cells": right, "hit": hit, "notes": t["notes"],
                    "stake_yuan": 2 * t["notes"],
                    "prize_pre_tax": prize if hit else 0.0,
                    "prize_after_tax": _after_tax(prize) if hit else 0.0,
                    "p_hit_ex_ante": t["p_hit"]}
    out["tickets"] = tk
    return out


def settled_path(data_dir: Path, issue: str) -> Path:
    return paper_dir(data_dir) / "settled" / f"{issue}.json"


def settle_pending(data_dir: Path, *, now: datetime, fetcher=None,
                   official: dict[str, dict] | None = None) -> list[str]:
    """把停售已过、还没结账的票结掉（官方未开奖的留到下次）。返回这次结掉的期号。"""
    tdir = paper_dir(data_dir) / "tickets"
    pending = []
    for path in sorted(tdir.glob("*.json")) if tdir.exists() else []:
        ticket = json.loads(path.read_text(encoding="utf-8"))
        if settled_path(data_dir, ticket["issue"]).exists():
            continue
        if _bj_naive(ticket["sale_end"]) > _bj_naive(now):
            continue
        pending.append(ticket)
    if not pending:
        return []
    if official is None:
        official = fetch_official_list(fetcher=fetcher)
    done = []
    for ticket in pending:
        item = official.get(ticket["issue"])
        if item is None:
            continue
        _write(settled_path(data_dir, ticket["issue"]), settle_ticket(ticket, item))
        done.append(ticket["issue"])
    return done


# ── 每天一次的义务 ────────────────────────────────────────────────────────────
def run_day(data_dir: Path, *, day: str, now: datetime, due_at: str | None,
            view: dict | None = None, fetcher=None, official=None,
            force_issue: str | None = None) -> dict:
    """义务一轮：先结账，再给停售业务日＝day 的在售期出票。

    返回 {status: done|deferred, settled, ticketed, skipped, artifact}。四场价不齐时：若下一次
    巡检（约一小时后）还赶在本义务截止与停售之前就 deferred（不履行，下一小时再试），
    否则记缺口并履行。"""
    from nutmeg.decision import jqc_insale

    summary: dict = {"day": day, "ran_at": now.isoformat(timespec="seconds"), "settled": [],
                     "ticketed": None, "skipped": None, "status": "done"}
    summary["settled"] = settle_pending(data_dir, now=now, fetcher=fetcher, official=official)
    if view is None:
        view = jqc_insale.insale_view(data_dir, now=now)
    if view.get("status") != "ok":
        summary["skipped"] = {"why": view.get("why")}
        return summary
    issue, sale_end = view["issue"], view["sale_end"]
    summary["insale"] = {"issue": issue, "sale_end": sale_end,
                         "priced": [m["price"]["status"] for m in view["matches"]]}
    if force_issue is None and business_day_of(sale_end) != day:
        why = f"在售期停售业务日是 {business_day_of(sale_end)}，不是 {day}"
        summary["skipped"] = {"issue": issue, "why": why}
        return summary
    if force_issue is not None and force_issue != issue:
        summary["skipped"] = {"issue": issue, "why": f"在售期是 {issue}，不是 {force_issue}"}
        return summary
    if ticket_path(data_dir, issue).exists():
        summary["skipped"] = {"issue": issue, "why": "已出过票（写一次）"}
        return summary
    naive_now = _bj_naive(now)
    if _bj_naive(sale_end) <= naive_now:
        summary["skipped"] = {"issue": issue, "why": "已过停售"}
        return summary
    if not view["complete"]:
        missing = [f"{m['no']}. {m['home']}-{m['away']}：{m['price'].get('why')}"
                   for m in view["matches"] if m["price"]["status"] != "ok"]
        limit = _bj_naive(sale_end)
        if due_at:
            limit = min(limit, _bj_naive(due_at))
        if naive_now + SWEEP_GAP < limit:
            summary["status"] = "deferred"
            summary["skipped"] = {"issue": issue, "why": "四场价不齐，下一次巡检再试",
                                  "missing": missing}
        else:
            summary["skipped"] = {"issue": issue,
                                  "why": "停售 / 义务截止前四场价仍不齐：本期无票（缺口）",
                                  "missing": missing}
        return summary
    doc = build_ticket(view, created_at=now)
    path, fresh = write_ticket_once(data_dir, doc)
    summary["ticketed"] = {"issue": issue, "path": str(path), "fresh": fresh,
                           "p_hit": {k: (v or {}).get("p_hit") for k, v in doc["tickets"].items()}}
    return summary


def write_run(data_dir: Path, summary: dict) -> Path:
    path = paper_dir(data_dir) / "runs" / f"{summary['day']}.json"
    _write(path, summary)
    return path


# ── 读数汇总与结账适配器 ──────────────────────────────────────────────────────
def readings(data_dir: Path, *, date_from: str | None = None, date_to: str | None = None,
             model_hash: str | None = None) -> list[dict]:
    """有①读数、停售前出票、模型指纹对得上的结账记录，按停售时刻排序。窗口按停售日（业务日）。"""
    sdir = paper_dir(data_dir) / "settled"
    out = []
    for path in sorted(sdir.glob("*.json")) if sdir.exists() else []:
        rec = json.loads(path.read_text(encoding="utf-8"))
        if rec.get("reading") is None or not rec.get("prospective"):
            continue
        if model_hash and rec.get("model_hash") != model_hash:
            continue
        day = business_day_of(rec["sale_end"])
        if (date_from and day < date_from) or (date_to and day > date_to):
            continue
        out.append(rec)
    return sorted(out, key=lambda r: (r["sale_end"], r["issue"]))


def kappa_of(data_dir: Path, recs: list[dict]) -> float | None:
    """③：在这些期上重拟「非 0 格共同系数」κ（b 一并拟）；>0＝大众仍少买 0 球格。
    不足 5 期返回 None。"""
    if len(recs) < 5:
        return None
    rows = []
    for rec in recs:
        ticket = _read(ticket_path(data_dir, rec["issue"]))
        if ticket is None:
            continue
        rows.append((tables_of(ticket), rec["cells"], rec["log_share_actual"]))
    if len(rows) < 5:
        return None
    return M.fit_nonzero_kappa(rows)[1]


def grade_jq1(data_dir: Path, *, window: dict, falsifier: dict):
    """JQ1 结账：前 n_min 个有效读数（按停售时刻）。

    metric＝100 ×（读数均值 − 冻结基准）；CI 按期重抽（`_boot_mean_ci`，先排序）。
    cost_axis_pp＝100 × κ（③ 非 0 格共同系数，旁读，判决不读它；停不停按原件 stop_rule
    由人照办）。"""
    from nutmeg.decision.rsi_grading import GradeResult, _boot_mean_ci

    ref = float(falsifier["reference_logratio"])
    want_hash = str(falsifier["model_hash"])
    n_min = int(falsifier["n_min"])
    recs = readings(data_dir, date_from=window.get("date_from"), date_to=window.get("date_to"),
                    model_hash=want_hash)[:n_min]
    values = [(float(r["reading"]) - ref) * 100 for r in recs]
    raw = json.dumps([[r["issue"], r["reading"], r["cells"], r["log_share_actual"]] for r in recs],
                     ensure_ascii=False).encode("utf-8")
    kwargs = dict(stratum=str(falsifier.get("stratum") or "jqc"),
                  as_of_policy="paper_ticket_before_sale_end+official_first_prize",
                  inputs_hash=hashlib.sha256(raw).hexdigest(),
                  computed_by="nutmeg.decision.jqc_paper.grade_jq1",
                  selected_keys=tuple(r["issue"] for r in recs))
    if len(values) < 2:
        v = values[0] if values else 0.0
        return GradeResult(n_cum=len(values), metric_value_pp=v, ci_low_pp=v, ci_high_pp=v,
                           cost_axis_pp=None, **kwargs)
    mean, lo, hi = _boot_mean_ci(values)
    kappa = kappa_of(data_dir, recs)
    return GradeResult(n_cum=len(values), metric_value_pp=mean, ci_low_pp=lo, ci_high_pp=hi,
                       cost_axis_pp=None if kappa is None else kappa * 100, **kwargs)


def status(data_dir: Path, *, date_from: str | None = None) -> dict:
    """所有纸面票与结账的一览（含窗口外与没有读数的期）。"""
    tdir = paper_dir(data_dir) / "tickets"
    issues = sorted(p.stem for p in tdir.glob("*.json")) if tdir.exists() else []
    rows = []
    for issue in issues:
        t = _read(ticket_path(data_dir, issue)) or {}
        s = _read(settled_path(data_dir, issue))
        rows.append({"issue": issue, "sale_end": t.get("sale_end"),
                     "created_at": t.get("created_at"), "prospective": t.get("prospective"),
                     "p_hit": {k: (v or {}).get("p_hit")
                               for k, v in (t.get("tickets") or {}).items()},
                     "settled": s is not None,
                     "combo": (s or {}).get("combo"), "reading": (s or {}).get("reading"),
                     "why_no_reading": (s or {}).get("why_no_reading"),
                     "zero_cells": (s or {}).get("zero_cells"),
                     "right": {k: (v or {}).get("right_cells")
                               for k, v in ((s or {}).get("tickets") or {}).items()},
                     "hit": {k: (v or {}).get("hit")
                             for k, v in ((s or {}).get("tickets") or {}).items()}})
    recs = readings(data_dir, date_from=date_from, model_hash=M.model_hash())
    vals = [float(r["reading"]) for r in recs]
    summary = {"n_readings": len(vals),
               "mean_reading": sum(vals) / len(vals) if vals else None,
               "reference": REFERENCE_LOGRATIO,
               "kappa": kappa_of(data_dir, recs)}
    return {"rows": rows, "summary": summary}
