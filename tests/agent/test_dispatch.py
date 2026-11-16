"""派发只收「动词 + 线程」；argv 由这里生成；键与路由规则同源；只写事件，不起进程。"""
import json
from datetime import datetime

import pytest

from nutmeg.agent import dispatch, events, jobs, rules
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue
from tests.agent.test_rules import CTX, NOW, _card, _event, parse_cli


def test_each_verb_builds_whitelisted_argv_with_the_router_key():
    done = _card(research=True)
    refresh = dispatch.build("refresh", "zucai:26999", card=done, ctx=CTX)
    (routed,) = [a for a in rules.evaluate(_event("research.done"), done, CTX)
                 if a.rule == "refresh_after_research"]
    assert refresh.key == routed.key and refresh.commands == routed.commands
    fc = dispatch.build("fact-check", "zucai:26999", card=_card(), ctx=CTX)
    (timer,) = rules.evaluate(_event("agent.timer", kind="factcheck_due"), _card(), CTX)
    assert fc.key == timer.key and fc.commands == timer.commands
    rr = dispatch.build("research-run", "zucai:26999", card=_card(), ctx=CTX)
    assert rr.key == "research:zucai:26999:dispatch:2026-11-17"
    (priced,) = rules.evaluate(_event("zucai.prep", slot="morning"), _card(), CTX)
    assert rr.commands == priced.commands            # 含 --jczq-dir：不然作业会写进生产竞彩目录
    assert set(dispatch.VERBS) == {"research-run", "refresh", "fact-check"}
    for action in (refresh, fc, rr):
        assert all(tuple(c[:2]) in rules.ALLOWED for c in action.commands)
        for argv in action.commands:
            parse_cli(argv)                          # 真实 CLI 认得这些参数


@pytest.mark.parametrize("verb", ["register", "re-research", "agent-triage", "inbox-answer", ""])
def test_unknown_verbs_are_refused(verb):
    with pytest.raises(dispatch.DispatchError, match="白名单"):
        dispatch.build(verb, "zucai:26999", card=_card(), ctx=CTX)


@pytest.mark.parametrize("thread", ["zucai:26999 --all", "../zucai", "jczq:2026-11-17",
                                    "zucai:2699", "zucai:26999\n"])
def test_bad_threads_are_refused(thread):
    with pytest.raises(dispatch.DispatchError, match="线程"):
        dispatch.build("fact-check", thread, card=_card(), ctx=CTX)


def test_state_checks_refuse_repeats():
    with pytest.raises(dispatch.DispatchError, match="没有状态卡"):
        dispatch.build("fact-check", "zucai:26999", card=None, ctx=CTX)
    with pytest.raises(dispatch.DispatchError, match="已停售"):
        dispatch.build("fact-check", "zucai:26999", card=_card(deadline="2026-11-17 12:00"),
                       ctx=CTX)
    with pytest.raises(dispatch.DispatchError, match="重研不在白名单"):
        dispatch.build("research-run", "zucai:26999", card=_card(research=True), ctx=CTX)
    with pytest.raises(dispatch.DispatchError, match="还没齐"):
        dispatch.build("refresh", "zucai:26999", card=_card(), ctx=CTX)
    busy = rules.Context("/data", NOW, frozenset({"factcheck_when_due"}))
    with pytest.raises(dispatch.DispatchError, match="在跑"):
        dispatch.build("fact-check", "zucai:26999", card=_card(), ctx=busy)


def _slow(root, classes=("dispatch",)):
    (root / "agent").mkdir(parents=True, exist_ok=True)
    (root / "agent" / "slow.json").write_text(json.dumps(
        {"mode": "on", "classes": list(classes), "shadow": []}), encoding="utf-8")


def test_request_only_writes_an_event_and_is_off_by_default(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    with pytest.raises(dispatch.DispatchError, match="没开"):
        dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli", now=NOW)
    dry = dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli", now=NOW,
                           dry_run=True)
    assert dry.key == "refresh:zucai:26999:2026-11-17T13" and events.after(tmp_path, 0) == []
    _slow(tmp_path)
    dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli", now=NOW)
    dispatch.request(tmp_path, "refresh", "zucai:26999", origin="triage:9", now=NOW)
    asked = events.recent(tmp_path, "agent.dispatch.requested")
    assert len(asked) == 1 and asked[0].payload["verb"] == "refresh"     # 同键只记一次
    assert jobs.recent(tmp_path) == []                                   # 没起任何作业


def test_requests_are_capped_per_beijing_day(tmp_path, monkeypatch):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    _slow(tmp_path)
    monkeypatch.setattr(dispatch, "DISPATCH_PER_DAY", 1)
    dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli", now=NOW)
    with pytest.raises(dispatch.DispatchError, match="今天已派"):
        dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli",
                         now=datetime(2026, 11, 17, 14, 5, tzinfo=BJ))       # 下一个小时：新键也拒
    assert dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli",
                            now=datetime(2026, 11, 17, 14, 5, tzinfo=BJ), dry_run=True)
    assert len(events.recent(tmp_path, "agent.dispatch.requested")) == 1


def test_request_refuses_model_calling_verbs_while_auth_is_down(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    _slow(tmp_path)
    path = tmp_path / "notifications" / "ledger.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"ts": "2026-11-17T12:00:00+08:00", "kind": "ops.claude-auth",
                                "status": "sent"}) + "\n", encoding="utf-8")
    with pytest.raises(dispatch.DispatchError, match="登录失效"):
        dispatch.request(tmp_path, "refresh", "zucai:26999", origin="cli",
                         now=datetime(2026, 11, 17, 13, 0, tzinfo=BJ))
