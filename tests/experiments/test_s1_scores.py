"""只有胜平负、没有比分的深研场：从公开赛事接口补比分。只进标签，且必须与官方胜平负一致。"""
import importlib.util
import json
from datetime import datetime
from pathlib import Path

from nutmeg.decision.bj_time import BJ

_PATH = Path(__file__).parents[2] / "experiments" / "s1_scores.py"
_SPEC = importlib.util.spec_from_file_location("s1_scores", _PATH)
assert _SPEC and _SPEC.loader
sc = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sc)


def _row(key="k1", face="3", ft=None, src="zucai/26121-research-m1.json"):
    return {"key": key, "home": "巴萨", "away": "费耶诺", "competition": "欧冠",
            "kickoff": "2026-09-10T00:45+08:00",
            "result": {"ft": ft, "ht": None, "face": face, "src": "zucai-official"},
            "research": {"src": src}}


FIXTURE = {"fixture_id": "9", "home": "Barcelona", "away": "Feyenoord", "league": "ucl",
           "kickoff": datetime(2026, 9, 10, 0, 45, tzinfo=BJ), "ft": [5, 1]}


def _table(tmp_path, *rows):
    path = tmp_path / "samples.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8")
    return path


def test_missing_lists_researched_rows_with_a_result_but_no_score(tmp_path):
    table = _table(tmp_path, _row("a"), _row("b", ft=[1, 0]), {**_row("c"), "research": None},
                   {**_row("d"), "result": {"face": None}})
    assert [r["key"] for r in sc.missing(table)] == ["a"]


def _run(rows, *, fixtures=(FIXTURE,), half=(2, 0), found="9", known=None):
    days = []

    def scores(day):
        days.append(day)
        return list(fixtures)

    cache = dict(known or {})
    stats = sc.backfill(rows, cache, scores=scores, half=lambda fid: list(half) if half else None,
                        find=lambda fx, home, away, kickoff, competition: found,
                        now="2026-11-24T01:00:00+08:00")
    return cache, stats, days


def test_backfill_stores_full_and_half_time_scores_with_where_they_came_from():
    cache, stats, days = _run([_row()])
    assert cache["k1"] == {"ft": [5, 1], "ht": [2, 0], "src": "public-scoreboard",
                           "fixture_id": "9", "names": ["Barcelona", "Feyenoord"],
                           "fetched_at": "2026-11-24T01:00:00+08:00"}
    assert stats == {"filled": 1} and [d.isoformat() for d in days] == ["2026-09-10"]


def test_a_score_that_disagrees_with_the_official_result_is_not_stored():
    cache, stats, _ = _run([_row(face="1")])
    assert cache == {} and stats == {"face_mismatch": 1}


def test_unmatched_or_unfinished_matches_are_left_for_later():
    cache, stats, _ = _run([_row()], found=None)
    assert cache == {} and stats == {"not_found": 1}
    cache, stats, _ = _run([_row()], fixtures=({**FIXTURE, "ft": None},))
    assert cache == {} and stats == {"not_final": 1}


def test_half_time_is_dropped_when_it_cannot_be_right_and_known_rows_are_skipped():
    cache, stats, _ = _run([_row()], half=(3, 2))                     # 半场比全场还多
    assert cache["k1"]["ft"] == [5, 1] and cache["k1"]["ht"] is None
    cache, stats, days = _run([_row()], known={"k1": {"ft": [5, 1]}})
    assert stats == {"known": 1} and days == []


def test_one_day_is_fetched_once_for_all_its_matches():
    _, stats, days = _run([_row("a"), _row("b")])
    assert stats == {"filled": 2} and len(days) == 1


def test_a_row_without_a_kickoff_time_is_counted_and_skipped():
    cache, stats, days = _run([{**_row(), "kickoff": None}, _row("b")])
    assert stats == {"no_kickoff": 1, "filled": 1} and list(cache) == ["b"]


def _payload(score="5:1", half="2:0", issue="26121", num=1):
    return {"value": {"list": [{"lotteryDrawNum": issue, "matchList": [
        {"matchNum": num, "czScore": score, "czHalfScore": half}]}]}}


def _zrow(key="k1", face="3", issue="26121", no=1, kickoff="2026-09-10T00:45+08:00"):
    return {**_row(key, face=face), "kickoff": kickoff, "zucai": {"issue": issue, "no": no}}


def test_official_table_reads_full_and_half_time_scores_by_issue_and_match_number():
    table = sc.official_table(_payload())
    assert table == {("26121", 1): {"ft": [5, 1], "ht": [2, 0]}}
    assert sc.official_table(_payload(half="")) == {("26121", 1): {"ft": [5, 1], "ht": None}}
    assert sc.official_table(_payload(score="-")) == {}


def test_official_scores_fill_by_issue_and_number_without_any_name_matching():
    cache = {}
    stats = sc.backfill_official([_zrow(), _zrow("k2", kickoff=None)], cache,
                                 sc.official_table(_payload()), now="t")
    assert stats == {"filled": 2}
    assert cache["k1"] == {"ft": [5, 1], "ht": [2, 0], "src": "sporttery-official",
                           "issue": "26121", "no": 1, "fetched_at": "t"}


def test_official_scores_that_disagree_with_the_official_result_string_are_not_stored():
    cache = {}
    stats = sc.backfill_official([_zrow(face="1")], cache, sc.official_table(_payload()), now="t")
    assert cache == {} and stats == {"face_mismatch": 1}


def test_official_scores_replace_public_ones_and_report_whether_they_agreed():
    table = sc.official_table(_payload())
    cache = {"k1": {"ft": [5, 1], "ht": [2, 0], "src": "public-scoreboard"}}
    assert sc.backfill_official([_zrow()], cache, table, now="t") == {"confirmed": 1}
    assert cache["k1"]["src"] == "sporttery-official"
    cache = {"k1": {"ft": [4, 1], "ht": [2, 0], "src": "public-scoreboard"}}
    assert sc.backfill_official([_zrow()], cache, table, now="t") == {"conflict": 1}
    assert cache["k1"]["ft"] == [5, 1]
    assert sc.backfill_official([_zrow()], cache, table, now="t") == {"known": 1}


def test_rows_outside_the_official_table_are_left_alone():
    cache = {}
    stats = sc.backfill_official([_zrow(issue="25001"), {**_row("x"), "zucai": None}], cache,
                                 sc.official_table(_payload()), now="t")
    assert cache == {} and stats == {"not_in_official": 2}
