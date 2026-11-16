# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""任九分组斜率：人群「选哪九场」有没有偏向（2026-11-16，前沿调研处置清单·实验 2）。

任九的人群从 14 场里自选 9 场，这个选择没有任何文献建模，也不公布。可从官方奖金里间接识别：
把每期 14 场按赛前最大面概率分成热七场与冷七场，分别算意外度 S_hot、S_cold，
回归 log 任九奖金 = a + b_hot·S_hot + b_cold·S_cold。
冻结在跑之前的判读规则：
  人群若偏选热门场上票，热门场的赛果对奖金影响更大 → b_hot > b_cold；
  人群若均匀选场 → 两个斜率相近。差的标准误粗估 0.065，差 0.3 左右才检得出；结果只生成假说，不改票形。
对照：胜负彩二等奖单注奖金做同一回归（14 场全选，没有选场自由，两个斜率的差只反映「热门场 / 冷门场上人群偏离市场的程度」）。
任九的差减去胜负彩的差，才是选场的部分。
区间：按期自助 2000 次，种子 7。

    uv run python experiments/prescreen/2026-11-16-renjiu-group-slope.py .nutmeg-data
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from nutmeg.decision.crowd_model import load_observations
from nutmeg.gym.prizes import load_prizes

RNG = np.random.default_rng(7)
BOOTS = 2000


def split_surprise(o):
    ranked = sorted(o.board, key=lambda m: (-max(m.p.values()), m.no))
    hot = {m.no for m in ranked[:7]}
    s = {True: 0.0, False: 0.0}
    for m in o.board:
        s[m.no in hot] += -math.log(m.p[o.results[m.no - 1]])
    return s[True], s[False]


def fit(X, y):
    return np.linalg.lstsq(X, y, rcond=None)[0]


def report(X, y, idx):
    point = fit(X, y)
    draws = np.array([fit(X[i], y[i]) for i in idx])
    diff = draws[:, 1] - draws[:, 2]
    ci = lambda v: [round(float(x), 3) for x in np.percentile(v, [2.5, 97.5])]
    return {"b_hot": round(float(point[1]), 3), "b_hot_ci": ci(draws[:, 1]),
            "b_cold": round(float(point[2]), 3), "b_cold_ci": ci(draws[:, 2]),
            "diff": round(float(point[1] - point[2]), 3), "diff_ci": ci(diff),
            "diff_se": round(float(diff.std()), 3)}, draws


def main():
    zdir = Path(sys.argv[1]) / "zucai"
    prizes = load_prizes(zdir)
    obs = [o for o in load_observations(zdir) if "*" not in o.results]
    parts = np.array([split_surprise(o) for o in obs])
    X = np.column_stack([np.ones(len(obs)), parts[:, 0], parts[:, 1]])
    y_rj = np.array([o.log_prize for o in obs])
    p2 = np.array([float(prizes[o.issue]["sfc_second"]["stake_amount"]) for o in obs])
    assert (p2 > 0).all()      # 130 期二等奖都有人中；同一批自助序号可配对
    idx = RNG.integers(0, len(obs), (BOOTS, len(obs)))
    rj, d_rj = report(X, y_rj, idx)
    sfc, d_sfc = report(X, np.log(p2), idx)
    whole = fit(np.column_stack([np.ones(len(obs)), parts.sum(axis=1)]), y_rj)
    # 选场部分＝任九的差 − 胜负彩的差（同一批自助序号，配对）
    net = rj["diff"] - sfc["diff"]
    net_draws = (d_rj[:, 1] - d_rj[:, 2]) - (d_sfc[:, 1] - d_sfc[:, 2])
    net_ci = [round(float(x), 3) for x in np.percentile(net_draws, [2.5, 97.5])]
    out = {"question": "任九人群选哪九场上票",
           "n_issues": len(obs), "issues": [obs[0].issue, obs[-1].issue],
           "mean_S": {"hot": round(float(parts[:, 0].mean()), 2), "cold": round(float(parts[:, 1].mean()), 2)},
           "任九奖金": rj, "胜负彩二等奖金（对照，无选场自由）": sfc,
           "任九全板斜率 b": round(float(whole[1]), 3),
           "选场部分＝任九差−胜负彩差": {"value": round(net, 3), "se": round(float(net_draws.std()), 3),
                               "ci": net_ci}}
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    for k, v in out.items():
        print(k, v)


if __name__ == "__main__":
    main()
