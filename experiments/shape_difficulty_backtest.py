# ruff: noqa: E501  —— 表头与表行是长字符串，拆行只会更难读
"""足彩票形 × 盘面难度回测（2026-12-14，只读分析，不改生产数据、不进账）。

问题（Jun 12-14）：分析包首页改成「①今日盘面难度（连续、细）②按难度给票形建议 + 该形历史成绩
③当日推荐票」。这里给 ①② 的依据：
1. 难度指标：只用出包时可得的信息（市场三面价、档位场数），看哪个最能预测「热门开出场数」与
   「任九 / 胜负彩单注奖金」；
2. 票形统一重放：同一批期、同一份市场价，机械重出每种票形（双排价格最小面、单挑最大面），
   用官方单注奖金结算（我方中奖按 n/(n+k) 稀释；胜负彩一等无人中的期按「当期 64%×70% + 上期滚存」
   估，标「估」）；
3. 按难度分段的命中 / 预期 / 回报率、去最大一注、bootstrap 区间、最大回撤；
4. 难度切换规则的样本外检验（前半段定分位线，后半段读数）。

数据（只读）：`<data>/zucai/official-prizes.json`（26035 起）、`<期>-zgzcw.json`（europeSp 去水；
26035–26135 是 10-07 回取的赛后快照≈收盘价，26136 起是停售前最后一张快照）、`<期>-packet.json`
（26152 起：系统档位、实际出过的并排形）。概率一律取项目函数（`crowd_model.load_observations`、
`white_line.reference`、`zucai_draft.drop_c_reference`），本脚本只做组合与计数。

    uv run python experiments/shape_difficulty_backtest.py \
        --data-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data --out <tables.md> [--json <rows.json>] \
        [--summary-json <data>/reports/<日>-shape-difficulty-summary.json]

2026-12-14 页面接入：P9 的算法移到 `nutmeg/decision/board_difficulty.py`（`log_p9`，这里调用它）；
`--summary-json` 落一份小 JSON 给分析包首页读——150 期的 log P9、§1c 回归、三分位切点、各票形
的全样本成绩（中/期、ROI、去最大一注）。页面只读它，不在页上重算。
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from nutmeg.decision.board_difficulty import log_p9
from nutmeg.decision.crowd_model import IssueObs, load_observations
from nutmeg.decision.tier_edge import TIER_LINE
from nutmeg.decision.white_line import ratio as wl_ratio
from nutmeg.decision.white_line import reference as white_line_reference
from nutmeg.decision.zucai_draft import drop_c_reference
from nutmeg.gym.prizes import load_prizes

VOID = "*"
PRICE = 2
SLIP_CAP = 520          # 常设单票上限（12-07）
ISSUE_CAP = 1000        # 常设每期上限
TAX_LINE, TAX = 10_000, 0.20     # 单注 >¥1 万按 20% 代扣（税后列）
SFC_FIRST_SHARE, SFC_SECOND_SHARE, PAYOUT = 0.70, 0.30, 0.64
SFC_NOTE_MAX = 5_000_000
BOOTS = 2000


# ───────────────────────── 板面与难度 ─────────────────────────

def mp(m) -> float:
    return max(m.p.values())


def order(m) -> list[str]:
    return sorted(m.p, key=lambda k: (-m.p[k], "310".index(k)))


def top2(m) -> str:
    o = order(m)[:2]
    return "".join(c for c in "310" if c in o)


def entropy(m) -> float:
    return -sum(q * math.log(q) for q in m.p.values() if q > 0)


def tier(p: float) -> str:
    for name, line in (("A", TIER_LINE["A"]), ("B", TIER_LINE["B"]), ("b", TIER_LINE["b"]),
                       ("C", TIER_LINE["C"])):
        if p >= line - 1e-9:
            return name
    return "D"


def metrics(o: IssueObs) -> dict:
    ps = sorted((mp(m) for m in o.board), reverse=True)
    tiers = [tier(p) for p in ps]
    top9 = sorted(o.board, key=lambda m: -mp(m))[:9]
    return {
        "ef14": sum(ps),                                   # 14 场热门期望开出数
        "lfav14": sum(math.log(p) for p in ps),            # 价格最大面连乘（log）
        "lfav9": log_p9(m.p for m in o.board),             # 最强 9 场最大面连乘（log）
        "lcov9": sum(math.log(sum(sorted(m.p.values())[1:])) for m in top9),   # 9 场全双覆盖连乘
        "H14": sum(entropy(m) for m in o.board),           # 熵和＝市场意外度 S 的期望
        "p9th": ps[8],
        "nA": tiers.count("A"), "nAB": tiers.count("A") + tiers.count("B"),
        "nABb": sum(t in "ABb" for t in tiers), "nD": tiers.count("D"),
        "n3x25": sum(min(m.p.values()) >= 0.25 for m in o.board),
    }


METRIC_CN = {
    "ef14": "热门期望开出数 Σmaxp（14 场）", "lfav14": "最大面连乘 log Πmaxp（14 场）",
    "lfav9": "最强 9 场最大面连乘 log", "lcov9": "最强 9 场全双覆盖连乘 log",
    "H14": "熵和 ΣH（=E[意外度]）", "p9th": "第 9 强场最大面", "nA": "nA（≥80）",
    "nAB": "nA+nB（≥65）", "nABb": "nA+nB+nb（≥57）", "nD": "nD（<45）",
    "n3x25": "三面都 ≥25% 场数",
}


def realized(o: IssueObs, row: dict) -> dict:
    fav = [o.results[m.no - 1] == order(m)[0] for m in o.board if o.results[m.no - 1] != VOID]
    rj = row["renjiu"]
    s2 = row.get("sfc_second") or {}
    s1 = row.get("sfc_first") or {}
    sale_rj = row.get("sale_amount_rj") or 0
    return {"fav_open": sum(fav), "S": o.s, "log_rj": math.log(rj["stake_amount"]),
            "rj_norm": math.log(rj["stake_amount"] / sale_rj * 1e7) if sale_rj else None,
            "log_sfc2": math.log(s2["stake_amount"]) if s2.get("stake_amount") else None,
            "log_sfc1": math.log(s1["stake_amount"]) if s1.get("stake_count") else None}


# ───────────────────────── 票与结算 ─────────────────────────

@dataclass
class Ticket:
    channel: str                    # renjiu | sfc
    faces: dict[int, str]           # 场号 → 面码（"3"/"31"/"310"）
    mult: int = 1

    @property
    def notes(self) -> int:
        return math.prod(len(f) for f in self.faces.values())

    @property
    def cost(self) -> int:
        return PRICE * self.notes * self.mult


@dataclass
class Rec:
    issue: str
    cost: float
    pay: float
    pay_tax: float
    hit: bool
    pw: float
    est: bool = False               # 奖金含估算（胜负彩一等无人中）
    skipped: bool = False
    shape: str = ""
    extra: dict = field(default_factory=dict)


def _diluted(row_level: dict, k: int, fallback_pot: float | None) -> tuple[float, bool]:
    """我方 k 注中同一奖级时每注拿多少：官方 n 注时按 n/(n+k) 稀释；n=0 用 fallback 池估。"""
    n = row_level.get("stake_count") or 0
    if n > 0:
        return row_level["stake_amount"] * n / (n + k), False
    if fallback_pot is None:
        return 0.0, True
    return min(SFC_NOTE_MAX, fallback_pot / k), True


def settle(t: Ticket, o: IssueObs, row: dict, prev_pool: float) -> Rec:
    res = o.results
    p = {m.no: m.p for m in o.board}
    pw = math.prod(sum(p[no][c] for c in fs) for no, fs in t.faces.items())
    cover = {no: (res[no - 1] == VOID) or (res[no - 1] in fs) for no, fs in t.faces.items()}
    # 每腿「对的选项数 / 错的选项数」
    good = {no: (len(fs) if res[no - 1] == VOID else int(res[no - 1] in fs))
            for no, fs in t.faces.items()}
    bad = {no: len(fs) - good[no] for no, fs in t.faces.items()}
    pay = pay_tax = 0.0
    est = False
    if t.channel == "renjiu":
        k = math.prod(good.values()) * t.mult
        hit = k > 0
        if hit:
            per, _ = _diluted(row["renjiu"], k, None)
            pay = per * k
            pay_tax = (per * (1 - TAX) if per > TAX_LINE else per) * k
    else:
        sale = row.get("sale_amount_sfc") or 0
        k1 = math.prod(good.values()) * t.mult
        k2 = sum(bad[i] * math.prod(good[j] for j in t.faces if j != i) for i in t.faces) * t.mult
        hit = k1 > 0 or k2 > 0
        for level, k, pot in (("sfc_first", k1, sale * PAYOUT * SFC_FIRST_SHARE + prev_pool),
                              ("sfc_second", k2, sale * PAYOUT * SFC_SECOND_SHARE)):
            if k <= 0:
                continue
            per, e = _diluted(row.get(level) or {}, k, pot)
            est = est or e
            pay += per * k
            pay_tax += (per * (1 - TAX) if per > TAX_LINE else per) * k
        hit = k1 > 0      # 「中」只算一等；二等奖金照计入派奖
    return Rec(o.issue, t.cost, pay, pay_tax, hit, pw, est, extra={"cover": sum(cover.values())})


# ───────────────────────── 票形生成器（全部机械） ─────────────────────────

def ranked(o: IssueObs):
    return sorted(o.board, key=lambda m: (-mp(m), m.no))


def renjiu_sd(s: int, d: int, single_by: str = "maxp", mult: int = 1, packs: int = 0):
    """9 场：选最强 9 场（A→B→b→C，D 先丢）；单 s 场（按最大面或 p1/(p1+p2) 挑）；
    包 packs 场＝9 场里最大面最低的几场（与 10-12 回测 `fixed` 同口径）；其余双。"""
    assert s + d + packs == 9

    def make(o: IssueObs) -> Ticket | None:
        nine = ranked(o)[:9]
        key = (lambda m: -mp(m)) if single_by == "maxp" else \
            (lambda m: -wl_ratio({"home": m.p["3"], "draw": m.p["1"], "away": m.p["0"]})[2])
        singles = {m.no for m in sorted(nine, key=key)[:s]}
        rest = [m for m in nine if m.no not in singles]
        full = {m.no for m in sorted(rest, key=lambda m: (mp(m), -m.no))[:packs]}
        return Ticket("renjiu", {m.no: (order(m)[0] if m.no in singles else "310" if m.no in full
                                        else top2(m)) for m in nine}, mult)
    return make


def sfc_sd(s: int, packs: int = 0, mult: int = 1):
    """14 场：最强 s 场单、最弱 packs 场包、其余双。"""
    def make(o: IssueObs) -> Ticket:
        r = ranked(o)
        faces = {}
        for i, m in enumerate(r):
            faces[m.no] = order(m)[0] if i < s else ("310" if i >= 14 - packs else top2(m))
        return Ticket("sfc", faces, mult)
    return make


def legs_of(o: IssueObs) -> dict:
    return {str(m.no): {"belief": {"home": m.p["3"], "draw": m.p["1"], "away": m.p["0"]},
                        "raw": {}, "name": f"{m.home}-{m.away}"} for m in o.board}


def white_line(channel: str, budget: int):
    def make(o: IssueObs) -> Ticket | None:
        ref = white_line_reference(legs_of(o), channel="renjiu" if channel == "renjiu"
                                   else "shengfucai", cap_yuan=budget)
        if ref is None:
            return None
        return Ticket(channel, {int(k): v for k, v in ref["faces"].items()})
    return make


def drop_c(cap: int = SLIP_CAP):
    def make(o: IssueObs) -> Ticket | None:
        ref = drop_c_reference(legs_of(o), channel="renjiu", cap_yuan=cap)
        return None if ref is None else Ticket("renjiu", {int(k): v for k, v in ref["faces"].items()})
    return make


def dictionary_mech():
    """字典板型（市场档位、不看许可）：热 4单5双 / 半热 3单6双 / 冷 2单7双。"""
    def make(o: IssueObs) -> Ticket | None:
        m = metrics(o)
        s = 4 if (m["nA"] >= 3 or m["nAB"] >= 5) else 3 if m["nAB"] >= 3 else 2
        return renjiu_sd(s, 9 - s, single_by="ratio")(o)
    return make


# ───────────────────────── 汇总 ─────────────────────────

def summarize(recs: list[Rec], rng: random.Random) -> dict:
    live = [r for r in recs if not r.skipped]
    if not live:
        return {"n": 0}
    cost = sum(r.cost for r in live)
    pay = sum(r.pay for r in live)
    pay_tax = sum(r.pay_tax for r in live)
    top = max(r.pay for r in live)
    boots = []
    for _ in range(BOOTS):
        smp = [rng.choice(live) for _ in live]
        c = sum(r.cost for r in smp)
        boots.append((sum(r.pay for r in smp) - c) / c)
    boots.sort()
    eq, peak, mdd = 0.0, 0.0, 0.0
    for r in sorted(live, key=lambda r: r.issue):
        eq += r.pay - r.cost
        peak = max(peak, eq)
        mdd = max(mdd, peak - eq)
    prizes = sorted(r.pay for r in live if r.hit)
    return {"n": len(live), "skip": len(recs) - len(live), "cost": cost, "cost_mean": cost / len(live),
            "hits": sum(r.hit for r in live), "exp_hits": sum(r.pw for r in live),
            "paid": sum(r.pay > 0 for r in live),
            "roi": (pay - cost) / cost, "roi_tax": (pay_tax - cost) / cost,
            "roi_ex_top": (pay - top - cost) / cost,
            "ci": (boots[int(BOOTS * .025)], boots[int(BOOTS * .975) - 1]),
            "p_roi_pos": sum(b > 0 for b in boots) / BOOTS,
            "mdd": mdd, "net": pay - cost, "top": top,
            "med_prize": statistics.median(prizes) if prizes else 0.0,
            "est": sum(r.est for r in live)}


def pct(x: float) -> str:
    return f"{x * 100:+.0f}%"


def money(x: float) -> str:
    return f"¥{x:,.0f}"


def spearman(xs: list[float], ys: list[float]) -> float:
    def rk(v):
        idx = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[idx[j + 1]] == v[idx[i]]:
                j += 1
            for t in range(i, j + 1):
                r[idx[t]] = (i + j) / 2
            i = j + 1
        return r
    a, b = rk(xs), rk(ys)
    return statistics.correlation(a, b)


def rho_ci(xs, ys, rng) -> tuple[float, float, float]:
    rho = spearman(xs, ys)
    n = len(xs)
    bs = []
    for _ in range(1000):
        ii = [rng.randrange(n) for _ in range(n)]
        try:
            bs.append(spearman([xs[i] for i in ii], [ys[i] for i in ii]))
        except statistics.StatisticsError:
            continue
    bs.sort()
    return rho, bs[int(len(bs) * .025)], bs[int(len(bs) * .975) - 1]


def _meta(name: str) -> dict:
    """票形名 → 首页对形用的结构（通道、单双包、倍数、种类），由名字机械解析。"""
    import re

    channel = "renjiu" if name.startswith("R-") else "sfc"
    mult = int(m.group(1)) if (m := re.search(r"×(\d+)", name)) else 1
    if "白防线" in name:
        return {"channel": channel, "kind": "white_line", "mult": mult,
                "budget": int(re.search(r"¥(\d+)", name).group(1))}
    if "丢光C" in name:
        cap = re.search(r"帽(\d+)", name)
        return {"channel": channel, "kind": "drop_c", "mult": mult, "cap": int(cap.group(1)) if cap else None}
    if "字典" in name:
        return {"channel": channel, "kind": "dictionary", "mult": mult}
    shape = re.search(r"(\d+)单(\d+)双(?:(\d+)包)?", name)
    kind = "ratio" if "比值" in name else "plain"
    return {"channel": channel, "kind": kind, "mult": mult, "singles": int(shape.group(1)),
            "doubles": int(shape.group(2)), "packs": int(shape.group(3) or 0)}


# ───────────────────────── 细分档与版型建议（2026-12-15） ─────────────────────────

FINE_NAMES = {7: ("极难", "很难", "偏难", "中", "偏易", "很易", "极易")}
FINE_SHOW = ("R-9单0双(¥2·任九单式)", "R-2单7双", "R-白防线(¥256)", "R-1单8双", "R-2单6双1包(¥384)",
             "R-3单6双", "R-4单5双", "R-2单7双×3(¥768)", "R-4单5双×12(¥768)",
             "S-14单0双(¥2·14场单式)", "S-7单7双(¥256)", "S-6单8双(¥512)", "S-6单7双1包(¥768)")
MAIN_BASE = "R-2单7双"
MAIN_ALTS = ("R-白防线(¥256)", "R-1单8双", "R-2单6双1包(¥384)", "R-3单6双", "R-4单5双")
MULT_SHAPE = "R-2单7双×3(¥768)"
SFC_SHAPES = ("S-14单0双(¥2·14场单式)", "S-7单7双(¥256)", "S-6单8双(¥512)", "S-6单7双1包(¥768)")
# 版型建议的判据（事前写定，2026-12-15 默认值，未另行回测）：
SWITCH_CI_LO = 0.0       # 换主形：同档配对 ΔROI（该形 − 2单7双）95% 区间下界 > 0，且去最大一注后也更好
MULT_MIN_HITS = 5        # 倍投：主形在本档去掉最大一注后 ROI > 0，且本档中 ≥5 次
SFC_MIN_HITS = 2         # 冲 14 场：本档某个 ≤帽的 14 场形一等 ≥2 次且 ROI > 0
VALUE_HI, VALUE_LO = 1.5, 0.67   # 分析价值：本档中位 P9 按 §1c 回归换算的单注奖金 ÷ 全样本中位，≥1.5 高、<0.67 低


def _fine_name(n: int, b: int) -> str:
    return FINE_NAMES.get(n, tuple(f"第 {k + 1} 档" for k in range(n)))[b]


def _paired_delta(recs: dict, name: str, pool: set, rng: random.Random) -> tuple[float, float, float]:
    """同一批期里（该形 − 2单7双）的 ROI 差与配对 bootstrap 95% 区间。"""
    base = {r.issue: r for r in recs[MAIN_BASE]}
    pairs = [(r, base[r.issue]) for r in recs[name] if not r.skipped and r.issue in pool]
    if not pairs:
        return float("nan"), float("nan"), float("nan")

    def d(pp):
        c1 = sum(a.cost for a, _ in pp)
        c0 = sum(b.cost for _, b in pp)
        return (sum(a.pay for a, _ in pp) - c1) / c1 - (sum(b.pay for _, b in pp) - c0) / c0
    bs = sorted(d([rng.choice(pairs) for _ in pairs]) for _ in range(BOOTS))
    return d(pairs), bs[int(BOOTS * .025)], bs[int(BOOTS * .975) - 1]


def fine_band_section(w, args, issues, M, R, prizes, recs, by_issue, prev_pool, rng,
                      quant_cuts, band_of, fit) -> dict:
    """§2f：按 P9 分位切成 N 档，每档给分位区间、P9 区间、历史命中频率、奖金量级、各票形机械重放，
    再按上面事前写定的判据给版型建议；最后做「按档择形」的样本外检验。返回写进小 JSON 的 `bands`。"""
    key, n = args.band_key, args.fine_bands
    cuts = quant_cuts(key, n)
    band = {i: band_of(M[i][key], cuts) for i in issues}
    all_med = statistics.median(prizes[i]["renjiu"]["stake_amount"] for i in issues)
    names = [x for x in FINE_SHOW if x in recs]
    w(f"### 2f 细分 {n} 档（{METRIC_CN[key]} 的 {n} 分位，切点 "
      + " / ".join(f"{c:.2f}＝{math.exp(c):.2%}" for c in cuts) + "）\n")
    w("| 档 | 期数 | 分位 | P9 区间 | 9 热门全开 | 热门开出 均/预期 | 任九单注 中位 [四分位] | 单注 >¥1万 | 2单7双 中/期 | 中时奖金中位 |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    items = []
    for b in range(n):
        ii = [i for i in issues if band[i] == b]
        rj = sorted(prizes[i]["renjiu"]["stake_amount"] for i in ii)
        lo, hi = min(M[i][key] for i in ii), max(M[i][key] for i in ii)
        pred = math.exp(fit.intercept + fit.slope * statistics.median(M[i][key] for i in ii))
        ratio = pred / all_med
        per = {}
        for name in names:
            s = summarize([r for r in recs[name] if band[r.issue] == b], rng)
            per[name] = {k: s.get(k) for k in ("n", "hits", "exp_hits", "cost_mean", "roi",
                                                "roi_ex_top", "med_prize")}
            per[name]["ci"] = list(s["ci"]) if s.get("n") else None
        nine = per.get("R-9单0双(¥2·任九单式)") or {}
        base = per[MAIN_BASE]
        item = {"rank": b + 1, "name": _fine_name(n, b), "n": len(ii),
                "pct": [round(100 * b / n, 1), round(100 * (b + 1) / n, 1)],
                "log_p9": [lo, hi], "p9": [math.exp(lo), math.exp(hi)],
                "nine_all": [nine.get("hits"), nine.get("n")],
                "fav_open": statistics.mean(R[i]["fav_open"] for i in ii),
                "fav_exp": statistics.mean(M[i]["ef14"] for i in ii),
                "prize_med": statistics.median(rj), "prize_q": [rj[len(rj) // 4], rj[(3 * len(rj)) // 4]],
                "big": sum(x > 10000 for x in rj), "shapes": per}
        w(f"| {b + 1} {item['name']} | {len(ii)} | {item['pct'][0]:.0f}–{item['pct'][1]:.0f}% | "
          f"{math.exp(lo):.2%}–{math.exp(hi):.2%} | {nine.get('hits')}/{nine.get('n')} | "
          f"{item['fav_open']:.2f}/{item['fav_exp']:.2f} | {money(item['prize_med'])} "
          f"[{money(item['prize_q'][0])}–{money(item['prize_q'][1])}] | {item['big']} | "
          f"{base['hits']}/{base['n']} | {money(base['med_prize'])} |")
        # 版型建议（判据见模块常量）
        pool = set(ii)
        best, best_val, switch = None, None, None
        for alt in (x for x in MAIN_ALTS if x in recs):
            d, dlo, _ = _paired_delta(recs, alt, pool, rng)
            ex = per.get(alt, {}).get("roi_ex_top")
            if best_val is None or (ex is not None and ex > best_val):
                best, best_val = alt, ex
            if dlo > SWITCH_CI_LO and ex is not None and ex > base["roi_ex_top"]:
                switch = alt if switch is None or ex > per[switch]["roi_ex_top"] else switch
        main = switch or MAIN_BASE
        mult_ok = (per[main]["roi_ex_top"] or -1) > 0 and (per[main]["hits"] or 0) >= MULT_MIN_HITS
        sfc = [(x, per[x]) for x in SFC_SHAPES if x in per]
        sfc_hits = {x: v["hits"] for x, v in sfc}
        sfc_ok = [x for x, v in sfc if v["hits"] >= SFC_MIN_HITS and v["roi"] > 0]
        item["advice"] = {
            "main": main, "switched": bool(switch),
            "best_alt": best, "best_alt_ex_top": best_val,
            "mult": "×3 ¥768" if mult_ok else None,
            "sfc": sfc_ok[0] if sfc_ok else None, "sfc_hits": sfc_hits,
            "sfc_exp": {x: v["exp_hits"] for x, v in sfc},
            "analysis": "高" if ratio >= VALUE_HI else "低" if ratio < VALUE_LO else "中",
            "pred_prize": pred,
        }
        items.append(item)
    w(f"\n9 热门全开＝任九单式（最强 9 场各押最大面，¥2）9/9 的期数。全样本任九单注中位 {money(all_med)}。\n")
    w("各档票形机械重放（中/期 · 预期 · ROI · 去最大一注）：\n")
    w("| 票形 | " + " | ".join(f"{x['rank']} {x['name']}" for x in items) + " |")
    w("|---" * (n + 1) + "|")
    for name in names:
        cells = []
        for x in items:
            s = x["shapes"][name]
            cells.append("—" if not s["n"] else f"{s['hits']}/{s['n']} · {s['exp_hits']:.1f} · "
                         f"{pct(s['roi'])} · {pct(s['roi_ex_top'])}")
        w(f"| {name} | " + " | ".join(cells) + " |")
    w("\n版型建议（判据事前写定：换主形要同档配对 ΔROI 区间下界 >0 且去最大一注后更好；倍投要主形去最大后 ROI>0 且本档中 ≥5 次；"
      f"冲 14 场要某个 ≤帽的 14 场形本档一等 ≥2 次且 ROI>0；分析价值＝本档中位 P9 按 §1c 回归换算的单注奖金 ÷ 全样本中位，"
      f"≥{VALUE_HI} 高、<{VALUE_LO} 低、其余中——中一次能拿多少，是描述不是回测出的研究价值）：\n")
    w("| 档 | 任九主形 | 样本内去最大最好的形（不够换形的证据时只列出） | 倍投 | 14 场（单式/复式） | 分析价值 |")
    w("|---|---|---|---|---|---|")
    for x in items:
        a = x["advice"]
        sfc_txt = (f"冲：{a['sfc']}" if a["sfc"] else "不冲（一等 " + "、".join(
            f"{k.split('(')[0][2:]} {v}/{x['n']}（预期 {a['sfc_exp'][k]:.2f}）" for k, v in a["sfc_hits"].items()) + "）")
        w(f"| {x['rank']} {x['name']} | {a['main']}{'（换形）' if a['switched'] else ''} | "
          f"{a['best_alt']} 去最大 {pct(a['best_alt_ex_top'])}（2单7双 {pct(x['shapes'][MAIN_BASE]['roi_ex_top'])}） | "
          f"{a['mult'] or '不倍投'} | {sfc_txt} | {a['analysis']}（回归单注 {money(a['pred_prize'])}） |")
    # 样本外：前半定切点并按档挑形（按去最大 ROI 最好的那形），后半照挑的形打
    half = len(issues) // 2
    first, second = issues[:half], issues[half:]
    cuts_in = quant_cuts(key, n, first)
    pick = {}
    for b in range(n):
        pool = [i for i in first if band_of(M[i][key], cuts_in) == b]
        cand = [MAIN_BASE, *(x for x in MAIN_ALTS if x in recs)]
        scored = [(summarize([r for r in recs[c] if r.issue in set(pool)], rng), c) for c in cand]
        pick[b] = max(scored, key=lambda t: (t[0]["roi_ex_top"] if t[0]["n"] else -9, t[1] == MAIN_BASE))[1]
    idx = {c: {r.issue: r for r in recs[c]} for c in recs}
    chosen = [idx[pick[band_of(M[i][key], cuts_in)]][i] for i in second]
    fixed = [idx[MAIN_BASE][i] for i in second]
    a, f = summarize(chosen, rng), summarize(fixed, rng)
    w(f"\n样本外（前 {half} 期 {first[0]}–{first[-1]} 定 {n} 分位切点、每档挑去最大 ROI 最好的任九形；"
      f"后 {len(second)} 期 {second[0]}–{second[-1]} 照挑的形打）：按档择形 {a['hits']} 中 · ROI {pct(a['roi'])} "
      f"[{pct(a['ci'][0])}, {pct(a['ci'][1])}] · 去最大 {pct(a['roi_ex_top'])}；每期 2单7双 {f['hits']} 中 · ROI "
      f"{pct(f['roi'])} [{pct(f['ci'][0])}, {pct(f['ci'][1])}] · 去最大 {pct(f['roi_ex_top'])}。"
      f"挑出的形：" + "；".join(f"{b + 1} {pick[b]}" for b in range(n)) + "。\n")
    return {"n_bands": n, "metric": "log P9", "cuts": cuts, "items": items,
            "rules": {"switch": "同档配对 ΔROI（该形−2单7双）95% 区间下界 >0 且去最大一注后 ROI 更好",
                      "mult": f"主形本档去最大一注后 ROI >0 且中 ≥{MULT_MIN_HITS} 次 → ×3（¥768，单票帽内）",
                      "sfc": f"某个 ≤帽的 14 场形本档一等 ≥{SFC_MIN_HITS} 次且 ROI >0",
                      "analysis": f"本档中位 P9 按回归换算的单注奖金 ÷ 全样本中位：≥{VALUE_HI} 高、<{VALUE_LO} 低、其余中"
                                  "（描述中一次能拿多少，不是回测出的研究价值）"},
            "oos": {"first": [first[0], first[-1]], "second": [second[0], second[-1]],
                    "picked": {str(b + 1): pick[b] for b in range(n)},
                    "by_band": {k: a[k] for k in ("hits", "roi", "roi_ex_top")} | {"ci": list(a["ci"])},
                    "fixed": {k: f[k] for k in ("hits", "roi", "roi_ex_top")} | {"ci": list(f["ci"])}},
            "all_median_prize": all_med}


# ───────────────────────── 主流程 ─────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=".nutmeg-data")
    ap.add_argument("--out", required=True)
    ap.add_argument("--json")
    ap.add_argument("--summary-json", help="首页读的小 JSON（P9 参考分布、回归、各票形成绩）")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--slip-cap", type=int, default=SLIP_CAP,
                    help="单票帽（元）；≥800 时追加 ¥520–800 之间的票形与 ¥768 同额比较（12-14 Jun 改帽）")
    ap.add_argument("--band-key", default="lfav9", help="分段用的难度指标（默认最强 9 场热门连乘）")
    ap.add_argument("--fine-bands", type=int, default=0,
                    help="细分档数（2026-12-15 Jun：难度要分得细、每档给版型建议；按 P9 分位等分，0＝不出）")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    zdir = Path(args.data_dir) / "zucai"
    prizes = load_prizes(zdir)
    obs = load_observations(zdir)
    issues = [o.issue for o in obs]
    prev_pool = {i: (prizes[issues[k - 1]].get("pool_after") or 0.0) if k else 0.0
                 for k, i in enumerate(issues)}
    M = {o.issue: metrics(o) for o in obs}
    R = {o.issue: realized(o, prizes[o.issue]) for o in obs}
    out: list[str] = []
    w = out.append

    w(f"样本：{len(obs)} 期（{issues[0]}–{issues[-1]}），官方奖金与 zgzcw 板面齐全的全部期。")
    snaps = {i: json.load(open(zdir / f"{i}-zgzcw.json"))["snapshots"] for i in issues}
    pre = [i for i in issues if snaps[i][-1]["fetched_at"][:19]
           < prizes[i]["sale_end"].replace(" ", "T")]
    w(f"价格口径：停售前快照 {len(pre)} 期（{pre[0]}–{pre[-1]}）；其余 {len(issues) - len(pre)} 期为"
      f"赛后回取的 europeSp（≈收盘价）。\n")

    # ── 1. 难度指标分辨力 ──
    w("### 1a 难度指标 × 结果（Spearman ρ，按期 bootstrap 95% 区间，n=150）\n")
    w("| 指标 | ×热门开出数 | ×log 任九单注 | ×log 任九单注/销量 | ×log 胜负彩二等 |")
    w("|---|---|---|---|---|")
    targets = [("fav_open", None), ("log_rj", None), ("rj_norm", None), ("log_sfc2", None)]
    rho_table = {}
    for key in METRIC_CN:
        cells = []
        for t, _ in targets:
            pairs = [(M[i][key], R[i][t]) for i in issues if R[i][t] is not None]
            r, lo, hi = rho_ci([a for a, _ in pairs], [b for _, b in pairs], rng)
            rho_table[(key, t)] = (r, lo, hi, len(pairs))
            cells.append(f"{r:+.2f} [{lo:+.2f}, {hi:+.2f}]")
        w(f"| {METRIC_CN[key]} | " + " | ".join(cells) + " |")
    pairs = [(R[i]["S"], R[i]["log_rj"]) for i in issues]
    w(f"\n对照（事后量，非出包可得）：实现意外度 S × log 任九单注 ρ="
      f"{spearman([a for a, _ in pairs], [b for _, b in pairs]):+.2f}；"
      f"热门开出数 × log 任九单注 ρ="
      f"{spearman([R[i]['fav_open'] for i in issues], [R[i]['log_rj'] for i in issues]):+.2f}。\n")

    # 线性解释度（单变量 OLS R²）
    def r2(xkey, ykey):
        xs = [M[i][xkey] for i in issues if R[i][ykey] is not None]
        ys = [R[i][ykey] for i in issues if R[i][ykey] is not None]
        return statistics.correlation(xs, ys) ** 2
    w("单变量线性 R²（log 任九单注）：" + "，".join(
        f"{METRIC_CN[k].split('（')[0]} {r2(k, 'log_rj'):.3f}" for k in METRIC_CN) + "\n")

    # 指标两两相关（冗余度）
    keys5 = ("ef14", "lfav9", "H14", "nAB", "nD")
    w("指标两两 Spearman ρ（看冗余）：\n")
    w("| | " + " | ".join(METRIC_CN[k].split("（")[0] for k in keys5) + " |")
    w("|---" * (len(keys5) + 1) + "|")
    for a in keys5:
        w(f"| {METRIC_CN[a].split('（')[0]} | " + " | ".join(
            f"{spearman([M[i][a] for i in issues], [M[i][b] for i in issues]):+.2f}" for b in keys5) + " |")
    w("")

    # 难度 → 奖金的连续映射（OLS：log 任九单注 ~ 指标；按分位点给中位与 80% 区间）
    bk = args.band_key
    xs = [M[i][bk] for i in issues]
    ys = [R[i]["log_rj"] for i in issues]
    lr = statistics.linear_regression(xs, ys)
    sd = statistics.stdev([y - (lr.intercept + lr.slope * x) for x, y in zip(xs, ys, strict=True)])
    w(f"### 1c 连续映射：log 任九单注 = {lr.intercept:.2f} + {lr.slope:.3f}×{METRIC_CN[bk]}"
      f"（残差 sd {sd:.2f}，n={len(xs)}）\n")
    w("| 指标分位 | 指标值 | 换成概率 | 预测单注中位 | 80% 区间 | 同分位±10 的实际中位（期数） |")
    w("|---|---|---|---|---|---|")
    xs_sorted = sorted(xs)
    for q in (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95):
        x = xs_sorted[int(q * (len(xs) - 1))]
        mu = lr.intercept + lr.slope * x
        lo_x, hi_x = xs_sorted[max(0, int((q - .1) * len(xs)))], xs_sorted[min(len(xs) - 1, int((q + .1) * len(xs)))]
        near = [prizes[i]["renjiu"]["stake_amount"] for i in issues if lo_x <= M[i][bk] <= hi_x]
        prob = f"{math.exp(x):.2%}" if bk.startswith("l") else "—"
        w(f"| P{int(q * 100)} | {x:.2f} | {prob} | {money(math.exp(mu))} | "
          f"{money(math.exp(mu - 1.2816 * sd))}–{money(math.exp(mu + 1.2816 * sd))} | "
          f"{money(statistics.median(near))}（{len(near)}） |")
    w("")

    # 两变量：主指标 + nD（宽度）能多解释多少
    def ols_r2(cols):
        n = len(issues)
        X = [[1.0] + [M[i][c] for c in cols] for i in issues]
        k = len(X[0])
        xtx = [[sum(X[r][a] * X[r][b] for r in range(n)) for b in range(k)] for a in range(k)]
        xty = [sum(X[r][a] * ys[r] for r in range(n)) for a in range(k)]
        aug = [row[:] + [v] for row, v in zip(xtx, xty, strict=True)]
        for c in range(k):                      # 高斯消元
            piv = max(range(c, k), key=lambda r: abs(aug[r][c]))
            aug[c], aug[piv] = aug[piv], aug[c]
            for r in range(k):
                if r != c:
                    f = aug[r][c] / aug[c][c]
                    aug[r] = [x - f * y for x, y in zip(aug[r], aug[c], strict=True)]
        beta = [aug[c][k] / aug[c][c] for c in range(k)]
        my = statistics.fmean(ys)
        sse = sum((ys[r] - sum(beta[c] * X[r][c] for c in range(k))) ** 2 for r in range(n))
        return 1 - sse / sum((y - my) ** 2 for y in ys)
    w("多变量 R²（log 任九单注，OLS）：" + "，".join(
        f"{'+'.join(cols)} {ols_r2(cols):.3f}"
        for cols in ([bk], ["H14"], [bk, "nD"], [bk, "nAB"], [bk, "H14"])) + "\n")

    # ── 1b 分组表 ──
    def quant_cuts(key, q, pool=issues):
        v = sorted(M[i][key] for i in pool)
        return [v[int(len(v) * k / q)] for k in range(1, q)]

    def band_of(x, cuts):
        return sum(x >= c for c in cuts)

    for key, q in (("ef14", 5), ("H14", 5), ("lfav9", 5), ("nAB", None)):
        if q:
            cuts = quant_cuts(key, q)
            label = f"五分位（切点 {', '.join(f'{c:.2f}' for c in cuts)}；{'低=易' if key in ('H14', 'nD', 'n3x25') else '低=难'}）"
            groups = {}
            for i in issues:
                groups.setdefault(band_of(M[i][key], cuts), []).append(i)
        else:
            label = "按场数"
            groups = {}
            for i in issues:
                g = min(M[i][key], 4)
                groups.setdefault(g, []).append(i)
        w(f"### 1b {METRIC_CN[key]} 分组 — {label}\n")
        w("| 组 | 期数 | 指标区间 | 热门开出 均 | 热门期望 均 | 任九单注 中位 | 四分位 | 胜负彩二等 中位 | 任九单注 >¥1万 期数 |")
        w("|---|---|---|---|---|---|---|---|---|")
        for g in sorted(groups):
            ii = groups[g]
            rj = sorted(prizes[i]["renjiu"]["stake_amount"] for i in ii)
            s2 = sorted(prizes[i]["sfc_second"]["stake_amount"] for i in ii
                        if prizes[i]["sfc_second"]["stake_count"])
            lo_v, hi_v = min(M[i][key] for i in ii), max(M[i][key] for i in ii)
            gname = (f"Q{g + 1}" if q else (f"{g}" if g < 4 else "≥4"))
            w(f"| {gname} | {len(ii)} | {lo_v:.2f}–{hi_v:.2f} | "
              f"{statistics.mean(R[i]['fav_open'] for i in ii):.2f} | "
              f"{statistics.mean(M[i]['ef14'] for i in ii):.2f} | {money(statistics.median(rj))} | "
              f"{money(rj[len(rj) // 4])}–{money(rj[(3 * len(rj)) // 4])} | "
              f"{money(statistics.median(s2)) if s2 else '—'} | {sum(x > 10000 for x in rj)} |")
        w("")

    # ── 2. 票形重放 ──
    shapes: dict[str, tuple[str, Callable]] = {
        "R-2单7双": ("任九", renjiu_sd(2, 7)),
        "R-2单7双(比值挑单)": ("任九", renjiu_sd(2, 7, "ratio")),
        "R-1单8双": ("任九", renjiu_sd(1, 8)),
        "R-0单9双(¥1024 超帽)": ("任九", renjiu_sd(0, 9)),
        "R-3单6双": ("任九", renjiu_sd(3, 6)),
        "R-4单5双": ("任九", renjiu_sd(4, 5)),
        "R-5单4双": ("任九", renjiu_sd(5, 4)),
        "R-丢光C(帽520)": ("任九", drop_c(SLIP_CAP)),
        "R-白防线(¥256)": ("任九", white_line("renjiu", 256)),
        "R-白防线(¥512)": ("任九", white_line("renjiu", 512)),
        "R-字典板型(机械·无许可)": ("任九", dictionary_mech()),
        "R-2单7双×2(¥512)": ("任九倍投", renjiu_sd(2, 7, mult=2)),
        "R-3单6双×2(¥256)": ("任九倍投", renjiu_sd(3, 6, mult=2)),
        "R-4单5双×4(¥256)": ("任九倍投", renjiu_sd(4, 5, mult=4)),
        "R-5单4双×8(¥256)": ("任九倍投", renjiu_sd(5, 4, mult=8)),
        "S-6单8双(¥512)": ("胜负彩", sfc_sd(6)),
        "S-7单7双(¥256)": ("胜负彩", sfc_sd(7)),
        "S-8单6双(¥128)": ("胜负彩", sfc_sd(8)),
        "S-9单5双(¥64)": ("胜负彩", sfc_sd(9)),
        "S-10单4双(¥32)": ("胜负彩", sfc_sd(10)),
        "S-9单4双1包(¥96)": ("胜负彩", sfc_sd(9, 1)),
        "S-8单5双1包(¥192)": ("胜负彩", sfc_sd(8, 1)),
        "S-白防线(¥256)": ("胜负彩", white_line("sfc", 256)),
        "S-白防线(¥512)": ("胜负彩", white_line("sfc", 512)),
        "S-8单6双×2(¥256)": ("胜负彩倍投", sfc_sd(8, mult=2)),
        "S-9单5双×4(¥256)": ("胜负彩倍投", sfc_sd(9, mult=4)),
    }
    cap800 = {    # 12-14 Jun 单票帽 ¥520 → ¥800：补测 ¥520–800 之间的形与 ¥768 同额比较
        "R-1单7双1包(¥768)": ("任九·帽800", renjiu_sd(1, 7, packs=1)),
        "R-1单8双(比值挑单)": ("任九·帽800", renjiu_sd(1, 8, "ratio")),
        "R-2单6双1包(¥384)": ("任九·帽800", renjiu_sd(2, 6, packs=1)),
        "R-2单5双2包(¥576)": ("任九·帽800", renjiu_sd(2, 5, packs=2)),
        "R-丢光C(帽800)": ("任九·帽800", drop_c(800)),
        "R-白防线(¥768)": ("任九·帽800", white_line("renjiu", 768)),
        "R-2单7双×3(¥768)": ("任九倍投·¥768", renjiu_sd(2, 7, mult=3)),
        "R-3单6双×6(¥768)": ("任九倍投·¥768", renjiu_sd(3, 6, mult=6)),
        "R-4单5双×12(¥768)": ("任九倍投·¥768", renjiu_sd(4, 5, mult=12)),
        "R-2单6双1包×2(¥768)": ("任九倍投·¥768", renjiu_sd(2, 6, mult=2, packs=1)),
        "S-7单5双2包(¥576)": ("胜负彩·帽800", sfc_sd(7, 2)),
        "S-6单7双1包(¥768)": ("胜负彩·帽800", sfc_sd(6, 1)),
        "S-白防线(¥768)": ("胜负彩·帽800", white_line("sfc", 768)),
        "S-7单7双×3(¥768)": ("胜负彩倍投·¥768", sfc_sd(7, mult=3)),
        "S-8单6双×6(¥768)": ("胜负彩倍投·¥768", sfc_sd(8, mult=6)),
    }
    if args.slip_cap >= 800:
        shapes.update(cap800)
    if args.fine_bands:    # 12-15：单式两形，回答「越简单越冲 14 场」——单式就是最纯的「全押热门」
        shapes.update({"R-9单0双(¥2·任九单式)": ("任九单式", renjiu_sd(9, 0)),
                       "S-14单0双(¥2·14场单式)": ("胜负彩单式", sfc_sd(14))})
    shape_meta = {name: _meta(name) for name in shapes}
    recs: dict[str, list[Rec]] = {}
    by_issue = {o.issue: o for o in obs}
    for name, (_, make) in shapes.items():
        rr = []
        for o in obs:
            t = make(o)
            if t is None:
                rr.append(Rec(o.issue, 0, 0, 0, False, 0, skipped=True))
                continue
            r = settle(t, o, prizes[o.issue], prev_pool[o.issue])
            r.shape = f"{sum(len(f) == 1 for f in t.faces.values())}单" \
                      f"{sum(len(f) == 2 for f in t.faces.values())}双" \
                      f"{sum(len(f) == 3 for f in t.faces.values())}包"
            rr.append(r)
        recs[name] = rr

    # ── 3a. 全样本 ──
    w("### 2a 票形统一重放（150 期全样本；税前；中＝任九 9/9 / 胜负彩一等）\n")
    w("| 票形 | 类 | 期均价 | 中/期 | 预期中 | ROI | 95% 区间 | P(ROI>0) | 去最大一注 | 税后 ROI | 中时奖金中位 | 最大一注 | 最大回撤 | 净额 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    summ = {}
    for name, (cls, _) in shapes.items():
        s = summarize(recs[name], rng)
        summ[name] = s
        est = f"（{s['est']} 期含估）" if s.get("est") else ""
        w(f"| {name} | {cls} | {money(s['cost_mean'])} | {s['hits']}/{s['n']} | {s['exp_hits']:.1f} | "
          f"{pct(s['roi'])} | [{pct(s['ci'][0])}, {pct(s['ci'][1])}] | {s['p_roi_pos']:.0%} | "
          f"{pct(s['roi_ex_top'])} | {pct(s['roi_tax'])} | {money(s['med_prize'])} | "
          f"{money(s['top'])} | {money(s['mdd'])} | {money(s['net'])}{est} |")
    w("\n胜负彩「中」只计一等；派奖含二等。倍投与本形 ROI 只差稀释，列出是为同额比较回撤。"
      f"除「0单9双」外每形单票 ≤¥{args.slip_cap}、每期 ≤¥{ISSUE_CAP}。\n")
    over = [n for n, (_, mk) in shapes.items()
            if any((t := mk(o)) is not None and t.cost > args.slip_cap for o in obs)]
    assert over == ["R-0单9双(¥1024 超帽)"], over

    # 配对比较：同一批期、与 2单7双 的 ROI 差（按期配对 bootstrap）
    base = {r.issue: r for r in recs["R-2单7双"]}
    w("配对比较（同期配对 bootstrap；Δ = 该形 ROI − 2单7双 ROI）：\n")
    w("| 票形 | ΔROI | 95% 区间 | Δ去最大期（双方都去掉 2单7双 最大奖那一期） |")
    w("|---|---|---|---|")
    top_issue = max(base.values(), key=lambda r: r.pay).issue
    for name in shapes:
        if name == "R-2单7双":
            continue
        pairs = [(r, base[r.issue]) for r in recs[name] if not r.skipped]

        def d(pp):
            c1 = sum(a.cost for a, _ in pp)
            c0 = sum(b.cost for _, b in pp)
            return (sum(a.pay for a, _ in pp) - c1) / c1 - (sum(b.pay for _, b in pp) - c0) / c0
        bs = sorted(d([rng.choice(pairs) for _ in pairs]) for _ in range(BOOTS))
        ex = [(a, b) for a, b in pairs if a.issue != top_issue]
        w(f"| {name} | {pct(d(pairs))} | [{pct(bs[int(BOOTS * .025)])}, {pct(bs[int(BOOTS * .975) - 1])}] | "
          f"{pct(d(ex))} |")
    w(f"\n（2单7双 最大奖那一期是 {top_issue}。）\n")

    # ── 3b. 按难度分段 ──
    key = args.band_key
    cuts = quant_cuts(key, 3)
    band_cn = ["难（低三分位）", "中", "易（高三分位）"]
    bands = {i: band_of(M[i][key], cuts) for i in issues}
    w(f"### 2b 按难度三分位（{METRIC_CN[key]}，切点 {cuts[0]:.2f} / {cuts[1]:.2f}"
      + (f"＝概率 {math.exp(cuts[0]):.2%} / {math.exp(cuts[1]):.2%}" if key.startswith("l") else "")
      + "）\n")
    w("| 段 | 期数 | 任九单注 中位 [四分位] | 单注 >¥1 万的期 |")
    w("|---|---|---|---|")
    for b_ in range(3):
        v = sorted(prizes[i]["renjiu"]["stake_amount"] for i in issues if bands[i] == b_)
        w(f"| {band_cn[b_]} | {len(v)} | {money(statistics.median(v))} "
          f"[{money(v[len(v) // 4])}–{money(v[(3 * len(v)) // 4])}] | {sum(x > 10000 for x in v)} |")
    w("")
    w("| 票形 | " + " | ".join(f"{b} 中/期 · 预期 · ROI · 去最大" for b in band_cn) + " |")
    w("|---|---|---|---|")
    band_summ = {}
    for name in shapes:
        cells = []
        for b in range(3):
            s = summarize([r for r in recs[name] if bands[r.issue] == b], rng)
            band_summ[(name, b)] = s
            cells.append("—" if not s["n"] else
                         f"{s['hits']}/{s['n']} · {s['exp_hits']:.1f} · {pct(s['roi'])} · "
                         f"{pct(s['roi_ex_top'])}")
        w(f"| {name} | " + " | ".join(cells) + " |")
    w("")
    w("分段 ROI 的 95% 区间（选列）：\n")
    w("| 票形 | 难 | 中 | 易 |")
    w("|---|---|---|---|")
    for name in ("R-2单7双", "R-1单8双", "R-3单6双", "R-4单5双", "R-丢光C(帽520)", "R-白防线(¥256)",
                 "S-6单8双(¥512)", "S-7单7双(¥256)", "S-8单6双(¥128)"):
        w(f"| {name} | " + " | ".join(
            f"{pct(band_summ[(name, b)]['roi'])} [{pct(band_summ[(name, b)]['ci'][0])}, "
            f"{pct(band_summ[(name, b)]['ci'][1])}]" for b in range(3)) + " |")
    w("")

    w("中时奖金中位（按段；即「这一形在这种盘面中了能拿多少」）：\n")
    w("| 票形 | 难 | 中 | 易 |")
    w("|---|---|---|---|")
    for name in ("R-2单7双", "R-1单8双", "R-3单6双", "R-4单5双", "R-白防线(¥256)"):
        w(f"| {name} | " + " | ".join(
            f"{money(band_summ[(name, b)]['med_prize'])}（{band_summ[(name, b)]['hits']} 次）"
            for b in range(3)) + " |")
    w("")
    w("实开 / 预期（市场比例去水口径，全部任九形；>1 = 热门比价格更常开）：\n")
    w("| 票形 | 难 | 中 | 易 | 全 |")
    w("|---|---|---|---|---|")
    for name in ("R-2单7双", "R-1单8双", "R-3单6双", "R-4单5双", "R-5单4双", "R-白防线(¥256)"):
        cells = [f"{band_summ[(name, b)]['hits']}/{band_summ[(name, b)]['exp_hits']:.1f}" for b in range(3)]
        w(f"| {name} | " + " | ".join(cells) + f" | {summ[name]['hits']}/{summ[name]['exp_hits']:.1f} |")
    w("")

    # ── 3c. 难度切换规则：全样本 + 样本外 ──
    half = len(issues) // 2
    first, second = issues[:half], issues[half:]
    cuts_in = quant_cuts(key, 3, first)
    mk = {"R-2单7双": renjiu_sd(2, 7), "R-1单8双": renjiu_sd(1, 8), "R-3单6双×2(¥256)":
          renjiu_sd(3, 6, mult=2), "R-4单5双×4(¥256)": renjiu_sd(4, 5, mult=4),
          "R-3单6双": renjiu_sd(3, 6), "R-4单5双": renjiu_sd(4, 5)}
    rules = {
        "规则 A 难2单7双/中3单6双×2/易4单5双×4（同额 ¥256）":
            ("R-2单7双", "R-3单6双×2(¥256)", "R-4单5双×4(¥256)"),
        "规则 B 难1单8双/中2单7双/易空仓": ("R-1单8双", "R-2单7双", None),
        "规则 C 难2单7双/中2单7双/易空仓": ("R-2单7双", "R-2单7双", None),
        "规则 D 难1单8双/中2单7双/易4单5双": ("R-1单8双", "R-2单7双", "R-4单5双"),
        "规则 E 难2单7双/中3单6双/易4单5双（字典思路·价降）": ("R-2单7双", "R-3单6双", "R-4单5双"),
        "规则 F 只打难段 1单8双": ("R-1单8双", None, None),
        "对照 每期 2单7双": ("R-2单7双", "R-2单7双", "R-2单7双"),
    }

    def run_rule(spec, pool, cuts_used):
        rr = []
        for i in pool:
            b = band_of(M[i][key], cuts_used)
            nm = spec[b]
            if nm is None:
                rr.append(Rec(i, 0, 0, 0, False, 0, skipped=True))
                continue
            o = by_issue[i]
            rr.append(settle(mk[nm](o), o, prizes[i], prev_pool[i]))
        return rr
    w(f"### 2c 难度切换规则（全样本用全样本三分位；样本外＝前 {half} 期 {first[0]}–{first[-1]} 定切点 "
      f"{cuts_in[0]:.2f}/{cuts_in[1]:.2f}，后 {len(second)} 期 {second[0]}–{second[-1]} 读数）\n")
    w("| 规则 | 全样本 下注期 | 中 | 预期 | ROI [95%] | 去最大 | 最大回撤 | 样本外 下注期 | 中 | ROI [95%] | 去最大 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for rname, spec in rules.items():
        a = summarize(run_rule(spec, issues, cuts), rng)
        b = summarize(run_rule(spec, second, cuts_in), rng)
        w(f"| {rname} | {a['n']} | {a['hits']} | {a['exp_hits']:.1f} | {pct(a['roi'])} "
          f"[{pct(a['ci'][0])}, {pct(a['ci'][1])}] | {pct(a['roi_ex_top'])} | {money(a['mdd'])} | "
          f"{b['n']} | {b['hits']} | {pct(b['roi'])} [{pct(b['ci'][0])}, {pct(b['ci'][1])}] | "
          f"{pct(b['roi_ex_top'])} |")
    w("")

    # ── 3d. 前后两半稳定性（固定形）──
    w("### 2d 固定形前后两半（稳定性）\n")
    w(f"| 票形 | 前半 {first[0]}–{first[-1]} 中 · ROI · 去最大 | 后半 {second[0]}–{second[-1]} 中 · ROI · 去最大 |")
    w("|---|---|---|")
    for name in ("R-2单7双", "R-1单8双", "R-3单6双", "R-4单5双", "R-5单4双", "R-丢光C(帽520)",
                 "R-白防线(¥256)", "S-6单8双(¥512)", "S-7单7双(¥256)", "S-8单6双(¥128)"):
        cells = []
        for pool in (first, second):
            s = summarize([r for r in recs[name] if r.issue in set(pool)], rng)
            cells.append(f"{s['hits']}/{s['n']} · {pct(s['roi'])} · {pct(s['roi_ex_top'])}")
        w(f"| {name} | " + " | ".join(cells) + " |")
    w("")

    # ── 3e. ¥800 帽：新增形与同额比较（只在 --slip-cap ≥800 时出）──
    if args.slip_cap >= 800:
        w(f"### 2e 单票帽 ¥{args.slip_cap}：¥520–800 之间的形、¥768 同额倍投（同 150 期、同口径）\n")
        w("| 票形 | 类 | 期均价 | 中/期 | 预期 | ROI [95%] | 去最大 | 税后 | 最大回撤 | Δ vs 2单7双 [95%] | "
          "前半 ROI · 去最大 | 后半 ROI · 去最大 | 难 中·ROI·去最大 | 中 | 易 | 月净 ≤−¥8,000 的月 |")
        w("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        month_of = {i: str(prizes[i].get("draw_date") or "")[:7] for i in issues}
        base = {r.issue: r for r in recs["R-2单7双"]}
        sfirst, ssecond = set(first), set(second)
        show = ["R-2单7双", "R-白防线(¥256)", "R-1单8双", "R-白防线(¥512)", "R-丢光C(帽520)",
                "S-6单8双(¥512)"] + list(cap800)
        for name in show:
            s = summ[name]
            pairs = [(r, base[r.issue]) for r in recs[name] if not r.skipped]

            def dd(pp):
                c1 = sum(a.cost for a, _ in pp)
                c0 = sum(b.cost for _, b in pp)
                return (sum(a.pay for a, _ in pp) - c1) / c1 - (sum(b.pay for _, b in pp) - c0) / c0
            if name == "R-2单7双":
                delta = "—"
            else:
                bs = sorted(dd([rng.choice(pairs) for _ in pairs]) for _ in range(BOOTS))
                delta = f"{pct(dd(pairs))} [{pct(bs[int(BOOTS * .025)])}, {pct(bs[int(BOOTS * .975) - 1])}]"
            halves = []
            for pool in (sfirst, ssecond):
                h = summarize([r for r in recs[name] if r.issue in pool], rng)
                halves.append(f"{pct(h['roi'])} · {pct(h['roi_ex_top'])}")
            bands_txt = []
            for b in range(3):
                h = band_summ.get((name, b)) or summarize(
                    [r for r in recs[name] if bands[r.issue] == b], rng)
                bands_txt.append(f"{h['hits']}/{h['n']} · {pct(h['roi'])} · {pct(h['roi_ex_top'])}")
            months: dict[str, float] = {}
            for r in recs[name]:
                if not r.skipped:
                    months[month_of[r.issue]] = months.get(month_of[r.issue], 0.0) + r.pay - r.cost
            stop = f"{sum(v <= -8000 for v in months.values())}/{len(months)}"
            w(f"| {name} | {shapes[name][0]} | {money(s['cost_mean'])} | {s['hits']}/{s['n']} | "
              f"{s['exp_hits']:.1f} | {pct(s['roi'])} [{pct(s['ci'][0])}, {pct(s['ci'][1])}] | "
              f"{pct(s['roi_ex_top'])} | {pct(s['roi_tax'])} | {money(s['mdd'])} | {delta} | "
              + " | ".join(halves) + " | " + " | ".join(bands_txt) + f" | {stop} |")
        w("\n前六行是 ¥520 帽下已测的对照（点估计同 2a–2d；Δ 与各区间是这一节重抽的 bootstrap，和 2a 配对表差 1–2pp 属抽样噪声）。"
          "月净按开奖日所在月合计这一形每期的净额，只看单形，不含别的票；整月只打这一形时触及月止损的月数。"
          "包的位置：任九＝选中 9 场里最大面最低的几场；胜负彩＝14 场里最大面最低的几场。"
          "白防线 ¥768 与 ¥512 同票（只补双，2^8＝256 注＝¥512 已到顶，第 9 条双要 ¥1,024）。"
          "0单9双 ¥1,024 仍超 ¥800 帽。\n")

    fine = fine_band_section(w, args, issues, M, R, prizes, recs, by_issue, prev_pool, rng,
                             quant_cuts, band_of, lr) if args.fine_bands else None

    # ── 4. 26152 起：系统档位与实际出过的并排形 ──
    w("### 3 出包期（26152 起）：系统档位难度与实际出过的形\n")
    pk_rows = []
    for i in issues:
        f = zdir / f"{i}-packet.json"
        if not f.exists():
            continue
        d = json.load(open(f))
        tiers = [r.get("tier") for r in d["rows"]]
        nflag = sum(bool(r.get("flags")) for r in d["rows"])
        o = by_issue[i]
        forms = [("主形", d.get("main_shape"))] + [(a.get("role") or "参考", a)
                                                   for a in d.get("alternatives") or []]
        seen = set()
        for role, a in forms:
            if not a or not a.get("faces"):
                continue
            faces = {int(k): v for k, v in a["faces"].items()}
            if len(faces) != 9:
                continue
            key_f = tuple(sorted(faces.items()))
            if key_f in seen:
                continue
            seen.add(key_f)
            t = Ticket("renjiu", faces)
            r = settle(t, o, prizes[i], prev_pool[i])
            lab = str(a.get("label") or "")
            kind = ("主形" if role == "主形" else "初稿" if "初稿" in role + lab
                    else "白防线" if "白防线" in role + lab else "丢光C" if "丢光" in role + lab
                    else "替代" if role == "替代" else "其他")
            pk_rows.append({"issue": i, "kind": kind, "price": t.cost, "p_sys": a.get("p"),
                            "pw_mkt": r.pw, "hit": r.hit, "pay": r.pay,
                            "nAB_sys": sum(x in ("A", "B") for x in tiers),
                            "nflag": nflag})
    pk_issues = sorted({r["issue"] for r in pk_rows})
    sys_nab = {r["issue"]: r["nAB_sys"] for r in pk_rows}
    w(f"出包期 {len(pk_issues)} 期（{pk_issues[0]}–{pk_issues[-1]}），任九形（主形 + 并排，按票面去重）"
      f"{len(pk_rows)} 个；中 {sum(r['hit'] for r in pk_rows)}，"
      f"系统 P 之和 {sum(r['p_sys'] or 0 for r in pk_rows):.1f}，市场 P 之和 "
      f"{sum(r['pw_mkt'] for r in pk_rows):.1f}。\n")
    w("| 类 | 个数 | 中 | Σ系统P | Σ市场P | 成本 | 派奖 | ROI |")
    w("|---|---|---|---|---|---|---|---|")
    for kind in ("主形", "替代", "白防线", "初稿", "丢光C", "其他"):
        rr = [r for r in pk_rows if r["kind"] == kind]
        if not rr:
            continue
        c = sum(r["price"] for r in rr)
        p_ = sum(r["pay"] for r in rr)
        w(f"| {kind} | {len(rr)} | {sum(r['hit'] for r in rr)} | "
          f"{sum(r['p_sys'] or 0 for r in rr):.1f} | {sum(r['pw_mkt'] for r in rr):.1f} | "
          f"{money(c)} | {money(p_)} | {pct((p_ - c) / c)} |")
    w("")
    w("系统档位 nA+nB 分组 vs 市场难度（同 33 期）：\n")
    w("| 系统 nA+nB | 期数 | 任九单注 中位 | 市场 Σmaxp 均 | 市场 nA+nB 均 | 热门开出 均 |")
    w("|---|---|---|---|---|---|")
    for lab, lo, hi in (("0–1", 0, 1), ("2–3", 2, 3), ("≥4", 4, 99)):
        ii = [i for i in pk_issues if lo <= sys_nab[i] <= hi]
        if not ii:
            continue
        w(f"| {lab} | {len(ii)} | {money(statistics.median(prizes[i]['renjiu']['stake_amount'] for i in ii))} | "
          f"{statistics.mean(M[i]['ef14'] for i in ii):.2f} | {statistics.mean(M[i]['nAB'] for i in ii):.1f} | "
          f"{statistics.mean(R[i]['fav_open'] for i in ii):.2f} |")
    xs = [sys_nab[i] for i in pk_issues]
    ys = [R[i]["log_rj"] for i in pk_issues]
    r1 = rho_ci(xs, ys, rng)
    r2_ = rho_ci([M[i]["ef14"] for i in pk_issues], ys, rng)
    r3 = rho_ci([sys_nab[i] for i in pk_issues], [M[i]["nAB"] for i in pk_issues], rng)
    w(f"\n33 期内：系统 nA+nB × log 任九单注 ρ={r1[0]:+.2f} [{r1[1]:+.2f}, {r1[2]:+.2f}]；"
      f"市场 Σmaxp × log 任九单注 ρ={r2_[0]:+.2f} [{r2_[1]:+.2f}, {r2_[2]:+.2f}]；"
      f"系统 nA+nB × 市场 nA+nB ρ={r3[0]:+.2f}。\n")

    # ── 逐期明细（附录）──
    w("### 附录 逐期难度与结果\n")
    w("| 期 | Σmaxp | ΣH | log Π9 | nA+nB | nD | 热门开出 | 任九单注 | 胜负彩一等 | 2单7双 | 1单8双 | 3单6双 | 4单5双 | 白防线256 | S-7单7双 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    idx = {name: {r.issue: r for r in recs[name]} for name in recs}
    for i in issues:
        m, r = M[i], R[i]
        s1 = prizes[i]["sfc_first"]
        cells = []
        for name in ("R-2单7双", "R-1单8双", "R-3单6双", "R-4单5双", "R-白防线(¥256)", "S-7单7双(¥256)"):
            x = idx[name][i]
            cells.append("✓" if x.hit else ("·" if x.pay == 0 else "二等"))
        w(f"| {i} | {m['ef14']:.2f} | {m['H14']:.2f} | {m['lfav9']:.2f} | {m['nAB']} | {m['nD']} | "
          f"{r['fav_open']} | {money(prizes[i]['renjiu']['stake_amount'])} | "
          f"{money(s1['stake_amount']) if s1['stake_count'] else '无人中'} | " + " | ".join(cells) + " |")

    Path(args.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    if args.summary_json:
        names = [n for n in shapes if summ[n].get("n")]
        if "R-丢光C(帽800)" in names:      # 首页 history_for 取第一条 drop_c：生产丢光C 按 ¥800 帽出
            names.remove("R-丢光C(帽800)")
            names.insert(names.index("R-丢光C(帽520)"), "R-丢光C(帽800)")
        Path(args.summary_json).write_text(json.dumps({
            "generated_by": "experiments/shape_difficulty_backtest.py --summary-json"
                            + (f" --slip-cap {args.slip_cap}" if args.slip_cap != SLIP_CAP else ""),
            **({"slip_cap": args.slip_cap,
                "note": "¥800 帽版（12-14 Jun 改帽）：旧 ¥520 版的形与字段原样保留，新增 ¥520–800 之间的形与 ¥768 同额倍投；"
                        "丢光C 帽800 排在帽520 前（首页取第一条 drop_c）"} if args.slip_cap != SLIP_CAP else {}),
            "report": Path(args.out).name,
            "sample": {"from": issues[0], "to": issues[-1], "n": len(issues)},
            "metric": "log P9＝最强 9 场最大面概率连乘的自然对数（board_difficulty.log_p9）",
            "log_p9": {i: round(M[i]["lfav9"], 6) for i in issues},
            "fit": {"y": "log 任九单注（官方）", "x": "log P9", "intercept": lr.intercept,
                    "slope": lr.slope, "resid_sd": sd, "n": len(issues)},
            "terciles": cuts,
            **({"bands": fine} if fine else {}),
            "shapes": {name: {**shape_meta[name], **{k: summ[name][k] for k in (
                "n", "hits", "exp_hits", "cost_mean", "roi", "roi_ex_top", "roi_tax", "med_prize",
                "top")}, "ci": list(summ[name]["ci"])} for name in names},
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"wrote {args.summary_json}")
    if args.json:
        Path(args.json).write_text(json.dumps({
            "metrics": M, "realized": R,
            "summary": {k: {kk: vv for kk, vv in v.items()} for k, v in summ.items()},
            "rho": {f"{k}|{t}": v for (k, t), v in rho_table.items()},
            "band_key": key, "cuts_band_terciles": cuts, "cuts_band_first_half": cuts_in,
        }, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
