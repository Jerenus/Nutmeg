# ruff: noqa —— 一次性预筛脚本，按当时原样归档
"""两种校准对比（只读，训练段）：①逐类再校准（外部场拟系数）；②先校准胜平负（fair^γ，外部场拟 γ）再由比分矩阵推 28 类。"""
import json, sys, random, math
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from nutmeg.decision import match_types as mt
rows = [json.loads(l) for l in open(sys.argv[1])]
fd = [r for r in rows if r["source"] == "fd" and r["input"]["market"].get("fair")]
own = [r for r in rows if r["source"] != "fd" and r["split"] == "train" and r["input"]["market"].get("fair")]
def face(r):
    h, a = r["post"]["ft"]; return "3" if h > a else "1" if h == a else "0"
def sharpen(f, g):
    v = {k: max(f[k], 1e-6) ** g for k in "310"}; s = sum(v.values()); return {k: v[k] / s for k in v}
def ll1x2(rs, g): return -np.mean([math.log(sharpen(r["input"]["market"]["fair"], g)[face(r)]) for r in rs])
gs = np.arange(0.90, 1.31, 0.02)
fd_ll = [ll1x2(fd, g) for g in gs]; g_fd = gs[int(np.argmin(fd_ll))]
own_ll = [ll1x2(own, g) for g in gs]; g_own = gs[int(np.argmin(own_ll))]
print(f"γ（外部场 {len(fd)} 场）= {g_fd:.2f}；γ（深研场，仅参考）= {g_own:.2f}")
print(f"胜平负对数损失 深研场：原始 {ll1x2(own,1.0):.4f} → γ外部 {ll1x2(own,g_fd):.4f}")
T = ["upset", "stalemate", "cagey", "shootout", "rout"]
def lg(p): p = min(max(p, 1e-4), 1 - 1e-4); return math.log(p / (1 - p))
def fitlog(x, y):
    X = np.c_[np.ones(len(x)), x]; w = np.array([0.0, 1.0])
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ w)); H = -(X.T * (p * (1 - p))) @ X - 1e-6 * np.eye(2); w -= np.linalg.solve(H, X.T @ (y - p))
    return w
rnd = random.Random(3); fds = rnd.sample(fd, 6000)
imp_fd = [mt.implied(r["input"]["market"]["fair"]) for r in fds]
coef = {}
for t in T:
    pts = [(lg(i[t]), float(r["post"]["labels"][t])) for r, i in zip(fds, imp_fd) if i.get(t) is not None and not (t == "upset" and i[t] == 0)]
    coef[t] = fitlog(np.array([a for a, _ in pts]), np.array([b for _, b in pts]))
def L(p, y): p = min(max(p, 1e-4), 1 - 1e-4); return -(y * math.log(p) + (1 - y) * math.log(1 - p))
res = {t: {"raw": [], "per_type": [], "gamma": [], "day": []} for t in T}
for r in own:
    f = r["input"]["market"]["fair"]; i0 = mt.implied(f); i1 = mt.implied(sharpen(f, g_fd))
    for t in T:
        y = r["post"]["labels"].get(t)
        if y is None or i0.get(t) is None or (t == "upset" and i0[t] == 0): continue
        y = float(y); a, b = coef[t]
        res[t]["raw"].append(L(i0[t], y)); res[t]["per_type"].append(L(1 / (1 + math.exp(-(a + b * lg(i0[t])))), y))
        res[t]["gamma"].append(L(i1[t], y)); res[t]["day"].append(r["day"])
def ci(d, days):
    d = np.array(d); ud = sorted(set(days)); idx = {u: [] for u in ud}
    for k, u in enumerate(days): idx[u].append(k)
    groups = [np.array(idx[u]) for u in ud]; rnd = random.Random(1); bs = []
    for _ in range(2000):
        pick = np.concatenate([groups[rnd.randrange(len(groups))] for _ in groups]); bs.append(d[pick].mean())
    bs.sort(); return d.mean(), bs[50], bs[1949]
print("\n对数损失差（负数＝更准），按比赛日整簇重抽 95% 区间")
pool = {"per_type": [], "gamma": [], "day": []}
for t in T:
    R = res[t]
    for k in ("per_type", "gamma"):
        pool[k] += list(np.array(R[k]) - np.array(R["raw"]))
    pool["day"] += R["day"]
    a = ci(np.array(R["per_type"]) - np.array(R["raw"]), R["day"]); b = ci(np.array(R["gamma"]) - np.array(R["raw"]), R["day"])
    print(f"  {t:9} n={len(R['raw']):4d}  逐类 {a[0]:+.4f} [{a[1]:+.4f},{a[2]:+.4f}]   先校准胜平负 {b[0]:+.4f} [{b[1]:+.4f},{b[2]:+.4f}]")
a = ci(pool["per_type"], pool["day"]); b = ci(pool["gamma"], pool["day"])
print(f"  五类合并        逐类 {a[0]:+.4f} [{a[1]:+.4f},{a[2]:+.4f}]   先校准胜平负 {b[0]:+.4f} [{b[1]:+.4f},{b[2]:+.4f}]")
