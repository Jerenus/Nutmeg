"""S5 预算车道（2026-11-17）：在 S4 慢路径预算上加车道——车道 / 跨车道日总 / 周总三道都过才放行，
按最坏值预留、实测回填，降级（登录失效 / 额度用尽）沿用 S4 的同一份记录、所有车道都拒。"""
from datetime import datetime, timedelta

from nutmeg.agent import budget
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import CallResult

NOW = datetime(2026, 11, 17, 10, 0, tzinfo=BJ)


def test_reserve_respects_lane_day_and_week_caps(tmp_path, monkeypatch):
    monkeypatch.setitem(budget.LANES, "packet_draft", {"calls": 20, "usd": 10.0})
    a = budget.reserve_lane(tmp_path, "packet_draft", calls=19, usd_cap=9.0, now=NOW)
    assert a is not None
    assert budget.reserve_lane(tmp_path, "packet_draft", calls=2, usd_cap=0.5, now=NOW) is None
    budget.settle_lane(tmp_path, a, calls_used=15, usd_used=2.0)
    assert budget.reserve_lane(tmp_path, "packet_draft", calls=2, usd_cap=0.5, now=NOW) is not None
    monkeypatch.setattr(budget, "WEEK_TOTAL", {"calls": 18, "usd": 100.0})
    later = NOW + timedelta(days=1)
    assert budget.reserve_lane(tmp_path, "packet_draft", calls=2, usd_cap=0.5, now=later) is None


def test_unknown_lane_is_refused(tmp_path):
    import pytest

    with pytest.raises(ValueError, match="车道"):
        budget.reserve_lane(tmp_path, "nope", calls=1, usd_cap=0.1, now=NOW)
    with pytest.raises(ValueError, match="车道"):
        budget.reserve_lane(tmp_path, budget.TRIAGE_LANE, calls=1, usd_cap=0.1, now=NOW)


def test_overspend_is_recorded_and_blocks(tmp_path, monkeypatch):
    monkeypatch.setitem(budget.LANES, "packet_draft", {"calls": 40, "usd": 10.0})
    a = budget.reserve_lane(tmp_path, "packet_draft", calls=5, usd_cap=5.0, now=NOW)
    budget.settle_lane(tmp_path, a, calls_used=5, usd_used=12.0)     # --max-budget-usd 没卡住
    assert budget.usage(tmp_path, now=NOW)["day"]["packet_draft"]["usd"] == 12.0
    assert budget.reserve_lane(tmp_path, "packet_draft", calls=1, usd_cap=0.1, now=NOW) is None
    budget.settle_lane(tmp_path, a, calls_used=99, usd_used=99.0)     # 同一占位只结一次
    assert budget.usage(tmp_path, now=NOW)["day"]["packet_draft"]["usd"] == 12.0


def test_degraded_blocks_every_lane_and_triage_until_resume(tmp_path):
    budget.mark_degraded(tmp_path, "limit", now=NOW)
    assert budget.degraded(tmp_path, now=NOW) == "limit"
    assert budget.reserve_lane(tmp_path, "packet_draft", calls=1, usd_cap=0.1, now=NOW) is None
    assert budget.gate(tmp_path, now=NOW, check_mode=False).reason == "limit"
    assert budget.degraded(tmp_path, now=NOW + timedelta(days=1)) is None    # 北京日翻页
    budget.resume(tmp_path, now=NOW)
    assert budget.degraded(tmp_path, now=NOW) is None


def test_triage_spend_counts_toward_the_cross_lane_totals(tmp_path, monkeypatch):
    """分诊（S4）每次调用也记进车道账：跨车道日总闸把两条车道一起算。"""
    call_id = budget.reserve(tmp_path, seqs=[1], now=NOW)
    budget.settle(tmp_path, call_id, CallResult(0, "{}", {"cost_usd": 0.5}, None), now=NOW)
    day = budget.usage(tmp_path, now=NOW)["day"]
    assert day[budget.TRIAGE_LANE] == {"calls": 1, "usd": 0.5}
    monkeypatch.setattr(budget, "DAY_TOTAL", {"calls": 3, "usd": 35.0})
    assert budget.reserve_lane(tmp_path, "packet_draft", calls=3, usd_cap=0.1, now=NOW) is None
    held = budget.reserve_lane(tmp_path, "packet_draft", calls=2, usd_cap=0.1, now=NOW)
    assert held is not None
    assert budget.gate(tmp_path, now=NOW, check_mode=False).reason == "total"   # 分诊也被总闸挡
