"""按价极致形回放：概率、作废场、区间和不碰段的闸。"""
import json

import pytest

from experiments import holdout
from experiments import price_shape_backtest as b
from nutmeg.decision import slip_group

FAIR = {str(i): {"home": 0.6, "draw": 0.25, "away": 0.15} for i in range(1, 15)}
NINE = [str(i) for i in range(1, 10)]


def test_judge_counts_dead_cells_and_prizes():
    codes = ["3"] * 13 + ["1"]
    row = {"sfc_first": {"stake_amount": 1000}, "sfc_second": {"stake_amount": 10},
           "renjiu": {"stake_amount": 50}}
    hit = b.judge({**{str(i): "3" for i in range(1, 14)}, "14": "31"}, FAIR, codes, row, "sfc")
    miss = b.judge({**{str(i): "3" for i in range(2, 15)}, "1": "31"}, FAIR, codes, row, "sfc")
    assert (hit["hit"], hit["prize"], hit["p"]) == (True, 1010, pytest.approx(0.6 ** 13 * 0.85))
    assert (miss["dead"], miss["right"], miss["prize"]) == (["14"], 13, 10)
    assert b.judge({n: "3" for n in NINE}, FAIR, codes, row, "rj")["prize"] == 50


def test_void_match_counts_as_right_and_any_p_agrees_with_inclusion_exclusion():
    ts = [{n: "3" for n in NINE}, {**{n: "3" for n in NINE[1:]}, "10": "10"}]
    codes = ["3"] * 14
    assert b.any_p(ts, FAIR, codes) == pytest.approx(slip_group.p_any(ts, FAIR))
    void = ["*", *codes[1:]]
    sure = {**FAIR, "1": {"home": 1.0, "draw": 0.0, "away": 0.0}}
    assert b.any_p(ts, FAIR, void) == pytest.approx(slip_group.p_any(ts, sure))
    assert b.judge(ts[0], FAIR, void, {}, "rj")["p"] == pytest.approx(0.6 ** 8)


def test_interval_covers_the_expected_count_and_flags_a_large_gap():
    lo, hi = b.interval([0.2] * 50, 10)
    assert lo < 10 < hi
    assert b.calib([0.2] * 50, 10)["p_two"] > 0.5
    assert b.calib([0.2] * 50, 25)["p_two"] < 0.001
    assert b.interval([0.2] * 5, 0)[0] == 0


def test_price_is_the_last_snapshot_before_the_deadline_and_holdout_refuses(tmp_path):
    ms = [{"match_no": i, "home": 2, "draw": 4, "away": 4} for i in range(1, 15)]
    for name, at in (("odds", "2026-11-01T14:00:00"), ("odds-revision", "2026-11-01T22:00:00")):
        (tmp_path / f"26999-{name}.json").write_text(json.dumps({"captured_at": at, "matches": ms}))
    issue = {"sale_deadline": "2026-11-01 22:00", "matches": [{"kickoff_bj": "2026-12-23 00:30"}]}
    (tmp_path / "26999-issue.json").write_text(json.dumps(issue))
    got = b.price_a(tmp_path, "26999")
    assert got["source"] == "26999-odds.json" and got["fair"]["1"]["home"] == pytest.approx(0.5)
    with pytest.raises(holdout.HoldoutError):
        b.Results(tmp_path)("26999")
