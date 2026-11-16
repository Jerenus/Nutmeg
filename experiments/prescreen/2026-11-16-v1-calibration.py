# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""审票 V1（足彩期望回报率）对着实现值校准（2026-11-16，选场预筛的连带问题）。

选场预筛发现：两斜率奖金模型对「最热九场九双」预测回报 0.95，125 期实现值 0.43 [0.14, 0.82]。
V1 用的是同一类公式（单斜率、现行 prize-model.json 系数）。问题：V1 对常见票形是否系统高估？
做法：每期按赛前最大面概率取最热九场，造四种任九票（belief＝市场，与 r3 一致），
用生产代码 `review.zucai_return` 算 V1（取 ratio_market），再按真实赛果与官方任九奖金结实现值。
分解：实现/预测 ＝（实中期数 ÷ 模型期望中数）×（中时平均奖金 ÷ 模型的中时平均奖金）。
prize-model.json 的系数是在 26091–26134 上拟合的，这一段单列为样本内。
区间：按期自助 5000 次，种子 7。冻结在跑之前的判读规则：实现/预测 的区间上界 <1 → V1 系统高估。

    uv run python experiments/prescreen/2026-11-16-v1-calibration.py .nutmeg-data
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from nutmeg.decision.betslip import BetSlip, SlipLeg
from nutmeg.decision.crowd_model import load_observations
from nutmeg.decision.review import prize_model, zucai_return

FACE = {"3": "home", "1": "draw", "0": "away"}
SHAPES = {"九单 ¥2": 0, "3单6双 ¥128": 3, "2单7双 ¥256": 2, "九双 ¥1024": None}   # 值＝单选场数（最热的几场）
FIT = ("26091", "26134")
RNG = np.random.default_rng(7)
BOOTS = 5000


def market_of(o):
    return {str(m.no): {FACE[k]: v for k, v in m.p.items()} for m in o.board}


def ticket(o, singles):
    ranked = sorted(o.board, key=lambda m: (-max(m.p.values()), m.no))[:9]
    legs, faces, cover, hit = [], {}, 1.0, True
    for rank, m in enumerate(ranked):
        order = sorted(m.p, key=m.p.get, reverse=True)
        pick = order[:1] if singles is not None and rank < singles or singles == 0 else order[:2]
        legs.append(SlipLeg(key=str(m.no), market="had", selections=tuple(FACE[c] for c in pick),
                            fair={FACE[k]: v for k, v in m.p.items()}))
        faces[str(m.no)] = "".join(pick)
        cover *= sum(m.p[c] for c in pick)
        hit = hit and o.results[m.no - 1] in pick
    slip = BetSlip(slip_id=f"v1cal-{o.issue}", channel="renjiu", placed_at="2026-11-16", legs=legs,
                   faces=faces, issue=o.issue)
    return slip, cover, hit


def summarize(rows):
    pred = np.array([r["pred_return"] for r in rows])
    real = np.array([r["real_return"] for r in rows])
    hits = np.array([r["hit"] for r in rows], dtype=float)
    cover = np.array([r["p_hit"] for r in rows])
    idx = RNG.integers(0, len(rows), (BOOTS, len(rows)))
    ratio = real[idx].mean(axis=1) / pred[idx].mean(axis=1)
    ci = lambda v: [round(float(x), 3) for x in np.percentile(v, [2.5, 97.5])]
    prize_hit_real = float((real * hits).sum() / hits.sum()) if hits.sum() else None
    prize_hit_model = float(pred.sum() / cover.sum())
    return {"issues": len(rows), "V1_mean": round(float(pred.mean()), 3),
            "realized_mean": round(float(real.mean()), 3), "realized_ci": ci(real[idx].mean(axis=1)),
            "realized_over_V1": round(float(real.mean() / pred.mean()), 3), "realized_over_V1_ci": ci(ratio),
            "hits": int(hits.sum()), "model_expected_hits": round(float(cover.sum()), 1),
            "return_per_hit_real_over_model": (round(prize_hit_real / prize_hit_model, 3)
                                               if prize_hit_real else None)}


def main():
    data_dir = Path(sys.argv[1])
    model = prize_model(data_dir)
    obs = [o for o in load_observations(data_dir / "zucai") if "*" not in o.results]
    out = {"question": "审票 V1 对常见任九票形是否系统高估", "n_issues": len(obs),
           "prize_model": {k: model["renjiu"].get(k) for k in ("a", "b", "resid_sd", "n")}, "shapes": {}}
    for name, singles in SHAPES.items():
        rows = []
        for o in obs:
            slip, cover, hit = ticket(o, singles)
            v1 = zucai_return(slip, model=model, market=market_of(o))
            prize = math.exp(o.log_prize)
            rows.append({"issue": o.issue, "pred_return": v1["ratio_market"], "p_hit": cover, "hit": hit,
                         "real_return": prize / slip.stake_yuan if hit else 0.0})
        inside = [r for r in rows if FIT[0] <= r["issue"] <= FIT[1]]
        outside = [r for r in rows if not FIT[0] <= r["issue"] <= FIT[1]]
        out["shapes"][name] = {"全体": summarize(rows), "拟合段 26091–26134": summarize(inside),
                               "拟合段以外": summarize(outside)}
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(out["prize_model"])
    for name, parts in out["shapes"].items():
        for part, v in parts.items():
            print(name, part, v)


if __name__ == "__main__":
    main()
