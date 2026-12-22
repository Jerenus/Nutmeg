# ruff: noqa —— 一次性预筛脚本，按当时原样归档
"""再校准值不值：外部场核对翻车偏差；深研场按月留一做再校准，对数损失 再校准 − 原始隐含。只读。"""
import json, sys, math, random
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from nutmeg.decision import match_types as mt
rows = [json.loads(l) for l in open(sys.argv[1])]
T = ["upset","stalemate","cagey","shootout","rout"]
def implied_rows(rs, cap=None):
    out = []
    rnd = random.Random(3); rs = [r for r in rs if r["input"]["market"].get("fair")]
    if cap and len(rs) > cap: rs = rnd.sample(rs, cap)
    for r in rs:
        imp = mt.implied(r["input"]["market"]["fair"]); out.append((r, imp))
    return out
fd = implied_rows([r for r in rows if r["source"] == "fd"], cap=6000)
own = implied_rows([r for r in rows if r["source"] != "fd" and r["split"] == "train"])
def fit(x, y, iters=50):
    X = np.c_[np.ones_like(x), x]; w = np.array([0.0, 1.0])
    for _ in range(iters):
        p = 1/(1+np.exp(-X@w)); g = X.T@(y-p); H = -(X.T*(p*(1-p)))@X - 1e-6*np.eye(2)
        w = w - np.linalg.solve(H, g)
    return w
def lg(p): p = np.clip(p, 1e-4, 1-1e-4); return np.log(p/(1-p))
def ll(p, y): p = np.clip(p, 1e-4, 1-1e-4); return -(y*np.log(p)+(1-y)*np.log(1-p))
for name, data in (("外部场（抽 6,000）", fd), ("深研场 1,011", own)):
    print(f"\n{name}")
    for t in T:
        pts = [(imp[t], bool(r["post"]["labels"][t]), r["day"][:7]) for r, imp in data
               if imp.get(t) is not None and r["post"]["labels"].get(t) is not None and not (t == "upset" and imp[t] == 0)]
        p = np.array([a for a, _, _ in pts]); y = np.array([b for _, b, _ in pts], float); grp = [c for _, _, c in pts]
        line = f"  {t:9} n={len(p):5d} 实际 {y.mean():5.1%} 隐含 {p.mean():5.1%} 差 {100*(y.mean()-p.mean()):+5.1f}pp"
        if name.startswith("深研"):
            # 按月留一：用外部场 + 其余月份拟合再校准系数
            fp = np.array([imp[t] for r, imp in fd if imp.get(t) is not None and not (t=="upset" and imp[t]==0)])
            fy = np.array([bool(r["post"]["labels"][t]) for r, imp in fd if imp.get(t) is not None and not (t=="upset" and imp[t]==0)], float)
            q = np.zeros_like(p); qe = np.zeros_like(p)
            for m in sorted(set(grp)):
                tr = np.array([g != m for g in grp]); te = ~tr
                w = fit(lg(p[tr]), y[tr]); q[te] = 1/(1+np.exp(-(w[0]+w[1]*lg(p[te]))))
                w2 = fit(lg(fp), fy); qe[te] = 1/(1+np.exp(-(w2[0]+w2[1]*lg(p[te]))))
            d = ll(q, y) - ll(p, y); d2 = ll(qe, y) - ll(p, y)
            rnd = random.Random(1); idx = np.arange(len(d))
            def b(dd):
                bs = sorted(dd[rnd.choices(idx, k=len(idx))].mean() for _ in range(2000)); return bs[50], bs[1949]
            lo, hi = b(d); lo2, hi2 = b(d2)
            line += f" | 本场再校准−原始 {d.mean():+.4f} [{lo:+.4f},{hi:+.4f}] | 外部场系数−原始 {d2.mean():+.4f} [{lo2:+.4f},{hi2:+.4f}]"
        else:
            w = fit(lg(p), y); line += f" | 系数 a={w[0]:+.2f} b={w[1]:.2f}"
        print(line)
