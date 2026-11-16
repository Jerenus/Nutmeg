# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""任九「选哪九场」的期望：最热九场 vs 让出最热的几场（2026-11-16，分组斜率预筛的后续）。

前一个预筛：任九奖金对热七场赛果的斜率 1.12、冷七场 0.74——人群偏选热门场。
问题：票形字典永远选最热的九场，和人群的选场重合。按两斜率奖金模型，把最热的 k 场让出去、
换进排名 10…9+k 的场，期望回报怎么变？
模型（样本内，市场概率当真值，九场都单选最大面，一注 2 元）：
  log 奖金 = a + b_hot·S_hot + b_cold·S_cold + ε，ε~N(0, sd²)
  E[奖金·中] = e^{a+sd²/2} · Π_选中 p_i^{1−b_g(i)} · Π_没选 Σ_f p_i(f)^{1−b_g(i)}
  （b_g(i) 是该场所在组的斜率；b=1 时每个选中场贡献 1、没选的场贡献 3，任何九场期望相同。）
冻结在跑之前的判读规则：
  · 只有「让出最热 k 场」相对「最热九场」的回报比的区间不含 1，才算模型支持「选场有杠杆」；
  · 这是模型推演不是回测：冷门九场单选的命中率在千分之一量级，125 期里没有实现值可对。
    结论只到「值得设计前瞻观察」，不改票形。
区间：按期自助 1000 次，每次重拟合奖金模型。

    uv run python experiments/prescreen/2026-11-16-renjiu-cold-nine.py .nutmeg-data
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from nutmeg.decision.crowd_model import load_observations

RNG = np.random.default_rng(7)
BOOTS = 1000
KS = (0, 1, 2, 3, 5)


def issue_rows(o):
    """每场 (排名, 是否热组, 最大面概率, 三面概率, 开出面的概率)，按最大面从热到冷。"""
    ranked = sorted(o.board, key=lambda m: (-max(m.p.values()), m.no))
    return [(rank, rank < 7, max(m.p.values()), tuple(m.p.values()), m.p[o.results[m.no - 1]])
            for rank, m in enumerate(ranked)]


def design(rows_by_issue, log_prize):
    s_hot = np.array([sum(-math.log(r[4]) for r in rows if r[1]) for rows in rows_by_issue])
    s_cold = np.array([sum(-math.log(r[4]) for r in rows if not r[1]) for rows in rows_by_issue])
    X = np.column_stack([np.ones(len(log_prize)), s_hot, s_cold])
    coef = np.linalg.lstsq(X, log_prize, rcond=None)[0]
    sd = float(np.std(log_prize - X @ coef, ddof=3))
    return coef, sd


def expected_ratio(rows, coef, sd, k):
    """选排名 k…k+8 的九场、各单选最大面；回报率＝E[奖金·中] / 2 元。"""
    a, b_hot, b_cold = coef
    log_e = a + sd * sd / 2
    for rank, hot, top, faces, _ in rows:
        e = 1 - (b_hot if hot else b_cold)
        log_e += e * math.log(top) if k <= rank < k + 9 else math.log(sum(f ** e for f in faces))
    return math.exp(log_e) / 2


def expected_ratio_doubles(rows, coef, sd, k):
    """同一模型对「九场各双选最大两面」（512 注）的期望回报率，供实现值对照。"""
    a, b_hot, b_cold = coef
    log_e = a + sd * sd / 2
    for rank, hot, _, faces, _ in rows:
        e = 1 - (b_hot if hot else b_cold)
        picked = sorted(faces, reverse=True)[:2] if k <= rank < k + 9 else faces
        log_e += math.log(sum(f ** e for f in picked))
    return math.exp(log_e) / 1024


def hit_prob(rows, k):
    return math.prod(top for rank, _, top, _, _ in rows if k <= rank < k + 9)


def realized_doubles(obs, k):
    """实现值对照：排名 k…k+8 的九场各双选最大两面（512 注 ¥1,024），按真实赛果与官方任九奖金结。
    返回每期的 (是否中, 回报率)。"""
    out = []
    for o in obs:
        ranked = sorted(o.board, key=lambda m: (-max(m.p.values()), m.no))[k:k + 9]
        hit = all(o.results[m.no - 1] in sorted(m.p, key=m.p.get, reverse=True)[:2] for m in ranked)
        out.append((hit, math.exp(o.log_prize) / 1024 if hit else 0.0))
    return out


def evaluate(rows_by_issue, log_prize):
    coef, sd = design(rows_by_issue, log_prize)
    return coef, sd, {k: float(np.mean([expected_ratio(r, coef, sd, k) for r in rows_by_issue]))
                      for k in KS}


def main():
    obs = [o for o in load_observations(Path(sys.argv[1]) / "zucai") if "*" not in o.results]
    rows_by_issue = [issue_rows(o) for o in obs]
    log_prize = np.array([o.log_prize for o in obs])
    coef, sd, point = evaluate(rows_by_issue, log_prize)
    draws = {k: [] for k in KS}
    rel = {k: [] for k in KS}
    for _ in range(BOOTS):
        idx = RNG.integers(0, len(obs), len(obs))
        _, _, m = evaluate([rows_by_issue[i] for i in idx], log_prize[idx])
        for k in KS:
            draws[k].append(m[k])
            rel[k].append(m[k] / m[0])
    ci = lambda v: [round(float(x), 3) for x in np.percentile(v, [2.5, 97.5])]
    out = {"question": "让出最热的 k 场、换进排名 10…9+k 的场，任九单选票的期望回报怎么变（模型推演）",
           "n_issues": len(obs), "issues": [obs[0].issue, obs[-1].issue],
           "model": {"a": round(float(coef[0]), 3), "b_hot": round(float(coef[1]), 3),
                     "b_cold": round(float(coef[2]), 3), "resid_sd": round(sd, 3)},
           "shapes": {f"让出最热 {k} 场": {
               "expected_return_ratio": round(point[k], 3), "ci": ci(draws[k]),
               "relative_to_hottest_nine": round(point[k] / point[0], 3), "relative_ci": ci(rel[k]),
               "mean_hit_prob": round(float(np.mean([hit_prob(r, k) for r in rows_by_issue])), 5)}
               for k in KS}}
    real = {}
    for k in KS:
        rows = realized_doubles(obs, k)
        r = np.array([x[1] for x in rows])
        boots = r[RNG.integers(0, len(r), (5000, len(r)))].mean(axis=1)
        model = float(np.mean([expected_ratio_doubles(x, coef, sd, k) for x in rows_by_issue]))
        real[f"让出最热 {k} 场·九双"] = {"hits": int(sum(x[0] for x in rows)), "issues": len(rows),
                                   "realized_return_ratio": round(float(r.mean()), 3), "ci": ci(boots),
                                   "model_predicted": round(model, 3)}
    out["realized_all_doubles"] = real
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(out["model"])
    for name, v in out["shapes"].items():
        print(name, v)
    for name, v in real.items():
        print(name, v)


if __name__ == "__main__":
    main()
