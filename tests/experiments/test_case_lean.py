# ruff: noqa: E501
"""相似案例卡新问法（草稿）：每场必写一面、和那一面的价比、一场只算一次、没满只给场数、这里起不了会话。"""
import inspect

import pytest

from experiments import case_card
from experiments import case_lean as cl

TARGET = {"no": "1", "home": "甲", "away": "乙", "fav_face": "3", "price": {"主胜": 50.0, "平": 30.0, "客胜": 20.0}}


def _card(lean="主胜", sure="小", no="1", issue="27010", home="甲", kickoff="2027-01-10T22:00:00+08:00", sealed="2027-01-10T18:00:00+08:00", cases=("主胜",)):
    c = cl.card({**TARGET, "no": no, "home": home}, {"lean": lean, "sure": sure, "why": "w", "wrong_if": "i"},
                [{"opened": x} for x in cases], kickoff=kickoff, sealed_at=sealed)
    return {**c, "issue": issue}


def _many(n, **kw):
    return [_card(no=str(i), home=f"队{i}", **kw) for i in range(n)]


def _open(cards, face):
    return {(c["issue"], c["no"]): face for c in cards}


def test_there_is_no_way_to_stand_aside_or_to_start_a_session():
    assert cl.LEAN_SCHEMA["properties"]["lean"]["enum"] == ["主胜", "平", "客胜"]
    assert "none" not in cl.LEAN_PROMPT and not hasattr(cl, "main")
    assert not any("call" in inspect.signature(f).parameters for _, f in inspect.getmembers(cl, inspect.isfunction))


def test_the_old_prompt_is_untouched():
    assert case_card.VERSION == "cc2" and case_card.SHA == "371505195b3c" and cl.SHA != case_card.SHA


@pytest.mark.parametrize("reply, cases", [({"lean": "不动", "sure": "小"}, [{}]), ({"lean": "平", "sure": "很大"}, [{}]), ({"lean": "平", "sure": "小"}, [])])
def test_a_broken_answer_or_no_case_is_not_a_card(reply, cases):
    with pytest.raises(ValueError):
        cl.card(TARGET, {"why": "", "wrong_if": "", **reply}, cases, kickoff="2027-01-10T22:00:00+08:00", sealed_at="2027-01-10T18:00:00+08:00")


@pytest.mark.parametrize("lean, opened, per100", [("主胜", "3", 50), ("主胜", "1", -50), ("平", "1", 70), ("客胜", "3", -20)])
def test_each_match_is_scored_against_the_price_of_the_face_it_names(lean, opened, per100):
    c = _card(lean)
    got = cl.reading([c], _open([c], opened), 1)
    assert got["main"]["per100"] == pytest.approx(per100) and got["main"]["n"] == 1


def test_nothing_but_counts_before_the_threshold():
    cards = _many(4)
    got = cl.reading(cards, _open(cards, "3"), 5)
    assert got["n"] == 4 and got["state"] == "没满，只给场数" and not {"main", "side"} & set(got)


@pytest.mark.parametrize("hits, state", [(100, "成立"), (50, "看不出"), (0, "不成立")])
def test_the_verdict_follows_the_interval(hits, state):
    cards = _many(100)
    opened = {(c["issue"], c["no"]): "3" if i < hits else "0" for i, c in enumerate(cards)}
    got = cl.reading(cards, opened, 100)
    assert got["state"] == state and got["main"]["high"] - got["main"]["low"] == pytest.approx(2 * 1.959964 * 5)


def test_a_match_in_two_issues_counts_once_and_the_first_card_wins():
    late = _card("客胜", no="9", issue="27011", kickoff="2027-01-11T22:00:00+08:00", sealed="2027-01-10T19:00:00+08:00")
    got = cl.reading([late, _card()], {("27010", "1"): "3", ("27011", "9"): "3"}, 1)
    assert got["n"] == 1 and got["main"]["per100"] == pytest.approx(50)
    rematch = _card(issue="27040", kickoff="2027-02-20T22:00:00+08:00", sealed="2027-02-20T18:00:00+08:00")
    assert cl.reading([_card(), rematch], {("27010", "1"): "3", ("27040", "1"): "3"}, 1)["n"] == 2


def test_void_and_undrawn_matches_do_not_count():
    cards = _many(3)
    assert cl.reading(cards, {("27010", "0"): "3", ("27010", "1"): "*"}, 1)["n"] == 1


def test_side_by_side_rows_show_what_the_favourite_alone_would_have_made():
    cards = [_card("平", "大", no="1", home="队1", cases=("平", "平", "主胜")), _card("主胜", no="2", home="队2", cases=("平", "主胜"))]
    got = cl.reading(cards, _open(cards, "3"), 2)
    assert got["kinds"] == {"热门": 1, "平": 1, "弱方": 0} and got["sures"] == {"小": 1, "中": 0, "大": 1}
    side = got["side"]
    assert side["同一批场闭眼押热门"]["per100"] == pytest.approx(50) and side["把握大"]["per100"] == pytest.approx(-30)
    assert side["照抄旧场开得最多的面"]["n"] == 1 and side["倾向弱方"] == {"n": 0}


@pytest.mark.parametrize("built, sealed, ok", [("17:15", "18:00", True), ("15:04", "18:00", False), ("18:30", "18:00", False), ("17:15", "22:30", False), (None, "18:00", False)])
def test_only_the_price_of_the_closing_day_counts(built, sealed, ok):
    at = lambda t: t and f"2027-01-10T{t}:00+08:00"  # noqa: E731
    assert cl.priced_in_time(at(built), at(sealed), "2027-01-10 22:30") is ok
