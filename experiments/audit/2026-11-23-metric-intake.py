"""指标进样速度（2026-11-23 项目升级，交付 2）。只读，不写任何文件。

读 experiments/rsi-samples.json（前瞻样本账）与 experiments/registry/<id>.json（登记原件），
对每个仍在积累样本的实验报：池内成员数、近 28 天每周入样、登记的 n_min、到期日，
以及按近 28 天速度外推「到 n_min 还要几周」。判决用的 n 以 `nutmeg rsi status` 为准
（有的实验 n 只数目标组，例如 F18 只数持证的一组）；--status-n 可把 status 的 n 传进来按比例外推。

用法：uv run python experiments/audit/2026-11-23-metric-intake.py [--asof 2026-11-23] \
        [--status-n F18=7 F14b=98]
"""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIVE = ("F14b", "F18", "F20", "F21", "S2", "K2", "F9", "F10", "F19")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--asof", default="2026-11-23")
    ap.add_argument("--status-n", nargs="*", default=[])
    a = ap.parse_args()
    asof = date.fromisoformat(a.asof)
    status_n = dict((k, int(v)) for k, v in (s.split("=") for s in a.status_n))
    ledger = json.loads((ROOT / "experiments" / "rsi-samples.json").read_text("utf-8"))
    samples = ledger["experiments"]
    print("| 实验 | 窗口起 | 到期 | n_min | 池内成员 | status 的 n | 近 28 天入池/周 "
          "| 目标组占比 | 到 n_min 还要 | 到期前能否到 |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for exp in LIVE:
        doc = json.loads((ROOT / "experiments" / "registry" / f"{exp}.json").read_text("utf-8"))
        w = doc.get("window", {})
        start = date.fromisoformat(w["date_from"])
        end = date.fromisoformat(w["date_to"]) if w.get("date_to") else start + timedelta(days=182)
        n_min = doc["falsifier"]["n_min"]
        members = (samples.get(exp) or {}).get("members") or {}
        days = [date.fromisoformat(m["admitted_at"][:10]) for m in members.values()]
        recent = sum(1 for d in days if asof - timedelta(days=28) < d <= asof)
        per_week = recent / 4
        n_now = status_n.get(exp, len(members))
        share = n_now / len(members) if members else 0.0
        eff = per_week * share if exp in status_n else per_week
        need = max(0, n_min - n_now)
        weeks = need / eff if eff else float("inf")
        eta = asof + timedelta(weeks=weeks) if eff else None
        ok = "已到" if need == 0 else ("能" if eta and eta <= end else "不能")
        if asof < start:
            print(f"| {exp} | {start} | {end} | {n_min} | 0 | 0 | — | — | 窗口 {start} 才开 | — |")
            continue
        end_text = f"{end}{'' if w.get('date_to') else '（无 date_to，按 182 天）'}"
        left = "—" if need == 0 else (f"{weeks:.0f} 周（约 {eta}）" if eta else "无入样")
        print(f"| {exp} | {start} | {end_text} | {n_min} | {len(members)} | {n_now} "
              f"| {per_week:.1f} | {share:.0%} | {left} | {ok} |")


if __name__ == "__main__":
    main()
