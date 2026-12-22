# ruff: noqa —— 一次性预筛脚本，按当时原样归档
"""系统一「点中」读法：922 场深研训练段，市场隐含 vs 模型折外 vs 出现率常数。只读，不改任何文件。"""
import json, math, random, sys
from collections import defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
W = f"{ROOT}/.nutmeg-data/models/s1-t0-r4-en-2026-12/work/"
rows = [json.loads(l) for l in open(W + "samples.jsonl")]
own = [r for r in rows if r["source"] != "fd" and r["split"] == "train"]
base = json.load(open(W + "baselines-cache.json"))
preds = {}
for k in range(5):
    preds.update({i: v["full"] for i, v in json.load(open(W + f"oof-fold{k}.json"))["preds"].items()})
own = [r for r in own if r["id"] in base and r["id"] in preds]
print("场数", len(own))
AX = {
 "result": ["hot_win","hot_held","hot_lost","mild_win","mild_miss","even_split","even_draw"],
 "shape": ["dull_draw","low_draw","open_draw","shutout_win","tight_win","open_win","rout"],
 "path": ["lead_extend","lead_hold","deadlock_break","level_break","comeback","pegged_back","level_through"],
}
FLAGS = ["upset","dull_draw_flag","stalemate","cagey","shootout","rout"]
def lab(r, t): return r["post"]["labels"].get(t)
freq = {t: sum(bool(lab(r,t)) for r in own)/len(own) for ax in AX.values() for t in ax}

def norm(d, ts):
    v = [max(d.get(t) or 0.0, 1e-9) for t in ts]; s = sum(v); return [x/s for x in v]

out = {}
for ax, ts in AX.items():
    for src in ("market", "model", "freq"):
        if src == "market" and ax == "path": continue
        n=0; top=[0,0,0]; emax=0; size80=0; cov80=0; size90=0; cov90=0; excl_err=0
        for r in own:
            truth = [bool(lab(r,t)) for t in ts]
            if sum(truth) != 1: continue
            p = norm(base[r["id"]] if src=="market" else preds[r["id"]] if src=="model" else freq, ts)
            order = sorted(range(len(ts)), key=lambda i: -p[i]); j = truth.index(True); rank = order.index(j)
            n += 1
            for k in range(3): top[k] += rank <= k
            emax += p[order[0]]
            for lvl, acc in ((0.8, "80"), (0.9, "90")):
                c=0; s=0
                for i in order:
                    c += p[i]; s += 1
                    if c >= lvl: break
                if acc=="80": size80 += s; cov80 += rank < s
                else: size90 += s; cov90 += rank < s
            excl_err += rank == len(ts)-1   # 排掉最不可能的一类却开了
        out[(ax,src)] = dict(n=n, top1=top[0]/n, top2=top[1]/n, top3=top[2]/n, emax=emax/n,
                             size80=size80/n, cov80=cov80/n, size90=size90/n, cov90=cov90/n, last=excl_err/n)
print("\n互斥轴（七选一）：top-k 命中 / 校准后的期望 top-1 / 80%、90% 覆盖要几个类")
print(f"{'轴':8}{'来源':8}{'n':>5}{'top1':>7}{'E[maxp]':>8}{'top2':>7}{'top3':>7}{'|S80|':>7}{'覆盖':>6}{'|S90|':>7}{'覆盖':>6}{'末位开':>7}")
for (ax,src),v in out.items():
    print(f"{ax:8}{src:8}{v['n']:5d}{v['top1']:7.1%}{v['emax']:8.1%}{v['top2']:7.1%}{v['top3']:7.1%}{v['size80']:7.2f}{v['cov80']:6.0%}{v['size90']:7.2f}{v['cov90']:6.0%}{v['last']:7.1%}")

# 标记：前一成点到的精度、上限（被点到场的平均隐含概率）、AUC
def auc(sc, y):
    pos=[s for s,t in zip(sc,y) if t]; neg=[s for s,t in zip(sc,y) if not t]
    if not pos or not neg: return float('nan')
    w=0
    for a in pos:
        for b in neg: w += 1 if a>b else 0.5 if a==b else 0
    return w/len(pos)/len(neg)
print("\n带追问的五类：前一成点到的命中、市场自己预言的命中（=被点到场的平均概率）、AUC")
GATE = {"upset":0.39,"stalemate":0.24,"cagey":0.31,"shootout":0.41,"rout":0.32}
for t in ["upset","stalemate","cagey","shootout","rout"]:
    rs=[r for r in own if lab(r,t) is not None and base[r["id"]].get(t) is not None]
    y=[bool(lab(r,t)) for r in rs]; pm=[base[r["id"]][t] for r in rs]; po=[preds[r["id"]][t] for r in rs]
    fl=[i for i,p in enumerate(pm) if p>=GATE[t]]
    hit=sum(y[i] for i in fl); exp=sum(pm[i] for i in fl)
    mx=max(pm)
    print(f"{t:9} n={len(rs):4d} 出现率 {sum(y)/len(y):5.1%} 点到 {len(fl):3d} 中 {hit:3d}（{hit/max(len(fl),1):5.1%}，市场自己预期 {exp/max(len(fl),1):5.1%}） 隐含最高 {mx:4.0%}  AUC 市场 {auc(pm,y):.3f} 模型 {auc(po,y):.3f}")
json.dump({f"{a}|{s}":v for (a,s),v in out.items()}, open(sys.argv[1],"w"), ensure_ascii=False, indent=1)
