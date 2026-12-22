# ruff: noqa: E501  （手算小表，按行对齐）
"""画像第一步脚本：象限、去水、事实卡、对照格、前后半程不串。"""
import importlib.util
from collections import Counter
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "team_profile_stage0.py"
_SPEC = importlib.util.spec_from_file_location("team_profile_stage0_under_test", _PATH)
assert _SPEC and _SPEC.loader
s = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(s)


def _match(i, home, away, hg, ag, **extra):
    return {"div": "E0", "HomeTeam": home, "AwayTeam": away, "FTHG": str(hg), "FTAG": str(ag), "HxG": "1.5", "AxG": "0.5",
            "HS": "10", "AS": "5", "HST": "4", "AST": "2", "kick": f"2026-09-{i + 1:02d}T22:00:00+08:00",
            "AvgCH": "2", "AvgCD": "4", "AvgCA": "4", "AvgC>2.5": "2", "AvgC<2.5": "2", **extra}


def test_reading_has_all_150_clubs_by_league():
    rows = s.load_quadrants()
    assert Counter(r["div"] for r in rows) == {"E0": 20, "SP1": 20, "I1": 20, "D1": 18, "F1": 18, "N1": 18, "P1": 18, "B1": 18}
    assert len({(r["div"], r["fd"]) for r in rows}) == 150
    by = {r["name"]: r for r in rows}
    assert by["Real Madrid"]["q"] == by["Angers"]["q"] == "左上"
    assert by["Kortrijk"]["q"] == "右下" and by["Brighton"]["near"] and not by["Real Madrid"]["near"]


def test_fair_and_spearman():
    assert s.fair("2", "4", "4") == pytest.approx((0.5, 0.25, 0.25))
    assert s.fair("2", "", "4") is None and s.fair("2", None) is None
    assert s.spearman([1, 2, 3], [10, 20, 30]) == pytest.approx(1)
    assert s.spearman([1, 2, 3], [3, 2, 1]) == pytest.approx(-1)
    assert s.ranks([5, 5, 9]) == [0.5, 0.5, 2]


def test_kickoff_is_uk_time_and_unreadable_goes_to_holdout():
    assert s.kickoff_bj({"Date": "21/12/2026", "Time": "20:45"}) == "2026-12-22T04:45:00+08:00"
    assert s.kickoff_bj({"Date": "21/08/2026", "Time": "20:00"}) == "2026-08-22T03:00:00+08:00"
    assert s.kickoff_bj({"Date": "", "Time": ""}) is None


def test_fact_card_uses_team_view_and_marks_missing():
    games = s.team_games([_match(0, "A", "B", 2, 0), _match(1, "B", "A", 1, 1, HxG="", AxG="")])
    card = s.fact_card(games[("E0", "A")])
    assert (card["全季"]["胜"], card["全季"]["平"], card["全季"]["进"], card["全季"]["失"]) == (1, 1, 3, 1)
    assert card["全季"]["xgf"] == 1.5 and card["客场"]["xgf"] == "缺" and card["客场"]["sf"] == 5


def test_contrast_counts_by_hand():
    group = {("E0", "A"): "左下", ("E0", "B"): "右上"}
    got = s.contrast([_match(0, "A", "B", 1, 1), _match(1, "A", "B", 3, 0), _match(2, "A", "B", 0, 1),
                      _match(3, "A", "B", 1, 0, AvgCH="")], group, "左下", "右上")
    assert got["skipped"] == 1
    draw, over, weak = got["平局率·并组"]["其余"], got["大2.5·并组"]["其余"], got["热门没赢·平的占比"]["右上"]
    assert (draw["n"], draw["actual"], draw["implied"], draw["read"]) == (3, 33.3, 25.0, False)
    assert over["actual"] == 33.3 and over["implied"] == 50.0
    assert (weak["n"], weak["actual"], weak["implied"]) == (2, 50.0, 50.0)


def test_split_half_groups_never_see_later_matches():
    pairs = [("A", "B"), ("C", "D"), ("A", "C"), ("B", "D"), ("A", "D"), ("B", "C"), ("A", "B"), ("C", "D")]
    matches = [_match(i, h, a, 1, 0) for i, (h, a) in enumerate(pairs)]
    group, late = s.split_half(matches)
    assert [m["kick"][8:10] for m in late] == ["05", "06", "07", "08"]
    changed = [{**m, "HxG": "9", "HST": "30"} if i >= 4 else m for i, m in enumerate(matches)]
    assert s.split_half(changed)[0] == group
