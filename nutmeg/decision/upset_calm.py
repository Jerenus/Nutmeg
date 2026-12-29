# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验草稿（拟用编号 F32）「翻车面『放心』档：热门真的比别的场少翻车吗」（2026-12-29）。

**草稿：没登记、没接线。** 登记稿 `docs/superpowers/evidence/2026-12-29-upset-calm-prereg-draft.md`，原件草稿
`experiments/registry/_draft_F32.json`。门槛、起算日、到期日等 Jun 定；定了才接 `rsi grade`。

计数口径（登记后、读数前不改）：
- 样本表视图（`match_prospective.load`，与 F27 同一份）里：研究落盘早于开球、有赛果、热门按比例去水 ≥45%、平局不是最大面。
  足彩与竞彩深研场都算，同一场只算一次。档位＝`upset_tier.tier`（分法版本钉死）。
- 主读数＝「放心」档的（实际翻车 − 市场预期）减其余有档的场（警报与不亮）的同一读数，每 100 场；负数＝放心的场更少翻车。
  翻车＝热门没赢；市场预期＝1 − 修正去水的热门价。「判不了」两边都不进，只报场数。
- 按开球先后，放心＋警报＋不亮首次满门槛就读那一批，只读一次。满之前只给场数（`progress`）。
"""
from __future__ import annotations

import math
from collections.abc import Sequence

from nutmeg.decision import upset_tier as ut
from nutmeg.decision.match_prospective import Z95, _base

EXP_ID = "F32"
DATE_FROM = "2027-01-01"
"""北京时间开球日起点（草稿值）：不早于登记日的次日，也不早于 26191 起用三档之后；登记时照实际日子改。"""
N_MIN = 923
"""门槛草稿值（有档可判的场数）；更严备选 1,442 与 3,691。"""
PIN_TIER = "A6/B2-v1"
PIN_VIEW = "v4"
READABLE = (ut.CALM, ut.ALERT, ut.DARK)


def _pin() -> None:
    from nutmeg.decision.s1_situations import VIEW_VERSION

    if ut.VERSION != PIN_TIER or VIEW_VERSION != PIN_VIEW:
        raise ValueError(f"口径变了（三档 {ut.VERSION} / 标签 {VIEW_VERSION}，登记时 {PIN_TIER} / {PIN_VIEW}）：改认法走 rsi amend")


def rows(views: Sequence, *, date_from: str = DATE_FROM, date_to: str | None = None) -> list[dict]:
    """在范围内的场，带档位（含「判不了」），按开球先后排。"""
    from nutmeg.decision.s1_situations import situations

    _pin()
    out = []
    for v in views:
        b = _base(v)
        if b is None or b["day"] < date_from or (date_to and b["day"] > date_to) or b["p_prop"] < ut.FAV_MIN:
            continue
        rel = ((v.research or {}).get("hole") or {}).get("rel")
        b["tier"] = ut.tier(situations(v), rel if rel in ut.HOLE_CN else None)
        out.append(b)
    return sorted(out, key=lambda r: (r["kickoff"], r["key"]))


def upset(rs: Sequence[dict]) -> dict:
    """一组场的翻车「实际 − 市场预期」，每 100 场，正态近似 95% 区间。"""
    n = len(rs)
    if not n:
        return {"n": 0, "upset": 0, "expected": 0.0, "metric_pp": None, "ci_low_pp": None, "ci_high_pp": None, "se2": None}
    hit, exp = sum(1 - r["won"] for r in rs), sum(1 - r["market"] for r in rs)
    se2 = sum(r["market"] * (1 - r["market"]) for r in rs) / n ** 2 * 1e4
    m, h = (hit - exp) / n * 100, Z95 * math.sqrt(se2)
    return {"n": n, "upset": hit, "expected": exp, "metric_pp": m, "ci_low_pp": m - h, "ci_high_pp": m + h, "se2": se2}


def gap(a: Sequence[dict], b: Sequence[dict]) -> dict | None:
    """a 组减 b 组；任一组没有场 → None。"""
    x, y = upset(a), upset(b)
    if not x["n"] or not y["n"]:
        return None
    m, h = x["metric_pp"] - y["metric_pp"], Z95 * math.sqrt(x["se2"] + y["se2"])
    return {"metric_pp": m, "ci_low_pp": m - h, "ci_high_pp": m + h}


def progress(rs: Sequence[dict], *, n_min: int = N_MIN) -> dict:
    """满门槛前只许看这个：场数，不碰开出数。"""
    n = {t: sum(r["tier"] == t for r in rs) for t in (*READABLE, ut.GAP)}
    done = sum(n[t] for t in READABLE)
    return {"n": done, "gate": n_min, "left": max(0, n_min - done), "tiers": n}


def reading(rs: Sequence[dict], *, n_min: int = N_MIN) -> dict:
    """满门槛 → 前 `n_min` 场的读数；没满 → `crossed=False`、只有进度，不给任何开出数。"""
    out = {"exp": EXP_ID, **progress(rs, n_min=n_min)}
    readable = [r for r in rs if r["tier"] in READABLE]
    if len(readable) < n_min:
        return {**out, "crossed": False}
    take = readable[:n_min]
    by = {t: [r for r in take if r["tier"] == t] for t in READABLE}
    main = gap(by[ut.CALM], by[ut.ALERT] + by[ut.DARK])
    verdict = ("看不出" if main is None else "成立" if main["ci_high_pp"] <= 0
               else "方向反了" if main["ci_low_pp"] > 0 else "看不出")
    return {**out, "crossed": True, "n_read": n_min, "keys": [r["key"] for r in take], "cutoff": take[-1]["kickoff"],
            "main": main, "verdict": verdict, "groups": {t: upset(g) for t, g in by.items()},
            "side": {"警报减其余": gap(by[ut.ALERT], by[ut.CALM] + by[ut.DARK]),
                     "放心减不亮": gap(by[ut.CALM], by[ut.DARK])}}
