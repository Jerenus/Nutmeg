"""十二月密集期：赛程损耗、状态、阵容深度代理相对收盘价有没有多出来的信息（2026-12-02，事前写定）。

问题（Jun 12-02）：十二月赛程密集，阵容深度、战损、状态、战意的比重该不该调高。
能量的：football-data.co.uk 12 季 20 级联赛（只有联赛场，杯赛欧战看不见；
  休息天数是真实休息的上界）。
量不了的：战意、伤停名单、轮换幅度（没有历史数据源），照实写「没量」。

分层（先写定）：密集期＝12-01 至次年 01-10；其余＝赛季其他日子。
  另看一层英格兰四级 + 全国联赛的 12-20 至 01-05（圣诞赛程）。
格子（先写定，都相对同一分层里的「其余」格、按热门价格带调整）：
  损耗：热门少休 / 对手少休 / 双方密集（定义与 2026-11-06-load-cells-external.py 冻结一致）
  状态：热门状态更差（热门近 5 场联赛积分比对手少 ≥3 分）/ 热门低迷（热门近 5 场 ≤4 分）；
    不足 5 场的不入格
  深度代理：热门是该联赛本季收盘隐含胜率均值前 4 的队（豪门当热门）
  整体：热门胜率、平局率相对市场的残差（不分格）
判定（先写定）：一个格要算「十二月该加权」，须同时 ① 密集期调整后效应绝对值 ≥2pp
  ② 比赛日整簇自助 95% 区间不含 0
  ③ 前后两段赛季（≤1920 / ≥2021）同号 ④ 密集期减其余的差，区间不含 0。四条缺一条都记「没量出来」。
用法：uv run python -I dec_load.py <csv根目录> <仓库根>
"""
import importlib.util
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

ROOT, REPO = Path(sys.argv[1]), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location(
    "lc", REPO / "experiments/prescreen/2026-11-06-load-cells-external.py"
)
lc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lc)
BANDS = lc.BANDS
ENG = {"E0", "E1", "E2", "E3", "EC"}


def dense(d: date) -> bool:
    return d.month == 12 or (d.month == 1 and d.day <= 10)


def xmas(d: date) -> bool:
    return (d.month == 12 and d.day >= 20) or (d.month == 1 and d.day <= 5)


def add_form_and_depth(games, E):
    """近 5 场联赛积分（赛前）与「本季隐含胜率前 4」。"""
    by = defaultdict(list)
    for i, g in enumerate(games):
        by[(g["season"], g["div"], g["h"])].append((g["date"], i, True))
        by[(g["season"], g["div"], g["a"])].append((g["date"], i, False))
    pts5 = {}
    strength = defaultdict(list)
    for (season, div, team), lst in by.items():
        lst.sort()
        hist = []
        for _d, i, home in lst:
            pts5[(team, i)] = sum(hist[-5:]) if len(hist) >= 5 else None
            g = games[i]
            r = g["ftr"]
            hist.append(3 if (r == "H") == home and r != "D" else 1 if r == "D" else 0)
            if g["odds"]:
                inv = [1 / x for x in g["odds"]]
                s = sum(inv)
                strength[(season, div, team)].append((inv[0] if home else inv[2]) / s)
    top = set()
    per = defaultdict(list)
    for (season, div, team), v in strength.items():
        per[(season, div)].append((float(np.mean(v)), team))
    for (season, div), v in per.items():
        v.sort(reverse=True)
        top |= {(season, div, t) for _, t in v[:4]}
    # enrich() 输出的行是 dict(g, ...) 的拷贝，用 (season, div, date, h, a) 对回下标
    key = {(g["season"], g["div"], g["date"], g["h"], g["a"]): i for i, g in enumerate(games)}
    for x in E:
        i = key[(x["season"], x["div"], x["date"], x["h"], x["a"])]
        fav, dog = (x["h"], x["a"]) if x["fh"] else (x["a"], x["h"])
        pf5, pd5 = pts5.get((fav, i)), pts5.get((dog, i))
        x["form"] = (
            None if pf5 is None or pd5 is None
            else ("热门状态更差" if pf5 - pd5 <= -3 else "其余")
        )
        x["slump"] = None if pf5 is None else ("热门低迷" if pf5 <= 4 else "其余")
        x["big"] = "豪门当热门" if (x["season"], x["div"], fav) in top else "其余"
    return E


def cell_table(rows, field, B=2000, seed=11):
    rows = [x for x in rows if x.get(field) is not None]
    cells = ["其余"] + sorted({x[field] for x in rows} - {"其余"})
    n = len(rows)
    win = np.array([x["res"] == "胜" for x in rows], float)
    drw = np.array([x["res"] == "平" for x in rows], float)
    pf = np.array([x["pf"] for x in rows])
    pdr = np.array([x["pdraw"] for x in rows])
    bd = np.digitize(pf, BANDS) - 1
    cl = np.array([cells.index(x[field]) for x in rows])
    days = sorted({x["date"] for x in rows})
    di = {d: i for i, d in enumerate(days)}
    dd = np.array([di[x["date"]] for x in rows])
    nb, nc = len(BANDS) - 1, len(cells)
    res, dres = win - pf, drw - pdr

    def stat(w, y):
        m = cl == 0
        s = np.bincount(bd[m], w[m], nb)
        a = np.bincount(bd[m], w[m] * y[m], nb) / np.where(s > 0, s, 1)
        adj = y - a[bd]
        tot = np.bincount(cl, w, nc)
        return np.bincount(cl, w * adj, nc) / np.where(tot > 0, tot, 1)

    a0, d0 = stat(np.ones(n), res), stat(np.ones(n), dres)
    rng = np.random.default_rng(seed)
    D = len(days)
    bs, bsd = np.zeros((B, nc)), np.zeros((B, nc))
    for b in range(B):
        w = np.bincount(rng.integers(0, D, D), minlength=D)[dd].astype(float)
        bs[b], bsd[b] = stat(w, res), stat(w, dres)
    out = {}
    for i, c in enumerate(cells):
        if i == 0:
            continue
        m = cl == i
        out[c] = dict(n=int(m.sum()), adj=float(a0[i]), bs=bs[:, i],
                      adj_draw=float(d0[i]), bsd=bsd[:, i],
                      raw=float(res[m].mean()), mkt=float(pf[m].mean()))
    return out


def overall(rows, B=2000, seed=5):
    win = np.array([x["res"] == "胜" for x in rows], float)
    drw = np.array([x["res"] == "平" for x in rows], float)
    pf = np.array([x["pf"] for x in rows])
    pdr = np.array([x["pdraw"] for x in rows])
    days = sorted({x["date"] for x in rows})
    di = {d: i for i, d in enumerate(days)}
    dd = np.array([di[x["date"]] for x in rows])
    rng = np.random.default_rng(seed)
    D = len(days)
    bs, bsd = np.zeros(B), np.zeros(B)
    for b in range(B):
        w = np.bincount(rng.integers(0, D, D), minlength=D)[dd].astype(float)
        bs[b] = (w * (win - pf)).sum() / w.sum()
        bsd[b] = (w * (drw - pdr)).sum() / w.sum()
    return dict(n=len(rows), fav=float((win - pf).mean()), bs=bs,
                draw=float((drw - pdr).mean()), bsd=bsd,
                draw_rate=float(drw.mean()), mkt_draw=float(pdr.mean()),
                fav_rate=float(win.mean()), mkt_fav=float(pf.mean()))


def ci(a):
    return [round(float(np.percentile(a, 2.5)) * 100, 2),
            round(float(np.percentile(a, 97.5)) * 100, 2)]


def main():
    games, _ = lc.load(ROOT)
    E = add_form_and_depth(games, lc.enrich(games))
    strata = {"密集期 12-01~01-10": [x for x in E if dense(x["date"])],
              "其余月份": [x for x in E if not dense(x["date"])],
              "英格兰圣诞赛程 12-20~01-05": [x for x in E if x["div"] in ENG and xmas(x["date"])]}
    print("可分格场次", len(E), {k: len(v) for k, v in strata.items()})
    out = {"n": {k: len(v) for k, v in strata.items()}, "overall": {}, "cells": []}
    for k, v in strata.items():
        o = overall(v)
        out["overall"][k] = dict(
            n=o["n"], fav_rate=round(o["fav_rate"] * 100, 1), mkt_fav=round(o["mkt_fav"] * 100, 1),
            fav_resid=round(o["fav"] * 100, 2), fav_ci=ci(o["bs"]),
            draw_rate=round(o["draw_rate"] * 100, 1), mkt_draw=round(o["mkt_draw"] * 100, 1),
            draw_resid=round(o["draw"] * 100, 2), draw_ci=ci(o["bsd"]))
        print(k, out["overall"][k])
    for field, label in (
        ("cell", "损耗"), ("form", "状态"), ("slump", "状态"), ("big", "深度代理")
    ):
        T = {k: cell_table(v, field) for k, v in strata.items()}
        early = cell_table(
            [x for x in strata["密集期 12-01~01-10"] if x["season"] <= "1920"], field, B=400
        )
        late = cell_table(
            [x for x in strata["密集期 12-01~01-10"] if x["season"] >= "2021"], field, B=400
        )
        for c in T["密集期 12-01~01-10"]:
            d, r = T["密集期 12-01~01-10"][c], T["其余月份"].get(c)
            x = T["英格兰圣诞赛程 12-20~01-05"].get(c)
            for tgt, a, b in (("热门胜", "adj", "bs"), ("平局", "adj_draw", "bsd")):
                diff = d[b] - r[b]
                dc, fc = ci(d[b]), ci(diff)
                e, l = early.get(c, {}).get(a), late.get(c, {}).get(a)  # noqa: E741
                ok = [abs(d[a]) >= .02, dc[0] > 0 or dc[1] < 0,
                      e is not None and l is not None and e * l > 0, fc[0] > 0 or fc[1] < 0]
                row = dict(group=label, cell=c, target=tgt, n_dense=d["n"],
                           dense=round(d[a] * 100, 2), dense_ci=dc,
                           n_rest=r["n"], rest=round(r[a] * 100, 2), rest_ci=ci(r[b]),
                           diff=round((d[a] - r[a]) * 100, 2), diff_ci=fc,
                           early=None if e is None else round(e * 100, 2),
                           late=None if l is None else round(l * 100, 2),
                           xmas_n=x["n"] if x else None, xmas=round(x[a] * 100, 2) if x else None,
                           xmas_ci=ci(x[b]) if x else None,
                           checks="".join("✓" if t else "✗" for t in ok), passed=all(ok))
                out["cells"].append(row)
                print(f'{label}·{c}·{tgt}: 密集期 n={row["n_dense"]} {row["dense"]:+.2f} {dc}'
                      f' ｜其余 n={row["n_rest"]} {row["rest"]:+.2f} {row["rest_ci"]}'
                      f' ｜差 {row["diff"]:+.2f} {fc} ｜前/后段 {row["early"]}/{row["late"]}'
                      f' ｜圣诞 n={row["xmas_n"]} {row["xmas"]} {row["xmas_ci"]} ｜{row["checks"]}')
    print("过线格数", sum(r["passed"] for r in out["cells"]), "/", len(out["cells"]))
    Path(__file__).with_name("dec_load.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1)
    )


if __name__ == "__main__":
    main()
