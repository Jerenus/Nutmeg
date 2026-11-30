"""系统一工作版·风格台账（设计稿 §8；Jun 11-30「追踪风格分布」）。

赛后按类型表 t0 原口径（比例去水价、`match_types.label_post` / `implied`）打五类标签，按
赛事原名 × 开球月汇总：场数、各类实际出现率、市场隐含率、平局率、场均进球。翻车只在有 ≥57% 热门的
场里数（分母是 hot_n）。只读、只展示，不进任何读数或默认动作。
"""
from __future__ import annotations

from nutmeg.decision import match_types as mt
from nutmeg.decision.s1_calib import implied_types
from nutmeg.decision.s1_situations import MatchView

STYLE = ("upset", "stalemate", "cagey", "shootout", "rout")
_TYPES = tuple(t for t in mt.TYPES if t.id in STYLE)
NAMES = {t.id: t.name for t in _TYPES}
UNLABELLED = "未标赛事"


def _hot(v: MatchView) -> bool:
    return v.fair[v.fav] >= mt.HOT


def ledger(views: list[MatchView]) -> list[dict]:
    """有比分的视图 → 每个（赛事, 月）一行。"""
    cells: dict[tuple[str, str], dict] = {}
    for v in views:
        if v.ft is None or not v.day:
            continue
        key = (v.competition or UNLABELLED, v.day[:7])
        c = cells.setdefault(key, {"n": 0, "hot_n": 0, "goals": 0, "draws": 0,
                                   "act": dict.fromkeys(STYLE, 0.0),
                                   "imp": dict.fromkeys(STYLE, 0.0)})
        lab = mt.label_post(v.ht, v.ft, v.fair, types=_TYPES)
        imp = implied_types(v.fair, STYLE)
        c["n"] += 1
        c["goals"] += v.ft[0] + v.ft[1]
        c["draws"] += v.ft[0] == v.ft[1]
        hot = _hot(v)
        c["hot_n"] += hot
        for t in STYLE:
            if t == "upset" and not hot:
                continue
            c["act"][t] += bool(lab[t])
            c["imp"][t] += imp[t] or 0.0
    out = []
    for (comp, month), c in cells.items():
        den = {t: (c["hot_n"] if t == "upset" else c["n"]) for t in STYLE}
        out.append({"competition": comp, "month": month, "n": c["n"], "hot_n": c["hot_n"],
                    "actual": {t: (c["act"][t] / den[t] if den[t] else None) for t in STYLE},
                    "implied": {t: (c["imp"][t] / den[t] if den[t] else None) for t in STYLE},
                    "draw_rate": c["draws"] / c["n"], "goals": c["goals"] / c["n"]})
    out.sort(key=lambda r: (r["month"], -r["n"], r["competition"]))
    return out


def _cell(a, i) -> str:
    if a is None:
        return "—"
    return f"{a * 100:.0f}（{(a - i) * 100:+.0f}）"


def render(rows: list[dict], *, min_n: int = 10) -> str:
    """markdown 表：各类「实际%（实际 − 隐含 pp）」；n < min_n 的行只列不读。"""
    head = ("| 月 | 赛事 | 场 | " + " | ".join(NAMES[t] for t in STYLE)
            + " | 平局率 | 场均进球 | |\n|" + "---|" * (len(STYLE) + 6) + "\n")
    lines = []
    for r in rows:
        cells = " | ".join(_cell(r["actual"][t], r["implied"][t] or 0.0) for t in STYLE)
        note = "只列" if r["n"] < min_n else ""
        lines.append(f"| {r['month']} | {r['competition']} | {r['n']} | {cells} | "
                     f"{r['draw_rate'] * 100:.0f}% | {r['goals']:.2f} | {note} |")
    return head + "\n".join(lines) + "\n"
