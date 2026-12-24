# tests/decision/test_postmatch_espn.py
"""赛后记录的 ESPN 第二来源（Jun 2026-12-24）。样本是录下来裁剪过的，测试不联网。"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from nutmeg.data.espn_match import CACHE, EspnMatches, parse_board, parse_summary
from nutmeg.decision.entities import load_team_alias_table
from nutmeg.decision.ontology import Team
from nutmeg.decision.postmatch import (
    UNKNOWN,
    FdRow,
    Fixture,
    _apply_espn,
    collect_espn,
    espn_side,
    merge_postmatch,
    open_watches,
    postmatch_note,
    run_postmatch,
    team_facts,
)
from nutmeg.decision.store import DecisionStore

SAMPLES = Path(__file__).parent.parent / "fixtures" / "espn_match"
NOW = datetime(2026, 12, 24, 2, tzinfo=timezone.utc)


def _raw(name):
    return json.loads((SAMPLES / f"{name}.json").read_text(encoding="utf-8"))


class Web:
    """按网址回放样本；`urls` 记下问过什么。"""

    def __init__(self, **events):
        self.events = {"401915511": _raw("anderlecht-hoffenheim"),
                       "401884715": _raw("hoffenheim-prior"), **events}
        self.urls: list[str] = []

    def __call__(self, url):
        self.urls.append(url)
        if "scoreboard" in url:
            return _raw("board-20261210") if "20261210" in url else {"events": []}
        return self.events[url.rsplit("=", 1)[1]]          # 没有的赛事 → KeyError


def _espn(tmp_path, get, **kw):
    return EspnMatches(tmp_path, get=get, now=lambda: NOW, pause=0, **kw)


def _fx(**kw):
    base = dict(ref="26181#5", run="26181", day=date(2026, 12, 11), competition="欧罗巴",
                home="安德莱", away="霍芬海姆", home_id="bel-anderlecht",
                away_id="ger-1899-hoffenheim", outcome="0", score=(1, 4), half=(0, 3),
                fair={"home": 0.37, "draw": 0.26, "away": 0.37},
                load={"away": {"rest_days": 6, "matches_14d": 4}},
                evidence=["官方彩果 26181 第5场"], kickoff="2026-12-11 01:45")
    base.update(kw)
    return Fixture(**base)


@pytest.fixture(scope="module")
def table():
    return load_team_alias_table()


def _hoffenheim_id(table):
    from nutmeg.decision.entities import resolve_team

    return resolve_team("TSG Hoffenheim", table) or resolve_team("霍芬海姆", table)


def _collect(tmp_path, table, fx=None, web=None):
    fx = fx or _fx(away_id=_hoffenheim_id(table))
    return collect_espn([fx], _espn(tmp_path, web or Web()), table)


def test_fills_stats_goals_cards_lineup_and_rotation(tmp_path, table):
    extras, report = _collect(tmp_path, table)
    assert report["matched"] == 1
    fx = _fx(away_id=_hoffenheim_id(table))
    facts = team_facts(fx, "away", None, extras["26181#5"]["away"])
    assert (facts["shots_for"], facts["shots_against"]) == (25, 12)
    assert (facts["sot_for"], facts["corners_for"]) == (15, 7)
    assert (facts["yellow"], facts["red"]) == (1, 0)
    assert facts["goal_methods"] == ("本队 22'、29'、43'、55'快速反击；对手 90'+2'"
                                     "（只写时间的＝方式缺）")
    assert facts["booked"] == "黄 Koki Machida" and len(facts["xi"]) == 11
    assert facts["rotation"].startswith("较上一场（12-05 German Bundesliga SC Freiburg）首发换 ")
    # ESPN 没有的照旧 unknown；黄牌不推停赛
    assert facts["xg_for"] == facts["in_match_injuries"] == facts["new_suspensions"] == UNKNOWN
    # 已有的比分不算 ESPN 补的
    assert "goals_for" not in facts["espn_fields"] and "shots_for" in facts["espn_fields"]
    note = postmatch_note(fx, "away", None, extras["26181#5"]["away"])
    assert "ESPN 赛事 401915511" in note["evidence"] and "吃牌 黄 Koki Machida" in note["note"]


def test_rotation_unknown_without_previous_lineup_or_when_rest_days_disagree(tmp_path, table):
    hid = _hoffenheim_id(table)
    extras, report = _collect(tmp_path, table)
    # 主队上一场（安特卫普）的详情拿不到：只缺轮换，其余照填
    home = extras["26181#5"]["home"]
    assert home["rotation"] == UNKNOWN and home["shots_for"] == 12
    assert report["matched"] == 1
    # 损耗台账说只休了 3 天：ESPN 那份近五场漏了一场，不拿更早的一场冒充「上一场」
    extras, _ = _collect(tmp_path, table,
                         fx=_fx(away_id=hid, load={"away": {"rest_days": 3}}))
    assert extras["26181#5"]["away"]["rotation"] == UNKNOWN


@pytest.mark.parametrize("change, why", [
    ({"score": (2, 4)}, "90 分钟比分对不上"),
    ({"score": None, "outcome": "3"}, "90 分钟比分对不上"),
    ({"home": "贝西克塔", "home_id": "tur-besiktas"}, "没对上两队"),
    ({"kickoff": "2026-12-11 05:30"}, "没对上两队"),
    ({"day": date(2026, 12, 13), "kickoff": "2026-12-13 01:45"}, "没对上两队"),
])
def test_unmatched_fixture_stays_unknown(tmp_path, table, change, why):
    fx = _fx(**{"away_id": _hoffenheim_id(table), **change})
    extras, report = _collect(tmp_path, table, fx=fx)
    assert extras == {} and report["why"] == {why: 1}
    assert team_facts(fx, "home", None)["shots_for"] == UNKNOWN


def test_score_from_espn_only_when_official_outcome_agrees(tmp_path, table):
    fx = _fx(away_id=_hoffenheim_id(table), score=None, half=None)
    extras, _ = _collect(tmp_path, table, fx=fx)
    facts = team_facts(fx, "home", None, extras["26181#5"]["home"])
    assert (facts["goals_for"], facts["goals_against"], facts["ht_against"]) == (1, 4, 3)
    assert {"goals_for", "goals_against", "ht_for", "ht_against"} <= set(facts["espn_fields"])


def test_extra_time_and_penalties_are_not_ninety_minutes():
    doc = parse_summary(_raw("majadahonda-mallorca-pens"))
    assert doc["status"] == "STATUS_FINAL_PEN" and doc["extra_time"]
    assert doc["score_90"] == [0, 0] and doc["goals"] == []     # 加时 1-1、点球 4-3 都不算
    # 全场射门、角球含加时：不用；黄牌只数前两节
    assert doc["stats"]["away"] == {"shots": None, "sot": None, "corners": None,
                                    "yellow": 3, "red": 0}
    # 没有分节比分又不是正常完场：不拿全场比分顶替
    raw = _raw("majadahonda-mallorca-pens")
    for side in raw["header"]["competitions"][0]["competitors"]:
        side["linescores"] = None
    assert parse_summary(raw)["score_90"] is None


def test_own_goal_and_penalty_kinds_and_goal_count_guard():
    doc = parse_summary(_raw("portugalete-deportivo-owngoal"))
    kinds = [(g["side"], g["minute"], g["kind"]) for g in doc["goals"]]
    assert ("home", "14'", "乌龙") in kinds and ("away", "45'+7'", "点球") in kinds
    assert ("away", "2'", None) in kinds                        # 没写明的不猜
    raw = _raw("portugalete-deportivo-owngoal")
    raw["keyEvents"] = raw["keyEvents"][1:]                     # 漏报一球 → 进球整栏不写
    assert parse_summary(raw)["goals"] is None


def test_match_without_statistics_keeps_unknown():
    raw = _raw("anderlecht-hoffenheim")
    for team in raw["boxscore"]["teams"]:
        for item in team["statistics"]:
            item["displayValue"] = "0"
    raw["keyEvents"], raw["rosters"] = [], []
    doc = parse_summary(raw)
    assert set(doc["stats"]["home"].values()) == {None}         # 全 0 不当真
    side = espn_side(doc, "home", None, None)
    assert {side[k] for k in ("shots_for", "yellow", "red", "booked", "xi", "rotation",
                              "goal_methods")} == {UNKNOWN}


def _fd(**kw):
    row = {"HomeTeam": "Anderlecht", "AwayTeam": "Hoffenheim", "FTHG": "1", "FTAG": "4",
           "HTHG": "0", "HTAG": "3", "HS": "12", "AS": "24", "HST": "2", "AST": "15",
           "HC": "5", "AC": "7", "HY": "0", "AY": "1", "HR": "0", "AR": "0", "HxG": "0.8",
           "AxG": "2.6", **kw}
    return FdRow("B1", date(2026, 12, 10), None, None, row, "football-data-live/2627/B1.csv")


def test_two_sources_disagree_keeps_football_data_and_records_it(tmp_path, table):
    extras, _ = _collect(tmp_path, table)
    fx = _fx(away_id=_hoffenheim_id(table))
    facts = team_facts(fx, "away", _fd(), extras["26181#5"]["away"])
    assert facts["shots_for"] == 24 and facts["source_diff"] == {"shots_for": [24, 25]}
    assert facts["espn_fields"] == [] and facts["xg_for"] == 2.6


def test_football_data_arriving_later_replaces_espn_values(tmp_path, table):
    extras, _ = _collect(tmp_path, table)
    fx, side = _fx(away_id=_hoffenheim_id(table)), extras["26181#5"]["away"]
    first = postmatch_note(fx, "away", None, side)
    later = postmatch_note(fx, "away", _fd(AY="2", AR="1"), side)
    merged = merge_postmatch(first, later)["facts"]
    assert merged["shots_for"] == 24 and merged["espn_fields"] == []
    assert merged["source_diff"] == {"shots_for": [24, 25], "yellow": [2, 1], "red": [1, 0]}
    assert merged["new_suspensions"].startswith("红牌 1 张")
    assert merge_postmatch(merge_postmatch(first, later), later) is None       # 第二次 0 写入
    # 反过来：先有 football-data，ESPN 后到，不覆盖
    back = merge_postmatch(postmatch_note(fx, "away", _fd(), None), later)["facts"]
    assert back["shots_for"] == 24 and back["yellow"] == 1 and back["booked"] == "黄 Koki Machida"


def test_espn_values_are_invisible_to_watches():
    """ESPN 补的比分、红牌不开观察项：`watch.*` 的口径与补数前一样。"""
    def notes(borrowed):
        out = []
        for day in ("2026-12-01", "2026-12-05"):
            facts = {"date": day, "opponent": "X", "ref": day, "result": "L", "goals_for": 0,
                     "goals_against": 1, "ht_for": 0, "ht_against": 0, "red": 1,
                     "favourite": "opponent", "p_win": 0.2, "rest_days": 6,
                     "xg_for": UNKNOWN, "xg_against": UNKNOWN}
            if borrowed:
                facts["espn_fields"] = ["goals_for", "goals_against", "red"]
            out.append({"key": day, "family": "postmatch", "facts": facts})
        return out

    def kinds(rows):
        return {w["watch"]["type"] for w in open_watches(rows, team_id="t",
                                                         upto=date(2026, 12, 5), run="r")}

    assert kinds(notes(False)) == {"scoreless", "red_card"}
    assert kinds(notes(True)) == set()


def test_network_failure_and_layout_change_never_raise(tmp_path, table):
    calls = []

    def down(url):
        calls.append(url)
        raise TimeoutError("x")

    espn = _espn(tmp_path, down)
    fixtures = [_fx(ref=f"r{i}", day=date(2026, 12, 1) + timedelta(days=3 * i), kickoff="")
                for i in range(5)]
    extras, report = collect_espn(fixtures, espn, table)
    assert extras == {} and report["why"] == {"没取到日板": 5}
    # 每个网址最多两次；连着三个失败就停，本轮不再联网
    assert report["failed"] == 3 and len(calls) == 6 and report["stopped"] == "连续失败"
    # 改版（字段没了）：不重试，只算一次没取到
    changed = _espn(tmp_path / "b", lambda url: {"unexpected": 1})
    assert changed.board(date(2026, 12, 10)) is None and changed.stats["requests"] == 1


def test_cache_downloads_each_match_once_and_offline_reads_cache(tmp_path, table):
    web = Web()
    _collect(tmp_path, table, web=web)
    summaries = [u for u in web.urls if "event=401915511" in u]
    assert len(summaries) == 1
    web.urls.clear()
    extras, _ = _collect(tmp_path, table, web=web)
    assert extras and not any("401915511" in u or "scoreboard" in u for u in web.urls)
    offline = EspnMatches(tmp_path, get=web, online=False)
    web.urls.clear()
    assert offline.summary("401915511")["score_90"] == [1, 4] and web.urls == []
    assert (tmp_path / CACHE / "events" / "401915511.json").exists()


def test_board_parses_names_and_completion():
    rows = parse_board(_raw("board-20261210"))
    assert {r["event_id"] for r in rows} == {"401915511", "401915491", "401915493"}
    assert all(r["completed"] for r in rows)


def test_fill_only_updates_existing_notes_and_nothing_else(tmp_path, table):
    data = tmp_path / ".nutmeg-data"
    zdir = data / "zucai"
    zdir.mkdir(parents=True)
    hid = _hoffenheim_id(table)
    (zdir / "26181-issue.json").write_text(json.dumps({"matches": [
        {"match_no": 1, "competition": "欧罗巴", "home_team": "安德莱", "away_team": "霍芬海姆",
         "kickoff_bj": "2026-12-11 01:45"}]}), encoding="utf-8")
    (zdir / "official-results.json").write_text(json.dumps({"26181": "0"}), encoding="utf-8")
    store = DecisionStore(data / "jczq" / "decision")
    old = postmatch_note(_fx(away_id=hid, score=None, half=None), "home", None)
    store.upsert(Team(team_id="bel-anderlecht", name_zh="安德莱赫特", profile_notes=[old]))
    store.upsert(Team(team_id=hid, name_zh="霍芬海姆", profile_notes=[]))
    table = {**table, "霍芬海姆": hid}
    ledger = tmp_path / "tallies.jsonl"

    def run():
        return run_postmatch(data, store, issue="26181", today=date(2026, 12, 24), fetch=False,
                             ledger=ledger, table=table, espn=_espn(data, Web()), fill_only=True)

    report = run()
    assert report["notes_written"] == 1 and report["opened"] == report["closed"] == []
    facts = store.get(Team, "bel-anderlecht").profile_notes[0]["facts"]
    assert (facts["goals_for"], facts["shots_for"]) == (1, 12)
    assert store.get(Team, hid).profile_notes == [] and not ledger.exists()
    assert run()["notes_written"] == 0


def test_handwritten_note_with_same_key_is_left_alone(tmp_path):
    manual = {"key": "postmatch_2026_12_11", "family": "postmatch", "note": "研究手写"}
    assert merge_postmatch(manual, postmatch_note(_fx(), "home", None)) is None


def test_apply_espn_keeps_existing_values():
    facts = {k: UNKNOWN for k in ("goals_for", "goals_against", "ht_for", "ht_against",
                                  "shots_for", "shots_against", "sot_for", "sot_against",
                                  "corners_for", "corners_against", "yellow", "red")}
    facts["yellow"] = 2
    _apply_espn(facts, {"yellow": 1, "red": 0, "goal_methods": UNKNOWN, "booked": UNKNOWN,
                        "rotation": UNKNOWN, "xi": UNKNOWN, "espn_event": "1"})
    assert facts["yellow"] == 2 and facts["red"] == 0
    assert facts["espn_fields"] == ["red"] and facts["source_diff"] == {"yellow": [2, 1]}
