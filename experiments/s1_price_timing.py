"""更晚的价格值多少、动作在哪里翻、两个价源谁准（2026-12-03，Jun 同意做这三件；只读历史数据）。

数据：足彩各期的三次备料快照（11:00 `prep-morning`、14:00 `prep-afternoon`、
18:30 `prep-revision`），每场带两个去水价——`fair_had`（体彩 / 500 基线，也就是分析包里的
系统 P）与 `intl.fair`（国际盘共识）；
赛果与真收盘价取自决策样本表。**真收盘价只认开球之后取的那一份**（足彩独有场的「收盘价」文件是开球前
取的，不算）。

读法（看数之前写定）：
  一、更晚的价格。同一批「三个快照 + 真收盘 + 赛果」都齐的场上，国际盘去水价的胜平负对数损失：
      各快照 − 真收盘（按期整簇的 95% 区间）。18:30 − 11:00 的区间整体 <0 → 晚读有用；
      另报 11:00 到收盘的差距里，14:00、18:30 各自已经补上了几成。系统 P（`fair_had`）同样算一遍。
  二、动作在哪里翻。用 11:00 的系统 P 定三种边界场：档位线（80 / 65 / 57 / 45）±2 个点以内；
      最小面与次小面相差不到 1 个点；最大面离本期第 9、第 10 名的分界不到 1 个点。
      翻＝到 18:30 档位变了、最小面换了、或进出了九场。报：边界场占全部场的几成、占全部翻动的几成、
      边界场与非边界场各自翻的比例。只描述，不设过线。
  三、两个价源谁准。同一快照上 `fair_had` 对 `intl.fair` 的对数损失差；再只看两者在热门面上相差
      ≥3 个点的场。区间整体在一侧才说谁更准。

用法：uv run python experiments/s1_price_timing.py
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

import s1_round1 as r1  # noqa: E402

from nutmeg.decision.bj_time import parse_bj  # noqa: E402

ZUCAI = Path(".nutmeg-data/zucai")
SAMPLES = Path("experiments/decision-samples-v1.jsonl")
OUT = Path(".nutmeg-data/models/s1-price-timing")
SLOTS = (("11:00", "prep-morning"), ("14:00", "prep-afternoon"), ("18:30", "prep-revision"))
FACES = ("home", "draw", "away")
FACE_OF = {"3": "home", "1": "draw", "0": "away"}
LINES = (0.80, 0.65, 0.57, 0.45)


def when(text: str | None) -> datetime | None:
    """时间字串 → 带时区的时刻；不带时区的按北京时间读（仓里唯一一处换算）。"""
    return parse_bj(text)


def ok(fair) -> bool:
    return isinstance(fair, dict) and all(isinstance(fair.get(f), (int, float)) and fair[f] > 0
                                          for f in FACES)


def loss(fair: dict, face: str) -> float:
    return -math.log(max(fair[face], 1e-9))


def band(p: float) -> str:
    for name, line in zip("ABbC", LINES, strict=True):
        if p >= line:
            return name
    return "D"


def load() -> list[dict]:
    """→ 每场一行：期、场次、各快照的两个价、真收盘价、赛果面、开球时间。"""
    truth = {}
    for line in SAMPLES.open(encoding="utf-8"):
        doc = json.loads(line)
        z = doc.get("zucai") or {}
        face = FACE_OF.get(str((doc.get("result") or {}).get("face")))
        if not z.get("issue") or not face:
            continue
        closing = doc.get("price_closing") or {}
        fetched, kick = when(closing.get("fetched_at")), when(doc.get("kickoff"))
        fair = closing.get("fair")
        true_close = None
        if fair and fetched and kick and fetched >= kick:
            true_close = {"home": fair["3"], "draw": fair["1"], "away": fair["0"]}
        truth[(str(z["issue"]), int(z["no"]))] = {"face": face, "closing": true_close}
    rows: dict = {}
    for label, name in SLOTS:
        for path in sorted(ZUCAI.glob(f"*-{name}.json")):
            issue = path.name.split("-", 1)[0]
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                continue
            taken = when(doc.get("captured_at"))
            for no, rec in (doc.get("records") or {}).items():
                key = (issue, int(no))
                if key not in truth:
                    continue
                kick = when(rec.get("kickoff_bj"))
                if taken and kick and taken >= kick:        # 快照晚于开球的不算赛前价
                    continue
                row = rows.setdefault(key, {"issue": issue, "no": int(no), **truth[key],
                                            "slots": {},
                                            "kickoff": kick})
                intl = (rec.get("intl") or {}).get("fair")
                row["slots"][label] = {
                    "had": rec.get("fair_had") if ok(rec.get("fair_had")) else None,
                    "intl": intl if ok(intl) else None,
                    "hours": (kick - taken).total_seconds() / 3600 if taken and kick else None}
    return list(rows.values())


def ci(values, groups) -> tuple[float, float, float]:
    return r1.cluster_ci(np.array(values, dtype=float), groups)


def fmt(v, k: int = 4) -> str:
    return f"{v[0]:+.{k}f} [{v[1]:+.{k}f}, {v[2]:+.{k}f}]"


def part_one(rows: list[dict], report: dict) -> None:
    print("一、更晚的价格值多少")
    for src, name in (("intl", "国际盘共识"), ("had", "系统 P（体彩 / 500）")):
        full = [r for r in rows if r["closing"]
                and all((r["slots"].get(s) or {}).get(src) for s, _ in SLOTS)]
        issues = [r["issue"] for r in full]
        print(f"\n  价源：{name}｜三个快照、真收盘、赛果都齐的场 {len(full)}"
              f"（{len(set(issues))} 期）")
        if len(full) < 50:
            print("    样本不足 50 场，不读")
            continue
        base = [loss(r["closing"], r["face"]) for r in full]
        gaps = {}
        for s, _ in SLOTS:
            d = [loss(r["slots"][s][src], r["face"]) - b for r, b in zip(full, base, strict=True)]
            gaps[s] = ci(d, issues)
            hours = np.median([r["slots"][s]["hours"] for r in full if r["slots"][s]["hours"]])
            mv = [abs(r["closing"][max(FACES, key=lambda f: r["slots"][s][src][f])]
                      - max(r["slots"][s][src].values())) * 100 for r in full]
            print(f"    {s}（开球前中位 {hours:.1f} 小时）− 真收盘：{fmt(gaps[s])}"
                  f"｜热门面到收盘还动 中位 {np.median(mv):.2f}pp、"
                  f"≥2pp 占 {np.mean(np.array(mv) >= 2):.0%}")
        late = ci([loss(r["slots"]["18:30"][src], r["face"])
                   - loss(r["slots"]["11:00"][src], r["face"])
                   for r in full], issues)
        print(f"    18:30 − 11:00：{fmt(late)}")
        if gaps["11:00"][0] > 0:
            for s in ("14:00", "18:30"):
                done = 1 - gaps[s][0] / gaps["11:00"][0]
                print(f"    11:00 到收盘的差距，到 {s} 已补上 {done:.0%}")
        report[f"timing_{src}"] = {"n": len(full), "gaps": gaps, "late_minus_early": late}


def part_two(rows: list[dict], report: dict) -> None:
    print("\n二、动作在哪里翻（11:00 → 18:30，系统 P）")
    by_issue: dict = {}
    for r in rows:
        a = (r["slots"].get("11:00") or {}).get("had")
        b = (r["slots"].get("18:30") or {}).get("had")
        if a and b:
            by_issue.setdefault(r["issue"], []).append((r, a, b))
    stats = Counter()
    for items in by_issue.values():
        if len(items) < 12:                 # 九场名次要整期的场基本齐
            continue

        def nine(idx: int, items=items) -> tuple[set, float]:
            ranked = sorted(items, key=lambda it: -max(it[idx].values()))
            cut = (max(ranked[8][idx].values()) + max(ranked[9][idx].values())) / 2
            return {it[0]["no"] for it in ranked[:9]}, cut

        nine_a, cut_a = nine(1)
        nine_b, _ = nine(2)
        for r, a, b in items:
            top = max(a.values())
            small = sorted(a.values())
            edge_tier = any(abs(top - line) <= 0.02 for line in LINES)
            edge_min = small[1] - small[0] < 0.01
            edge_nine = abs(top - cut_a) < 0.01
            flip_tier = band(top) != band(max(b.values()))
            flip_min = min(FACES, key=lambda f: a[f]) != min(FACES, key=lambda f: b[f])
            flip_nine = (r["no"] in nine_a) != (r["no"] in nine_b)
            edge, flip = edge_tier or edge_min or edge_nine, flip_tier or flip_min or flip_nine
            stats["n"] += 1
            stats["edge"] += edge
            stats["flip"] += flip
            stats["edge_flip"] += edge and flip
            for name, e, f in (("tier", edge_tier, flip_tier), ("min", edge_min, flip_min),
                               ("nine", edge_nine, flip_nine)):
                stats[f"{name}_edge"] += e
                stats[f"{name}_flip"] += f
                stats[f"{name}_edge_flip"] += e and f
    n = stats["n"]
    if not n:
        print("  没有两个快照都齐的整期")
        return
    print(f"  场数 {n}｜边界场 {stats['edge']}（{stats['edge'] / n:.0%}）"
          f"｜有翻动的场 {stats['flip']}"
          f"（{stats['flip'] / n:.0%}）")
    print(f"  翻动里落在边界场的：{stats['edge_flip']} / {stats['flip']}"
          f"（{stats['edge_flip'] / max(stats['flip'], 1):.0%}）")
    print(f"  边界场翻的比例 {stats['edge_flip'] / max(stats['edge'], 1):.0%}｜非边界场翻的比例 "
          f"{(stats['flip'] - stats['edge_flip']) / max(n - stats['edge'], 1):.0%}")
    for name, label in (("tier", "档位线 ±2 个点"), ("min", "最小面差 <1 个点"),
                        ("nine", "九场分界 <1 个点")):
        e, f, ef = stats[f"{name}_edge"], stats[f"{name}_flip"], stats[f"{name}_edge_flip"]
        print(f"    {label}：边界场 {e}（{e / n:.0%}）｜这类翻动 {f}｜其中在边界场 {ef}"
              f"（{ef / max(f, 1):.0%}）｜边界场翻的比例 {ef / max(e, 1):.0%}")
    report["flips"] = dict(stats)


def part_three(rows: list[dict], report: dict) -> None:
    print("\n三、两个价源谁准（负＝系统 P 更准，正＝国际盘更准）")
    for s, _ in SLOTS:
        both = [r for r in rows if (r["slots"].get(s) or {}).get("had")
                and (r["slots"].get(s) or {}).get("intl")]
        if len(both) < 50:
            continue
        issues = [r["issue"] for r in both]
        d = [loss(r["slots"][s]["had"], r["face"]) - loss(r["slots"][s]["intl"], r["face"])
             for r in both]
        allv = ci(d, issues)
        gap = []
        for r in both:
            had, intl = r["slots"][s]["had"], r["slots"][s]["intl"]
            fav = max(FACES, key=lambda f: had[f])
            gap.append(abs(had[fav] - intl[fav]) * 100)
        far = [i for i, g in enumerate(gap) if g >= 3]
        line = f"  {s}：全部 {len(both)} 场 {fmt(allv)}｜两者相差 中位 {np.median(gap):.2f}pp"
        if len(far) >= 30:
            sub = ci([d[i] for i in far], [issues[i] for i in far])
            line += f"｜热门面相差 ≥3pp 的 {len(far)} 场 {fmt(sub)}"
            report[f"sources_{s}_far"] = {"n": len(far), "diff": sub}
        else:
            line += f"｜热门面相差 ≥3pp 的只有 {len(far)} 场，不读"
        print(line)
        report[f"sources_{s}"] = {"n": len(both), "diff": allv}


def main() -> None:
    rows = load()
    issues = {r["issue"] for r in rows}
    print(f"有赛果、至少一个赛前快照的场：{len(rows)}"
          f"（{len(issues)} 期，{min(issues)}–{max(issues)}）；"
          f"其中有真收盘价的 {sum(1 for r in rows if r['closing'])}\n")
    report: dict = {"n_rows": len(rows), "n_issues": len(issues)}
    part_one(rows, report)
    part_two(rows, report)
    part_three(rows, report)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    print(f"\n报告 → {OUT / 'report.json'}")


if __name__ == "__main__":
    main()
