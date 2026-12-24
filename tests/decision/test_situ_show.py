"""局面标记改名与收紧（2026-12-24）：旧标签逐条不变，收紧只发生在显示层，核不了的不猜。"""
# ruff: noqa: E501
import json
from pathlib import Path

import pytest

from nutmeg.decision import packet_situ, s1_calib, s1_hot, s1_library
from nutmeg.decision import s1_situations as ss
from nutmeg.decision import situ_show as sh

FROZEN = Path("tests/fixtures/s1_situations_v4_frozen.jsonl")
IDS = ("band_A band_B band_b band_C fav_away close_match cup continental national fav_short_rest "
       "fav_less_rest fav_next_soon long_break anchor_fail hole_fav fav_absence dog_absence spine_gap "
       "fav_overpriced turmoil two_way dog_route_real crash_candidate context_flag hole_fav_unpriced "
       "hole_gate2 hole_gate3 warn2 fav_fatigue_high fatigue_two_step fav_obs_open fav_profile_stale").split()
FAIR = {"3": 0.55, "1": 0.25, "0": 0.20}


def test_old_labels_are_unchanged_on_frozen_research():
    """夹具＝改名前（v4）的代码在 60 场旧研究上算出的标签，不含赛果。这条红了＝旧口径被改了。"""
    rows = [json.loads(x) for x in FROZEN.read_text("utf-8").splitlines()]
    assert len(rows) == 60 and not any("result" in r["row"] for r in rows)
    for r in rows:
        got = ss.situations(ss.view_from_sample(r["row"]))
        assert [k for k, x in got.items() if x is True] == r["on"], r["row"]["key"]
        assert [k for k, x in got.items() if x is None] == r["none"], r["row"]["key"]


def test_ids_order_version_and_training_tables_are_unchanged():
    assert [s.id for s in ss.SITUATIONS] == IDS and ss.VIEW_VERSION == "v4"
    assert list(s1_calib.FEATURES) == IDS
    assert s1_hot.CORE == ("fatigue_two_step", "hole_gate3", "anchor_fail", "warn2")
    assert s1_library.WARN == ("anchor_fail", "warn2", "fatigue_two_step", "hole_fav_unpriced",
                               "crash_candidate", "fav_overpriced", "turmoil", "two_way", "fav_obs_open")


def test_former_names_map_to_ids():
    assert ss.FORMER["更衣室动荡"] == "turmoil" and ss.FORMER["锚方 fail"] == "anchor_fail"
    assert ss.FORMER["翻车两步成立"] == "fatigue_two_step"
    assert len(ss.FORMER) == 16 and set(ss.FORMER.values()) <= set(IDS)
    assert set(sh.TIGHT) == {"hole_fav", "context_flag", "long_break", "fav_less_rest", "spine_gap"}
    assert not set(sh.TIGHT) & set(s1_library.WARN)      # 收紧不改「信号」计数


def _show(research=None, load=None, competition="德甲"):
    v = ss.view_from_live(key="k", kickoff="2026-12-20 01:30", fair=FAIR, price_src="given",
                          competition=competition, research_raw=research or {"anchor_side": "home"},
                          load_row=load)
    s = ss.situations(v)
    return sh.show(v, research, s), s, v


def _load(fav, dog):
    return {"home_load": {"rest_days": fav, "long_break": fav >= 12},
            "away_load": {"rest_days": dog, "long_break": dog >= 12}}


@pytest.mark.parametrize("flags,crash,want", [
    (["dressing_room_turmoil", "two_way_instability"], [], None),
    (["dressing_room_turmoil（临时主帅带队）"], [], None),
    ([], [], None),
    (["two_way_instability", "venue_anomaly"], [], "场地特殊"),
    ([], ["opening_new_coach_debut", "主队连续 5 场失球"], "开季新帅首秀、主队连续 5 场失球"),
])
def test_context_flag_shows_only_other_flags_and_names_them(flags, crash, want):
    got, old, _ = _show({"license_questions": {"q4_no_context_flag": False},
                         "nondirectional_flags": flags, "crash_markers": crash})
    assert old["context_flag"] is True                     # 旧标签照旧亮
    assert ("context_flag" in got["on"]) is (want is not None)
    if want:
        assert sh.card_name("context_flag", got["notes"]) == f"有别的变数（旧名：有情境旗）：{want}"


@pytest.mark.parametrize("fav,dog,shown", [(4, 7, True), (5, 7, True), (6, 9, False), (4, 35, False)])
def test_less_rest_needs_a_short_rest(fav, dog, shown):
    got, old, _ = _show(load=_load(fav, dog))
    assert old["fav_less_rest"] is True and ("fav_less_rest" in got["on"]) is shown


def test_long_break_treats_over_30_days_as_a_ledger_gap_except_for_national_teams():
    got, _, _ = _show(load=_load(14, 40))
    assert got["basis"]["long_break"] == {"side": "home", "basis": "主：休 14 天", "src": "赛程台账"}
    assert "休息天数（客：休 40 天，赛程可能没收全）" in got["gaps"]
    got, old, _ = _show(load=_load(40, 6))
    assert old["long_break"] is True and "long_break" not in got["on"]
    got, _, _ = _show(load=_load(40, 40), competition="欧国联")
    assert got["basis"]["long_break"]["side"] == "both" and got["gaps"] == [sh.NO_NEXT]


def test_hole_needs_a_place_and_shows_only_the_top_level():
    def on(unit, strength="real", scores=True):
        got, old, _ = _show({"hole_location": {"side": "home", "unit": unit, "priced_in": False},
                             "license_questions": {"q3a_opponent_scores": scores},
                             "strength_balance": {"underdog_path": {"side": "away", "strength": strength}}})
        assert old["hole_fav"] is True
        return [k for k in got["on"] if k.startswith("hole")], got["notes"]
    assert on("defense")[0] == ["hole_fav_unpriced", "hole_gate3"]
    assert on("defense", "weak")[0] == ["hole_fav_unpriced", "hole_gate2"]
    assert on("defense", "weak", False)[0] == ["hole_fav", "hole_fav_unpriced"]
    ids, notes = on("none")
    assert ids == ["hole_fav_unpriced"] and notes["hole_fav_unpriced"] == "研究没写洞在哪个位置"


def test_spine_gap_needs_a_named_strong_side():
    raw = {"license_questions": {"q1_spine": False}}
    for side, shown in (("home", True), ("none", False), (None, False)):
        got, old, _ = _show({**raw, "anchor_side": side})
        assert old["spine_gap"] is True and ("spine_gap" in got["on"]) is shown


def test_unverifiable_card_keeps_the_old_condition_and_says_so():
    old = {"context_flag": True, "long_break": True, "turmoil": True, "fav_next_soon": None}
    got = sh.show(None, None, old)
    assert got["on"] == ["long_break", "turmoil", "context_flag"]
    assert sh.card_name("long_break", got["notes"]) == "有一队歇了 12 天以上（旧名：长歇后；旧条件）"
    assert sh.card_name("context_flag", got["notes"]) == "有别的变数（旧名：有情境旗；旧条件）"
    # 台账在写卡之后变了：现在的输入连旧条件都不亮 → 也按旧条件显示
    _, _, v = _show(load=_load(6, 6))
    assert sh.show(v, {}, {"fav_less_rest": True})["notes"] == {"fav_less_rest": "旧条件"}


def test_names_on_the_card():
    assert sh.card_name("band_A") == "热门 A 档"
    assert sh.card_name("hole_fav") == "洞在热门"
    assert sh.card_name("fatigue_two_step") == "热门负担重，对手有办法打（旧名：翻车两步成立）"
    assert sh.card_name("crash_candidate") == "强队隐患占两条（旧名：崩塌候选；缺人、赛程密、没动力里占两条）"
    assert sh.card_name("dog_route_real") == "弱方说得出打法（旧名：弱方路线真实；旧记录没分能不能赢球）"


def test_missing_next_match_is_written_as_missing_data():
    entry = {"card": {"situations": {"band_A": True, "fav_next_soon": None}}, "near": None, "reads": {}}
    assert "缺数据：热门马上还有比赛" in packet_situ.render_item(entry)
    entry["card"]["situations"]["fav_next_soon"] = False
    assert "缺数据" not in packet_situ.render_item(entry)


def test_shared_signals_column_uses_short_names():
    assert packet_situ._shared(["two_way", "turmoil", "band_A"]) == "帅位或队内有事、攻防有缺人（+1）"
