#!/usr/bin/env python
"""系统一第一轮读数（2026-11-24）：先立标尺，不动大模型。

两样东西在**训练段**上比（测试月一行都不读）：
  · 基线：市场隐含概率——同一条类型规则套在胜平负价反推的比分矩阵上，不训练；
  · 只看价格的小模型：每个类型一个带权逻辑回归，输入只有基线的对数几率、进球类的价
    （外部场的大小球 2.5、深研场的体彩总进球）、有没有这个价、这个价是不是体彩的。
比法：按比赛日分的 5 折轮换（`fold`），每一折的预测都来自没见过这一折的模型；指标是对数损失，
差值的区间按比赛日整簇重抽。读数分两路报：深研场（主）与外部场（旁证）。
这一轮回答的是「价格本身能做到多好」——以后带深研内容的模型要赢的是这个小模型，不只是基线。

用法：uv run python experiments/s1_round1.py --samples <样本.jsonl> [--cache <基线缓存.json>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from nutmeg.decision import match_types as mt

STAR = ("upset", "stalemate", "cagey", "shootout", "rout")
EPS = 1e-4


def load_train(path: Path) -> list[dict]:
    """只读训练行。测试月与之后的行在这里就被丢掉，后面的代码拿不到。"""
    out = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("split") == "train":
                out.append(row)
    return out


def _clip(p):
    return np.clip(np.asarray(p, dtype=float), EPS, 1 - EPS)


def log_loss(probs, labels) -> float:
    p, y = _clip(probs), np.asarray(labels, dtype=float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def _logit(p: float) -> float:
    p = float(_clip(p))
    return float(np.log(p / (1 - p)))


def features(base_p: float, row: dict) -> list[float]:
    market = row["input"]["market"]
    over = market.get("over25")
    return [_logit(base_p), _logit(over) if over is not None else 0.0,
            1.0 if over is not None else 0.0,
            1.0 if market.get("over25_src") == "sporttery_ttg" else 0.0]


def fit_logistic(x, y, w, *, l2: float = 1.0, iters: int = 60) -> np.ndarray:
    """带权逻辑回归（牛顿法），截距在第 0 位、不罚；其余系数罚 l2。"""
    x = np.column_stack([np.ones(len(x)), np.asarray(x, dtype=float)])
    y, w = np.asarray(y, dtype=float), np.asarray(w, dtype=float)
    w = w / w.mean()
    beta = np.zeros(x.shape[1])
    ridge = np.eye(x.shape[1]) * l2
    ridge[0, 0] = 1e-6
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(x @ beta, -30, 30)))
        grad = x.T @ (w * (p - y)) + ridge @ beta
        hess = (x * (w * p * (1 - p))[:, None]).T @ x + ridge
        step = np.clip(np.linalg.solve(hess, grad), -5, 5)
        beta = beta - step
        if np.max(np.abs(step)) < 1e-8:
            break
    return beta


def predict(beta: np.ndarray, x) -> np.ndarray:
    x = np.column_stack([np.ones(len(x)), np.asarray(x, dtype=float)])
    return 1 / (1 + np.exp(-np.clip(x @ beta, -30, 30)))


def out_of_fold(rows: list[dict], base: list[float], type_id: str, *, l2: float = 1.0) -> list:
    """每行的预测都来自没见过它那一折的模型。"""
    x = np.array([features(b, r) for b, r in zip(base, rows, strict=True)])
    y = np.array([float(r["post"]["labels"][type_id]) for r in rows])
    w = np.array([float(r.get("weight") or 1.0) for r in rows])
    folds = np.array([r["fold"] for r in rows])
    pred = np.zeros(len(rows))
    for k in sorted(set(folds.tolist())):
        held = folds == k
        beta = fit_logistic(x[~held], y[~held], w[~held], l2=l2)
        pred[held] = predict(beta, x[held])
    return pred.tolist()


def cluster_ci(diffs, days, *, boots: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    """逐行差值的均值与 95% 区间；重抽的单位是比赛日（同一天的比赛一起进、一起出）。"""
    diffs = np.asarray(diffs, dtype=float)
    groups: dict = {}
    for i, day in enumerate(days):
        groups.setdefault(day, []).append(i)
    sums = np.array([diffs[idx].sum() for idx in groups.values()])
    counts = np.array([len(idx) for idx in groups.values()])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(sums), size=(boots, len(sums)))
    means = sums[pick].sum(axis=1) / counts[pick].sum(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(diffs.mean()), float(low), float(high)


def _row_loss(p, y) -> np.ndarray:
    p, y = _clip(p), np.asarray(y, dtype=float)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def baselines(rows: list[dict], cache_path: Path | None) -> dict:
    """每行的市场隐含概率（只用胜平负价）。算一次存下来，按样本 id 取。"""
    cache = (json.loads(cache_path.read_text(encoding="utf-8"))
             if cache_path and cache_path.exists() else {})
    fresh = 0
    for row in rows:
        if row["id"] not in cache:
            probs = mt.implied(row["input"]["market"]["fair"])
            cache[row["id"]] = {t: probs[t] for t in STAR}
            fresh += 1
    if cache_path and fresh:
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
    return cache


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--cache", type=Path)
    args = ap.parse_args()
    rows = load_train(args.samples)
    base = baselines(rows, args.cache)
    names = {t.id: t.name for t in mt.TYPES}
    print(f"训练行 {len(rows)}（深研 {sum(r['source'] == 'own' for r in rows)}、"
          f"外部 {sum(r['source'] == 'fd' for r in rows)}）；测试月没有读")
    print("类型\t来源\tn\t出现率\t基线损失\t小模型损失\t差（负＝小模型更好）\t95% 区间")
    for tid in STAR:
        keep = [r for r in rows if r["post"]["labels"].get(tid) is not None
                and base[r["id"]][tid] is not None
                and (tid != "upset" or base[r["id"]][tid] > 0)]
        b = [base[r["id"]][tid] for r in keep]
        pred = out_of_fold(keep, b, tid)
        y = [float(r["post"]["labels"][tid]) for r in keep]
        for src in ("own", "fd"):
            idx = [i for i, r in enumerate(keep) if r["source"] == src]
            if not idx:
                continue
            yy = [y[i] for i in idx]
            lb = _row_loss([b[i] for i in idx], yy)
            lm = _row_loss([pred[i] for i in idx], yy)
            mean, low, high = cluster_ci(lm - lb, [keep[i]["day"] for i in idx])
            print(f"{names[tid]}\t{'深研场' if src == 'own' else '外部场'}\t{len(idx)}\t"
                  f"{100 * np.mean(yy):.1f}%\t{lb.mean():.4f}\t{lm.mean():.4f}\t"
                  f"{mean:+.4f}\t[{low:+.4f}, {high:+.4f}]")


if __name__ == "__main__":
    main()
