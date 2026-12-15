# ruff: noqa: E501
"""进球彩专题（2026-12-15）· 每队最可能那一格有多大、和第二可能的格差多少（对上的 722 期，M2 联合表的边际）。

    uv run python -I experiments/jqc_topic/marginals.py --data <.nutmeg-data>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model as M  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    a = ap.parse_args()
    d = a.data / "analytics" / "jqc-topic-2026-12-15"
    C = np.array(json.loads((d / "calibration.json").read_text("utf-8"))["pre"]["C_train"])
    top, gap = [], []
    for line in open(d / "joined.jsonl", encoding="utf-8"):
        for lh, la in json.loads(line)["lams"]:
            t = M.joint(lh, la, "M2", C)
            for m in (t.sum(1), t.sum(0)):
                s = np.sort(m)[::-1]
                top.append(s[0])
                gap.append(s[0] - s[1])
    res = {"team_slots": len(top),
           "top_cell_p25_50_75": [round(float(x), 3) for x in np.percentile(top, [25, 50, 75])],
           "top_minus_second_p25_50_75": [round(float(x), 3) for x in np.percentile(gap, [25, 50, 75])]}
    (d / "marginals.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
