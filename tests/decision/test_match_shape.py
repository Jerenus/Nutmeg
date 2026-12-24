# ruff: noqa: E501
"""比赛形状四象限（Jun 2026-12-22）：进提示的笔记、只有纵轴的队、终审显示与「被当依据」的计数。"""
import json
from datetime import date, timedelta

import pytest
from typer.testing import CliRunner

from nutmeg.decision import match_shape as ms
from nutmeg.decision import match_shape_chart as chart
from nutmeg.decision.ontology import Team
from nutmeg.decision.premise_card import _lines_from_notes
from nutmeg.decision.profile_notes import assess_notes, render_profile
from nutmeg.decision.research_prompt import render_brief
from nutmeg.decision.store import DecisionStore
from nutmeg.interfaces.cli import app

TODAY = date(2026, 12, 22)
ISSUE = "26189"
HEAD = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,HxG,AxG"
RESULTS = "3 1 0 3 3 3 1 3 0 3 3 3 3 3".split()


def _world(tmp_path):
    folder = tmp_path / "external" / "football-data-live" / "2627"
    folder.mkdir(parents=True)
    (folder / "D1.csv").write_text("\n".join([
        HEAD, "D1,12/12/2026,Leverkusen,Dortmund,2,1,H,14,9,6,3,1.8,0.9",
        "D1,19/12/2026,Bayern Munich,Leverkusen,3,0,H,20,5,9,1,2.9,0.4"]) + "\n", encoding="utf-8")
    (folder / "D2.csv").write_text("\n".join([
        HEAD, "D2,12/12/2026,Schalke 04,Hannover,3,3,D,20,20,12,12,3.0,3.0"]) + "\n", encoding="utf-8")
    store = DecisionStore(tmp_path / "jczq" / "decision")
    for team_id, name in (("ger-bayer-leverkusen", "勒沃库森"), ("ger-schalke-04", "沙尔克04"), ("jpn-x", "无数据")):
        store.upsert(Team(team_id=team_id, name_zh=name, profile_notes=[]))
    return store


def _run(tmp_path, *args):
    return CliRunner().invoke(app, ["decision-profile-match-shape", "--data-dir", str(tmp_path), "--date", "2026-12-22", *args])


def test_chart_is_complete_and_names_the_quadrant():
    rows = ms.chart()
    assert len(rows) == 150 and all(r["pace"] != "缺" for r in rows.values())
    arsenal = rows[("E0", "Arsenal")]
    assert ms.quadrant(arsenal["x"], arsenal["y"]) == "左下" and ms.near(arsenal["x"], arsenal["y"])
    assert ms.quadrant(None, 63.0) == "只有纵轴：上" and ms.quadrant(None, 50.0) == "只有纵轴：下"


def test_percentile_takes_the_middle_rank_on_ties():
    assert ms._percentile(3, [1, 2, 3]) == 100 and ms._percentile(1, [1, 2, 3]) == 0
    assert ms._percentile(2, [1, 2, 2, 3]) == 50


def test_command_writes_both_kinds_into_the_prompt_and_is_idempotent(tmp_path):
    store = _world(tmp_path)
    assert "会写 2 条（图上 1、只有纵轴 1）" in _run(tmp_path, "--all").output
    assert store.get(Team, "ger-schalke-04").profile_notes == []
    assert "已写 2 条" in _run(tmp_path, "--all", "--apply").output
    assert "已写 0 条" in _run(tmp_path, "--all", "--apply").output
    for team_id, words in (("ger-bayer-leverkusen", "比赛形状（读图，2026-12-22，DataGaffer）"), ("ger-schalke-04", "横轴缺")):
        shown = render_profile(store.get(Team, team_id).profile_notes, TODAY, keys=True)
        assert words in shown and ms.NOT_STRENGTH in shown and ms.NOT_ALONE in shown
    assert "象限＝只有纵轴：上 机会多" in store.get(Team, "ger-schalke-04").profile_notes[0]["note"]


def test_chart_reading_expires_after_45_days_and_refresh_keeps_the_old_x_axis(tmp_path):
    store = _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    team = store.get(Team, "ger-bayer-leverkusen")
    assert assess_notes(team.profile_notes, date(2027, 2, 5))[0].current
    assert not assess_notes(team.profile_notes, date(2027, 2, 6))[0].current
    late = date(2027, 2, 10)
    assert "--refresh" in ms.plan([team], tmp_path, today=late)[0]["skipped"]
    note = ms.plan([team], tmp_path, today=late, refresh=True)[0]["note"]
    assert "横轴仍是 12-22 读图" in note["note"] and f"横轴约 {ms.chart()[('D1', 'Leverkusen')]['x']}" in note["note"]
    assert "valid_until" not in note


def test_old_wording_is_replaced_in_place(tmp_path):
    store = _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    fresh = {t: store.get(Team, t).profile_notes for t in ("ger-bayer-leverkusen", "ger-schalke-04")}
    for team_id, notes in fresh.items():
        team = store.get(Team, team_id).to_dict()
        team["profile_notes"] = [{**notes[0], "note": notes[0]["note"].replace(ms.NOT_ALONE, "只作比赛形状的输入之一。")}]
        store.upsert(Team.from_dict(team))
    late = ("--all", "--date", "2026-12-30")                      # 隔几天跑也不改日期、有效期
    assert "会写 2 条（图上 1、只有纵轴 1），其中 2 条只改措辞" in _run(tmp_path, *late).output
    assert "输入之一" in store.get(Team, "ger-schalke-04").profile_notes[0]["note"]           # 预演不写
    assert "已写 2 条" in _run(tmp_path, *late, "--apply").output and "已写 0 条" in _run(tmp_path, *late, "--apply").output
    for team_id, notes in fresh.items():
        got = store.get(Team, team_id).profile_notes
        assert [{k: v for k, v in n.items() if k != "updated_at"} for n in got] == [{k: v for k, v in n.items() if k != "updated_at"} for n in notes]


def test_premise_card_keeps_the_two_caveats_whole(tmp_path):
    store = _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    lines = _lines_from_notes(store.get(Team, "ger-bayer-leverkusen").profile_notes, TODAY)
    assert ms.NOT_ALONE in lines[0].value


def test_research_brief_mentions_the_rule_only_when_the_note_is_there():
    leg = {"name": "甲-乙", "kickoff_bj": "x", "fair": {"home": 0.5, "draw": 0.3, "away": 0.2}}
    for lang in ("zh", "en"):
        assert "象限" not in render_brief(code="1", leg=leg, profile_notes={"home": "体系"}, lang=lang)
        assert "象限" in render_brief(code="1", leg=leg, profile_notes={"home": "", "away": "比赛形状（读图）"}, lang=lang)
    brief = {lang: render_brief(code="1", leg=leg, profile_notes={"home": "比赛形状", "away": ""}, lang=lang) for lang in ("zh", "en")}
    assert "只作参考" in brief["zh"] and "不当选面、改面的依据" in brief["zh"] and "输入之一" not in brief["zh"]
    assert "for reference only" in brief["en"] and "one input among others" not in brief["en"]


def test_read_note_picks_what_was_valid_on_the_day():
    def note(day, q, **kw):
        return {"key": f"match_shape_{day:%Y_%m_%d}", "at": str(day), "note": f"比赛形状：象限＝{q} x、不贴线。", **kw}

    notes = [note(TODAY, "左下", retired={"by": "cleanup", "reason": "x"}), note(date(2027, 1, 20), "右上")]
    assert ms.read_note(notes, date(2026, 12, 26))["q"] == "左下"          # 旧期重渲染：不读后来的
    assert ms.read_note(notes, date(2027, 1, 21))["q"] == "右上"
    assert ms.read_note([note(TODAY, "左下", retired={"by": "jun", "reason": "错"})], TODAY) is None
    assert ms.read_note(notes[:1], TODAY + timedelta(days=46)) is None


def test_issue_view_lists_both_sides_and_old_issues_stay_empty(tmp_path):
    _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    doc = {"sale_deadline": "2026-12-26 20:00", "matches": [{"match_no": 1, "home_team": "勒沃库森", "away_team": "查无此队"}]}
    final = {"jqc": {"matches": [{"home": "沙尔克04", "away": "勒沃库森"}]}}
    got = ms.for_issue(tmp_path, ISSUE, doc, final)
    assert ms.line(got["rows"]["1"]).endswith("× 缺") and "｜ 客 缺 ｜" in ms.line(got["rows"]["1"])
    assert "只有纵轴：上 ×" in ms.line(got["jqc"][0])
    assert "两队组合" in ms.card_html({"shapes": got}, "1")
    assert ms.for_issue(tmp_path, "26188", doc, final) == {} and ms.card_html({"shapes": {}}, "1") == ""


def _row(no="7", face="1", **kw):
    return {"no": no, "where": "t3", "face": face, "basis": "象限 左下 × 左下", "other": "两队近 6 场场均进 0.8", **kw}


def _packet(rows, **final):
    return {"final": {"shape_basis": rows, **final}}


@pytest.mark.parametrize(("change", "word"), [
    ({"face": "310"}, "face"), ({"basis": "机会都少"}, "象限"), ({"other": ""}, "other 要写去掉象限后"),
    ({"other": "象限也这么说"}, "other 要写去掉象限后"), ({"where": "别处"}, "where")])
def test_packet_check_reports_bad_rows(change, word):
    good = ms.check_lines(_packet([_row()]), ISSUE)                     # 格式对的也报：象限不当依据，应当是 0 格
    assert len(good) == 1 and "应当是 0 格" in good[0] and ms.check_lines(_packet([]), ISSUE) == []
    assert any(word in x for x in ms.check_lines(_packet([_row(**change)]), ISSUE))


def test_packet_check_reports_missing_field_and_undeclared_mentions():
    assert ms.check_lines({"final": {}}, "26188") == []
    assert "应当写 []" in ms.check_lines({"final": {}}, ISSUE)[0]
    t3 = [{"no": "9", "combos": {"正平": {"sources": ["象限 左下 × 左下"]}}}]
    assert "场 9" in ms.check_lines(_packet([], t3=t3), ISSUE)[0]
    assert not any("没登记" in x for x in ms.check_lines(_packet([_row(no="9")], t3=t3), ISSUE))


def test_tallies_count_live_cells_once_per_match_and_face():
    legs = {str(n): {"fair": {"home": 0.6, "draw": 0.25, "away": 0.15}} for n in range(1, 15)}
    rows = [_row(), _row(where="doubles"), _row(no="8", face="1"), _row(no="9", face="1", other="")]
    basis, gap = ms.tallies(ISSUE, _packet(rows), legs, RESULTS, source="s")
    assert (basis["counter"], basis["hits"], basis["total"]) == ("quad.basis", 1, 2)      # 场 7 开平、场 8 开主
    assert basis["expected"] == pytest.approx(0.5) and (gap["hits"], gap["total"]) == (1, 4)
    assert ms.tallies("26188", _packet(rows), legs, RESULTS, source="s") == []
    assert "2 格，活 1" in ms.retro_lines(_packet(rows), legs, RESULTS, ISSUE)[0]


def test_final_scan_json_carries_the_shape_only_from_26189(tmp_path):
    _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    zucai = tmp_path / "zucai"
    zucai.mkdir()
    for issue in ("26188", ISSUE):
        (zucai / f"{issue}-packet.md").write_text("", encoding="utf-8")
        (zucai / f"{issue}-packet.json").write_text(json.dumps({"issue": issue, "rows": [{"no": "1", "tier": "C"}]}), encoding="utf-8")
        (zucai / f"{issue}-issue.json").write_text(json.dumps(
            {"sale_deadline": "2026-12-26 20:00", "matches": [{"match_no": 1, "home_team": "勒沃库森", "away_team": "沙尔克04"}]}), encoding="utf-8")
        got = CliRunner().invoke(app, ["judgment", "final-scan", "--issue", issue, "--data-dir", str(tmp_path)])
        assert got.exit_code == 0, got.output
        assert ("象限：主" in got.output) is (issue == ISSUE)


def _view(home, away, field=None):
    return {"shapes": {"rows": {"1": {"home": home, "away": away}}, "jqc": [], "field": field or {}}}


def _got(team_id, x, y):
    return {"q": ms.quadrant(x, y), "near": ms.near(x, y), "x": x, "y": y, "live": x is None, "id": team_id}


def test_chart_marks_both_teams_with_words_and_the_difference():
    import xml.etree.ElementTree as ET

    field = {"a": (236.1, 48.3), "b": (258.8, 84.3), "c": (300.0, 10.0)}
    page = chart.figure(_view(_got("a", 236.1, 48.3), _got("b", 258.8, 84.3), field), 1, "甲<队", "乙队")
    drawn = ET.fromstring(page[page.index("<svg"):page.index("</svg>") + 6])           # 队名转义过，是合法的 XML
    text = "".join(drawn.itertext())
    assert "甲<队（主）" in text and "乙队（客）" in text and all(q in text for q in ("左上", "右上", "左下", "右下"))
    assert page.count('class="ms-home"') == page.count('class="ms-away"') == page.count('class="ms-link"') == 1
    assert page.count('class="ms-ref"') == 2 and "横轴 −22.7、纵轴 −36.0" in page
    assert page.count("h0") == 1 and "另外 1 队" in page                                  # 灰点不含这两队自己
    assert "读图的约数" in page and "不是球队强弱" in page and ms.REFERENCE in page and "<script" not in page


def test_chart_without_x_axis_or_without_any_reading():
    page = chart.figure(_view(_got("a", None, 78.4), _got("b", 244.0, 61.7)), 1, "甲", "乙")
    assert "甲（主）横轴缺" in page and '<path class="ms-home"' in page and "ms-link" not in page
    assert "横轴 缺、纵轴 +16.7" in page and "甲 的纵轴不是读图" in page
    page = chart.figure(_view(None, _got("b", 244.0, 61.7)), 1, "甲", "乙")
    assert "ms-home" not in page and "主 甲 缺" in page and "纵轴 缺" in page
    page = chart.figure(_view(None, None), 1, "甲", "乙")
    assert "<svg" not in page and "缺" in page
    assert chart.figure({"shapes": {}}, 1, "甲", "乙") == ""


def test_issue_view_carries_the_coordinates_from_the_notes(tmp_path):
    _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    doc = {"sale_deadline": "2026-12-26 20:00", "matches": [{"match_no": 1, "home_team": "勒沃库森", "away_team": "沙尔克04"}]}
    got = ms.for_issue(tmp_path, ISSUE, doc, None)
    row, read = got["rows"]["1"], ms.chart()[("D1", "Leverkusen")]
    assert (row["home"]["x"], row["home"]["y"], row["home"]["live"]) == (read["x"], read["y"], False)
    assert row["away"]["x"] is None and row["away"]["live"] and got["field"] == {"ger-bayer-leverkusen": (read["x"], read["y"])}


def _jczq_day(tmp_path, legs):
    day = tmp_path / "jczq" / "daily" / "2026-12-22"
    day.mkdir(parents=True, exist_ok=True)
    fair = {"home": 0.5, "draw": 0.3, "away": 0.2}
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {
        code: {"match_id": code, "name": "-".join(teams), "kickoff_bj": "2026-12-23T02:45:00+08:00", "fair": fair,
               **({"home_team": teams[0], "away_team": teams[1]} if full else {})}
        for code, teams, full in legs}}, ensure_ascii=False), encoding="utf-8")


def _daily_pages(tmp_path):
    """（判决页, 初判包, 当日报告 md, 当日报告 json）。"""
    from datetime import datetime

    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.day_brief import compile_brief, write_brief
    from nutmeg.decision.verdict_page import write_verdict

    now = datetime(2026, 12, 22, 18, 45, tzinfo=BJ)
    page = write_verdict(day="2026-12-22", data_dir=tmp_path, now=now).read_text(encoding="utf-8")
    pack = CliRunner().invoke(app, ["judgment", "brief", "--day", "2026-12-22", "--data-dir", str(tmp_path)])
    assert pack.exit_code == 0, pack.output
    doc = write_brief(tmp_path, "2026-12-22", compile_brief(data_dir=tmp_path, date="2026-12-22", root=tmp_path, now=now))
    return page, pack.output, doc.with_suffix(".md").read_text(encoding="utf-8"), doc.read_text(encoding="utf-8")


def test_jczq_daily_pages_show_the_shape_and_say_missing(tmp_path):
    _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    _jczq_day(tmp_path, [("周二001", ("勒沃库森", "沙尔克04"), True), ("周二002", ("勒沃库森", "查无<此队"), False),
                         ("周二003", ("某国", "另一国"), True)])
    page, pack, report, raw = _daily_pages(tmp_path)
    assert page.count('<svg class="ms-chart"') == 2 and page.count("两队都没有读数") == 1
    assert "沙尔克04（客）横轴缺" in page and "查无&lt;此队" in page and "查无<此队" not in page
    assert ms.REFERENCE in page and ".ms-chart{" in page
    for text in (pack, report):
        assert "- 周二001 主 勒沃库森" in text and "横轴 缺" in text and ms.REFERENCE in text
        assert "- 缺（两队都没有读数）：周二003 某国-另一国" in text
    assert "象限" not in raw and "比赛形状" not in raw                    # 不进 brief.json


def test_jczq_daily_pages_survive_a_broken_or_empty_reading(tmp_path, monkeypatch):
    _world(tmp_path)
    _jczq_day(tmp_path, [("周二001", ("某国", "另一国"), True)])

    def boom(*_):
        raise OSError("读不出")

    monkeypatch.setattr(ms, "lookup", boom)
    page, pack, report, _ = _daily_pages(tmp_path)
    assert "比赛形状坐标图：缺" in page and "<svg class" not in page
    assert "缺（读数没取出来）" in pack and "缺（读数没取出来）" in report
    monkeypatch.undo()
    _jczq_day(tmp_path, [])
    page, pack, report, _ = _daily_pages(tmp_path)
    assert "今天还没有竞彩场次入板" in page and "比赛形状" not in pack + report


def _issue_page(tmp_path, issue, teams=("勒沃库森", "查无<此队")):
    from fastapi.testclient import TestClient

    from nutmeg.interfaces.decision_web import create_decision_app

    zucai = tmp_path / "zucai"
    zucai.mkdir(exist_ok=True)
    if teams:
        rows = [{"match_no": 1, "home_team": teams[0], "away_team": teams[1]},
                {"match_no": 2, "home_team": "某国", "away_team": "另一国"}]
        (zucai / f"{issue}-issue.json").write_text(json.dumps({"sale_deadline": "2026-12-26 20:00", "matches": rows}), encoding="utf-8")
    client = TestClient(create_decision_app(output_dir=tmp_path / "jczq", data_dir=tmp_path, launchctl=lambda: ""))
    page = client.get(f"/issue/{issue}")
    assert page.status_code == 200
    return page.text, client.get(f"/api/issue/{issue}").text


def test_web_issue_page_carries_the_chart_for_the_drawer(tmp_path):
    _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    page, api = _issue_page(tmp_path, ISSUE)
    assert page.count('<template id="shape-') == 14 and page.count('<svg class="ms-chart"') == 1
    assert "查无&lt;此队 缺" in page and "查无<此队" not in page and ms.REFERENCE in page and ".ms-chart{" in page
    assert page.count("两队都没有读数") == 1 and page.count(chart.MISSING) == 12          # 场 2 没读数；3–14 期次文件里没有
    assert "ms-" not in api and "比赛形状" not in api                                     # 不进决策表的数据
    old, _ = _issue_page(tmp_path, "26188")
    assert "<template" not in old and "ms-" not in old


def test_web_issue_page_survives_a_missing_file_or_a_broken_reading(tmp_path, monkeypatch):
    _world(tmp_path)
    assert _issue_page(tmp_path, ISSUE, teams=None)[0].count(chart.MISSING) == 14

    def boom(*_):
        raise OSError("读不出")

    monkeypatch.setattr(ms, "lookup", boom)
    assert _issue_page(tmp_path, ISSUE)[0].count(chart.MISSING) == 14


def test_issue_js_only_clones_the_server_drawn_chart():
    import re
    from pathlib import Path

    source = Path(chart.__file__).parents[1] / "interfaces/web/static/decision/issue.js"
    code = re.sub(r"//[^\n]*", "", source.read_text(encoding="utf-8"))
    assert "`shape-${m.no}`" in code and "content.cloneNode(true)" in code
    assert not any(x in code for x in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"))


def test_published_day_page_shows_the_chart_at_the_end_of_each_card(tmp_path, monkeypatch):
    from nutmeg.decision.day_publish import publish_day

    _world(tmp_path)
    _run(tmp_path, "--all", "--apply")
    _jczq_day(tmp_path, [("周二001", ("勒沃库森", "沙尔克04"), True), ("周二002", ("某国", "另一国"), True)])
    _daily_pages(tmp_path)

    def publish():
        publish_day(data_dir=tmp_path, root=tmp_path, date="2026-12-22", out_dir=tmp_path / "site")
        return (tmp_path / "site" / "2026-12-22" / "index.html").read_text(encoding="utf-8")

    page = publish()
    assert page.count('<svg class="ms-chart"') == 1 and page.count("两队都没有读数") == 1
    assert page.index("周二001") < page.index("逻辑层未生成") < page.index("<svg class") < page.index("周二002")
    assert ms.REFERENCE in page and ".ms-chart{" in page and "沙尔克04（客）横轴缺" in page
    assert "ms-" not in (tmp_path / "site" / "index.html").read_text(encoding="utf-8")

    def boom(*_):
        raise OSError("读不出")

    monkeypatch.setattr(ms, "lookup", boom)
    assert publish().count(chart.MISSING) == 2


def test_issue_template_renders_in_a_process_that_does_not_know_the_chart_yet():
    """模板即时重载、Python 要重启才换：落地到重启之间，旧进程不给 `shapes`，期页不能 500。"""
    from pathlib import Path

    from jinja2 import Environment, FileSystemLoader

    folder = Path(chart.__file__).parents[1] / "interfaces/web/templates"
    page = Environment(loader=FileSystemLoader(str(folder)), autoescape=True).get_template("decision/issue.html").render(
        title="期 26189", issue="26189", asset_v="0", shell=lambda: {"issues": []})
    assert 'id="issue"' in page and "<template" not in page
