"""圣诞格拆解（描述用，事后切片，不作判定）：英格兰五级 12-20~01-05 双方密集 844 场。
用法：uv run python -I xmas_split.py <csv根> <仓库根>"""
import importlib.util
import json
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("dl", Path(__file__).with_name("dec_load.py"))
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)
lc = dl.lc
games, _ = lc.load(dl.ROOT)
E = lc.enrich(games)
X = [x for x in E if x["div"] in dl.ENG and dl.xmas(x["date"])]
print("圣诞层", len(X), "双方密集", sum(x["cell"] == "双方密集" for x in X))

def resid(rows, B=2000, seed=3):
    if len(rows) < 30:
        return None
    w = np.array([x["res"] == "胜" for x in rows], float)
    d = np.array([x["res"] == "平" for x in rows], float)
    l = 1 - w - d  # noqa: E741
    pf = np.array([x["pf"] for x in rows])
    pdr = np.array([x["pdraw"] for x in rows])
    pdg = np.array([x["pd"] for x in rows])
    days = sorted({x["date"] for x in rows})
    di = {t: i for i, t in enumerate(days)}
    dd = np.array([di[x["date"]] for x in rows])
    D = len(days)
    rng = np.random.default_rng(seed)
    bs = np.zeros((B, 3))
    for b in range(B):
        wt = np.bincount(rng.integers(0, D, D), minlength=D)[dd].astype(float)
        s = wt.sum()
        bs[b] = [(wt * (w - pf)).sum() / s, (wt * (d - pdr)).sum() / s, (wt * (l - pdg)).sum() / s]
    f = lambda a, i: (  # noqa: E731
        f"{a*100:+.1f} [{np.percentile(bs[:, i], 2.5)*100:+.1f},"
        f" {np.percentile(bs[:, i], 97.5)*100:+.1f}]"
    )
    return dict(n=len(rows), days=D, mkt_fav=round(float(pf.mean()) * 100, 1),
                fav=f((w - pf).mean(), 0),
                draw=f((d - pdr).mean(), 1), dog=f((l - pdg).mean(), 2))

out = {}
def show(name, rows):
    r = resid(rows)
    out[name] = r
    print(name, r)
C = [x for x in X if x["cell"] == "双方密集"]
O = [x for x in X if x["cell"] == "其余"]  # noqa: E741
show("双方密集·全部（原始残差）", C)
show("同层其余（原始残差）", O)
for dv, nm in (("E0", "英超"), ("E1", "英冠"), ("E2", "英甲"), ("E3", "英乙"), ("EC", "全国联赛")):
    show(f"双方密集·{nm}", [x for x in C if x["div"] == dv])
    show(f"其余·{nm}", [x for x in O if x["div"] == dv])
show("双方密集·英超+英冠", [x for x in C if x["div"] in ("E0", "E1")])
show("其余·英超+英冠", [x for x in O if x["div"] in ("E0", "E1")])
for lo, hi, nm in ((0, .45, "热门<45%"), (.45, .57, "热门45–57%"), (.57, 1, "热门≥57%")):
    show(f"双方密集·{nm}", [x for x in C if lo <= x["pf"] < hi])
show("双方密集·≤1920", [x for x in C if x["season"] <= "1920"])
show("双方密集·≥2021", [x for x in C if x["season"] >= "2021"])
show("双方密集·热门主场", [x for x in C if x["fh"]])
show("双方密集·热门客场", [x for x in C if not x["fh"]])
show("双方密集·两边都休2天", [x for x in C if max(x["rf"], x["rd"]) == 2])
show("双方密集·有一边休3天", [x for x in C if max(x["rf"], x["rd"]) == 3])
by = {}
for x in C:
    by.setdefault(x["season"], []).append(x)
print("逐季 n / 热门残差:", {
    s: (len(v), round(float(np.mean([(x["res"] == "胜") - x["pf"] for x in v])) * 100, 1))
    for s, v in sorted(by.items())
})
out["by_season"] = {
    s: [len(v), round(float(np.mean([(x["res"] == "胜") - x["pf"] for x in v])) * 100, 1)]
    for s, v in sorted(by.items())
}
Path(__file__).with_name("xmas_split.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=1)
)
