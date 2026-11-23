"""期计数账读数（2026-11-23 项目升级，交付 2）。只读。

RULEBOOK 的读法是「每格满 10 期才读，区间含 0 不升实验」。这里把每个计数项的累计、
计入的期数与 Wilson 95% 区间打出来，并标出已到 10 期的；另给三组成对比较的 Fisher 精确检验
（并排形两两、许可底部格对其余格）。比较都是登记前的回看读数，不是确认。

用法：uv run python experiments/audit/2026-11-23-tally-readout.py \
        [--ledger experiments/issue-tallies.jsonl]
"""
from __future__ import annotations

import argparse
from math import comb, sqrt
from pathlib import Path

from nutmeg.decision import issue_tallies as it

READ_AT = 10


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def fisher(a: int, b: int, c: int, d: int) -> float:
    """2×2 表 [[a,b],[c,d]] 的双侧 Fisher 精确 p。"""
    n, r1, c1 = a + b + c + d, a + b, a + c

    def prob(x: int) -> float:
        return comb(r1, x) * comb(n - r1, c1 - x) / comb(n, c1)

    base = prob(a)
    lo, hi = max(0, c1 - (n - r1)), min(r1, c1)
    return min(1.0, sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= base + 1e-12))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default=str(it.LEDGER))
    rows = it.load(Path(ap.parse_args().ledger))
    summ = it.summary(rows)
    print("| 计数项 | 累计 | 比例与 Wilson 95% | 逐期行的期数 | 含迁移基线 | 到 10 期 |")
    print("|---|---|---|---|---|---|")
    for key, s in summ.items():
        if not s["total"]:
            continue
        lo, hi = wilson(s["hits"], s["total"])
        base = any(r["issue"] == it.BASELINE and r["hits"] is not None for r in s["rows"])
        by_issue = key.startswith("shape.")          # 并排形每期一格，total 就是期数
        ready = "是" if s["issues"] >= READ_AT or (by_issue and s["total"] >= READ_AT) else "否"
        print(f"| {key} | {s['hits']}/{s['total']} | {s['hits'] / s['total']:.0%} "
              f"[{lo:.0%}, {hi:.0%}] | {s['issues']} | {'是' if base else '否'} | {ready} |")

    def pair(name: str, x: str, y: str) -> None:
        a, b = summ[x], summ[y]
        p = fisher(a["hits"], a["total"] - a["hits"], b["hits"], b["total"] - b["hits"])
        print(f"- {name}：{x} {a['hits']}/{a['total']} 对 {y} {b['hits']}/{b['total']}，"
              f"Fisher 双侧 p={p:.3f}")

    print("\n成对比较（回看读数）：")
    pair("初稿 对 主形", "shape.d0", "shape.main")
    pair("初稿 对 丢光 C 档形", "shape.d0", "shape.drop_c")
    pair("丢光 C 档形 对 主形", "shape.drop_c", "shape.main")
    pair("许可底部格 对 其余格", "licence.bottom", "licence.rest")
    pair("许可 4/6 格 对 2/6 格", "licence.k4", "licence.k2")
    pair("许可 5/6 格 对 3/6 格", "licence.k5", "licence.k3")


if __name__ == "__main__":
    main()
