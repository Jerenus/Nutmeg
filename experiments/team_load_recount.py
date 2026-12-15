# ruff: noqa: E501  —— 表行是长字符串，拆行只会更难读
"""损耗台账修计数后的重算与翻车两步「缺」回看（2026-12-15，Jun「修台账计数」；只读历史，写新路径）。

1. 用现在的 `team_load.build_index`（±1 天归一场、对手接名、球队 id 分同名队）把 26152–26184 每期 14 场
   的台账重算一遍，写到 `--out`（默认 `<data>/reports/2026-12-15-team-load-recount/<期>-team-load.json`）。
   历史台账 `zucai/<期>-team-load.json` 不动——那是开球前冻结的前瞻样本。重算用的是**今天手上的全部数据**
   （日程按日累计、板面、期次），比当时冻结的多，只用来看计数修好以后「缺」降多少。
2. 翻车两步按 `experiments/fatigue_upset_lookback.py` 同一圈（热门 ≥57%，A/B/b 原始档）读三遍：
   旧台账 / 重算台账 / 重算台账 + 假设研究把热门方「上一场、轮换窗口」答了（每种答法都试，状态都定了才算
   「补研究就能定」）。

    uv run python experiments/team_load_recount.py --data /Users/jz71/Projects/Nutmeg/.nutmeg-data
"""
from __future__ import annotations

import argparse
import copy
import json
from collections import Counter
from pathlib import Path

from nutmeg.decision import fatigue_upset as fu
from nutmeg.decision import packet_page
from nutmeg.decision import team_load as tl
from nutmeg.decision.files import read_json
from nutmeg.decision.packet_merged import fav_face, price_of, raw_tier

VOID = "*"
NOW = "2026-12-15T23:00:00+08:00"
RESEARCH_ITEMS = ("研究上一场", "研究轮换（F_rotation）", "许可 q5 轮换窗口")


def recount(data: Path, out: Path, issues: list[str]) -> dict[str, dict]:
    index = tl.build_index(data)
    out.mkdir(parents=True, exist_ok=True)
    got = {}
    for issue in issues:
        rows = tl.zucai_ledger_rows(data, issue, now=NOW, index=index)
        got[issue] = rows
        doc = {"issue": issue, "recount_of": f"zucai/{issue}-team-load.json", "generated_at": NOW,
               "note": "2026-12-15 修计数后用当日全部数据重算，只供回看；前瞻样本仍以原台账为准",
               "coverage": tl.COVERAGE, "rows": rows}
        (out / f"{issue}-team-load.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
    return got


def _answered(research: dict | None, side: str, window: str, kind: str) -> dict:
    doc = copy.deepcopy(research) if isinstance(research, dict) else {}
    sch = doc.get("schedule") if isinstance(doc.get("schedule"), dict) else {}
    sch = dict(sch)
    sch[f"{side}_prev"] = {"date": "not_found", "competition": kind, "kind": kind, "rest_days": "not_found"}
    sch[f"{side}_rotation"] = {"window": window, "basis": "假设"}
    doc["schedule"] = sch
    return doc


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/Users/jz71/Projects/Nutmeg/.nutmeg-data")
    ap.add_argument("--first", type=int, default=26152)
    ap.add_argument("--last", type=int, default=26184)
    ap.add_argument("--out")
    args = ap.parse_args()
    data = Path(args.data)
    out = Path(args.out) if args.out else data / "reports" / "2026-12-15-team-load-recount"
    results = read_json(data / "zucai" / "official-results.json", {}) or {}
    issues = [str(i) for i in range(args.first, args.last + 1)
              if len(str(results.get(str(i)) or "").split()) == 14 and (data / "zucai" / f"{i}-packet.json").exists()]
    new_rows = recount(data, out, issues)
    tally = {k: Counter() for k in ("old", "new", "research")}
    causes = {k: Counter() for k in ("old", "new")}
    remain = Counter()
    dup = Counter()
    for issue in issues:
        res = str(results.get(issue)).split()
        view = packet_page.load(data, issue)
        for r in view["packet"]["rows"]:
            no = r["no"]
            leg = (view.get("legs") or {}).get(no)
            p = price_of(leg, None)
            fav = fav_face(p)
            if fav is None or res[int(no) - 1] == VOID or raw_tier(p) not in ("A", "B", "b"):
                continue
            research = fu.research_of(view, no)
            for label, load in (("old", (view.get("load_rows") or {}).get(no)), ("new", new_rows[issue].get(no))):
                got = fu.two_step(r, leg, load_row=load, research=research, fav=fav)
                tally[label][got["state"]] += 1
                if got["state"] == fu.UNKNOWN:
                    for m in got["fav"]["missing"] + got["exploit"].get("missing", []):
                        causes[label][m.split("（记到")[0]] += 1
                for side in ("home", "away"):
                    n14 = ((load or {}).get(f"{side}_load") or {}).get("matches_14d")
                    dup[(label, "14 天 >5")] += isinstance(n14, int) and n14 > fu.DENSE_MAX
                    rest = ((load or {}).get(f"{side}_load") or {}).get("rest_days")
                    dup[(label, "休息缺或 >30")] += (rest is None or rest > tl.GAP_SUSPECT_DAYS) and not tl.is_national((load or {}).get(f"{side}_key"))
            load = new_rows[issue].get(no)
            base = fu.two_step(r, leg, load_row=load, research=research, fav=fav)
            if base["state"] != fu.UNKNOWN:
                tally["research"][base["state"]] += 1
                continue
            fav_side = fu._SIDES[fav][0]
            states = {fu.two_step(r, leg, load_row=load, research=_answered(research, fav_side, w, k), fav=fav)["state"]
                      for w in ("yes", "no") for k in ("league", "cup")}
            if fu.UNKNOWN in states:
                tally["research"][fu.UNKNOWN] += 1
                left = [m for m in base["fav"]["missing"] if m not in RESEARCH_ITEMS] + base["exploit"].get("missing", [])
                for m in left:
                    remain[m.split("（记到")[0]] += 1
            else:
                tally["research"]["补研究两项就能定"] += 1
    n = sum(tally["old"].values())
    print(f"≥57% 热门 {n} 场（{issues[0]}–{issues[-1]}，{len(issues)} 期）；重算台账写到 {out}\n")
    print("| 读法 | 两步成立 | 只成立一步 | 热门不疲劳 | 缺 |")
    print("|---|---|---|---|---|")
    for label, name in (("old", "旧台账（今天的读法，含国家队长歇不算缺）"), ("new", "重算台账")):
        t = tally[label]
        print(f"| {name} | {t['yes']} | {t['partial']} | {t['no']} | {t[fu.UNKNOWN]} |")
    t = tally["research"]
    print(f"\n重算台账后仍缺的 {tally['new'][fu.UNKNOWN]} 场：补研究「上一场、轮换窗口」就能定的 {t['补研究两项就能定']} 场，"
          f"补了也定不了的 {t[fu.UNKNOWN]} 场。")
    print("\n台账两道闸（每场两队）：", "；".join(f"{a} {b} {v}" for (a, b), v in sorted(dup.items())))
    for label in ("old", "new"):
        print(f"\n缺的场里缺的输入（{label}）：", "；".join(f"{k} {v}" for k, v in causes[label].most_common()))
    print("\n补研究也定不了的场还缺：", "；".join(f"{k} {v}" for k, v in remain.most_common()))


if __name__ == "__main__":
    main()
