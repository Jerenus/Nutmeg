"""按 ESPN 本季联赛名单写带日期的中轴、防线笔记（2026-12-19，季前种子中轴条四个月没换掉）。"""
import json
from datetime import date

from nutmeg.decision.entities import export_entities_to_seed
from nutmeg.decision.ontology import Team
from nutmeg.decision.profile_notes import render_profile
from nutmeg.decision.roster_refresh import apply_plan, espn_ref, mentioned, plan_team
from nutmeg.decision.store import DecisionStore

TODAY = date(2026, 12, 19)
EVIDENCE = ("https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1/teams/131/roster?season=2025"
            " ; https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1/teams/131/roster"
            "?season=2026")


def _athlete(full, last, pos, apps, subs):
    stats = [{"name": "appearances", "value": apps}, {"name": "subIns", "value": subs}]
    return {"fullName": full, "lastName": last, "position": {"abbreviation": pos},
            "statistics": {"splits": {"categories": [{"stats": stats}]}}}


THIS_SEASON = {"athletes": [
    _athlete("Mark Flekken", "Flekken", "G", 13, 0),
    _athlete("Edmond Tapsoba", "Tapsoba", "D", 13, 0),
    _athlete("Loïc Badé", "Badé", "D", 7, 3),
    _athlete("Aleix García", "García", "M", 13, 0),
    _athlete("Robert Andrich", "Andrich", "M", 7, 6),
]}
LAST_SEASON = {"athletes": [*THIS_SEASON["athletes"],
                            _athlete("Granit Xhaka", "Xhaka", "M", 33, 0)]}


def _fetch(league, team, season):
    assert (league, team) == ("ger.1", "131")
    return THIS_SEASON if season == 2026 else LAST_SEASON


def _store(tmp_path, notes):
    store = DecisionStore(tmp_path / "decision")
    store.upsert(Team(team_id="ger-bayer-leverkusen", name_zh="勒沃库森", profile_notes=notes))
    return store


def _seed(key, text, at="2026-08-20"):
    return {"key": key, "note": text, "evidence": EVIDENCE, "at": at}


SEED = [_seed("squad_spine_2026_27", "中轴：Mark Flekken(G,24场)、Robert Andrich(M,32场)、"
                                     "Granit Xhaka(M,33场)"),
        _seed("defence_profile_2026_27", "防线：Edmond Tapsoba(29场)、Loïc Badé(23场)")]


def test_plan_lists_who_no_longer_starts_first_and_supersedes_the_preseason_note(tmp_path):
    store = _store(tmp_path, list(SEED))
    plan = plan_team(store.get(Team, "ger-bayer-leverkusen"), today=TODAY, season=2026,
                     fetch=_fetch)
    spine, defence = plan["notes"]
    assert spine["key"] == "squad_spine_2026_12_19"
    assert spine["supersedes"] == ["squad_spine_2026_27"] and spine["at"] == "2026-12-19"
    text = spine["note"]
    assert text.index("Robert Andrich（M，首发 1/出场 7）") < text.index("本季名单里没有")
    assert "本季名单里没有（离队或外租）：Granit Xhaka" in text
    assert text.index("Granit Xhaka") < text.index("本季首发七成以上")
    regulars = "本季首发七成以上（全部位置）：Aleix García（M，首发 13/出场 13）、Edmond Tapsoba"
    assert regulars in text
    assert "约 13 轮" in text and "roster?season=2026" in spine["evidence"]
    # 防线只列门将与后卫；Badé 首发 4/13 < 四成
    assert "Loïc Badé（D，首发 4/出场 7）" in defence["note"]
    assert "Aleix García" not in defence["note"].split("本季首发七成以上")[1]


def test_apply_goes_through_add_profile_note_and_the_old_note_leaves_the_prompt(tmp_path):
    store = _store(tmp_path, list(SEED))
    plan = plan_team(store.get(Team, "ger-bayer-leverkusen"), today=TODAY, season=2026,
                     fetch=_fetch)
    apply_plan(store, plan)
    notes = {n["key"]: n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    assert notes["squad_spine_2026_27"]["superseded_by"]["key"] == "squad_spine_2026_12_19"
    assert notes["defence_profile_2026_27"]["superseded_by"]["key"] == "defence_profile_2026_12_19"
    shown = render_profile(list(notes.values()), TODAY, keys=True)
    assert "[squad_spine_2026_12_19]" in shown and "[squad_spine_2026_27]" not in shown


def test_recent_notes_are_left_alone_and_missing_espn_ref_is_reported(tmp_path):
    fresh = [_seed("squad_spine_2026_12_10", "研究写的中轴", at="2026-12-10"), SEED[1]]
    store = _store(tmp_path, fresh)
    plan = plan_team(store.get(Team, "ger-bayer-leverkusen"), today=TODAY, season=2026,
                     fetch=_fetch)
    assert [n["key"] for n in plan["notes"]] == ["defence_profile_2026_12_19"]
    assert any("squad_spine_2026_12_10" in s and "不覆盖" in s for s in plan["skipped"])
    bare = _store(tmp_path / "b", [{"key": "squad_spine_2026_27", "note": "x",
                                    "evidence": "https://x.test", "at": "2026-08-20"}])
    plan = plan_team(bare.get(Team, "ger-bayer-leverkusen"), today=TODAY, season=2026,
                     fetch=_fetch)
    assert plan["notes"] == [] and "认不出 ESPN 球队 id" in plan["skipped"][0]


def test_fetch_failure_skips_the_team_without_writing(tmp_path):
    def broken(*_args):
        raise OSError("timeout")

    store = _store(tmp_path, list(SEED))
    plan = plan_team(store.get(Team, "ger-bayer-leverkusen"), today=TODAY, season=2026,
                     fetch=broken)
    assert plan["notes"] == [] and "ESPN 取数失败" in plan["skipped"][0]


def test_refreshed_notes_export_back_to_the_seed_file(tmp_path):
    store = _store(tmp_path, list(SEED))
    apply_plan(store, plan_team(store.get(Team, "ger-bayer-leverkusen"), today=TODAY,
                                season=2026, fetch=_fetch))
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"teams": [{"team_id": "ger-bayer-leverkusen",
                                           "name_zh": "勒沃库森", "profile_notes": list(SEED)}],
                                "leagues": []}), encoding="utf-8")
    export_entities_to_seed(store, seed)
    notes = {n["key"]: n for n in json.loads(seed.read_text())["teams"][0]["profile_notes"]}
    assert notes["squad_spine_2026_27"]["superseded_by"]["key"] == "squad_spine_2026_12_19"
    assert "squad_spine_2026_12_19" in notes


def test_ref_prefers_this_season_and_names_match_without_accents():
    assert espn_ref(SEED, 2026) == ("ger.1", "131")
    assert mentioned("Loic Bade(23场)", {"name": "Loïc Badé", "last": "Badé"})
    assert not mentioned("Garcian", {"name": "Aleix García", "last": "García"})


def test_team_without_espn_url_in_its_notes_is_found_through_the_table(tmp_path):
    """英超六队的季前笔记证据是前瞻文章网址；伊普斯维奇上季在英冠，两季的联赛不同。"""
    article = "https://www.espn.com/soccer/story/_/id/1/season-preview"
    notes = [{**_seed("squad_spine_2026_27", "中轴：Granit Xhaka(M,33场)"), "evidence": article}]
    store = DecisionStore(tmp_path / "decision")
    store.upsert(Team(team_id="eng-ipswich-town", name_zh="伊普斯维奇", profile_notes=notes))
    asked = []

    def fetch(league, team, season):
        asked.append((league, team, season))
        return THIS_SEASON if season == 2026 else LAST_SEASON

    plan = plan_team(store.get(Team, "eng-ipswich-town"), today=TODAY, season=2026, fetch=fetch)
    assert set(asked) == {("eng.1", "373", 2026), ("eng.2", "373", 2025)}
    assert plan["notes"][0]["supersedes"] == ["squad_spine_2026_27"]
