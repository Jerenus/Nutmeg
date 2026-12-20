# ruff: noqa: E501
"""前瞻实验 F25（终审对反方 / 第二读写了不同面的格）：口径核对与第一次读数门槛。

没有历史回测可取效应量（26187 以前没有终审），门槛按「想分辨的最小差别」δ（每 100 格多活几格，已扣市场差）算：
n＝(z.975＋z.80)²·v̄/δ²，v̄＝实际异议格读数 X（异议面活 − 终审面活）的方差均值（按市场价算，26187、26188 两期）。
再用同一批格重抽做模拟：δ 下的功效、δ/2 下的功效、δ＝0 的假阳性。

一、口径核对：26187 用 `dissent.cells` 重算，必须与复盘报回「各环节记分」逐格对上（反方 8 格：异议对 4、
终审对 1、都对 3；第二读 3 格：各 1）。

用法：uv run python experiments/dissent_threshold.py --data-dir <数据根> [--sims 4000] [--seed 7] [--out 报告.md]
"""
from __future__ import annotations

import argparse
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

from nutmeg.decision import dissent
from nutmeg.decision.bj_time import parse_bj

Z = 1.959964 + 0.841621
DELTAS = (20, 15, 10)
EXPECT_26187 = {"adv": (8, 4, 1, 3, 0), "r2": (3, 1, 1, 1, 0)}       # 格、异议对、终审对、都对、都错


def _read(path: Path):
    return json.loads(path.read_text("utf-8")) if path.exists() else None


def load(zdir: Path, issue: str) -> dict:
    packet = _read(zdir / f"{issue}-packet.json") or {}
    legs = (_read(zdir / f"{issue}-legs-base.json") or {}).get("legs") or {}
    results = ((_read(zdir / "official-results.json") or {}).get(issue) or "").split()
    deadline = (_read(zdir / f"{issue}-issue.json") or {}).get("sale_deadline")
    return {"packet": packet, "legs": legs, "results": results if len(results) == 14 else ["?"] * 14,
            "deadline": deadline, "known": len(results) == 14}


def tally(ms: list[dict]) -> tuple[int, int, int, int, int]:
    xs = [(m["opened"] in m["b"], m["opened"] in m["a"]) for m in ms]
    return (len(ms), sum(b and not a for b, a in xs), sum(a and not b for b, a in xs),
            sum(a and b for b, a in xs), sum(not a and not b for b, a in xs))


def weekly_rate(zdir: Path, first: int, last: int) -> float:
    stamps = sorted(t for i in range(first, last + 1)
                    if (t := parse_bj((_read(zdir / f"{i}-issue.json") or {}).get("sale_deadline"))))
    span = (stamps[-1] - stamps[0]).total_seconds() / 86400 / 7
    return (len(stamps) - 1) / span


def gate(v: float, delta_pp: float) -> int:
    d = delta_pp / 100
    return int(math.ceil(Z * Z * v / d / d / 10) * 10)


def shifted(q1: float, q2: float, d: float) -> tuple[float, float]:
    """把效应 d 加到这一格上：两边都有独活的面时各分一半；只有一边能独活（一组面包含另一组）就全给那一边。
    概率截在 [0, 1]，截掉的部分不补（所以实际效应略小于 d，表里另列）。"""
    if q1 > 0 and q2 > 0:
        a, b = q1 + d / 2, q2 - d / 2
    elif q2 > 0:
        a, b = q1, q2 - d
    else:
        a, b = q1 + d, q2
    a, b = min(1.0, max(0.0, a)), min(1.0, max(0.0, b))
    return (a, min(b, 1.0 - a))


def realized(pool: list[dict], d: float) -> float:
    """按池子里的格平均，实际加上的效应（每格，扣截断）。"""
    tot = 0.0
    for m in pool:
        q1, q2 = m["pb"] - m["ps"], m["pa"] - m["ps"]
        a, b = shifted(q1, q2, d)
        tot += (a - b) - (q1 - q2)
    return tot / len(pool)


def simulate(pool: list[dict], n: int, delta_pp: float, sims: int, rng: random.Random) -> tuple[float, float]:
    """→ (下界 ≥0 的比例, 任一侧越过 0 的比例)。每格按市场价的 q1、q2 加效应 δ（一半加到异议面独活、一半从终审面独活扣）。"""
    d = delta_pp / 100
    up = either = 0
    for _ in range(sims):
        s = var = 0.0
        for _ in range(n):
            m = rng.choice(pool)
            q1, q2 = m["pb"] - m["ps"], m["pa"] - m["ps"]
            p1, p2 = shifted(q1, q2, d)
            u = rng.random()
            x = 1 if u < p1 else (-1 if u < p1 + p2 else 0)
            s += x - (q1 - q2)
            var += q1 + q2 - (q1 - q2) ** 2
        half = 1.959964 * math.sqrt(var)
        up += s - half >= 0
        either += (s - half >= 0) or (s + half < 0)
    return up / sims, either / sims


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--sims", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    zdir = args.data_dir / "zucai"
    lines = ["# 前瞻实验 F25：口径核对与门槛", ""]

    issues = {i: load(zdir, i) for i in ("26187", "26188")}
    got = {i: dissent.cells(d["packet"], d["legs"], d["results"], d["deadline"]) for i, d in issues.items()}

    lines += ["## 1 口径核对（26187，结果已知，与复盘报回「各环节记分」比）", "",
              "| 来源 | 格 | 异议面活、终审面没活 | 终审面活、异议面没活 | 两边都活 | 两边都没活 | 复盘 |", "|---|---|---|---|---|---|---|"]
    ok = True
    for src, name in dissent.SOURCES.items():
        t = tally(got["26187"]["by_source"][src])
        same = t == EXPECT_26187[src]
        ok &= same
        lines.append(f"| {name} | {t[0]} | {t[1]} | {t[2]} | {t[3]} | {t[4]} | {'对上' if same else '对不上 ' + str(EXPECT_26187[src])} |")
    lines += ["", f"结论：{'全部对上。' if ok else '有对不上的，先查口径。'}", ""]

    lines += ["## 2 每期进几格（两期实际旁车）", "",
              "| 期 | 停售前落盘 | 主组（合并去重） | 反方 | 第二读 | 被采（反方 / 第二读） | 缺（条目） |", "|---|---|---|---|---|---|---|"]
    for i, d in issues.items():
        g = got[i]
        late = dissent.late(d["packet"], d["deadline"])
        taken = "/".join(str(sum(m["taken"] for m in g["by_source"][s])) for s in dissent.SOURCES)
        lines.append(f"| {i} | {'否：' + late if late else '是'} | {len(g['pooled'])} | {len(g['by_source']['adv'])} | "
                     f"{len(g['by_source']['r2'])} | {taken} | {len(g['gap'])} |")
    pool = [m for g in got.values() for m in g["pooled"]]
    per_issue = len(pool) / len(got)
    v = sum(dissent.var_of(m) for m in pool) / len(pool)
    wk = weekly_rate(zdir, 26152, 26188)
    lines += ["", f"每期约 {per_issue:.1f} 个主组格（两期平均；26187 有 3 条第二读没落两种面，按 26188 一期是 {len(got['26188']['pooled'])}）。"
              f"每格读数方差均值 v̄＝{v:.3f}（按市场价）。足彩每周约 {wk:.2f} 期（26152–26188 停售时刻）。", ""]

    rng = random.Random(args.seed)
    lines += ["## 3 门槛（双侧 95% 区间、功效 80%）", "",
              "| 想分辨的最小差别 δ（每 100 格，已扣市场差） | 解析 n | 约几期 / 几周 | 按 26188 起每周 {:.1f} 期，约在 | 模拟：δ 下功效（实际加上的 δ） | δ/2 下功效 | δ＝0 假阳性 | 满门槛时区间半宽（每 100 格） |".format(wk),
              "|---|---|---|---|---|---|---|---|"]
    start = date(2026, 12, 21)
    for delta in DELTAS:
        n = gate(v, delta)
        k = n / per_issue
        when = start + timedelta(days=round(k / wk * 7))
        pw, _ = simulate(pool, n, delta, args.sims, rng)
        ph, _ = simulate(pool, n, delta / 2, args.sims, rng)
        _, fp = simulate(pool, n, 0, args.sims, rng)
        half = 1.959964 * math.sqrt(v * n) / n * 100
        lines.append(f"| {delta} | **{n}** | ~{math.ceil(k)} 期 / ~{k / wk:.0f} 周 | {when.isoformat()} | {pw:.0%}（{realized(pool, delta / 100) * 100:.1f}） | {ph:.0%} | {fp:.1%} | ±{half:.1f} |")
    lines += ["", "说明：δ 不是从数据里估的（没有可用的历史），只是「想分辨多大的差别」。26187 一期反方 8 格里多活 3 格（4 − 1），"
              "不扣市场差约每 100 格 +37，样本只有一期，不能当效应量用。异议格在同一期里共享赛果（同一场可能同时有反方与第二读），"
              "合并时同一场同一对面已去重，区间仍按格独立算。", ""]
    text = "\n".join(lines)
    if args.out:
        args.out.write_text(text + "\n", "utf-8")
    print(text)


if __name__ == "__main__":
    main()
