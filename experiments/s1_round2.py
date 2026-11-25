#!/usr/bin/env python
"""系统一第二轮读数（2026-11-24）：深研的结构化指标在市场基线之上有没有增量。

模型＝每个类型一个带权逻辑回归：基线（市场隐含概率）的对数几率 + 深研指标。指标都是把深研块里
已经结构化的字段换算到「相对市场热门」的口径（洞在热门还是弱方、缺阵的是热门还是弱方……），
没有深研的场（外部场，或遮掉深研的副本）全部为 0。外部场与深研场一起训练，深研场加权。
读数只在训练段上做，按比赛日 5 折轮换；对深研场报三样：基线、遮掉深研的预测、带深研的预测。
「带深研 − 遮掉深研」是同一批场、同一个模型上的成对差，这就是深研指标的增量。
罚项强度 `L2` 事先定为 10，另报 3 与 30 作为敏感性，不从里面挑最好的当结论。

用法：uv run python experiments/s1_round2.py --samples <样本.jsonl> --cache <基线缓存.json>
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
from pathlib import Path

import numpy as np

_R1 = importlib.util.spec_from_file_location("s1_round1", Path(__file__).with_name("s1_round1.py"))
r1 = importlib.util.module_from_spec(_R1)
_R1.loader.exec_module(r1)

L2 = 10.0
NAMES = (
    "has_research", "anchor_is_fav", "anchor_is_dog", "anchor_none",
    "integrity_fail", "integrity_symmetric",
    "hole_on_fav", "hole_on_dog", "hole_unpriced", "hole_defensive", "hole_attacking",
    "dog_path_real", "dog_path_weak",
    "verdict_fav_clear", "verdict_fav_edge", "verdict_even", "verdict_dog",
    "has_directional_flag", "has_nondirectional_flag", "has_crash_marker",
    "absence_fav", "absence_dog", "suspension_fav", "suspension_dog",
    "rotation_fav", "rotation_dog", "goalkeeper_fav", "goalkeeper_dog",
    "other_event_fav", "other_event_dog", "spine_broken", "answer_dog_path", "answer_draw_mode",
)


def _yes(value) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value >= 0.5
    return value == "yes"


def masked(row: dict) -> dict:
    out = copy.copy(row)
    out["input"] = {**row["input"], "has_research": False, "research": None}
    return out


def indicators(row: dict) -> list[float]:
    """深研块 → 指标向量（顺序同 `NAMES`）。没有深研 → 全 0。"""
    block = row["input"].get("research")
    if not block:
        return [0.0] * len(NAMES)
    fair = row["input"]["market"]["fair"]
    fav = "home" if fair["3"] >= fair["0"] else "away"
    dog = "away" if fav == "home" else "home"
    hole = block.get("hole_location") if isinstance(block.get("hole_location"), dict) else {}
    path = block.get("underdog_path") if isinstance(block.get("underdog_path"), dict) else {}
    ans = block.get("answers") or {}
    verdict = str(block.get("verdict") or "")

    def side(value, who: str) -> bool:
        return value in (who, "both")

    f = {
        "has_research": True,
        "anchor_is_fav": block.get("anchor_side") == fav,
        "anchor_is_dog": block.get("anchor_side") == dog,
        "anchor_none": block.get("anchor_side") == "none",
        "integrity_fail": block.get("anchor_integrity") == "fail",
        "integrity_symmetric": block.get("anchor_integrity") == "symmetric_damage",
        "hole_on_fav": side(hole.get("side"), fav),
        "hole_on_dog": side(hole.get("side"), dog),
        "hole_unpriced": hole.get("priced_in") is False,
        "hole_defensive": hole.get("unit") in ("defense", "spine", "goalkeeper", "both"),
        "hole_attacking": hole.get("unit") in ("attack", "creation", "both"),
        "dog_path_real": path.get("strength") in ("real", "strong"),
        "dog_path_weak": path.get("strength") == "weak",
        "verdict_fav_clear": verdict == f"{fav}_clear",
        "verdict_fav_edge": verdict == f"{fav}_edge",
        "verdict_even": verdict == "even",
        "verdict_dog": verdict.startswith(dog),
        "has_directional_flag": bool(block.get("directional_flags")),
        "has_nondirectional_flag": bool(block.get("nondirectional_flags")),
        "has_crash_marker": bool(block.get("crash_markers")),
        "absence_fav": _yes(ans.get(f"F_absence_{fav}")),
        "absence_dog": _yes(ans.get(f"F_absence_{dog}")),
        "suspension_fav": side(ans.get("F_suspension"), fav),
        "suspension_dog": side(ans.get("F_suspension"), dog),
        "rotation_fav": side(ans.get("F_rotation"), fav),
        "rotation_dog": side(ans.get("F_rotation"), dog),
        "goalkeeper_fav": side(ans.get("F_goalkeeper"), fav),
        "goalkeeper_dog": side(ans.get("F_goalkeeper"), dog),
        "other_event_fav": side(ans.get("O_other_event"), fav),
        "other_event_dog": side(ans.get("O_other_event"), dog),
        "spine_broken": "S_spine_intact" in ans and not _yes(ans["S_spine_intact"]),
        "answer_dog_path": _yes(ans.get("S_underdog_path")),
        "answer_draw_mode": _yes(ans.get("S_draw_mode")),
    }
    return [float(bool(f[name])) for name in NAMES]


def _x(rows: list[dict], base: list[float]) -> np.ndarray:
    return np.array([[r1._logit(b), *indicators(r)] for b, r in zip(base, rows, strict=True)])


def evaluate(rows: list[dict], base: list[float], type_id: str, *, l2: float) -> dict:
    """按折训练；对留出折里的深研场给出带深研与遮掉深研两份预测。"""
    x_full = _x(rows, base)
    x_mask = _x([masked(r) for r in rows], base)
    y = np.array([float(r["post"]["labels"][type_id]) for r in rows])
    w = np.array([float(r.get("weight") or 1.0) for r in rows])
    folds = np.array([r["fold"] for r in rows])
    own = np.array([r["source"] == "own" for r in rows])
    full, mask = np.zeros(len(rows)), np.zeros(len(rows))
    for k in sorted(set(folds.tolist())):
        held = folds == k
        beta = r1.fit_logistic(x_full[~held], y[~held], w[~held], l2=l2)
        full[held] = r1.predict(beta, x_full[held])
        mask[held] = r1.predict(beta, x_mask[held])
    days = [r["day"] for r, o in zip(rows, own, strict=True) if o]
    b = np.array(base)[own]
    lb, lm, lf = (r1._row_loss(p, y[own]) for p in (b, mask[own], full[own]))
    return {"n": int(own.sum()), "rate": float(y[own].mean()),
            "base": float(lb.mean()), "mask": float(lm.mean()), "full": float(lf.mean()),
            "full_vs_mask": r1.cluster_ci(lf - lm, days),
            "full_vs_base": r1.cluster_ci(lf - lb, days),
            "beta": r1.fit_logistic(x_full, y, w, l2=l2)}


def main() -> None:
    from nutmeg.decision import match_types as mt

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--coefs", action="store_true", help="另打印每类系数最大的 5 个指标")
    args = ap.parse_args()
    rows = r1.load_train(args.samples)
    base = r1.baselines(rows, args.cache)
    names = {t.id: t.name for t in mt.TYPES}
    print(f"训练行 {len(rows)}；测试月没有读；指标 {len(NAMES)} 个；主读数 L2={L2:g}")
    print("类型\tn\t出现率\t基线\t遮掉深研\t带深研\t带深研−遮掉（负＝深研有用）\t带深研−基线\tL2=3\tL2=30")
    for tid in r1.STAR:
        keep = [r for r in rows if r["post"]["labels"].get(tid) is not None
                and base[r["id"]][tid] is not None
                and (tid != "upset" or base[r["id"]][tid] > 0)]
        b = [base[r["id"]][tid] for r in keep]
        out = evaluate(keep, b, tid, l2=L2)
        alt = [evaluate(keep, b, tid, l2=v)["full_vs_mask"][0] for v in (3.0, 30.0)]
        d, lo, hi = out["full_vs_mask"]
        d2, lo2, hi2 = out["full_vs_base"]
        print(f"{names[tid]}\t{out['n']}\t{100 * out['rate']:.1f}%\t{out['base']:.4f}\t"
              f"{out['mask']:.4f}\t{out['full']:.4f}\t{d:+.4f} [{lo:+.4f}, {hi:+.4f}]\t"
              f"{d2:+.4f} [{lo2:+.4f}, {hi2:+.4f}]\t{alt[0]:+.4f}\t{alt[1]:+.4f}")
        if args.coefs:
            top = sorted(zip(NAMES, out["beta"][2:], strict=True), key=lambda kv: -abs(kv[1]))[:5]
            print("    系数最大：" + "、".join(f"{k} {v:+.2f}" for k, v in top))


if __name__ == "__main__":
    main()
