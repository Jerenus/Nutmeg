# ruff: noqa: E501
"""进球彩专题（2026-12-15）· 校准：市场价解出的每队四格 / 同场 4×4 联合，准不准、哪种联合口径最好。

数据：football-data 全部本地赛季表（2019-20 起，2026-27 用 12-15 拉新的版本），每场用**非收盘**均价
（Avg，周五 / 周二采集，近似停售前能看到的价；缺则 B365）胜平负 + 大小球 2.5 去水解 λ；收盘价另算一份对照。

事前写定的比较（跑之前定，不因结果改）：
  训练段＝2024-07-01 之前开球的场，检验段＝之后。
  候选：M0 独立泊松；M1 Dixon-Coles ρ=−0.06；M2 M0 × 训练段经验校正表 C（4×4，实际÷M0 预测）。
  指标：检验段 16 格联合结果的平均对数损失（越小越好），按场自助 2000 次给 M2−M0、M1−M0 的区间。
  选格脚本用检验段对数损失最小的那个；差的区间含 0 就用 M0（最简单）。
另报（只描述）：检验段每类格（主/客 × 0/1/2/3+）预测均值 vs 实际频率；收盘价口径的同一套数。

    uv run python -I experiments/jqc_topic/calibrate.py --data <.nutmeg-data>
产物：analytics/jqc-topic-2026-12-15/calibration.json、fd_lambdas.npz（后续脚本读）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model as M  # noqa: E402

SPLIT = "2024-07-01"
SEED, BOOT = 7, 2000


def tables_for(lams: np.ndarray, kind: str, C=None) -> np.ndarray:
    out = np.empty((len(lams), 4, 4))
    for i, (lh, la) in enumerate(lams):
        out[i] = M.joint(lh, la, kind, C)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    a = ap.parse_args()
    out_dir = a.data / "analytics" / "jqc-topic-2026-12-15"
    rows = M.load_fd_rows(a.data)
    res: dict = {"n_rows": len(rows), "split": SPLIT}
    keep = {}
    for tag in ("pre", "close"):
        sel = [r for r in rows if r[f"three_{tag}"] and r[f"over_{tag}"] is not None]
        threes = np.array([r[f"three_{tag}"] for r in sel])
        overs = np.array([r[f"over_{tag}"] for r in sel])
        lams = M.solve_many(threes, overs)
        hc = np.array([M.cell_of(r["hg"]) for r in sel])
        ac = np.array([M.cell_of(r["ag"]) for r in sel])
        train = np.array([r["date"] < SPLIT for r in sel])
        t0 = tables_for(lams, "M0")
        # 校正表 C：训练段 实际 ÷ M0 预测
        obs = np.zeros((4, 4))
        np.add.at(obs, (hc[train], ac[train]), 1)
        pred = t0[train].sum(0)
        C = obs / pred
        t1 = tables_for(lams, "M1")
        t2 = t0 * C
        t2 = t2 / t2.sum((1, 2), keepdims=True)
        test = ~train
        idx = np.arange(len(sel))
        ll = {k: -np.log(t[idx, hc, ac]) for k, t in (("M0", t0), ("M1", t1), ("M2", t2))}
        rng = np.random.default_rng(SEED)
        ti = idx[test]
        boots = {k: [] for k in ("M1-M0", "M2-M0")}
        for _ in range(BOOT):
            b = rng.choice(ti, len(ti))
            boots["M1-M0"].append(ll["M1"][b].mean() - ll["M0"][b].mean())
            boots["M2-M0"].append(ll["M2"][b].mean() - ll["M0"][b].mean())
        per_type = {}
        for side, cc, axis in (("主", hc, 2), ("客", ac, 1)):
            for k in range(4):
                marg = (t2 if True else t0)[test].sum(axis=axis)[:, k]
                m0 = t0[test].sum(axis=axis)[:, k]
                per_type[f"{side}{M.CELLS[k]}"] = {"M0_pred": round(float(m0.mean()), 4),
                                                  "M2_pred": round(float(marg.mean()), 4),
                                                  "obs": round(float((cc[test] == k).mean()), 4)}
        joint_test = np.zeros((4, 4))
        np.add.at(joint_test, (hc[test], ac[test]), 1)
        res[tag] = {
            "n": len(sel), "n_train": int(train.sum()), "n_test": int(test.sum()),
            "test_logloss": {k: round(float(v[test].mean()), 5) for k, v in ll.items()},
            "diff_ci95": {k: [round(float(np.percentile(v, 2.5)), 5), round(float(np.mean(v)), 5),
                              round(float(np.percentile(v, 97.5)), 5)] for k, v in boots.items()},
            "C_train": np.round(C, 3).tolist(),
            "test_obs_over_M0": np.round(joint_test / t0[test].sum(0), 3).tolist(),
            "test_obs_over_M2": np.round(joint_test / t2[test].sum(0), 3).tolist(),
            "test_per_type": per_type,
        }
        keep[tag] = {"lams": lams, "C": C, "keys": [(r["div"], r["date"], r["home"], r["away"]) for r in sel]}
    # 选用口径
    d = res["pre"]["diff_ci95"]
    choice = "M0"
    if d["M2-M0"][2] < 0 and res["pre"]["test_logloss"]["M2"] <= res["pre"]["test_logloss"]["M1"]:
        choice = "M2"
    elif d["M1-M0"][2] < 0:
        choice = "M1"
    res["choice"] = choice
    res["choice_rule"] = "检验段对数损失最小且相对 M0 的差的 95% 区间整体 < 0；否则 M0"
    (out_dir / "calibration.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    np.savez(out_dir / "fd_lambdas.npz", C_pre=keep["pre"]["C"], C_close=keep["close"]["C"])
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
