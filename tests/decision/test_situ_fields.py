"""三样新提问（2026-12-24）：没填记「缺」、不挡入库、不进正文；只在显示层把三条过渡名分开。"""
# ruff: noqa: E501
import json

import pytest

from nutmeg.decision import flag_rate, packet_situ
from nutmeg.decision import s1_situations as ss
from nutmeg.decision import situ_fields as sf
from nutmeg.decision import situ_show as sh
from nutmeg.decision.research_intake import intake
from nutmeg.decision.research_view import research_block
from nutmeg.decision.s1_model import text_block

FAIR = {"3": 0.55, "1": 0.25, "0": 0.20}


def _side(**kw):
    return {"bench": "stable", "conflict": "no", "basis": "", "missing_attack": [],
            "missing_defence": [], **kw}


def _notes(home=None, away=None, leads="win"):
    return {"home": _side(**(home or {})), "away": _side(**(away or {})), "underdog_path_leads_to": leads}


def _research(notes=None, **kw):
    doc = {"captured_at": "2026-12-27T10:00:00+08:00", "summary": "摘要", "anchor_side": "home",
           "stance": {"face": "3"}, "confidence": 3,
           "nondirectional_flags": ["two_way_instability", "dressing_room_turmoil"],
           "strength_balance": {"home_state": "主", "away_state": "客",
                                "underdog_path": {"side": "away", "exists": True, "strength": "real",
                                                  "routes": ["反击", "定位球"]}}, **kw}
    return doc if notes is None else {**doc, "situation_notes": notes}


def _show(research, fair=FAIR):
    v = ss.view_from_live(key="k", kickoff="2026-12-28 01:30", fair=fair, price_src="given",
                          competition="德甲", research_raw=research, load_row=None)
    return sh.show(v, research, ss.situations(v)), ss.situations(v)


def test_old_research_reads_missing_and_keeps_the_interim_names():
    got = sf.read(_research())
    assert got["home"]["bench"] == got["away"]["missing_attack"] == got["leads_to"] == "缺"
    shown, _ = _show(_research())
    assert [k for k in shown["on"] if k in ("turmoil", "two_way", "dog_route_real")] == [
        "turmoil", "two_way", "dog_route_real"]
    assert not set(shown["on"]) & set(sh.NEW) and not shown["titles"]


@pytest.mark.parametrize("bad", [None, [], "x", {"home": "x"}, {"home": {"bench": 3, "missing_attack": "没有"}},
                                 {"underdog_path_leads_to": ["win"]}, {"home": {"missing_defence": [1, None]}}])
def test_bad_shapes_read_missing_and_never_block_intake(bad):
    doc = {**_research(), "situation_notes": bad}
    plain, got = intake(_research(), {"match_no": 1, "name": "x"}), intake(doc, {"match_no": 1, "name": "x"})
    assert got.blocked == plain.blocked and got.intake_warn == plain.intake_warn
    assert got.leg["situation_notes"] == sf.read(None)
    _show(doc)


def test_new_fields_do_not_move_any_old_label_or_the_research_text():
    """旧标签、训练用的研究块、F30 读的正文六节：有没有这一格都一样。"""
    full = _research(_notes({"bench": "pressure", "conflict": "yes", "basis": "欠薪",
                             "missing_attack": ["甲"], "missing_defence": ["乙"]}))
    assert _show(full)[1] == _show(_research())[1]
    kick = "2026-12-28T01:30:00+08:00"
    assert research_block(full, "3", kick) == research_block(_research(), "3", kick)
    assert text_block(full) == text_block(_research())


def test_turmoil_splits_by_side():
    got, old = _show(_research(_notes({"bench": "pressure", "basis": "限期两场"},
                                      {"bench": "caretaker", "conflict": "yes", "basis": "队长被停训"})))
    assert old["turmoil"] is True and "turmoil" not in got["on"]
    assert got["basis"]["bench_pressure"] == {"side": "home", "basis": "限期两场", "src": "研究写明"}
    assert got["basis"]["bench_new"]["side"] == got["basis"]["team_conflict"]["side"] == "away"
    assert sh.card_name("team_conflict") == "队内闹矛盾（旧名：更衣室动荡）"
    # 两队都答了「稳、没有冲突」→ 过渡名也不亮
    assert not {"turmoil", "bench_pressure", "bench_new", "team_conflict"} & set(_show(_research(_notes()))[0]["on"])
    # 一队没查到、又一条都没亮 → 留过渡名，不当没有
    assert "turmoil" in _show(_research(_notes(away={"bench": "not_found"})))[0]["on"]


def test_both_ends_needs_the_same_team():
    split = _notes({"missing_attack": ["甲"]}, {"missing_defence": ["乙"]})
    assert not {"both_ends", "two_way"} & set(_show(_research(split))[0]["on"])      # 两队各缺一头
    got, _ = _show(_research(_notes({"missing_attack": ["甲"], "missing_defence": ["乙", "丙"]})))
    assert got["basis"]["both_ends"] == {"side": "home", "basis": "进攻端缺 甲；防守端缺 乙、丙", "src": "研究写明"}
    assert "two_way" in _show(_research(_notes({"missing_attack": "not_found"})))[0]["on"]


def test_dog_route_splits_into_a_plan_and_a_way_to_win():
    got, _ = _show(_research(_notes(leads="win")))
    assert "dog_can_win" in got["on"] and got["titles"]["dog_route_real"] == "弱方有具体打法"
    got, _ = _show(_research(_notes(leads="draw")))
    assert "dog_can_win" not in got["on"] and got["notes"]["dog_route_real"] == "研究说主要通向平局"
    close, _ = _show(_research(_notes(leads="win")), {"3": 0.38, "1": 0.27, "0": 0.35})
    assert "dog_can_win" not in close["on"]                    # 两队接近的场不亮
    assert "dog_can_win" not in sh.NEW_SIGNAL                  # 点亮率没见过，先不当信号


def test_card_and_tag_render_the_new_names():
    research = _research(_notes({"bench": "pressure", "basis": "<i>限期</i>"}))
    shown, old = _show(research)
    entry = {"card": {"situations": old, "show": shown, "tag_basis": {}}, "near": None, "reads": {},
             "teams": ("甲队", "乙队")}
    page = packet_situ.render_item(entry)
    assert "<b>帅位不稳（旧名：更衣室动荡）</b>｜甲队（主）｜依据（研究写明）：&lt;i&gt;限期" in page
    assert "弱方有具体打法（旧名：弱方路线真实）" in page and "弱方有赢球的路｜乙队（客）" in page
    assert "帅位不稳〔甲队（主）〕" in packet_situ.board_tag(entry)
    assert "帅位不稳〔主队〕" in sh.line(entry["card"])


def test_flag_rate_compares_two_windows_without_results(tmp_path):
    def put(day, i, flags, folder="jczq/daily"):
        path = (tmp_path / folder / day / f"research-{i}.json" if folder == "jczq/daily"
                else tmp_path / "zucai" / f"26190-research-m{i}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"captured_at": f"{day}T10:00:0{i}+08:00", "summary": f"{day}{i}",
                                    "nondirectional_flags": flags}, ensure_ascii=False), encoding="utf-8")
    for i in range(8):
        put("2026-12-20", i, [])
        put("2026-12-27", i, ["dressing_room_turmoil（临时主帅）"])
    put("2026-12-27", 0, ["dressing_room_turmoil"], "zucai")      # 同一份研究存了两处 → 只算一次
    put("2026-12-12", 1, ["two_way_instability"])                # 窗口外
    got = flag_rate.compare(tmp_path, "2026-12-27")
    assert (got["n_before"], got["n_after"]) == (8, 8)
    row = got["flags"][0]
    assert (row["before"], row["after"]) == (0, 8) and row["ci"][0] > 0
    text = flag_rate.render(got)
    assert "更衣室动荡：前 0.0%（0/8） 后 100.0%（8/8） 差 +100.0pp" in text and "要看一眼" in text
    assert "比不了" in flag_rate.render(flag_rate.compare(tmp_path, "2027-01-20"))
