# ruff: noqa: E501  —— 表头与表行是长字符串，拆行只会更难读
"""分档决策项分布统计（2026-12-14，只读，不改任何规则、阈值或出包代码）。

Jun 12-14：「同样方向和事件的判断需要合并……更好地给每个档进行相关决策项的统计，方便我观察同样
决策项或者版型比赛的分布对比」。三件事：

1. 每档决策项分布表——档按三种口径（原始档 `tier_of`、边线读法 `read_tier_of`、偏差修正口径
   `tier_of(corrected(fair))`，后者只作对照）。每项给成立 / 不成立两组的场数、开热门 / 平 / 冷的
   比例、同组市场平均概率、差（实际−市场）与 95% 区间；n<10 标「样本少」。
2. 同向同事件合并——每档内两两共现率（Jaccard、条件率）与 phi，各项对结果的方向（推热门 / 平 /
   冷，看成立−不成立的残差差）；同一主题、同一方向、共现高的列为合并候选，给并集分布并和单项比。
3. 版型 × 盘面——¥800 口径的 150 期票形重放（票形定义与结算取 `shape_difficulty_backtest`），按
   盘面分组（nA+nB、C 档场数、D 档场数、P9 难度三段）给每形的命中、奖金中位、ROI 与区间。

数据（只读）：
  Z  `<data>/zucai/<期>-packet.json` 行（档、marks、旗标、洞位、翻车面、默认动作）＋同期
     `<期>-legs-base.json`（市场 fair、锚方、预警、许可问题、研究表态）＋`<期>-polymarket.json`
     （C 档新 ②）＋`official-results.json`（赛果）。读法与 `licence_conditions_review.py` 同口径。
  S  `experiments/decision-samples-v1.jsonl` 研究 prospective 且有赛果的行（竞彩＋足彩，研究侧代理
     项；读取直接复用 `licence_conditions_review.load_samples`）。
  M  150 期 zgzcw 板面（`crowd_model.load_observations`）：纯市场各档基线与版型重放。

    uv run python experiments/tier_decision_stats.py \
        [--data /Users/jz71/Projects/Nutmeg/.nutmeg-data] [--first 26152] [--last 26184] \
        [--out <report.md>] [--appendix <appendix.md>] [--json <rows.json>] [--no-shapes]

分析包页「同档历史」（2026-12-14 Jun 定合并展示）：给第 <期> 出页前跑一次，历史截到前一期、不含本期——
    uv run python experiments/tier_decision_stats.py --last <期-1> --no-report \
        --merged-json <data>/reports/tier-history/<期>.json

统计口径：残差＝实开−市场 P（逐场），区间用 Σ(y−p)² 的正态近似；组间差两组方差相加。
多重比较不校正（这是观察用的分布表，不是检验）；读的时候按「全是噪声时每 20 格约 1 格 p<0.05」打折。
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from nutmeg.decision.draw_read import market_rank
from nutmeg.decision.files import read_json
from nutmeg.decision.packet_doc import (
    c_marks_12,
    licence,
    licence_warnings,
    passed_of_five,
    pm_rows,
    row_marks,
)
from nutmeg.decision.packet_merged import MERGED_KEYS
from nutmeg.decision.packet_merged import event as merged_event
from nutmeg.decision.packet_merged import merged as merged_lines
from nutmeg.decision.tier_edge import TIER_ORDER, corrected, read_tier_of, tier_of

FACE = {"home": "3", "draw": "1", "away": "0"}
SIDE = {"3": "home", "0": "away"}
SMALL_N = 10
VIEWS = (("raw", "原始档"), ("edge", "边线读法档"), ("corr", "偏差修正口径档"))
OUTS = ("fav", "draw", "dog")
OUT_CN = {"fav": "热门", "draw": "平", "dog": "冷"}
DIR_PP = 0.03          # 方向判读：成立−不成立的残差差 ≥3pp 才说「推」
MERGE_PHI = 0.30       # 合并候选：phi ≥ 0.30，且 Jaccard ≥ 0.40 或任一条件率 ≥ 60%
MERGE_JAC = 0.40


# ───────────────────────── 统计小件 ─────────────────────────

def resid(ys: list[int], ps: list[float]) -> dict:
    """逐场残差（实开−市场 P）的均值与 95% 区间。"""
    n = len(ys)
    if n == 0:
        return {"n": 0, "hit": 0, "rate": float("nan"), "exp": float("nan"), "res": float("nan"),
                "se": float("nan"), "lo": float("nan"), "hi": float("nan")}
    r = [y - p for y, p in zip(ys, ps, strict=True)]
    m = sum(r) / n
    se = math.sqrt(sum(x * x for x in r)) / n
    return {"n": n, "hit": sum(ys), "rate": sum(ys) / n, "exp": sum(ps) / n, "res": m, "se": se,
            "lo": m - 1.96 * se, "hi": m + 1.96 * se}


def group_stats(rows: list[dict]) -> dict:
    return {o: resid([r["y"][o] for r in rows], [r["p"][o] for r in rows]) for o in OUTS}


def lift(a: dict, b: dict) -> dict:
    """两组残差之差（成立−不成立）与 95% 区间、z。"""
    if not a["n"] or not b["n"]:
        return {"d": float("nan"), "lo": float("nan"), "hi": float("nan"), "z": float("nan")}
    d = a["res"] - b["res"]
    se = math.sqrt(a["se"] ** 2 + b["se"] ** 2)
    return {"d": d, "lo": d - 1.96 * se, "hi": d + 1.96 * se, "z": d / se if se else float("nan")}


def phi(xs: list[bool], ys: list[bool]) -> float:
    n11 = sum(a and b for a, b in zip(xs, ys, strict=True))
    n10 = sum(a and not b for a, b in zip(xs, ys, strict=True))
    n01 = sum(b and not a for a, b in zip(xs, ys, strict=True))
    n00 = len(xs) - n11 - n10 - n01
    den = math.sqrt((n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00))
    return (n11 * n00 - n10 * n01) / den if den else float("nan")


def direction(yes: dict, no: dict) -> tuple[str, float]:
    """成立组相对不成立组，哪一面的残差差最大（≥3pp 才说推）。"""
    best = max(OUTS, key=lambda o: lift(yes[o], no[o])["d"] if yes[o]["n"] and no[o]["n"] else -9)
    d = lift(yes[best], no[best])["d"]
    if d != d or d < DIR_PP:
        return "中性", d
    return f"推{OUT_CN[best]}", d


def pp(x: float) -> str:
    return "—" if x != x else f"{100 * x:+.1f}"


def pct(x: float) -> str:
    return "—" if x != x else f"{100 * x:.0f}%"


# ───────────────────────── Z：分析包行 ─────────────────────────

def default_kind(default: str | None, fav: str) -> str:
    """任九默认面 → 相对热门的动作：单热门 / 单非热门 / 双(热+平) / 双(热+冷) / 双(平+冷) / 包 / 丢。"""
    d = str(default or "").strip()
    if not d or d == "丢":
        return "丢"
    faces = set(d)
    if len(faces) == 3:
        return "包"
    if len(faces) == 1:
        return "单热门" if fav in faces else "单非热门"
    if fav in faces:
        return "双(热+平)" if "1" in faces else "双(热+冷)"
    return "双(平+冷)"


_HOLE_SIDE = (("锚方", "anchor"), ("弱方", "dog"), ("两边", "both"))


def hole_side(text: str | None) -> str | None:
    s = str(text or "").strip()
    if not s:
        return None
    for cn, key in _HOLE_SIDE:
        if s.startswith(cn):
            return key
    return "none" if s.startswith("无") else None


def flip_label(text: str | None) -> str | None:
    s = str(text or "")
    if re.search(r"·真实", s) or "强/真实" in s:
        return "real"
    if re.search(r"·弱(·|$)", s):
        return "weak"
    if re.search(r"·强·", s):
        return "strong"
    return None


def _rubric_answer(leg: dict, item: str):
    rub = leg.get("rubric") or {}
    items = rub.get("items") if isinstance(rub.get("items"), dict) else rub
    return ((items or {}).get(item) or {}).get("answer")


def _flags(row: dict) -> str:
    return " | ".join(str(f) for f in (row.get("flags") or []))


def _mark(marks: dict, i: int) -> bool | None:
    v = marks.get(str(i))
    return None if v is None else v == "✓"


def items_of(row: dict, leg: dict, pm: dict | None, fav: str, draw_rank: int | None) -> dict:
    """一行的全部决策项 → {键: True/False/None}；None＝这一行判不了（不进成立也不进不成立）。"""
    tier = row.get("tier")
    fav_side = SIDE[fav]
    flags = _flags(row)
    hole_t = str(row.get("hole") or "")
    hs = hole_side(hole_t)
    lq = leg.get("license_questions") or {}
    rs = leg.get("research_stance") or {}
    warns = licence_warnings(leg)
    marks = row_marks(row)
    passed = passed_of_five(row)
    cons = str(row.get("consistency") or "")
    flip = flip_label(row.get("flip"))
    q3a = lq.get("q3a_opponent_scores")
    hole_leg = leg.get("_hole") or {}
    hole_fav = (hs == "anchor") if hs is not None else (hole_leg.get("side") == fav_side if hole_leg else None)
    x: dict[str, bool | None] = {}

    bb = tier in ("B", "b")
    for i in range(1, 6):
        x[f"bb{i}"] = _mark(marks, i) if bb else None
    x["bb_bottom"] = (passed == 0) if bb and passed is not None else None
    x["bb_k4"] = (passed >= 4) if bb and passed is not None else None
    x["bb_strong"] = (passed == 5) if bb and passed is not None else None
    x["bb_veto_none"] = licence(row, leg, rule="veto")["licensed"] if bb else None

    cc = tier == "C"
    for i in range(1, 6):
        x[f"c{i}"] = _mark(marks, i) if cc else None
    c12 = c_marks_12(leg, pm)
    for i in ("1", "2"):
        m = c12[i][0]
        x[f"c{i}new"] = None if m == "?" else m == "✓"

    aa = tier == "A"
    n_a = row.get("n")
    a_marks = marks if aa and n_a == 7 and len(marks) == 7 else {}
    x["a_all"] = (row.get("k") == n_a) if aa and isinstance(row.get("k"), int) and n_a else None
    for i in range(1, 8):
        x[f"a{i}"] = _mark(a_marks, i) if a_marks else None

    x["anchor_fail"] = None if warns is None else "锚方 fail" in warns
    x["crash"] = None if warns is None else "崩塌候选" in warns
    x["rotation"] = None if warns is None else "轮换窗口" in warns
    x["warn_ge2"] = None if warns is None else len(warns) >= 2
    x["f20"] = "洞在热门" in flags
    x["fight"] = cons.startswith("打架") or "打架" in flags
    x["agree"] = cons.startswith("同向")
    x["edge_down"] = bool(row.get("edge_down")) or bool(row.get("edge_read_as_D")) or "边线" in flags
    x["not_converged"] = (row.get("converged") is False) or "未收敛" in flags
    x["f10"] = "F10" in flags or "热门带" in flags
    x["hole_anchor"] = None if hs is None else hs == "anchor"
    x["hole_dog"] = None if hs is None else hs == "dog"
    x["hole_both"] = None if hs is None else hs == "both"
    x["hole_unpriced"] = ("未价" in hole_t) or ("洞未价" in flags) or (hole_leg.get("priced_in") is False and bool(hole_leg))
    x["hole_anchor_unpriced"] = None if hs is None else (hs == "anchor" and x["hole_unpriced"])
    x["flip_real"] = None if flip is None else flip == "real"
    x["flip_weak"] = None if flip is None else flip == "weak"
    x["q3a"] = None if q3a is None else bool(q3a)
    x["q3a_no"] = None if q3a is None else (q3a is False)
    x["two_gates"] = None if (hole_fav is None or q3a is None) else (bool(hole_fav) and q3a is True)
    x["draw_top3"] = None if draw_rank is None else draw_rank <= 3
    dm = _rubric_answer(leg, "S_draw_mode")
    x["draw_mode"] = None if dm is None else dm == "yes"
    face = str(rs.get("face")) if rs.get("face") is not None else None
    x["analyst_not_fav"] = None if face is None else face != fav
    x["analyst_cover_draw"] = None if not rs else str(rs.get("cover") or "") == "1"
    conf = rs.get("confidence") if rs.get("confidence") is not None else leg.get("confidence")
    x["conf_le2"] = None if conf is None else conf <= 2
    return x


def merged_events(row: dict, leg: dict, fav: str) -> dict:
    """分析包页「合并展示」四行（`packet_merged`）在这一场的成立 / 不成立，加洞在热门的级别。"""
    m = merged_lines(row, leg, fav)
    out: dict = {k: merged_event(m, k) for k in MERGED_KEYS}
    out["hole_level"] = m["hole"]["level"]
    out["scores_conflict"] = m["scores"]["conflict"]
    return out


def _compact(rows: list[dict]) -> dict:
    """页面用的一组：场数、开 热/平/冷 比例、同组市场平均概率。"""
    g = group_stats(rows)
    return {"n": len(rows), **{f"open_{o}": g[o]["rate"] if rows else None for o in OUTS},
            **{f"mkt_{o}": g[o]["exp"] if rows else None for o in OUTS}}


def merged_history(rows: list[dict], first: int, last: int, meta: dict) -> dict:
    """`--merged-json`：每个原始档里，合并四行各自成立 / 不成立两组的开出与市场，洞级逐级，全档基线。
    分析包页「同档历史」一行与「本期各档决策项分布」小表读这份（`packet_page --history`）。"""
    tiers = {}
    for t in TIER_ORDER:
        sub = [r for r in rows if r["tier"]["raw"] == t]
        items = {}
        for k in MERGED_KEYS:
            yes = [r for r in sub if r["m"][k] is True]
            no = [r for r in sub if r["m"][k] is False]
            items[k] = {"yes": _compact(yes), "no": _compact(no),
                        "unknown": sum(1 for r in sub if r["m"][k] is None)}
        items["scores"]["conflict"] = sum(1 for r in sub if r["m"]["scores_conflict"])
        levels = {str(lv): _compact([r for r in sub if r["m"]["hole_level"] == lv]) for lv in range(4)}
        tiers[t] = {"all": _compact(sub), "items": items, "hole_levels": levels}
    return {"kind": "tier-decision-merged-history", "first": first, "last": last,
            "issues": meta.get("issues", 0), "rows": len(rows), "tier_view": "raw",
            "note": "原始档＝legs-base fair 比例去水后热门概率按 tier_of 分档；成立＝"
                    "弱方能进球是 / 洞在热门 ≥1 级 / 有否决项 / 打架（packet_merged.EVENT_CN）",
            "tiers": tiers}


def load_rows(data: Path, first: int, last: int) -> tuple[list[dict], dict]:
    zdir = data / "zucai"
    results = read_json(zdir / "official-results.json", {}) or {}
    rows: list[dict] = []
    meta = Counter()
    for issue in range(first, last + 1):
        s = str(issue)
        draw = str(results.get(s) or "").split()
        pk = read_json(zdir / f"{s}-packet.json", None)
        if not isinstance(pk, dict):
            meta["no_packet"] += 1
            continue
        if len(draw) != 14:
            meta["no_result"] += 1
            continue
        legs = (read_json(zdir / f"{s}-legs-base.json", {}) or {}).get("legs") or {}
        pms = pm_rows(zdir, s)
        prows = [{**r, "no": str(int(r["no"]))} for r in pk.get("rows") or []
                 if isinstance(r, dict) and str(r.get("no", "")).isdigit()]

        def price(r, legs=legs):
            leg = legs.get(r["no"]) or {}
            fair = leg.get("fair") or leg.get("prior")
            if fair and all(k in fair for k in FACE):
                tot = sum(float(fair[k]) for k in FACE)
                return [100 * float(fair[k]) / tot for k in ("home", "draw", "away")]
            m = r.get("market") or {}
            if all(isinstance(m.get(f), (int, float)) for f in "310"):
                tot = sum(float(m[f]) for f in "310")
                return [100 * float(m[f]) / tot for f in "310"]
            return None
        ranks = market_rank(prows, price)
        meta["issues"] += 1
        for row in prows:
            no = row["no"]
            opened = draw[int(no) - 1]
            if opened not in ("3", "1", "0"):
                meta["void"] += 1
                continue
            pr = price(row)
            if pr is None:
                meta["no_price"] += 1
                continue
            p = dict(zip("310", (v / 100 for v in pr), strict=True))
            fav = max(p, key=p.get)
            if fav == "1":
                meta["draw_fav"] += 1
                continue
            dog = "0" if fav == "3" else "3"
            fair = {"home": p["3"], "draw": p["1"], "away": p["0"]}
            corr = corrected(fair)
            leg = legs.get(no) or {}
            kind = default_kind(row.get("default"), fav)
            dflt = str(row.get("default") or "")
            rows.append({
                "issue": s, "no": no, "tier_pk": row.get("tier"),
                "tier": {"raw": tier_of(p[fav]), "edge": read_tier_of(p[fav]),
                         "corr": tier_of(corr[SIDE[fav]])},
                "fav": fav, "opened": opened,
                "p": {"fav": p[fav], "draw": p["1"], "dog": p[dog]},
                "y": {"fav": int(opened == fav), "draw": int(opened == "1"), "dog": int(opened == dog)},
                "default": kind,
                "cover": None if kind == "丢" else int(opened in dflt),
                "cover_p": None if kind == "丢" else sum(p[f] for f in set(dflt) if f in p),
                "x": items_of(row, leg, pms.get(no), fav, ranks.get(no)),
                "m": merged_events(row, leg, fav),
            })
    meta["rows"] = len(rows)
    meta["tier_pk_mismatch"] = sum(r["tier_pk"] != r["tier"]["raw"] for r in rows)
    meta["tier_pk_mismatch_edge"] = sum(r["tier_pk"] != r["tier"]["edge"] for r in rows)
    return rows, dict(meta)


# ───────────────────────── 决策项注册表 ─────────────────────────

@dataclass(frozen=True)
class Item:
    key: str
    name: str
    group: str                       # 表里的分节
    topic: str | None = None         # 「说的是同一件事」：合并候选只在同主题里找
    event: bool = True               # True＝成立时这件事发生；False＝成立时这件事不发生（合并时取反）
    tiers: tuple[str, ...] = field(default_factory=tuple)   # 空＝各档都统计


ITEMS: tuple[Item, ...] = (
    Item("bb1", "B/b① 热门能零封", "B/b 五条", "hole", False, ("B", "b")),
    Item("bb2", "B/b② 对手进攻 xG 真低", "B/b 五条", "attack", False, ("B", "b")),
    Item("bb3", "B/b③ 翻车路径标弱且无固定招", "B/b 五条", "attack", False, ("B", "b")),
    Item("bb4", "B/b④ 中轴齐、无轮换", "B/b 五条", "lineup", False, ("B", "b")),
    Item("bb5", "B/b⑤ 一致性同向", "B/b 五条", "disagree", False, ("B", "b")),
    Item("bb_k4", "B/b ①–⑤ ≥4（旧许可）", "B/b 五条", None, True, ("B", "b")),
    Item("bb_strong", "B/b ①–⑤ 全成立（强）", "B/b 五条", None, True, ("B", "b")),
    Item("bb_bottom", "否决：①–⑤ 全不成立（底部格）", "否决项", "lineup", True, ("B", "b")),
    Item("bb_veto_none", "没有否决项（新口径可单）", "否决项", None, True, ("B", "b")),
    Item("anchor_fail", "否决/预警：锚方 fail", "否决项", "lineup"),
    Item("warn_ge2", "否决：预警 ≥2", "否决项", "lineup"),
    Item("crash", "预警：崩塌候选", "否决项", "lineup"),
    Item("rotation", "预警：轮换窗口", "否决项", "lineup"),
    Item("a_all", "A 档七项全成立", "A 档条件", None, True, ("A",)),
    *(Item(f"a{i}", f"A 档第 {i} 项", "A 档条件", None, True, ("A",)) for i in range(1, 8)),
    Item("c1new", "C①新 研究保面≠市场第二面", "C 档条件", "disagree"),
    Item("c2new", "C②新 PM 压热门 ≥2pp", "C 档条件", None),
    Item("c1", "C①（包内标记，26184 前为旧定义）", "C 档条件", None, True, ("C",)),
    Item("c2", "C②（包内标记，26184 前为旧定义）", "C 档条件", None, True, ("C",)),
    Item("c3", "C③ 被少买面有真实路径", "C 档条件", "attack", True, ("C",)),
    Item("c4", "C④ 打架且状态在被少买一边", "C 档条件", "disagree", True, ("C",)),
    Item("c5", "C⑤ 开出时奖金厚", "C 档条件", None, True, ("C",)),
    Item("f20", "旗标 F20 真实·洞在热门", "旗标", "hole"),
    Item("fight", "一致性：打架", "旗标", "disagree"),
    Item("agree", "一致性：同向", "旗标", None, False),
    Item("edge_down", "旗标：边线↓", "旗标", None),
    Item("not_converged", "旗标：研究未收敛 ◇", "旗标", "disagree"),
    Item("f10", "旗标：热门带 F10", "旗标", None),
    Item("hole_anchor", "洞位：锚方", "洞位", "hole"),
    Item("hole_dog", "洞位：弱方", "洞位", None),
    Item("hole_both", "洞位：两边", "洞位", None),
    Item("hole_unpriced", "洞：未价", "洞位", "hole"),
    Item("hole_anchor_unpriced", "洞位：锚方·未价", "洞位", "hole"),
    Item("flip_real", "翻车面标签：真实", "翻车面", "attack"),
    Item("flip_weak", "翻车面标签：弱", "翻车面", None, False),
    Item("q3a", "研究：弱方能进球（q3a ✓）", "翻车面", "attack"),
    Item("two_gates", "两道门：洞在热门 × 弱方能进球", "翻车面", "hole"),
    Item("draw_top3", "平局名次前 3（市场平局概率）", "平局", "draw"),
    Item("draw_mode", "研究：平局模式（S_draw_mode）", "平局", "draw"),
    Item("q3a_no", "研究：弱方进不了球（q3a ✗）", "平局", "draw"),
    Item("analyst_cover_draw", "研究保面是平", "平局", "draw"),
    Item("analyst_not_fav", "研究表态面不是热门", "研究", "disagree"),
    Item("conf_le2", "研究信心 ≤2", "研究", "disagree"),
)
ITEM = {it.key: it for it in ITEMS}
TOPIC_CN = {"hole": "热门有洞", "attack": "弱方能进球 / 翻车路径", "lineup": "热门阵容与研究可信度",
            "disagree": "研究与市场分歧", "draw": "平局倾向"}
DEFAULT_ORDER = ("单热门", "双(热+平)", "双(热+冷)", "双(平+冷)", "单非热门", "包", "丢")


def split(rows: list[dict], key: str) -> tuple[list[dict], list[dict]]:
    yes = [r for r in rows if r["x"].get(key) is True]
    no = [r for r in rows if r["x"].get(key) is False]
    return yes, no


# ───────────────────────── 1. 每档分布表 ─────────────────────────

def _cells(g: dict) -> str:
    f, d, w = g["fav"], g["draw"], g["dog"]
    if not f["n"]:
        return "0 | — | — | — | —"
    small = "（样本少）" if f["n"] < SMALL_N else ""
    return (f"{f['n']}{small} | {pct(f['rate'])}/{pct(d['rate'])}/{pct(w['rate'])} | "
            f"{pct(f['exp'])}/{pct(d['exp'])}/{pct(w['exp'])} | "
            f"{pp(f['res'])} [{pp(f['lo'])},{pp(f['hi'])}] | {pp(d['res'])} [{pp(d['lo'])},{pp(d['hi'])}]")


ITEM_HEAD = ("| 决策项 | 成立 n | 成立 开 热/平/冷 | 成立 市场 热/平/冷 | 成立 热门差 pp [95%] | 成立 平差 pp [95%] "
             "| 不成立 n | 不成立 开 热/平/冷 | 不成立 市场 热/平/冷 | 不成立 热门差 pp [95%] | 不成立 平差 pp [95%] | 方向（成立−不成立） |\n"
             "|---|---|---|---|---|---|---|---|---|---|---|---|")


def tier_section(rows: list[dict], tier: str, view: str) -> tuple[list[str], list[dict]]:
    sub = [r for r in rows if r["tier"][view] == tier]
    out = []
    recs = []
    if not sub:
        return [f"（{tier} 档 0 场）"], recs
    g = group_stats(sub)
    out.append(f"全档 {len(sub)} 场：开 热/平/冷 {pct(g['fav']['rate'])}/{pct(g['draw']['rate'])}/{pct(g['dog']['rate'])}，"
               f"市场 {pct(g['fav']['exp'])}/{pct(g['draw']['exp'])}/{pct(g['dog']['exp'])}，"
               f"热门差 {pp(g['fav']['res'])} [{pp(g['fav']['lo'])},{pp(g['fav']['hi'])}]，"
               f"平差 {pp(g['draw']['res'])} [{pp(g['draw']['lo'])},{pp(g['draw']['hi'])}]。\n")
    out.append(ITEM_HEAD)
    last_group = None
    for it in ITEMS:
        if it.tiers and tier not in it.tiers and view == "raw":
            # 原始档下，档专属条件只在它自己的档里出现；别的口径照样列（换档的场带着原档的标记）
            continue
        yes, no = split(sub, it.key)
        if not yes and not no:
            continue
        if it.group != last_group:
            out.append(f"| **{it.group}** | | | | | | | | | | | |")
            last_group = it.group
        gy, gn = group_stats(yes), group_stats(no)
        dname, dval = direction(gy, gn) if yes and no else ("—", float("nan"))
        if yes and no and (gy["fav"]["n"] < SMALL_N or gn["fav"]["n"] < SMALL_N):
            dname = f"样本少（{dname}）"
        out.append(f"| {it.name} | {_cells(gy)} | {_cells(gn)} | {dname} {pp(dval)} |")
        recs.append({"tier": tier, "view": view, "key": it.key, "n_yes": len(yes), "n_no": len(no),
                     "yes": gy, "no": gn, "dir": dname, "dir_d": dval,
                     "lift_fav": lift(gy["fav"], gn["fav"]), "lift_draw": lift(gy["draw"], gn["draw"]),
                     "lift_dog": lift(gy["dog"], gn["dog"])})
    # 默认动作
    out.append("\n默认动作（任九默认面，相对热门）与覆盖率（开出的面在默认面里）：\n")
    out.append("| 默认动作 | n | 占本档 | 开 热/平/冷 | 市场 热/平/冷 | 热门差 pp [95%] | 覆盖率 实/市场 | 覆盖差 pp [95%] |\n|---|---|---|---|---|---|---|---|")
    for kind in DEFAULT_ORDER:
        rr = [r for r in sub if r["default"] == kind]
        if not rr:
            continue
        gk = group_stats(rr)
        small = "（样本少）" if len(rr) < SMALL_N else ""
        if kind == "丢":
            cov = "— | —"
        else:
            c = resid([r["cover"] for r in rr], [r["cover_p"] for r in rr])
            cov = f"{pct(c['rate'])}/{pct(c['exp'])} | {pp(c['res'])} [{pp(c['lo'])},{pp(c['hi'])}]"
        out.append(f"| {kind} | {len(rr)}{small} | {pct(len(rr) / len(sub))} | "
                   f"{pct(gk['fav']['rate'])}/{pct(gk['draw']['rate'])}/{pct(gk['dog']['rate'])} | "
                   f"{pct(gk['fav']['exp'])}/{pct(gk['draw']['exp'])}/{pct(gk['dog']['exp'])} | "
                   f"{pp(gk['fav']['res'])} [{pp(gk['fav']['lo'])},{pp(gk['fav']['hi'])}] | {cov} |")
    return out, recs


# ───────────────────────── 2. 合并候选 ─────────────────────────

# 定义上互补或包含的对：合并没有信息（并集就是大的那一项），只标出来、不列候选
DEFINITIONAL = {frozenset(p) for p in (
    ("flip_real", "flip_weak"), ("hole_anchor", "two_gates"), ("q3a", "two_gates"),
    ("hole_unpriced", "hole_anchor_unpriced"), ("hole_anchor", "hole_anchor_unpriced"),
    ("anchor_fail", "warn_ge2"), ("crash", "warn_ge2"), ("rotation", "warn_ge2"),
    ("fight", "agree"), ("bb5", "agree"), ("q3a", "q3a_no"),
    # 条件的写法就是读这个字段（RUNBOOK/命令文件的定义）：② q3a ✓ 记 ✗；③ 要标弱；④＝q5 轮换窗；
    # ⑤ 打架/中性记 ✗；F20＝真实·洞在热门（⊂ 洞在锚方）；C③ 被少买面有真实路径≈翻车面标真实
    ("bb2", "q3a"), ("bb3", "flip_real"), ("bb4", "rotation"), ("bb5", "fight"),
    ("f20", "hole_anchor"), ("c3", "flip_real"),
    *(("bb_bottom", f"bb{i}") for i in range(1, 6)))}


def event_name(it: Item) -> str:
    return it.name if it.event else f"非（{it.name}）"


def event_value(r: dict, it: Item) -> bool | None:
    v = r["x"].get(it.key)
    if v is None:
        return None
    return v if it.event else not v


def merge_section(rows: list[dict], tiers: tuple[str, ...], view: str = "raw") -> tuple[list[str], list[dict]]:
    out: list[str] = []
    cands: list[dict] = []
    for tier in tiers:
        sub = [r for r in rows if r["tier"][view] == tier]
        topical = [it for it in ITEMS if it.topic and (not it.tiers or tier in it.tiers)]
        # 每项的「事件」方向（成立＝事件发生）
        ev: dict[str, dict] = {}
        for it in topical:
            yes = [r for r in sub if event_value(r, it) is True]
            no = [r for r in sub if event_value(r, it) is False]
            if len(yes) < 5 or len(no) < 5:
                continue
            gy, gn = group_stats(yes), group_stats(no)
            ev[it.key] = {"item": it, "yes": gy, "no": gn, "dir": direction(gy, gn)[0], "n": len(yes),
                          "fav_d": lift(gy["fav"], gn["fav"])["d"]}
        pair_lines = []
        for i, a in enumerate(topical):
            for b in topical[i + 1:]:
                if a.key not in ev or b.key not in ev:
                    continue
                if a.topic != b.topic and not ({a.key, b.key} & {"two_gates"} and {a.topic, b.topic} <= {"hole", "attack"}):
                    continue
                both = [r for r in sub if event_value(r, a) is not None and event_value(r, b) is not None]
                if len(both) < 10:
                    continue
                xa = [bool(event_value(r, a)) for r in both]
                xb = [bool(event_value(r, b)) for r in both]
                n11 = sum(p and q for p, q in zip(xa, xb, strict=True))
                n_or = sum(p or q for p, q in zip(xa, xb, strict=True))
                ph = phi(xa, xb)
                jac = n11 / n_or if n_or else float("nan")
                pa = n11 / sum(xa) if sum(xa) else float("nan")
                pb = n11 / sum(xb) if sum(xb) else float("nan")
                da, db = ev[a.key]["dir"], ev[b.key]["dir"]
                fa, fb = ev[a.key]["fav_d"], ev[b.key]["fav_d"]
                # 同向：三面里推得最多的同一面；或两项都把热门压低 ≥3pp（平与冷之间怎么分不论）
                same_dir = (da == db and da != "中性") or (fa <= -DIR_PP and fb <= -DIR_PP) or (fa >= DIR_PP and fb >= DIR_PP)
                if same_dir and da != db:
                    da, db = f"{da}（热门{pp(fa)}）", f"{db}（热门{pp(fb)}）"
                # 共现高：phi ≥0.30（排除两项都常见造成的高 Jaccard）且 Jaccard ≥0.40 或条件率任一 ≥60%
                high = (ph == ph and ph >= MERGE_PHI) and ((jac == jac and jac >= MERGE_JAC)
                                                         or max(pa if pa == pa else 0, pb if pb == pb else 0) >= 0.60)
                definitional = frozenset((a.key, b.key)) in DEFINITIONAL
                nested = not definitional and max(pa if pa == pa else 0, pb if pb == pb else 0) >= 0.99
                if definitional or nested:
                    same_dir = False
                tag = "定义包含/互补" if definitional else "数据上一项包含另一项（并集＝大的那项）" if nested else "**合并候选**" if (same_dir and high) else ("同向但共现低" if same_dir else
                                                              ("共现高但方向不同" if high else ""))
                pair_lines.append(f"| {event_name(a)} ↔ {event_name(b)} | {TOPIC_CN.get(a.topic, a.topic)} | {len(both)} | {n11} | "
                                  f"{pct(pa)} / {pct(pb)} | {jac:.2f} | {ph:+.2f} | {da} / {db} | {tag} |")
                if same_dir and high:
                    face = ev[a.key]["dir"] if ev[a.key]["dir"] == ev[b.key]["dir"] else ("压热门" if fa < 0 else "推热门")
                    cands.append({"tier": tier, "a": a, "b": b, "phi": ph, "jac": jac, "dir": face})
        if pair_lines:
            out.append(f"\n#### {tier} 档（{view}）同主题两两共现\n")
            out.append("| 事件对（成立＝事件发生） | 主题 | 两项都可判 n | 同时发生 | P(B|A) / P(A|B) | Jaccard | phi | 各自方向 | 判读 |\n|---|---|---|---|---|---|---|---|---|")
            out.extend(pair_lines)
    return out, cands


def merged_compare(rows: list[dict], cand: dict, view: str = "raw") -> list[str]:
    tier, a, b = cand["tier"], cand["a"], cand["b"]
    sub = [r for r in rows if r["tier"][view] == tier]
    face = {"推平": "draw", "推冷": "dog"}.get(cand["dir"], "fav")
    lines = [f"\n**{tier} 档：{event_name(a)} ∪ {event_name(b)}**（方向 {cand['dir']}，phi {cand['phi']:+.2f}，Jaccard {cand['jac']:.2f}；"
             f"区分力看「{OUT_CN[face]}」面的成立−不成立残差差）\n",
             "| 组 | 事件发生 n | 开 热/平/冷 | 市场 热/平/冷 | 热门差 pp | 平差 pp | 不发生 n | 区分（发生−不发生）pp [95%] | z |",
             "|---|---|---|---|---|---|---|---|---|"]

    def row_for(label, pred):
        yes = [r for r in sub if pred(r) is True]
        no = [r for r in sub if pred(r) is False]
        gy, gn = group_stats(yes), group_stats(no)
        lf = lift(gy[face], gn[face])
        small = "（样本少）" if len(yes) < SMALL_N else ""
        if not yes:
            return f"| {label} | 0 | | | | | {len(no)} | | |"
        return (f"| {label} | {len(yes)}{small} | {pct(gy['fav']['rate'])}/{pct(gy['draw']['rate'])}/{pct(gy['dog']['rate'])} | "
                f"{pct(gy['fav']['exp'])}/{pct(gy['draw']['exp'])}/{pct(gy['dog']['exp'])} | {pp(gy['fav']['res'])} | {pp(gy['draw']['res'])} | "
                f"{len(no)} | {pp(lf['d'])} [{pp(lf['lo'])},{pp(lf['hi'])}] | {lf['z']:+.2f} |")

    def orp(r):
        va, vb = event_value(r, a), event_value(r, b)
        if va is True or vb is True:
            return True
        if va is False and vb is False:
            return False
        return None

    def andp(r):
        va, vb = event_value(r, a), event_value(r, b)
        if va is None or vb is None:
            return None
        return va and vb
    zs = {}
    for label, pred in ((event_name(a), lambda r: event_value(r, a)), (event_name(b), lambda r: event_value(r, b)),
                        ("并集（任一发生）", orp), ("交集（两项都发生）", andp)):
        lines.append(row_for(label, pred))
        yes = [r for r in sub if pred(r) is True]
        no = [r for r in sub if pred(r) is False]
        zs[label] = (lift(group_stats(yes)[face], group_stats(no)[face]) if yes and no else {"z": float("nan"), "d": float("nan")}, len(yes))
    single = max(abs(zs[event_name(a)][0]["z"]), abs(zs[event_name(b)][0]["z"]))
    best = max(("并集（任一发生）", "交集（两项都发生）"), key=lambda k: abs(zs[k][0]["z"]) if zs[k][0]["z"] == zs[k][0]["z"] else -1)
    bz = zs[best][0]["z"]
    better = bz == bz and abs(bz) > single + 0.2
    verdict = (f"{best}的 |z| {abs(bz):.2f} 比单项最好的 {single:.2f} 高 → 合并后更能区分（仍看区间）" if better else
               f"合并后 |z| 最好 {abs(bz):.2f}，单项最好 {single:.2f} → 合并不更能区分，留单项或只合并展示")
    lines.append(f"\n判读：{verdict}。")
    cand["verdict"] = {"better": better, "best": best, "z_best": bz, "z_single": single, "face": face,
                       "n_best": zs[best][1], "d_best": zs[best][0]["d"]}
    return lines


# ───────────────────────── 3. 版型 × 盘面 ─────────────────────────

def shape_section(data: Path, seed: int) -> tuple[list[str], dict]:
    """150 期票形重放（¥800 口径）按盘面分组。票形、结算与汇总取 `shape_difficulty_backtest`；
    带包的任九形在本仓 main 线的版本里还没有 `packs` 参数，这里按 51bca37b 的同一写法补一个。"""
    from experiments import shape_difficulty_backtest as sdb
    from nutmeg.gym.prizes import load_prizes

    def renjiu_packs(s: int, d: int, packs: int, mult: int = 1):
        assert s + d + packs == 9

        def make(o):
            nine = sdb.ranked(o)[:9]
            singles = {m.no for m in sorted(nine, key=lambda m: -sdb.mp(m))[:s]}
            rest = [m for m in nine if m.no not in singles]
            full = {m.no for m in sorted(rest, key=lambda m: (sdb.mp(m), -m.no))[:packs]}
            return sdb.Ticket("renjiu", {m.no: (sdb.order(m)[0] if m.no in singles else "310" if m.no in full
                                                else sdb.top2(m)) for m in nine}, mult)
        return make

    shapes = {
        "R-1单8双": sdb.renjiu_sd(1, 8),
        "R-2单7双": sdb.renjiu_sd(2, 7),
        "R-3单6双": sdb.renjiu_sd(3, 6),
        "R-4单5双": sdb.renjiu_sd(4, 5),
        "R-5单4双": sdb.renjiu_sd(5, 4),
        "R-2单6双1包(¥384)": renjiu_packs(2, 6, 1),
        "R-1单7双1包(¥768)": renjiu_packs(1, 7, 1),
        "R-2单5双2包(¥576)": renjiu_packs(2, 5, 2),
        "R-丢光C(帽800)": sdb.drop_c(800),
        "R-白防线(¥256)": sdb.white_line("renjiu", 256),
        "R-白防线(¥768)": sdb.white_line("renjiu", 768),
        "S-6单8双(¥512)": sdb.sfc_sd(6),
        "S-7单7双(¥256)": sdb.sfc_sd(7),
        "S-6单7双1包(¥768)": sdb.sfc_sd(6, 1),
        "S-7单5双2包(¥576)": sdb.sfc_sd(7, 2),
        "S-白防线(¥768)": sdb.white_line("sfc", 768),
    }
    rng = random.Random(seed)
    zdir = data / "zucai"
    prizes = load_prizes(zdir)
    obs = sdb.load_observations(zdir)
    issues = [o.issue for o in obs]
    prev_pool = {i: (prizes[issues[k - 1]].get("pool_after") or 0.0) if k else 0.0 for k, i in enumerate(issues)}
    M = {o.issue: sdb.metrics(o) for o in obs}
    recs: dict[str, dict[str, object]] = {}
    for name, make in shapes.items():
        rr = {}
        for o in obs:
            t = make(o)
            if t is None:
                continue
            assert t.cost <= 800, (name, o.issue, t.cost)
            rr[o.issue] = sdb.settle(t, o, prizes[o.issue], prev_pool[o.issue])
        recs[name] = rr
    lp = sorted(M[i]["lfav9"] for i in issues)
    cuts = [lp[int(len(lp) / 3)], lp[int(2 * len(lp) / 3)]]

    def nC(i):
        return 14 - M[i]["nABb"] - M[i]["nD"]
    groupings = {
        "nA+nB（≥65 的场数）": lambda i: ("0–1" if M[i]["nAB"] <= 1 else "2" if M[i]["nAB"] == 2 else "3"
                                     if M[i]["nAB"] == 3 else "4" if M[i]["nAB"] == 4 else "≥5"),
        "C 档场数（45–56）": lambda i: ("≤3" if nC(i) <= 3 else "4–5" if nC(i) <= 5 else "6–7" if nC(i) <= 7 else "≥8"),
        "D 档场数（<45）": lambda i: ("0–1" if M[i]["nD"] <= 1 else "2–3" if M[i]["nD"] <= 3 else "4–5"
                                   if M[i]["nD"] <= 5 else "≥6"),
        "P9 难度三段": lambda i: ("难" if M[i]["lfav9"] < cuts[0] else "中" if M[i]["lfav9"] < cuts[1] else "易"),
    }
    order = {"nA+nB（≥65 的场数）": ["0–1", "2", "3", "4", "≥5"], "C 档场数（45–56）": ["≤3", "4–5", "6–7", "≥8"],
             "D 档场数（<45）": ["0–1", "2–3", "4–5", "≥6"], "P9 难度三段": ["难", "中", "易"]}
    out = [f"样本：{len(obs)} 期（{issues[0]}–{issues[-1]}），票形与结算同 `shape_difficulty_backtest`（¥800 口径，"
           f"每形单票 ≤¥800），奖金为官方单注按 n/(n+k) 稀释、税前。P9 三段切点 log {cuts[0]:.2f} / {cuts[1]:.2f}"
           f"（＝{math.exp(cuts[0]):.2%} / {math.exp(cuts[1]):.2%}）。\n"]
    js: dict = {"issues": len(obs), "cuts": cuts, "groups": {}}
    for gname, gf in groupings.items():
        g_of = {i: gf(i) for i in issues}
        keys = order[gname]
        cnt = Counter(g_of.values())
        out.append(f"\n#### 按 {gname}\n")
        out.append("期数：" + "，".join(f"{k} {cnt.get(k, 0)} 期" + ("（样本少）" if cnt.get(k, 0) < SMALL_N else "")
                                     for k in keys) + "\n")
        out.append("| 版型 | " + " | ".join(f"{k}：中/期 · 预期 · 中时奖金中位 · ROI [95%] · 去最大一注" for k in keys) + " |")
        out.append("|---" * (len(keys) + 1) + "|")
        js["groups"][gname] = {}
        best: dict[str, list] = defaultdict(list)
        for name, rr in recs.items():
            cells = []
            for k in keys:
                sel = [r for i, r in rr.items() if g_of[i] == k]
                if not sel:
                    cells.append("—")
                    continue
                s = sdb.summarize(sel, rng)
                js["groups"][gname].setdefault(k, {})[name] = {kk: s[kk] for kk in ("n", "hits", "exp_hits", "roi", "ci", "med_prize", "cost_mean", "roi_ex_top")}
                best[k].append((s["roi"], name, s["hits"], s["n"]))
                cells.append(f"{s['hits']}/{s['n']} · {s['exp_hits']:.1f} · ¥{s['med_prize']:,.0f} · "
                             f"{100 * s['roi']:+.0f}% [{100 * s['ci'][0]:+.0f},{100 * s['ci'][1]:+.0f}] · 去最大 {100 * s['roi_ex_top']:+.0f}%")
            out.append(f"| {name} | " + " | ".join(cells) + " |")
        out.append("\n本组 ROI 最高的版型（中 ≥2 次才列；只看排序，区间见上表）：" + "；".join(
            f"{k}：" + (" > ".join(f"{n}（{100 * r:+.0f}%，中 {h}/{nn}）" for r, n, h, nn in
                                   sorted([b for b in best[k] if b[2] >= 2], reverse=True)[:3]) or "无")
            for k in keys) + "\n")
    js["per_issue"] = {i: {"nAB": M[i]["nAB"], "nC": nC(i), "nD": M[i]["nD"], "lfav9": M[i]["lfav9"]} for i in issues}
    js["shape_totals"] = {name: {"n": len(rr), "hits": sum(r.hit for r in rr.values())} for name, rr in recs.items()}
    return out, js


def market_baseline(data: Path) -> list[str]:
    """150 期 zgzcw 板面（与票形回测同一底座）：纯市场各档热门 / 平 / 冷 实开对市场，三种档口径。"""
    from nutmeg.decision.crowd_model import load_observations

    obs = load_observations(data / "zucai")
    rows = []
    for o in obs:
        for m in o.board:
            res = o.results[m.no - 1]
            if res not in ("3", "1", "0"):
                continue
            fav = max(m.p, key=lambda k: (m.p[k], -"310".index(k)))
            if fav == "1":
                continue
            dog = "0" if fav == "3" else "3"
            fair = {"home": m.p["3"], "draw": m.p["1"], "away": m.p["0"]}
            rows.append({"tier": {"raw": tier_of(m.p[fav]), "edge": read_tier_of(m.p[fav]),
                                  "corr": tier_of(corrected(fair)[SIDE[fav]])},
                         "p": {"fav": m.p[fav], "draw": m.p["1"], "dog": m.p[dog]},
                         "y": {"fav": int(res == fav), "draw": int(res == "1"), "dog": int(res == dog)}})
    head = f"{len(obs)} 期（{obs[0].issue}–{obs[-1].issue}）{len(rows)} 场（作废与平局为最大面的场除外），市场＝zgzcw 欧赔比例去水（票形回测同一底座）。\n"
    return baseline_table(rows, head)


def market_baseline_500(data: Path) -> list[str]:
    """`<期>-odds.json`（500.com 在售页多家均值，比例去水）对官方赛果——任务给的参考数用的就是这份。"""
    zdir = data / "zucai"
    results = read_json(zdir / "official-results.json", {}) or {}
    rows, issues = [], []
    for f in sorted(zdir.glob("*-odds.json")):
        m = re.fullmatch(r"(\d+)-odds\.json", f.name)
        res = str(results.get(m.group(1)) or "").split() if m else []
        doc = read_json(f, {}) if len(res) == 14 else {}
        ms = (doc or {}).get("matches")
        if not isinstance(ms, list) or not ms or not isinstance(ms[0], dict):
            continue
        issues.append(m.group(1))
        for mt in ms:
            o = res[int(mt["match_no"]) - 1]
            try:
                q = {"3": 1 / mt["home"], "1": 1 / mt["draw"], "0": 1 / mt["away"]}
            except (TypeError, ZeroDivisionError, KeyError):
                continue
            if o not in ("3", "1", "0"):
                continue
            tot = sum(q.values())
            p = {k: v / tot for k, v in q.items()}
            fav = max(p, key=p.get)
            if fav == "1":
                continue
            dog = "0" if fav == "3" else "3"
            fair = {"home": p["3"], "draw": p["1"], "away": p["0"]}
            rows.append({"tier": {"raw": tier_of(p[fav]), "edge": read_tier_of(p[fav]),
                                  "corr": tier_of(corrected(fair)[SIDE[fav]])},
                         "p": {"fav": p[fav], "draw": p["1"], "dog": p[dog]},
                         "y": {"fav": int(o == fav), "draw": int(o == "1"), "dog": int(o == dog)}})
    if not issues:
        return ["（没有 `<期>-odds.json`）"]
    head = (f"{len(issues)} 期（{issues[0]}–{issues[-1]}）{len(rows)} 场，市场＝`<期>-odds.json`（500.com 在售页多家均值）"
            f"比例去水。目录里 `*-odds.json` 共 {len(list(zdir.glob('*-odds.json')))} 个文件（含 closing/extra 等变体），"
            "按期去重后是这些期。\n")
    return baseline_table(rows, head)


def baseline_table(rows: list[dict], head: str) -> list[str]:
    out = [head,
           "| 口径 | 档 | n | 开 热/平/冷 | 市场 热/平/冷 | 热门差 pp [95%] | 平差 pp [95%] | 冷差 pp [95%] |",
           "|---|---|---|---|---|---|---|---|"]
    for view, vcn in VIEWS:
        for t in TIER_ORDER:
            sub = [r for r in rows if r["tier"][view] == t]
            if not sub:
                continue
            g = group_stats(sub)
            out.append(f"| {vcn} | {t} | {len(sub)} | {pct(g['fav']['rate'])}/{pct(g['draw']['rate'])}/{pct(g['dog']['rate'])} | "
                       f"{pct(g['fav']['exp'])}/{pct(g['draw']['exp'])}/{pct(g['dog']['exp'])} | "
                       + " | ".join(f"{pp(g[o]['res'])} [{pp(g[o]['lo'])},{pp(g[o]['hi'])}]" for o in OUTS) + " |")
    return out


# ───────────────────────── S：决策样本表（研究侧代理） ─────────────────────────

S_ITEMS = (("hole_fav", "洞在热门"), ("hole_fav_unpriced", "洞在热门且未价"), ("opp_scores", "弱方能进球（q3a ✓）"),
           ("two_gates", "两道门"), ("anchor_fail", "锚方 fail"), ("crash", "崩塌候选"), ("rotation", "轮换窗口"),
           ("warn_ge2", "预警 ≥2"), ("upset_real", "翻车路径标真实"), ("upset_weak", "翻车路径标弱"),
           ("draw_mode", "研究答平局模式"), ("analyst_not_fav", "研究表态不是热门"), ("conf_le2", "研究信心 ≤2"))


def samples_section(repo: Path) -> list[str]:
    from experiments.licence_conditions_review import load_samples

    S = load_samples(repo)
    rows = [{"tier": {"raw": tier_of(r["p_fav"])}, "p": {"fav": r["p_fav"], "draw": r["p_draw"], "dog": r["p_dog"]},
             "y": {"fav": r["y_fav"], "draw": r["y_draw"], "dog": r["y_dog"]}, "x": r["x"]} for r in S]
    out = [f"决策样本表研究 prospective 且有赛果的行 {len(rows)} 场（竞彩＋足彩，与 Z 有重叠；只有研究侧代理项，没有分析包的 ①–⑤ 与旗标）。\n",
           "| 档 | 决策项 | 成立 n | 成立 开 热/平/冷 | 成立 市场 热/平/冷 | 成立 热门差 [95%] | 成立 平差 [95%] | 不成立 n | 不成立 热门差 | 不成立 平差 | 区分 热门 pp [95%] | 方向 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in TIER_ORDER:
        sub = [r for r in rows if r["tier"]["raw"] == t]
        if not sub:
            continue
        g = group_stats(sub)
        out.append(f"| **{t}** | 全档 | {len(sub)} | {pct(g['fav']['rate'])}/{pct(g['draw']['rate'])}/{pct(g['dog']['rate'])} | "
                   f"{pct(g['fav']['exp'])}/{pct(g['draw']['exp'])}/{pct(g['dog']['exp'])} | {pp(g['fav']['res'])} [{pp(g['fav']['lo'])},{pp(g['fav']['hi'])}] | "
                   f"{pp(g['draw']['res'])} [{pp(g['draw']['lo'])},{pp(g['draw']['hi'])}] | | | | | |")
        for key, name in S_ITEMS:
            yes = [r for r in sub if r["x"].get(key)]
            no = [r for r in sub if not r["x"].get(key)]
            if not yes:
                continue
            gy, gn = group_stats(yes), group_stats(no)
            lf = lift(gy["fav"], gn["fav"])
            dname = direction(gy, gn)[0] if no else "—"
            small = "（样本少）" if len(yes) < SMALL_N else ""
            out.append(f"| {t} | {name} | {len(yes)}{small} | {pct(gy['fav']['rate'])}/{pct(gy['draw']['rate'])}/{pct(gy['dog']['rate'])} | "
                       f"{pct(gy['fav']['exp'])}/{pct(gy['draw']['exp'])}/{pct(gy['dog']['exp'])} | {pp(gy['fav']['res'])} [{pp(gy['fav']['lo'])},{pp(gy['fav']['hi'])}] | "
                       f"{pp(gy['draw']['res'])} [{pp(gy['draw']['lo'])},{pp(gy['draw']['hi'])}] | {len(no)} | {pp(gn['fav']['res'])} | {pp(gn['draw']['res'])} | "
                       f"{pp(lf['d'])} [{pp(lf['lo'])},{pp(lf['hi'])}] | {dname if len(yes) >= SMALL_N else '样本少'} |")
    return out


# ───────────────────────── 主流程 ─────────────────────────

def corrected_compact(rows: list[dict]) -> list[str]:
    """偏差修正口径只作对照：每档每项一格「成立 n · 热门差」，与原始档并排。"""
    out = ["| 决策项 | " + " | ".join(f"{t} 原始 / 修正" for t in TIER_ORDER) + " |", "|---" * (len(TIER_ORDER) + 1) + "|"]
    for it in ITEMS:
        cells = []
        any_ = False
        for t in TIER_ORDER:
            parts = []
            for view in ("raw", "corr"):
                sub = [r for r in rows if r["tier"][view] == t]
                yes, _ = split(sub, it.key)
                if yes:
                    any_ = True
                    g = group_stats(yes)["fav"]
                    parts.append(f"{len(yes)}·{pp(g['res'])}" + ("*" if len(yes) < SMALL_N else ""))
                else:
                    parts.append("—")
            cells.append(" / ".join(parts))
        if any_:
            out.append(f"| {it.name} | " + " | ".join(cells) + " |")
    out.append("\n格内「n·热门差 pp」；* ＝n<10 样本少。")
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/Users/jz71/Projects/Nutmeg/.nutmeg-data")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--first", type=int, default=26152)
    ap.add_argument("--last", type=int, default=26184)
    ap.add_argument("--out", help="主报告（原始档分档表 + 合并 + 版型）；不给则打到标准输出")
    ap.add_argument("--appendix", help="附表：边线读法档与偏差修正口径档的完整分档表")
    ap.add_argument("--json")
    ap.add_argument("--merged-json", help="分析包页「同档历史」用的合并四行分组数据；"
                    "给某一期出页时用 --last <期-1>，历史就不含本期")
    ap.add_argument("--no-report", action="store_true", help="只写 --merged-json，不出报告与附表")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--no-shapes", action="store_true")
    a = ap.parse_args(argv)
    data = Path(a.data)
    rows, meta = load_rows(data, a.first, a.last)
    if a.merged_json:
        Path(a.merged_json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.merged_json).write_text(json.dumps(merged_history(rows, a.first, a.last, meta),
                                                  ensure_ascii=False, indent=1))
    if a.no_report:
        return
    L: list[str] = []
    w = L.append
    w(f"# 分档决策项分布 · 原始读数（期 {a.first}–{a.last}）\n")
    w(f"Z 分析包行 {meta['rows']} 场（{meta.get('issues', 0)} 期；作废 {meta.get('void', 0)}、平局为最大面 {meta.get('draw_fav', 0)}、"
      f"缺包 {meta.get('no_packet', 0)} 期、缺赛果 {meta.get('no_result', 0)} 期除外）。档按 legs-base fair 重算；"
      f"与包里写的档不同的 {meta['tier_pk_mismatch']} 场（按边线读法比 {meta['tier_pk_mismatch_edge']} 场）。\n")
    cnt = {v: Counter(r["tier"][v] for r in rows) for v, _ in VIEWS}
    w("| 口径 | " + " | ".join(TIER_ORDER) + " |\n|---" * 1 + "|---" * len(TIER_ORDER) + "|")
    for v, vcn in VIEWS:
        w(f"| {vcn} | " + " | ".join(str(cnt[v].get(t, 0)) for t in TIER_ORDER) + " |")
    w("\n## M 纯市场各档基线\n")
    w("### M1 500.com 均值赔率（任务参考数的口径）\n")
    L.extend(market_baseline_500(data))
    w("\n### M2 zgzcw 欧赔（票形回测的底座）\n")
    L.extend(market_baseline(data))
    w("\n## 1. 每档决策项分布（原始档）\n")
    all_recs = []
    for t in TIER_ORDER:
        w(f"\n### {t} 档\n")
        sec, recs = tier_section(rows, t, "raw")
        L.extend(sec)
        all_recs.extend(recs)
    w("\n### 1x 偏差修正口径（对照列）\n")
    L.extend(corrected_compact(rows))
    w("\n### 1y 决策样本表（研究侧代理，原始档）\n")
    L.extend(samples_section(Path(a.repo)))
    w("\n## 2. 同向同事件合并（原始档）\n")
    msec, cands = merge_section(rows, TIER_ORDER, "raw")
    L.extend(msec)
    w("\n### 2b 合并候选：并集 / 交集 对单项\n")
    if not cands:
        w("没有同时满足「同主题、同方向、phi ≥0.30 或 Jaccard ≥0.40、两项各 ≥5 场」的对。")
    for c in cands:
        L.extend(merged_compare(rows, c))
    shapes_js = None
    if not a.no_shapes:
        w("\n## 3. 版型 × 盘面（¥800 口径）\n")
        ssec, shapes_js = shape_section(data, a.seed)
        L.extend(ssec)
    text = "\n".join(L) + "\n"
    if a.out:
        Path(a.out).write_text(text)
    else:
        print(text)
    if a.appendix:
        A: list[str] = [f"# 分档决策项分布 · 附表（期 {a.first}–{a.last}）\n",
                        "档专属条件（B/b 五条、C 档条件、A 档条件）在这两种口径下跟着场走：换了档的场带着出包时那一档的标记。\n"]
        for view, vcn in VIEWS[1:]:
            A.append(f"\n## {vcn}\n")
            for t in TIER_ORDER:
                A.append(f"\n### {t} 档（{vcn}）\n")
                sec, recs = tier_section(rows, t, view)
                A.extend(sec)
                all_recs.extend(recs)
            A.append(f"\n### 合并（{vcn}）\n")
            A.extend(merge_section(rows, TIER_ORDER, view)[0])
        Path(a.appendix).write_text("\n".join(A) + "\n")
    if a.json:
        Path(a.json).write_text(json.dumps({"meta": meta, "items": all_recs, "candidates": [
            {"tier": c["tier"], "a": c["a"].key, "b": c["b"].key, "phi": c["phi"], "jac": c["jac"], "dir": c["dir"]}
            for c in cands], "shapes": shapes_js}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
