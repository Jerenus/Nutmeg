# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""推荐位：任九高命中形一张、胜负彩大奖形最多两张（宪法 §2 第 3 条，Jun 2026-12-31 签；27001 起）。

票怎么算在 `jackpot_ticket.py`，这里只管把它接进流程：旁车一个字段、首页两行、`packet-check` 两项、
预审与登记的估计奖金、复盘与计数各一行。**不碰**机器初稿、分析链主形、两条路、系统定稿的算法和帽。

旁车顶层 `recommended`（`judgment jackpot-ticket --write` 写，不手填；每次换价重跑）：
{`at`, `price_built_at`, `coef`, `pool` {`sales`, `rollover`, `rollover_known`}, `floor`,
`pool_spent`（写的那天月池用没用完：用完时大奖形合计 ≤¥512）, `caps` {`renjiu`, `sfc_total`, `sfc_slip`},
`renjiu` {`faces`, `notes`, `price`, `p`}, `sfc` [{同上, `prize_min`}]}（`sfc` 空＝没有合格的票，不出）。

- **估计奖金**：一张胜负彩里最热的那个组合全对时，估计的税后一等奖——整张票最低的一个。只用停售前的价；
  同样热度的期之间差得很开，是估计，不是保证。登记时随票存 `diagnosis.prize_estimate`，日后和实际奖金对。
- **计数** `recommend.sfc` / `recommend.rj`：全中的期 / 期，带按价的该中。只认停售前写的旁车；作废场算盖中、该中不重算。
  `recommend.rj` 和 F34 里的按价票 `d0hit.price` 常是同一张，累计跟着 F34 一起遮（逐期照给），免得提前看见。
"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from nutmeg.decision import double_basis as db
from nutmeg.decision import jackpot_ticket as jt
from nutmeg.decision.betslip import ZUCAI_CHANNELS
from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.files import read_json
from nutmeg.decision.zucai_official import VOID

e = html.escape

FROM = 27001
FIELD = "recommended"
SPENT_SFC_YUAN = 512            # 月池用完后大奖形最多两张的合计（宪法 §4「月池」）
RJ_NAME, SFC_NAME = "任九高命中形", "胜负彩大奖形"
COMMAND = "judgment jackpot-ticket --issue {} --write"
PREFIX = "recommend."
SFC, RJ = f"{PREFIX}sfc", f"{PREFIX}rj"
COUNTER_NOTES = {
    SFC: "推荐位·胜负彩大奖形：14 场全中的期 / 期（带按价的该中；27001 起）",
    RJ: "推荐位·任九高命中形：九场全中的期 / 期（带按价的该中；27001 起）",
}


def required(issue) -> bool:
    s = str(issue or "").strip()
    return s.isdigit() and int(s) >= FROM


def pool_spent(data_dir: Path | str, day: str) -> bool:
    """这一天下单，月池是不是已经用完（2026-12-31 及以前没有月池 → 否）。"""
    from nutmeg.decision.bankroll import pool_rules
    from nutmeg.decision.precheck import month_brake

    return pool_rules(day) and bool(month_brake(Path(data_dir), day)["tripped"])


def field(doc: dict, *, at: str, spent: bool, caps: dict) -> dict:
    """`jackpot_ticket.build` 的结果 → 旁车字段。"""
    return {"at": at, **{k: doc[k] for k in ("price_built_at", "coef", "pool", "floor", "renjiu", "sfc")},
            "pool_spent": spent, "caps": caps}


# —— 检查 ————————————————————————————————————————————————————————————

def check_lines(doc, issue, legs_doc: dict, prizes: dict[str, dict]) -> list[str]:
    """`packet-check` 两项：任九高命中形、胜负彩大奖形，各自最多一行。只报不拦。"""
    if not required(issue):
        return []
    run = f"（跑 `{COMMAND.format(issue)}`）"
    if not isinstance(doc, dict):
        return [f"推荐位缺{name}{run}" for name in (RJ_NAME, SFC_NAME)]
    fair = db.fair_of(legs_doc.get("legs"))
    stale = ([f"用的是 {doc.get('price_built_at')} 的价，主价已是 {legs_doc.get('built_at')}，要重算"]
             if doc.get("price_built_at") != legs_doc.get("built_at") else [])
    caps = doc.get("caps") or {}
    rj, sfc = doc.get("renjiu"), doc.get("sfc")
    bad_rj, bad_sfc = list(stale), list(stale)
    if not isinstance(rj, dict) or not rj.get("faces"):
        bad_rj = ["没写"]
    elif rj["price"] > min(caps.get("renjiu") or jt.RENJIU_YUAN, jt.RENJIU_YUAN):
        bad_rj.append(f"¥{rj['price']:,} 超过 ¥{jt.RENJIU_YUAN}")
    if not isinstance(sfc, list):
        bad_sfc = ["没写"]
    elif sfc:
        total = sum(t["price"] for t in sfc)
        limit = SPENT_SFC_YUAN if doc.get("pool_spent") else jt.SFC_TOTAL_YUAN
        if len(sfc) > jt.SFC_TICKETS or total > limit or max(t["price"] for t in sfc) > jt.SFC_SLIP_YUAN:
            bad_sfc.append(f"{len(sfc)} 张合计 ¥{total:,}，超过最多 {jt.SFC_TICKETS} 张、合计 ¥{limit}、每张 ¥{jt.SFC_SLIP_YUAN}")
        if len(sfc) == 2 and jt.overlap(sfc[0]["faces"], sfc[1]["faces"]):
            bad_sfc.append("两张有重复的组合")
        if len(fair) == 14:
            low = min(jt.lowest_prize(t["faces"], fair, jt.pool_estimate(prizes, str(issue))) for t in sfc)
            if low < jt.FLOOR_YUAN:
                bad_sfc.append(f"按现在的价和奖池，最热的组合估计税后一等奖只有 ¥{low:,.0f}，不到 ¥{jt.FLOOR_YUAN:,}")
    return [f"推荐位·{name}：{'；'.join(bad)}{run}" for name, bad in ((RJ_NAME, bad_rj), (SFC_NAME, bad_sfc)) if bad]


# —— 首页两行 ——————————————————————————————————————————————————————————

def render_html(doc, issue, strip, at) -> str:
    """首页最前面的两行。`strip(票面)` 画 14 格，`at(字, 时刻)` 写价刻（和主价刻不同会标红）。"""
    if not required(issue):
        return ""
    head = '<section id="rec"><h2>推荐位：按价算的两种票</h2>'
    if not isinstance(doc, dict):
        return f'{head}<p class="ps-warn">还没算，跑 <code>{e(COMMAND.format(issue))}</code>。</p></section>'
    rj, sfc = doc["renjiu"], doc["sfc"]

    def row(name: str, tickets: list[dict], text: str) -> str:
        body = "".join(strip(t["faces"]) for t in tickets)
        return f'<div class="ps-tk"><b>{e(name)}</b> <span>{e(text)}</span>{body}</div>'

    def odds(p: float) -> str:
        return f"1/{1 / p:,.1f}" if p > 0.01 else f"1/{1 / p:,.0f}"

    if sfc:
        cost = "＋".join(f"¥{t['price']:,}" for t in sfc)
        text = (f"{cost} · 14 场全中 {odds(sum(t['p'] for t in sfc))} · 估计税后一等奖最低 "
                + "、".join(f"¥{t['prize_min']:,.0f}" for t in sfc))
    else:
        text = f"这期没有每个组合都估到 ¥{doc['floor']:,} 的票，不出"
    note = "月池已用完，大奖形按合计 ≤¥512 算。" if doc["pool_spent"] else ""
    known = "" if doc["pool"]["rollover_known"] else "滚入还没公布，按 0 算。"
    return (head + row(RJ_NAME, [rj], f"¥{rj['price']:,} · {rj['notes']} 注 · 九场全中 {odds(rj['p'])}") + row(SFC_NAME, sfc, text)
            + f'<p class="sub">奖金是估计，不是保证。{note}{known}研究不改这两行的面；下面的分析链·主形和按价形只作对照。</p>'
            + at("推荐位的价", doc["price_built_at"]) + "</section>")


# —— 预审与登记 ————————————————————————————————————————————————————————

def prize_estimate(slip, data_dir: Path | str) -> dict | None:
    """一张胜负彩票的估计税后一等奖（停售前的价）。旧规则的票、别的玩法 → None；算不了 → {`missing`: 为什么}。"""
    from nutmeg.decision.bankroll import pool_rules
    from nutmeg.gym.prizes import load_prizes

    if slip.channel != "shengfucai" or not pool_rules(slip.placed_at):
        return None
    zdir = Path(data_dir) / "zucai"
    legs, issue_doc = (read_json(zdir / f"{slip.issue}-{n}.json", {}) or {} for n in ("legs-base", "issue"))
    at, end = parse_bj(legs.get("built_at")), parse_bj(issue_doc.get("sale_deadline"))
    fair = db.fair_of(legs.get("legs"))
    if at is None or end is None or at >= end or len(fair) != 14:
        return {"missing": "没有停售前的 14 场价"}
    try:
        pool = jt.pool_estimate(load_prizes(zdir), str(slip.issue))
    except (jt.JackpotError, OSError) as exc:
        return {"missing": str(exc)[:80]}
    faces = {str(int(n)): f for n, f in slip.faces.items()}
    return {"yuan_min": round(jt.lowest_prize(faces, fair, pool)), "price_built_at": legs["built_at"],
            "coef": jt.coefficients()["version"], **pool, "at": datetime.now(BJ).isoformat(timespec="seconds")}


def estimate_line(est: dict | None) -> str | None:
    if est is None:
        return None
    if "missing" in est:
        return f"估计税后一等奖：没算（{est['missing']}）"
    low = "" if est["yuan_min"] >= jt.FLOOR_YUAN else f"；不到 ¥{jt.FLOOR_YUAN:,}，不是大奖形"
    return (f"估计税后一等奖最低 ¥{est['yuan_min']:,}（最热的组合全对时；{str(est['price_built_at'])[5:16].replace('T', ' ')} 的价，"
            f"是估计，不是保证{'' if est['rollover_known'] else '；滚入没公布按 0'}{low}）")


def is_recommended(slip, data_dir: Path | str) -> bool:
    """这张票的面和旁车推荐位里的一张一格不差。"""
    if slip.channel not in ZUCAI_CHANNELS or not required(slip.issue):
        return False
    side = read_json(Path(data_dir) / "zucai" / f"{slip.issue}-packet.json", {}) or {}
    doc = side.get(FIELD)
    if not isinstance(doc, dict):
        return False
    mine = {str(int(n)): frozenset(f) for n, f in slip.faces.items()}
    tickets = doc["sfc"] if slip.channel == "shengfucai" else [doc["renjiu"]]
    return any(mine == {n: frozenset(f) for n, f in t["faces"].items()} for t in tickets)


# —— 复盘与计数 ————————————————————————————————————————————————————————

def _hit(faces: dict[str, str], results: list[str]) -> bool:
    return all(results[int(n) - 1] == VOID or results[int(n) - 1] in f for n, f in faces.items())


def retro_tickets(issue, doc) -> list[tuple[str, dict | None]]:
    """T6/T7 表里加的行。"""
    if not required(issue):
        return []
    if not isinstance(doc, dict):
        return [("推荐位（旁车没写）", None)]
    return [(f"推荐位·{RJ_NAME}", doc["renjiu"]["faces"]),
            *([(f"推荐位·{SFC_NAME} {i}", t["faces"]) for i, t in enumerate(doc["sfc"], 1)]
              or [(f"推荐位·{SFC_NAME}（没有合格的票，不出）", None)])]


def tallies(issue, doc, results: list[str], *, source: str, sale_deadline=None) -> list[dict]:
    """两种票各一行：全中没有、按价该中多少。停售后才写的不算；没有合格的大奖形那一项不记。"""
    if not required(issue) or len(results) != 14:
        return []
    at, end = (parse_bj(doc.get("at")) if isinstance(doc, dict) else None), parse_bj(sale_deadline)
    if at is None or end is None or at >= end:
        why = "旁车没有推荐位" if at is None else "推荐位不是停售前写的"
        return [{"counter": c, "note": f"缺：{why}，本期不记", "source": source} for c in COUNTER_NOTES]
    out = []
    for counter, tickets in ((SFC, doc["sfc"]), (RJ, [doc["renjiu"]])):
        if not tickets:
            out.append({"counter": counter, "note": "没有合格的票，不出，本期不记", "source": source})
            continue
        p = sum(t["p"] for t in tickets)            # 两张大奖形没有重复的组合，机会直接相加
        note = "；".join(f"¥{t['price']}" + (f" 估计税后最低 ¥{t['prize_min']:,.0f}" if "prize_min" in t else "") for t in tickets)
        out.append({"counter": counter, "hits": int(any(_hit(t["faces"], results) for t in tickets)), "total": 1,
                    "expected": p, "variance": p * (1 - p), "note": note, "source": source})
    return out
