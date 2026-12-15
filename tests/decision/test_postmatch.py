# tests/decision/test_postmatch.py
"""赛后表现记录、观察项、联赛近期读数（Jun 2026-12-15）。"""
import json
from datetime import date

from nutmeg.decision import issue_tallies
from nutmeg.decision.identity import norm_team
from nutmeg.decision.ontology import League, Team
from nutmeg.decision.postmatch import (
    UNKNOWN,
    WATCH_TYPES,
    FdRow,
    Fixture,
    evaluate_watch,
    find_fd_row,
    league_recent_notes,
    merge_postmatch,
    open_watches,
    parse_feedback,
    postmatch_note,
    refresh_live,
    run_postmatch,
    season_of,
    team_facts,
)
from nutmeg.decision.profile_notes import (
    TIMELY,
    apply_cleanup,
    classify,
    render_profile,
    select_notes,
    writeback_research,
)
from nutmeg.decision.store import DecisionStore

HEADER = ("Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HTR,HxG,AxG,HS,AS,HST,AST,"
          "HF,AF,HC,AC,HY,AY,HR,AR")


def _fd_line(day, home, away, gh, ga, hh, ha, hxg, axg, red_a=0, red_h=0):
    return (f"D1,{day},19:30,{home},{away},{gh},{ga},X,{hh},{ha},X,{hxg},{axg},10,12,4,5,"
            f"10,10,3,6,1,2,{red_h},{red_a}")


def _fd_row(**kw):
    row = dict(zip(HEADER.split(","), _fd_line("13/12/2026", "Werder Bremen", "Leverkusen",
                                                 0, 3, 0, 1, 0.94, 2.41, red_a=1).split(","),
                   strict=True))
    row.update(kw)
    return FdRow("D1", date(2026, 12, 13), "ger-werder-bremen", "ger-bayer-leverkusen", row,
                 "football-data/2627/D1.csv")


def _fixture(**kw):
    base = dict(ref="26184#7", run="26184", day=date(2026, 12, 14), competition="德甲",
                home="不来梅", away="勒沃", home_id="ger-werder-bremen",
                away_id="ger-bayer-leverkusen", outcome="0", score=None, half=None,
                fair={"home": 0.27, "draw": 0.23, "away": 0.50},
                load={"home": {"rest_days": 8, "matches_14d": 2},
                      "away": {"rest_days": 3, "matches_14d": 6}},
                evidence=["官方彩果 26184 第7场"])
    base.update(kw)
    return Fixture(**base)


def test_classify_new_families():
    assert classify("postmatch_2026_12_14") == ("postmatch", TIMELY)
    assert classify("obs_short_rest_late_concede_2026_12_13") == ("observation", TIMELY)
    assert classify("league_recent_2026_12_13") == ("league_recent", TIMELY)


def test_season_of():
    assert season_of(date(2026, 12, 13)) == "2627"
    assert season_of(date(2027, 3, 1)) == "2627"
    assert season_of(date(2026, 7, 1)) == "2627"


def test_team_facts_from_football_data_and_unknowns():
    facts = team_facts(_fixture(), "away", _fd_row())
    assert facts["result"] == "W" and (facts["goals_for"], facts["goals_against"]) == (3, 0)
    assert (facts["ht_for"], facts["ht_against"]) == (1, 0)
    assert facts["favourite"] == "self" and facts["market_verdict"] == "favourite_won"
    assert (facts["xg_for"], facts["xg_against"]) == (2.41, 0.94)
    assert facts["red"] == 1 and facts["new_suspensions"].startswith("红牌 1 张")
    assert facts["rest_days"] == 3 and facts["matches_14d"] == 6
    assert facts["goal_methods"] == facts["in_match_injuries"] == facts["rotation"] == UNKNOWN
    home = team_facts(_fixture(), "home", _fd_row())
    assert home["result"] == "L" and home["market_verdict"] == "favourite_won"
    assert home["favourite"] == "opponent"
    # 没有 football-data、没有比分：只剩彩果与市场
    bare = team_facts(_fixture(fair=None, load={}), "away", None)
    assert bare["result"] == "W" and bare["goals_for"] == UNKNOWN and bare["xg_for"] == UNKNOWN
    assert bare["market_verdict"] == UNKNOWN and bare["rest_days"] == UNKNOWN
    note = postmatch_note(_fixture(fair=None, load={}), "away", None)
    assert "比分 unknown" in note["note"] and "xG unknown" in note["note"]


def test_football_data_score_must_agree_with_official_outcome():
    # 官方彩果说主胜，football-data 比分是客胜：不用这份比分
    facts = team_facts(_fixture(outcome="3"), "home", _fd_row())
    assert facts["goals_for"] == UNKNOWN and facts["result"] == "W"


def test_upset_and_draw_verdicts():
    upset = team_facts(_fixture(outcome="3", score=(1, 0)), "away", None)
    assert upset["market_verdict"] == "upset" and upset["result"] == "L"
    draw = team_facts(_fixture(outcome="1", score=(1, 1)), "away", None)
    assert draw["market_verdict"] == "draw"


def test_find_fd_row_matches_by_date_window_and_teams():
    rows = [_fd_row()]
    assert find_fd_row(rows, date(2026, 12, 14), "ger-werder-bremen", None) is rows[0]
    assert find_fd_row(rows, date(2026, 12, 16), "ger-werder-bremen", None) is None
    assert find_fd_row(rows, date(2026, 12, 14), "ger-werder-bremen", "eng-arsenal") is None


def test_merge_postmatch_first_writer_wins_and_fills_unknowns():
    first = postmatch_note(_fixture(), "away", None)
    later = postmatch_note(_fixture(ref="2026-12-13/周日007",
                                    fair={"home": 0.3, "draw": 0.2, "away": 0.5}),
                           "away", _fd_row())
    merged = merge_postmatch(first, later)
    assert merged["facts"]["xg_for"] == 2.41            # 补上了
    assert merged["facts"]["p_win"] == 0.5 and merged["facts"]["ref"] == "26184#7"
    assert "football-data" in merged["evidence"]
    assert merge_postmatch(merged, later) is None        # 没有可补的
    assert merge_postmatch(None, first) is first


def _pm(day, **facts):
    base = {"date": day, "opponent": "X", "ref": f"r{day}", "result": "D", "goals_for": 1,
            "goals_against": 1, "ht_for": 0, "ht_against": 0, "xg_for": UNKNOWN,
            "xg_against": UNKNOWN, "favourite": "opponent", "market_verdict": "draw",
            "p_win": 0.3, "rest_days": 6, "red": 0}
    base.update(facts)
    return {"key": f"postmatch_{day.replace('-', '_')}", "family": "postmatch",
            "kind": "timely", "at": day, "note": "n", "evidence": "e", "facts": base}


def test_open_watches_rules():
    notes = [_pm("2026-12-01", xg_for=0.5, xg_against=1.5),
             _pm("2026-12-05", xg_for=0.6, xg_against=1.6)]
    opened = open_watches(notes, team_id="t", upto=date(2026, 12, 5), run="26184")
    assert [o["watch"]["type"] for o in opened] == ["xg_suppressed"]
    assert opened[0]["key"] == "obs_xg_suppressed_2026_12_05"
    assert opened[0]["valid_until"] == "2026-12-26"
    assert "premise_corrections（field=obs_xg_suppressed_2026_12_05" in opened[0]["note"]
    # 只一场被压制：不开
    assert open_watches(notes[1:], team_id="t", upto=date(2026, 12, 5), run="x") == []
    # 中间夹一场没有 xG 的杯赛：不打断「连续两场」
    cup = _pm("2026-12-03")
    assert open_watches([notes[0], cup, notes[1]], team_id="t", upto=date(2026, 12, 5),
                        run="x")[0]["watch"]["type"] == "xg_suppressed"
    # 明显热门（≥50%）没赢 + 红牌 + 短休下半场丢球
    hot = [_pm("2026-12-05", favourite="self", p_win=0.62, result="L", goals_for=0,
               goals_against=2, ht_against=0, red=1, rest_days=3)]
    types = {o["watch"]["type"] for o in open_watches(hot, team_id="t",
                                                         upto=date(2026, 12, 5), run="x")}
    assert types == {"fav_failed", "red_card", "short_rest_late_concede"}
    lukewarm = [_pm("2026-12-05", favourite="self", p_win=0.40, result="L")]
    assert open_watches(lukewarm, team_id="t", upto=date(2026, 12, 5), run="x") == []


def _watch(notes, upto="2026-12-05"):
    return open_watches(notes, team_id="t", upto=date.fromisoformat(upto), run="26184")[0]


def test_evaluate_watch_held_not_held_insufficient():
    base = [_pm("2026-12-01", xg_for=0.5, xg_against=1.5),
            _pm("2026-12-05", xg_for=0.6, xg_against=1.6)]
    watch = _watch(base)
    # 窗口没走完：不结案
    later = [*base, watch, _pm("2026-12-09", xg_for=0.4, xg_against=1.4)]
    assert evaluate_watch(watch, later, today=date(2026, 12, 10)) is None
    held = [*later, _pm("2026-12-13", xg_for=0.5, xg_against=2.0, market_verdict="favourite_won")]
    result = evaluate_watch(watch, held, today=date(2026, 12, 14))
    assert result["verdict"] == "held" and len(result["evaluated"]) == 2
    assert result["first_match"]["date"] == "2026-12-09"
    split = [*later, _pm("2026-12-13", xg_for=1.5, xg_against=0.5)]
    assert evaluate_watch(watch, split, today=date(2026, 12, 14))["verdict"] == "not_held"
    # 窗口内没有可评估的比赛、过了末日：数据不足
    gone = evaluate_watch(watch, [*base, watch], today=date(2026, 12, 27))
    assert gone["verdict"] == "insufficient" and gone["first_match"] is None


def test_red_card_closes_only_by_research_or_expiry():
    notes = [_pm("2026-12-05", red=1)]
    watch = _watch(notes)
    assert watch["watch"]["type"] == "red_card"
    after = [*notes, watch, _pm("2026-12-10")]
    assert evaluate_watch(watch, after, today=date(2026, 12, 11)) is None
    told = {**watch, "feedback": [{"verdict": parse_feedback("成立：X 本场停赛"),
                                   "text": "成立：X 本场停赛"}]}
    result = evaluate_watch(told, after, today=date(2026, 12, 11))
    assert (result["verdict"], result["via"]) == ("held", "research")
    assert parse_feedback("不成立：上诉成功") == "not_held"
    assert evaluate_watch(watch, after, today=date(2026, 12, 20))["verdict"] == "insufficient"


def test_league_recent_note_compares_with_season_baseline():
    rows = []
    for i, (gh, ga) in enumerate([(2, 0), (1, 1), (0, 1), (3, 1)]):
        rows.append(FdRow("D1", date(2026, 10, 1 + i), None, None,
                          {"FTHG": str(gh), "FTAG": str(ga)}, "football-data/2627/D1.csv"))
    for i, (gh, ga) in enumerate([(1, 1), (2, 2)]):
        rows.append(FdRow("D1", date(2026, 12, 10 + i), None, None,
                          {"FTHG": str(gh), "FTAG": str(ga)}, "football-data/2627/D1.csv"))
    notes = league_recent_notes(rows, date(2026, 12, 14))
    note = notes["ger-bundesliga"]
    assert note["key"] == "league_recent_2026_12_11" and note["family"] == "league_recent"
    facts = note["facts"]
    assert facts["recent"] == {"n": 2, "home": 0.0, "draw": 1.0, "away": 0.0, "goals": 3.0}
    assert facts["baseline"]["n"] == 4 and facts["diff"]["draw"] == 0.75
    assert "n=2" in note["note"] and "平+75pp" in note["note"]


def test_refresh_live_writes_separate_dir_and_skips_fresh(tmp_path):
    calls = []

    def fetch(url):
        calls.append(url)
        return HEADER + "\n" if "D1" in url else "<html>blocked</html>"

    out = refresh_live(tmp_path, "2627", divs=("D1", "E0"), fetch=fetch, pause=0)
    assert out == {"fetched": ["D1"], "fresh": [], "failed": ["E0:不是 CSV"]}
    assert (tmp_path / "external" / "football-data-live" / "2627" / "D1.csv").exists()
    assert not (tmp_path / "external" / "football-data").exists()
    again = refresh_live(tmp_path, "2627", divs=("D1",), fetch=fetch, pause=0)
    assert again["fresh"] == ["D1"] and len(calls) == 2


def _world(tmp_path):
    """一期两场：不来梅-勒沃（德甲，有 football-data）、勒沃此前一场欧战（只有彩果）。"""
    data = tmp_path / ".nutmeg-data"
    zdir = data / "zucai"
    zdir.mkdir(parents=True)
    (zdir / "26184-issue.json").write_text(json.dumps({"matches": [
        {"match_no": 1, "competition": "欧联", "home_team": "勒沃", "away_team": "贝西克",
         "kickoff_bj": "2026-12-11 04:00"},
        {"match_no": 2, "competition": "德甲", "home_team": "不来梅", "away_team": "勒沃",
         "kickoff_bj": "2026-12-14 02:30"}]}), encoding="utf-8")
    (zdir / "official-results.json").write_text(json.dumps({"26184": "3 0"}), encoding="utf-8")
    (zdir / "26184-legs-base.json").write_text(json.dumps({"legs": {
        "1": {"fair": {"home": 0.7, "draw": 0.18, "away": 0.12}},
        "2": {"fair": {"home": 0.27, "draw": 0.23, "away": 0.50}}}}), encoding="utf-8")
    (zdir / "26184-team-load.json").write_text(json.dumps({"rows": {"2": {
        "home_key": "ger-werder-bremen", "away_key": "ger-bayer-leverkusen",
        "home_load": {"rest_days": 8, "matches_14d": 2},
        "away_load": {"rest_days": 3, "matches_14d": 6}}}}), encoding="utf-8")
    fd = data / "external" / "football-data" / "2627"
    fd.mkdir(parents=True)
    (fd / "D1.csv").write_text("\n".join([
        HEADER,
        _fd_line("29/11/2026", "Leverkusen", "Mainz", 2, 0, 1, 0, 2.0, 0.5),
        _fd_line("13/12/2026", "Werder Bremen", "Leverkusen", 0, 3, 0, 1, 0.94, 2.41, red_h=1),
    ]) + "\n", encoding="utf-8")
    store = DecisionStore(data / "jczq" / "decision")
    store.upsert(Team(team_id="ger-bayer-leverkusen", name_zh="勒沃库森", profile_notes=[]))
    store.upsert(Team(team_id="ger-werder-bremen", name_zh="不来梅", profile_notes=[]))
    store.upsert(League(league_id="ger-bundesliga", name_zh="德甲", profile_notes=[]))
    table = {norm_team(k): v for k, v in {
        "勒沃": "ger-bayer-leverkusen", "Leverkusen": "ger-bayer-leverkusen",
        "不来梅": "ger-werder-bremen", "Werder Bremen": "ger-werder-bremen"}.items()}
    return data, store, table


def test_run_postmatch_end_to_end_idempotent(tmp_path):
    data, store, table = _world(tmp_path)
    ledger = tmp_path / "tallies.jsonl"
    report = run_postmatch(data, store, issue="26184", today=date(2026, 12, 15), fetch=False,
                           ledger=ledger, table=table)
    assert report["fixtures"] == 2 and report["with_fd"] == 1
    assert report["notes_written"] == 3                   # 勒沃 ×2 + 不来梅；贝西克不在 store
    assert any("贝西克" in s for s in report["skipped"])
    opened = {(t, k) for t, k, _ in report["opened"]}
    assert ("ger-werder-bremen", "obs_red_card_2026_12_14") in opened
    assert report["league_written"] == 1
    assert not ledger.exists()                 # 没有结案就不碰计数账
    lev = {n["key"]: n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    assert lev["postmatch_2026_12_14"]["facts"]["xg_for"] == 2.41
    assert lev["postmatch_2026_12_11"]["facts"]["goals_for"] == UNKNOWN   # 欧战：只有彩果
    # 只有最新一场进提示；旧的留在 store
    text = render_profile(store.get(Team, "ger-bayer-leverkusen").profile_notes,
                          date(2026, 12, 16))
    assert "赛后 12-14 德甲 客场 3-0胜 不来梅" in text and "12-11" not in text
    bremen_text = render_profile(store.get(Team, "ger-werder-bremen").profile_notes,
                                 date(2026, 12, 16))
    assert "观察项·红牌" in bremen_text
    league = store.get(League, "ger-bundesliga").profile_notes
    assert league[0]["key"] == "league_recent_2026_12_13"
    again = run_postmatch(data, store, issue="26184", today=date(2026, 12, 15), fetch=False,
                          ledger=ledger, table=table)
    assert (again["notes_written"], len(again["opened"]), len(again["closed"]),
            again["league_written"]) == (0, 0, 0, 0)
    # 过了窗口末日：扫尾结案（不来梅没再踢），结案记计数、离开提示
    late = run_postmatch(data, store, issue="26184", today=date(2026, 12, 29), fetch=False,
                         ledger=ledger, table=table)
    assert [(c["key"], c["verdict"]) for c in late["closed"]] == [
        ("obs_red_card_2026_12_14", "insufficient")]
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert rows == [{"issue": "26184", "counter": "watch.red_card.insufficient", "hits": None,
                     "total": None, "note": "不来梅：窗口内没有比赛",
                     "source": "auto：postmatch 26184"}]
    notes = store.get(Team, "ger-werder-bremen").profile_notes
    assert "观察项" not in render_profile(notes, date(2026, 12, 29))
    statuses = {r.note["key"]: r.status for r in select_notes(notes, date(2026, 12, 29))}
    assert "obs_red_card_2026_12_14" not in statuses


def test_research_feedback_goes_to_watch_not_overwrite(tmp_path):
    data, store, table = _world(tmp_path)
    run_postmatch(data, store, issue="26184", today=date(2026, 12, 15), fetch=False, table=table)
    research = {"captured_at": "2026-12-19T10:00:00+08:00", "premise_corrections": [{
        "subject": "ger-werder-bremen", "field": "obs_red_card_2026_12_14",
        "correct": "成立：Friedl 本场停赛", "evidence": "https://x.test/ban ｜ Friedl suspended"}]}
    report = writeback_research(store, research, home_id="ger-werder-bremen", away_id=None)
    assert report["written"] == 1
    assert writeback_research(store, research, home_id="ger-werder-bremen",
                              away_id=None)["written"] == 0
    note = next(n for n in store.get(Team, "ger-werder-bremen").profile_notes
                if n["key"] == "obs_red_card_2026_12_14")
    assert note["note"].startswith("观察项·红牌") and note["feedback"][0]["verdict"] == "held"


def test_cleanup_keeps_postmatch_history_and_closed_watches(tmp_path):
    data, store, table = _world(tmp_path)
    run_postmatch(data, store, issue="26184", today=date(2026, 12, 15), fetch=False, table=table)
    stats = apply_cleanup(store, date(2026, 12, 15), by="test")
    assert stats["retired"] == 0          # 被新一场取代的 postmatch_2026_12_11 不退役
    lev = {n["key"]: n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    assert not lev["postmatch_2026_12_11"].get("retired")


def test_watch_counters_registered():
    assert tuple(w.name for w in WATCH_TYPES) == issue_tallies.WATCH_TYPE_NAMES
    for kind in issue_tallies.WATCH_TYPE_NAMES:
        for verdict in ("held", "not_held", "insufficient"):
            assert f"watch.{kind}.{verdict}" in issue_tallies.COUNTERS
    assert not any(p.startswith("watch") for p in issue_tallies.MECHANICAL_PREFIXES)


def test_team_load_name_placeholder_falls_back_to_alias_table_and_unknown_load():
    """26184#11：损耗表没解析出「拉科鲁」，home_key 写成 `name:拉科鲁`——不能当 team_id，
    它按名字拼出的负荷（休 14 天、14 天 1 场）也不可信。"""
    from nutmeg.decision.postmatch import _ids, _loads

    row = {"home_key": "name:拉科鲁", "away_key": "esp-athletic-club",
           "home_load": {"rest_days": 14, "matches_14d": 1},
           "away_load": {"rest_days": 4, "matches_14d": 3}}
    table = {norm_team("拉科鲁"): "esp-deportivo-la-coruna"}
    assert _ids("拉科鲁", "毕尔巴", row, table) == ("esp-deportivo-la-coruna", "esp-athletic-club")
    assert _loads(row) == {"home": {}, "away": {"rest_days": 4, "matches_14d": 3}}


def test_skipped_teams_say_whether_they_are_unrecognised_or_just_not_in_the_store():
    """2026-12-15 Jun「库里真没有这支队就列出来，不要造实体」：认得出但库里没有、认不出、
    种子没同步，分开报。"""
    from nutmeg.decision.postmatch import _why_no_team

    # 同名队不建；利勒斯特 12-15 建队后进了种子，不再能当「库里没有」的例子
    assert "认得出：nacional" in _why_no_team("葡国民", None)
    assert "不建实体" in _why_no_team("哈茨", None)
    assert "认不出" in _why_no_team("某某联队", None)
    assert "国家队 spain" in _why_no_team("西班牙", "spain")
    assert "没同步" in _why_no_team("阿森纳", "eng-arsenal")
