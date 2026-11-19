"""派发的两处「说成了其实没成」（2026-11-19）：路由复核拒绝要留痕，请求没记上要报错。"""
import json
import sqlite3
from datetime import datetime

import pytest

from nutmeg.agent import dispatch, events, jobs, router, rules
from nutmeg.agent.events import Event
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue
from tests.agent.test_jobs import FakeProc
from tests.agent.test_rules import _card

NOW = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)


def _slow(root, classes=("dispatch",)):
    (root / "agent").mkdir(parents=True, exist_ok=True)
    (root / "agent" / "slow.json").write_text(json.dumps(
        {"mode": "on", "classes": list(classes), "shadow": []}), encoding="utf-8")


def _ctx(root, busy=()):
    return rules.Context(str(root), NOW, frozenset(busy))


def _asked(verb="refresh", seq=9):
    return Event(seq, "e", "agent.dispatch.requested", "zucai:26999", "dispatch", {"verb": verb})


def test_refusal_gives_the_reason_and_agrees_with_the_rule(tmp_path):
    _slow(tmp_path)
    done, todo = _card(research=True), _card()
    assert rules.dispatch_refusal(_asked(), done, _ctx(tmp_path)) is None
    assert rules.dispatch_requested(_asked(), done, _ctx(tmp_path))
    for event, card, ctx, why in (
            (_asked("register"), done, _ctx(tmp_path), "白名单"),
            (_asked(), todo, _ctx(tmp_path), "还没齐"),
            (_asked("fact-check"), todo, _ctx(tmp_path, busy={"factcheck_when_due"}), "在跑")):
        assert why in rules.dispatch_refusal(event, card, ctx)
        assert rules.dispatch_requested(event, card, ctx) == []
    _slow(tmp_path, classes=("human",))
    assert "没开" in rules.dispatch_refusal(_asked(), done, _ctx(tmp_path))
    other = Event(3, "e", "research.done", "zucai:26999", "t", {})
    assert rules.dispatch_refusal(other, done, _ctx(tmp_path)) is None     # 不是派发请求


def test_the_router_records_a_rejected_request_instead_of_dropping_it(tmp_path):
    """前台已经回了「已转路由」；复核不过时事件账与心跳都要留下原因。"""
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    _slow(tmp_path)
    kw = {"spawner": lambda argv, d: FakeProc(), "notifier": lambda a, d: "sent", "sync": False}
    router.tick(tmp_path, now=NOW, **kw)                       # 游标落在最新
    before = len(jobs.recent(tmp_path))
    events.append(tmp_path, "agent.dispatch.requested", "zucai:26999",
                  {"verb": "register", "origin": "x", "key": "k"}, source="forged")
    report = router.tick(tmp_path, now=NOW, **kw)
    (rejected,) = events.recent(tmp_path, "agent.dispatch.rejected")
    assert rejected.thread == "zucai:26999" and rejected.payload["verb"] == "register"
    assert "白名单" in rejected.payload["reason"]
    assert any("派发被拒" in e and "register" in e for e in report.errors)
    assert len(jobs.recent(tmp_path)) == before
    again = router.tick(tmp_path, now=NOW, **kw)               # 拒绝事件自己不再触发什么
    assert len(events.recent(tmp_path, "agent.dispatch.rejected")) == 1
    assert not any("派发被拒" in e for e in again.errors)


def test_a_dry_tick_lists_the_rejection_and_writes_nothing(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    _slow(tmp_path)
    router.tick(tmp_path, now=NOW, spawner=lambda argv, d: FakeProc(),
                notifier=lambda a, d: "sent", sync=False)
    events.append(tmp_path, "agent.dispatch.requested", "zucai:26999",
                  {"verb": "register"}, source="forged")
    report = router.tick(tmp_path, now=NOW, dry_run=True)
    assert any("派发被拒" in e for e in report.errors)
    assert events.recent(tmp_path, "agent.dispatch.rejected") == []


def test_request_fails_loudly_when_the_event_cannot_be_written(tmp_path, monkeypatch):
    """以前用旁路 emit：账写不进也打印「请求已记」，路由永远不会开工。"""
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    _slow(tmp_path)

    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(events, "append", broken)
    with pytest.raises(dispatch.DispatchError, match="没记上"):
        dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli", now=NOW)
    assert dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli", now=NOW,
                            dry_run=True)                       # 预演不写账，不受影响
