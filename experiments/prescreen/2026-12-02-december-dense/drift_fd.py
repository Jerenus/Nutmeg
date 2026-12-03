"""赛前价（开赛前 1–2 天采集）→ 收盘价的位移，十二月密集期对其余月份（事前写定，只描述不设过线）。
football-data.co.uk：Avg* 为赛前市场均价、AvgC* 为收盘均价（缺则 PS/PSC，再缺 B365/B365C）。
热门按收盘定。
度量：热门去水概率 |收盘−赛前| 的均值、≥3pp 占比、带符号均值；比赛日整簇自助求密集期减其余的差。"""
import csv
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

root = Path(sys.argv[1])
TOP = {"E0", "D1", "I1", "SP1", "F1"}
ENG = {"E0", "E1", "E2", "E3", "EC"}
def num(x):
    try:
        v = float(x)
        return v if v > 1 else None
    except (TypeError, ValueError):
        return None
rows = []
for p in sorted(root.glob("*/*.csv")):
    with open(p, encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            ds = (r.get("Date") or "").strip()
            if not ds:
                continue
            try:
                d = datetime.strptime(
                    ds, "%d/%m/%Y" if len(ds.split("/")[-1]) == 4 else "%d/%m/%y"
                ).date()
            except ValueError:
                continue
            for pre, clo in (("Avg", "AvgC"), ("PS", "PSC"), ("B365", "B365C")):
                a = [num(r.get(pre + s)) for s in "HDA"]
                b = [num(r.get(clo + s)) for s in "HDA"]
                if all(a) and all(b):
                    fa = np.array([1 / x for x in a])
                    fa /= fa.sum()
                    fb = np.array([1 / x for x in b])
                    fb /= fb.sum()
                    i = 0 if fb[0] >= fb[2] else 2
                    rows.append((d, p.stem, (fb[i] - fa[i]) * 100, (fb[1] - fa[1]) * 100))
                    break
print("场次", len(rows), min(r[0] for r in rows), max(r[0] for r in rows))
dense = lambda d: d.month == 12 or (d.month == 1 and d.day <= 10)  # noqa: E731
def stat(sub, B=3000):
    days = sorted({r[0] for r in sub})
    di = {d: i for i, d in enumerate(days)}
    dd = np.array([di[r[0]] for r in sub], dtype=int)
    sg = np.array([r[2] for r in sub])
    a = np.abs(sg)
    rng = np.random.default_rng(3)
    D = len(days)
    bs = np.zeros((B, 3))
    for b in range(B):
        w = np.bincount(rng.integers(0, D, D), minlength=D)[dd].astype(float)
        bs[b] = (
            (w * a).sum() / w.sum(),
            (w * (a >= 3)).sum() / w.sum() * 100,
            (w * sg).sum() / w.sum(),
        )
    return dict(n=len(sub), absmean=a.mean(), big=(a >= 3).mean() * 100, signed=sg.mean(), bs=bs)
ci = lambda x: f"[{np.percentile(x, 2.5):+.2f},{np.percentile(x, 97.5):+.2f}]"  # noqa: E731
for name, flt in (
    ("20 级联赛全部", lambda r: True),
    ("五大联赛", lambda r: r[1] in TOP),
    ("英格兰五级", lambda r: r[1] in ENG),
    ("英超", lambda r: r[1] == "E0"),
):
    sub = [r for r in rows if flt(r)]
    a, b = stat([r for r in sub if dense(r[0])]), stat([r for r in sub if not dense(r[0])])
    d = a["bs"] - b["bs"]
    print(f'{name}: 密集期 n={a["n"]} |位移| {a["absmean"]:.2f} ≥3pp {a["big"]:.1f}%'
          f' 热门方向 {a["signed"]:+.2f}'
          f' ｜其余 n={b["n"]} {b["absmean"]:.2f} {b["big"]:.1f}% {b["signed"]:+.2f}'
          f' ｜差 |位移| {a["absmean"]-b["absmean"]:+.2f} {ci(d[:,0])}'
          f' ≥3pp {a["big"]-b["big"]:+.1f} {ci(d[:,1])}'
          f' 方向 {a["signed"]-b["signed"]:+.2f} {ci(d[:,2])}')
