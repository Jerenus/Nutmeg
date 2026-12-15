# ruff: noqa: E501
"""进球彩专题（2026-12-15）· 停售时点 vs 第一场开球（北京时间）。

football-data 的 Time 是英国当地时间（含夏令时）→ 换成北京时间；只用能认出行的场（联赛 + 日期 + 比分唯一或别名）。
首发阵容一般在开球前约 60–75 分钟公布（行业惯例，本脚本不测）。

    uv run python -I experiments/jqc_topic/timing.py --data <.nutmeg-data> [--last 300]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model as M  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--last", type=int, default=300)
    a = ap.parse_args()
    from nutmeg.data.team_aliases import load_club_team_aliases

    aliases = {k.replace(" ", ""): v for k, v in load_club_team_aliases().items()}
    out_dir = a.data / "analytics" / "jqc-topic-2026-12-15"
    J = [json.loads(x) for x in open(out_dir / "jqc_issues.jsonl", encoding="utf-8")][-a.last:]
    idx = M.fd_index(M.load_fd_rows(a.data))
    from nutmeg.decision.bj_time import BJ as bj

    lon = ZoneInfo("Europe/London")
    gaps, matched = [], 0
    for it in J:
        kicks = []
        for m in it["matches"]:
            row, _ = M.fd_find(m, idx, aliases)
            if row is None or not row["time"]:
                continue
            t = datetime.fromisoformat(f"{row['date']}T{row['time']}").replace(tzinfo=lon).astimezone(bj)
            kicks.append(t)
        if not kicks or not it["sale_end"]:
            continue
        matched += 1
        end = datetime.fromisoformat(it["sale_end"]).replace(tzinfo=bj)
        gaps.append((min(kicks) - end).total_seconds() / 3600)
    g = np.array(gaps)
    res = {"issues_considered": len(J), "issues_with_some_kickoff": matched,
           "hours_first_known_kickoff_minus_sale_end": {p: round(float(np.percentile(g, p)), 2) for p in (5, 25, 50, 75, 95)},
           "share_gap_lt_1h": round(float((g < 1).mean()), 3), "share_gap_negative": round(float((g < 0).mean()), 3)}
    (out_dir / "timing.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
