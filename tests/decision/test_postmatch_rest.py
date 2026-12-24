# tests/decision/test_postmatch_rest.py
"""板面外比赛的赛后记录与两种「待核」标注（Jun 2026-12-24）。样本录自 ESPN，测试不联网。"""
import json
from datetime import date

import pytest

from nutmeg.decision.entities import load_team_alias_table
from nutmeg.decision.ontology import Team
from nutmeg.decision.postmatch import _history, merge_postmatch, open_watches, postmatch_note
from nutmeg.decision.postmatch_rest import profiled_teams, run_offboard
from nutmeg.decision.profile_alerts import lineup_conflicts
from nutmeg.decision.profile_notes import render_profile
from nutmeg.decision.s1_monthly import _without_bulk_research
from nutmeg.decision.store import DecisionStore
from tests.decision.test_postmatch_espn import Web, _espn, _fx, _raw

TODAY = date(2026, 12, 12)
HOFF = "ger-tsg-hoffenheim"
ROSTER = "https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1/teams/7911/roster?season=2026"
STYLE = {"key": "style_profile_2026_12_22", "note": "打法", "evidence": ROSTER, "at": "2026-12-01",
         "kind": "standing", "family": "style_profile"}


@pytest.fixture
def world(tmp_path):
    data = tmp_path / ".nutmeg-data"
    store = DecisionStore(data / "jczq" / "decision")
    store.upsert(Team(team_id=HOFF, name_zh="霍芬海姆", profile_notes=[STYLE],
                      competition_ids=["ger-bundesliga"]))
    store.upsert(Team(team_id="bel-anderlecht", name_zh="安德莱赫特", profile_notes=[]))
    return data, store


def _run(data, store, web=None, **kw):
    return run_offboard(data, store, today=TODAY, espn=_espn(data, web or Web()), days=3,
                        table=load_team_alias_table(), **kw)


def _notes(store, team=HOFF):
    return [n for n in store.get(Team, team).profile_notes if n["key"].startswith("postmatch")]


def test_writes_only_profiled_side_and_second_run_writes_nothing(world):
    data, store = world
    report = _run(data, store)
    assert (report["teams"], report["matched"], report["written"]) == (1, 1, 1)
    assert report["by_league"] == {"欧罗巴": 1}
    [note] = _notes(store)
    facts = note["facts"]
    assert note["key"] == "postmatch_2026_12_11" and facts["offboard"] is True
    assert (facts["goals_for"], facts["shots_for"], facts["result"]) == (4, 25, "W")
    assert facts["p_win"] == "unknown" and "没有板面价" in note["note"]
    assert facts["rest_days"] == 6                  # 台账没有日程：取 ESPN 近五场
    assert _notes(store, "bel-anderlecht") == []    # 没有完整画像
    again = _run(data, store)
    assert (again["written"], again["filled"]) == (0, 0)


def test_friendly_and_womens_matches_are_skipped(world):
    data, store = world
    for slug in ("club.friendly", "ger.w.1"):
        raw = _raw("anderlecht-hoffenheim")
        raw["header"]["league"]["slug"] = slug
        report = _run(data / slug, store, Web(**{"401915511": raw}))
        assert report["written"] == 0 and report["why"] == {"不是正式比赛": 1}


def test_offboard_notes_are_invisible_to_watches_and_forward_signals(world):
    data, store = world
    _run(data, store)
    notes = store.get(Team, HOFF).profile_notes
    assert _history(notes) == []
    assert open_watches(notes, team_id=HOFF, upto=date(2026, 12, 11), run="r") == []
    assert [n["key"] for n in _without_bulk_research(notes)] == ["style_profile_2026_12_22"]


def test_board_note_and_offboard_note_never_duplicate(world):
    data, store = world
    board = postmatch_note(_fx(away_id=HOFF), "away", None)
    team = store.get(Team, HOFF)
    # 板面先写：板面外只补 ESPN 的栏，仍是板面笔记（休息天数等观察项看得见的栏不带过来）
    bare = json.loads(json.dumps(board))
    bare["facts"]["rest_days"] = "unknown"
    store.upsert(Team.from_dict({**team.to_dict(), "profile_notes": [STYLE, bare]}))
    report = _run(data, store)
    assert (report["written"], report["filled"]) == (0, 1)
    [note] = _notes(store)
    assert "offboard" not in note["facts"] and note["facts"]["shots_for"] == 25
    assert note["facts"]["p_win"] == 0.37 and note["facts"]["rest_days"] == "unknown"
    assert "shots_for" in note["facts"]["espn_fields"]
    # 板面外先写、板面后到：换成板面口径
    store.upsert(Team.from_dict({**team.to_dict(), "profile_notes": [STYLE]}))
    _run(data, store)
    [off] = _notes(store)
    merged = merge_postmatch(off, bare)
    assert "offboard" not in merged["facts"] and merged["facts"]["ref"] == "26181#5"
    assert merged["facts"]["rest_days"] == "unknown" and merged["facts"]["shots_for"] == 25
    assert "goals_for" not in merged["facts"]["espn_fields"]     # 比分是板面自己的
    assert "赛前市场 本队胜 37%" in merged["note"]


def test_network_down_leaves_store_untouched(world):
    data, store = world

    def down(url):
        raise TimeoutError

    report = run_offboard(data, store, today=TODAY, espn=_espn(data, down))
    assert report["written"] == 0 and report["failed"] == 3 and report["stopped"] == "连续失败"
    assert _notes(store) == []


def test_no_profiled_teams_means_no_requests(tmp_path):
    store = DecisionStore(tmp_path / "jczq" / "decision")
    web = Web()
    assert run_offboard(tmp_path, store, today=TODAY, espn=_espn(tmp_path, web))["teams"] == 0
    assert web.urls == []
    retired = Team(team_id="x", profile_notes=[{**STYLE, "retired": {"reason": "r"}}])
    assert profiled_teams([retired]) == {}


def _played(day, opponent="拉齐奥", xi=()):
    return {"key": f"postmatch_{day.replace('-', '_')}", "family": "postmatch", "kind": "timely",
            "at": day, "note": "赛后", "facts": {"date": day, "opponent": opponent,
                                                 "xi": list(xi)}}


def _timely(family, text, day="2026-12-21", **kw):
    return {"key": f"{family}_{day.replace('-', '_')}", "family": family, "kind": "timely",
            "at": day, "note": text, **kw}


@pytest.mark.parametrize("text, stale", [
    ("下一场是意超杯决赛：当地时间12月22日21:00 对 Lazio", True),
    ("下一场是 2027-01-03 主场对 Sassuolo", False),
    ("下一场对 Lazio", True),
    ("本月还有三场", False),
])
def test_schedule_note_marked_when_next_match_already_played(text, stale):
    notes = [_timely("schedule_load", text), _played("2026-12-23")]
    shown = render_profile(notes, date(2026, 12, 24))
    assert ("「下一场」已过期：12-23 已踢完对拉齐奥" in shown) is stale
    assert text in shown                                       # 正文不改
    assert ("outdated" in render_profile(notes, date(2026, 12, 24), lang="en")) is stale


def test_schedule_note_written_after_the_match_is_not_marked():
    note = _timely("schedule_load", "下一场对 Sassuolo", updated_at="2026-12-23T19:00:00+08:00")
    assert "已过期" not in render_profile([note, _played("2026-12-23")], date(2026, 12, 24))


@pytest.mark.parametrize("text, hit", [
    ("Uche 长伤；Djené、Carvajal 仍伤缺", True),
    ("伤停与停赛：Dani Carvajal：肌肉不适，周四缺席合练", False),        # 栏目名不算缺阵
    ("Tiago Santos 报销，右后卫由 Carvajal 顶替", False),
    ("Carvajal 伤缺一个月后已回到名单", False),
    ("Carvajal 出场存疑，可能缺阵", False),
    ("卡瓦哈尔伤缺", False),                                          # 中文名对不上拉丁名单：不猜
])
def test_absence_note_conflicting_with_later_lineup(text, hit):
    xi = ["Dani Carvajal", "Luka Sucic"]
    notes = [_timely("availability", text), _played("2026-12-23", xi=xi)]
    shown = render_profile(notes, date(2026, 12, 24))
    assert ("与 12-23 首发矛盾（Dani Carvajal 首发），待核" in shown) is hit
    assert bool(lineup_conflicts(notes, date(2026, 12, 24))) is hit
    # 首发在笔记之前：不矛盾
    assert not lineup_conflicts([_timely("availability", text), _played("2026-12-20", xi=xi)],
                                date(2026, 12, 24))
