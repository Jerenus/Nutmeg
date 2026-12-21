#!/usr/bin/env python
"""F29 登记前一次性拟合：类型卡五类的外部逐类再校准系数 + 门槛（2026-12-21；证据 §26）。

Jun 2026-12-21「登记，照例走内核正式登记」：把 §25 的副候选（逐类 logistic 再校准
`sigmoid(a + b·logit(现役隐含))`）登记成前瞻实验 F29。本脚本只跑这一次，产出写进登记原件
与 `nutmeg/decision/card_recal.py` 的常量，之后不再拟合。

- **系数**：football-data 主表 22 个联赛、赛季 1920–2627 全部（开发段＋留出段），市场均价收盘
  `AvgCH/AvgCD/AvgCA` 比例去水，开球 ≤ 2026-11-30（本地文件实际只到 11-09）。翻车只在 ≥57% 热门
  的场上拟合（与类型定义同）。不加罚（l2=0），同 §25。
- **外部预筛证据**（登记原件 `external_prescreen`）：只用开发段拟合、套到留出段的读数——这就是
  §25.2 的副候选读数，真正的样本外。
- **门槛**：按留出段的效应量与区间宽度，算「区间上沿 < 0」双侧 95%、功效 80% 要的外部场数；
  按 2025/26 赛季逐月场数推到哪天满。

用法：nice -n 10 uv run python experiments/f29_card_recal_fit.py \\
        --fd-root .nutmeg-data/external/football-data \\
        --cache .nutmeg-data/models/s1-card-devig-2026-12-21/implied-fd.json \\
        --out experiments/prescreen/2026-12-21-f29-card-recal.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np

_CD = importlib.util.spec_from_file_location("s1_card_devig",
                                             Path(__file__).with_name("s1_card_devig.py"))
cd = importlib.util.module_from_spec(_CD)
_CD.loader.exec_module(cd)
r1 = cd.r1

STAR = cd.STAR
Z95, Z80 = 1.959964, 0.841621
EFFECT = -0.0006
"""任务书定的设计效应量：§25 外部留出段副候选读数 −0.0006（每行对数损失差）。"""
START = "2026-12-22"


def coefs(rows: list[dict]) -> dict:
    out = {}
    for t in STAR:
        keep, y = cd.points(rows, t)
        b = r1.fit_logistic(cd._lg([r["cur"][t] for r in keep])[:, None], y, np.ones(len(y)),
                            l2=0.0)
        out[t] = {"a": round(float(b[0]), 4), "b": round(float(b[1]), 4), "n": len(keep),
                  "rate": round(float(y.mean()), 4)}
    return out


def pooled(rows: list[dict], co: dict) -> dict:
    d, days = [], []
    for t in STAR:
        keep, y = cd.points(rows, t)
        if not keep:
            continue
        cur = np.array([r["cur"][t] for r in keep])
        rec = r1.predict(np.array([co[t]["a"], co[t]["b"]]), cd._lg(cur)[:, None])
        d += (r1._row_loss(rec, y) - r1._row_loss(cur, y)).tolist()
        days += [r["day"] for r in keep]
    m, lo, hi = r1.cluster_ci(np.array(d), days)
    return {"n_matches": len({r["id"] for r in rows}), "n_rows": len(d), "mean": m,
            "ci_low": lo, "ci_high": hi}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fd-root", type=Path, required=True)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--procs", type=int, default=6)
    args = ap.parse_args()
    fd = cd.load_fd(args.fd_root)
    cd.attach(fd, args.cache, args.procs)
    for r in fd:
        r["season"] = r["id"][:4]
    dev = [r for r in fd if r["split"] == "dev"]
    hold = [r for r in fd if r["split"] == "hold"]
    co_all, co_dev = coefs(fd), coefs(dev)
    pre = pooled(hold, co_dev)
    by_season = {s: pooled([r for r in hold if r["season"] == s], co_dev)
                 for s in sorted({r["season"] for r in hold})}
    se = (pre["ci_high"] - pre["ci_low"]) / (2 * Z95)
    n_need = pre["n_matches"] * (se * (Z95 + Z80) / abs(EFFECT)) ** 2
    n_min = int(math.ceil(n_need / 100) * 100)
    se_at = se * math.sqrt(pre["n_matches"] / n_min)

    def power(effect: float, n: int) -> float:
        z = abs(effect) / (se * math.sqrt(pre["n_matches"] / n)) - Z95
        return round(0.5 * (1 + math.erf(z / math.sqrt(2))), 3)

    monthly = Counter(r["day"][:7] for r in fd if r["season"] == "2526")
    report = {
        "fit": {"source": "football-data 22 联赛 AvgC* 比例去水，赛季 1920–2627，开球 ≤ 2026-11-30",
                "n_matches": len(fd), "last_day": max(r["day"] for r in fd), "l2": 0.0,
                "coefs": co_all},
        "dev_only_coefs": co_dev,
        "external_prescreen": {"fit": "开发段 1920–2223", "read": "留出段 2324–2627", **pre},
        "holdout_by_season": by_season,
        "power": {"effect": EFFECT, "se_at_holdout": se, "n_needed": n_need, "n_min": n_min,
                  "se_at_n_min": se_at,
                  "power_at_n_min": {str(e): power(e, n_min) for e in (-0.0006, -0.0005, -0.0004)},
                  "power_at_4200": {str(e): power(e, 4200) for e in (-0.0006, -0.0005)}},
        "monthly_2526": dict(sorted(monthly.items())),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("fit", "external_prescreen", "power")},
                     ensure_ascii=False, indent=1))
    print("留出段逐季：", {s: round(v["mean"], 5) for s, v in by_season.items()})


if __name__ == "__main__":
    main()
