"""事件账：只追加、去重、游标、旁路写永不抛、读空目录不建库。"""
import pytest

from nutmeg.agent import events


def test_append_reads_back_in_order(tmp_path):
    a = events.append(tmp_path, "zucai.prep", "zucai:26166", {"slot": "morning"}, source="t")
    b = events.append(tmp_path, "research.done", "zucai:26166", {"file": "x"}, source="t")
    assert a.sequence < b.sequence
    rows = events.after(tmp_path, 0)
    assert [(r.topic, r.thread, r.payload) for r in rows] == [
        ("zucai.prep", "zucai:26166", {"slot": "morning"}),
        ("research.done", "zucai:26166", {"file": "x"})]
    assert events.after(tmp_path, a.sequence) == [rows[1]]
    assert [r.topic for r in events.thread_events(tmp_path, "zucai:26166", limit=1)] == [
        "research.done"]


def test_dedupe_key_records_the_same_fact_once(tmp_path):
    first = events.append(tmp_path, "zucai.prizes.official", "zucai:26165", source="t",
                          dedupe_key="prizes:26165")
    again = events.append(tmp_path, "zucai.prizes.official", "zucai:26165", source="t",
                          dedupe_key="prizes:26165")
    assert first is not None and again is None
    assert len(events.after(tmp_path, 0)) == 1


def test_unregistered_topic_is_rejected_but_emit_never_raises(tmp_path, capsys):
    with pytest.raises(ValueError, match="未登记"):
        events.append(tmp_path, "made.up", "ops", source="t")
    events.emit(tmp_path, "made.up", "ops", source="t")
    assert "事件账没记上" in capsys.readouterr().err
    assert events.after(tmp_path, 0) == []


def test_cursor_starts_empty_and_advances(tmp_path):
    assert events.cursor(tmp_path, "router") is None
    events.advance(tmp_path, "router", 7)
    events.advance(tmp_path, "router", 9)
    assert events.cursor(tmp_path, "router") == 9


def test_reading_an_empty_data_dir_creates_nothing(tmp_path):
    assert events.after(tmp_path, 0) == [] and events.thread_events(tmp_path, "ops") == []
    assert not events.db_path(tmp_path).exists()


def test_paths_map_to_threads_and_data_roots(tmp_path):
    z = tmp_path / "zucai" / "26166-research-m3.json"
    j = tmp_path / "jczq" / "daily" / "2026-11-17" / "research-周二001.json"
    assert events.thread_of(z) == "zucai:26166" and events.data_dir_of(z) == tmp_path
    assert events.thread_of(j) == "jczq:2026-11-17" and events.data_dir_of(j) == tmp_path
    assert events.thread_of(tmp_path / "zucai" / "official-prizes.json") is None
    assert events.data_dir_of(tmp_path / "x.json") is None


def test_latest_is_zero_on_an_empty_ledger_then_tracks_the_tip(tmp_path):
    assert events.latest(tmp_path) == 0
    assert not events.db_path(tmp_path).exists()                 # 读不建库
    e = events.append(tmp_path, "agent.timer", "zucai:1", {"kind": "factcheck_due"}, source="t")
    assert events.latest(tmp_path) == e.sequence


def test_seen_keys_lists_recorded_dedupe_keys_without_creating_the_ledger(tmp_path):
    assert events.seen_keys(tmp_path, ["timer:factcheck_due:1"]) == set()
    assert not events.db_path(tmp_path).exists()
    events.append(tmp_path, "agent.timer", "zucai:1", {"kind": "factcheck_due"}, source="t",
                  dedupe_key="timer:factcheck_due:1")
    assert events.seen_keys(tmp_path, ["timer:factcheck_due:1", "timer:deadline_soon:1"]) == {
        "timer:factcheck_due:1"}
    assert events.seen_keys(tmp_path, []) == set()


def test_router_topics_are_registered():
    for topic in ("agent.timer", "agent.job.started", "agent.job.ok", "agent.job.failed",
                  "agent.job.lost"):
        assert topic in events.TOPICS


def test_s4_topics_and_lookups(tmp_path):
    for topic in ("human.message", "triage.done", "agent.dispatch.requested", "slow.degraded"):
        assert topic in events.TOPICS
    assert "chat" in events.THREADS
    assert events.has_key(tmp_path, "triage:1") is False
    assert events.recent(tmp_path, "triage.done") == []
    assert not events.db_path(tmp_path).exists()                     # 读空目录不建库
    events.append(tmp_path, "human.message", "chat", {"text": "a"}, source="t")
    events.append(tmp_path, "triage.done", "chat", {"seq": 1}, source="t", dedupe_key="triage:1")
    events.append(tmp_path, "triage.done", "chat", {"seq": 2}, source="t", dedupe_key="triage:2")
    assert events.has_key(tmp_path, "triage:1") and not events.has_key(tmp_path, "triage:3")
    assert [e.payload["seq"] for e in events.recent(tmp_path, "triage.done", limit=5)] == [2, 1]


def test_s5_topics_registered():
    from nutmeg.agent.events import TOPICS

    for topic in ("packet.draft.started", "packet.draft.ready", "packet.draft.failed",
                  "packet.draft.skipped", "packet.draft.revealed", "nominate.freeze",
                  "nominate.batch.done"):
        assert topic in TOPICS
