"""校准器换样本的离线对照（2026-12-03，Jun「可以，同意，干」）。

现役的月度校准器（`nutmeg/decision/s1_calib.py`，situ-v1）只吃深研场，首拟合只学到一个常数。
这里把**价格层与赛程层**改用外部联赛数据拟合（约 5.5 万场，标签是赛果与收盘价，没有任何研究判断），
机制原样复用 `s1_calib.fit_arrays`（岭回归、按比赛日分折、一倍标准误、照市场端点）。
研究事实层这一版不接：等结构字段重写后用规则算出的版本再接。

外部场的赛程标签只从联赛赛程算（外部数据没有杯赛和欧战），所以「短休」「少休」对有杯赛、欧战的球队
会算宽——这一条在读数里单独看，不默认它能搬到我们自己的比赛上。

读法（跑之前写定）：
  E1 外部场内部：每个目标按比赛日 5 折的折外误差对市场（`fit_arrays` 自带），以及它选了哪个端点。
  E2 搬到深研场（主读数）：对 2026-10、2026-11 两个月，各用月初之前的数据拟合，给当月深研场打分。
     三个做法都对同一批场、同一个基线（修正去水）：
       现役  ＝ situ-v1，只用月初之前的深研场；
       外部  ＝ 只用月初之前的外部场，特征只有价格层与赛程层；
       外部＋本池常数 ＝ 外部那版之后，再加一个用月初之前深研场残差拟合的常数。
     逐目标报均方误差差（按比赛日整簇的 95% 区间）：各自对市场、外部对现役。
     「外部 − 现役」的区间不整体 >0 → 不差于现役，可以并排上影子；整体 <0 → 更好。
  E3 12 月已有赛果的深研场：只描述，不下结论。

用法：uv run python experiments/s1_calib_external.py [--write-model]
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from nutmeg.decision import s1_calib as sc  # noqa: E402
from nutmeg.decision import s1_monthly as sm  # noqa: E402
from nutmeg.decision.s1_calib_ext import (  # noqa: E402
    EXT_FEATURES,
    EXT_TARGETS,
    external_views,
    fit_external,
    predict_ext,
)

TABLE = Path(".nutmeg-data/models/s1-samples/s1-unified-2026-12-03.jsonl.gz")
OUT = Path(".nutmeg-data/models/s1-calib-external")
MONTHS = ("2026-10", "2026-11")


def fd_rows() -> list[dict]:
    rows = []
    with gzip.open(TABLE, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["source"] == "fd" and not row.get("dup_of"):
                prices = {p["kind"]: p["fair"] for p in row["input"]["prices"] if p.get("fair")}
                rows.append({"id": row["id"], "day": row["day"], "home": row["home"],
                             "away": row["away"], "league": row["league"],
                             "fair": row["input"]["market"]["fair"],
                             "closing": prices.get("closing_avg"),
                             "ft": row["post"]["ft"], "ht": row["post"].get("ht")})
    return rows


def fmt(d, days, k: float = 1e4) -> str:
    d = np.asarray(d, dtype=float)
    lo, hi = sc.mean_ci(d, days)
    return f"{d.mean() * k:+.2f} [{lo * k:+.2f}, {hi * k:+.2f}]"


def own_rows(views, t, *, month: str | None = None, cutoff: str | None = None,
             after: str | None = None):
    rows = []
    for v in views:
        if not (v.research or {}).get("prospective") or not v.day:
            continue
        if month and not v.day.startswith(month):
            continue
        if cutoff and not v.day < cutoff:
            continue
        if after and not v.day >= after:
            continue
        y, b = t.y(v), t.base(v)
        if y is not None and b is not None:
            rows.append((v, y, b))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-model", action="store_true",
                        help="把截止 2026-12-01 的外部版模型写进报告目录（只是离线产物）")
    args = parser.parse_args()
    ext = external_views(fd_rows())
    own, _ = sm.load_views()
    print(f"外部场视图 {len(ext)}（{min(v.day for v in ext)} – {max(v.day for v in ext)}）；"
          f"深研场视图 {len(own)}")
    report: dict = {"features": list(EXT_FEATURES)}

    print("\nE1 外部场内部（截止 2026-12-01；均方误差差的单位是万分之一）")
    full = fit_external(ext, cutoff="2026-12-01", boot=200)
    report["E1"] = {}
    for tid, m in full["targets"].items():
        if "beta" not in m:
            print(f"  {m['name']}：跳过（{m.get('skipped')}）")
            continue
        d = m["oof_vs_market"]
        on = {f: round(b * 100, 2) for f, b in m["beta"].items() if abs(b) >= 5e-4}
        print(f"  {m['name']}：{sm.MODE[m['mode']]} n={m['n']} λ={m['lam']:g} "
              f"常数 {m['b0_fit'] * 100:+.2f}pp｜折外对市场 {d['rel_pct']:+.2f}% "
              f"[{d['rel_ci'][0]:+.2f}, {d['rel_ci'][1]:+.2f}]｜启用的系数（pp）{on or '无'}")
        report["E1"][tid] = {"mode": m["mode"], "n": m["n"], "lam": m["lam"], "b0": m["b0"],
                             "beta": m["beta"], "oof_vs_market": d}

    print("\nE2 搬到深研场：2026-10、2026-11 两个月滚动（均方误差差，万分之一；负＝更准）")
    report["E2"] = {}
    targets = {t.id: t for t in sc.TARGETS}
    for tid, ext_t in EXT_TARGETS.items():
        t = targets[tid]
        got = {"market": [], "live": [], "ext": [], "ext_c": [], "days": []}
        for month in MONTHS:
            start = f"{month}-01"
            test = own_rows(own, t, month=month)
            prior = own_rows(own, t, cutoff=start)
            if not test or len(prior) < sc.MIN_ROWS:
                continue
            live = sc.fit(own, cutoff=start, boot=0)["targets"].get(tid) or {}
            model = fit_external(ext, cutoff=start, boot=0, only=(tid,))
            em = model["targets"].get(tid) or {}

            def ext_adj(v, em=em):
                return predict_ext(em, v) if "beta" in em else 0.0

            shift = float(np.mean([y - b - ext_adj(v) for v, y, b in prior]))
            x_live = sc.design([v for v, _, _ in test])
            beta = np.array([live.get("beta", {}).get(f, 0.0) for f in sc.FEATURES])
            live_adj = (live.get("b0", 0.0) + x_live @ beta if "beta" in live
                        else np.zeros(len(test)))
            for (v, y, b), la in zip(test, live_adj, strict=True):
                ea = ext_adj(v)
                got["market"].append((y - b) ** 2)
                got["live"].append((y - b - la) ** 2)
                got["ext"].append((y - b - ea) ** 2)
                got["ext_c"].append((y - b - ea - shift) ** 2)
                got["days"].append(v.day)
        if not got["days"]:
            continue
        a = {k: np.array(v) for k, v in got.items() if k != "days"}
        days = got["days"]
        line = (f"  {ext_t.name} n={len(days)}｜现役对市场 {fmt(a['live'] - a['market'], days)}"
                f"｜外部对市场 {fmt(a['ext'] - a['market'], days)}"
                f"｜外部＋本池常数对市场 {fmt(a['ext_c'] - a['market'], days)}"
                f"｜外部对现役 {fmt(a['ext'] - a['live'], days)}"
                f"｜外部＋本池常数对现役 {fmt(a['ext_c'] - a['live'], days)}")
        print(line)
        report["E2"][tid] = {
            "n": len(days),
            **{name: [float(d.mean()), *sc.mean_ci(d, days)] for name, d in (
                ("live_vs_market", a["live"] - a["market"]),
                ("ext_vs_market", a["ext"] - a["market"]),
                ("extc_vs_market", a["ext_c"] - a["market"]),
                ("ext_vs_live", a["ext"] - a["live"]),
                ("extc_vs_live", a["ext_c"] - a["live"]))}}

    print("\nE3 12 月已有赛果的深研场（只描述）")
    live_dir = sm.latest_model(Path(".nutmeg-data"), date.today().isoformat())
    live_model = (json.loads((live_dir / "model.json").read_text(encoding="utf-8"))
                  if live_dir else {})
    for tid in ("fav_win", "draw"):
        t = targets[tid]
        test = own_rows(own, t, after="2026-12-01")
        if not test:
            continue
        em = full["targets"].get(tid) or {}
        lv = live_model.get("targets", {}).get(tid) or {}
        x_live = sc.design([v for v, _, _ in test])
        beta = np.array([lv.get("beta", {}).get(f, 0.0) for f in sc.FEATURES])
        la = lv.get("b0", 0.0) + x_live @ beta if "beta" in lv else np.zeros(len(test))
        mk = np.mean([(y - b) ** 2 for _, y, b in test])
        li = np.mean([(y - b - a) ** 2 for (_, y, b), a in zip(test, la, strict=True)])
        ex = np.mean([(y - b - (predict_ext(em, v) if "beta" in em else 0.0)) ** 2
                      for v, y, b in test])
        print(f"  {t.name} n={len(test)}｜均方误差 市场 {mk:.4f}｜现役 {li:.4f}｜外部 {ex:.4f}")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    if args.write_model:
        (OUT / "model-2026-12-01.json").write_text(
            json.dumps(full, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n报告 → {OUT / 'report.json'}")


if __name__ == "__main__":
    main()
