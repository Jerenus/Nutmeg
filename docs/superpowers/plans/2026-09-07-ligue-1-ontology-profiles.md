# 2026-27 Ligue 1 Ontology Profiles Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Populate Nutmeg's native decision ontology with one evidence-backed 2026-27 Ligue 1 profile and complete, comparable profiles for the official 18 clubs.

**Architecture:** Keep `decision_entities_seed.json` as the curated entity source, preserve research evidence in one indexed archive, and sync through the existing `League` / `Team.profile_notes` contracts. Entity aliases resolve canonical Team IDs; the flat and league-nested provider maps remain separately tested at their real consumers. No schema, scoring, probability, or betting behavior changes.

**Tech Stack:** JSON entity seeds, Markdown research archive, ESPN/LFP/API-Football evidence, existing Python 3.12 domain objects, Typer CLI, jq, pytest via `uv run`.

**Design Spec:** `docs/superpowers/specs/2026-09-07-ligue-1-ontology-profiles-design.md`

---

## Scope And Worktree Contract

Work only in `/private/tmp/nutmeg-ligue1-ontology` on branch
`feat/ligue1-ontology-profiles`. The main worktree contains unrelated Operator Workbench changes and the
three protected user files; do not edit, stage, or commit anything there.

The production decision store remains under
`/Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision`. Do not point a write command at it until Task 10.
All earlier sync and replay work uses a temporary output directory. Runtime data is never committed.

## File Structure

- Modify: `nutmeg/data/decision_entities_seed.json` - `fra-ligue1` and its 18 Team objects.
- Modify: `nutmeg/data/jczq_club_team_aliases.json` - flat API-Football team names.
- Modify: `nutmeg/data/jczq_team_aliases.json` - league-nested model-side names.
- Modify: `nutmeg/services/jczq_match_align.py` - make `MatchAligner` consume flat API-Football
  aliases while retaining the nested loader for model identity.
- Create: `docs/research/2026-09-07-ligue-1-ontology-intelligence.md` - full evidence matrix,
  superseded-note archive, limitations, and refresh triggers.
- Modify: `docs/research/INDEX.md` - register the new archive as `active`.
- Create: `tests/decision/test_ligue1_profiles.py` - Ligue 1 membership, profile, evidence, alias,
  idempotency, and board-read contracts.
- Modify: `tests/decision/test_research_index.py` - require the Ligue 1 archive structure.
- Modify: `tests/test_jczq_apifootball_odds.py` - flat alias and API-Football fixture alignment.
- Modify: `tests/test_jczq_match_align.py` - historical-alias-safe roster assertion and aligner coverage.
- Modify: `tests/test_fcom500.py` - nested alias model-identity coverage.
- Modify: `tests/decision/test_sense.py` - JCZQ Team ID replay unit contract.
- Modify: `tests/decision/test_zucai_sense.py` - Zucai Team ID replay unit contract.
- Create: `tests/fixtures/ligue1/api-football-2026-09-06-fixtures.json` - archived provider names
  and fixture IDs 1552755/1552751.
- Create: `tests/fixtures/ligue1/api-football-team-search-2026-09-07.json` - archived provider IDs
  and exact names for Paris FC, Lorient, Le Mans, and Troyes.
- Create: `tests/fixtures/ligue1/jczq-2026-09-06-sporttery.json` - archived Troyes and Paris FC rows.
- Create: `tests/fixtures/ligue1/jczq-2026-08-22-sporttery.json` - archived Nice/Lorient row.
- Create: `tests/fixtures/ligue1/zucai-26114-issue.json` - archived Rennes/Le Mans issue row.
- Create: `tests/fixtures/ligue1/zucai-26114-odds.json` - archived revision odds for row 13.

The only production-module change is the deterministic alias-source correction in `MatchAligner`.
API-Football's `Estac Troyes` and the model side's `Troyes` prove that the previous shared consumption is
invalid; no decision or probability logic changes.

## Fixed Contracts

```python
LIGUE1_TEAM_IDS = {
    "fra-auxerre", "fra-monaco", "fra-angers", "fra-brest", "fra-le-havre",
    "fra-le-mans", "fra-lens", "fra-lille", "fra-lorient", "fra-lyon",
    "fra-marseille", "fra-nice", "fra-paris-fc",
    "fra-paris-saint-germain", "fra-rennes", "fra-strasbourg",
    "fra-toulouse", "fra-troyes",
}

LIGUE1_TEAMS = {
    "fra-auxerre": ("欧塞尔", "Auxerre", "172"),
    "fra-monaco": ("摩纳哥", "AS Monaco", "174"),
    "fra-angers": ("昂热", "Angers", "7868"),
    "fra-brest": ("布雷斯特", "Brest", "6997"),
    "fra-le-havre": ("勒阿弗尔", "Le Havre AC", "3236"),
    "fra-le-mans": ("勒芒", "Le Mans", "2697"),
    "fra-lens": ("朗斯", "Lens", "175"),
    "fra-lille": ("里尔", "Lille", "166"),
    "fra-lorient": ("洛里昂", "Lorient", "273"),
    "fra-lyon": ("里昂", "Lyon", "167"),
    "fra-marseille": ("马赛", "Marseille", "176"),
    "fra-nice": ("尼斯", "Nice", "2502"),
    "fra-paris-fc": ("巴黎FC", "Paris FC", "6851"),
    "fra-paris-saint-germain": ("巴黎圣日耳曼", "Paris Saint-Germain", "160"),
    "fra-rennes": ("雷恩", "Rennes", "169"),
    "fra-strasbourg": ("斯特拉斯堡", "Strasbourg", "180"),
    "fra-toulouse": ("图卢兹", "Toulouse", "179"),
    "fra-troyes": ("特鲁瓦", "Troyes", "170"),
}

LEAGUE_KEYS = {
    "season_format_2026_27", "result_baseline_2025_26",
    "goal_regime_2025_26", "home_away_regime_2025_26",
    "schedule_congestion_2026_27", "promoted_context_2026_27",
}

TEAM_KEYS = {
    "strength_baseline_2026_27", "coach_system_2026_27",
    "squad_spine_2026_27", "attack_profile_2026_27",
    "defence_profile_2026_27", "home_away_profile_2025_26",
    "summer_window_2026", "availability_2026_09_07",
    "cohesion_2026_09_07", "starting_xi_continuity_2026_09_07",
    "watchlist_2026_09_07",
}
```

The 2026-27 feed contains 18 teams and the first three rounds contain 27 full-time events. Before Task 1,
commit this approved spec revision and this plan with
`git commit -m "docs(decision): plan Ligue 1 ontology profiles"`; all later clean-tree checkpoints assume
that planning commit exists.

---

### Task 1: Freeze Sources And Build The Indexed Evidence Archive

**Files:**
- Create: `docs/research/2026-09-07-ligue-1-ontology-intelligence.md`
- Modify: `docs/research/INDEX.md`
- Modify: `tests/decision/test_research_index.py`

- [ ] **Step 1: Add the failing archive contract**

Append this test. It deliberately checks content inside every Team section, not only headings, so an empty
archive shell cannot satisfy the RED gate:

```python
def test_ligue1_archive_has_complete_ontology_contract() -> None:
    archive = RESEARCH_DIR / "2026-09-07-ligue-1-ontology-intelligence.md"
    text = archive.read_text(encoding="utf-8")
    index_row = next(
        line for line in INDEX.read_text(encoding="utf-8").splitlines()
        if "](2026-09-07-ligue-1-ontology-intelligence.md)" in line
    )
    assert "`active`" in index_row
    assert "正式首发" in index_row and "转会" in index_row
    for heading in (
        "## Authority And Cutoff",
        "## 2026-27 Official Boundary",
        "## 2025-26 League Baseline",
        "## Team Evidence Matrix",
        "## Superseded Historical Note",
        "## Refresh Triggers",
    ):
        assert heading in text
    team_keys = {
        "strength_baseline_2026_27", "coach_system_2026_27",
        "squad_spine_2026_27", "attack_profile_2026_27",
        "defence_profile_2026_27", "home_away_profile_2025_26",
        "summer_window_2026", "availability_2026_09_07",
        "cohesion_2026_09_07", "starting_xi_continuity_2026_09_07",
        "watchlist_2026_09_07",
    }
    team_ids = (
        "fra-auxerre", "fra-monaco", "fra-angers", "fra-brest", "fra-le-havre",
        "fra-le-mans", "fra-lens", "fra-lille", "fra-lorient", "fra-lyon",
        "fra-marseille", "fra-nice", "fra-paris-fc",
        "fra-paris-saint-germain", "fra-rennes", "fra-strasbourg",
        "fra-toulouse", "fra-troyes",
    )
    espn_ids = (
        "172", "174", "7868", "6997", "3236", "2697", "175", "166", "273",
        "167", "176", "2502", "6851", "160", "169", "180", "179", "170",
    )
    for team_id, espn_id in zip(team_ids, espn_ids, strict=True):
        start = text.index(f"### `{team_id}`")
        end = text.find("\n### `", start + 1)
        section = text[start:] if end == -1 else text[start:end]
        assert all(f"`{key}`" in section for key in team_keys), team_id
        assert f"ESPN team ID `{espn_id}`" in section, team_id
        assert "https://" in section, team_id
        assert "formation" in section.casefold(), team_id
        assert "overlap" in section.casefold(), team_id
        assert "刷新" in section, team_id
    for literal in (
        "305", "141", "74", "90", "863", "n=33", "Ligue 2",
        "泊松残差历史双向漂移(5/13 -0.10→5/28 +0.05),联赛画像必须 rolling 复核不可静态引用",
        "memory jczq-5-28-v2-4 R25", "2026-05-28", "2026-07-07",
    ):
        assert literal in text
```

- [ ] **Step 2: Run the test and verify RED**

Run:

```bash
uv run pytest tests/decision/test_research_index.py::test_ligue1_archive_has_complete_ontology_contract -q
```

Expected: FAIL because the archive does not exist.

- [ ] **Step 3: Reconfirm the official boundary and completed samples**

Run:

```bash
curl -L --max-time 30 -s 'https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams?season=2026' | jq '{count:(.sports[0].leagues[0].teams|length),teams:[.sports[0].leagues[0].teams[].team|[.id,.displayName,.shortDisplayName,.slug]]}'
curl -L --max-time 30 -s 'https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026' | jq '{count:(.children[0].standings.entries|length),names:[.children[0].standings.entries[].team.displayName]}'
curl -L --max-time 30 -s 'https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard?dates=20260801-20260907&limit=100' | jq '{count:(.events|length),statuses:([.events[].status.type.name]|unique)}'
curl -L --max-time 30 -s 'https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard?dates=20250801-20260630&limit=500' | jq '[.events[]|select(.status.type.completed==true)|.competitions[0]]|{matches:length,home_wins:map(select((.competitors[]|select(.homeAway=="home")|.winner)==true))|length,draws:map(select(all(.competitors[];.winner==false)))|length,away_wins:map(select((.competitors[]|select(.homeAway=="away")|.winner)==true))|length,goals:[.[]|.competitors[].score|tonumber]|add}'
```

Expected: `18`, `18`, `27` with only `STATUS_FULL_TIME`, then
`305 / 141 / 74 / 90 / 863`. Verify the 18-team boundary on the official LFP competition page
`https://ligue1.com/en/competitions/ligue1mcdonalds` and record its retrieval date.

- [ ] **Step 4: Collect the 27 summary payloads and deterministic lineup facts**

Use every event ID returned in Step 3 with:

```bash
curl -L --max-time 30 -s 'https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876471' | jq '[.rosters[]|{team:.team.displayName,formation,starters:[.roster[]|select(.starter==true)|.athlete.displayName]}]'
```

For each club record all three formations, each adjacent-match starting-XI overlap, players who started at
least two matches, and exactly which latest XI proves availability. Do not infer an injury reason from absence.

- [ ] **Step 5: Write the League sections, authority ledger, and superseded-note archive**

Write the six League subjects with their exact sample counts and URLs, plus the old note/evidence/date
verbatim. Run the test again and confirm it still fails on the first absent Team section; this proves the
remaining contract is active rather than satisfied by headings.

- [ ] **Step 6: Write the 18 Team evidence sections in three six-team cohorts**

Each section is headed exactly `### \`<team_id>\`` and must include all 11 fixed keys, a source URL beside
each fact group, prior league/sample, current coach, three observed formations, adjacent-XI overlap counts,
repeated starters, the latest-XI availability boundary, and a named refresh trigger. After each six-team
cohort, run the parameterized archive contract and confirm failures move only to the not-yet-written cohort.

The complete archive must include:

- the six League subjects and their locatable evidence;
- one row per Team with prior division/rank/points/goal difference, home/away sample, current coach and
  three observed formations, repeated starters, attack and defence facts, confirmed summer changes,
  latest-XI availability boundary, overlap counts, and a named refresh trigger;
- explicit `n=33` handling for Toulouse's prior Ligue 1 sample;
- explicit Ligue 2 labels for Le Mans and Troyes;
- the old `goal_residual_drift` note verbatim with its original evidence/date and a statement that R25/
  Poisson was retired on 2026-07-07;
- source URLs beside each fact group, never a single generic bibliography.

Add one `active` row under “League And Team Ontology Archives” in `docs/research/INDEX.md` with the scope,
use, limitations, and refresh triggers.

- [ ] **Step 7: Run the research tests and commit**

Run:

```bash
uv run pytest tests/decision/test_research_index.py -q
git diff --check
```

Expected: all research-index tests PASS and no whitespace errors.

Commit:

```bash
git add docs/research/2026-09-07-ligue-1-ontology-intelligence.md docs/research/INDEX.md tests/decision/test_research_index.py
git commit -m "docs(research): establish Ligue 1 ontology evidence"
```

---

### Task 2: Replace The Stale League Profile With The Current Contract

**Files:**
- Create: `tests/decision/test_ligue1_profiles.py`
- Modify: `nutmeg/data/decision_entities_seed.json`

- [ ] **Step 1: Add the failing League contract test**

Create the test module with `LEAGUE_KEYS` from “Fixed Contracts” and:

```python
from datetime import date

from nutmeg.decision.entities import load_seed_entities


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
    assert LEAGUE_KEYS <= notes.keys()
    assert all(len(notes[key]) == 1 for key in LEAGUE_KEYS)
    for key in LEAGUE_KEYS:
        note = notes[key][0]
        assert note["note"].strip()
        assert note["evidence"].strip()
        date.fromisoformat(note["at"])
    tombstone = notes["goal_residual_drift"][0]
    assert "superseded" in tombstone["note"].casefold()
    assert "2026-09-07-ligue-1-ontology-intelligence.md" in tombstone["evidence"]
```

- [ ] **Step 2: Run the test and verify RED**

Run:

```bash
uv run pytest tests/decision/test_ligue1_profiles.py::test_ligue1_league_profile_is_current_and_evidenced -q
```

Expected: FAIL because `season` is empty and the six keys are absent.

- [ ] **Step 3: Update only the `fra-ligue1` League object**

Set `season` to `2026-27`, add the six fixed notes from the research archive, and replace
`goal_residual_drift` with a dated superseded tombstone pointing to the archive. Preserve its historical text
inside the archive rather than claiming that merge retains revisions.

- [ ] **Step 4: Verify GREEN and commit**

Run:

```bash
jq empty nutmeg/data/decision_entities_seed.json
uv run pytest tests/decision/test_ligue1_profiles.py::test_ligue1_league_profile_is_current_and_evidenced tests/decision/test_entities.py -q
```

Expected: PASS.

Commit:

```bash
git add nutmeg/data/decision_entities_seed.json tests/decision/test_ligue1_profiles.py
git commit -m "feat(decision): refresh Ligue 1 league profile"
```

---

### Task 3: Register The Official 18 Team Identities And Entity Aliases

**Files:**
- Modify: `tests/decision/test_ligue1_profiles.py`
- Modify: `nutmeg/data/decision_entities_seed.json`
- Modify: `tests/decision/test_sense.py`
- Modify: `tests/decision/test_zucai_sense.py`
- Create: `tests/fixtures/ligue1/jczq-2026-09-06-sporttery.json`
- Create: `tests/fixtures/ligue1/jczq-2026-08-22-sporttery.json`
- Create: `tests/fixtures/ligue1/zucai-26114-issue.json`
- Create: `tests/fixtures/ligue1/zucai-26114-odds.json`

- [ ] **Step 1: Freeze the three source-faithful board fixtures**

Extract only the complete stored market rows `周日011` and `周日022` from the 2026-09-06 JCZQ snapshot,
`周六025` from the 2026-08-22 snapshot, and row 13 from the 26114 issue/revision-odds pair. Preserve each
source path and captured timestamp in a top-level `_fixture_source` field that the production loader ignores.

- [ ] **Step 2: Add failing membership, alias, and sense replay tests**

Add `LIGUE1_TEAM_IDS` from “Fixed Contracts”, the exact aliases from design spec section 6.1, and:

```python
from nutmeg.decision.entities import load_team_alias_table, resolve_team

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
        "巴黎圣日耳曼", "巴黎圣曼", "日尔曼", "巴黎", "PSG",
        "Paris Saint-Germain", "Paris Saint Germain",
    },
    "fra-rennes": {"雷恩", "Rennes", "Stade Rennais"},
    "fra-strasbourg": {
        "斯特拉斯堡", "斯特拉斯", "斯特堡", "Strasbourg",
        "RC Strasbourg Alsace",
    },
    "fra-toulouse": {"图卢兹", "Toulouse", "Toulouse FC"},
    "fra-troyes": {"特鲁瓦", "Troyes", "ESTAC Troyes"},
}


def test_ligue1_membership_is_exact_and_aliases_are_unambiguous() -> None:
    teams, leagues = load_seed_entities()
    members = {team.team_id: team for team in teams if "fra-ligue1" in team.competition_ids}
    assert set(members) == LIGUE1_TEAM_IDS
    assert len({team.name_en.casefold() for team in members.values()}) == 18
    for team_id, (name_zh, name_en, _) in LIGUE1_TEAMS.items():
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
    league = next(item for item in leagues if item.league_id == "fra-ligue1")
    assert (league.name_zh, league.name_en, league.country) == (
        "法甲", "Ligue 1", "France"
    )
    assert {"法国甲级联赛"} <= set(league.aliases)
```

Also add the three fixture-backed tests shown in Task 8 to `test_sense.py` and `test_zucai_sense.py` now,
before adding the Team objects. They must use the normal resolver and `_default_loader`, not injected aliases.

- [ ] **Step 3: Run the tests and verify RED**

Run:

```bash
uv run pytest tests/decision/test_ligue1_profiles.py::test_ligue1_membership_is_exact_and_aliases_are_unambiguous tests/decision/test_sense.py::test_ligue1_jczq_20260906_replay_resolves_troyes_and_paris_fc tests/decision/test_sense.py::test_ligue1_jczq_20260822_replay_resolves_lorient tests/decision/test_zucai_sense.py::test_ligue1_zucai_26114_replay_resolves_le_mans -q
```

Expected: FAIL because no Team currently belongs to `fra-ligue1` and the four names resolve to null IDs.

- [ ] **Step 4: Add the 18 Team objects with empty profile arrays**

Use the exact IDs, canonical names, aliases, and ESPN IDs recorded in the research archive. Set every
`competition_ids` to `['fra-ligue1']`; do not move Nantes or Metz and do not alter unrelated entities.

- [ ] **Step 5: Validate uniqueness, replay IDs, and commit**

Run:

```bash
jq empty nutmeg/data/decision_entities_seed.json
uv run pytest tests/decision/test_ligue1_profiles.py::test_ligue1_membership_is_exact_and_aliases_are_unambiguous tests/decision/test_sense.py::test_ligue1_jczq_20260906_replay_resolves_troyes_and_paris_fc tests/decision/test_sense.py::test_ligue1_jczq_20260822_replay_resolves_lorient tests/decision/test_zucai_sense.py::test_ligue1_zucai_26114_replay_resolves_le_mans tests/decision/test_entities.py -q
```

Expected: PASS.

Commit:

```bash
git add nutmeg/data/decision_entities_seed.json tests/decision/test_ligue1_profiles.py tests/decision/test_sense.py tests/decision/test_zucai_sense.py tests/fixtures/ligue1/jczq-2026-09-06-sporttery.json tests/fixtures/ligue1/jczq-2026-08-22-sporttery.json tests/fixtures/ligue1/zucai-26114-issue.json tests/fixtures/ligue1/zucai-26114-odds.json
git commit -m "feat(decision): register 2026-27 Ligue 1 identities"
```

---

### Task 4: Populate Team Profiles For Auxerre Through Le Mans

**Files:**
- Modify: `tests/decision/test_ligue1_profiles.py`
- Modify: `nutmeg/data/decision_entities_seed.json`

The cohort is `fra-auxerre`, `fra-monaco`, `fra-angers`, `fra-brest`, `fra-le-havre`, and
`fra-le-mans`.

- [ ] **Step 1: Add the shared assertion and failing cohort test**

Add `TEAM_KEYS` from “Fixed Contracts” and:

```python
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
            assert note["evidence"].strip(), (team_id, key)
            date.fromisoformat(note["at"])


def test_ligue1_profiles_auxerre_through_le_mans() -> None:
    _assert_team_profiles({
        "fra-auxerre", "fra-monaco", "fra-angers", "fra-brest",
        "fra-le-havre", "fra-le-mans",
    })
```

- [ ] **Step 2: Run the cohort test and verify RED**

Run:

```bash
uv run pytest tests/decision/test_ligue1_profiles.py::test_ligue1_profiles_auxerre_through_le_mans -q
```

Expected: FAIL on missing `TEAM_KEYS`.

- [ ] **Step 3: Add all 11 notes for each cohort Team**

Translate only the corresponding six research rows into the fixed keys. Use `at: 2026-09-07` for the five
dynamic keys. Le Mans' strength and home/away notes must say `Ligue 2` and carry that sample's competition
and size. Availability notes name only players demonstrated by official reporting or a latest ESPN XI.

- [ ] **Step 4: Run focused and regression tests, then commit**

Run:

```bash
uv run pytest tests/decision/test_ligue1_profiles.py::test_ligue1_profiles_auxerre_through_le_mans tests/decision/test_entities.py -q
```

Expected: PASS.

Commit:

```bash
git add nutmeg/data/decision_entities_seed.json tests/decision/test_ligue1_profiles.py
git commit -m "feat(decision): profile first Ligue 1 cohort"
```

---

### Task 5: Populate Team Profiles For Lens Through Nice

**Files:**
- Modify: `tests/decision/test_ligue1_profiles.py`
- Modify: `nutmeg/data/decision_entities_seed.json`

The cohort is `fra-lens`, `fra-lille`, `fra-lorient`, `fra-lyon`, `fra-marseille`, and `fra-nice`.

- [ ] **Step 1: Add the failing cohort test**

```python
def test_ligue1_profiles_lens_through_nice() -> None:
    _assert_team_profiles({
        "fra-lens", "fra-lille", "fra-lorient", "fra-lyon",
        "fra-marseille", "fra-nice",
    })
```

- [ ] **Step 2: Run the test and verify RED**

Run:

```bash
uv run pytest tests/decision/test_ligue1_profiles.py::test_ligue1_profiles_lens_through_nice -q
```

Expected: FAIL on missing `TEAM_KEYS`.

- [ ] **Step 3: Add all 11 notes for each cohort Team**

Use the six corresponding research rows. Keep prior 34-match baselines separate from the three-match current
lineup snapshot. A current result or table position may be recorded as context but cannot become a general
attack/defence rule.

- [ ] **Step 4: Run focused and regression tests, then commit**

Run:

```bash
uv run pytest tests/decision/test_ligue1_profiles.py tests/decision/test_entities.py -q
```

Expected: both completed cohorts PASS.

Commit:

```bash
git add nutmeg/data/decision_entities_seed.json tests/decision/test_ligue1_profiles.py
git commit -m "feat(decision): profile second Ligue 1 cohort"
```

---

### Task 6: Populate Team Profiles For Paris FC Through Troyes

**Files:**
- Modify: `tests/decision/test_ligue1_profiles.py`
- Modify: `nutmeg/data/decision_entities_seed.json`

The cohort is `fra-paris-fc`, `fra-paris-saint-germain`, `fra-rennes`, `fra-strasbourg`,
`fra-toulouse`, and `fra-troyes`.

- [ ] **Step 1: Add the failing cohort and complete-coverage tests**

```python
def test_ligue1_profiles_paris_fc_through_troyes() -> None:
    _assert_team_profiles({
        "fra-paris-fc", "fra-paris-saint-germain", "fra-rennes",
        "fra-strasbourg", "fra-toulouse", "fra-troyes",
    })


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
                entity.id, note
            )
            date.fromisoformat(str(note.get("at") or ""))
    for team in members:
        notes = _note_map(team)
        for key in TEAM_KEYS & {
            "summer_window_2026",
            "availability_2026_09_07", "cohesion_2026_09_07",
            "starting_xi_continuity_2026_09_07", "watchlist_2026_09_07",
        }:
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
        "fra-troyes", "fra-strasbourg", "fra-marseille",
        "fra-paris-fc", "fra-lorient", "fra-le-mans",
    }
    assert all(len(row["profile_notes"]) >= 11 for row in payload["teams"])
```

- [ ] **Step 2: Run the tests and verify RED**

Run:

```bash
uv run pytest tests/decision/test_ligue1_profiles.py -q
```

Expected: FAIL for the six unprofiled Teams and for the incomplete board profile result.

- [ ] **Step 3: Add all 11 notes for each cohort Team**

Use the final six research rows. Toulouse's 2025-26 profile must say `n=33`; Troyes' strength and home/away
notes must say `Ligue 2`. Keep `巴黎` exclusively on PSG and do not let Paris FC inherit it.

- [ ] **Step 4: Run the complete profile contract and commit**

Run:

```bash
jq empty nutmeg/data/decision_entities_seed.json
uv run pytest tests/decision/test_ligue1_profiles.py tests/decision/test_entities.py -q
```

Expected: all Ligue 1 and generic entity tests PASS.

Commit:

```bash
git add nutmeg/data/decision_entities_seed.json tests/decision/test_ligue1_profiles.py
git commit -m "feat(decision): complete Ligue 1 team profiles"
```

---

### Task 7: Repair And Independently Test Both Provider Alias Paths

**Files:**
- Modify: `nutmeg/data/jczq_club_team_aliases.json`
- Modify: `nutmeg/data/jczq_team_aliases.json`
- Modify: `tests/test_jczq_apifootball_odds.py`
- Modify: `tests/test_jczq_match_align.py`
- Modify: `tests/test_fcom500.py`
- Modify: `nutmeg/services/jczq_match_align.py`
- Create: `tests/fixtures/ligue1/api-football-2026-09-06-fixtures.json`
- Create: `tests/fixtures/ligue1/api-football-team-search-2026-09-07.json`

- [ ] **Step 1: Freeze minimal, source-faithful provider and board fixtures**

Create the two API-Football fixture files listed above by selecting only these records from the live
responses:

- API-Football teams: ID `110` `Estac Troyes`, `114` `Paris FC`, `97` `Lorient`, `1298` `Le Mans`;
- API-Football fixtures: `1552755` Estac Troyes-Strasbourg and `1552751` Marseille-Paris FC;

Retain source URL/path, retrieval timestamp, provider IDs, and all fields consumed by the loader. Do not copy
unrelated matches, credentials, or runtime decisions.

- [ ] **Step 2: Add failing flat API-Football assertions that consume both archives**

In `tests/test_jczq_apifootball_odds.py`, import `json` and `Path`, then add:

```python
_LIGUE1_FIXTURES = Path(__file__).parent / "fixtures" / "ligue1"


def test_ligue1_flat_aliases_match_archived_api_football_team_search() -> None:
    from nutmeg.services.jczq_apifootball_odds import load_club_team_aliases

    payload = json.loads(
        (_LIGUE1_FIXTURES / "api-football-team-search-2026-09-07.json").read_text()
    )
    by_id = {row["team"]["id"]: row["team"]["name"] for row in payload["response"]}
    assert by_id == {110: "Estac Troyes", 114: "Paris FC", 97: "Lorient", 1298: "Le Mans"}
    aliases = load_club_team_aliases()
    assert {zh: aliases[zh] for zh in ("特鲁瓦", "巴黎FC", "洛里昂", "勒芒")} == {
        "特鲁瓦": by_id[110], "巴黎FC": by_id[114],
        "洛里昂": by_id[97], "勒芒": by_id[1298],
    }

def test_ligue1_flat_aliases_collect_archived_api_football_fixture() -> None:
    board = json.loads(
        (_LIGUE1_FIXTURES / "jczq-2026-09-06-sporttery.json").read_text()
    )
    payload = json.loads(
        (_LIGUE1_FIXTURES / "api-football-2026-09-06-fixtures.json").read_text()
    )
    raw = next(row for row in payload["response"] if row["fixture"]["id"] == 1552755)
    fixture = _fixture(
        str(raw["fixture"]["id"]), raw["teams"]["home"]["name"],
        raw["teams"]["away"]["name"], raw["fixture"]["date"],
    )
    result = collect_bold_odds_apifootball(
        board,
        run_date="2026-09-06",
        fixture_fetcher=lambda query_date: [fixture],
        odds_fetcher=lambda fixture_id: _winner_feed([2.4], [3.1], [2.9]),
    )
    assert result["周日011"]["match_winner"].odds == {
        "home": 2.4, "draw": 3.1, "away": 2.9,
    }
```

- [ ] **Step 3: Add failing nested-map consumer assertions**

In `tests/test_jczq_match_align.py`, replace the hard `len(distinct_english) == 18` 法甲 roster rule with
an explicit current subset:

```python
assert {
    "Auxerre", "Monaco", "Angers", "Brest", "Le Havre", "Le Mans",
    "Lens", "Lille", "Lorient", "Lyon", "Marseille", "Nice", "Paris FC",
    "Paris Saint Germain", "Rennes", "Strasbourg", "Toulouse", "Troyes",
} <= set(teams["法甲"].values())
```

Retain and assert historical `南特 -> Nantes` and `梅斯 -> Metz` values. Add the following test to
`tests/test_jczq_match_align.py` (not `test_fcom500.py`). It reads the archived provider response and uses
the existing `_af_fixture`, `_FakeFixtureProvider`, and `_jczq_match` helpers plus the default alias loader,
so it fails while `MatchAligner` still reads the nested model table. Add `import json` and
`from pathlib import Path` at module scope, and add these assertions to the existing alias test:

```python
assert teams["法甲"]["南特"] == "Nantes"
assert teams["法甲"]["梅斯"] == "Metz"
```

Then add:

```python
def test_ligue1_match_aligner_uses_api_football_aliases() -> None:
    payload = json.loads(
        (Path(__file__).parent / "fixtures/ligue1/api-football-2026-09-06-fixtures.json")
        .read_text()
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
            match_no="周日011", league="法甲", home="特鲁瓦", away="斯特拉斯",
            match_date="2026-09-06", match_time="21:00:00",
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
```

In `tests/test_fcom500.py`, add:

```python
def test_ligue1_model_identity_covers_promoted_clubs() -> None:
    from nutmeg.data.fcom500 import build_model_identity

    match = _jczq_match(
        match_no="周日011", league="法甲", home_team="特鲁瓦", away_team="勒芒"
    )
    fixture = build_model_identity(match, run_date="2026-09-06")
    assert fixture is not None
    assert fixture.home_team == "Troyes"
    assert fixture.away_team == "Le Mans"
    assert fixture.league_code == "ligue-1"
```

- [ ] **Step 4: Run the tests and verify RED**

Run:

```bash
uv run pytest tests/test_jczq_apifootball_odds.py tests/test_jczq_match_align.py tests/test_fcom500.py -q
```

Expected: FAIL because the flat table lacks the four mappings, the nested table lacks Le Mans/Troyes, and
`MatchAligner` incorrectly reads the nested `Troyes` value instead of API-Football's `Estac Troyes`.

- [ ] **Step 5: Apply the smallest alias changes**

Set the flat values exactly to `Paris FC`, `Lorient`, `Le Mans`, and `Estac Troyes`, as verified by
API-Football `/teams?search=` and the 2026-09-06 league-61 fixture response. Add nested `勒芒 -> Le Mans`
and `特鲁瓦 -> Troyes`; preserve Nantes, Metz, and every unrelated mapping.

Keep `load_team_aliases()` unchanged for `fcom500`. Add a separate flat loader for alignment by reusing
`load_club_team_aliases()` inside `MatchAligner`, and make `_lookup_team` read that flat mapping. Preserve the
existing explicit `team_aliases` injection seam for tests, changing its type to `dict[str, str]`.

Use this implementation shape:

```python
def load_alignment_team_aliases() -> dict[str, str]:
    from nutmeg.services.jczq_apifootball_odds import load_club_team_aliases

    return load_club_team_aliases()


class MatchAligner:
    def __init__(
        self,
        *,
        fixture_provider: FixtureProvider,
        league_aliases: dict[str, int] | None = None,
        team_aliases: dict[str, str] | None = None,
    ) -> None:
        self._fixture_provider = fixture_provider
        self._league_aliases = league_aliases or load_league_aliases()
        self._team_aliases = (
            load_alignment_team_aliases()
            if team_aliases is None
            else dict(team_aliases)
        )
        self._fixture_cache = {}
```

In `align`, replace `self._team_aliases.get(match.league, {})` with `self._team_aliases`. Do not change
`load_team_aliases()` because `build_model_identity` intentionally needs the nested model map.

- [ ] **Step 6: Run the tests and commit**

Run:

```bash
jq empty nutmeg/data/jczq_club_team_aliases.json
jq empty nutmeg/data/jczq_team_aliases.json
uv run pytest tests/test_jczq_apifootball_odds.py tests/test_jczq_match_align.py tests/test_fcom500.py -q
```

Expected: PASS.

Commit:

```bash
git add nutmeg/data/jczq_club_team_aliases.json nutmeg/data/jczq_team_aliases.json nutmeg/services/jczq_match_align.py tests/fixtures/ligue1 tests/test_jczq_apifootball_odds.py tests/test_jczq_match_align.py tests/test_fcom500.py
git commit -m "fix(data): align 2026-27 Ligue 1 provider aliases"
```

---

### Task 8: Checkpoint Both Sense Paths And The Explicit Profile Consumer

**Files:**
- Read: `tests/decision/test_sense.py`
- Read: `tests/decision/test_zucai_sense.py`
- Read: `tests/decision/test_ligue1_profiles.py`

- [ ] **Step 1: Review the fixture-backed tests added in Task 3**

The exact `tests/decision/test_sense.py` contract must be:

```python
def test_ligue1_jczq_20260906_replay_resolves_troyes_and_paris_fc(tmp_path) -> None:
    from pathlib import Path

    source = (
        Path(__file__).parents[1]
        / "fixtures/ligue1/jczq-2026-09-06-sporttery.json"
    )
    daily = tmp_path / "daily" / "2026-09-06"
    daily.mkdir(parents=True)
    (daily / "sporttery_markets.json").write_bytes(source.read_bytes())
    store = DecisionStore(tmp_path / "decision")
    assert sense_day(
        "2026-09-06", output_dir=tmp_path,
        taken_at="2026-09-06T12:00:00+08:00", store=store,
    ) == 2
    by_home = {match.home: match for match in store.load(Match)}
    troyes = by_home["特鲁瓦"]
    marseille = by_home["马赛"]
    assert (troyes.home_team_id, troyes.away_team_id) == (
        "fra-troyes", "fra-strasbourg"
    )
    assert (marseille.home_team_id, marseille.away_team_id) == (
        "fra-marseille", "fra-paris-fc"
    )
    assert troyes.competition_id == marseille.competition_id == "fra-ligue1"


def test_ligue1_jczq_20260822_replay_resolves_lorient(tmp_path) -> None:
    from pathlib import Path

    source = (
        Path(__file__).parents[1]
        / "fixtures/ligue1/jczq-2026-08-22-sporttery.json"
    )
    daily = tmp_path / "daily" / "2026-08-22"
    daily.mkdir(parents=True)
    (daily / "sporttery_markets.json").write_bytes(source.read_bytes())
    store = DecisionStore(tmp_path / "decision")
    assert sense_day(
        "2026-08-22", output_dir=tmp_path,
        taken_at="2026-08-22T12:00:00+08:00", store=store,
    ) == 1
    match = store.load(Match)[0]
    assert (match.home_team_id, match.away_team_id, match.competition_id) == (
        "fra-nice", "fra-lorient", "fra-ligue1"
    )
```

The exact `tests/decision/test_zucai_sense.py` contract must be:

```python
def test_ligue1_zucai_26114_replay_resolves_le_mans(tmp_path) -> None:
    from pathlib import Path

    from nutmeg.decision.ontology import Match
    from nutmeg.decision.sense_zucai import sense_zucai
    from nutmeg.decision.store import DecisionStore

    fixtures = Path(__file__).parents[1] / "fixtures/ligue1"
    (tmp_path / "26114-issue.json").write_bytes(
        (fixtures / "zucai-26114-issue.json").read_bytes()
    )
    (tmp_path / "26114-odds.json").write_bytes(
        (fixtures / "zucai-26114-odds.json").read_bytes()
    )

    store = DecisionStore(tmp_path / "decision")
    assert sense_zucai(
        "26114", output_dir=tmp_path, taken_at="2026-08-30T18:30:07+08:00",
        store=store,
    ) == 1
    match = store.load(Match)[0]
    assert (match.home_team_id, match.away_team_id, match.competition_id) == (
        "fra-rennes", "fra-le-mans", "fra-ligue1"
    )
```

- [ ] **Step 2: Review the profile-read test added in Task 6**

The exact consumer contract must be:

```python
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
        "fra-troyes", "fra-strasbourg", "fra-marseille",
        "fra-paris-fc", "fra-lorient", "fra-le-mans",
    }
    assert all(len(row["profile_notes"]) >= 11 for row in payload["teams"])
```

- [ ] **Step 3: Run the checkpoint tests**

Run:

```bash
uv run pytest tests/decision/test_sense.py tests/decision/test_zucai_sense.py tests/decision/test_ligue1_profiles.py -q
```

Expected: PASS. If the result differs, inspect the imported resource path and prove pytest is loading this
worktree, not the main checkout.

- [ ] **Step 4: Confirm the checkpoint made no new tracked changes**

```bash
git status --short
```

Expected: empty output before continuing.

---

### Task 9: Run The Full Temporary-Store And Historical Snapshot Verification

**Files:**
- No tracked files expected.

- [ ] **Step 1: Run focused and domain suites**

Run:

```bash
uv run pytest tests/decision/test_ligue1_profiles.py tests/decision/test_entities.py tests/decision/test_research_index.py tests/decision/test_sense.py tests/decision/test_zucai_sense.py tests/test_jczq_apifootball_odds.py tests/test_jczq_match_align.py tests/test_fcom500.py -q
uv run pytest tests/decision/ -q
```

Expected: all tests PASS.

- [ ] **Step 2: Exercise sync and profile CLI against a fresh temporary store**

Verify `/private/tmp/nutmeg-ligue1-verify` does not exist, create its two output roots, then run:

```bash
test ! -e /private/tmp/nutmeg-ligue1-verify
mkdir -p /private/tmp/nutmeg-ligue1-verify/jczq /private/tmp/nutmeg-ligue1-verify/zucai
uv run nutmeg decision-entities-sync --output-dir /private/tmp/nutmeg-ligue1-verify/jczq
uv run nutmeg decision-entities-sync --output-dir /private/tmp/nutmeg-ligue1-verify/jczq
uv run nutmeg decision-profile --output-dir /private/tmp/nutmeg-ligue1-verify/jczq --league fra-ligue1
uv run nutmeg decision-profile --output-dir /private/tmp/nutmeg-ligue1-verify/jczq --team fra-paris-fc
```

Expected: first sync adds the curated entities; second reports `新增 0 / 更新 0`; League output contains the
six current keys plus the tombstone and Team output contains all 11 keys. With the frozen seed boundary,
the fresh-store first sync reports 237 additions and the second reports 237 unchanged.

- [ ] **Step 3: Replay the real JCZQ snapshots into a temporary store**

Copy only the source snapshots from the main data tree into the same temporary layout, then run:

```bash
mkdir -p /private/tmp/nutmeg-ligue1-verify/jczq/daily/2026-09-06
mkdir -p /private/tmp/nutmeg-ligue1-verify/jczq/daily/2026-08-22
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/daily/2026-09-06/sporttery_markets.json /private/tmp/nutmeg-ligue1-verify/jczq/daily/2026-09-06/sporttery_markets.json
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/daily/2026-08-22/sporttery_markets.json /private/tmp/nutmeg-ligue1-verify/jczq/daily/2026-08-22/sporttery_markets.json
uv run nutmeg decision-sense --run-date 2026-09-06 --taken-at 2026-09-06T12:00:00+08:00 --output-dir /private/tmp/nutmeg-ligue1-verify/jczq
uv run nutmeg decision-sense --run-date 2026-08-22 --taken-at 2026-08-22T12:00:00+08:00 --output-dir /private/tmp/nutmeg-ligue1-verify/jczq
```

Expected CLI counts: 2026-09-06 imports 22 matches and 2026-08-22 imports 26 matches.

Use `jq -s` on temporary `matches.jsonl` to assert:

```text
M-2026-09-06-特鲁瓦-斯特拉斯  fra-troyes  fra-strasbourg
M-2026-09-06-马赛-巴黎fc      fra-marseille fra-paris-fc
M-2026-08-22-尼斯-洛里昂      fra-nice      fra-lorient
```

- [ ] **Step 4: Replay real Zucai issue 26114 into the temporary store**

Copy the exact issue and revision snapshot into the temporary Zucai directory, then run:

```bash
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/zucai/26114-issue.json /private/tmp/nutmeg-ligue1-verify/zucai/26114-issue.json
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/zucai/26114-odds-revision.json /private/tmp/nutmeg-ligue1-verify/zucai/26114-odds-revision.json
uv run nutmeg decision-sense-zucai --issue 26114 --taken-at 2026-08-30T18:30:07+08:00 --output-dir /private/tmp/nutmeg-ligue1-verify/jczq --zucai-dir /private/tmp/nutmeg-ligue1-verify/zucai
```

Expected: `M-2026-08-30-雷恩-勒芒` has Team IDs `fra-rennes` and `fra-le-mans`.
The CLI count is 14 matches.

---

### Task 10: Guard And Apply The Production Entity Sync

**Files:**
- Runtime only: `/Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/leagues.jsonl`
- Runtime only: `/Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/teams.jsonl`
- Runtime backup: `/Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/`

- [ ] **Step 1: Clone only the production entity store into a sandbox**

Create `/private/tmp/nutmeg-ligue1-sync-audit/jczq/decision`, verify it is outside both worktrees, and copy
the two production JSONL files there. Preserve separate `.before` copies in the audit directory.

```bash
test ! -e /private/tmp/nutmeg-ligue1-sync-audit
mkdir -p /private/tmp/nutmeg-ligue1-sync-audit/jczq/decision
mkdir -p /private/tmp/nutmeg-ligue1-sync-audit/before
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/leagues.jsonl /private/tmp/nutmeg-ligue1-sync-audit/jczq/decision/leagues.jsonl
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/teams.jsonl /private/tmp/nutmeg-ligue1-sync-audit/jczq/decision/teams.jsonl
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/leagues.jsonl /private/tmp/nutmeg-ligue1-sync-audit/before/leagues.jsonl
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/teams.jsonl /private/tmp/nutmeg-ligue1-sync-audit/before/teams.jsonl
```

- [ ] **Step 2: Simulate sync and calculate the exact changed ID set**

Run `decision-entities-sync` against the sandbox. Use one `jq -n` invocation with four `--slurpfile`
arguments to map before/after objects by `league_id` or `team_id`, then write the IDs whose full object
differs. The second `jq -e` is the actual fail-fast gate; merely printing the set is insufficient.

```bash
uv run nutmeg decision-entities-sync --output-dir /private/tmp/nutmeg-ligue1-sync-audit/jczq
jq -n --slurpfile bl /private/tmp/nutmeg-ligue1-sync-audit/before/leagues.jsonl --slurpfile al /private/tmp/nutmeg-ligue1-sync-audit/jczq/decision/leagues.jsonl --slurpfile bt /private/tmp/nutmeg-ligue1-sync-audit/before/teams.jsonl --slurpfile at /private/tmp/nutmeg-ligue1-sync-audit/jczq/decision/teams.jsonl 'def indexed($rows;$field): reduce $rows[] as $row ({}; .[$row[$field]]=$row); (indexed($bl;"league_id") + indexed($bt;"team_id")) as $before | (indexed($al;"league_id") + indexed($at;"team_id")) as $after | [(($before|keys[]) , ($after|keys[]))] | unique | map(select($before[.] != $after[.])) | sort' > /private/tmp/nutmeg-ligue1-sync-audit/changed-ids.json
jq -e --slurpfile actual /private/tmp/nutmeg-ligue1-sync-audit/changed-ids.json -n '$actual[0] == (["fra-ligue1","fra-auxerre","fra-monaco","fra-angers","fra-brest","fra-le-havre","fra-le-mans","fra-lens","fra-lille","fra-lorient","fra-lyon","fra-marseille","fra-nice","fra-paris-fc","fra-paris-saint-germain","fra-rennes","fra-strasbourg","fra-toulouse","fra-troyes"] | sort)'
```

Expected changed IDs are exactly `fra-ligue1` plus all 18 IDs in `LIGUE1_TEAM_IDS`. Any other ID aborts
production sync and requires diagnosis; do not widen the allowed set.

- [ ] **Step 3: Freeze the production precondition and create a recoverable backup**

Compute SHA-256 for production `leagues.jsonl` and `teams.jsonl` and assert they still equal the files used
to start the sandbox. Ensure the fixed archive target does not already exist, create it, and copy both files
there. Record both pre-sync hashes in `checksums.sha256` inside the ignored archive directory.

```bash
cmp -s /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/leagues.jsonl /private/tmp/nutmeg-ligue1-sync-audit/before/leagues.jsonl
cmp -s /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/teams.jsonl /private/tmp/nutmeg-ligue1-sync-audit/before/teams.jsonl
shasum -a 256 /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/leagues.jsonl /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/teams.jsonl
test ! -e /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907
mkdir -p /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/leagues.jsonl /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/leagues.jsonl
cp /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/teams.jsonl /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/teams.jsonl
shasum -a 256 /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/leagues.jsonl /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/teams.jsonl > /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/checksums.sha256
```

- [ ] **Step 4: Apply the production sync from the feature worktree**

Run exactly:

```bash
uv run nutmeg decision-entities-sync --output-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq
uv run nutmeg decision-entities-sync --output-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq
```

Expected: first sync reports `新增 18 / 更新 1 / 未变 218` and changes only the 19 approved IDs; second
reports `新增 0 / 更新 0 / 未变 237`.

- [ ] **Step 5: Recompute the production structured diff**

Compare the archived JSONL files to production with the same `jq -n --slurpfile` expression. Assert the
changed set is the approved 19 IDs, all 18 Teams have `competition_ids == ['fra-ligue1']`, and the League
season is `2026-27`. If an unrelated ID changed, stop and report the exact diff; do not continue writes.

Run:

```bash
jq -n --slurpfile bl /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/leagues.jsonl --slurpfile al /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/leagues.jsonl --slurpfile bt /Users/jz71/Projects/Nutmeg/.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/teams.jsonl --slurpfile at /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/teams.jsonl 'def indexed($rows;$field): reduce $rows[] as $row ({}; .[$row[$field]]=$row); (indexed($bl;"league_id") + indexed($bt;"team_id")) as $before | (indexed($al;"league_id") + indexed($at;"team_id")) as $after | [(($before|keys[]) , ($after|keys[]))] | unique | map(select($before[.] != $after[.])) | sort' > /private/tmp/nutmeg-ligue1-sync-audit/production-changed-ids.json
jq -e --slurpfile actual /private/tmp/nutmeg-ligue1-sync-audit/production-changed-ids.json -n '$actual[0] == (["fra-ligue1","fra-auxerre","fra-monaco","fra-angers","fra-brest","fra-le-havre","fra-le-mans","fra-lens","fra-lille","fra-lorient","fra-lyon","fra-marseille","fra-nice","fra-paris-fc","fra-paris-saint-germain","fra-rennes","fra-strasbourg","fra-toulouse","fra-troyes"] | sort)'
jq -s -e '[.[]|select(.competition_ids==["fra-ligue1"])]|length==18' /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/teams.jsonl
jq -s -e 'any(.[];.league_id=="fra-ligue1" and .season=="2026-27")' /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq/decision/leagues.jsonl
```

- [ ] **Step 6: Query the live profiles**

Run:

```bash
uv run nutmeg decision-profile --output-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq --league fra-ligue1
uv run nutmeg decision-profile --output-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq --team fra-le-mans
uv run nutmeg decision-profile --output-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data/jczq --run-date 2026-09-06
```

Expected: live League and Team profiles are complete and the board query includes Troyes, Strasbourg,
Marseille, and Paris FC.

---

### Task 11: Final Verification And Branch Handoff

**Files:**
- No new tracked files expected unless verification exposes a documented correction.

- [ ] **Step 1: Run all final gates from a clean command invocation**

Run:

```bash
jq empty nutmeg/data/decision_entities_seed.json
jq empty nutmeg/data/jczq_club_team_aliases.json
jq empty nutmeg/data/jczq_team_aliases.json
uv run pytest tests/decision/ tests/test_jczq_apifootball_odds.py tests/test_jczq_match_align.py tests/test_fcom500.py -q
uv run pytest tests/test_jczq_value_bridge.py tests/test_jczq_value_wiring.py tests/test_zucai_value_bridge.py tests/test_zucai_value_wiring.py -q
git diff --check
git status --short --branch
```

Expected: valid JSON, all tests PASS, no whitespace errors, and no uncommitted tracked changes.

- [ ] **Step 2: Record handoff evidence**

Report the branch, every commit, exact test counts, the first and second sync outputs, structured changed-ID
set, backup path and hashes, three JCZQ Team-ID rows, the Zucai 26114 Team-ID row, and representative live
`decision-profile` output. Report every deviation from this plan and why it was necessary.

- [ ] **Step 3: Do not merge or push**

Leave `feat/ligue1-ontology-profiles` ready for user-directed integration. Do not modify the main worktree,
push a remote branch, restart launchd, or perform any betting/dispatch action.
