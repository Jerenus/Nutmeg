"""路由：分诊作业键 triage:<seq>；派发请求在路由侧复核；开关关着什么都不起。"""
import json

from nutmeg.agent import events, jobs, router, rules
from nutmeg.agent.events import Event
from tests.agent.test_cards import _issue
from tests.agent.test_jobs import FakeProc
from tests.agent.test_rules import NOW, _card


def _slow(root, classes=("human", "news", "watchdog", "dispatch")):
    (root / "agent").mkdir(parents=True, exist_ok=True)
    (root / "agent" / "slow.json").write_text(json.dumps(
        {"mode": "on", "classes": list(classes), "shadow": []}), encoding="utf-8")


def _ctx(root, busy=()):
    return rules.Context(str(root), NOW, frozenset(busy))


def test_triage_rule_is_off_by_default_and_keyed_by_seq(tmp_path):
    e = Event(7, "e", "human.message", "chat", "say", {"text": "现在什么在等我"})
    assert rules.evaluate(e, None, _ctx(tmp_path)) == []
    _slow(tmp_path)
    (a,) = rules.evaluate(e, None, _ctx(tmp_path))
    assert a.key == "triage:7" and a.commands == (
        ("agent", "triage", "--seq", "7", "--data-dir", str(tmp_path)),)
    _slow(tmp_path, classes=("news",))
    assert rules.evaluate(e, None, _ctx(tmp_path)) == []
    done = Event(8, "e", "triage.done", "chat", "triage", {"seq": 7})
    assert rules.evaluate(done, None, _ctx(tmp_path)) == []          # 分诊结果不再触发分诊


def test_dispatch_requests_are_rebuilt_on_the_router_side(tmp_path):
    _slow(tmp_path)
    ok = Event(9, "e", "agent.dispatch.requested", "zucai:26999", "dispatch", {"verb": "refresh"})
    (a,) = [x for x in rules.evaluate(ok, _card(research=True), _ctx(tmp_path))
            if x.rule == "refresh_after_research"]
    assert a.key == rules.job_key("refresh_after_research", "zucai:26999", NOW)
    forged = Event(10, "e", "agent.dispatch.requested", "zucai:26999", "x", {"verb": "register"})
    assert rules.evaluate(forged, _card(research=True), _ctx(tmp_path)) == []
    _slow(tmp_path, classes=("human",))
    assert rules.evaluate(ok, _card(research=True), _ctx(tmp_path)) == []
    _slow(tmp_path)
    ledger = tmp_path / "notifications" / "ledger.jsonl"
    ledger.parent.mkdir(parents=True)
    ledger.write_text(json.dumps({"ts": "2026-11-17T12:00:00+08:00", "kind": "ops.claude-auth",
                                  "status": "sent"}) + "\n", encoding="utf-8")
    # agent.dispatch.requested 只有派发复核这一条规则会接；登录失效 → 什么都不起
    assert rules.evaluate(ok, _card(research=True), _ctx(tmp_path)) == []


def test_every_action_any_rule_can_emit_is_whitelisted(tmp_path):
    _slow(tmp_path)
    probes = [Event(1, "e", t, th, "t", p) for t, th, p in (
        ("human.message", "chat", {"text": "x"}),
        ("agent.dispatch.requested", "zucai:26999", {"verb": "fact-check"}),
        ("research.done", "zucai:26999", {}),
        ("zucai.prep", "zucai:26999", {"slot": "morning"}),
        ("agent.timer", "zucai:26999", {"kind": "factcheck_due"}))]
    for e in probes:
        for card in (_card(), _card(research=True)):
            for action in rules.evaluate(e, card, _ctx(tmp_path)):
                allowed = rules.ALLOWED | (rules.SLOW if action.rule == rules.SLOW_RULE
                                           else frozenset())
                assert all(tuple(c[:2]) in allowed for c in action.commands), action


def test_router_starts_one_triage_job_per_event(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    _slow(tmp_path)
    kw = {"spawner": lambda argv, d: FakeProc(), "notifier": lambda a, d: "sent", "sync": False}
    router.tick(tmp_path, now=NOW, **kw)
    e = events.append(tmp_path, "human.message", "chat", {"text": "现在什么在等我"}, source="t")
    second = router.tick(tmp_path, now=NOW, **kw)
    assert f"triage:{e.sequence}" in second.started
    assert f"triage:{e.sequence}" not in router.tick(tmp_path, now=NOW, **kw).started
    assert [j.rule for j in jobs.recent(tmp_path) if j.key == f"triage:{e.sequence}"] == [
        "triage_when_queued"]
