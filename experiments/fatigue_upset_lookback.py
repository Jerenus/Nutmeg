# ruff: noqa: E501  —— 表头与表行是长字符串，拆行只会更难读
"""翻车两步（先疲劳、再看对手能不能抓）样本内回看（2026-12-15，只读，不改数据、不进账）。

规则在 `nutmeg/decision/fatigue_upset.py`（事前写定，没看赛果调过线）。这里把它套到 26152–26184
有包的期上：热门＝legs-base fair 比例去水后的最大面（平最大不算），原始档 `tier_of`；只数 ≥57% 的
热门（A/B/b，与 F20 / 否决项同一个圈）和全部有热门的场两组。每组给场数、热门开出、同组市场 P 之和、
差与正态近似 95% 区间。样本内、多组比较不校正，只当分布看。

    uv run python experiments/fatigue_upset_lookback.py \
        --data /Users/jz71/Projects/Nutmeg/.nutmeg-data [--first 26152] [--last 26184] [--json <rows.json>]
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

from nutmeg.decision import fatigue_upset as fu
from nutmeg.decision import packet_page
from nutmeg.decision.files import read_json
from nutmeg.decision.packet_merged import fav_face, price_of, raw_tier

VOID = "*"


def rows_of(data: Path, first: int, last: int) -> list[dict]:
    results = read_json(data / "zucai" / "official-results.json", {}) or {}
    out = []
    for issue in range(first, last + 1):
        res = str(results.get(str(issue)) or "").split()
        if len(res) != 14 or not (data / "zucai" / f"{issue}-packet.json").exists():
            continue
        view = packet_page.load(data, str(issue))
        for r in view["packet"]["rows"]:
            no = r["no"]
            leg = (view.get("legs") or {}).get(no)
            p = price_of(leg, None)
            fav = fav_face(p)
            opened = res[int(no) - 1]
            if fav is None or opened == VOID:
                continue
            got = fu.two_step(r, leg, load_row=view["load_rows"].get(no),
                              research=fu.research_of(view, no), fav=fav)
            out.append({"issue": str(issue), "no": no, "tier": raw_tier(p), "fav": fav,
                        "p_fav": max(p) / 100, "fav_open": opened == fav, "state": got["state"],
                        "fatigue": got["fav"]["level"], "exploit": got["exploit"]["level"],
                        "dog_fatigue": got["dog"]["level"], "signals": got["fav"]["signals"],
                        "yes": got.get("yes"), "fatigue_range": [got["fav"]["lo"], got["fav"]["hi"]],
                        "fatigue_missing": got["fav"]["missing"],
                        "exploit_levels": got["exploit"].get("levels"),
                        "exploit_missing": got["exploit"].get("missing"),
                        "has_research": fu.research_of(view, no) is not None})
    return out


def line(name: str, rows: list[dict]) -> str:
    n = len(rows)
    if not n:
        return f"| {name} | 0 | — | — | — |"
    k = sum(r["fav_open"] for r in rows)
    e = sum(r["p_fav"] for r in rows)
    sd = math.sqrt(sum(r["p_fav"] * (1 - r["p_fav"]) for r in rows))
    d = (k - e) / n
    half = 1.96 * sd / n
    small = "（样本少）" if n < 10 else ""
    return (f"| {name} | {n}{small} | {k}（{k / n:.0%}） | {e:.1f}（{e / n:.0%}） | "
            f"{d * 100:+.1f}pp [{(d - half) * 100:+.1f}, {(d + half) * 100:+.1f}] |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/Users/jz71/Projects/Nutmeg/.nutmeg-data")
    ap.add_argument("--first", type=int, default=26152)
    ap.add_argument("--last", type=int, default=26184)
    ap.add_argument("--json")
    args = ap.parse_args()
    rows = rows_of(Path(args.data), args.first, args.last)
    issues = sorted({r["issue"] for r in rows})
    print(f"样本：{len(issues)} 期（{issues[0]}–{issues[-1]}），有热门且有赛果的场 {len(rows)}；"
          f"其中能找到研究原件的 {sum(r['has_research'] for r in rows)} 场。\n")
    for label, pool in (("≥57% 热门（A/B/b 原始档）", [r for r in rows if r["tier"] in ("A", "B", "b")]),
                        ("全部有热门的场", rows)):
        print(f"### {label}\n")
        print("| 组 | 场 | 热门开出 | 市场预期 | 差 [95%] |")
        print("|---|---|---|---|---|")
        by = defaultdict(list)
        for r in pool:
            by[r["state"]].append(r)
        for st, name in (("yes", "两步成立（热门疲劳高 × 对手能抓 ≥中）"), ("partial", "只成立一步（不加分）"),
                         ("no", "热门不疲劳"), (fu.UNKNOWN, "判不了")):
            print(line(name, by[st]))
        def cell(a, b, pool=pool):
            return [r for r in pool if r["fatigue"] in a and r["exploit"] in b]
        print(line("　其中 高×高", cell(("高",), ("高",))))
        print(line("　其中 高×中", cell(("高",), ("中",))))
        print(line("只成立一步：高×无（对手抓不住）", cell(("高",), ("无",))))
        print(line("只成立一步：中×≥中（疲劳不到高）", cell(("中",), ("中", "高"))))
        print(line("热门疲劳 ≥中（不看对手）", [r for r in pool if r["fatigue"] in ("中", "高")]))
        print(line("热门疲劳 高（不看对手）", [r for r in pool if r["fatigue"] == "高"]))
        print(line("全组", pool))
        print()
        dist = defaultdict(int)
        for r in pool:
            dist[(r["fatigue"], r["exploit"])] += 1
        print("热门疲劳 × 对手能抓 场数：", "；".join(f"{a}×{b} {n}" for (a, b), n in sorted(dist.items())), "\n")
    sig = defaultdict(int)
    for r in rows:
        for s in r["signals"]:
            sig[s.split(" ")[0]] += 1
    print("热门疲劳信号出现次数：", "；".join(f"{k} {v}" for k, v in sorted(sig.items(), key=lambda x: -x[1])))
    yes = [r for r in rows if r["state"] == "yes" and r["tier"] in ("A", "B", "b")]
    print("\n两步成立的 ≥57% 热门逐场：")
    for r in yes:
        print(f"- {r['issue']} 场{r['no']} {r['tier']} 热门 {r['fav']} {r['p_fav']:.0%} → "
              f"{'开' if r['fav_open'] else '没开'}；疲劳 {r['fatigue']}（{'、'.join(r['signals'])}）× 能抓 {r['exploit']}")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
