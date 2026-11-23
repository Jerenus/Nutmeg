"""实票的事前概率对不对（2026-11-23 项目升级，交付 2）。只读。

登记簿里每张足彩实购票都存了登记时的事前 P(全对)（`hit_probability`，系统口径＝市场去水）。
这里按期汇总：每期「至少中一张」的事前概率取上界 min(1, ΣP)（同期几张票高度相关，真值更低），
与实际中奖的期数比；并用 Poisson-二项分布算「中奖期数 ≥ 实际」的概率。上界口径下还显著偏高，
才说明事前 P 系统性偏低。胜负彩只数一等奖（全对）。

用法：uv run python experiments/audit/2026-11-23-ticket-calibration.py --data-dir <数据根> \
        [--from 26136]
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def tail_at_least(ps: list[float], k: int) -> float:
    """Poisson-二项：各期独立、成功概率 ps，成功数 ≥ k 的概率。"""
    dist = [1.0]
    for p in ps:
        nxt = [0.0] * (len(dist) + 1)
        for i, v in enumerate(dist):
            nxt[i] += v * (1 - p)
            nxt[i + 1] += v * p
        dist = nxt
    return sum(dist[k:])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--from", dest="start", default="26136")
    a = ap.parse_args()
    root = Path(a.data_dir)
    slips = [json.loads(x) for x in (root / "betslips.jsonl").read_text("utf-8").splitlines()
             if x.strip()]
    sb = json.loads((root / "scoreboard.json").read_text("utf-8"))["tickets"]
    for channel, zh in (("renjiu", "任九"), ("shengfucai", "胜负彩（只数全对）")):
        by_issue: dict[str, list[float]] = defaultdict(list)
        hit_issue: set[str] = set()
        n_slips = n_hits = 0
        for s in slips:
            issue = str(s.get("issue") or "")
            if s["channel"] != channel or not s.get("purchased") or issue < a.start:
                continue
            row = next((r for r in (sb.get(issue) or {}).get("slips") or []
                        if isinstance(r, dict) and r.get("id") == s["slip_id"]), None)
            if row is None or row.get("payout") is None or s.get("hit_probability") is None:
                continue
            n_slips += 1
            by_issue[issue].append(float(s["hit_probability"]))
            full = "中 1/" in str(row.get("result") or "") or "中 " in str(row.get("result") or "")
            if full and float(row["payout"]) > 0 and "中 0/" not in str(row.get("result")):
                n_hits += 1
                hit_issue.add(issue)
        upper = [min(1.0, sum(v)) for v in by_issue.values()]
        k = len(hit_issue)
        total_p = sum(sum(v) for v in by_issue.values())
        print(f"{zh}：{n_slips} 张、{len(by_issue)} 期；事前 P 之和 {total_p:.2f}，"
              f"实际中 {n_hits} 张；期口径上界 Σmin(1,ΣP)＝{sum(upper):.2f} 期，实际中奖 {k} 期；"
              f"P(中奖期数 ≥ {k}｜上界口径)＝{tail_at_least(upper, k):.4f}")
        if hit_issue:
            print("  中奖期：" + "、".join(sorted(hit_issue)))


if __name__ == "__main__":
    main()
