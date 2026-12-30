"""把冷场留在票里：写法的定义、拟合段的闸、奖金注数。"""
import itertools
import math

import pytest

from experiments import cold_keep_backtest as c
from nutmeg.decision import slip_group

FAIR = {str(i): {"home": 0.80 - 0.03 * i, "draw": 0.12 + 0.02 * i, "away": 0.08 + 0.01 * i}
        for i in range(1, 15)}
MODEL = {"M1": {"coef": [-5.0, 1.1, 0.8], "sd": 0.6}}


def test_every_writing_has_nine_matches_within_the_cap():
    got = c.write(FAIR, 64, MODEL)
    assert set(got) == {"W0", *c.OTHERS} - {"D0"}
    assert all(len(f) == 9 and c.base.notes(f) <= 64 for f in got.values())
    hot = c.hottest(got["W0"], FAIR, 2)
    assert hot == ["1", "2"]
    assert got["换1"]["1"] == "10" and got["换2"]["2"] == "10"
    assert "1" not in got["丢1"] and not {"1", "2"} & set(got["丢2"])
    assert got["防2"]["1"] == got["防2"]["2"] == "31"
    p = {n: slip_group.p_all([f], FAIR) for n, f in got.items()}
    assert p["W0"] == max(p.values())
    assert p["折中"] >= c.FLOOR * p["W0"]


def test_prize_weighted_ticket_maximises_expected_prize():
    slope = c.slopes(FAIR, MODEL)
    assert [slope["1"], slope["7"], slope["8"]] == [1.1, 1.1, 0.8]

    def value(t):
        """未归一的期望奖金：选的场取所选面，没选的场取全部三面。"""
        return math.prod(sum(FAIR[n][c.KEY[f]] ** (1 - slope[n]) for f in t.get(n, "310"))
                         for n in FAIR)
    best = c.tp.best_single(c.tilt(FAIR, slope, 1.0), c.NOS, 2, pick=9)
    singles = [{n: f for n, f in zip(nine, faces, strict=True)}
               for nine in (c.NOS[:9], c.NOS[5:]) for faces in itertools.product("310", repeat=9)]
    assert value(best) >= max(map(value, singles)) - 1e-12


def test_fit_refuses_the_reading_segment():
    with pytest.raises(ValueError):
        c.front(lambda issue: 1 / 0, "26143")


def test_pay_counts_void_faces_and_second_prize():
    row = {"renjiu": {"stake_amount": 100}, "sfc_first": {"stake_amount": 1000},
           "sfc_second": {"stake_amount": 10}}
    nine = {str(i): "3" for i in range(1, 9)} | {"9": "31"}
    assert c.pay(nine, ["3"] * 14, row, "rj") == 100
    assert c.pay(nine, ["3"] * 8 + ["*"] + ["3"] * 5, row, "rj") == 200
    full = {str(i): "3" for i in range(1, 14)} | {"14": "31"}
    assert c.pay(full, ["3"] * 14, row, "sfc") == 1010
    assert c.pay(full, ["3"] * 13 + ["0"], row, "sfc") == 20


def test_ratio_and_gap():
    a = [{"prize": p, "cost": 10} for p in (100, 0, 20, 0)]
    b = [{"prize": 0, "cost": 10}] * 4
    assert (c.ratio(a), c.ratio(a, 1)) == (3.0, 0.5)
    g = c.gap(a, b)
    assert g["diff"] == 3.0 and g["ci"][0] >= 0 and g["wide"][1] >= g["ci"][1]


def test_simulation_with_slope_one_gives_every_writing_the_same_return():
    model = {"M1": {"coef": [-8.0, 1.0, 1.0], "sd": 0.01}}
    fair = {n: {"home": 0.5, "draw": 0.3, "away": 0.2} for n in FAIR}
    w = {"W0": {n: "3" if int(n) < 3 else "31" for n in c.NOS[:9]},
         "D0": {n: "10" if int(n) < 3 else "30" for n in c.NOS[5:]}}
    got = c.simulate([{"fair": fair, "甲": w}] * 5, "甲", ("W0", "D0"), model)
    assert got["D0"]["mean"] == pytest.approx(got["W0"]["mean"], rel=0.15)
