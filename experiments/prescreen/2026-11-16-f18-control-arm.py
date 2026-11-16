# ruff: noqa —— 观察型对照读数，可随样本增长重跑；不进判决
"""F18 许可证的对照臂：同样多的场，直接按市场概率从高到低挑，会不会一样好（2026-11-16）。

F18 比的是「有证组」对「无证组」的热门残差。外部文献提醒：把连续概率粗化成档会丢信息，
LLM 给出的结构标签多半在复述市场排序。所以加一个更刻薄的对照——在 F18 的同一批合格场里
（前瞻可证、非平热门 ≥57%、标签齐），取与有证组同样多的场，但只按市场热门概率从高到低挑。
读数：有证组命中率与残差；对照臂命中率与残差；两者命中率之差（按场自助，种子 7）。
许可证若只是在挑「更热的热门」，两臂命中率应当相近。
这是观察读数：不改 F18 的登记原文、适配器、样本账与判决。取数直接读语料，
与样本账冻结口径可能差一两场。F18 现在有证组很小，n<30 时只看方向不下结论。

    uv run python experiments/prescreen/2026-11-16-f18-control-arm.py
"""
from __future__ import annotations

import json
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, ".")
from nutmeg.decision.faces import CODE_OF
from nutmeg.decision.rsi_grading import (LICENCE_FAV_MIN, _OPPOSITE, _in_date_window, _modal, _priced,
                                         _proven, licence_of)

BOOTS = 4000


def eligible(rows, window):
    out = []
    for r in _priced(rows):
        labels = r.get("labels") or {}
        if not _in_date_window(r, window) or not _proven(r) or not labels:
            continue
        modal = _modal(r["fair"])
        if modal == "draw" or float(r["fair"][modal]) < LICENCE_FAV_MIN:
            continue
        anchor = labels.get("anchor_side")
        if anchor in _OPPOSITE and anchor != modal:
            continue
        lic = licence_of(labels, modal)
        if lic is None:
            continue
        p = float(r["fair"][modal])
        out.append({"key": r["key"], "licensed": lic, "p": p,
                    "hit": 1.0 if r["actual"] == CODE_OF[modal] else 0.0})
    return out


def arm(rows):
    if not rows:
        return None
    return {"n": len(rows), "hit_pct": round(100 * statistics.fmean(r["hit"] for r in rows), 1),
            "mean_p_pct": round(100 * statistics.fmean(r["p"] for r in rows), 1),
            "residual_pp": round(100 * statistics.fmean(r["hit"] - r["p"] for r in rows), 1)}


def main():
    window = json.loads(Path("experiments/registry/F18.json").read_text(encoding="utf-8"))["window"]
    rows = eligible(json.loads(Path("experiments/corpus-v2.json").read_text(encoding="utf-8"))["rows"],
                    window)
    licensed = [r for r in rows if r["licensed"]]
    control = sorted(rows, key=lambda r: (-r["p"], r["key"]))[:len(licensed)]
    out = {"window": window, "eligible": len(rows), "licensed": arm(licensed),
           "unlicensed": arm([r for r in rows if not r["licensed"]]),
           "control_top_by_market": arm(control),
           "overlap_with_licensed": len({r["key"] for r in licensed} & {r["key"] for r in control})}
    if licensed:
        rng = random.Random(7)
        diffs = sorted(statistics.fmean(rng.choice(licensed)["hit"] for _ in licensed)
                       - statistics.fmean(rng.choice(control)["hit"] for _ in control)
                       for _ in range(BOOTS))
        out["hit_diff_licensed_minus_control_pp"] = {
            "point": round(100 * (statistics.fmean(r["hit"] for r in licensed)
                                  - statistics.fmean(r["hit"] for r in control)), 1),
            "ci": [round(100 * diffs[int(0.025 * BOOTS)], 1), round(100 * diffs[int(0.975 * BOOTS) - 1], 1)]}
    out["read"] = "n<30：只看方向" if len(licensed) < 30 else "可读"
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
