# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""竞彩终审的近况数：两队本季联赛的同类场地、近 6 场、本联赛每队场均、首发数（ESPN 公开接口，免费匿名）。

为什么单取一份：尺子的 P2、K1、K4 都是数，而研究和画像里的联赛战绩只盖得住五大联赛和少数几个；足彩之外的竞彩场
多是日职、澳超、荷甲、葡超、巴甲。缺了就只能写「缺」，路径全落到「薄」。

- 只用开球在 `cut` 之前、已完场的联赛场；`cut` 之后的行在算任何数之前就扔掉。
- 「本季联赛」＝这支队最近一场联赛（ESPN 编号是「国家.级别」的，如 jpn.1、eng.2）所在的联赛与赛季；杯赛、欧战、友谊赛、女足不算。
- 认队只认本场：开球时刻相差不到 10 分钟、主客队名都对得上，而且只有一场对上；没有这样的场，再认只有一边对得上、
  另一边也没认成别的队的，同样只许一场。还对不上就整块缺，不猜。
- 弱方的场均进球和它自己的联赛比：欧战两队不在一个联赛。
- `live=False`（只给试跑的历史场用）：积分榜和首发数是现在的累计，会带进赛后信息，一律不取、写缺。
- 取不到不抛错：缺哪一项写进 `missing`。
"""
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timedelta

from nutmeg.decision.bj_time import BJ, parse_bj

SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
STANDINGS = "https://site.api.espn.com/apis/v2/sports/soccer"
NEAR = timedelta(minutes=10)
RECENT, RECENT_MIN = 6, 5
"""近 6 场；本季联赛不满 6 场、满 5 场的用已踢的全部，再少就缺。"""
_LEAGUE = re.compile(r"^[a-z]{3}\.\d$")
BREAK = timedelta(days=45)
MIN_VENUE = 3
"""同类场地不满这么多场，胜率那一条（P2a）不判。"""
SEASON_ROUNDS_MIN = 5
"""本季联赛不满这么多场，首发比例不当常首发的依据（照给数，标出来）。"""


def _get(url: str):
    from nutmeg.data.http import get_json

    return get_json(url, timeout=15.0)


def find_ids(leg: dict, *, get: Callable, english: Callable, table: dict) -> tuple[str, str] | None:
    """这一场在 ESPN 的（主队号, 客队号）；对不上或不止一场 → None。"""
    from nutmeg.data.espn_match import parse_board
    from nutmeg.decision.entities import resolve_team
    from nutmeg.decision.postmatch import _team_hit

    kickoff = parse_bj(leg["kickoff_bj"])
    ids = {s: resolve_team(str(leg[f"{s}_team"]), table) for s in ("home", "away")}
    names = {s: english(ids[s], str(leg[f"{s}_team"])) for s in ids}
    both, one = {}, {}
    for day in sorted({(kickoff - timedelta(hours=h)).astimezone(BJ).date() for h in (8, 13)}):   # 日板按美东日期
        for ev in parse_board(get(f"{SITE}/all/scoreboard?dates={day:%Y%m%d}&limit=1000")):
            if abs(datetime.fromisoformat(ev["kickoff"]) - kickoff) > NEAR:
                continue
            hit = {s: _team_hit(ev[s], ids[s], names[s], table) for s in ids}
            other = {s: bool(ids[s]) and any(resolve_team(n, table) not in (None, ids[s]) for n in ev[s]) for s in ids}
            if all(hit.values()):
                both[ev["event_id"]] = (ev["home_id"], ev["away_id"])
            elif any(hit.values()) and not any(other.values()):
                one[ev["event_id"]] = (ev["home_id"], ev["away_id"])
    found = both or one
    return next(iter(found.values())) if len(found) == 1 else None


def games_of(docs: list[dict], team: str, *, cut: datetime) -> list[dict]:
    """一支队的赛程（可几份合并）→ `cut` 之前已完场的场，按时间先后。"""
    out = {}
    for doc in docs:
        for ev in doc.get("events") or []:
            at = parse_bj(str(ev.get("date") or "").replace("Z", "+00:00"))
            if at is None or at >= cut:
                continue
            comp = (ev.get("competitions") or [{}])[0]
            sides = {str((c.get("team") or {}).get("id") or c.get("id")): c for c in comp.get("competitors") or []}
            if not ((comp.get("status") or {}).get("type") or {}).get("completed") or team not in sides or len(sides) != 2:
                continue
            other = next(k for k in sides if k != team)
            try:
                gf, ga = (int(float((sides[k].get("score") or {}).get("value"))) for k in (team, other))
            except (AttributeError, TypeError, ValueError):
                continue
            out[str(ev["id"])] = {"at": at, "league": str((ev.get("league") or {}).get("slug") or ""),
                                  "season": int((ev.get("season") or {}).get("year") or 0),
                                  "stage": str((ev.get("seasonType") or {}).get("name") or ""),
                                  "home": sides[team].get("homeAway") == "home", "gf": gf, "ga": ga}
    return sorted(out.values(), key=lambda g: g["at"])


def league_games(games: list[dict]) -> list[dict]:
    """本季联赛的场：最近一场联赛所在的联赛与赛季。

    同一个赛季年份里，阶段名换了、中间又停了 `BREAK` 以上的，只算后一段：日职 2026 上半年的过渡联赛和 2026-27 赛季
    在 ESPN 都标 2026（12-30 试跑时广岛被算成 38 场）。只停赛（冬歇）或只换阶段（接着踢附加赛）都不断开。"""
    last = next((g for g in reversed(games) if _LEAGUE.match(g["league"])), None)
    mine = [g for g in games if last and (g["league"], g["season"]) == (last["league"], last["season"])]
    for i in range(len(mine) - 1, 0, -1):
        if mine[i]["stage"] != mine[i - 1]["stage"] and mine[i]["at"] - mine[i - 1]["at"] >= BREAK:
            return mine[i:]
    return mine


def tally(games: list[dict]) -> dict:
    n = len(games)
    gf, ga = sum(g["gf"] for g in games), sum(g["ga"] for g in games)
    return {"n": n, "w": sum(g["gf"] > g["ga"] for g in games), "d": sum(g["gf"] == g["ga"] for g in games),
            "l": sum(g["gf"] < g["ga"] for g in games), "gf": gf, "ga": ga,
            "clean": sum(g["ga"] == 0 for g in games), "blank": sum(g["gf"] == 0 for g in games),
            "gf_avg": round(gf / n, 2) if n else None, "ga_avg": round(ga / n, 2) if n else None}


def league_average(doc: dict) -> float | None:
    """积分榜 → 本联赛每队场均进球。分组的联赛把各组加起来。"""
    goals = played = 0.0
    for group in doc.get("children") or []:
        for entry in (group.get("standings") or {}).get("entries") or []:
            got = {s.get("name"): s.get("value") for s in entry.get("stats") or []}
            goals += float(got.get("pointsFor") or 0)
            played += float(got.get("gamesPlayed") or 0)
    return round(goals / played, 2) if played else None


def marks(fav: dict | None, dog: dict | None) -> dict:
    """尺子 jf1 的 P2（热门）、K1、K4（弱方）：每项 {mark, why}。数不够就写「缺」。"""
    def last6(x):
        return x["recent"] if x and x["recent"]["n"] >= RECENT_MIN else None

    out = {k: {"mark": "缺", "why": "近况数取不到"} for k in ("P2", "K1", "K4")}
    r = last6(fav)
    if r:
        v = fav["venue"]
        a = 3 * v["w"] <= v["n"] if v["n"] >= MIN_VENUE else None
        b, c = r["w"] <= 2 and r["clean"] <= 1, r["blank"] >= 3
        hit = [t for t, ok in (("a", a), ("b", b), ("c", c)) if ok]
        out["P2"] = {"mark": "✓" if hit else "缺" if a is None else "✗",
                     "why": f"同类场地 {v['n']} 场 {v['w']} 胜；近 6 场 {r['w']} 胜、零封 {r['clean']}、没进球 {r['blank']}"
                            + (f"；中 {'、'.join(hit)}" if hit else "")}
    r = last6(dog)
    if r:
        v = dog["venue"]
        ok = (v["w"] >= 2 and r["w"] >= 1) or r["w"] >= 3
        out["K1"] = {"mark": "✓" if ok else "✗", "why": f"同类场地 {v['n']} 场 {v['w']} 胜；近 6 场 {r['w']} 胜"}
        average = dog["average"]
        if average is not None:
            best = max(x["gf_avg"] for x in (v, r) if x["gf_avg"] is not None)
            out["K4"] = {"mark": "✓" if best >= average else "✗",
                         "why": f"场均进球 同类场地 {v['gf_avg']}、近 6 场 {r['gf_avg']}，本联赛每队 {average}"}
        else:
            out["K4"]["why"] = "联赛场均取不到"
    return out


def build(leg: dict, *, fav: str, cut: datetime, english: Callable, table: dict, live: bool = True,
          get: Callable = _get) -> dict:
    """一场的近况数：{home, away, marks, missing}。`fav` 是 "3" / "0"。"""
    out: dict = {"home": None, "away": None, "missing": []}
    try:
        ids = find_ids(leg, get=get, english=english, table=table)
    except Exception as exc:  # noqa: BLE001 —— 断网、限流、改版都只算这次没取到
        ids, why = None, type(exc).__name__
    else:
        why = "没对上场次"
    if ids is None:
        out["missing"].append(f"近况数（{why}）")
        return {**out, "marks": marks(None, None)}
    for side, zh, team in zip(("home", "away"), ("主队", "客队"), ids, strict=True):
        docs = []
        for year in (cut.year - 1, cut.year):
            try:
                docs.append(get(f"{SITE}/all/teams/{team}/schedule?season={year}"))
            except Exception:  # noqa: BLE001 —— 赛季年份不一定都有；两个都没有下面记缺
                continue
        league = league_games(games_of(docs, team, cut=cut))
        if not league:
            out["missing"].append(f"{zh}联赛场")
            continue
        slug, season = league[-1]["league"], league[-1]["season"]
        out[side] = {"league": slug, "season": season, "all": tally(league),
                     "venue": tally([g for g in league if g["home"] == (side == "home")]),
                     "recent": tally(league[-RECENT:]), "last": league[-1]["at"].astimezone(BJ).date().isoformat(),
                     "average": _average(get, slug, season) if live else None,
                     "starts": _starts(get, slug, team, season) if live else None}
        out["missing"] += [f"{zh}{name}" for key, name in (("average", "联赛场均"), ("starts", "首发数")) if out[side][key] is None]
    order = ("home", "away") if fav == "3" else ("away", "home")
    return {**out, "marks": marks(out[order[0]], out[order[1]])}


def _average(get: Callable, slug: str, season: int) -> float | None:
    try:
        return league_average(get(f"{STANDINGS}/{slug}/standings?season={season}"))
    except Exception:  # noqa: BLE001
        return None


def _starts(get: Callable, slug: str, team: str, season: int) -> dict | None:
    """本季联赛首发数：{rounds, few_rounds, players: ["名字 位置 首发/轮数", …]}（首发多的在前，没首发过的不列）。"""
    from nutmeg.decision.roster_refresh import roster_rows

    try:
        rows = roster_rows(get(f"{SITE}/{slug}/teams/{team}/roster?season={season}"))
    except Exception:  # noqa: BLE001
        return None
    rounds = max((r["apps"] for r in rows), default=0)
    if not rounds:
        return None
    rows = sorted((r for r in rows if r["starts"] > 0), key=lambda r: (-r["starts"], r["name"]))
    return {"rounds": rounds, "few_rounds": rounds < SEASON_ROUNDS_MIN,
            "players": [f"{r['name']} {r['pos']} {r['starts']}/{rounds}" for r in rows]}
