# ruff: noqa: E501  （测试数据一行一场）
"""F32 草稿的计数代码：范围、分组、只读一次、满门槛前不给开出数；没登记没接线。"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from nutmeg.decision import upset_calm as uc
from nutmeg.decision import upset_tier as ut

ROOT = Path(__file__).resolve().parents[2]
CALM = ({"fav_absence": False, "hole_gate3": False, "fatigue_two_step": False}, "none")
DARK = ({"fav_absence": True, "hole_gate3": False, "fatigue_two_step": False}, "fav")
ALERT = ({"fav_absence": True, "hole_gate3": True, "fatigue_two_step": True}, "fav")
GAP = ({"fav_absence": None, "hole_gate3": False, "fatigue_two_step": False}, "none")


@pytest.fixture(autouse=True)
def _flags(monkeypatch):
    monkeypatch.setattr("nutmeg.decision.s1_situations.situations", lambda v: v.flags)


def _v(key, kind=CALM, *, face="3", p=0.5, day="2027-01-05", prospective=True):
    flags, rel = kind
    fair = {"3": p, "1": 0.27, "0": round(0.73 - p, 4)}
    return SimpleNamespace(key=key, day=day, kickoff=f"{day}T20:00:00+08:00", face=face, fair=fair, fair_c=fair,
                           fav=max("310", key=fair.get), price_src="read_time", flags=flags,
                           research={"prospective": prospective, "hole": {"rel": rel}})


def test_only_prospective_settled_favourites_from_the_start_day_are_counted():
    views = [_v("ok"), _v("early", day="2026-12-31"), _v("weak", p=0.44), _v("open", face=None),
             _v("late-research", prospective=False), _v("gap", GAP)]
    got = uc.rows(views)
    assert [(r["key"], r["tier"]) for r in got] == [("gap", ut.GAP), ("ok", ut.CALM)]
    assert uc.progress(got, n_min=3) == {"n": 1, "gate": 3, "left": 2,
                                         "tiers": {ut.CALM: 1, ut.ALERT: 0, ut.DARK: 0, ut.GAP: 1}}


def test_before_the_gate_no_outcome_is_shown():
    got = uc.reading(uc.rows([_v("a"), _v("b", DARK, face="0")]), n_min=3)
    assert got["crossed"] is False
    assert not {"main", "groups", "side", "verdict"} & set(got)


def test_the_reading_is_calm_minus_the_rest_on_the_first_n_only():
    views = [_v("a", day="2027-01-02"), _v("b", day="2027-01-03"),
             _v("c", DARK, face="1", day="2027-01-04"), _v("d", ALERT, face="0", day="2027-01-05"),
             _v("e", face="0", day="2027-01-06")]                      # 满门槛之后的场不进
    got = uc.reading(uc.rows(views), n_min=4)
    assert got["keys"] == ["a", "b", "c", "d"] and got["groups"][ut.CALM]["n"] == 2
    # 放心：0 − 50 = −50；其余：100 − 50 = +50
    assert got["main"]["metric_pp"] == pytest.approx(-100)
    half = 1.959964 * (0.25 / 2 + 0.25 / 2) ** 0.5 * 100
    assert got["main"]["ci_high_pp"] == pytest.approx(-100 + half)
    assert got["verdict"] == "成立"


def test_reversed_and_unclear_and_empty_group():
    flip = [_v(f"c{i}", face="0") for i in range(8)] + [_v(f"d{i}", DARK) for i in range(8)]
    assert uc.reading(uc.rows(flip), n_min=16)["verdict"] == "方向反了"
    even = [_v(f"{k}{i}", t, face="30"[i % 2]) for i in range(8) for k, t in (("c", CALM), ("d", DARK))]
    assert uc.reading(uc.rows(even), n_min=16)["verdict"] == "看不出"
    assert uc.reading(uc.rows([_v("a")]), n_min=1)["main"] is None


def test_a_changed_tier_definition_stops_the_count(monkeypatch):
    monkeypatch.setattr(ut, "VERSION", "A6/B2-v2")
    with pytest.raises(ValueError, match="口径变了"):
        uc.rows([])


def test_the_draft_original_is_valid_and_not_registered_or_wired():
    from nutmeg.decision.rsi_loop import GRADED_EXPERIMENTS
    from nutmeg.decision.rsi_prereg import load_registry_doc, require_external_first

    reg = ROOT / "experiments" / "registry"
    doc = load_registry_doc(reg / "_draft_F32.json")
    require_external_first(doc)
    assert not (reg / "F32.json").exists() and uc.EXP_ID not in GRADED_EXPERIMENTS
    assert doc["window"]["n_min"] == doc["falsifier"]["n_min"] == uc.N_MIN
    assert doc["window"]["date_from"] == uc.DATE_FROM
    assert set(doc["exits"].values()) == {"none"} and json.dumps(doc, ensure_ascii=False).count("空仓") == 0
