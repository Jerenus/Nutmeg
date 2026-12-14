"""C 档五条件 ①② 重写（2026-12-14 Jun 拍板）的成立频率：26152–26184 每期的 C 档行，
新定义（`packet_doc.c_marks_12`）成立几场、旧 ①② 写了几个 ✓。只看成立频率，不看赛果、不调参数。

    uv run python experiments/c_conditions_12_frequency.py \
        [--data-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data] [--first 26152] [--last 26184]

只读：读 `<期>-packet.json`、`<期>-legs-base.json`、`<期>-polymarket.json`，
输出 Markdown 到标准输出。
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from nutmeg.decision.files import read_json
from nutmeg.decision.packet_doc import c_marks_12, pm_rows, row_marks


def run(data_dir: Path, first: int, last: int) -> str:
    zdir = data_dir / "zucai"
    per_issue, total = [], Counter()
    whys: dict[str, Counter] = {"1": Counter(), "2": Counter()}
    for issue in range(first, last + 1):
        packet = read_json(zdir / f"{issue}-packet.json", {}) or {}
        legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
        pms = pm_rows(zdir, str(issue))
        c = Counter()
        for row in packet.get("rows") or []:
            if row.get("tier") != "C":
                continue
            no = str(row.get("no"))
            got = c_marks_12(legs.get(no), pms.get(no))
            old = row_marks(row)
            c["rows"] += 1
            for i in ("1", "2"):
                mark, why = got[i]
                c[f"new{i}"] += mark == "✓"
                c[f"q{i}"] += mark == "?"
                if old:
                    c[f"old_n{i}"] += 1
                    c[f"old{i}"] += old.get(i) == "✓"
                whys[i][why.split("（")[0].split(" ")[0] if mark != "✓" else "成立"] += 1
            c["both"] += got["1"][0] == "✓" and got["2"][0] == "✓"
        if c["rows"]:
            per_issue.append((issue, c))
            total.update(c)
    half = (first + last) // 2
    lines = [f"# C 档 ①② 新定义成立频率（{first}–{last}）", "",
             "| 期 | C 档行 | 新① ✓ | 新② ✓ | ①② 都 ✓ | 旧① ✓/有标记 | 旧② ✓/有标记 |",
             "|---|---|---|---|---|---|---|"]
    for issue, c in per_issue:
        lines.append(f"| {issue} | {c['rows']} | {c['new1']} | {c['new2']} | {c['both']} | "
                     f"{c['old1']}/{c['old_n1']} | {c['old2']}/{c['old_n2']} |")
    lines.append(f"| **合计** | **{total['rows']}** | **{total['new1']}** | **{total['new2']}** | "
                 f"**{total['both']}** | {total['old1']}/{total['old_n1']} | "
                 f"{total['old2']}/{total['old_n2']} |")
    for name, rng in (("前半", lambda i: i <= half), ("后半", lambda i: i > half)):
        sub = Counter()
        for issue, c in per_issue:
            if rng(issue):
                sub.update(c)
        lines.append(f"\n{name}：C 档 {sub['rows']} 场，新① {sub['new1']}，新② {sub['new2']}")
    lines.append(f"\n「?」（研究或市场缺）：① {total['q1']}、② {total['q2']}")
    for i in ("1", "2"):
        lines.append(f"\n新{'①②'[int(i) - 1]} 的依据分布：" + "、".join(
            f"{k} {v}" for k, v in whys[i].most_common()))
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path,
                    default=Path("/Users/jz71/Projects/Nutmeg/.nutmeg-data"))
    ap.add_argument("--first", type=int, default=26152)
    ap.add_argument("--last", type=int, default=26184)
    args = ap.parse_args()
    print(run(args.data_dir, args.first, args.last), end="")


if __name__ == "__main__":
    main()
