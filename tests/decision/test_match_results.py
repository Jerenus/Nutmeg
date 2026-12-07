import json
from pathlib import Path

import pytest

from nutmeg.decision.match_results import (
    board_outcomes,
    bridge_results,
    day_rows,
    outcome_90,
    outcomes,
)


def _jc(data: Path, doc) -> None:
    (data / "jczq").mkdir(parents=True, exist_ok=True)
    (data / "jczq" / "jc-results.json").write_text(
        doc if isinstance(doc, str) else json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_outcome_90_uses_sporttery_face_codes():
    assert outcome_90(2, 1) == "3" and outcome_90(1, 1) == "1" and outcome_90(0, 3) == "0"
    assert outcome_90(0, 0) == "1"


def test_board_outcomes_derives_every_finished_match_in_code_order(tmp_path: Path):
    _jc(tmp_path, {"2026-10-06": {
        "周二002": {"match_id": "9", "ft_home": 0, "ft_away": 1, "ht_home": 0, "ht_away": 0},
        "周二001": {"match_id": "8", "ft_home": 2, "ft_away": 2},
        "周二003": {"match_id": "7", "ft_home": None, "ft_away": None},
    }})
    got = board_outcomes(tmp_path, "2026-10-06")
    assert got == {"周二001": {"outcome_90": "1", "goals_h": 2, "goals_a": 2},
                   "周二002": {"outcome_90": "0", "goals_h": 0, "goals_a": 1,
                               "ht_h": 0, "ht_a": 0}}
    assert list(got) == ["周二001", "周二002"]
    assert set(day_rows(tmp_path, "2026-10-06")) == {"周二001", "周二002", "周二003"}


def test_board_outcomes_keeps_half_time_so_hafu_legs_settle(tmp_path: Path):
    """2026-12-07：`outcomes()` 丢了半场比分，20261204-J1 的半全场腿在复盘编码里永远「待结」。"""
    from nutmeg.decision.betslip import BetSlip, SlipLeg, settle_slip

    _jc(tmp_path, {"2026-12-04": {
        "周五008": {"match_id": "1", "ft_home": 0, "ft_away": 2, "ht_home": 0, "ht_away": 2},
        "周五003": {"match_id": "2", "ft_home": 3, "ft_away": 5, "ht_home": 2, "ht_away": 2},
    }})
    results = board_outcomes(tmp_path, "2026-12-04")
    assert (results["周五008"]["ht_h"], results["周五008"]["ht_a"]) == (0, 2)
    slip = BetSlip(slip_id="J-hafu", channel="jczq", placed_at="2026-12-04", combo_sizes=(1,),
                   legs=[SlipLeg(key="周五008", market="hafu", selections=("aa",), odds=(3.2,)),
                         SlipLeg(key="周五003", market="hafu", selections=("hd",), odds=(17.0,))])
    s = settle_slip(slip, results)
    assert s.pending_legs == 0 and s.won_legs == 1        # 负负中；平负（开出）≠ 胜平
    assert s.payout_yuan == pytest.approx(3.2 * 2)


def test_unsealed_missing_or_corrupt_source_is_empty_not_an_error(tmp_path: Path):
    assert board_outcomes(tmp_path, "2026-10-06") == {}           # 文件不存在
    _jc(tmp_path, "{not json")
    assert board_outcomes(tmp_path, "2026-10-06") == {}           # 损坏
    _jc(tmp_path, {"2026-10-05": {"周一001": {"ft_home": 1, "ft_away": 0}}})
    assert board_outcomes(tmp_path, "2026-10-06") == {}           # 当日未封存
    assert outcomes({"周一001": {"ft_home": "3", "ft_away": "1"}}) == {
        "周一001": {"outcome_90": "3", "goals_h": 3, "goals_a": 1}}


def test_bridge_results_writes_results_90_for_yesterday(tmp_path: Path):
    data = tmp_path / "data"
    (data / "jczq").mkdir(parents=True)
    (data / "jczq" / "jc-results.json").write_text(json.dumps({
        "2026-09-22": {"周二001": {"match_id": "1", "ft_home": 2, "ft_away": 0},
                       "周二002": {"match_id": "2", "ft_home": None, "ft_away": None}},
    }), encoding="utf-8")
    report = bridge_results(data_dir=data, date="2026-09-23")
    results_path = data / "daily" / "2026-09-23" / "results-90.json"
    doc = json.loads(results_path.read_text(encoding="utf-8"))
    assert doc == {"周二001": {"outcome_90": "3", "goals_h": 2, "goals_a": 0}}
    assert report == {"source_day": "2026-09-22", "written": 1, "missing": ["周二002"],
                      "unsealed": False}


def test_bridge_results_without_source_day_writes_nothing(tmp_path: Path):
    data = tmp_path / "data"
    (data / "jczq").mkdir(parents=True)
    (data / "jczq" / "jc-results.json").write_text("{}", encoding="utf-8")
    report = bridge_results(data_dir=data, date="2026-09-23")
    assert report == {"source_day": "2026-09-22", "written": 0, "missing": [],
                      "unsealed": False}
    assert not (data / "daily" / "2026-09-23" / "results-90.json").exists()
