"""`nutmeg.data.prices`：去水的唯一实现。"""
import math

import pytest

from nutmeg.data.prices import devig, devig_power

ODDS = {"home": 1.45, "draw": 4.40, "away": 7.00}


def test_beta_one_is_proportional():
    assert devig_power(ODDS, 1.0) == pytest.approx(devig(ODDS), abs=1e-12)
    assert devig_power(ODDS, 1.0, fixed=("draw",)) == pytest.approx(devig(ODDS), abs=1e-12)


def test_sums_to_one_and_tilts_towards_favourite():
    base, tilted = devig(ODDS), devig_power(ODDS, 1.1)
    assert math.isclose(sum(tilted.values()), 1.0, abs_tol=1e-12)
    assert tilted["home"] > base["home"]
    assert tilted["away"] < base["away"]


def test_fixed_face_keeps_proportional_value():
    base, tilted = devig(ODDS), devig_power(ODDS, 1.1, fixed=("draw",))
    assert tilted["draw"] == pytest.approx(base["draw"], abs=1e-12)
    assert math.isclose(sum(tilted.values()), 1.0, abs_tol=1e-12)
    ratio = (1 / ODDS["home"]) ** 1.1 / (1 / ODDS["away"]) ** 1.1
    assert tilted["home"] / tilted["away"] == pytest.approx(ratio, rel=1e-12)


def test_unusable_prices_are_dropped_like_devig():
    odds = {"home": 1.5, "draw": 0, "away": "x"}
    assert devig_power(odds, 1.1) == devig(odds) == {"home": 1.0}
    assert devig_power({}, 1.1) == {}
