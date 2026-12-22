# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""球队画像整轮更新第一步：家底盘点、近况事实卡、四象限表、描述性对照（只读，不写画像库）。

读法写在 `docs/superpowers/evidence/2026-12-22-team-profile-refresh-stage0.md` §0。
用法：`uv run python experiments/team_profile_stage0.py inventory|cards|quadrant|contrast --data-dir D --out DIR`
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import holdout  # noqa: E402

from nutmeg.data.prices import devig  # noqa: E402
from nutmeg.decision.bj_time import BJ  # noqa: E402

AS_OF = date(2026, 12, 22)
PRESEASON_BEFORE = date(2026, 9, 15)
"""开季画像的分界：多数写于 8 月，法甲 18 队写于 09-07，都算「季前 / 季初」。"""
X_LINE, Y_LINE, NEAR = 258.2, 50.0, 3.0
QUADRANT_FILE = Path(__file__).with_name("pace-quadrant-2026-12-22.txt")
CHART_DIVS = ("E0", "SP1", "I1", "D1", "F1", "N1", "P1", "B1")
ALL_DIVS = CHART_DIVS + ("E1", "D2", "F2", "SC0", "T1", "G1", "E2", "E3", "EC", "I2", "SP2", "SC1", "SC2", "SC3")
Q_NAMES = {"左上": "少丢球权·机会多（强队虐菜局）", "右上": "多丢球权·机会多（精彩互捅局）",
           "左下": "少丢球权·机会少（催眠无聊局）", "右下": "多丢球权·机会少（菜鸡互啄局）"}
FD_EXTRA = {"Den Haag": "ned-ado-den-haag", "Stoke": "eng-stoke-city", "Club Brugge": "bel-club-brugge-kv",
            "St. Gilloise": "bel-union-st-gilloise", "St Truiden": "bel-st-truiden", "Fenerbahce": "tur-fenerbahçe",
            "Besiktas": "tur-beşiktaş", "AEK": "gre-aek-athens-fc", "Olympiakos": "gre-olympiakos-piraeus",
            "OFI Crete": "gre-ofi", "Andorra": None}
"""football-data 队名 → 画像库 id：现有别名表对不上的；Andorra 是西乙俱乐部，别名表会认成国家队。"""
MIN_N, MIN_RHO, FAV = 30, 0.70, 0.45
STATS = ("gf", "ga", "xgf", "xga", "sf", "sa", "sotf", "sota")


# ── 小工具 ───────────────────────────────────────────────────────────────

def quadrant(x: float, y: float) -> str:
    return ("右" if x > X_LINE else "左") + ("上" if y > Y_LINE else "下")


def near_line(x: float, y: float) -> bool:
    return abs(x - X_LINE) < NEAR or abs(y - Y_LINE) < NEAR


def load_quadrants(path: Path = QUADRANT_FILE) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        div, name, fd, x, y, sure = (part.strip() for part in line.split("|"))
        rows.append({"div": div, "name": name, "fd": fd, "x": float(x), "y": float(y), "sure": sure,
                     "q": quadrant(float(x), float(y)), "near": near_line(float(x), float(y))})
    return rows


def fair(*odds) -> tuple[float, ...] | None:
    """去水概率（`prices.devig`，倒数归一）；有一项缺或不合法就返回 None。"""
    got = devig(dict(enumerate(odds)))
    return tuple(got[i] for i in range(len(odds))) if len(got) == len(odds) else None


def ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    out, i = [0.0] * len(values), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2
        i = j + 1
    return out


def spearman(a: list[float], b: list[float]) -> float:
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb, strict=True))
    return cov / math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))


def percentiles(values: dict[str, float]) -> dict[str, float]:
    keys = list(values)
    return {k: 100 * r / (len(keys) - 1) for k, r in zip(keys, ranks([values[k] for k in keys]), strict=True)}


# ── 比赛 ─────────────────────────────────────────────────────────────────

def kickoff_bj(row: dict) -> str | None:
    """CSV 的日期、时刻是英国时间 → 北京 ISO；读不出来返回 None（holdout 当段内丢掉）。"""
    try:
        local = datetime.strptime(f"{row['Date']} {row['Time']}", "%d/%m/%Y %H:%M")
    except (KeyError, ValueError):
        return None
    return local.replace(tzinfo=ZoneInfo("Europe/London")).astimezone(BJ).isoformat()


def load_matches(data_dir: Path, divs=CHART_DIVS) -> tuple[list[dict], int]:
    """→ (不碰段以外的比赛按开球排序, 丢掉几场)。"""
    root, rows = Path(data_dir) / "external/football-data-live/2627", []
    for div in divs:
        with (root / f"{div}.csv").open(encoding="utf-8-sig", errors="replace") as fh:
            for raw in csv.DictReader(fh):
                if raw.get("HomeTeam") and (raw.get("FTHG") or "").strip():
                    rows.append({**raw, "div": div, "kick": kickoff_bj(raw)})
    keep, dropped = holdout.split(rows, lambda r: r["kick"])
    return sorted(keep, key=lambda r: datetime.fromisoformat(r["kick"])), dropped


def _num(row: dict, key: str) -> float | None:
    try:
        return float(row.get(key) or "")
    except ValueError:
        return None


def team_games(matches: list[dict]) -> dict[tuple[str, str], list[dict]]:
    """(级别, 队) → 逐场（队视角，按时间）。"""
    out = defaultdict(list)
    for i, m in enumerate(matches):
        home = {"gf": "FTHG", "ga": "FTAG", "xgf": "HxG", "xga": "AxG", "sf": "HS", "sa": "AS", "sotf": "HST", "sota": "AST"}
        away = {"gf": "FTAG", "ga": "FTHG", "xgf": "AxG", "xga": "HxG", "sf": "AS", "sa": "HS", "sotf": "AST", "sota": "HST"}
        for side, cols, venue in (("HomeTeam", home, "主"), ("AwayTeam", away, "客")):
            out[(m["div"], m[side])].append({"i": i, "day": m["kick"][:10], "venue": venue, **{k: _num(m, c) for k, c in cols.items()}})
    return dict(out)


def mean(values: list) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def summary(games: list[dict]) -> dict:
    """胜平负与场均；某项全缺写「缺」。"""
    if not games:
        return {"场": 0}
    out = {"场": len(games), "胜": sum(g["gf"] > g["ga"] for g in games), "平": sum(g["gf"] == g["ga"] for g in games),
           "负": sum(g["gf"] < g["ga"] for g in games), "进": int(sum(g["gf"] for g in games)), "失": int(sum(g["ga"] for g in games))}
    for key in STATS:
        value = mean([g[key] for g in games])
        out[key] = "缺" if value is None else round(value, 2)
    return out


def fact_card(games: list[dict]) -> dict:
    season, last6 = summary(games), summary(games[-6:])
    return {"最近一场": games[-1]["day"], "全季": season, "近6": last6, "近10": summary(games[-10:]),
            "主场": summary([g for g in games if g["venue"] == "主"]), "客场": summary([g for g in games if g["venue"] == "客"]),
            "近6减全季": {k: "缺" if "缺" in (last6[k], season[k]) else round(last6[k] - season[k], 2) for k in STATS}}


# ── 对照 ─────────────────────────────────────────────────────────────────

def cell(pairs: list[tuple[int, float]]) -> dict:
    """[(实际 0/1, 对照概率)] → 场数、两个比例、差与 95% 区间（百分点）。"""
    n = len(pairs)
    if not n:
        return {"n": 0}
    actual, implied = sum(y for y, _ in pairs) / n, sum(p for _, p in pairs) / n
    half = 1.96 * math.sqrt(sum(p * (1 - p) for _, p in pairs)) / n
    return {"n": n, "actual": round(100 * actual, 1), "implied": round(100 * implied, 1), "diff": round(100 * (actual - implied), 1),
            "lo": round(100 * (actual - implied - half), 1), "hi": round(100 * (actual - implied + half), 1), "read": n >= MIN_N}


def contrast(matches: list[dict], group: dict[tuple[str, str], str], low: str, high: str) -> dict:
    """三张表。`group`＝(级别, 队) → 组；`low`/`high`＝并组时的「两队都低 / 都高」。"""
    grid1, grid2, merged1, merged2, weak = (defaultdict(list) for _ in range(5))
    skipped = 0
    for m in matches:
        h, a = group[(m["div"], m["HomeTeam"])], group[(m["div"], m["AwayTeam"])]
        p, ou = fair(m.get("AvgCH"), m.get("AvgCD"), m.get("AvgCA")), fair(m.get("AvgC>2.5"), m.get("AvgC<2.5"))
        if p is None or ou is None:
            skipped += 1
            continue
        goals_h, goals_a = int(m["FTHG"]), int(m["FTAG"])
        block = f"两队都在{low}" if h == a == low else f"两队都在{high}" if h == a == high else "其余"
        draw, over = (int(goals_h == goals_a), p[1]), (int(goals_h + goals_a >= 3), ou[0])
        for grid, merged, pair in ((grid1, merged1, draw), (grid2, merged2, over)):
            grid[f"{h}×{a}"].append(pair)
            for name in (block, "全部"):
                merged[name].append(pair)
        if max(p[0], p[2]) >= FAV:
            home_fav = p[0] >= p[2]
            won = goals_h > goals_a if home_fav else goals_a > goals_h
            if not won:
                under = p[2] if home_fav else p[0]
                pair = (int(goals_h == goals_a), p[1] / (p[1] + under))
                for name in (a if home_fav else h, "全部"):
                    weak[name].append(pair)
    tables = {"平局率·并组": merged1, "平局率·逐格": grid1, "大2.5·并组": merged2, "大2.5·逐格": grid2, "热门没赢·平的占比": weak}
    return {"skipped": skipped, **{k: {g: cell(v) for g, v in sorted(t.items())} for k, t in tables.items()}}


def proxy(games: dict[tuple[str, str], list[dict]]) -> dict[str, dict]:
    """每队每场两队合计：射门、射正、xG 的均值，与 xG、射正百分位均值（纵轴近似）。"""
    pairs = {"射门": ("sf", "sa"), "射正": ("sotf", "sota"), "xG": ("xgf", "xga")}
    out = {name: {t: mean([g[a] + g[b] for g in gs if g[a] is not None and g[b] is not None]) for t, gs in games.items()} for name, (a, b) in pairs.items()}
    px, ps = percentiles(out["xG"]), percentiles(out["射正"])
    return {**out, "近似": {t: (px[t] + ps[t]) / 2 for t in games}}


def split_half(matches: list[dict]) -> tuple[dict[tuple[str, str], str], list[dict]]:
    """每队前 ⌊n/2⌋ 场定高低，只留对两队都在后半程的比赛。"""
    games = team_games(matches)
    first = {t: gs[:len(gs) // 2] for t, gs in games.items()}
    score = percentiles(proxy(first)["近似"])
    early = {(t, g["i"]) for t, gs in first.items() for g in gs}
    late = [m for i, m in enumerate(matches)
            if ((m["div"], m["HomeTeam"]), i) not in early and ((m["div"], m["AwayTeam"]), i) not in early]
    return {t: "高" if s >= 50 else "低" for t, s in score.items()}, late


# ── 画像库 ────────────────────────────────────────────────────────────────

def load_teams(data_dir: Path) -> list:
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.store import DecisionStore

    return DecisionStore(Path(data_dir) / "jczq/decision").load(Team)


def inventory_row(team, today: date = AS_OF) -> dict:
    from nutmeg.decision.profile_notes import assess_notes

    rows = assess_notes(team.profile_notes, today)
    current = [r for r in rows if r.current]
    days, now_days = [r.as_of for r in rows if r.as_of], [r.as_of for r in current if r.as_of]
    pre = [r for r in current if r.as_of and r.as_of < PRESEASON_BEFORE]
    return {"team_id": team.id, "name": team.name_zh, "league": "、".join(team.competition_ids or []) or "缺",
            "notes": len(rows), "current": len(current), "timely": sum(r.timely for r in current),
            "latest_current": str(max(now_days)) if now_days else "缺", "latest_any": str(max(days)) if days else "缺",
            "new_30d": bool(days) and max(days) >= today - timedelta(days=30),
            "preseason": [r.note.get("key") for r in pre], "preseason_spine": any(r.family == "squad_spine" for r in pre),
            "marked_stale": sum(bool(r.review and r.review[2]) for r in current),
            "open_watch": sum(r.family == "observation" for r in current)}


def store_id(fd_name: str, table: dict, known: set[str]) -> str | None:
    from nutmeg.decision.postmatch import _fd_team

    found = FD_EXTRA[fd_name] if fd_name in FD_EXTRA else _fd_team(fd_name, table)
    return found if found in known else None


# ── 命令 ─────────────────────────────────────────────────────────────────

def _dump(out: Path, name: str, doc) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _csv(out: Path, name: str, rows: list[dict]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / name).open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({k: "、".join(map(str, v)) if isinstance(v, list) else v for k, v in r.items()} for r in rows)


def run_inventory(data_dir: Path, out: Path) -> None:
    rows = [inventory_row(t) for t in load_teams(data_dir)]
    _csv(out, "inventory.csv", rows)
    by = defaultdict(list)
    for r in rows:
        by[r["league"]].append(r)
    for name, group in [("全部", rows), *sorted(by.items(), key=lambda kv: -len(kv[1]))]:
        print(name, len(group), "没笔记", sum(not r["notes"] for r in group), "近30天没新笔记", sum(not r["new_30d"] for r in group),
              "有季前/季初笔记", sum(bool(r["preseason"]) for r in group), "季前中轴", sum(r["preseason_spine"] for r in group),
              "有观察项", sum(bool(r["open_watch"]) for r in group), "现行条数", sum(r["current"] for r in group),
              "季前/季初条数", sum(len(r["preseason"]) for r in group), "标只当线索", sum(r["marked_stale"] for r in group), "观察项", sum(r["open_watch"] for r in group))


def run_cards(data_dir: Path, out: Path) -> None:
    from nutmeg.decision.entities import load_team_alias_table

    teams, table = load_teams(data_dir), load_team_alias_table()
    known, cards = {t.id for t in teams}, {}
    matches, dropped = load_matches(data_dir, ALL_DIVS)
    for (div, name), games in sorted(team_games(matches).items()):
        cards[f"{div}/{name}"] = {"team_id": store_id(name, table, known), **fact_card(games)}
    ids = [c["team_id"] for c in cards.values() if c["team_id"]]
    missing = [{"team_id": t.id, "name": t.name_zh, "league": "、".join(t.competition_ids or []) or "缺", "card": "缺"} for t in teams if t.id not in set(ids)]
    _dump(out, "fact-cards.json", cards)
    _csv(out, "fact-cards-missing.csv", missing)
    flat = []
    for key, c in cards.items():
        row = {"队": key, "team_id": c["team_id"] or "缺", "最近一场": c["最近一场"]}
        for part in ("全季", "近6", "近10", "主场", "客场", "近6减全季"):
            row.update({f"{part}_{k}": v for k, v in c[part].items()})
        flat.append(row)
    _csv(out, "fact-cards.csv", sorted(flat, key=lambda r: -len(r)))
    print("比赛", len(matches), "段内丢掉", dropped, "事实卡", len(cards), "对上画像库", len(set(ids)), "重复 id", [k for k, v in Counter(ids).items() if v > 1], "画像库缺卡", len(missing))
    print(Counter(m["league"] for m in missing).most_common())


def run_quadrant(data_dir: Path, out: Path, site: Path | None) -> None:
    from nutmeg.decision.entities import load_team_alias_table

    known, table = {t.id for t in load_teams(data_dir)}, load_team_alias_table()
    rows = load_quadrants()
    games = team_games(load_matches(data_dir)[0])
    approx = proxy({(r["div"], r["fd"]): games[(r["div"], r["fd"])] for r in rows})
    index = {t["team"]: t.get("pace_index") for t in json.loads(site.read_text("utf-8"))} if site else {}
    table_rows = [{"队": r["name"], "联赛": r["div"], "team_id": store_id(r["fd"], table, known) or "对不上", "横轴约": r["x"], "纵轴约": r["y"],
                   "象限": f"{r['q']} {Q_NAMES[r['q']]}", "贴线": "贴线" if r["near"] else "", "把握": r["sure"], "站点节奏指数": index.get(r["name"], "缺"),
                   **{f"我们_{k}": round(v[(r["div"], r["fd"])], 2) for k, v in approx.items()}} for r in rows]
    _csv(out, "quadrant.csv", table_rows)
    print("象限", Counter(r["q"] for r in rows), "贴线", sum(r["near"] for r in rows), "把握", Counter(r["sure"] for r in rows))
    print("对不上", [r["队"] for r in table_rows if r["team_id"] == "对不上"])
    for label, target in (("读图纵轴", {r["name"]: r["y"] for r in rows}), ("站点节奏指数", index)):
        if target:
            print(label, {k: round(spearman([v[(r["div"], r["fd"])] for r in rows], [target[r["name"]] for r in rows]), 3) for k, v in approx.items()})
    if index:
        print("读图对站点", round(spearman([r["y"] for r in rows], [index[r["name"]] for r in rows]), 3))


def run_contrast(data_dir: Path, out: Path) -> None:
    quads = load_quadrants()
    matches, dropped = load_matches(data_dir)
    group = {(r["div"], r["fd"]): r["q"] for r in quads}
    doc = {"场": len(matches), "段内丢掉": dropped, "整季快照": contrast(matches, group, "左下", "右上")}
    approx = proxy(team_games(matches))["近似"]
    rho = spearman([approx[(r["div"], r["fd"])] for r in quads], [r["y"] for r in quads])
    doc["纵轴近似秩相关"] = round(rho, 3)
    if rho >= MIN_RHO:
        half_group, late = split_half(matches)
        doc["后半程场"], doc["前后半程"] = len(late), contrast(late, half_group, "低", "高")
    _dump(out, "contrast.json", doc)
    for version in ("整季快照", "前后半程"):
        for name, cells in doc.get(version, {}).items():
            print(f"[{version}] {name}", cells if isinstance(cells, int) else "")
            for key, c in cells.items() if isinstance(cells, dict) else ():
                print("  ", key, c)
    print({k: v for k, v in doc.items() if not isinstance(v, dict)})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=("inventory", "cards", "quadrant", "contrast"))
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--site", type=Path, help="DataGaffer 站点公开的 dg_ratings.json（选填，只并列）")
    args = parser.parse_args()
    if args.cmd == "quadrant":
        run_quadrant(args.data_dir, args.out, args.site)
    else:
        {"inventory": run_inventory, "cards": run_cards, "contrast": run_contrast}[args.cmd](args.data_dir, args.out)


if __name__ == "__main__":
    main()
