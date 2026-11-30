"""边线场（2026-11-16，只展示）：系统 P 落在档位线附近的场。

比例去水把热门低估 2–4pp（证据 docs/superpowers/evidence/2026-11-16-frontier-retrofit.md）：
78.9% 与 80.3% 不是两种状态，可现在一个落 B 档、一个落 A 档，默认动作跟着翻。这里把
「离档位线 ≤2pp」或「换成偏差修正口径会换档」的场列出来，给分析包 §0 抄；不改档、不改默认动作。
修正口径＝平局保留比例值、主客两面带指数（`prices.devig_power`），指数取外部开发集定出的 1.09
（验证集与上赛季竞彩自拟合是 1.14–1.15，所以这里的修正量是偏小的一头）。
"""
from __future__ import annotations

from nutmeg.data.prices import devig_power

TIER_LINES = (("A", 0.80), ("B", 0.65), ("b", 0.57), ("C", 0.45))   # 分析包 §2a 的档位线
TIER_LINE = dict(TIER_LINES)          # 档 → 下限；别处要用某一条线从这里取，不手抄数字
TIER_ORDER = (*TIER_LINE, "D")
EDGE_PP = 2.0
DISPLAY_BETA = 1.09
_FACE_NAME = {"home": "主胜", "draw": "平局", "away": "客胜"}
_EPS = 1e-9   # 0.57 × 100 在浮点里是 56.99999999999999：比较留一点余量，恰在线上的算线内


def tier_of(p: float) -> str:
    """最大面概率（0–1）→ 档。档位线只有这一处实现（守卫 `tier_lines`）。"""
    return next((name for name, line in TIER_LINES if p >= line - _EPS), "D")


def read_tier_of(p: float) -> str:
    """边线读法（规则 a 补条）：落在某条线上方 ≤EDGE_PP 的，按下一档读；只降不升。"""
    raw = tier_of(p)
    line = TIER_LINE.get(raw)
    if line is not None and (p - line) * 100 <= EDGE_PP + _EPS:
        return TIER_ORDER[TIER_ORDER.index(raw) + 1]
    return raw


def corrected(fair: dict[str, float]) -> dict[str, float]:
    """比例口径的三面概率 → 偏差修正口径（把概率当 1/赔率 喂回唯一实现）。"""
    return devig_power({face: 1.0 / p for face, p in fair.items() if p > 0},
                       DISPLAY_BETA, fixed=("draw",))


def edge_lines(legs: dict[str, dict]) -> list[str]:
    out = []
    for no in sorted(legs, key=int):
        fair = {f: float(p) for f, p in (legs[no].get("fair") or {}).items()}
        if len(fair) != 3:
            continue
        face = max(fair, key=fair.get)
        p, fixed_p = fair[face], corrected(fair)[face]
        name, line = min(TIER_LINES, key=lambda t: abs(p - t[1]))
        gap = abs(p - line) * 100
        flips = tier_of(fixed_p) != tier_of(p)
        if gap > EDGE_PP and not flips:
            continue
        text = (f"场 {no} {legs[no].get('name', '').split('·')[0]}：{_FACE_NAME[face]} {p:.1%}"
                f"（{tier_of(p)} 档，离 {name} 线 {line:.0%} 差 {gap:.1f}pp）；"
                f"修正口径 {fixed_p:.1%}")
        out.append(text + (f" → {tier_of(fixed_p)} 档" if flips else "，不换档"))
    return out
