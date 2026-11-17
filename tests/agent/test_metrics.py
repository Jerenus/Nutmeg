"""门 B 周度量：从事件账与作业表按周算，只读；没有账不建库。"""
import sqlite3
from contextlib import closing
from datetime import datetime

from nutmeg.agent import events, jobs, metrics
from nutmeg.decision.bj_time import BJ

NOW = datetime(2026, 11, 29, 20, 0, tzinfo=BJ)          # 周日；本周＝11-23…11-29


def _alert(root, kind, key, at, push=True):
    events.append(root, "watchdog.alert", "ops", {"kind": kind, "key": key, "push": push},
                  source="watchdog", dedupe_key=f"watchdog:{key}", occurred_at=at)


def _job(root, rule, thread, key, status, at):
    with closing(jobs._conn(root)) as conn, conn:
        conn.execute("INSERT INTO jobs (key, rule, thread, commands, status, started_at, "
                     "finished_at) VALUES (?, ?, ?, '[]', ?, ?, ?)",
                     (key, rule, thread, status, at, at))


def test_no_ledger_reads_empty_and_creates_nothing(tmp_path):
    assert metrics.weekly(tmp_path, now=NOW, weeks=2) == []
    assert not (tmp_path / "agent").exists()


def test_week_counts_and_gate_lines(tmp_path):
    _alert(tmp_path, "router_down", "router_down:a", "2026-11-24T10:00:00+08:00")
    _alert(tmp_path, "router_down", "router_down:b", "2026-11-25T10:00:00+08:00")
    _alert(tmp_path, "research_late", "research_late:26170:6h", "2026-11-26T10:00:00+08:00")
    _alert(tmp_path, "digest", "digest:2026-W48", "2026-11-23T09:00:00+08:00")
    _alert(tmp_path, "packet_late", "packet_late:26166:6h", "2026-11-17T10:00:00+08:00")
    for i in range(14):
        events.append(tmp_path, "notify.sent", "notify", {}, source="notify",
                      occurred_at=f"2026-11-{23 + i % 7:02d}T12:00:00+08:00")
    # 同一期里每小时一次的刷新、定时核验 + 晚到研究的核验：设计内的多次，不算重复
    _job(tmp_path, "refresh", "zucai:26170", "refresh:zucai:26170:2026-11-24T08", "ok",
         "2026-11-24T08:00:00+08:00")
    _job(tmp_path, "refresh", "zucai:26170", "refresh:zucai:26170:2026-11-25T08", "ok",
         "2026-11-25T08:00:00+08:00")
    _job(tmp_path, "factcheck", "zucai:26170", "factcheck:zucai:26170:2026-11-25T09", "failed",
         "2026-11-25T09:00:00+08:00")
    # 同一份研究文件被核了两次（键只差事件序号）：这才是要人看的重复
    _job(tmp_path, "factcheck", "zucai:26170", "factcheck:zucai:26170:26170-research-m3.json#7",
         "ok", "2026-11-25T10:00:00+08:00")
    _job(tmp_path, "factcheck", "zucai:26170", "factcheck:zucai:26170:26170-research-m3.json#9",
         "ok", "2026-11-25T11:00:00+08:00")

    last, prev = metrics.weekly(tmp_path, now=NOW, weeks=2)
    assert (last["week"], prev["week"]) == ("2026-11-23", "2026-11-16")
    assert last["heartbeat_gaps"] == 2
    assert last["sla_misses"] == ["research_late:26170:6h"]
    assert prev["sla_misses"] == ["packet_late:26166:6h"]
    assert last["pushes_per_day"] == 2.0
    assert last["alerts"] == 3                      # 周清单不算提醒
    assert last["jobs"] == {"ok": 4, "failed": 1}
    assert last["repeats"] == [
        {"unit": "factcheck:zucai:26170:26170-research-m3.json", "n": 2}]
    gate = {g["name"]: g["ok"] for g in last["gate"]}
    assert gate == {"心跳缺口 ≤1": False, "时限失守 0（要人看是否可避免）": False,
                    "重复副作用 0（要人看）": False, "日均推送 ≤5": True}
    text = metrics.render([last, prev])
    assert "2026-11-23" in text and "✗ 心跳缺口" in text and "✓ 日均推送" in text


def test_reading_does_not_create_jobs_table(tmp_path):
    events.append(tmp_path, "notify.sent", "notify", {}, source="notify",
                  occurred_at="2026-11-24T12:00:00+08:00")
    assert metrics.weekly(tmp_path, now=NOW, weeks=1)[0]["jobs"] == {}
    with closing(sqlite3.connect(events.db_path(tmp_path))) as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "jobs" not in names
