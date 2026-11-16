# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""胜负彩中奖注数对照：人群到底多买还是少买平局（2026-11-16，前沿调研处置清单·实验 3）。

冲突：仓库从任九奖金反推「人群多买平局」（CR-cand-1，γ≈−24%/个平局面）；瑞典、西班牙奖池的公布份额说人群少买平局。
任九有「选哪九场」的自由，胜负彩 14 场全选没有。若「多买平局」来自人群对平局面的偏好，胜负彩里也该看到；
若只在任九出现，更可能是选场造成的。
冻结在跑之前的判读规则：
  任九 γ<0（平局多→奖金低）↔ 胜负彩 γ′>0（平局多→中奖注数多）。γ′ 区间含 0 或为负 → 「多买平局」不被对照支持。
模型（观测、意外度 S、平局超额 X 全部沿用 `crowd_model`）：
  一等奖注数、二等奖注数：泊松回归 log E[注数] = log(销量/2) + a + b·S + γ′·X（计数不受 500 万封顶影响，零中奖期照常进）
  二等奖单注奖金：log 奖金 = a + b·S + γ·X（与任九同一写法，可直接比符号）
区间：按期自助 2000 次，种子 7。二等奖是 14 中 13，S 用全 14 场的意外度，是近似。

    uv run python experiments/prescreen/2026-11-16-sfc-draw-control.py .nutmeg-data
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from nutmeg.decision.crowd_model import excess, fit_gamma, load_observations
from nutmeg.gym.prizes import load_prizes

DRAW = {"field": "face", "op": "==", "v": "1"}
RNG = np.random.default_rng(7)
BOOTS = 2000


def poisson_fit(X, y, offset):
    beta = np.zeros(X.shape[1])
    beta[0] = math.log(max(y.sum(), 0.5) / np.exp(offset).sum())
    for _ in range(100):
        mu = np.exp(X @ beta + offset)
        step = np.linalg.solve(X.T @ (X * mu[:, None]) + 1e-9 * np.eye(X.shape[1]), X.T @ (y - mu))
        beta += step
        if np.abs(step).max() < 1e-10:
            break
    return beta


def ols_fit(X, y):
    return np.linalg.lstsq(X, y, rcond=None)[0]


def boot(fit, n):
    draws = np.array([fit(RNG.integers(0, n, n)) for _ in range(BOOTS)])
    return np.percentile(draws, [2.5, 97.5], axis=0)


def summarize(name, point, ci):
    return {name: {"b_S": round(float(point[1]), 3), "b_S_ci": [round(float(ci[0][1]), 3), round(float(ci[1][1]), 3)],
                   "gamma_X": round(float(point[2]), 3),
                   "gamma_X_ci": [round(float(ci[0][2]), 3), round(float(ci[1][2]), 3)]}}


def run(obs, prizes, label):
    S = np.array([o.s for o in obs])
    Xd = np.array([excess(DRAW, o) for o in obs])
    X = np.column_stack([np.ones(len(obs)), S, Xd])
    rows = [prizes[o.issue] for o in obs]
    sale = np.array([r["sale_amount_sfc"] for r in rows])
    off = np.log(sale / 2)
    n1 = np.array([float(r["sfc_first"]["stake_count"]) for r in rows])
    n2 = np.array([float(r["sfc_second"]["stake_count"]) for r in rows])
    p2 = np.array([float(r["sfc_second"]["stake_amount"]) for r in rows])
    out = {"n_issues": len(obs), "issues": [obs[0].issue, obs[-1].issue],
           "zero_first_prize_issues": int((n1 == 0).sum())}
    for name, y in (("一等奖注数·泊松", n1), ("二等奖注数·泊松", n2)):
        point = poisson_fit(X, y, off)
        ci = boot(lambda i: poisson_fit(X[i], y[i], off[i]), len(obs))
        mu = np.exp(X @ point + off)
        out.update(summarize(name, point, ci))
        out[name]["pearson_dispersion"] = round(float(((y - mu) ** 2 / mu).sum() / (len(y) - 3)), 1)
    ok = p2 > 0
    ly = np.log(p2[ok])
    point = ols_fit(X[ok], ly)
    ci = boot(lambda i: ols_fit(X[ok][i], ly[i]), int(ok.sum()))
    out.update(summarize("二等奖单注奖金·对数线性", point, ci))
    g = fit_gamma(obs, DRAW)
    out["任九奖金·现行口径"] = {"gamma_X": round(g.gamma, 3), "gamma_X_ci": [round(g.ci_low, 3), round(g.ci_high, 3)]}
    return {label: out}


def main():
    zdir = Path(sys.argv[1]) / "zucai"
    prizes = load_prizes(zdir)
    obs = [o for o in load_observations(zdir) if "*" not in o.results]
    half = len(obs) // 2
    out = {"question": "胜负彩（无选场自由）里人群是否也多买平局",
           "sign_rule": "任九 γ<0 ↔ 胜负彩注数 γ′>0 ↔ 胜负彩二等奖金 γ<0"}
    out.update(run(obs, prizes, "全体"))
    out.update(run(obs[:half], prizes, "前半"))
    out.update(run(obs[half:], prizes, "后半"))
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    for label in ("全体", "前半", "后半"):
        print(label, out[label]["n_issues"], out[label]["issues"])
        for k, v in out[label].items():
            if isinstance(v, dict):
                print("  ", k, v)


if __name__ == "__main__":
    main()
