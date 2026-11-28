#!/usr/bin/env python
"""系统一零模型探针：类型的市场隐含概率接入总进球价之后是否更准（2026-11-28）。

现役类型卡只用胜平负价换算（`mt.implied(fair)`，ρ 固定 −0.06）。这里在训练段上同场成对比较：
  a    只用胜平负价（现役做法）
  b    胜平负价 + 总进球价。深研场用体彩总进球全分布（`mt.implied(fair, ttg_fair=…)`
       的同一条拟合）；外部场只有大 2.5 球的去水概率，用下面的 `fit_over25`
  b25  深研场另算一遍「只给大 2.5 球一个数」，看单个数能拿回全分布的多少

`fit_over25`：与 `dcfit.fit` 同一套坐标下降，损失是 1X2 三面平方差 ×3 再加
(P(总进球≥3) − over25)² × 3，ρ 一并拟合（两个 λ 对三个独立目标是超定的，放开 ρ 才对得上）。
没有改 `dcfit.py`。

只读训练行（`s1_round1.load_train`），不读测试月。外部场默认全用（多进程约几分钟），
`--fd-n N` 可固定种子抽 N 场。
用法：uv run python experiments/s1_ttg_probe.py --samples <样本> --out <结果>
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np

from nutmeg.decision import dcfit
from nutmeg.decision import match_types as mt


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r4 = _load("s1_round4")
r1 = r4.r1

SEED = 42
RAW_EPS = 1e-6
STAR = tuple(r1.STAR)
SHAPE = tuple(t.id for t in mt.TYPES if t.axis == "shape")
OVER25_WEIGHT = 3.0


def _loss25(params: tuple[float, float, float], had: dict, over25: float) -> float:
    lh, la, rho = params
    if lh <= 0.05 or la <= 0.05 or abs(rho) > 0.5:
        return 1e9
    cells = dcfit.matrix(lh, la, rho)
    ph, pd, pa = dcfit.outcomes(cells)
    over = sum(v for k, v in dcfit.totals(cells).items() if k >= 3)
    return (((ph - had["3"]) ** 2 + (pd - had["1"]) ** 2 + (pa - had["0"]) ** 2) * 3
            + (over - over25) ** 2 * OVER25_WEIGHT)


def fit_over25(had: dict, over25: float) -> tuple[float, float, float]:
    """`dcfit.fit` 的同一套坐标下降（同起点、同步长），目标多一条大 2.5 球，ρ 一并拟合。"""
    lh, la, rho = 1.4, 1.2, -0.06
    best = (_loss25((lh, la, rho), had, over25), (lh, la, rho))
    step = 0.4
    for _ in range(12):
        improved = True
        while improved:
            improved = False
            for dh, da, dr in product([-1, 0, 1], repeat=3):
                cand = (lh + dh * step, la + da * step, rho + dr * step * 0.1)
                val = _loss25(cand, had, over25)
                if val < best[0] - 1e-12:
                    best = (val, cand)
                    lh, la, rho = cand
                    improved = True
        step /= 2
    return best[1]


def type_probs(cells: dict, fair: dict) -> dict:
    """与 `mt.implied` 相同的求和：规则在比分矩阵上成立的格子概率之和；要半场的规则是 None。"""
    out: dict = {}
    for t in mt.TYPES:
        total = 0.0
        for score, p in cells.items():
            hit = t.rule(mt.Obs(ht=None, ft=score, fair=fair))
            if hit is None:
                total = None
                break
            if hit:
                total += p
        out[t.id] = None if total is None else round(total, 4)     # 与 `mt.implied` 同样取 4 位
    return out


def score_one(job: tuple) -> tuple:
    sid, fair, ttg, over25 = job
    out = {"a": mt.implied(fair)}
    if ttg:
        out["b"] = mt.implied(fair, ttg_fair=ttg)
        out["b25"] = type_probs(dcfit.matrix(*fit_over25(fair, over25)), fair)
    else:
        out["b"] = type_probs(dcfit.matrix(*fit_over25(fair, over25)), fair)
    return sid, out


def raw_loss(p, y) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), RAW_EPS, 1 - RAW_EPS)
    y = np.asarray(y, dtype=float)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def recal_loss(p, y, folds) -> np.ndarray:
    """按折做再校准之后的折外损失（与 `s1_round4.evaluate_type` 的对照同一做法）。"""
    x = np.array([[r1._logit(v)] for v in p])
    return raw_loss(r4._oof_fit(x, y, folds), y)


def read(rows: list[dict], probs: dict, other: str = "b") -> dict:
    """每类的 a、`other` 两套损失与差值（负数＝接入总进球价更准），两种口径；再合并五类与比分轴。"""
    out: dict = {}
    pooled = {"star": {"raw": [], "recal": [], "days": []},
              "shape": {"raw": [], "recal": [], "days": []}}
    ids = [t.id for t in mt.TYPES if probs[rows[0]["id"]]["a"].get(t.id) is not None
           or t.id in r4.s1m.HOT_ONLY_28]
    ids = [i for i in ids if any(probs[r["id"]]["a"].get(i) is not None for r in rows)]
    for tid in ids:
        keep = [r for r in rows if r4.label28(r, tid) is not None
                and probs[r["id"]]["a"].get(tid) is not None
                and probs[r["id"]][other].get(tid) is not None]
        y = np.array([float(r4.label28(r, tid)) for r in keep])
        if len(keep) < 30 or y.sum() < 5 or y.sum() > len(y) - 5:
            continue
        days = [r["day"] for r in keep]
        folds = np.array([r["fold"] for r in keep])
        pa = [probs[r["id"]]["a"][tid] for r in keep]
        pb = [probs[r["id"]][other][tid] for r in keep]
        raw_a, raw_b = raw_loss(pa, y), raw_loss(pb, y)
        cal_a, cal_b = recal_loss(pa, y, folds), recal_loss(pb, y, folds)
        out[tid] = {"name": next(t.name for t in mt.TYPES if t.id == tid), "n": len(keep),
                    "rate": float(y.mean()),
                    "raw": {"a": float(raw_a.mean()), "b": float(raw_b.mean()),
                            "b_vs_a": r1.cluster_ci(raw_b - raw_a, days)},
                    "recal": {"a": float(cal_a.mean()), "b": float(cal_b.mean()),
                              "b_vs_a": r1.cluster_ci(cal_b - cal_a, days)}}
        for group, members in (("star", STAR), ("shape", SHAPE)):
            if tid in members:
                pooled[group]["raw"].extend((raw_b - raw_a).tolist())
                pooled[group]["recal"].extend((cal_b - cal_a).tolist())
                pooled[group]["days"].extend(days)
    for group, item in pooled.items():
        out[f"_pooled_{group}"] = {
            "n_rows": len(item["days"]),
            "raw": r1.cluster_ci(np.array(item["raw"]), item["days"]) if item["days"] else None,
            "recal": r1.cluster_ci(np.array(item["recal"]), item["days"]) if item["days"] else None}
    return out


def flag_impact(rows: list[dict], probs: dict) -> dict:
    """现役门槛下 a、b 各点到多少「场 × 类型」、重合多少；以及同一批场上两套概率的前一成分位。"""
    at = {t.id: t.flag_at for t in mt.TYPES if t.flag_at is not None}
    out: dict = {"n_matches": len(rows), "by_type": {}}
    total = {"a": 0, "b": 0, "both": 0}
    for tid, cut in at.items():
        pairs = [(probs[r["id"]]["a"][tid], probs[r["id"]]["b"][tid]) for r in rows
                 if probs[r["id"]]["a"].get(tid) is not None]
        a_hit = sum(a >= cut for a, _ in pairs)
        b_hit = sum(b >= cut for _, b in pairs)
        both = sum(a >= cut and b >= cut for a, b in pairs)
        # 翻车只在有热门的场上有定义：分位另按有热门的场算一遍
        hot = [(probs[r["id"]]["a"][tid], probs[r["id"]]["b"][tid]) for r in rows
               if r4.label28(r, tid) is not None]
        out["by_type"][tid] = {
            "flag_at": cut, "a": a_hit, "b": b_hit, "both": both,
            "p90_a_all": float(np.percentile([a for a, _ in pairs], 90)),
            "p90_b_all": float(np.percentile([b for _, b in pairs], 90)),
            "n_defined": len(hot),
            "p90_a_defined": float(np.percentile([a for a, _ in hot], 90)) if hot else None,
            "p90_b_defined": float(np.percentile([b for _, b in hot], 90)) if hot else None}
        for key, value in (("a", a_hit), ("b", b_hit), ("both", both)):
            total[key] += value
    out["total"] = total
    return out


def show(title: str, report: dict) -> None:
    print(f"\n【{title}】对数损失，b − a 负数＝接入总进球价更准")
    print("类型 | n | 出现率 | 原始 a | 原始 b | 原始 b − a | 再校准 a | 再校准 b | 再校准 b − a")
    for tid, item in report.items():
        if tid.startswith("_"):
            continue
        d, c = item["raw"]["b_vs_a"], item["recal"]["b_vs_a"]
        star = " ★" if tid in STAR else ""
        print(f"{item['name']}{star} | {item['n']} | {item['rate'] * 100:.1f}% | "
              f"{item['raw']['a']:.4f} | {item['raw']['b']:.4f} | "
              f"{d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}] | "
              f"{item['recal']['a']:.4f} | {item['recal']['b']:.4f} | "
              f"{c[0]:+.4f} [{c[1]:+.4f}, {c[2]:+.4f}]")
    for key, label in (("_pooled_star", "带追问的五类合并"), ("_pooled_shape", "比分轴 7 类合并")):
        item = report[key]
        if not item["n_rows"]:
            continue
        d, c = item["raw"], item["recal"]
        print(f"{label}（{item['n_rows']} 个「场 × 类型」）：原始 {d[0]:+.4f} "
              f"[{d[1]:+.4f}, {d[2]:+.4f}]；再校准 {c[0]:+.4f} [{c[1]:+.4f}, {c[2]:+.4f}]")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--fd-n", type=int, default=0, help="外部场固定种子抽多少场（0＝全用）")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    started = time.time()
    own, ext = r4.load_rows(args.samples)
    own_ttg = [r for r in own if r["input"]["market"].get("ttg")]
    ext_ok = sorted((r for r in ext if r["input"]["market"].get("over25") is not None),
                    key=lambda r: r["id"])
    picked = (sorted(random.Random(SEED).sample(ext_ok, args.fd_n), key=lambda r: r["id"])
              if args.fd_n and len(ext_ok) > args.fd_n else ext_ok)
    jobs = [(r["id"], r["input"]["market"]["fair"], r["input"]["market"].get("ttg"),
             r["input"]["market"]["over25"]) for r in own_ttg + picked]
    print(f"深研训练场 {len(own)} 场，其中带体彩总进球分布 {len(own_ttg)} 场；"
          f"外部训练场 {len(ext)} 场，带大 2.5 球价 {len(ext_ok)} 场，用 {len(picked)} 场"
          f"（抽样种子 {SEED}）", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        probs = dict(pool.map(score_one, jobs, chunksize=16))
    fit_secs = time.time() - started
    print(f"拟合 {len(jobs)} 场用时 {fit_secs / 60:.1f} 分钟", flush=True)

    report = {"own_ttg": read(own_ttg, probs), "own_over25_only": read(own_ttg, probs, "b25"),
              "fd_over25": read(picked, probs), "flags": flag_impact(own_ttg, probs)}
    show(f"深研场 {len(own_ttg)} 场：b＝体彩总进球全分布", report["own_ttg"])
    show(f"深研场 {len(own_ttg)} 场：b＝只给大 2.5 球一个数", report["own_over25_only"])
    show(f"外部场 {len(picked)} 场：b＝大 2.5 球", report["fd_over25"])
    flags = report["flags"]
    print(f"\n【点到】深研场 {flags['n_matches']} 场，现役门槛：a 点到 {flags['total']['a']} 个"
          f"「场 × 类型」，b 点到 {flags['total']['b']} 个，重合 {flags['total']['both']} 个")
    for tid, item in flags["by_type"].items():
        name = next(t.name for t in mt.TYPES if t.id == tid)
        print(f"  {name}：门槛 {item['flag_at']:.2f}；a {item['a']}、b {item['b']}、"
              f"重合 {item['both']}；前一成分位 a {item['p90_a_all']:.3f} / "
              f"b {item['p90_b_all']:.3f}"
              f"（只算有定义的 {item['n_defined']} 场：a {item['p90_a_defined']:.3f} / "
              f"b {item['p90_b_defined']:.3f}）")
    report["meta"] = {
        "samples": str(args.samples), "own_train": len(own), "own_with_ttg": len(own_ttg),
        "fd_train": len(ext), "fd_with_over25": len(ext_ok), "fd_sampled": len(picked),
        "seed": SEED, "raw_eps": RAW_EPS, "over25_weight": OVER25_WEIGHT,
        "fit": "a: dcfit.fit 只用 1X2、ρ 固定 −0.06；b 深研场: dcfit.fit 加体彩总进球八档、ρ 放开；"
               "b 外部场与 b25: fit_over25（1X2 ×3 + 大 2.5 球 ×3，ρ 放开）",
        "fit_seconds": round(fit_secs), "seconds": round(time.time() - started)}
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n结果 → {args.out}（共 {time.time() - started:.0f} 秒）")


if __name__ == "__main__":
    main()
