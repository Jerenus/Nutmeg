# ruff: noqa —— 一次性预筛脚本，按当时原样归档
"""逐月：28 类实际出现率 − 市场隐含（深研训练段 1,011 场）。只读。"""
import json, sys, random
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from nutmeg.decision import match_types as mt
rows = [json.loads(l) for l in open(sys.argv[1])]
own = [r for r in rows if r["source"] != "fd" and r["split"] == "train" and r["input"]["market"].get("fair")]
show = ["upset","stalemate","cagey","shootout","rout","hot_win","even_draw","dull_draw","low_draw","shutout_win","tight_win","open_win"]
names = {t.id: t.name for t in mt.TYPES}
by = {}
for r in own:
    m = r["day"][:7]; imp = mt.implied(r["input"]["market"]["fair"])
    for t in show:
        y = r["post"]["labels"].get(t); p = imp.get(t)
        if y is None or p is None: continue
        if t == "upset" and p == 0: continue
        by.setdefault(t, {}).setdefault(m, []).append((bool(y), p))
        by[t].setdefault("全部", []).append((bool(y), p))
def ci(v):
    rnd = random.Random(7); d = [y - p for y, p in v]; n = len(d); bs = []
    for _ in range(2000):
        s = [d[rnd.randrange(n)] for _ in range(n)]; bs.append(sum(s) / n)
    bs.sort(); return bs[50], bs[1949]
months = sorted({m for t in by for m in by[t] if m != "全部"})
print("类型".ljust(10), *[f"{m}".rjust(22) for m in months + ['全部']])
for t in show:
    cells = []
    for m in months + ["全部"]:
        v = by[t].get(m, [])
        if not v: cells.append(" " * 22); continue
        a = sum(y for y, _ in v) / len(v); e = sum(p for _, p in v) / len(v); lo, hi = ci(v)
        cells.append(f"{len(v):4d} {a:5.1%}/{e:5.1%} {100*(a-e):+5.1f}{'*' if lo>0 or hi<0 else ' '}".rjust(22))
    print(names[t][:6].ljust(10), *cells)
print("格式：n 实际/隐含 差(pp)，* = 场级重抽 95% 区间不含 0（未做多重比较校正）")
