"""字段两读一致率表：读统一样本表，逐字段报两个读者的一致率与 kappa（2026-12-03）。

结构字段四个：分析员 × Haiku、Haiku 两次跑、Fable × 分析员、Fable × Haiku。
rubric 事实题：分析员 × 读者 B（Haiku），只有逐题一致与否，没有答案分布，所以只报一致率。
用法：uv run python experiments/s1_field_agreement.py [--table 统一样本表.jsonl.gz]
"""
from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

TABLE = Path(".nutmeg-data/models/s1-samples/s1-unified-2026-12-03.jsonl.gz")
FIELDS = ("label", "hole_rel", "priced_in", "anchor_integrity")
STAR = ("upset", "stalemate", "cagey", "shootout", "rout")


def kappa(pairs: list[tuple]) -> tuple[int, float | None, float | None]:
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(pairs)
    if not n:
        return 0, None, None
    agree = sum(a == b for a, b in pairs) / n
    cats = {x for p in pairs for x in p}
    pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n)
             for c in cats)
    return n, agree, ((agree - pe) / (1 - pe) if pe < 1 else None)


def fmt(res) -> str:
    n, agree, k = res
    return ("—" if not n else f"{agree:.0%} · κ {k:+.2f} · n={n}" if k is not None
            else f"{agree:.0%} · n={n}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", type=Path, default=TABLE)
    args = parser.parse_args()
    own = []
    with gzip.open(args.table, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["source"] == "own":
                own.append(row)
    j = lambda r, who: (r["judgments"] or {}).get(who) or {}  # noqa: E731
    print("| 字段 | 分析员 × Haiku | Haiku 两次跑 | Fable × 分析员 | Fable × Haiku |")
    print("|---|---|---|---|---|")
    out = {}
    for f in FIELDS:
        cols = [kappa([(j(r, "analyst").get(f), j(r, "haiku_probe").get(f)) for r in own]),
                kappa([(j(r, "haiku_probe").get(f), j(r, "haiku_probe_retest").get(f))
                       for r in own]),
                kappa([(j(r, "fable_probe").get(f), j(r, "analyst").get(f)) for r in own]),
                kappa([(j(r, "fable_probe").get(f), j(r, "haiku_probe").get(f)) for r in own])]
        out[f] = cols
        print(f"| {f} | " + " | ".join(fmt(c) for c in cols) + " |")
    sub = [r for r in own if j(r, "fable_probe")]
    print(f"\n同一批 {len(sub)} 场上三个读者的分布：")
    for f in FIELDS:
        print(f"  {f}: " + "｜".join(
            f"{who} {dict(Counter(str(j(r, key).get(f)) for r in sub))}"
            for who, key in (("分析员", "analyst"), ("Haiku", "haiku_probe"),
                             ("Fable", "fable_probe"))))
    print("\n五类概率（同一批场）：Fable 与 Haiku 的相关、平均绝对差")
    import numpy as np
    for t in STAR:
        a = np.array([j(r, "fable_probe")[t] for r in sub])
        b = np.array([j(r, "haiku_probe")[t] for r in sub])
        print(f"  {t:10s} 相关 {np.corrcoef(a, b)[0, 1]:+.2f}"
              f"｜平均绝对差 {np.abs(a - b).mean():.3f}"
              f"｜均值 Fable {a.mean():.2f} Haiku {b.mean():.2f}")
    print("\nrubric 事实题：分析员 × 读者 B（Haiku），逐题一致率")
    items: dict = {}
    for r in own:
        for key, val in ((j(r, "reader_b").get("kappa") or {}).get("items") or {}).items():
            if val is not None:
                items.setdefault(key, []).append(bool(val))
    print("| 题 | 一致率 | 两边都作答的场数 |\n|---|---|---|")
    for key, vals in sorted(items.items(), key=lambda kv: sum(kv[1]) / len(kv[1])):
        print(f"| {key} | {sum(vals) / len(vals):.0%} | {len(vals)} |")


if __name__ == "__main__":
    main()
