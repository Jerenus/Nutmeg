# ruff: noqa —— 一次性预筛脚本，按当时原样归档
"""换一种标签粒度会怎样：用同一份市场比分矩阵算几种候选目标的点中率与 80% 覆盖。"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from nutmeg.decision import dcfit
W = f"{ROOT}/.nutmeg-data/models/s1-t0-r4-en-2026-12/work/"
rows = [json.loads(l) for l in open(W + "samples.jsonl")]
own = [r for r in rows if r["source"] != "fd" and r["split"] == "train" and r["input"]["market"].get("fair")]
TARGETS = {
 "胜平负 3 类": lambda h,a: "3" if h>a else "1" if h==a else "0",
 "总进球 ≤1/2–3/≥4": lambda h,a: "lo" if h+a<=1 else "mid" if h+a<=3 else "hi",
 "总进球 ≤2/≥3": lambda h,a: "u" if h+a<=2 else "o",
 "双方进球 是/否": lambda h,a: "y" if h and a else "n",
 "胜平负×大小 6 类": lambda h,a: ("3" if h>a else "1" if h==a else "0") + ("u" if h+a<=2 else "o"),
 "净胜分档 5 类": lambda h,a: str(max(-2,min(2,h-a))),
 "精确比分": lambda h,a: f"{min(h,5)}-{min(a,5)}",
}
cache = {}
res = {k: dict(n=0, top1=0, emax=0, s80=0, c80=0, k=set()) for k in TARGETS}
for r in own:
    f = r["input"]["market"]["fair"]
    params, _ = dcfit.fit({"ph": f["3"], "pd": f["1"], "pa": f["0"], "ttg": None}, fix_rho=-0.06)
    m = dcfit.matrix(*params)
    h, a = r["post"]["ft"]
    for name, fn in TARGETS.items():
        dist = {}
        for (i, j), p in m.items(): dist[fn(i, j)] = dist.get(fn(i, j), 0) + p
        s = sum(dist.values()); dist = {k: v/s for k, v in dist.items()}
        order = sorted(dist, key=lambda k: -dist[k]); truth = fn(h, a)
        R = res[name]; R["n"] += 1; R["k"] |= set(dist)
        R["top1"] += order[0] == truth; R["emax"] += dist[order[0]]
        c = 0; S = []
        for k in order:
            c += dist[k]; S.append(k)
            if c >= 0.8: break
        R["s80"] += len(S); R["c80"] += truth in S
print(f"{'目标':18}{'类数':>4}{'n':>5}{'单选命中':>9}{'市场预期':>9}{'80%集合大小':>11}{'实际覆盖':>9}")
for name, R in res.items():
    n = R["n"]; print(f"{name:18}{len(R['k']):4d}{n:5d}{R['top1']/n:9.1%}{R['emax']/n:9.1%}{R['s80']/n:11.2f}{R['c80']/n:9.1%}")
