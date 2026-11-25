"""开球前首发名单的来源（2026-11-23 Jun 定）：公开赛事接口为主、欧足联管欧战、API-Football 兜底。

此前只有 API-Football：实测荷乙开球前 27 分钟才有、欧国联开球前 45 分钟仍为空、26168 巴萨一场
开球前 35 分钟没有。英超官方开球前 75 分钟公布、多数联赛约 60 分钟，公开赛事接口匿名可取、
按日期列当天的场次编号（不会对到旧赛季的同名对阵），名单没出时首发字段为空。

每个来源两件事：`fixtures(北京日) → [{fixture_id, home, away, league, kickoff}]` 与
`lineups(fixture_id) → [{team, xi, bench}]`（没出名单 → []）。顺序与换源由
`lineup_watch.run_lineup_check` 管：前一家找不到这场或名单未出就问下一家。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable

from nutmeg.data.http import get_json
from nutmeg.decision.bj_time import BJ

PUBLIC_BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer/all"
UEFA_BASE = "https://match.uefa.com/v5/matches"
# 欧足联接口不带赛事号会把青年联赛（同名对阵、不同开球时刻）、五人制、女足一并列出：只留成年队
UEFA_SENIOR = {"1": "UEFA Champions League", "14": "UEFA Europa League",
               "2019": "UEFA Conference League", "2014": "UEFA Nations League"}

Get = Callable[[str], object]


@dataclass(frozen=True)
class LineupSource:
    name: str
    fixtures: Callable[[date], list[dict]]
    lineups: Callable[[str], list[dict]]


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def public_fixtures(day: date, *, get: Get = get_json) -> list[dict]:
    """公开赛事接口按美东日期分页：一个北京日跨前一天与当天两页；缺省只给 100 场，要带 limit。"""
    out: dict[str, dict] = {}
    for us_day in (day - timedelta(days=1), day):
        doc = get(f"{PUBLIC_BASE}/scoreboard?dates={us_day:%Y%m%d}&limit=1000") or {}
        for ev in doc.get("events") or []:
            sides = {c.get("homeAway"): (c.get("team") or {}).get("displayName")
                     for c in ((ev.get("competitions") or [{}])[0].get("competitors") or [])}
            kickoff = _utc(str(ev.get("date"))).astimezone(BJ)
            if kickoff.date() != day or not sides.get("home") or not sides.get("away"):
                continue
            out.setdefault(str(ev["id"]), {
                "fixture_id": str(ev["id"]), "home": sides["home"], "away": sides["away"],
                "league": str((ev.get("season") or {}).get("slug") or ""), "kickoff": kickoff})
    return list(out.values())


def _goals(value) -> int | None:
    try:
        return int(str(value))
    except ValueError:
        return None


def public_scores(day: date, *, get: Get = get_json) -> list[dict]:
    """同 `public_fixtures`，另带全场比分 `ft`（[主, 客]）；没踢完或比分读不出的是 None。
    只用于赛后给样本补标签（2026-11-24）：足彩独有场官方只给胜平负，没有比分。"""
    out: dict[str, dict] = {}
    for us_day in (day - timedelta(days=1), day):
        doc = get(f"{PUBLIC_BASE}/scoreboard?dates={us_day:%Y%m%d}&limit=1000") or {}
        for ev in doc.get("events") or []:
            comp = (ev.get("competitions") or [{}])[0]
            sides = {c.get("homeAway"): c for c in comp.get("competitors") or []}
            names = {k: (c.get("team") or {}).get("displayName") for k, c in sides.items()}
            kickoff = _utc(str(ev.get("date"))).astimezone(BJ)
            if kickoff.date() != day or not names.get("home") or not names.get("away"):
                continue
            done = bool(((comp.get("status") or {}).get("type") or {}).get("completed"))
            ft = [_goals(sides["home"].get("score")), _goals(sides["away"].get("score"))]
            out.setdefault(str(ev["id"]), {
                "fixture_id": str(ev["id"]), "home": names["home"], "away": names["away"],
                "league": str((ev.get("season") or {}).get("slug") or ""), "kickoff": kickoff,
                "ft": ft if done and None not in ft else None})
    return list(out.values())


def public_half_time(fixture_id: str, *, get: Get = get_json) -> list[int] | None:
    """一场比赛的半场比分（[主, 客]）：赛事详情里每队逐节比分的第一节。读不出 → None。"""
    doc = get(f"{PUBLIC_BASE}/summary?event={fixture_id}") or {}
    comps = (doc.get("header") or {}).get("competitions") or [{}]
    first = {}
    for side in comps[0].get("competitors") or []:
        lines = side.get("linescores") or []
        value = (lines[0] or {}).get("displayValue") if lines else None
        first[side.get("homeAway")] = _goals(value)
    half = [first.get("home"), first.get("away")]
    return None if None in half else half


def public_lineups(fixture_id: str, *, get: Get = get_json) -> list[dict]:
    doc = get(f"{PUBLIC_BASE}/summary?event={fixture_id}") or {}
    teams = []
    for side in doc.get("rosters") or []:
        players = side.get("roster") or []
        name = lambda p: str((p.get("athlete") or {}).get("displayName") or "")  # noqa: E731
        teams.append({"team": str((side.get("team") or {}).get("displayName") or ""),
                      "xi": [name(p) for p in players if p.get("starter")],
                      "bench": [name(p) for p in players if not p.get("starter")]})
    return teams if any(t["xi"] for t in teams) else []


def _uefa_names(team: dict) -> tuple[str, list[str]]:
    main = str(team.get("internationalName") or "")
    tr = team.get("translations") or {}
    alt = [str((tr.get(key) or {}).get("EN") or "") for key in ("displayOfficialName",
                                                                "displayName")]
    return main, [a for a in dict.fromkeys(alt) if a and a != main]


def uefa_fixtures(day: date, *, get: Get = get_json) -> list[dict]:
    doc = get(f"{UEFA_BASE}?fromDate={day - timedelta(days=1):%Y-%m-%d}&toDate={day:%Y-%m-%d}"
              "&offset=0&limit=100&order=ASC") or []
    out = []
    for m in doc:
        league = UEFA_SENIOR.get(str((m.get("competition") or {}).get("id")))
        kickoff = _utc(str((m.get("kickOffTime") or {}).get("dateTime"))).astimezone(BJ)
        if league is None or kickoff.date() != day:
            continue
        home, home_alt = _uefa_names(m.get("homeTeam") or {})
        away, away_alt = _uefa_names(m.get("awayTeam") or {})
        out.append({"fixture_id": str(m["id"]), "home": home, "away": away, "league": league,
                    "kickoff": kickoff, "home_alt": home_alt, "away_alt": away_alt})
    return out


def uefa_lineups(fixture_id: str, *, get: Get = get_json) -> list[dict]:
    doc = get(f"{UEFA_BASE}/{fixture_id}/lineups") or {}
    if doc.get("lineupStatus") == "NOT_AVAILABLE":
        return []
    name = lambda p: str((p.get("player") or {}).get("internationalName") or "")  # noqa: E731
    teams = [{"team": str(((doc.get(side) or {}).get("team") or {}).get("internationalName") or ""),
              "xi": [name(p) for p in (doc.get(side) or {}).get("field") or []],
              "bench": [name(p) for p in (doc.get(side) or {}).get("bench") or []]}
             for side in ("homeTeam", "awayTeam")]
    return teams if any(t["xi"] for t in teams) else []


def default_sources(*, api_football: tuple[Callable, Callable] | None) -> list[LineupSource]:
    """欧战先问欧足联（它的板上只有欧战，联赛场自然落到下一家）→ 公开赛事接口 → API-Football。"""
    sources = [LineupSource("欧足联", uefa_fixtures, uefa_lineups),
               LineupSource("公开赛事接口", public_fixtures, public_lineups)]
    if api_football is not None:
        sources.append(LineupSource("API-Football", *api_football))
    return sources
