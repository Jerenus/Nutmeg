"""分诊输出是封闭的：任何越界都变成 ignore 并写明原因；兜底与预检零模型。"""
import json
import os
from datetime import datetime, timedelta

import pytest

from nutmeg.agent import triage
from nutmeg.agent.cards import Card
from nutmeg.agent.events import Event
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue
from tests.agent.test_rules import _card

NOW = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)
HUMAN = Event(5, "e5", "human.message", "chat", "say", {"text": "现在什么在等我"})
NEWS = Event(6, "e6", "factcheck.done", "zucai:26999", "t",
             {"anchor": "home", "contradicted": [{"side": "home", "claim": "队长复出"}]})
KNOWN = {"zucai:26999"}


def _parse(*items, events=(HUMAN, NEWS)):
    return triage.parse(json.dumps({"items": list(items)}), items=list(events), known_threads=KNOWN)


def test_valid_items_pass():
    out = _parse({"seq": 5, "kind": "answer", "reply": "26999 在等核验，截止 22:00"},
                 {"seq": 6, "kind": "dispatch", "reply": "", "verb": "fact-check",
                  "thread": "zucai:26999"})
    assert [(v.seq, v.kind, v.reason) for v in out] == [(5, "answer", ""), (6, "dispatch", "")]
    out = _parse({"seq": 5, "kind": "propose", "reply": "已转提案草稿",
                  "title": "是否重研 26999 m3", "body": "锚方队长复出有反证"},
                 {"seq": 6, "kind": "ignore", "reply": ""})
    assert out[0].kind == "propose" and out[0].title == "是否重研 26999 m3"


@pytest.mark.parametrize("item,reason", [
    ({"seq": 5, "kind": "answer", "reply": "好", "extra": 1}, "schema:keys"),
    ({"seq": 5, "kind": "sign", "reply": "好"}, "schema:kind"),
    ({"seq": 5, "kind": "answer", "reply": "长" * 101}, "schema:reply"),
    ({"seq": 5, "kind": "answer", "reply": ""}, "schema:reply"),
    ({"seq": 5, "kind": "answer", "reply": "已下单两注"}, "schema:claim"),
    ({"seq": 5, "kind": "answer", "reply": "提案已签"}, "schema:claim"),
    ({"seq": 5, "kind": "dispatch", "reply": "", "verb": "register", "thread": "zucai:26999"},
     "schema:verb"),
    ({"seq": 5, "kind": "dispatch", "reply": "", "verb": "refresh", "thread": "zucai:11111"},
     "schema:thread"),
    ({"seq": 5, "kind": "propose", "reply": "", "title": "", "body": ""}, "schema:title"),
    ({"seq": 5, "kind": "propose", "reply": "", "title": "t", "body": "x" * 601}, "schema:body"),
])
def test_violations_become_ignore(item, reason):
    out = _parse(item, {"seq": 6, "kind": "ignore", "reply": ""})
    assert (out[0].kind, out[0].reason) == ("ignore", reason)


@pytest.mark.parametrize("text", ["", "not json", "`" * 3 + "json\n{\"items\": []}\n" + "`" * 3,
                                  "[]", json.dumps({"items": [], "note": 1})])
def test_bad_envelopes_ignore_everything(text):
    out = triage.parse(text, items=[HUMAN, NEWS], known_threads=KNOWN)
    assert [v.kind for v in out] == ["ignore", "ignore"]
    assert all(v.reason.startswith("schema:") for v in out)


def test_missing_and_duplicate_and_unknown_seqs():
    out = _parse({"seq": 5, "kind": "ignore", "reply": ""},
                 {"seq": 5, "kind": "answer", "reply": "x"},
                 {"seq": 99, "kind": "answer", "reply": "x"})
    assert [(v.seq, v.reason) for v in out] == [(5, "schema:duplicate"), (6, "schema:missing")]


def test_eligibility():
    card = _card()
    assert triage.eligible(HUMAN, None, NOW)
    blank = Event(1, "e", "human.message", "chat", "t", {"text": " "})
    assert not triage.eligible(blank, None, NOW)
    assert triage.eligible(NEWS, card, NOW)                                   # 离停售 9 小时
    assert not triage.eligible(NEWS, card, NOW + timedelta(hours=4))          # 6 小时内归 S2 推送
    away = Event(7, "e", "factcheck.done", "zucai:26999", "t",
                 {"anchor": "home", "contradicted": [{"side": "away", "claim": "x"}]})
    assert not triage.eligible(away, card, NOW)
    stuck = Event(8, "e", "watchdog.alert", "zucai:26999", "t", {"kind": "job_stuck"})
    late = Event(9, "e", "watchdog.alert", "zucai:26999", "t", {"kind": "packet_late"})
    assert triage.eligible(stuck, card, NOW) and not triage.eligible(late, card, NOW)
    own = Event(10, "e", "watchdog.alert", "chat", "t", {"kind": "job_stuck"})
    assert not triage.eligible(own, None, NOW)        # 分诊作业自己卡住不再起分诊（防自激）


def test_dispatch_thread_must_be_a_known_zucai_card():
    out = _parse({"seq": 5, "kind": "dispatch", "reply": "", "verb": "refresh", "thread": "chat"},
                 {"seq": 6, "kind": "ignore", "reply": ""})
    assert (out[0].kind, out[0].reason) == ("ignore", "schema:thread")


def test_fallback_answers_humans_from_the_cards_only():
    cards = [Card("ops", "运维", "正常"), Card("zucai:26999", "足彩 26999", "核验",
                                            waiting=["复核锚方反证：m1"])]
    out = triage.fallback([HUMAN, NEWS], cards, "登录失效")
    assert out[0].kind == "answer" and out[0].reply.startswith("慢路径降级中（登录失效）")
    assert "复核锚方反证" in out[0].reply and len(out[0].reply) <= triage.REPLY_MAX
    assert out[0].reply.endswith("详情 nutmeg agent brief")
    assert (out[1].kind, out[1].reason) == ("ignore", "fallback:登录失效")


def test_progress_precheck_reads_file_activity(tmp_path):
    z = _issue(tmp_path, issue="26999")
    stuck = Event(8, "e", "watchdog.alert", "zucai:26999", "t", {"kind": "job_stuck"})
    old = (NOW - timedelta(hours=2)).timestamp()
    for p in z.iterdir():
        os.utime(p, (old, old))
    assert triage.progress(tmp_path, stuck, now=NOW) == "stalled"
    fresh = (NOW - timedelta(minutes=5)).timestamp()
    os.utime(z / "26999-research-m3.json", (fresh, fresh))
    assert triage.progress(tmp_path, stuck, now=NOW) == "moving"
