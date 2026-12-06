"""首发早于停售的场：最后一版快照（多为 18:30）→ 收盘，最小面换没换、换了以后哪一面开出。

26178 复盘（2026-12-06）量的，只取数与算术。
- 复盘 §5 与记忆 late-lineup-minface-swap 引的数是 `--max-issue 26177`（49 期，首发可见 99 场）。
- 不加 `--max-issue` 时包含之后开奖的期（26178 并进来后是 50 期、107 场，换面仍是 7 次）。
"""

import argparse
import glob
import json
import math
import os
from datetime import datetime, timedelta
from pathlib import Path

D = Path(__file__).resolve().parents[2] / ".nutmeg-data"
WD = "一二三四五六日"
FACE = {"home": "3", "draw": "1", "away": "0"}
KEY = {"3": "home", "1": "draw", "0": "away"}


def tier(p):
    if p >= 80:
        return "A"
    if p >= 65:
        return "B"
    if p >= 57:
        return "b"
    if p >= 45:
        return "C"
    return "D"


def minface(f):
    return min(("home", "draw", "away"), key=lambda k: f[k])


def close_for(no, ko):
    for back in (0, 1):
        day = (ko - timedelta(days=back)).date()
        lab = "周" + WD[day.weekday()]
        if not no.startswith(lab):
            continue
        fn = D / "jczq" / "daily" / day.isoformat() / "closing_odds.json"
        if not fn.exists():
            return None, "nofile"
        e = json.load(open(fn)).get(no)
        if not e or not e.get("sharp"):
            return None, "noentry"
        fa = datetime.fromisoformat(e["fetched_at"]).astimezone().replace(tzinfo=None)
        if fa < ko:
            return None, "prekick"
        return e["sharp"]["fair_probability"], "ok"
    return None, "nolabel"


def bump(skip, why):
    skip[why] = skip.get(why, 0) + 1


def collect(max_issue):
    official = json.load(open(D / "zucai" / "official-results.json"))
    rows, skip = [], {}
    for fn in sorted(glob.glob(str(D / "zucai" / "*-odds-intl.json"))):
        iss = os.path.basename(fn).split("-")[0]
        if max_issue and iss > max_issue:
            continue
        if iss not in official:
            bump(skip, "noofficial")
            continue
        res = official[iss].split()
        try:
            meta = json.load(open(D / "zucai" / f"{iss}-issue.json"))
        except OSError:
            bump(skip, "noissue")
            continue
        dl = datetime.strptime(meta["sale_deadline"], "%Y-%m-%d %H:%M")
        kos = {
            m["match_no"]: datetime.strptime(m["kickoff_bj"], "%Y-%m-%d %H:%M")
            for m in meta["matches"]
        }
        intl = json.load(open(fn))
        cap_raw = intl.get("captured_at") or intl.get("fetched_at") or "2000-01-01T00:00:00"
        cap = datetime.fromisoformat(cap_raw).replace(tzinfo=None)
        for m in intl["matches"]:
            no = m["match_no"]
            jno = m.get("jczq_match_no")
            if not jno or no not in kos:
                bump(skip, "nojczq")
                continue
            ko = kos[no]
            cf, why = close_for(jno, ko)
            if cf is None:
                bump(skip, why)
                continue
            r = res[no - 1]
            if r not in "310":
                bump(skip, "void")
                continue
            rows.append(
                dict(
                    iss=iss,
                    no=no,
                    early=(ko - timedelta(minutes=75) <= dl),
                    snap_gap_h=(dl - cap).total_seconds() / 3600,
                    sf=m["fair"],
                    cf=cf,
                    res=r,
                )
            )
    return rows, skip


def summarize(sub, name):
    n = len(sub)
    if not n:
        print(name, "n=0")
        return
    swap = [x for x in sub if minface(x["sf"]) != minface(x["cf"])]
    tch = sum(
        1 for x in sub if tier(100 * max(x["sf"].values())) != tier(100 * max(x["cf"].values()))
    )
    dfav = sorted(
        abs(x["cf"][max(x["sf"], key=x["sf"].get)] - x["sf"][max(x["sf"], key=x["sf"].get)]) * 100
        for x in sub
    )
    med = dfav[n // 2]
    p90 = dfav[int(n * 0.9)]
    # 换了最小面的场：快照最小面开出几次、收盘最小面开出几次
    s_hit = sum(1 for x in swap if FACE[minface(x["sf"])] == x["res"])
    c_hit = sum(1 for x in swap if FACE[minface(x["cf"])] == x["res"])
    ll_s = -sum(math.log(x["sf"][KEY[x["res"]]]) for x in sub) / n
    ll_c = -sum(math.log(x["cf"][KEY[x["res"]]]) for x in sub) / n
    print(
        f"{name}: n={n} | 热门面位移 中位 {med:.2f}pp P90 {p90:.2f}pp | 档位变 {tch}"
        f" | 最小面换 {len(swap)}（{100 * len(swap) / n:.1f}%）"
        f" → 其中快照最小面开出 {s_hit}、收盘最小面开出 {c_hit}"
        f" | logloss 快照 {ll_s:.4f} 收盘 {ll_c:.4f}"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-issue", default="", help="只取期号 ≤ 这一期的（如 26177）")
    args = ap.parse_args()
    rows, skip = collect(args.max_issue)
    print("rows", len(rows), "skip", skip)
    early = [x for x in rows if x["early"]]
    late = [x for x in rows if not x["early"]]
    summarize(early, "首发在停售前可见（开球≤停售+75分）")
    summarize(late, "首发在停售后")
    issues = sorted({x["iss"] for x in rows})
    print("期数", len(issues), issues[0], "…", issues[-1])
    per_issue = sorted(sum(1 for x in early if x["iss"] == i) for i in issues)
    print("每期首发可见场数 中位", per_issue[len(issues) // 2])
    gaps = sorted(x["snap_gap_h"] for x in rows)
    print(
        "快照距停售小时 中位",
        round(gaps[len(gaps) // 2], 2),
        "最小",
        round(gaps[0], 2),
        "最大",
        round(gaps[-1], 2),
    )


if __name__ == "__main__":
    main()
