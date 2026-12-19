# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""两条前瞻实验的口径核对与第一次读数门槛（2026-12-19，只读）。

用法：
    uv run python experiments/hole_catch_threshold.py --data-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data \
        [--from 26152 --to 26185] [--sims 20000 --seed 7] [--out <md>]

1. 口径核对：用期计数账的同一个函数 `hole_catch.tallies`（`start=None`，不进账）把 26152–26185 重算一遍，
   与回测报告（.nutmeg-data/reports/2026-12-19-final-review-backtest.md）逐数比对；对不上退出码 1。
2. 门槛：每条的主要读数是「主组开出 − 市场预期」，95% 区间按正态近似、方差＝各场 p(1−p) 之和。
   - 解析式：n＝(z_{1−α/2}＋z_{功效})² · v̄ / δ²，v̄＝回测主组各场 p(1−p) 的均值，δ＝回测主组每场多开（样本内）。
   - 模拟核对：从回测主组的 p 里有放回抽 n 场，开出 ~ 伯努利(p＋δ)，按读数规则判区间下界 > 0 的比例；
     同时给 δ/2（样本内效应多半偏大）与 δ＝0（假阳性）两种情形，和该 n 下区间的半宽。
   - 建议门槛＝解析式 n 向上取到 10 的倍数；再按回测期的每期场数与每周期数折成大约多少期、哪一周。
   δ 是样本内、事后挑出来的效应，按它定的门槛对「真实效应只有一半」功效只有三成左右，照实写。
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from nutmeg.decision import hole_catch
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

REPORT = {  # 回测报告表 0 / 表 3 的数（26152–26185，474 场）
    "hole_fav.out": (104, 166, 89.5),
    "hole_fav.in": (163, 300, 162.1),
    "catch_draw.no": (47, 79, 40.2),
    "catch_draw.yes": (61, 125, None),
}
REPORT_GAP_A = 8          # 表 3「洞不在热门」不明 8 场
Z975, Z80 = 1.959964, 0.841621
Z95 = 1.644854


def load(data_dir: Path, start: int, end: int):
    zdir = data_dir / "zucai"
    draws = read_json(zdir / "official-results.json", {}) or {}
    issues, recs, units, deadlines = [], {}, {"hole_fav": [], "catch_draw": []}, []
    for i in range(start, end + 1):
        issue = str(i)
        packet = read_json(zdir / f"{issue}-packet.json", None)
        results = str(draws.get(issue) or "").split()
        if not isinstance(packet, dict) or len(results) != 14:
            continue
        legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
        issues.append(issue)
        if d := parse_bj((read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline")):
            deadlines.append(d)
        for r in hole_catch.tallies(issue, packet, legs, results, source="threshold", start=None):
            s = recs.setdefault(r["counter"], [0, 0, 0.0])
            s[0] += r["hits"]
            s[1] += r["total"]
            s[2] += r.get("expected") or 0.0
        for m in hole_catch.cells(packet, legs, results):
            if not m["fav"]:
                continue
            if m["hole"] == "不在热门":
                units["hole_fav"].append((hole_catch.fav_expect(m["p"], m["fav"]), m["opened"] == m["fav"]))
            if m["catch"] == "不能" and m["opened"] != m["fav"]:
                units["catch_draw"].append((hole_catch.draw_share_expect(m["p"], m["fav"]), m["opened"] == "1"))
    return issues, recs, units, deadlines


def check(recs: dict) -> list[str]:
    bad = []
    for key, (hits, total, exp) in REPORT.items():
        h, t, e = recs.get(key, [None, None, None])
        if (h, t) != (hits, total) or (exp is not None and round(e, 1) != exp):
            bad.append(f"{key}：重算 {h}/{t}（预期 {e:.1f}），报告 {hits}/{total}（预期 {exp}）")
    if recs.get("hole_fav.gap", [None])[0] != REPORT_GAP_A:
        bad.append(f"hole_fav.gap：重算 {recs.get('hole_fav.gap')}，报告缺 {REPORT_GAP_A}")
    return bad


def simulate(ps: list[float], n: int, delta: float, sims: int, rng: random.Random) -> tuple[float, float]:
    """→ (区间下界 > 0 的比例, 区间半宽均值·每 100 场)。读数规则同登记：excess＝Σ开出 − Σp，
    95% 区间 excess ± 1.96·√Σp(1−p)。"""
    hits, half = 0, 0.0
    for _ in range(sims):
        draw = [rng.choice(ps) for _ in range(n)]
        obs = sum(rng.random() < min(p + delta, 0.999) for p in draw)
        exp = sum(draw)
        sd = math.sqrt(sum(p * (1 - p) for p in draw))
        hits += (obs - exp) - Z975 * sd > 0
        half += Z975 * sd / n * 100
    return hits / sims, half / sims


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--from", dest="start", type=int, default=26152)
    ap.add_argument("--to", dest="end", type=int, default=26185)
    ap.add_argument("--sims", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    issues, recs, units, deadlines = load(a.data_dir, a.start, a.end)
    lines = [f"# 两条前瞻实验：口径核对与门槛（{issues[0]}–{issues[-1]}，{len(issues)} 期）", "",
             "## 1 口径核对（期计数账同一个函数重算）", "",
             "| 计数项 | 开出 / 场 | 市场预期 |", "|---|---|---|"]
    for key in ("hole_fav.out", "hole_fav.in", "hole_fav.gap", "catch_draw.no", "catch_draw.yes", "catch_draw.gap"):
        h, t, e = recs.get(key, [0, 0, 0.0])
        lines.append(f"| {key} | {h}/{t} | {'—' if key.endswith('gap') else f'{e:.1f}'} |")
    bad = check(recs)
    lines += ["", "与回测报告：" + ("全部对上。" if not bad else "对不上——" + "；".join(bad)), ""]
    weeks = ((max(deadlines) - min(deadlines)).days / 7) if len(deadlines) > 1 else None
    per_week = (len(deadlines) - 1) / weeks if weeks else None
    rng = random.Random(a.seed)
    lines += ["## 2 第一次读数门槛", "",
              f"回测期每周约 {per_week:.2f} 期（{len(deadlines)} 期停售时刻跨 {weeks:.1f} 周）。" if per_week else "",
              "",
              "| 实验 | 主组单位 | 每期约几场 | v̄＝均 p(1−p) | δ 样本内每场多开 | 解析 n（双侧 95%、功效 80%） | 解析 n（单侧 95%、功效 80%） | 建议门槛 | 约几期 / 几周 | 模拟：δ 下功效 | δ/2 下功效 | δ＝0 假阳性 | 区间半宽（每 100 场） |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    rec = {}
    for exp, label in (("hole_fav", "洞不在热门的场"), ("catch_draw", "抓不住组热门没赢的场")):
        u = units[exp]
        ps = [p for p, _ in u]
        n0 = len(u)
        delta = (sum(o for _, o in u) - sum(ps)) / n0
        vbar = sum(p * (1 - p) for p in ps) / n0
        n2 = math.ceil((Z975 + Z80) ** 2 * vbar / delta ** 2)
        n1 = math.ceil((Z95 + Z80) ** 2 * vbar / delta ** 2)
        gate = math.ceil(n2 / 10) * 10
        per_issue = n0 / len(issues)
        n_issues = math.ceil(gate / per_issue)
        wk = n_issues / per_week if per_week else None
        pw, half = simulate(ps, gate, delta, a.sims, rng)
        pw2, _ = simulate(ps, gate, delta / 2, a.sims, rng)
        fp, _ = simulate(ps, gate, 0.0, a.sims, rng)
        rec[exp] = gate
        lines.append(f"| {exp} | {label} | {per_issue:.2f} | {vbar:.3f} | {delta * 100:+.1f}/100 | {n2} | {n1} | **{gate}** "
                     f"| ~{n_issues} 期 / ~{wk:.0f} 周 | {pw:.0%} | {pw2:.0%} | {fp:.1%} | ±{half:.1f} |")
    start = date(2026, 12, 20)
    lines += ["", "建议值：" + "；".join(
        f"{k} 门槛 {n} 场（按回测期速度约在 {(start + timedelta(weeks=n / (len(units[k]) / len(issues)) / per_week)).isoformat()} 前后到）"
        for k, n in rec.items()) + "。",
              "说明：δ 取自同一批样本、而且是从多把尺子里挑出来的，真实效应多半更小；δ/2 一列就是这种情形的功效。",
              "单侧检验能省约两成场数，但登记的判读是双侧 95% 区间，门槛按双侧算。"]
    text = "\n".join(lines) + "\n"
    if a.out:
        a.out.write_text(text, encoding="utf-8")
    print(text)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
