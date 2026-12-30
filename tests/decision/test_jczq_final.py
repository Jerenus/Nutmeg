# ruff: noqa: E501  （测试数据一行一场）
"""竞彩终审（纸面）的逐场契约与固定尺子（Jun 2026-12-30「丙：竞彩也做整套终审」）。"""
import json
from datetime import datetime

import pytest

from nutmeg.decision import jczq_final as jf
from tests.decision.jczq_final_data import DAY, item, read


def test_ruler_and_prompt_are_pinned_and_say_that_a_change_needs_a_new_registration(tmp_path, monkeypatch):
    assert "改这份文件里任何一个字＝换口径" in jf.ruler_text() and "另登记一条" in jf.ruler_text()
    assert "不出票" in jf.prompt_text()
    name = f"jczq_final_ruler_{jf.RULER_VERSION}.md"
    (tmp_path / name).write_text(jf.ruler_text() + "\n多一句", encoding="utf-8")
    monkeypatch.setattr(jf, "PROMPTS", tmp_path)
    with pytest.raises(ValueError, match="要换版本号并另登记"):
        jf.ruler_text()


def test_every_field_says_whether_it_is_read_side_or_only_kept():
    want = set(jf.reply_schema()["properties"]["matches"]["items"]["required"]) - {"code"}
    assert set(jf.FIELD_USE) == want and set(jf.FIELD_USE.values()) == {"主读数", "并排", "只记"}
    assert [k for k, v in jf.FIELD_USE.items() if v == "主读数"] == ["win_path"]


def test_a_complete_read_passes():
    assert jf.check(read()) == []
    assert jf.check(read(face="310", excluded=[])) == []


@pytest.mark.parametrize("change,word", [
    ({"win_path": "不明"}, "win_path"), ({"win_path_why": " "}, "win_path_why"), ({"catch": None}, "catch"),
    ({"consistency": "同向吧"}, "consistency"), ({"alt_final": "胜"}, "alt_final"), ({"hole_side": "热门"}, "hole_side"),
    ({"draw_read": {"tier": "最像平", "reason": ""}}, "draw_read"), ({"combos": {}}, "combos.正平"),
    ({"combos": {k: {"strength": "强", "sources": []} for k in jf.COMBOS}}, "combos.正反"),
    ({"collapse_teams": [{"team": "甲", "side": "主", "verdict": "无故事"}]}, "collapse_teams"),
    ({"face": "13"}, "face"), ({"face": ""}, "face"), ({"excluded": []}, "excluded"),
    ({"checks": {k: "✓" for k in jf.CHECKS}}, "checks.why"), ({"checks": {"why": "x"}}, "checks.P1"),
    ({"kelly": 1}, "多了一格"), ({"notes": None}, "notes"),
])
def test_each_broken_field_is_named(change, word):
    assert any(word in line for line in jf.check(read(**change)))


@pytest.mark.parametrize("marks,path", [("✓✓✗", "有"), ("✓✗✓", "有"), ("✓✗✗", "薄"), ("✗✓✓", "薄"), ("✗✗✗", "无"),
                                        ("缺✓✓", "薄"), ("✗缺✗", "薄"), ("✓缺缺", "薄")])
def test_path_from_the_three_checks(marks, path):
    assert jf.path_by_checks(dict(zip(("K1", "K2", "K4"), marks, strict=True))) == path


def test_price_faces_follow_the_price():
    fair = {"home": 0.25, "draw": 0.27, "away": 0.48}
    v = jf.price_view(fair)
    assert (v["fav"], v["dog"], v["dog_p"], v["draw_top"]) == ("0", "3", 0.25, False)
    assert [jf.price_face(fair, n) for n in (1, 2, 3)] == ["0", "10", "310"]
    assert jf.price_view({"home": 0.31, "draw": 0.38, "away": 0.31})["draw_top"] is True


def _freeze(tmp_path, *, at="2027-01-05T19:00:00+08:00", model="claude-fable-5-2", got=None):
    return jf.freeze(tmp_path, item=item("周二001"), read=got or read(), model=model, run={"id": "r1"}, now=datetime.fromisoformat(at))


def test_freeze_writes_one_file_with_price_model_ruler_and_inputs(tmp_path):
    doc = json.loads(_freeze(tmp_path).read_text("utf-8"))
    assert doc["model"] == "claude-fable-5-2" and doc["ruler"] == {"version": "jf1", "sha": jf.RULER_SHA}
    assert doc["price"]["dog"] == "0" and doc["price"]["dog_p"] == 0.22 and doc["inputs"]["research"] == "aa"
    assert doc["machine"]["price_face"] == "31" and doc["machine"]["path_by_checks"] == "薄"
    assert doc["day"] == DAY and doc["written_at"].startswith("2027-01-05T19:00") and jf.frozen_error(doc) is None


def test_second_write_is_refused_and_the_first_stays(tmp_path):
    before = _freeze(tmp_path).read_bytes()
    with pytest.raises(jf.FinalError) as e:
        _freeze(tmp_path, got=read(win_path="有"))
    assert e.value.reason == "已写过" and jf.final_path(tmp_path, "周二001").read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["jfinal-周二001.json"]


@pytest.mark.parametrize("kw,reason", [
    ({"at": "2027-01-05T19:55:01+08:00"}, "写晚了"), ({"at": "2027-01-05T21:00:00+08:00"}, "写晚了"),
    ({"model": None}, "会话失败"), ({"got": read(win_path="不明")}, "字段缺")])
def test_late_nameless_or_broken_writes_nothing(tmp_path, kw, reason):
    with pytest.raises(jf.FinalError) as e:
        _freeze(tmp_path, **kw)
    assert e.value.reason == reason and list(tmp_path.iterdir()) == []


def test_exactly_five_minutes_before_is_in_time(tmp_path):
    assert _freeze(tmp_path, at="2027-01-05T19:55:00+08:00").exists()


def test_a_file_from_another_ruler_or_edited_time_does_not_count(tmp_path):
    doc = json.loads(_freeze(tmp_path).read_text("utf-8"))
    assert jf.frozen_error({**doc, "ruler": {"version": "jf2", "sha": "x"}}) == "尺子不同"
    assert jf.frozen_error({**doc, "written_at": "2027-01-05T19:56:00+08:00"}) == "写晚了"
    assert jf.frozen_error({**doc, "price": {}}) == "没价" and jf.frozen_error({}) == "字段缺"
