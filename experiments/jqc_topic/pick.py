# ruff: noqa: E501
"""进球彩专题（2026-12-15）· 选格脚本：给定 4 场的市场价与注数上限，出几种票并算命中率与模型期望回报。

只出纸面方案，不下注、不登记、不接生产流程。概率与大众模型口径同 `analyze.py`（M2 联合表；
大众模型取 analysis.json 里「全部对上期」的拟合 fit_all）。

两种输入：
  已开奖的历史期（复盘 / 示例）：--issue 26263（λ 从 analytics/jqc-topic-2026-12-15/joined.jsonl 读）
  在售期（纸面跟踪）：--match "主胜,平,客胜,大2.5,小2.5" 给 4 次（十进制赔率，按场序）；
                     可选 --ttg "s0,s1,…,s7" 4 次（体彩总进球八档赔率，给了就用它代替大小球）

    uv run python -I experiments/jqc_topic/pick.py --data <.nutmeg-data> --issue 26263 --notes 192 [--json out.json]

出的票：
  R1  每队按自己的边际概率挑格（不看同场相关）——「每队独立挑两格」的机械版
  R2  同注数上限下命中率最高的单张复式（按同场联合概率）
  R2E （事后定义，跟踪中）单张复式：命中率不低于 R2 的一半，在此约束下模型期望回报最高
  T1  命中率最高的 K 个单式组合（命中率上界；要打 K 注单式）
  E2  概率前 8K 里模型期望回报最高的 K 个单式（事前写定，检验段读数见报告）
「模型期望回报」＝Σ P(c)·0.64/share_hat(c) ÷ 注数，税前、不含 Jensen 修正（偏保守），不是保证。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze as A  # noqa: E402
import model as M  # noqa: E402


def lams_from_odds(text: str, ttg: str | None):
    v = [float(x) for x in text.split(",")]
    three = M.fair_list(v[:3])
    if ttg:
        bands = M.fair_list([float(x) for x in ttg.split(",")])
        return M.solve(three, 0, ttg=bands)
    over = M.fair_list(v[3:5])[0]
    return M.solve(three, 0, over25=over)


def fmt_sets(sets):
    return "；".join(f"{'/'.join(M.CELLS[c] for c in sets[2 * k])}·{'/'.join(M.CELLS[c] for c in sets[2 * k + 1])}" for k in range(4))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--issue")
    ap.add_argument("--match", action="append", default=[])
    ap.add_argument("--ttg", action="append", default=[])
    ap.add_argument("--notes", type=int, default=192)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    out_dir = a.data / "analytics" / "jqc-topic-2026-12-15"
    cal = json.loads((out_dir / "calibration.json").read_text("utf-8"))
    C = np.array(cal["pre"]["C_train"])
    an = json.loads((out_dir / "analysis.json").read_text("utf-8"))
    b, th = an["crowd"]["fit_all"]["b"], np.array(an["crowd"]["fit_all"]["theta"])
    K = a.notes
    meta, cells = {}, None
    if a.issue:
        row = next((json.loads(x) for x in open(out_dir / "joined.jsonl", encoding="utf-8") if json.loads(x)["issue"] == a.issue), None)
        if row is None:
            raise SystemExit(f"{a.issue} 不在 joined.jsonl（四场没有都对上赛前价）")
        lams = [tuple(x) for x in row["lams"]]
        cells = tuple(row["cells"])
        meta = {"src": row["src"], "count": row["count"], "amount": row["amount"], "sales": row["sales"]}
        iss = next(json.loads(x) for x in open(out_dir / "jqc_issues.jsonl", encoding="utf-8") if json.loads(x)["issue"] == a.issue)
        meta["matches"] = [f"{m['home']}-{m['away']}" for m in iss["matches"]]
    else:
        if len(a.match) != 4:
            raise SystemExit("--match 要给 4 次")
        ttgs = a.ttg if len(a.ttg) == 4 else [None] * 4
        lams = [lams_from_odds(m, t) for m, t in zip(a.match, ttgs, strict=True)]
    tables = [M.joint(lh, la, "M2", C) for lh, la in lams]
    P = M.combos(tables)
    flat = P.ravel()
    LS = A.crowd_logshare_table(tables, b, th)
    ev_all = (A.PAYOUT * P / np.exp(LS))
    shares = A.crowd_match_tables(tables, b, th)

    def rect_ev(sets):
        mask = np.zeros((4,) * 8, bool)
        mask[np.ix_(*sets)] = True
        return float((P[mask] * A.PAYOUT / np.exp(LS[mask])).sum() / A.rect_notes(sets))

    res = {"notes_cap": K, "lams": lams, "meta": meta,
           "per_match": [{"home": [round(float(x), 3) for x in t.sum(1)], "away": [round(float(x), 3) for x in t.sum(0)],
                          "joint_top3": sorted(([f"{M.CELLS[i]}·{M.CELLS[j]}", round(float(t[i, j]), 3)] for i in range(4) for j in range(4)), key=lambda x: -x[1])[:3]}
                         for t in tables],
           "tickets": {}}
    r1 = A.greedy_marginal_rectangle(tables, K)
    r2 = A.best_rectangle(tables, K)
    r2e, mu = A.ev_rectangle(tables, shares, K, 0.5 * A.rect_prob(tables, r2))
    for name, sets in (("R1", r1), ("R2", r2), ("R2E", r2e)):
        if sets is None:
            continue
        dist = A.correct_count_dist(tables, sets)
        res["tickets"][name] = {"sets": fmt_sets(sets), "notes": A.rect_notes(sets), "p_hit": round(A.rect_prob(tables, sets), 5),
                                "p_7": round(float(dist[7]), 4), "p_6": round(float(dist[6]), 4), "ev_model": round(rect_ev(sets), 3),
                                "hit": A.in_rect(cells, sets) if cells else None}
    top = np.argpartition(-flat, K)[:K]
    pool = np.argpartition(-flat, 8 * K)[:8 * K]
    e2 = pool[np.argsort(-(np.log(flat[pool]) - LS.ravel()[pool]))[:K]]
    real = int(np.ravel_multi_index(cells, (4,) * 8)) if cells else None
    for name, sel in (("T1", top), ("E2", e2)):
        combos = [np.unravel_index(int(i), (4,) * 8) for i in sel[np.argsort(-flat[sel])]]
        zeros = [sum(1 for c in cmb if c == 0) for cmb in combos]
        res["tickets"][name] = {"notes": K, "p_hit": round(float(flat[sel].sum()), 5),
                                "ev_model": round(float((flat[sel] * A.PAYOUT / np.exp(LS.ravel()[sel])).sum() / K), 3),
                                "avg_zero_cells": round(float(np.mean(zeros)), 2),
                                "first10": [" ".join(M.CELLS[c] for c in cmb) for cmb in combos[:10]],
                                "hit": (real in set(sel.tolist())) if cells else None}
    if cells:
        res["realized"] = {"cells": " ".join(M.CELLS[c] for c in cells), "P": float(flat[real]),
                           "rank": int((flat > flat[real]).sum()) + 1, "share_hat": float(math.exp(LS.ravel()[real])),
                           "share_actual": (meta["count"] / (meta["sales"] / 2)) if meta.get("count") else None,
                           "ev_model_of_realized": float(ev_all.ravel()[real])}
    txt = json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    if a.json:
        a.json.write_text(txt, "utf-8")
    print(txt)


if __name__ == "__main__":
    main()
