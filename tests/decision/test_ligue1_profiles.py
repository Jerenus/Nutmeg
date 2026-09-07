from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from nutmeg.decision.entities import (
    load_seed_entities,
    load_team_alias_table,
    resolve_team,
)
from nutmeg.decision.identity import norm_team

LIGUE1_TEAMS = {
    "fra-auxerre": ("欧塞尔", "Auxerre"),
    "fra-monaco": ("摩纳哥", "AS Monaco"),
    "fra-angers": ("昂热", "Angers"),
    "fra-brest": ("布雷斯特", "Brest"),
    "fra-le-havre": ("勒阿弗尔", "Le Havre AC"),
    "fra-le-mans": ("勒芒", "Le Mans"),
    "fra-lens": ("朗斯", "Lens"),
    "fra-lille": ("里尔", "Lille"),
    "fra-lorient": ("洛里昂", "Lorient"),
    "fra-lyon": ("里昂", "Lyon"),
    "fra-marseille": ("马赛", "Marseille"),
    "fra-nice": ("尼斯", "Nice"),
    "fra-paris-fc": ("巴黎FC", "Paris FC"),
    "fra-paris-saint-germain": ("巴黎圣日耳曼", "Paris Saint-Germain"),
    "fra-rennes": ("雷恩", "Rennes"),
    "fra-strasbourg": ("斯特拉斯堡", "Strasbourg"),
    "fra-toulouse": ("图卢兹", "Toulouse"),
    "fra-troyes": ("特鲁瓦", "Troyes"),
}

LEAGUE_KEYS = {
    "season_format_2026_27",
    "result_baseline_2025_26",
    "goal_regime_2025_26",
    "home_away_regime_2025_26",
    "schedule_congestion_2026_27",
    "promoted_context_2026_27",
}

TEAM_KEYS = {
    "strength_baseline_2026_27",
    "coach_system_2026_27",
    "squad_spine_2026_27",
    "attack_profile_2026_27",
    "defence_profile_2026_27",
    "home_away_profile_2025_26",
    "summer_window_2026",
    "availability_2026_09_07",
    "cohesion_2026_09_07",
    "starting_xi_continuity_2026_09_07",
    "watchlist_2026_09_07",
}

DYNAMIC_TEAM_KEYS = {
    "summer_window_2026",
    "availability_2026_09_07",
    "cohesion_2026_09_07",
    "starting_xi_continuity_2026_09_07",
    "watchlist_2026_09_07",
}

ENTITY_ALIASES = {
    "fra-auxerre": {"欧塞尔", "Auxerre", "AJ Auxerre"},
    "fra-monaco": {"摩纳哥", "Monaco", "AS Monaco"},
    "fra-angers": {"昂热", "Angers", "Angers SCO"},
    "fra-brest": {"布雷斯特", "布雷斯特29", "Brest", "Stade Brestois 29"},
    "fra-le-havre": {"勒阿弗尔", "阿弗尔", "Le Havre", "Le Havre AC"},
    "fra-le-mans": {"勒芒", "Le Mans", "Le Mans FC"},
    "fra-lens": {"朗斯", "Lens", "RC Lens"},
    "fra-lille": {"里尔", "Lille", "LOSC Lille"},
    "fra-lorient": {"洛里昂", "Lorient", "FC Lorient"},
    "fra-lyon": {"里昂", "Lyon", "Olympique Lyonnais"},
    "fra-marseille": {"马赛", "Marseille", "Olympique de Marseille"},
    "fra-nice": {"尼斯", "Nice", "OGC Nice"},
    "fra-paris-fc": {"巴黎FC", "巴黎 FC", "Paris FC"},
    "fra-paris-saint-germain": {
        "巴黎圣日耳曼",
        "巴黎圣曼",
        "日尔曼",
        "巴黎",
        "PSG",
        "Paris Saint-Germain",
        "Paris Saint Germain",
    },
    "fra-rennes": {"雷恩", "Rennes", "Stade Rennais"},
    "fra-strasbourg": {
        "斯特拉斯堡",
        "斯特拉斯",
        "斯特堡",
        "Strasbourg",
        "RC Strasbourg Alsace",
    },
    "fra-toulouse": {"图卢兹", "Toulouse", "Toulouse FC"},
    "fra-troyes": {"特鲁瓦", "Troyes", "ESTAC Troyes"},
}


def _note_map(entity) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for note in entity.profile_notes:
        grouped.setdefault(note["key"], []).append(note)
    return grouped


def test_ligue1_league_profile_is_current_and_evidenced() -> None:
    _, leagues = load_seed_entities()
    league = {item.league_id: item for item in leagues}["fra-ligue1"]
    notes = _note_map(league)

    assert league.season == "2026-27"
    assert (league.name_zh, league.name_en, league.country) == (
        "法甲",
        "Ligue 1",
        "France",
    )
    assert {"法国甲级联赛"} <= set(league.aliases)
    assert LEAGUE_KEYS <= notes.keys()
    assert all(len(notes[key]) == 1 for key in LEAGUE_KEYS)
    for key in LEAGUE_KEYS:
        note = notes[key][0]
        assert note["note"].strip()
        assert note["evidence"].strip()
        date.fromisoformat(note["at"])
    tombstone = notes["goal_residual_drift"]
    assert len(tombstone) == 1
    assert "superseded" in tombstone[0]["note"].casefold()
    assert "2026-09-07-ligue-1-ontology-intelligence.md" in tombstone[0]["evidence"]


def test_ligue1_membership_is_exact_and_aliases_are_unambiguous() -> None:
    teams, _ = load_seed_entities()
    member_rows = [
        team for team in teams if "fra-ligue1" in team.competition_ids
    ]
    assert len(member_rows) == 18
    members = {team.team_id: team for team in member_rows}

    assert set(members) == set(LIGUE1_TEAMS)
    assert len({team.name_en.casefold() for team in members.values()}) == 18
    for team_id, (name_zh, name_en) in LIGUE1_TEAMS.items():
        team = members[team_id]
        assert (team.name_zh, team.name_en) == (name_zh, name_en)
        assert team.competition_ids == ["fra-ligue1"]

    table = load_team_alias_table()
    for team_id, aliases in ENTITY_ALIASES.items():
        for alias in aliases:
            assert resolve_team(alias, table) == team_id
    assert resolve_team("巴黎", table) == "fra-paris-saint-germain"
    assert resolve_team("巴黎FC", table) == "fra-paris-fc"
    assert "fra-ligue1" not in next(
        team.competition_ids for team in teams if team.team_id == "fra-nantes"
    )
    assert "fra-ligue1" not in next(
        team.competition_ids for team in teams if team.team_id == "fra-metz"
    )


def test_seed_team_aliases_are_globally_unambiguous() -> None:
    teams, _ = load_seed_entities()
    owners: dict[str, set[str]] = {}
    for team in teams:
        for alias in (team.name_zh, team.name_en, *team.aliases):
            normalized = norm_team(alias)
            if normalized:
                owners.setdefault(normalized, set()).add(team.team_id)

    conflicts = {
        alias: sorted(team_ids)
        for alias, team_ids in owners.items()
        if len(team_ids) > 1
    }
    assert conflicts == {}


def _assert_team_profiles(team_ids: set[str]) -> None:
    teams, _ = load_seed_entities()
    by_id = {team.team_id: team for team in teams}
    for team_id in team_ids:
        notes = _note_map(by_id[team_id])
        assert TEAM_KEYS <= notes.keys(), team_id
        assert all(len(notes[key]) == 1 for key in TEAM_KEYS), team_id
        for key in TEAM_KEYS:
            note = notes[key][0]
            assert note["note"].strip(), (team_id, key)
            evidence = note["evidence"].strip()
            assert evidence, (team_id, key)
            assert "综合判断" not in evidence, (team_id, key)
            assert "https://" in evidence or "docs/research/" in evidence, (
                team_id,
                key,
            )
            date.fromisoformat(note["at"])
        for key in DYNAMIC_TEAM_KEYS:
            assert notes[key][0]["at"] == "2026-09-07", (team_id, key)


def test_ligue1_profiles_auxerre_through_le_mans() -> None:
    _assert_team_profiles(
        {
            "fra-auxerre",
            "fra-monaco",
            "fra-angers",
            "fra-brest",
            "fra-le-havre",
            "fra-le-mans",
        }
    )


def test_ligue1_profiles_lens_through_nice() -> None:
    _assert_team_profiles(
        {
            "fra-lens",
            "fra-lille",
            "fra-lorient",
            "fra-lyon",
            "fra-marseille",
            "fra-nice",
        }
    )


def test_ligue1_profiles_paris_fc_through_troyes() -> None:
    _assert_team_profiles(
        {
            "fra-paris-fc",
            "fra-paris-saint-germain",
            "fra-rennes",
            "fra-strasbourg",
            "fra-toulouse",
            "fra-troyes",
        }
    )


def test_every_ligue1_note_has_evidence_and_iso_date() -> None:
    teams, leagues = load_seed_entities()
    members = [team for team in teams if "fra-ligue1" in team.competition_ids]
    league = next(item for item in leagues if item.league_id == "fra-ligue1")
    for entity in [league, *members]:
        for note in entity.profile_notes:
            assert str(note.get("key") or "").strip(), (entity.id, note)
            assert str(note.get("note") or "").strip(), (entity.id, note)
            evidence = str(note.get("evidence") or "").strip()
            assert evidence, (entity.id, note)
            assert "综合判断" not in evidence, (entity.id, note)
            assert "https://" in evidence or "docs/research/" in evidence, (
                entity.id,
                note,
            )
            date.fromisoformat(str(note.get("at") or ""))
    for team in members:
        notes = _note_map(team)
        for key in TEAM_KEYS & DYNAMIC_TEAM_KEYS:
            assert notes[key][0]["at"] == "2026-09-07"
    tombstones = _note_map(league)["goal_residual_drift"]
    assert len(tombstones) == 1
    assert "superseded" in tombstones[0]["note"].casefold()


def test_ligue1_board_profile_reads_team_knowledge(tmp_path) -> None:
    from nutmeg.decision.entities import profiles_for_board, sync_entities
    from nutmeg.decision.store import DecisionStore

    store = DecisionStore(tmp_path / "decision")
    sync_entities(store)
    payload = profiles_for_board(
        store,
        ["法甲"],
        ["特鲁瓦", "斯特拉斯", "马赛", "巴黎FC", "洛里昂", "勒芒"],
    )
    assert {row["team_id"] for row in payload["teams"]} == {
        "fra-troyes",
        "fra-strasbourg",
        "fra-marseille",
        "fra-paris-fc",
        "fra-lorient",
        "fra-le-mans",
    }
    assert all(len(row["profile_notes"]) >= 11 for row in payload["teams"])


def test_ligue1_seed_urls_are_registered_in_research_archive() -> None:
    archive = (
        Path(__file__).parents[2]
        / "docs/research/2026-09-07-ligue-1-ontology-intelligence.md"
    ).read_text(encoding="utf-8")
    registered_urls = set(re.findall(r"https://[^\s;)]+", archive))
    teams, leagues = load_seed_entities()
    members = [team for team in teams if "fra-ligue1" in team.competition_ids]
    league = next(item for item in leagues if item.league_id == "fra-ligue1")

    for entity in [league, *members]:
        for note in entity.profile_notes:
            evidence_urls = re.findall(r"https://[^\s;]+", note["evidence"])
            for url in evidence_urls:
                assert url in registered_urls, (entity.id, note["key"], url)
