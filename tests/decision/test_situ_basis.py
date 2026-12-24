"""局面标记说的是哪一队、依据是什么（2026-12-22）：取得到就摘原文，取不到写「缺」，不猜、不改哪条亮。"""
# ruff: noqa: E501  （断言里的页面原文一行一句）
import json

import pytest

from nutmeg.decision import packet_situ
from nutmeg.decision import s1_monthly as sm
from nutmeg.decision import s1_situations as ss
from nutmeg.decision import situ_basis as sb
from nutmeg.decision.judgment_brief import _flags_text
from nutmeg.decision.research_intake import intake

FAIR = {"3": 0.48, "1": 0.23, "0": 0.29}
TEAMS = ("莱比锡红牛", "多特")
TURMOIL = "帅位或队内有事（旧名：更衣室动荡；旧记录没分）"
EVENT = "莱比锡帅位承压，但 kicker 称输球也不换帅、Bild 称一月定去留"


def _research(**kw):
    doc = {"captured_at": "2026-12-19T10:37:18+08:00", "anchor_side": "home",
           "anchor_integrity": "symmetric_damage", "price_given": {"home": .48, "draw": .23, "away": .29},
           "hole_location": {"unit": "spine", "side": "home", "priced_in": True, "detail": "后腰 Seiwald 缺阵"},
           "license_questions": {"q1_spine": False, "q3a_opponent_scores": True, "q4_no_context_flag": False},
           "nondirectional_flags": ["two_way_instability", "dressing_room_turmoil"],
           "rubric": {"items": {"F_absence_home": {"answer": "yes", "note": "Seiwald 确认缺阵"},
                                "F_absence_away": {"answer": "yes"},
                                "S_spine_intact": {"answer": "no", "note": "屏障缺阵"}}},
           "strength_balance": {"underdog_path": {"side": "away", "exists": True, "strength": "strong",
                                                  "routes": ["双前锋冲中路", "转换打身后", "定位球"]},
                                "events": [{"event": "多特门将 Kobel 缺阵", "side": "away"},
                                           {"event": EVENT, "side": "home"}]}}
    doc.update(kw)
    return doc


def _basis(research, load=None):
    v = ss.view_from_live(key="k", kickoff="2026-12-20 01:30", fair=FAIR, price_src="given",
                          competition="德甲", research_raw=research, load_row=load)
    return sb.basis_of(v, research, ss.situations(v))


def test_every_situation_is_classified_and_whole_match_ones_carry_no_side():
    assert sb.WHOLE <= set(ss.NAMES) and len(ss.NAMES) == 32 and len(sb.WHOLE) == 10
    got = _basis(_research())
    assert not sb.WHOLE & set(got)
    assert sb.label("context_flag", got, TEAMS) == "有别的变数（旧条件）"


def test_old_research_turmoil_reads_the_event_that_names_the_coach_seat():
    got = _basis(_research())
    assert got["turmoil"] == {"side": "home", "basis": EVENT, "src": "研究事件清单"}
    assert got["two_way"] == {"side": None, "basis": None, "src": None}      # 洞不是攻防两端 → 不猜
    assert got["hole_fav"]["basis"] == "后腰 Seiwald 缺阵"
    assert got["fav_absence"] == {"side": "home", "basis": "Seiwald 确认缺阵", "src": "研究问题表"}
    assert got["dog_absence"] == {"side": "away", "basis": None, "src": None}   # 队由定义定，依据没写
    assert got["dog_route_real"]["basis"] == "双前锋冲中路；转换打身后"


def test_flag_sides_wins_over_the_fallbacks():
    said = {"dressing_room_turmoil": {"side": "away", "basis": "客队欠薪"},
            "two_way_instability": {"side": "both", "basis": "两队门将都缺"}}
    got = _basis(_research(flag_sides=said))
    assert got["turmoil"] == {"side": "away", "basis": "客队欠薪", "src": "研究写明"}
    assert got["two_way"]["side"] == "both"


@pytest.mark.parametrize("bad", [None, [], "home", {"dressing_room_turmoil": "home"},
                                 {"dressing_room_turmoil": {"side": "主队", "basis": "x"}}])
def test_malformed_flag_sides_falls_back(bad):
    assert _basis(_research(flag_sides=bad))["turmoil"]["src"] == "研究事件清单"


def test_fallbacks_do_not_guess():
    def turmoil(events):
        return sb.flag_mark("dressing_room_turmoil", flag_sides=None, hole=None,
                            strength_balance={"events": events})
    assert turmoil([{"event": "主帅确认两人缺阵", "side": "home"}])["side"] is None
    assert turmoil([{"event": "帅位不稳"}, "帅位"])["side"] is None              # 条目没写哪一方
    both = turmoil([{"event": "甲帅位不稳", "side": "home"}, {"event": "乙更衣室分裂", "side": "away"}])
    assert both["side"] == "both" and both["basis"] == "主：甲帅位不稳；客：乙更衣室分裂"
    two = sb.flag_mark("two_way_instability", flag_sides=None, strength_balance=None,
                       hole={"unit": "both", "side": "away", "detail": "锋线与中卫都缺"})
    assert two == {"side": "away", "basis": "锋线与中卫都缺", "src": "研究洞位说明"}


def test_schedule_tags_quote_the_load_ledger():
    load = {"home_load": {"rest_days": 3, "next_days": 3}, "away_load": {"rest_days": 6, "long_break": True}}
    got = _basis(_research(), load)
    assert got["fav_short_rest"] == {"side": "home", "basis": "休 3 天，对手休 6 天", "src": "赛程台账"}
    assert got["fav_next_soon"]["basis"] == "3 天后还有比赛"
    assert got["long_break"] == {"side": "away", "basis": "客：休 6 天", "src": "赛程台账"}


def _day(tmp_path, research):
    day = tmp_path / "jczq" / "daily" / "2026-12-19"
    day.mkdir(parents=True)
    path = day / "research-周六017.json"
    path.write_text(json.dumps(research, ensure_ascii=False), encoding="utf-8")
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {"周六017": {
        "kickoff_bj": "2026-12-20T01:30:00+08:00", "competition": "德甲", "match_id": "m9"}}}), encoding="utf-8")
    return path


def _render(tmp_path, path):
    entry = packet_situ.load(tmp_path, {"9": {"path": path}}, "2026-12-19", library=None,
                             teams={"9": TEAMS})["9"]
    return packet_situ.render_item(entry), packet_situ.board_tag(entry)


def test_new_sidecar_records_basis_without_touching_situations(tmp_path):
    path = _day(tmp_path, _research())
    doc = sm.score_research(path, data_dir=tmp_path, model_dir=None, now="2026-12-19T12:00:00+08:00")
    assert doc["tag_basis"]["turmoil"]["side"] == "home"
    assert set(doc["tag_basis"]) == set(doc["on"]) - sb.WHOLE
    html, tag = _render(tmp_path, path)
    assert f"<b>{TURMOIL}</b>｜莱比锡红牛（主）｜依据（研究事件清单）：{EVENT}" in html
    assert "<b>攻防有缺人（旧名：两头不稳；旧记录没分哪头）</b>｜哪队缺｜依据：缺" in html
    assert "整场的：" in html and "有别的变数" not in html      # 只有这两面旗，不重复亮
    assert "帅位或队内有事（旧记录没分）〔莱比锡红牛（主）〕" in tag
    assert "攻防有缺人（旧记录没分哪头）〔哪队缺〕" in tag


def test_old_sidecar_is_read_not_rewritten_and_revised_research_reads_missing(tmp_path):
    path = _day(tmp_path, _research())
    sm.score_research(path, data_dir=tmp_path, model_dir=None, now="2026-12-19T12:00:00+08:00")
    side = path.with_name("situ-周六017.json")
    old = json.loads(side.read_text("utf-8"))
    del old["tag_basis"]
    side.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    before = side.read_bytes()
    assert f"{TURMOIL}</b>｜莱比锡红牛（主）" in _render(tmp_path, path)[0]
    assert side.read_bytes() == before
    path.write_text(json.dumps(_research(captured_at="2026-12-19T18:00:00+08:00")), encoding="utf-8")
    html, _ = _render(tmp_path, path)
    assert f"{TURMOIL}</b>｜哪队缺｜依据：缺" in html


def test_research_text_is_escaped(tmp_path):
    path = _day(tmp_path, _research(flag_sides={"dressing_room_turmoil": {"side": "home", "basis": "<i>x</i>"}}))
    assert "&lt;i&gt;x" in _render(tmp_path, path)[0]


def test_flag_sides_reaches_the_leg_and_the_brief():
    leg = intake({**_research(), "flag_sides": {"two_way_instability": {"side": "both", "basis": "a|b"}}},
                 {"match_no": 9, "name": "莱比锡-多特"}).leg
    text = _flags_text(leg)
    assert "two_way_instability〔两队：a｜b〕" in text and "dressing_room_turmoil〔主队：莱比锡帅位承压" in text
    assert _flags_text({"nondirectional_flags": ["two_way_instability", "venue_anomaly"]}) == (
        "two_way_instability〔哪队缺〕、venue_anomaly")
