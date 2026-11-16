# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""实验族级审计（2026-11-16，前沿调研处置清单·实验 6）。

问题：二十多个实验加多轮预筛共用重叠样本，逐个按 95% 区间判，全族的假阳性率没人管过。
做法：从内核取每个实验最新的前瞻读数（已结账的取结算读数），按登记的 falsifier 方向算单侧 p，
对「有方向性主张、n≥30」的实验做 Benjamini–Hochberg 与 Benjamini–Yekutieli（q=0.10），
再做经验贝叶斯收缩（正态–正态，DerSimonian–Laird 矩估计）。
不进族的：一致性指标（K1/K2）、噪声地板（N0）、运维指标（R0/R1）、无读数或 n<30 的实验（列出原因）。
只出数，不改任何判决。

    uv run python experiments/prescreen/2026-11-16-family-audit.py .nutmeg-data
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, ".")
from nutmeg.config.settings import AppSettings
from nutmeg.decision.account import experiment_board
from nutmeg.ontology import build_ontology_kernel
from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

NOT_DIRECTIONAL = {"K1": "一致性指标", "K2": "一致性指标", "N0": "噪声地板", "R0": "运维指标", "R1": "运维指标"}
N_FLOOR, Q = 30, 0.10


def falsifiers(data_dir: Path) -> dict:
    kernel = build_ontology_kernel(AppSettings(data_dir=data_dir.resolve()))
    kernel.initialize()
    with OntologyUnitOfWork(kernel.engine) as uow:
        return {e.exp_id: dict(e.falsifier or {}) for e in uow.rsi.experiments()}


def upper_tail(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def step_up(ps: list[float], q: float, *, dependent: bool) -> list[bool]:
    """BH（dependent=False）或 BY（任意相依）：返回每个 p 是否过线。"""
    m = len(ps)
    c = sum(1 / i for i in range(1, m + 1)) if dependent else 1.0
    order = sorted(range(m), key=lambda i: ps[i])
    cut = 0
    for rank, i in enumerate(order, 1):
        if ps[i] <= q * rank / (m * c):
            cut = rank
    passed = [False] * m
    for rank, i in enumerate(order, 1):
        passed[i] = rank <= cut
    return passed


def shrink(est: list[float], se: list[float]):
    w = [1 / s ** 2 for s in se]
    mu_fixed = sum(wi * e for wi, e in zip(w, est)) / sum(w)
    qstat = sum(wi * (e - mu_fixed) ** 2 for wi, e in zip(w, est))
    tau2 = max(0.0, (qstat - (len(est) - 1)) / (sum(w) - sum(wi ** 2 for wi in w) / sum(w)))
    w2 = [1 / (s ** 2 + tau2) for s in se]
    mu = sum(wi * e for wi, e in zip(w2, est)) / sum(w2)
    return mu, tau2, [mu + tau2 / (tau2 + s ** 2) * (e - mu) for e, s in zip(est, se)]


def main():
    data_dir = Path(sys.argv[1])
    board, fals = experiment_board(data_dir), falsifiers(data_dir)
    family, excluded = [], {}
    for exp, row in sorted(board.items()):
        if exp in NOT_DIRECTIONAL:
            excluded[exp] = NOT_DIRECTIONAL[exp]
        elif row.get("metric_pp") is None or not row.get("ci") or row["ci"][0] == row["ci"][1]:
            excluded[exp] = "无读数"
        elif row["n"] < N_FLOOR:
            excluded[exp] = f"n={row['n']}<{N_FLOOR}"
        else:
            f = fals.get(exp) or {}
            thr = float(f.get("threshold_pp") or 0.0)
            sign = -1.0 if f.get("direction") == "gt_means_falsified" else 1.0  # 主张的方向：+1＝指标应高于阈值
            se = (row["ci"][1] - row["ci"][0]) / 3.92
            z = sign * (row["metric_pp"] - thr) / se
            family.append({"exp": exp, "n": row["n"], "n_min": row["n_min"], "verdict": row["verdict"],
                           "metric_pp": row["metric_pp"], "ci": row["ci"], "se_pp": round(se, 2),
                           "z": round(z, 2), "p_one_sided": round(upper_tail(z), 4),
                           "claim_effect_pp": round(sign * (row["metric_pp"] - thr), 2)})
    ps = [r["p_one_sided"] for r in family]
    bh, by = step_up(ps, Q, dependent=False), step_up(ps, Q, dependent=True)
    mu, tau2, shrunk = shrink([r["claim_effect_pp"] for r in family], [r["se_pp"] for r in family])
    for r, a, b, s in zip(family, bh, by, shrunk):
        r.update(bh_pass=a, by_pass=b, shrunk_pp=round(s, 2))
    m = len(family)
    out = {
        "family_size": m, "q": Q, "n_floor": N_FLOOR,
        "p_any_false_positive_if_all_null_at_0.025": round(1 - 0.975 ** m, 3),
        "bonferroni_z": round(-_inv_upper(0.025 / m), 2),
        "eb_mean_pp": round(mu, 2), "eb_tau_pp": round(math.sqrt(tau2), 2),
        "family": sorted(family, key=lambda r: r["p_one_sided"]),
        "excluded": excluded,
        "denominators": {"prescreen_scripts": len(list(Path("experiments/prescreen").glob("*.py"))),
                         "attempts_log_lines": sum(1 for _ in open("experiments/attempts.log"))},
    }
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


def _inv_upper(p: float) -> float:
    """上尾概率 p 对应的 −z（二分）。"""
    lo, hi = 0.0, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if upper_tail(mid) > p else (lo, mid)
    return -lo


if __name__ == "__main__":
    main()
