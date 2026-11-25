"""比赛类型表（系统一的问题表）：赛后按比分打标、赛前由市场价给隐含概率。"""
from __future__ import annotations

import pytest

from nutmeg.decision import match_types as mt

FAIR_HOT = {"3": 0.66, "1": 0.20, "0": 0.14}
FAIR_EVEN = {"3": 0.38, "1": 0.30, "0": 0.32}


def _type(tid, rule, *, flag_at=0.5, followups=()):
    return mt.MatchType(id=tid, name=tid, definition="", rule=rule, flag_at=flag_at,
                        followups=tuple(followups))


def test_favourite_is_the_largest_market_face():
    assert mt.favourite(FAIR_HOT) == ("3", 0.66)
    assert mt.favourite({"3": 0.2, "1": 0.25, "0": 0.55}) == ("0", 0.55)
    assert mt.favourite(None) is None


def test_obs_knows_whether_the_favourite_won():
    won = mt.Obs(ht=(0, 0), ft=(2, 0), fair=FAIR_HOT)
    lost = mt.Obs(ht=(0, 0), ft=(0, 1), fair=FAIR_HOT)
    assert won.fav_won is True and lost.fav_won is False
    assert won.total == 2 and lost.margin == -1


def test_label_post_applies_each_rule_to_the_final_score():
    types = (_type("low", lambda o: o.total <= 1), _type("draw", lambda o: o.margin == 0))
    assert mt.label_post((0, 0), (1, 0), FAIR_EVEN, types=types) == {"low": True, "draw": False}


def test_label_post_is_none_when_a_rule_lacks_its_data():
    types = (_type("late", lambda o: None if o.ht is None else o.ht == (0, 0) and o.total > 0),)
    assert mt.label_post(None, (1, 0), FAIR_EVEN, types=types) == {"late": None}
    assert mt.label_post((0, 0), (1, 0), FAIR_EVEN, types=types) == {"late": True}


def test_implied_sums_the_market_score_matrix_over_cells_the_rule_accepts():
    types = (_type("draw", lambda o: o.margin == 0), _type("fav_fail", lambda o: not o.fav_won))
    got = mt.implied(FAIR_HOT, types=types)
    assert got["draw"] == pytest.approx(0.20, abs=0.01)
    assert got["fav_fail"] == pytest.approx(0.34, abs=0.01)


def test_implied_is_none_for_rules_that_need_the_half_time_score():
    types = (_type("late", lambda o: None if o.ht is None else o.ht == (0, 0)),)
    assert mt.implied(FAIR_HOT, types=types) == {"late": None}


def test_classify_flags_types_at_or_above_their_threshold():
    types = (_type("draw", lambda o: o.margin == 0, flag_at=0.28),
             _type("fav_fail", lambda o: not o.fav_won, flag_at=0.30))
    card = mt.classify(FAIR_HOT, types=types, at="2026-11-24T10:00:00+08:00")
    assert card["version"] == mt.VERSION and card["source"] == "market_implied"
    assert card["flagged"] == ["fav_fail"]
    assert set(card["probs"]) == {"draw", "fav_fail"}
    assert card["captured_at"] == "2026-11-24T10:00:00+08:00"


def test_classify_without_a_price_flags_nothing():
    card = mt.classify(None, types=(_type("draw", lambda o: o.margin == 0),), at="x")
    assert card["probs"] == {"draw": None} and card["flagged"] == []


def test_followups_come_from_the_flagged_types_in_table_order():
    q1 = mt.Followup(id="a", text="问一", options=("yes", "no", "unknown"))
    q2 = mt.Followup(id="b", text="问二", options=("home", "away", "none", "unknown"))
    types = (_type("x", lambda o: True, followups=(q1,)),
             _type("y", lambda o: True, followups=(q2,)))
    assert [q.id for q in mt.followups_for(["y", "x"], types=types)] == ["a", "b"]
    assert mt.followups_for(["nope"], types=types) == []


# ---- 类型表 t0（草案）本身 ----

HOT = {"3": 0.62, "1": 0.22, "0": 0.16}
MILD = {"3": 0.50, "1": 0.27, "0": 0.23}
EVEN = {"3": 0.38, "1": 0.30, "0": 0.32}


def _on(ht, ft, fair, axis):
    labels = mt.label_post(ht, ft, fair)
    return [t.id for t in mt.TYPES if t.axis == axis and labels[t.id]]


@pytest.mark.parametrize("axis", ["result", "shape", "path"])
def test_each_axis_puts_every_match_in_exactly_one_class(axis):
    for fair in (HOT, MILD, EVEN, {"3": 0.16, "1": 0.22, "0": 0.62}):
        for ht in ((0, 0), (1, 0), (0, 1), (1, 1), (2, 0), (0, 2)):
            for extra in ((0, 0), (1, 0), (0, 1), (2, 1), (0, 3), (3, 3)):
                ft = (ht[0] + extra[0], ht[1] + extra[1])
                assert len(_on(ht, ft, fair, axis)) == 1, (axis, fair, ht, ft)


def test_result_axis_reads_the_market_band_and_whether_the_favourite_won():
    assert _on((0, 0), (2, 0), HOT, "result") == ["hot_win"]
    assert _on((0, 0), (1, 1), HOT, "result") == ["hot_held"]
    assert _on((0, 0), (0, 1), HOT, "result") == ["hot_lost"]
    assert _on((0, 0), (1, 0), MILD, "result") == ["mild_win"]
    assert _on((0, 0), (1, 1), MILD, "result") == ["mild_miss"]
    assert _on((0, 0), (0, 1), EVEN, "result") == ["even_split"]
    assert _on((0, 0), (0, 0), EVEN, "result") == ["even_draw"]


def test_shape_axis_reads_only_the_final_score():
    shape = {(0, 0): "dull_draw", (1, 1): "low_draw", (2, 2): "open_draw", (1, 0): "shutout_win",
             (0, 2): "shutout_win", (2, 1): "tight_win", (3, 1): "open_win", (2, 3): "open_win",
             (3, 0): "rout", (1, 4): "rout"}
    for ft, want in shape.items():
        assert _on((0, 0), ft, EVEN, "shape") == [want], ft


def test_path_axis_reads_half_time_against_full_time():
    path = {((1, 0), (3, 0)): "lead_extend", ((1, 0), (1, 0)): "lead_hold",
            ((2, 0), (2, 1)): "lead_hold", ((0, 0), (0, 1)): "deadlock_break",
            ((1, 1), (2, 1)): "level_break", ((0, 1), (2, 1)): "comeback",
            ((1, 0), (1, 1)): "pegged_back", ((0, 0), (1, 1)): "level_through",
            ((0, 0), (0, 0)): "level_through"}
    for (ht, ft), want in path.items():
        assert _on(ht, ft, EVEN, "path") == [want], (ht, ft)


def test_path_and_half_time_flags_need_the_half_time_score():
    labels = mt.label_post(None, (2, 1), HOT)
    assert all(labels[t.id] is None for t in mt.TYPES if t.axis == "path")
    assert labels["second_half_surge"] is None and labels["fav_trailing_ht"] is None
    assert labels["upset"] is False


def test_flags_are_the_cross_cutting_patterns():
    on = lambda ht, ft, fair: set(_on(ht, ft, fair, "flag"))  # noqa: E731
    assert on((0, 0), (1, 1), HOT) == {"upset", "stalemate"}
    assert on((0, 0), (0, 1), HOT) == {"upset", "dog_win", "cagey"}
    assert on((1, 1), (3, 2), EVEN) == {"shootout", "second_half_surge"}
    assert on((0, 1), (2, 1), HOT) == {"fav_trailing_ht"}
    assert on((1, 0), (2, 0), HOT) == set()


def test_result_axis_and_upset_are_unknown_without_a_price():
    labels = mt.label_post((0, 0), (1, 1), None)
    assert all(labels[t.id] is None for t in mt.TYPES if t.axis == "result")
    assert labels["upset"] is None and labels["stalemate"] is True


def test_only_the_five_decision_types_carry_followups_and_a_threshold():
    asking = {t.id for t in mt.TYPES if t.followups}
    assert asking == {"upset", "stalemate", "shootout", "cagey", "rout"}
    assert all(t.flag_at is not None for t in mt.TYPES if t.id in asking)
    assert all(t.flag_at is None for t in mt.TYPES if t.id not in asking)
    ids = [q.id for t in mt.TYPES for q in t.followups]
    assert len(ids) == len(set(ids))
    assert all("unknown" in q.options for t in mt.TYPES for q in t.followups)


def test_market_implied_card_covers_final_score_types_only():
    card = mt.classify(HOT, at="x")
    assert card["probs"]["upset"] == pytest.approx(0.38, abs=0.01)
    assert card["probs"]["lead_hold"] is None
    by_axis = sum(card["probs"][t.id] for t in mt.TYPES if t.axis == "shape")
    assert by_axis == pytest.approx(1.0, abs=0.001)


def test_every_type_has_an_english_name_and_definition_for_system_one_output():
    assert set(mt.NAMES_EN) == {t.id for t in mt.TYPES}
    for name, definition in mt.NAMES_EN.values():
        assert name and definition and not any("一" <= ch <= "鿿" for ch in name + definition)
    assert mt.english("upset") == ("Upset", "The favourite (>=57%) fails to win")
