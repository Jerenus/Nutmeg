# ruff: noqa: E501
"""比赛形状四象限（Jun 2026-12-22）：进提示的笔记、只有纵轴的队、终审显示与「被当依据」的计数。"""
import json
from datetime import date, timedelta

import pytest
from typer.testing import CliRunner

from nutmeg.decision import match_shape as ms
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
    ({"face": "310"}, "face"), ({"basis": "机会都少"}, "象限"), ({"other": ""}, "唯一依据"),
    ({"other": "象限也这么说"}, "唯一依据"), ({"where": "别处"}, "where")])
def test_packet_check_reports_bad_rows(change, word):
    assert ms.check_lines(_packet([_row()]), ISSUE) == []
    assert any(word in x for x in ms.check_lines(_packet([_row(**change)]), ISSUE))


def test_packet_check_reports_missing_field_and_undeclared_mentions():
    assert ms.check_lines({"final": {}}, "26188") == []
    assert "写 []" in ms.check_lines({"final": {}}, ISSUE)[0]
    t3 = [{"no": "9", "combos": {"正平": {"sources": ["象限 左下 × 左下"]}}}]
    assert "场 9" in ms.check_lines(_packet([], t3=t3), ISSUE)[0]
    assert ms.check_lines(_packet([_row(no="9")], t3=t3), ISSUE) == []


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
