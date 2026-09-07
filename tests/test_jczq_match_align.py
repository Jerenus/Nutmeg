from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from nutmeg.domain.fixtures import Fixture, FixtureStatus
from nutmeg.domain.jczq_daily import JczqDailyMatch
from nutmeg.services.jczq_match_align import (
    MatchAligner,
    load_alignment_team_aliases,
    load_league_aliases,
    load_team_aliases,
)


def _jczq_match(
    *,
    match_no: str = "周六001",
    league: str = "英超",
    home: str = "阿森纳",
    away: str = "热刺",
    match_date: str = "2026-05-17",
    match_time: str = "22:00",
) -> JczqDailyMatch:
    return JczqDailyMatch(
        match_no=match_no,
        match_date=match_date,
        match_time=match_time,
        league=league,
        home_team=home,
        away_team=away,
        status="售卖中",
        hot_direction="主胜",
        role="—",
        confidence_note="",
    )


def _af_fixture(
    *,
    fixture_id: str = "1379305",
    home: str = "Arsenal",
    away: str = "Tottenham",
    league_id: int = 39,
) -> Fixture:
    return Fixture(
        fixture_id=fixture_id,
        league_code="epl",
        provider_league_id=league_id,
        season=2025,
        kickoff_at=datetime(2026, 5, 17, 14, 0, tzinfo=UTC),
        home_team_id=42,
        away_team_id=47,
        home_team=home,
        away_team=away,
        source="api-football",
        status=FixtureStatus.SCHEDULED,
    )


def test_load_aliases_seed_values() -> None:
    leagues = load_league_aliases()
    assert leagues["英超"] == 39
    assert leagues["德甲"] == 78
    assert leagues["法甲"] == 61

    teams = load_team_aliases()
    assert teams["英超"]["阿森纳"] == "Arsenal"
    assert teams["西甲"]["皇马"] == "Real Madrid"


def test_conflict_engine_leagues_cover_current_season_teams() -> None:
    """The 5 conflict-engine leagues must carry full 2025-26 team coverage so
    the 500.com model side (build_model_identity → soccerdata) resolves every
    fixture. Each team's English value is the soccerdata(understat) name —
    verified live to resolve. A handful of key newly-added 体彩-abbreviation
    keys and name-corrected values are spot-asserted here."""
    teams = load_team_aliases()

    # 英超 — 体彩 abbreviations + understat-correct names.
    assert teams["英超"]["布伦特"] == "Brentford"
    assert teams["英超"]["西汉姆联"] == "West Ham"
    assert teams["英超"]["诺丁汉"] == "Nottingham Forest"
    assert teams["英超"]["纽卡斯尔"] == "Newcastle United"
    assert teams["英超"]["狼队"] == "Wolverhampton Wanderers"

    # 西甲 — 巴伦西亚/比利亚雷 abbreviations; 奥维耶多 → Real Oviedo.
    assert teams["西甲"]["巴伦西亚"] == "Valencia"
    assert teams["西甲"]["比利亚雷"] == "Villarreal"
    assert teams["西甲"]["奥维耶多"] == "Real Oviedo"

    # 意甲 — understat names: Roma / Verona / Parma Calcio 1913.
    assert teams["意甲"]["罗马"] == "Roma"
    assert teams["意甲"]["维罗纳"] == "Verona"
    assert teams["意甲"]["帕尔马"] == "Parma Calcio 1913"

    # 法甲 — 巴黎圣曼/斯特拉斯 abbreviations; 布雷斯特 → Brest.
    assert teams["法甲"]["巴黎圣曼"] == "Paris Saint Germain"
    assert teams["法甲"]["斯特拉斯"] == "Strasbourg"
    assert teams["法甲"]["布雷斯特"] == "Brest"
    assert teams["法甲"]["南特"] == "Nantes"
    assert teams["法甲"]["梅斯"] == "Metz"
    assert {
        "Auxerre",
        "Monaco",
        "Angers",
        "Brest",
        "Le Havre",
        "Le Mans",
        "Lens",
        "Lille",
        "Lorient",
        "Lyon",
        "Marseille",
        "Nice",
        "Paris FC",
        "Paris Saint Germain",
        "Rennes",
        "Strasbourg",
        "Toulouse",
        "Troyes",
    } <= set(teams["法甲"].values())

    # 德甲 — understat names: Bayern Munich / Wolfsburg / Mainz 05 / FC Cologne.
    assert teams["德甲"]["拜仁慕尼黑"] == "Bayern Munich"
    assert teams["德甲"]["沃夫斯堡"] == "Wolfsburg"
    assert teams["德甲"]["美因茨"] == "Mainz 05"
    assert teams["德甲"]["莱红牛"] == "RasenBallsport Leipzig"
    assert teams["德甲"]["科隆"] == "FC Cologne"

    # Ligue 1 retains Nantes/Metz as historical aliases, so its current roster
    # is asserted as a subset above rather than inferred from distinct count.
    for league, expected in (
        ("英超", 20),
        ("西甲", 20),
        ("意甲", 20),
        ("德甲", 18),
    ):
        distinct_english = set(teams[league].values())
        assert len(distinct_english) == expected, (
            f"{league}: {len(distinct_english)} distinct teams, expected {expected}"
        )


def test_alignment_aliases_cover_every_model_side_board_name() -> None:
    nested = load_team_aliases()
    flat = load_alignment_team_aliases()
    nested_board_names = {
        board_name
        for league_aliases in nested.values()
        for board_name in league_aliases
    }
    assert nested_board_names <= flat.keys()

    same_provider_team = {
        "纽卡素": "纽卡斯尔",
        "纽卡斯尔联": "纽卡斯尔",
        "托特纳姆热刺": "热刺",
        "弗莱堡": "弗赖堡",
        "不来梅": "云达不来梅",
        "莱比锡红牛": "莱比锡",
        "莱红牛": "莱比锡",
        "瓦伦西亚": "巴伦西亚",
        "皇家贝蒂斯": "贝蒂斯",
        "皇家奥维耶多": "奥维耶多",
        "米兰": "AC米兰",
        "布雷斯特29": "布雷斯特",
    }
    for variant, canonical in same_provider_team.items():
        assert flat[variant] == flat[canonical], (variant, canonical)


class _FakeFixtureProvider:
    """Records (league_id, date) calls; returns canned fixtures, no network."""

    def __init__(self, fixtures_by_query: dict[tuple[int, str], list[Fixture]]) -> None:
        self._fixtures_by_query = fixtures_by_query
        self.calls: list[tuple[int, str]] = []

    def fixtures_for(self, *, league_id: int, date: str) -> list[Fixture]:
        self.calls.append((league_id, date))
        return self._fixtures_by_query.get((league_id, date), [])


def test_aligns_jczq_match_to_api_football_fixture() -> None:
    fixture = _af_fixture()
    provider = _FakeFixtureProvider({(39, "2026-05-17"): [fixture]})
    aligner = MatchAligner(fixture_provider=provider)

    result = aligner.align(_jczq_match())

    assert result.matched is True
    assert result.fixture_id == "1379305"
    assert result.fixture is fixture
    assert result.match_no == "周六001"
    assert result.reason is None
    assert provider.calls == [(39, "2026-05-17")]


def test_ligue1_match_aligner_uses_api_football_aliases() -> None:
    payload = json.loads(
        (
            Path(__file__).parent
            / "fixtures/ligue1/api-football-2026-09-06-fixtures.json"
        ).read_text()
    )
    raw = next(row for row in payload["response"] if row["fixture"]["id"] == 1552755)
    fixture = _af_fixture(
        fixture_id=str(raw["fixture"]["id"]),
        home=raw["teams"]["home"]["name"],
        away=raw["teams"]["away"]["name"],
        league_id=61,
    )
    provider = _FakeFixtureProvider({(61, "2026-09-06"): [fixture]})

    result = MatchAligner(fixture_provider=provider).align(
        _jczq_match(
            match_no="周日011",
            league="法甲",
            home="特鲁瓦",
            away="斯特拉斯",
            match_date="2026-09-06",
            match_time="21:00:00",
        )
    )

    assert result.matched is True
    assert result.fixture_id == "1552755"
    assert provider.calls == [(61, "2026-09-06")]


def test_explicit_flat_alias_injection_still_aligns() -> None:
    fixture = _af_fixture(home="Injected Home", away="Injected Away")
    provider = _FakeFixtureProvider({(39, "2026-05-17"): [fixture]})

    result = MatchAligner(
        fixture_provider=provider,
        team_aliases={"阿森纳": "Injected Home", "热刺": "Injected Away"},
    ).align(_jczq_match())

    assert result.matched is True


def test_late_night_match_queried_by_utc_date_not_beijing_date() -> None:
    """A JCZQ '周日' match kicking off 00:00 Beijing on 2026-05-18 actually
    plays at 2026-05-17 16:00 UTC — API-Football files it under 2026-05-17.
    Aligning by the raw Beijing match_date queries the wrong day and misses.
    """
    fixture = _af_fixture()
    provider = _FakeFixtureProvider({(39, "2026-05-17"): [fixture]})
    aligner = MatchAligner(fixture_provider=provider)

    result = aligner.align(
        _jczq_match(match_date="2026-05-18", match_time="00:00:00")
    )

    assert result.matched is True
    assert result.fixture_id == "1379305"
    assert provider.calls == [(39, "2026-05-17")]


def test_unmapped_league_yields_no_signal_and_logs_reason() -> None:
    provider = _FakeFixtureProvider({})
    aligner = MatchAligner(fixture_provider=provider)

    result = aligner.align(_jczq_match(league="火星联赛"))

    assert result.matched is False
    assert result.fixture_id is None
    assert "联赛" in (result.reason or "")
    # An unmapped league must never trigger a fixtures query.
    assert provider.calls == []


def test_unmapped_team_yields_no_signal_never_guesses() -> None:
    fixture = _af_fixture()
    provider = _FakeFixtureProvider({(39, "2026-05-17"): [fixture]})
    aligner = MatchAligner(fixture_provider=provider)

    result = aligner.align(_jczq_match(home="未知队"))

    assert result.matched is False
    assert result.fixture_id is None
    assert "球队" in (result.reason or "")


def test_no_fixture_on_date_yields_no_signal() -> None:
    provider = _FakeFixtureProvider({(39, "2026-05-17"): []})
    aligner = MatchAligner(fixture_provider=provider)

    result = aligner.align(_jczq_match())

    assert result.matched is False
    assert result.fixture_id is None
    assert result.reason is not None


def test_alignment_tolerates_swapped_home_away() -> None:
    # Sporttery occasionally lists the nominal away team as home; the aligner
    # should still match on the team pair and flag the orientation.
    fixture = _af_fixture(home="Tottenham", away="Arsenal")
    provider = _FakeFixtureProvider({(39, "2026-05-17"): [fixture]})
    aligner = MatchAligner(fixture_provider=provider)

    result = aligner.align(_jczq_match())

    assert result.matched is True
    assert result.fixture_id == "1379305"
    assert result.orientation_swapped is True


def test_align_day_returns_one_result_per_match() -> None:
    fixture = _af_fixture()
    provider = _FakeFixtureProvider({(39, "2026-05-17"): [fixture]})
    aligner = MatchAligner(fixture_provider=provider)

    matches = [
        _jczq_match(match_no="周六001"),
        _jczq_match(match_no="周六002", home="未知队"),
    ]
    results = aligner.align_day(matches)

    assert len(results) == 2
    assert results[0].matched is True
    assert results[1].matched is False
    # Same league+date → fixture provider hit once (cached).
    assert provider.calls == [(39, "2026-05-17")]
