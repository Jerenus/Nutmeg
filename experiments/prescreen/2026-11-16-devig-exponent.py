# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""去水指数标定（2026-11-16，前沿调研处置清单·实验 1）。

问题：仓库「60–80% 热门比价格多中」有多少是比例去水的形状？文献预测比例去水把热门低估 2–3pp
（Goto 等 2026：概率 ∝ 比例值^β，β 在 1.06–1.15；Hegarty & Whelan）。
冻结在跑之前的判读规则：
  · 外部开发集定出的 β 区间若含 1.00 → 「去水错设」读法不成立；
  · 外部验证集 0.6–0.8 带残差在修正口径下应缩到区间含 0；
  · 上赛季竞彩样本区间宽约 ±3pp：只能分开 0 与 +5，分不开 0 与 +2。
两个模型（都走唯一实现 `nutmeg.data.prices.devig_power`）：
  M1 三面同指数；M2 平局保留比例值、主客两面带指数。
外部样本：football-data.co.uk 主表 22 联赛、1920–2627 赛季的市场均价收盘列 AvgCH/AvgCD/AvgCA
（不用 Pinnacle 列：站方声明 2025-07-23 起失真）。开发 1920–2223，验证 2324–2627。
自有样本外：jc-history × closing_odds 的 sharp.odds，2026-05-18 之前（上赛季），β 用外部开发集的值原样套。
区间：按「联赛×赛季」（自有样本按比赛日）整簇自助 2000 次，种子 7。

    uv run python experiments/prescreen/2026-11-16-devig-exponent.py <fd_root> .nutmeg-data
"""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from nutmeg.data.prices import devig, devig_power

FACES = ("home", "draw", "away")
GRID = [round(0.90 + 0.005 * i, 3) for i in range(81)]  # 0.90 … 1.30
DEV = {"1920", "2021", "2122", "2223"}
FAV_BANDS = [(0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 1.01)]
RNG = np.random.default_rng(7)
BOOTS = 2000
MODELS = {"M1": (), "M2": ("draw",)}


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x > 1.0 else None


def _date(s):
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def load_fd(root: Path):
    rows = []
    for path in sorted(root.glob("*/*.csv")):
        season, div = path.parent.name, path.stem
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
            for r in csv.DictReader(fh):
                res = {"H": "home", "D": "draw", "A": "away"}.get((r.get("FTR") or "").strip())
                avg = {f: _f(r.get(c)) for f, c in zip(FACES, ("AvgCH", "AvgCD", "AvgCA"))}
                if res is None or None in avg.values():
                    continue
                ps = {f: _f(r.get(c)) for f, c in zip(FACES, ("PSCH", "PSCD", "PSCA"))}
                rows.append({"cluster": f"{div}|{season}", "season": season, "date": _date(r.get("Date") or ""),
                             "odds": avg, "res": res, "ps": None if None in ps.values() else ps})
    return rows


def load_jc(data: Path, until="2026-05-18"):
    hist = json.load(open(data / "jczq" / "jc-history.json"))
    face = {"胜": "home", "平": "draw", "负": "away"}
    rows = []
    for day in sorted(hist):
        if day >= until:
            continue
        p = data / "jczq" / "daily" / day / "closing_odds.json"
        if not p.exists():
            continue
        cl = json.load(open(p))
        for code, m in hist[day].items():
            res = face.get(((m.get("sp") or {}).get("had") or {}).get("outcome"))
            odds = ((cl.get(code) or {}).get("sharp") or {}).get("odds") or {}
            odds = {f: _f(odds.get(f)) for f in FACES}
            if res and None not in odds.values():
                rows.append({"cluster": day, "odds": odds, "res": res})
    return rows


def loglik_grid(rows, fixed):
    """每簇在 β 网格上的对数似然和：{cluster: np.array(len(GRID))}。"""
    out = defaultdict(lambda: np.zeros(len(GRID)))
    for r in rows:
        out[r["cluster"]] += [math.log(devig_power(r["odds"], b, fixed=fixed)[r["res"]]) for b in GRID]
    return dict(out)


def argmax_beta(total):
    i = int(np.argmax(total))
    if 0 < i < len(GRID) - 1:  # 抛物线插值
        a, b, c = total[i - 1], total[i], total[i + 1]
        den = a - 2 * b + c
        return GRID[i] + (0.005 * 0.5 * (a - c) / den if den else 0.0)
    return GRID[i]


def fit_beta(rows, fixed):
    grid = loglik_grid(rows, fixed)
    keys = sorted(grid)
    mat = np.array([grid[k] for k in keys])
    point = argmax_beta(mat.sum(axis=0))
    draws = [argmax_beta(mat[RNG.integers(0, len(keys), len(keys))].sum(axis=0)) for _ in range(BOOTS)]
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return {"beta": round(point, 4), "ci": [round(lo, 4), round(hi, 4)], "se": round(float(np.std(draws)), 4),
            "n": len(rows), "clusters": len(keys)}


def cluster_ci(values, clusters):
    """values 的均值与按簇自助区间（pp 或原单位由调用方定）。"""
    by = defaultdict(list)
    for v, c in zip(values, clusters):
        by[c].append(v)
    sums = np.array([sum(v) for v in by.values()])
    cnts = np.array([len(v) for v in by.values()])
    idx = RNG.integers(0, len(sums), (BOOTS, len(sums)))
    boots = sums[idx].sum(axis=1) / cnts[idx].sum(axis=1)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return float(np.mean(values)), float(lo), float(hi)


def priced(rows, betas):
    """每行三种口径的概率：prop / M1 / M2。"""
    for r in rows:
        r["p"] = {"prop": devig(r["odds"]),
                  **{m: devig_power(r["odds"], betas[m], fixed=fixed) for m, fixed in MODELS.items()}}
    return rows


def _cell(vals, clusters):
    if not vals:
        return None
    m, lo, hi = cluster_ci(vals, clusters)
    return {"mean": round(m, 3), "ci": [round(lo, 3), round(hi, 3)]}


def bucket_table(rows):
    """分桶残差（pp）：桶按比例口径划（与仓库现有读数同口径），残差在三种口径下各算一次。"""
    out = {}
    methods = ("prop", "M1", "M2")

    def add(name, picks):  # picks: [(row, face)]
        if not picks:
            return
        cl = [r["cluster"] for r, _ in picks]
        out[name] = {"n": len(picks), "hit": round(100 * np.mean([r["res"] == f for r, f in picks]), 2),
                     **{m: _cell([100 * ((r["res"] == f) - r["p"][m][f]) for r, f in picks], cl) for m in methods}}

    for lo, hi in FAV_BANDS:
        picks = []
        for r in rows:
            f = max(FACES, key=lambda k: r["p"]["prop"][k])
            if lo <= r["p"]["prop"][f] < hi:
                picks.append((r, f))
        add(f"热门 {lo:.1f}–{min(hi, 1.0):.1f}", picks)
    add("各面 0.1–0.2", [(r, f) for r in rows for f in FACES if 0.1 <= r["p"]["prop"][f] < 0.2])
    add("平局面 全体", [(r, "draw") for r in rows])
    add("主胜面 全体", [(r, "home") for r in rows])
    add("客胜面 全体", [(r, "away") for r in rows])
    return out


def logloss_diff(rows):
    cl = [r["cluster"] for r in rows]
    out = {}
    for m in MODELS:
        d = [-math.log(r["p"][m][r["res"]]) + math.log(r["p"]["prop"][r["res"]]) for r in rows]
        mean, lo, hi = cluster_ci(d, cl)
        out[f"{m}−prop"] = {"mean": round(mean, 5), "ci": [round(lo, 5), round(hi, 5)]}
    return out


def overround(rows):
    return round(100 * (float(np.mean([sum(1 / v for v in r["odds"].values()) for r in rows])) - 1), 2)


def pinnacle_exposure(rows):
    """2025-07-23 之后带 PSC 的行：占比，以及 PSC 与 AvgC 去水后最大面之差（与 2425 赛季作基线比）。"""
    def gaps(sel):
        return [abs(max(devig(r["ps"]).values()) - max(devig(r["odds"]).values())) * 100 for r in sel if r["ps"]]

    after = [r for r in rows if r["date"] and r["date"] >= "2025-07-23"]
    base = [r for r in rows if r["season"] == "2425"]
    ga, gb = gaps(after), gaps(base)
    q = lambda v: [round(float(x), 2) for x in np.percentile(v, [50, 90, 99])] if v else None
    return {"after_0723_rows": len(after), "after_with_psc": len(ga),
            "abs_gap_pp_p50_p90_p99_after": q(ga), "season2425_rows_with_psc": len(gb),
            "abs_gap_pp_p50_p90_p99_2425": q(gb)}


def main():
    fd_root, data = Path(sys.argv[1]), Path(sys.argv[2])
    fd = load_fd(fd_root)
    dev = [r for r in fd if r["season"] in DEV]
    val = [r for r in fd if r["season"] not in DEV]
    jc = load_jc(data)

    fits = {m: {"dev": fit_beta(dev, fixed), "val": fit_beta(val, fixed), "jc_own": fit_beta(jc, fixed)}
            for m, fixed in MODELS.items()}
    betas = {m: fits[m]["dev"]["beta"] for m in MODELS}
    priced(val, betas)
    priced(jc, betas)

    out = {
        "question": "比例去水的形状能解释多少「热门带」残差",
        "betas_applied": betas,
        "fits": fits,
        "overround_pct": {"fd_dev": overround(dev), "fd_val": overround(val), "jc": overround(jc)},
        "n": {"fd_dev": len(dev), "fd_val": len(val), "jc_last_season": len(jc)},
        "buckets_fd_val": bucket_table(val),
        "buckets_jc": bucket_table(jc),
        "logloss_fd_val": logloss_diff(val),
        "logloss_jc": logloss_diff(jc),
        "pinnacle": pinnacle_exposure(fd),
    }
    path = Path(__file__).with_suffix(".json")
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
