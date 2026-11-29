"""业务日历：定时器时刻从停售时刻算出来，到点只响一次；`due` 只读。"""
from datetime import datetime

from nutmeg.agent import calendar, events
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue

NOW = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)


def test_timers_come_from_the_sale_deadline_and_fire_once(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    timers = calendar.zucai_timers(tmp_path, now=NOW)
    assert {(t.kind, t.at.strftime("%H:%M")) for t in timers} == {
        ("factcheck_due", "12:00"), ("deadline_soon", "19:00")}
    assert calendar.fire(tmp_path, timers, now=NOW) == 1          # 只有 12:00 那个到点
    assert calendar.fire(tmp_path, timers, now=NOW) == 0          # 同一个定时器不响两次
    (e,) = events.after(tmp_path, 0)
    assert (e.topic, e.thread, e.payload["kind"]) == ("agent.timer", "zucai:26999",
                                                      "factcheck_due")
    assert e.payload["at"] == "2026-11-17T12:00+08:00"
    assert e.dedupe_key == "timer:factcheck_due:26999"


def test_closed_issues_have_no_timers(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    later = datetime(2026, 11, 17, 23, 0, tzinfo=BJ)
    assert calendar.zucai_timers(tmp_path, now=later) == []
    assert calendar.zucai_timers(tmp_path / "nowhere", now=NOW) == []


def test_due_lists_ripe_unfired_timers_and_writes_nothing(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    timers = calendar.zucai_timers(tmp_path, now=NOW)
    assert [t.kind for t in calendar.due(tmp_path, timers, now=NOW)] == ["factcheck_due"]
    assert not events.db_path(tmp_path).exists()                  # 只读：不建库、不写事件
    calendar.fire(tmp_path, timers, now=NOW)
    assert calendar.due(tmp_path, timers, now=NOW) == []          # 响过的不再算到点
    late = datetime(2026, 11, 17, 20, 0, tzinfo=BJ)
    assert [t.kind for t in calendar.due(tmp_path, timers, now=late)] == ["deadline_soon"]


def test_packet_timer_only_when_the_drafter_is_on(tmp_path, monkeypatch):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    now = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)
    kinds = {t.kind for t in calendar.zucai_timers(tmp_path, now=now)}
    assert "packet_draft_due" not in kinds
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "shadow")
    timers = {t.kind: t for t in calendar.zucai_timers(tmp_path, now=now)}
    assert timers["packet_draft_due"].at.strftime("%H:%M") == "13:00"
    assert timers["packet_draft_due"].key == "timer:packet_draft_due:26999"



def test_weekly_nominate_timer_only_when_enabled(monkeypatch):
    """S5.3（2026-11-30）：提名开关开着才排周一 03:00 的定时器，去重键带 ISO 周。"""
    monday = datetime(2026, 11, 23, 4, 0, tzinfo=BJ)
    assert calendar.weekly_timers(now=monday) == []
    monkeypatch.setenv("NUTMEG_AGENT_NOMINATE", "true")
    (t,) = calendar.weekly_timers(now=monday)
    assert (t.kind, t.thread, t.key) == ("nominate_due", "ops", "timer:nominate_due:2026-W48")
    assert t.at.strftime("%a %H:%M") == "Mon 03:00"
    thursday = datetime(2026, 11, 26, 12, 0, tzinfo=BJ)
    assert calendar.weekly_timers(now=thursday)[0].key == t.key
