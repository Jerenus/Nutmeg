from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
RESEARCH_DIR = ROOT / "docs" / "research"
INDEX = RESEARCH_DIR / "INDEX.md"
LIGUE1_ARCHIVE = RESEARCH_DIR / "2026-09-07-ligue-1-ontology-intelligence.md"
START = "<!-- RESEARCH INDEX START -->"
END = "<!-- RESEARCH INDEX END -->"

LIGUE1_TEAM_ESPN_IDS = {
    "fra-auxerre": "172",
    "fra-monaco": "174",
    "fra-angers": "7868",
    "fra-brest": "6997",
    "fra-le-havre": "3236",
    "fra-le-mans": "2697",
    "fra-lens": "175",
    "fra-lille": "166",
    "fra-lorient": "273",
    "fra-lyon": "167",
    "fra-marseille": "176",
    "fra-nice": "2502",
    "fra-paris-fc": "6851",
    "fra-paris-saint-germain": "160",
    "fra-rennes": "169",
    "fra-strasbourg": "180",
    "fra-toulouse": "179",
    "fra-troyes": "170",
}
LIGUE1_TEAM_KEYS = (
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
)


def _harness_block(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    assert text.count(START) == 1
    assert text.count(END) == 1
    return text.split(START, 1)[1].split(END, 1)[0].strip()


def test_gpt_and_claude_share_one_research_discovery_contract() -> None:
    agents = _harness_block(ROOT / "AGENTS.md")
    claude = _harness_block(ROOT / "CLAUDE.md")
    assert agents == claude
    assert "docs/research/INDEX.md" in agents


def test_index_registers_every_research_archive() -> None:
    text = INDEX.read_text(encoding="utf-8")
    archives = sorted(
        path for path in RESEARCH_DIR.glob("*.md") if path.name != INDEX.name
    )
    assert archives
    for archive in archives:
        assert f"]({archive.name})" in text, archive.name


def test_index_local_markdown_links_resolve() -> None:
    text = INDEX.read_text(encoding="utf-8")
    targets = re.findall(r"\[[^]]+\]\(([^)]+\.md)\)", text)
    assert targets
    for target in targets:
        assert (INDEX.parent / target).resolve().is_file(), target


def test_index_defines_authority_status_and_correction_contracts() -> None:
    text = INDEX.read_text(encoding="utf-8")
    for required in (
        "live decision store",
        "`active`",
        "`time-bounded`",
        "`historical`",
        "`superseded`",
        "decision-profile",
        "decision-entities-sync",
        "chat memory",
    ):
        assert required in text


def test_ligue1_archive_has_complete_ontology_contract() -> None:
    assert LIGUE1_ARCHIVE.is_file(), LIGUE1_ARCHIVE.name
    text = LIGUE1_ARCHIVE.read_text(encoding="utf-8")
    index_rows = [
        line
        for line in INDEX.read_text(encoding="utf-8").splitlines()
        if "](2026-09-07-ligue-1-ontology-intelligence.md)" in line
    ]
    assert len(index_rows) == 1
    assert "`active`" in index_rows[0]
    assert "正式首发" in index_rows[0] and "转会" in index_rows[0]

    for heading in (
        "## Authority And Cutoff",
        "## 2026-27 Official Boundary",
        "## 2025-26 League Baseline",
        "## Team Evidence Matrix",
        "## Superseded Historical Note",
        "## Refresh Triggers",
    ):
        assert text.count(heading) == 1, heading

    for literal in (
        "305 场",
        "141 主胜",
        "74 平",
        "90 客胜",
        "863 球",
        "Toulouse n=33",
        "泊松残差历史双向漂移(5/13 -0.10→5/28 +0.05),联赛画像必须 rolling "
        "复核不可静态引用",
        "memory jczq-5-28-v2-4 R25",
        "2026-05-28",
        "2026-07-07",
        "具体比赛窗口必须重新采集",
    ):
        assert literal in text, literal

    for team_id, espn_id in LIGUE1_TEAM_ESPN_IDS.items():
        heading = f"### `{team_id}`"
        assert text.count(heading) == 1, team_id
        start = text.index(heading)
        next_team = text.find("\n### `", start + len(heading))
        refresh = text.find("\n## Refresh Triggers", start + len(heading))
        candidates = [end for end in (next_team, refresh) if end != -1]
        end = min(candidates) if candidates else len(text)
        section = text[start:end]

        assert f"ESPN team ID `{espn_id}`" in section, team_id
        for index, key in enumerate(LIGUE1_TEAM_KEYS):
            key_heading = f"#### `{key}`"
            assert section.count(key_heading) == 1, (team_id, key)
            key_start = section.index(key_heading)
            if index + 1 < len(LIGUE1_TEAM_KEYS):
                key_end = section.index(
                    f"#### `{LIGUE1_TEAM_KEYS[index + 1]}`", key_start
                )
            else:
                key_end = len(section)
            assert "https://" in section[key_start:key_end], (team_id, key)

        formations = re.search(
            r"Formations: R1=([^;\n]+); R2=([^;\n]+); R3=([^\n]+)", section
        )
        assert formations and all(value.strip() for value in formations.groups()), team_id
        overlaps = re.search(
            r"Adjacent overlap: R1->R2=(\d+)/11; R2->R3=(\d+)/11", section
        )
        assert overlaps and all(0 <= int(value) <= 11 for value in overlaps.groups()), team_id
        repeated = re.search(r"Repeated starters \(>=2/3\): ([^\n]+)", section)
        assert repeated and repeated.group(1).strip() not in {"", "none"}, team_id
        assert "Latest XI evidence: https://" in section, team_id
        assert "Refresh trigger:" in section, team_id

    for team_id in ("fra-le-mans", "fra-troyes"):
        start = text.index(f"### `{team_id}`")
        end = text.find("\n### `", start + 1)
        section = text[start:] if end == -1 else text[start:end]
        assert "Ligue 2" in section, team_id
