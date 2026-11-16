"""赔率 → 概率的唯一去水实现（2026-10-08 第二轮瘦身 B5）。

此前 decision/market_data、decision/jczq_board、data/fcom500、decision/microstructure 各一份；
jczq_board 那份遇 0 赔率直接除零。
"""
from __future__ import annotations


def devig(odds: dict) -> dict[str, float]:
    """任意键赔率 → 去水 fair 概率（1/赔率 归一，和≈1）。

    不可解析或非正的赔率剔除；全部不可用 → {}。需要三面齐全的调用方自己检查键。"""
    inverse: dict[str, float] = {}
    for key, value in (odds or {}).items():
        try:
            price = float(value)
        except (TypeError, ValueError):
            continue
        if price > 0:
            inverse[key] = 1.0 / price
    total = sum(inverse.values())
    if total <= 0:
        return {}
    return {key: value / total for key, value in inverse.items()}


def devig_power(odds: dict, beta: float, *, fixed: tuple[str, ...] = ()) -> dict[str, float]:
    """偏差修正去水：`fixed` 里的面保留比例值，其余面按 (1/赔率)^beta 分剩余概率。

    beta=1 即 `devig`；beta>1 抬高热门、压低冷门（比例去水的已知偏差方向相反）。
    2026-11-16 起只供预筛标定用，belief 仍是 `devig`（切换要 Jun 定）。"""
    base = devig(odds)
    kept = {key: base[key] for key in fixed if key in base}
    free = {key: value ** beta for key, value in base.items() if key not in kept}
    total = sum(free.values())
    rest = 1.0 - sum(kept.values())
    return {key: kept[key] if key in kept else rest * free[key] / total for key in base}


def devig_rounded(odds: dict[str, float]) -> dict[str, float]:
    """`devig` rounded to 6 dp for stored snapshots (`MarketOdds.fair_probability`).

    The rounding delta is absorbed into the largest bucket so the result
    sums to exactly 1.0 (mirrors ``dixon_coles._normalize_bucket_map``)."""
    fair = {k: round(v, 6) for k, v in devig(odds).items()}
    if not fair:
        return {}
    delta = round(1.0 - sum(fair.values()), 6)
    if delta:
        strongest = max(fair, key=fair.get)
        fair[strongest] = round(fair[strongest] + delta, 6)
    return fair
