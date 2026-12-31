# ruff: noqa: E501
"""赛后过程：两份缓存对得上才用、缺的写缺、不碰段整场不解析。"""
import json

import pytest

from experiments.case_process import Processes, level

HEAD = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HTR,HxG,AxG,HS,AS,HST,AST,HR,AR"
CUT = "2026-12-23"


def _event(i, kickoff, home, away, score, goals, cards=()):
    side = {"shots": 9, "sot": 3, "corners": 2, "yellow": 0, "red": 0}
    return {"fetched_at": "x", "data": {
        "event_id": i, "kickoff": kickoff, "status": "STATUS_FULL_TIME", "completed": True, "league": "eng.1", "extra_time": False,
        "names": {"home": [home], "away": [away]}, "score_90": score, "half": [0, 0], "stats": {"home": side, "away": side | {"shots": 4}},
        "goals": goals, "cards": list(cards)}}


def _row(home, away, day, ft, face):
    return {"kickoff": f"{day}T03:45:00+08:00", "home": home, "away": away, "competition": "英超", "result": {"face": face, "ft": ft}}


@pytest.fixture
def data(tmp_path):
    ev, fd = tmp_path / "external/espn-match/events", tmp_path / "external/football-data-live/2627"
    ev.mkdir(parents=True)
    fd.mkdir(parents=True)
    goals = [{"side": "away", "minute": "10'", "kind": "角球后"}, {"side": "home", "minute": "90'+2'", "kind": None}]
    red = {"side": "home", "period": 2, "minute": "55'", "card": "red", "second": False, "player": "x"}
    (ev / "1.json").write_text(json.dumps(_event("1", "2026-12-05T19:45:00+00:00", "Arsenal", "Everton", [1, 1], goals, [red])), encoding="utf-8")
    (ev / "2.json").write_text('{"data": {"event_id": "2", "kickoff": "2026-12-22T19:45:00+00:00", 坏的', encoding="utf-8")
    lines = [HEAD, "E0,05/12/2026,19:45,Arsenal,Everton,1,1,D,0,0,D,2.10,0.60,15,5,6,2,1,0",
             "E0,01/11/2026,19:45,Fulham,Chelsea,2,0,H,1,0,H,1.40,0.90,11,8,5,2,0,1", "E0,22/12/2026,19:45,Leeds,Everton,坏"]
    (fd / "E0.csv").write_text("\n".join(lines), encoding="utf-8")
    return tmp_path


def test_goals_come_from_events_and_stats_from_the_table(data):
    got = Processes(data, CUT).of(_row("阿森纳", "埃弗顿", "2026-12-06", [1, 1], "1"))
    assert got["goals"] == ["10' 客队进球（角球后），0-1", "90'+2' 主队进球（方式没写），1-1"]
    assert (got["score"], got["half"], got["reds"], got["xg"], got["shots"]) == ("1-1", "0-0", ["55' 主队"], "2.1-0.6", "15-5")
    assert got["missing"] == [] and got["src"] == ["ESPN", "football-data"] and level(got) == "进球过程"


def test_missing_parts_are_named_not_filled(data):
    got = Processes(data, CUT).of(_row("富勒姆", "切尔西", "2026-11-02", None, "3"))
    assert got["score"] == "2-0" and got["goals"] is None and got["reds"] == ["主客张数 0-1，时刻缺"]
    assert got["missing"] == ["进球过程"] and level(got) == "只有统计"


def test_a_score_that_disagrees_is_not_used(data):
    got = Processes(data, CUT).of(_row("阿森纳", "埃弗顿", "2026-12-06", [3, 1], "3"))
    assert got["src"] == [] and got["score"] == "3-1" and got["missing"] == ["进球过程", "红牌", "xG", "射门"] and level(got) == "都没有"


def test_sealed_window_is_never_parsed_or_served(data):
    p = Processes(data, CUT)                              # 事件 2 是坏的，解析到就会抛
    assert not p.espn._docs.get("2") and {r.row["HomeTeam"] for r in p.fd} == {"Arsenal", "Fulham"}
    with pytest.raises(ValueError, match="不碰段"):
        p.of(_row("利兹联", "埃弗顿", "2026-12-23", [1, 0], "3"))
