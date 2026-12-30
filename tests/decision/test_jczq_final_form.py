# ruff: noqa: E501  （测试数据一行一场）
"""竞彩终审的近况数：只用打包前已完场的本季联赛场；取不到写缺。"""
from datetime import datetime, timedelta

from nutmeg.decision import jczq_final_form as fm
from nutmeg.decision.bj_time import BJ

CUT = datetime(2027, 1, 5, 11, 15, tzinfo=BJ)
LEG = {"home_team": "甲队", "away_team": "乙队", "kickoff_bj": "2027-01-05T20:00:00+08:00"}


def _ev(i, day, gf, ga, *, team="1", home=True, league="jpn.1", season=2026, done=True, stage="Regular Season"):
    return {"id": f"{team}-{i}", "date": f"{day}T10:00Z", "league": {"slug": league}, "season": {"year": season}, "seasonType": {"name": stage},
            "competitions": [{"status": {"type": {"completed": done}}, "competitors": [
                {"homeAway": "home" if home else "away", "team": {"id": team}, "score": {"value": float(gf)}},
                {"homeAway": "away" if home else "home", "team": {"id": "99"}, "score": {"value": float(ga)}}]}]}


def _season(team, rows):
    """rows: [(进, 失, 主场?)…]，从 2026-11-01 起每周一场。"""
    base = datetime(2026, 11, 1)
    return [_ev(i, (base + timedelta(days=7 * i)).date().isoformat(), gf, ga, team=team, home=h) for i, (gf, ga, h) in enumerate(rows)]


def _board(*events):
    return {"events": [{"id": i, "date": when, "competitions": [{"status": {"type": {"completed": False}}, "competitors": [
        {"homeAway": "home", "team": {"id": h[0], "displayName": h[1]}}, {"homeAway": "away", "team": {"id": a[0], "displayName": a[1]}}]}]}
        for i, when, h, a in events]}


def _get(board, schedules, calls=None):
    def get(url):
        if calls is not None:
            calls.append(url)
        if "scoreboard" in url:
            return board
        if "/schedule" in url:
            return {"events": schedules.get(url.split("/teams/")[1].split("/")[0], [])}
        if "/standings" in url:
            return {"children": [{"standings": {"entries": [{"stats": [{"name": "pointsFor", "value": 26}, {"name": "gamesPlayed", "value": 20}]}]}}]}
        return {"athletes": [{"fullName": "Kato", "position": {"abbreviation": "G"}, "statistics": {"splits": {"categories": [
            {"stats": [{"name": "appearances", "value": 9}, {"name": "subIns", "value": 1}]}]}}}]}
    return get


ENGLISH = {"甲队": {"Alpha"}, "乙队": {"Beta"}}
MATCH = _board(("7", "2027-01-05T12:00Z", ("1", "Alpha"), ("2", "Beta")))
STRONG = [(2, 0, True), (1, 0, False), (2, 1, True), (3, 0, False), (1, 1, True), (2, 0, True), (1, 0, False)]
WEAK = [(0, 2, True), (0, 1, False), (1, 1, True), (0, 3, False), (0, 0, True), (1, 2, False), (0, 1, False)]


def _build(get, **kw):
    return fm.build(LEG, fav="3", cut=CUT, english=lambda _id, name: ENGLISH[name], table={}, get=get, **kw)


def test_numbers_and_marks():
    got = _build(_get(MATCH, {"1": _season("1", STRONG), "2": _season("2", WEAK)}))
    assert got["missing"] == [] and got["home"]["recent"]["n"] == 6 and got["home"]["venue"]["n"] == 4
    assert got["home"]["average"] == 1.3 and got["home"]["starts"] == {"rounds": 9, "few_rounds": False, "players": ["Kato G 8/9"]}
    assert {k: v["mark"] for k, v in got["marks"].items()} == {"P2": "✗", "K1": "✗", "K4": "✗"}
    swapped = _build(_get(MATCH, {"1": _season("1", WEAK), "2": _season("2", STRONG)}))
    assert {k: v["mark"] for k, v in swapped["marks"].items()} == {"P2": "✓", "K1": "✓", "K4": "✓"}


def test_nothing_after_the_cut_other_leagues_or_last_season_gets_in():
    noise = [_ev("late", "2027-01-05", 9, 0), _ev("next", "2027-01-08", 9, 0), _ev("live", "2027-01-02", 9, 0, done=False),
             _ev("cup", "2027-01-03", 9, 0, league="jpn.emperors_cup"), _ev("old", "2026-05-01", 9, 0, season=2025), _ev("women", "2027-01-02", 9, 0, league="jpn.w.1")]
    clean, dirty = (_build(_get(MATCH, {"1": rows, "2": _season("2", WEAK)})) for rows in (_season("1", STRONG), _season("1", STRONG) + noise))
    assert clean == dirty


def test_a_transition_league_in_the_same_year_is_not_this_season_but_a_winter_break_is():
    """日职 2026 上半年的过渡联赛和 2026-27 赛季在 ESPN 都标 2026（12-30 试跑抓到）。"""
    now = _season("1", STRONG)
    spring = [_ev(f"s{i}", f"2026-05-{i + 10}", 5, 0, stage="100 Year Vision League") for i in range(6)]
    before_break = [_ev(f"w{i}", f"2026-08-{i + 10}", 0, 0) for i in range(3)]
    played = [_build(_get(MATCH, {"1": rows, "2": _season("2", WEAK)}))["home"]["all"]["n"] for rows in (now, spring + now, before_break + now)]
    assert played == [7, 7, 10]


def test_history_mode_never_asks_for_cumulative_tables():
    calls = []
    got = _build(_get(MATCH, {"1": _season("1", STRONG), "2": _season("2", WEAK)}, calls), live=False)
    assert not [u for u in calls if "standings" in u or "roster" in u]
    assert got["marks"]["K4"]["mark"] == "缺" and got["marks"]["K1"]["mark"] == "✗" and "客队首发数" in got["missing"]


def test_fewer_than_five_league_games_is_missing_not_guessed():
    got = _build(_get(MATCH, {"1": _season("1", STRONG[:4]), "2": _season("2", WEAK[:5])}))
    assert got["marks"]["P2"]["mark"] == "缺" and got["marks"]["K1"]["mark"] == "✗"


def test_wrong_kickoff_two_hits_or_a_known_other_team_is_not_guessed():
    sched = {"1": _season("1", STRONG), "2": _season("2", WEAK)}
    for board in (_board(("7", "2027-01-05T14:00Z", ("1", "Alpha"), ("2", "Beta"))),
                  _board(("7", "2027-01-05T12:00Z", ("1", "Alpha"), ("2", "Beta")), ("8", "2027-01-05T12:00Z", ("3", "Alpha"), ("4", "Beta"))),
                  _board(("7", "2027-01-05T12:00Z", ("1", "Gamma"), ("2", "Delta")))):
        got = _build(_get(board, sched))
        assert got["missing"] == ["近况数（没对上场次）"] and {v["mark"] for v in got["marks"].values()} == {"缺"}
    one = _build(_get(_board(("7", "2027-01-05T12:00Z", ("1", "Alpha"), ("2", "Gamma"))), sched))
    assert one["home"] and one["away"]


def test_network_down_is_missing_not_a_crash():
    def down(url):
        raise OSError("x")
    assert _build(down)["missing"] == ["近况数（OSError）"]
