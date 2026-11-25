"""首发名单来源（2026-11-23 Jun 定）：公开赛事接口为主、欧足联接口管欧战、API-Football 兜底。
只测解析与顺序；真网络由注入的 get 代替。"""
from __future__ import annotations

from datetime import date, datetime

from nutmeg.data import lineup_sources as ls
from nutmeg.decision.bj_time import BJ


def _event(eid, when, home, away):
    return {"id": eid, "date": when, "season": {"slug": "2026-27-english-premier-league"},
            "competitions": [{"competitors": [
                {"homeAway": "home", "team": {"displayName": home}},
                {"homeAway": "away", "team": {"displayName": away}}]}]}


def test_public_fixtures_cover_both_us_dates_of_a_beijing_day():
    seen: list[str] = []

    def get(url):
        seen.append(url)
        if "dates=20261123" in url:
            return {"events": [_event("401879237", "2026-11-23T20:00Z", "Brentford", "Everton")]}
        return {"events": [_event("401879237", "2026-11-23T20:00Z", "Brentford", "Everton"),
                           _event("401900001", "2026-11-24T12:30Z", "A", "B")]}

    rows = ls.public_fixtures(date(2026, 11, 24), get=get)
    assert [u.split("dates=")[1].split("&")[0] for u in seen] == ["20261123", "20261124"]
    assert all("limit=1000" in u for u in seen)          # 缺省只给 100 场，周末会截断
    assert [r["fixture_id"] for r in rows] == ["401879237", "401900001"]      # 去重
    assert rows[0] == {"fixture_id": "401879237", "home": "Brentford", "away": "Everton",
                       "league": "2026-27-english-premier-league",
                       "kickoff": datetime(2026, 11, 24, 4, 0, tzinfo=BJ)}


def test_public_lineups_split_starters_and_bench():
    def get(url):
        assert url.endswith("summary?event=401879237")
        return {"rosters": [
            {"team": {"displayName": "Brentford"}, "roster": [
                {"starter": True, "athlete": {"displayName": "Caoimhin Kelleher"}},
                {"starter": False, "athlete": {"displayName": "Hakon Valdimarsson"}}]},
            {"team": {"displayName": "Everton"}, "roster": [
                {"starter": True, "athlete": {"displayName": "Jordan Pickford"}}]}]}

    assert ls.public_lineups("401879237", get=get) == [
        {"team": "Brentford", "xi": ["Caoimhin Kelleher"], "bench": ["Hakon Valdimarsson"]},
        {"team": "Everton", "xi": ["Jordan Pickford"], "bench": []}]


def test_public_lineups_before_announcement_are_empty():
    get = lambda url: {"rosters": [{"team": {"displayName": "Brentford"}},     # noqa: E731
                                   {"team": {"displayName": "Everton"}, "roster": []}]}
    assert ls.public_lineups("401879237", get=get) == []


def _uefa(mid, comp, when, home, away, official_home=None):
    return {"id": mid, "kickOffTime": {"dateTime": when},
            "competition": {"id": comp, "metaData": {"name": "x"}},
            "homeTeam": {"internationalName": home,
                         "translations": {"displayOfficialName": {"EN": official_home or home}}},
            "awayTeam": {"internationalName": away, "translations": {}}}


def test_uefa_fixtures_keep_senior_club_and_national_competitions_only():
    seen: list[str] = []

    def get(url):
        seen.append(url)
        return [_uefa("2049879", "2008", "2026-11-24T13:00:00Z", "Arsenal", "B. Dortmund"),
                _uefa("2049627", "1", "2026-11-24T20:00:00Z", "Arsenal", "B. Dortmund"),
                _uefa("2049700", "14", "2026-11-26T17:45:00Z", "Atleti", "Viking",
                      "Atlético de Madrid")]

    rows = ls.uefa_fixtures(date(2026, 11, 25), get=get)
    assert "fromDate=2026-11-24" in seen[0] and "toDate=2026-11-25" in seen[0]
    assert [r["fixture_id"] for r in rows] == ["2049627"]         # 青年联赛同名对阵不要；次日的不要
    assert rows[0]["kickoff"] == datetime(2026, 11, 25, 4, 0, tzinfo=BJ)
    assert rows[0]["league"] == "UEFA Champions League"
    full = ls.uefa_fixtures(date(2026, 11, 27), get=get)
    assert full[0]["home"] == "Atleti" and full[0]["home_alt"] == ["Atlético de Madrid"]


def test_uefa_lineups_only_when_published():
    assert ls.uefa_lineups("1", get=lambda url: {"lineupStatus": "NOT_AVAILABLE"}) == []
    doc = {"lineupStatus": "TACTICAL_AVAILABLE",
           "homeTeam": {"team": {"internationalName": "Shakhtar"},
                        "field": [{"player": {"internationalName": "Dmytro Riznyk"}}],
                        "bench": [{"player": {"internationalName": "Kiril Fesiun"}}]},
           "awayTeam": {"team": {"internationalName": "Sporting CP"},
                        "field": [{"player": {"internationalName": "Rui Silva"}}], "bench": []}}
    assert ls.uefa_lineups("1", get=lambda url: doc) == [
        {"team": "Shakhtar", "xi": ["Dmytro Riznyk"], "bench": ["Kiril Fesiun"]},
        {"team": "Sporting CP", "xi": ["Rui Silva"], "bench": []}]


def test_default_order_is_uefa_then_public_then_api_football():
    names = [s.name for s in ls.default_sources(api_football=(lambda d: [], lambda f: []))]
    assert names == ["欧足联", "公开赛事接口", "API-Football"]
    assert [s.name for s in ls.default_sources(api_football=None)] == ["欧足联", "公开赛事接口"]


def _final(eid, when, home, away, hs, as_, *, done=True):
    ev = _event(eid, when, home, away)
    comp = ev["competitions"][0]
    comp["status"] = {"type": {"completed": done}}
    comp["competitors"][0]["score"] = str(hs)
    comp["competitors"][1]["score"] = str(as_)
    return ev


def test_public_scores_give_the_final_score_only_for_finished_matches():
    def get(url):
        if "dates=20260909" in url:
            return {"events": [_final("1", "2026-09-09T16:45Z", "Barcelona", "Feyenoord", 5, 1),
                               _final("2", "2026-09-09T19:00Z", "A", "B", 1, 0, done=False)]}
        return {"events": []}

    rows = {r["fixture_id"]: r for r in ls.public_scores(date(2026, 9, 10), get=get)}
    assert rows["1"]["ft"] == [5, 1] and rows["1"]["home"] == "Barcelona"
    assert rows["1"]["kickoff"] == datetime(2026, 9, 10, 0, 45, tzinfo=BJ)
    assert rows["2"]["ft"] is None                       # 没踢完的不给比分


def test_public_half_time_reads_the_first_period_of_each_side():
    doc = {"header": {"competitions": [{"competitors": [
        {"homeAway": "away", "linescores": [{"displayValue": "0"}, {"displayValue": "1"}]},
        {"homeAway": "home", "linescores": [{"displayValue": "2"}, {"displayValue": "3"}]}]}]}}
    assert ls.public_half_time("1", get=lambda url: doc) == [2, 0]
    assert ls.public_half_time("1", get=lambda url: {"header": {"competitions": [{}]}}) is None
    assert ls.public_half_time("1", get=lambda url: None) is None
