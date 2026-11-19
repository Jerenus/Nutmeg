# 类 Super-agent S1：事件账 + 线程状态卡 实施计划

> **执行者须知**：按任务顺序逐个做；每个任务测试先行（先写测试、确认失败、再实现、确认通过），全量 `make verify` 后用显式路径 `git add` 提交；步骤用复选框跟踪。总规划见 `2026-11-17-super-agent-roadmap.md`，设计见 `specs/2026-11-16-nutmeg-super-agent-design.md`。

**目标**：让每件「发生了的事」落进一本事件账，让每个业务对象（足彩期次、竞彩日、待签、运维、钱包）有一张一屏读完的状态卡。

**架构**：新包 `nutmeg/agent/`。`events.py` 是事件账（`<data>/agent/events.db`，SQLite WAL，只追加，带游标）；`emitters.py` 定义每个接缝写什么（十处调用点各加一行，旁路、永不抛）；`bridge.py` 把内核 outbox（此前没有消费者）转成事件；`cards.py` 从权威文件推出状态卡（事件账只补时间，漏记不会让卡说错）；CLI `nutmeg agent card|brief|timeline|sync|topics`。

**技术栈**：Python 3.12、stdlib `sqlite3`、typer、pytest。零模型调用、不改任何调度。

**验收**：
1. `make verify` 全绿。
2. 生产只读冒烟：`uv run nutmeg agent brief` 列出在跑的期次、竞彩日、待签、钱包、运维五类卡；`uv run nutmeg agent card zucai:26165` 的步骤与实际一致（研究 14/14、核验、分析包、停售、赛果……）。
3. 上线后第二天：`uv run nutmeg agent timeline ops` 与 `uv run nutmeg agent timeline zucai:<当期>` 能看到备料、研究、核验、推送等事件。

## 文件结构

| 文件 | 动作 | 职责 |
|---|---|---|
| `nutmeg/agent/__init__.py` | 新建 | 包说明 |
| `nutmeg/agent/events.py` | 新建 | 事件账：写、读、去重、游标、路径 → 线程 |
| `nutmeg/agent/emitters.py` | 新建 | 十个接缝各写什么（线程键与载荷只在这里定） |
| `nutmeg/agent/bridge.py` | 新建 | 内核 outbox → 事件账 |
| `nutmeg/agent/cards.py` | 新建 | 线程状态卡与 brief |
| `nutmeg/interfaces/cli/agent.py` | 新建 | `nutmeg agent …` |
| `nutmeg/interfaces/cli/__init__.py` | 改 | 注册 agent 子命令 |
| `nutmeg/ontology/repository/actions.py` | 改 | `request_payload(action_id)` |
| `nutmeg/decision/ops_run.py`、`nutmeg/interfaces/cli/decision.py`（zucai-prep）、`nutmeg/decision/research_runner.py`、`nutmeg/decision/fact_check.py`、`nutmeg/decision/betslip.py`、`nutmeg/decision/day_decisions.py`、`nutmeg/decision/proposals.py`、`nutmeg/gym/prizes.py`、`nutmeg/decision/zucai_official.py`、`nutmeg/notifications/notify.py` | 改 | 各加一行旁路调用 |
| `tests/agent/__init__.py`、`tests/agent/test_events.py`、`test_emitters.py`、`test_emit_points.py`、`test_bridge.py`、`test_cards.py`、`test_cli_agent.py` | 新建 | 测试 |
| `docs/ARCHITECTURE.md`、`CLAUDE.md`、`AGENTS.md` | 改 | §2.4 事件层、版本记录、触发短语（两份指针同步） |

---

### Task 1：事件账 `nutmeg/agent/events.py`

**Files:** Create `nutmeg/agent/__init__.py`、`nutmeg/agent/events.py`、`tests/agent/__init__.py`、`tests/agent/test_events.py`

- [ ] **Step 1：写失败的测试** `tests/agent/test_events.py`

```python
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
```

- [ ] **Step 2：确认失败**：`uv run pytest tests/agent/test_events.py -q` → `ModuleNotFoundError: nutmeg.agent`

- [ ] **Step 3：实现**。`nutmeg/agent/__init__.py`：

```python
"""类 Super-agent（2026-11-17 起）：事件账、线程状态卡、之后的路由与看门狗。

设计 docs/superpowers/specs/2026-11-16-nutmeg-super-agent-design.md；
总规划 docs/superpowers/plans/2026-11-17-super-agent-roadmap.md。
定位不变：机器管「什么时候做什么、谁在等什么」，不管「买什么」。
"""
```

`nutmeg/agent/events.py`：

```python
"""Nutmeg 事件账（类 Super-agent S1，2026-11-17）。

一件「发生了的事」一行：作业跑完、备料落盘、研究落盘、核验出了反证、实票登记、提案答复、
官方奖金……`thread` 把事件归到业务对象（线程键见 THREADS）；`topic` 必须登记在 TOPICS。

- 写入是旁路：`emit` 永不抛，失败在 stderr 打一行（主任务不能因为记账失败而失败）。
- 同一件事不记两次：带 `dedupe_key` 的重复写入被忽略。
- 消费者（内核桥、路由、看门狗）各自在 `cursors` 表里记读到第几条。
- 存储 `<data_dir>/agent/events.db`（SQLite WAL）。不进内核：这是运行层的账，与
  `logs/runs.jsonl`、通知账同级。
"""
from __future__ import annotations

import json
import sqlite3
import sys
import uuid
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from nutmeg.decision.bj_time import BJ

DB = "events.db"
THREADS = ("zucai:<期>", "jczq:<YYYY-MM-DD>", "exp:<实验>", "match:<内核 match_id>",
           "wallet:<YYYY-MM>", "inbox", "ops", "notify")
TOPICS: dict[str, str] = {
    "ops.run.ok": "ops-run 包装的作业一段跑成功",
    "ops.run.failed": "ops-run 包装的作业一段失败",
    "zucai.prep": "足彩备料落盘（payload.slot＝morning/afternoon/revision）",
    "research.done": "一场研究落盘",
    "factcheck.done": "一份研究的承重事实核验完成（payload.contradicted 列反证）",
    "slip.previewed": "betslip preview 审过一张票",
    "slip.registered": "实票登记（或重登记）",
    "proposal.create": "起草待签提案",
    "proposal.ask": "提案又被提起",
    "proposal.answer": "提案答复（含到期按默认动作落账）",
    "proposal.terms": "提案改默认动作 / 到期时刻",
    "proposal.done": "提案执行完",
    "zucai.results.official": "足彩官方赛果入库",
    "zucai.prizes.official": "足彩官方奖金入库（新的一期）",
    "notify.sent": "Telegram 推送发出",
    "notify.failed": "Telegram 推送失败",
    "rsi.grade": "实验结账读数（内核桥）",
    "rsi.verdict": "实验判决（内核桥）",
    "rsi.deployment": "实验部署 / 退役（内核桥）",
    "read.committed": "判读写入内核（内核桥）",
    "match.result": "赛果写入内核（内核桥）",
}
_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  sequence INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,
  topic TEXT NOT NULL,
  thread TEXT NOT NULL,
  source TEXT NOT NULL,
  payload TEXT NOT NULL,
  dedupe_key TEXT UNIQUE,
  occurred_at TEXT NOT NULL,
  recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_thread ON events(thread, sequence);
CREATE INDEX IF NOT EXISTS events_topic ON events(topic, sequence);
CREATE TABLE IF NOT EXISTS cursors (
  consumer TEXT PRIMARY KEY,
  sequence INTEGER NOT NULL,
  updated_at TEXT NOT NULL
);
"""
_COLUMNS = ("sequence, event_id, topic, thread, source, payload, dedupe_key, occurred_at, "
            "recorded_at")


@dataclass(frozen=True)
class Event:
    sequence: int
    event_id: str
    topic: str
    thread: str
    source: str
    payload: dict = field(default_factory=dict)
    dedupe_key: str | None = None
    occurred_at: str = ""
    recorded_at: str = ""


def db_path(data_dir) -> Path:
    return Path(data_dir) / "agent" / DB


def _now() -> str:
    return datetime.now(BJ).isoformat(timespec="seconds")


def connect(data_dir) -> sqlite3.Connection:
    path = db_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    conn.executescript(_SCHEMA)
    return conn


def append(data_dir, topic: str, thread: str, payload: dict | None = None, *, source: str,
           dedupe_key: str | None = None, occurred_at: str | None = None) -> Event | None:
    """写一行并返回；`dedupe_key` 已存在 → None。未登记的 topic → ValueError。"""
    if topic not in TOPICS:
        raise ValueError(f"未登记的事件 {topic!r}：先加进 nutmeg.agent.events.TOPICS")
    body = payload or {}
    stamp = _now()
    row = (uuid.uuid4().hex, topic, thread, source,
           json.dumps(body, ensure_ascii=False, sort_keys=True, default=str),
           dedupe_key, occurred_at or stamp, stamp)
    with closing(connect(data_dir)) as conn, conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO events (event_id, topic, thread, source, payload, dedupe_key,"
            " occurred_at, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
        if cur.rowcount == 0:
            return None
        return Event(cur.lastrowid, row[0], topic, thread, source, body, dedupe_key, row[6],
                     row[7])


def emit(data_dir, topic: str, thread: str, payload: dict | None = None, *, source: str,
         dedupe_key: str | None = None, occurred_at: str | None = None) -> None:
    """旁路写：永不抛；失败在 stderr 打一行。"""
    try:
        append(data_dir, topic, thread, payload, source=source, dedupe_key=dedupe_key,
               occurred_at=occurred_at)
    except Exception as exc:  # noqa: BLE001 —— 旁路：主任务不能因记账失败而失败
        print(f"⚠️事件账没记上（不影响主任务）：{topic} {thread} {type(exc).__name__}: {exc}",
              file=sys.stderr)


def _events(cur) -> list[Event]:
    return [Event(r[0], r[1], r[2], r[3], r[4], json.loads(r[5]), r[6], r[7], r[8])
            for r in cur]


def after(data_dir, sequence: int, *, limit: int = 500) -> list[Event]:
    """序号大于 `sequence` 的事件，按序。没有账 → []（不建库）。"""
    if not db_path(data_dir).exists():
        return []
    with closing(connect(data_dir)) as conn:
        return _events(conn.execute(
            f"SELECT {_COLUMNS} FROM events WHERE sequence > ? ORDER BY sequence LIMIT ?",
            (int(sequence), int(limit))))


def thread_events(data_dir, thread: str, *, limit: int = 200) -> list[Event]:
    """一条线程最近 `limit` 条事件，从旧到新。没有账 → []。"""
    if not db_path(data_dir).exists():
        return []
    with closing(connect(data_dir)) as conn:
        rows = _events(conn.execute(
            f"SELECT {_COLUMNS} FROM events WHERE thread = ? ORDER BY sequence DESC LIMIT ?",
            (thread, int(limit))))
    return rows[::-1]


def cursor(data_dir, consumer: str) -> int | None:
    with closing(connect(data_dir)) as conn:
        row = conn.execute("SELECT sequence FROM cursors WHERE consumer = ?",
                           (consumer,)).fetchone()
    return None if row is None else int(row[0])


def advance(data_dir, consumer: str, sequence: int) -> None:
    with closing(connect(data_dir)) as conn, conn:
        conn.execute(
            "INSERT INTO cursors (consumer, sequence, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(consumer) DO UPDATE SET sequence = excluded.sequence, "
            "updated_at = excluded.updated_at", (consumer, int(sequence), _now()))


def data_dir_of(path) -> Path | None:
    """数据文件 → 数据根：`<root>/zucai/…` 或 `<root>/jczq/…` 的 `<root>`；认不出 → None。"""
    for parent in Path(path).parents:
        if parent.name in ("zucai", "jczq"):
            return parent.parent
    return None


def thread_of(path) -> str | None:
    """`<root>/zucai/<期>-…` → zucai:<期>；`<root>/jczq/daily/<日>/…` → jczq:<日>；否则 None。"""
    p = Path(path)
    head = p.name.split("-", 1)[0]
    if p.parent.name == "zucai" and head.isdigit():
        return f"zucai:{head}"
    if p.parent.parent.name == "daily" and p.parent.parent.parent.name == "jczq":
        return f"jczq:{p.parent.name}"
    return None
```

`tests/agent/__init__.py`：空文件。

- [ ] **Step 4：确认通过**：`uv run pytest tests/agent/test_events.py -q` → 6 passed
- [ ] **Step 5：提交**：`git add nutmeg/agent/__init__.py nutmeg/agent/events.py tests/agent/__init__.py tests/agent/test_events.py && git commit -m "feat(agent): 事件账 events.db——只追加、去重、游标、旁路写"`

---

### Task 2：接缝写什么 `nutmeg/agent/emitters.py`

**Files:** Create `nutmeg/agent/emitters.py`、`tests/agent/test_emitters.py`

- [ ] **Step 1：写失败的测试** `tests/agent/test_emitters.py`

```python
"""每个接缝写什么：线程键与载荷。全部旁路。"""
from types import SimpleNamespace as NS

from nutmeg.agent import emitters, events


def _topics(root):
    return [(e.topic, e.thread) for e in events.after(root, 0)]


def test_ops_prep_research_factcheck(tmp_path):
    emitters.ops_segment(tmp_path, NS(exit=1, label="zucai.prep", step=1, n=1, secs=2.0,
                                      tail="boom", ts="2026-11-17T11:00:05+08:00"))
    emitters.prep_done(tmp_path, "26166", "morning", prep_path="p", diff_path=None)
    out = tmp_path / "zucai" / "26166-research-m3.json"
    emitters.research_done(tmp_path, out, {"name": "甲-乙", "coverage": {"converged": True}},
                           day="2026-11-17")
    emitters.factcheck_done(out, {"anchor_side": "home"}, {"checks": [
        {"side": "home", "claim": "x", "verdict": "contradicted", "published": "2026-11-17"},
        {"side": "away", "claim": "y", "verdict": "confirmed"}]})
    assert _topics(tmp_path) == [("ops.run.failed", "ops"), ("zucai.prep", "zucai:26166"),
                                 ("research.done", "zucai:26166"),
                                 ("factcheck.done", "zucai:26166")]
    last = events.after(tmp_path, 0)[-1].payload
    assert last["anchor"] == "home" and [h["side"] for h in last["contradicted"]] == ["home"]


def test_slips_proposals_prizes_results_notify(tmp_path):
    slip = NS(issue="", placed_at="2026-11-17T10:00", slip_id="J1", channel="jczq",
              stake_yuan=100, purchased=True)
    emitters.slip_registered(tmp_path, slip)
    emitters.slip_previewed(tmp_path, placed_at="2026-11-17", channel="renjiu", issue="26166",
                            stake=256, vetoed=False)
    emitters.proposal_event(tmp_path, {"op": "create", "id": "P-1", "title": "t"})
    zdir = tmp_path / "zucai"
    issues = {"26165": {"renjiu": {"stake_amount": 1.0}}, "26164": {}}
    emitters.prizes_added(zdir, issues, before={"26164"})
    emitters.prizes_added(zdir, issues, before={"26164"})          # 同一期不记两次
    draw = NS(issue="26165", draw_date="2026-11-18", results={str(i): "3" for i in range(1, 15)})
    emitters.official_results(zdir, draw)
    emitters.notify_logged(tmp_path / "notifications" / "ledger.jsonl", kind="k", key="x",
                           error=None)
    emitters.notify_logged(tmp_path / "elsewhere.jsonl", kind="k", key="x", error=None)  # 认不出根
    assert _topics(tmp_path) == [
        ("slip.registered", "jczq:2026-11-17"), ("slip.previewed", "zucai:26166"),
        ("proposal.create", "inbox"), ("zucai.prizes.official", "zucai:26165"),
        ("zucai.results.official", "zucai:26165"), ("notify.sent", "notify")]
```

- [ ] **Step 2：确认失败**：`uv run pytest tests/agent/test_emitters.py -q` → ImportError
- [ ] **Step 3：实现** `nutmeg/agent/emitters.py`

```python
"""各接缝往事件账里写什么（类 Super-agent S1，2026-11-17）。

调用处只加一行、只传手头已有的对象；线程键与载荷在这里统一定。全部旁路（只调 `events.emit`）。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.agent.events import data_dir_of, emit, thread_of


def ops_segment(data_dir, result) -> None:
    """`ops_run.run_job` 每跑完一段（`SegmentResult`）。"""
    emit(data_dir, "ops.run.ok" if result.exit == 0 else "ops.run.failed", "ops",
         {"label": result.label, "step": result.step, "n": result.n, "exit": result.exit,
          "secs": result.secs, "tail": result.tail}, source="ops-run", occurred_at=result.ts)


def prep_done(data_dir, issue: str, slot: str, *, prep_path=None, diff_path=None) -> None:
    emit(data_dir, "zucai.prep", f"zucai:{issue}",
         {"slot": slot, "prep": str(prep_path or ""), "diff": str(diff_path or "")},
         source="zucai-prep")


def research_done(data_dir, output, research: dict, *, day: str) -> None:
    coverage = research.get("coverage") or {}
    quotes = (research.get("evidence_sources") or {}).get("quotes") or {}
    emit(data_dir, "research.done", thread_of(output) or f"jczq:{day}",
         {"file": Path(output).name, "name": research.get("name"),
          "converged": coverage.get("converged"), "quotes_missing": quotes.get("missing")},
         source="research-run")


def factcheck_done(research_path, research: dict, doc: dict) -> None:
    root = data_dir_of(research_path)
    if root is None:
        return
    hits = [{"side": c.get("side"), "claim": str(c.get("claim"))[:80],
             "published": c.get("published", "")}
            for c in doc.get("checks") or [] if c.get("verdict") == "contradicted"]
    emit(root, "factcheck.done", thread_of(research_path) or "ops",
         {"file": Path(research_path).name, "anchor": research.get("anchor_side"),
          "contradicted": hits}, source="fact-check")


def slip_thread(issue: str, placed_at: str) -> str:
    return f"zucai:{issue}" if issue else f"jczq:{str(placed_at)[:10]}"


def slip_registered(data_dir, slip) -> None:
    emit(data_dir, "slip.registered", slip_thread(slip.issue, slip.placed_at),
         {"slip_id": slip.slip_id, "channel": slip.channel, "stake": slip.stake_yuan,
          "purchased": slip.purchased}, source="betslip")


def slip_previewed(data_dir, *, placed_at: str, channel: str, issue: str, stake: int,
                   vetoed: bool) -> None:
    emit(data_dir, "slip.previewed", slip_thread(issue, placed_at),
         {"channel": channel, "stake": stake, "vetoed": vetoed}, source="betslip-preview")


def proposal_event(data_dir, row: dict) -> None:
    keep = {k: row[k] for k in ("id", "title", "verdict", "by", "default", "deadline")
            if k in row}
    emit(data_dir, f"proposal.{row.get('op')}", "inbox", keep, source="inbox")


def prizes_added(zucai_dir, issues: dict, before) -> None:
    root = Path(zucai_dir).parent
    for issue in sorted(set(issues) - set(before)):
        row = issues[issue] or {}
        emit(root, "zucai.prizes.official", f"zucai:{issue}",
             {"renjiu": row.get("renjiu"), "sfc_first": row.get("sfc_first"),
              "pool_after": row.get("pool_after")},
             source="prizes-cache", dedupe_key=f"prizes:{issue}")


def official_results(zucai_dir, draw) -> None:
    codes = " ".join(str(draw.results.get(str(i), "*")) for i in range(1, 15))
    emit(Path(zucai_dir).parent, "zucai.results.official", f"zucai:{draw.issue}",
         {"results": codes, "draw_date": draw.draw_date}, source="zucai-official",
         dedupe_key=f"results:{draw.issue}:{codes}")


def notify_logged(ledger, *, kind: str, key: str, error: str | None) -> None:
    path = Path(ledger)
    if path.parent.name != "notifications":
        return
    emit(path.parent.parent, "notify.failed" if error else "notify.sent", "notify",
         {"kind": kind, "key": key, "error": error}, source="notify")
```

- [ ] **Step 4：确认通过**：`uv run pytest tests/agent/test_emitters.py -q` → 2 passed
- [ ] **Step 5：提交**：`git add nutmeg/agent/emitters.py tests/agent/test_emitters.py && git commit -m "feat(agent): 接缝写什么——线程键与载荷集中定义"`

---

### Task 3：十个调用点各加一行

**Files:** Modify 下列十个文件；Create `tests/agent/test_emit_points.py`；Modify `tests/decision/test_research_runner.py`

- [ ] **Step 1：写失败的测试** `tests/agent/test_emit_points.py`（走真实函数，确认调用点接上了）

```python
"""调用点接线：真实函数跑一遍，事件账里应该出现对应事件。"""
import json
from datetime import datetime
from pathlib import Path

from nutmeg.agent import events
from nutmeg.decision.bj_time import BJ


def _topics(root: Path) -> list[str]:
    return [e.topic for e in events.after(root, 0)]


def test_ops_run_records_each_segment(tmp_path):
    import subprocess

    from nutmeg.decision.ops_run import run_job

    codes = iter([0, 2])
    run_job("x.job", ["a", "b"], data_dir=tmp_path, cwd=tmp_path, echo=lambda s: None,
            echo_err=lambda s: None,
            runner=lambda cmd: subprocess.CompletedProcess(cmd, next(codes), "", ""))
    assert _topics(tmp_path) == ["ops.run.ok", "ops.run.failed"]


def test_proposals_and_notify_record(tmp_path):
    from nutmeg.decision.proposals import propose
    from nutmeg.notifications.notify import notify
    from tests.notifications.test_notify import FakeClient

    propose(tmp_path, title="t", body="b")
    notify("k", "key", "fp", "hi", client=FakeClient(), chat_ids=[1],   # 假客户端：测试绝不真推
           ledger=tmp_path / "notifications" / "ledger.jsonl", sleep=lambda _s: None)
    assert _topics(tmp_path) == ["proposal.create", "notify.sent"]


def test_slip_register_and_preview_record(tmp_path):
    from nutmeg.decision.betslip import BetSlip, SlipLeg, register_slip
    from nutmeg.decision.day_decisions import log_preview

    legs = [SlipLeg(key=str(i), market="had", selections=("home",),
                    fair={"home": 0.6, "draw": 0.25, "away": 0.15}) for i in range(1, 10)]
    slip = BetSlip(slip_id="R1", channel="renjiu", placed_at="2026-11-17", legs=legs,
                   faces={str(i): "3" for i in range(1, 10)}, issue="26166")
    register_slip(tmp_path, slip)
    log_preview(tmp_path, placed_at="2026-11-17", channel="renjiu", issue="26166", keys=["1"],
                stake=2, vetoed=False, now=datetime.now(BJ))
    assert [(e.topic, e.thread) for e in events.after(tmp_path, 0)] == [
        ("slip.registered", "zucai:26166"), ("slip.previewed", "zucai:26166")]


def test_prizes_cache_and_official_results_record(tmp_path):
    from nutmeg.decision.zucai_official import OfficialDraw, record_official_result
    from nutmeg.gym.prizes import build_prize_cache
    from tests.gym.test_prizes import ITEM

    zdir = tmp_path / "zucai"
    build_prize_cache(zdir, fetcher=lambda url: {"value": {"list": [ITEM]}}, page_size=1)
    build_prize_cache(zdir, fetcher=lambda url: {"value": {"list": [ITEM]}}, page_size=1)
    draw = OfficialDraw(issue="26127", draw_date="2026-09-18",
                        results={str(i): "3" for i in range(1, 15)}, renjiu=None,
                        sfc_first=None, sfc_second=None)
    record_official_result(draw, zdir)
    assert _topics(tmp_path) == ["zucai.prizes.official", "zucai.results.official"]


def test_fact_check_records_under_the_issue_thread(tmp_path):
    from nutmeg.decision.fact_check import check_file
    from tests.decision.test_fact_check import RESEARCH

    path = tmp_path / "zucai" / "26999-research-m1.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    reply = {"checks": [{"i": i, "verdict": "confirmed"} for i in range(3)]}
    check_file(path, claude=lambda p, s: (0, json.dumps(reply), {}))
    assert [(e.topic, e.thread) for e in events.after(tmp_path, 0)] == [
        ("factcheck.done", "zucai:26999")]
```

在 `tests/decision/test_research_runner.py::test_runner_lands_sources_coverage_and_probe_on_the_research_and_the_row` 末尾加：

```python
    from nutmeg.agent import events
    assert [(e.topic, e.thread) for e in events.after(tmp_path / "d", 0)] == [
        ("research.done", "jczq:2026-09-19")]
```

注意：`OfficialDraw` 若还有别的必填字段，按 `nutmeg/decision/zucai_official.py:27` 的定义补齐。

- [ ] **Step 2：确认失败**：`uv run pytest tests/agent/test_emit_points.py tests/decision/test_research_runner.py -q -k "record or runner_lands"` → 各用例事件为空
- [ ] **Step 3：在十个调用点各加一行**（全部函数内延迟导入，避免启动开销与循环导入）

1. `nutmeg/decision/ops_run.py::run_job`，在 `fh.write(json.dumps(asdict(result)…))` 那个 `with` 块之后：
   ```python
           from nutmeg.agent.emitters import ops_segment
           ops_segment(data_dir, result)
   ```
2. `nutmeg/interfaces/cli/decision.py` 的 `zucai-prep` 命令，在 `if result.status == "prepared" and result.issue:` 块里、`after_prep(...)` 之前：
   ```python
           from nutmeg.agent.emitters import prep_done
           prep_done(Path(output_dir).parent, result.issue, slot, prep_path=result.prep_path,
                     diff_path=result.diff_path)
   ```
3. `nutmeg/decision/research_runner.py::run_day`，在 done 分支 `output.write_text(json.dumps(research, …))` 之后：
   ```python
               from nutmeg.agent.emitters import research_done
               research_done(data_dir, output, research, day=day)
   ```
4. `nutmeg/decision/fact_check.py::check_file`，在 `sidecar_path(research_path).write_text(…)` 之后：
   ```python
       from nutmeg.agent.emitters import factcheck_done
       factcheck_done(research_path, research, doc)
   ```
5. `nutmeg/decision/betslip.py::register_slip`，在 `path.write_text(…)` 之后：
   ```python
       from nutmeg.agent.emitters import slip_registered
       slip_registered(data_dir, slip)
   ```
6. `nutmeg/decision/day_decisions.py::log_preview`，在追加写那个 `with` 块之后：
   ```python
       from nutmeg.agent.emitters import slip_previewed
       slip_previewed(data_dir, placed_at=placed_at, channel=channel, issue=issue, stake=stake,
                      vetoed=vetoed)
   ```
7. `nutmeg/decision/proposals.py::_append`，在 `fh.write(…)` 的 `with` 块之后：
   ```python
       from nutmeg.agent.emitters import proposal_event
       proposal_event(data_dir, row)
   ```
8. `nutmeg/gym/prizes.py::build_prize_cache`，在 `issues = load_prizes(zucai_dir)` 之后加 `before = set(issues)`；在 `path.write_text(…)` 之后：
   ```python
       from nutmeg.agent.emitters import prizes_added
       prizes_added(zucai_dir, issues, before)
   ```
9. `nutmeg/decision/zucai_official.py::record_official_result`，在 `path.write_text(…)` 之后、`return path` 之前：
   ```python
       from nutmeg.agent.emitters import official_results
       official_results(zucai_dir, draw)
   ```
10. `nutmeg/notifications/notify.py::notify`，在写账本的 `with path.open("a"…)` 块之后：
    ```python
        from nutmeg.agent.emitters import notify_logged
        notify_logged(path, kind=kind, key=key, error=error)
    ```

- [ ] **Step 4：确认通过**：`uv run pytest tests/agent tests/decision/test_research_runner.py tests/decision/test_proposals.py tests/decision/test_betslip.py tests/decision/test_day_decisions.py tests/gym/test_prizes.py tests/decision/test_zucai_official.py tests/notifications -q`
- [ ] **Step 5：全量** `make verify`（看真实退出码）；`tests/test_single_source.py` 必须仍过（新模块没有定义 `read_json`、去水、时区等受守护的名字）
- [ ] **Step 6：提交**：显式列出十个源文件与两个测试文件，`git commit -m "feat(agent): 十个接缝写事件——作业、备料、研究、核验、预审、登记、提案、奖金、赛果、推送"`

---

### Task 4：内核 outbox 桥 `nutmeg/agent/bridge.py`

**Files:** Modify `nutmeg/ontology/repository/actions.py`；Create `nutmeg/agent/bridge.py`、`tests/agent/test_bridge.py`

- [ ] **Step 1：写失败的测试** `tests/agent/test_bridge.py`

```python
"""内核 outbox → 事件账：第一次从最新序号开始（不回灌），之后只转新的、按游标不重复。"""
from nutmeg.agent import bridge, events
from nutmeg.config.settings import AppSettings
from nutmeg.ontology import build_ontology_kernel
from nutmeg.ontology.actions.models import ActorRole
from nutmeg.ontology.actions.rsi_actions import (
    GradeExperimentRequest,
    RecordVerdictRequest,
    RegisterExperimentRequest,
)
from tests.ontology.test_rsi_actions import F2_DOC, HUMAN, SYSTEM, T0


def test_bridge_starts_at_the_tip_then_converts_new_rsi_actions(tmp_path):
    kernel = build_ontology_kernel(AppSettings(data_dir=tmp_path))
    kernel.initialize()
    kernel.rsi_actions.register_experiment(RegisterExperimentRequest(
        doc=F2_DOC, idempotency_key="reg:F2", requested_at=T0, **HUMAN))
    assert bridge.sync(tmp_path) == 0
    kernel.rsi_actions.grade_experiment(GradeExperimentRequest(
        exp_id="F2", mode="prospective", stratum="zucai", n_cum=140, metric_value_pp=5.0,
        ci_low_pp=2.5, ci_high_pp=9.0, cost_axis_pp=None, as_of_policy="earliest_kickoff",
        computed_by="t", inputs_hash="i" * 64, actor_id="sys:rsi",
        actor_role=ActorRole.DETERMINISTIC_SYSTEM, idempotency_key="g1", requested_at=T0))
    kernel.rsi_actions.record_verdict(RecordVerdictRequest(
        exp_id="F2", idempotency_key="v1", requested_at=T0, **SYSTEM))
    assert bridge.sync(tmp_path) == 2
    rows = events.thread_events(tmp_path, "exp:F2")
    assert [r.topic for r in rows] == ["rsi.grade", "rsi.verdict"]
    assert rows[0].payload["exp_id"] == "F2"
    assert bridge.sync(tmp_path) == 0


def test_thread_for_prefers_experiment_then_board_then_match():
    assert bridge.thread_for({"exp_id": "F2", "board_key": "zucai:1"}) == "exp:F2"
    assert bridge.thread_for({"board_key": "zucai:26165"}) == "zucai:26165"
    assert bridge.thread_for({"match_id": "m-1"}) == "match:m-1"
    assert bridge.thread_for({}) == "ops"
```

- [ ] **Step 2：确认失败**：`uv run pytest tests/agent/test_bridge.py -q` → ImportError
- [ ] **Step 3：实现**。`nutmeg/ontology/repository/actions.py` 的 `ActionRepository` 加：

```python
    def request_payload(self, action_id: str) -> dict | None:
        """动作提交时的请求载荷（`actions.payload_json`）；没有这条 → None。只读。"""
        row = self._connection.execute(
            select(schema.actions.c.payload_json).where(schema.actions.c.action_id == action_id)
        ).first()
        return None if row is None else json.loads(row[0] or "{}")
```

`nutmeg/agent/bridge.py`：

```python
"""内核 outbox → 事件账（类 Super-agent S1，2026-11-17）。

内核每个动作提交时写一条 outbox（带递增序号，`ontology/repository/outbox.py`），此前没有消费者。
这里只挑业务上有意义的几类动作转成事件；游标记在事件账的 cursors 表（消费者 `kernel-outbox`）。
第一次跑从当前最新序号开始，不回灌三万条历史。只读内核。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.agent import events

CONSUMER = "kernel-outbox"
MAP = {"rsi_grade_experiment": "rsi.grade", "rsi_record_verdict": "rsi.verdict",
       "rsi_approve_deployment": "rsi.deployment", "commit_forecast": "read.committed",
       "record_outcome": "match.result"}
_KEEP = ("exp_id", "board_key", "match_id", "score_90", "decision", "mode", "stratum", "n_cum",
         "metric_value_pp", "ci_low_pp", "ci_high_pp")


def thread_for(request: dict) -> str:
    if request.get("exp_id"):
        return f"exp:{request['exp_id']}"
    if request.get("board_key"):
        return str(request["board_key"])
    if request.get("match_id"):
        return f"match:{request['match_id']}"
    return "ops"


def sync(data_dir, *, limit: int = 2000) -> int:
    """转一批新提交的内核动作，返回转了几条。"""
    from nutmeg.config.settings import AppSettings
    from nutmeg.ontology import build_ontology_kernel
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    root = Path(data_dir)
    kernel = build_ontology_kernel(AppSettings(data_dir=root.resolve()))
    kernel.initialize()
    start = events.cursor(root, CONSUMER)
    with OntologyUnitOfWork(kernel.engine) as uow:
        if start is None:
            events.advance(root, CONSUMER, uow.outbox.latest_sequence())
            return 0
        rows = uow.outbox.after(start, limit=limit)
        converted = 0
        for row in rows:
            action_type = str(row.payload.get("action_type"))
            topic = MAP.get(action_type) if row.topic == "action.committed" else None
            if topic is None:
                continue
            request = uow.actions.request_payload(row.action_id) or {}
            events.append(root, topic, thread_for(request),
                          {"action_type": action_type,
                           **{k: request[k] for k in _KEEP if k in request}},
                          source="kernel", dedupe_key=f"outbox:{row.event_id}",
                          occurred_at=row.occurred_at)
            converted += 1
    if rows:
        events.advance(root, CONSUMER, rows[-1].sequence)
    return converted
```

- [ ] **Step 4：确认通过**：`uv run pytest tests/agent/test_bridge.py tests/ontology -q`（改了内核仓储，pre-commit 也会跑内核子集）
- [ ] **Step 5：提交**：`git add nutmeg/ontology/repository/actions.py nutmeg/agent/bridge.py tests/agent/test_bridge.py && git commit -m "feat(agent): 内核 outbox 桥——实验结账、判决、部署、判读、赛果转进事件账"`

---

### Task 5：线程状态卡 `nutmeg/agent/cards.py`

**Files:** Create `nutmeg/agent/cards.py`、`tests/agent/test_cards.py`

- [ ] **Step 1：写失败的测试** `tests/agent/test_cards.py`

```python
"""状态卡从权威文件推出：到哪一步、缺什么、谁在等。"""
import json
from datetime import datetime

import pytest

from nutmeg.agent import cards
from nutmeg.decision.bj_time import BJ
from tests.decision.test_fact_check import RESEARCH


def _issue(root, issue="26999", deadline="2026-11-17 22:00"):
    z = root / "zucai"
    z.mkdir(parents=True, exist_ok=True)
    matches = [{"match_no": i, "home_team": f"H{i}", "away_team": f"A{i}",
                "kickoff_bj": "2026-11-18 03:45"} for i in range(1, 15)]
    (z / f"{issue}-issue.json").write_text(json.dumps(
        {"issue_id": issue, "sale_deadline": deadline, "matches": matches}), encoding="utf-8")
    legs = {str(i): {"fair": {"home": 0.70 if i == 1 else 0.40, "draw": 0.3, "away": 0.3}}
            for i in range(1, 15)}
    (z / f"{issue}-legs-base.json").write_text(json.dumps({"legs": legs}), encoding="utf-8")
    (z / f"{issue}-prep-morning.json").write_text("{}", encoding="utf-8")
    for i in range(1, 15):
        (z / f"{issue}-research-m{i}.json").write_text(
            json.dumps({**RESEARCH, "anchor_side": "home"}, ensure_ascii=False), encoding="utf-8")
    (z / f"{issue}-factcheck-m1.json").write_text(json.dumps({
        "research_captured_at": RESEARCH["captured_at"], "checked_at": "2026-11-17T11:00:00+08:00",
        "checks": [{"i": 0, "side": "home", "claim": "x", "verdict": "contradicted",
                    "url": "u", "quote": "q", "published": ""}]}), encoding="utf-8")
    return z


NOW = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)


def test_zucai_card_before_the_deadline(tmp_path, monkeypatch):
    z = _issue(tmp_path)
    (z / "26999-packet.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("nutmeg.decision.packet_doc.check_delivery",
                        lambda d, i: {"ready": True, "errors": []})
    card = cards.zucai_card(tmp_path, "26999", now=NOW)
    done = {name: ok for name, ok, _ in card.steps}
    assert done["备料"] and done["研究"] and done["核验"] and done["分析包"]
    assert card.stage == "停售"
    assert card.waiting[0].startswith("复核锚方反证：m1")
    assert any(w.startswith("Jun：出票或空仓") for w in card.waiting)


def test_zucai_card_after_the_draw_waits_for_the_retro(tmp_path):
    z = _issue(tmp_path)
    (z / "official-results.json").write_text(json.dumps({"26999": "3 " * 13 + "3"}),
                                             encoding="utf-8")
    (z / "official-prizes.json").write_text(json.dumps({"issues": {"26999": {}}}),
                                            encoding="utf-8")
    late = datetime(2026, 11, 19, 9, 0, tzinfo=BJ)
    card = cards.zucai_card(tmp_path, "26999", now=late)
    assert card.stage == "分析包"            # 没出包：最早没完成的一步
    assert "写复盘 §5" in card.waiting


def test_retro_needs_three_lines_under_section_five(tmp_path):
    md = tmp_path / "p.md"
    md.write_text("## §4 x\n\n## §5 复盘\n占位\n\n## 附录\n", encoding="utf-8")
    assert cards._retro_written(md) is False
    md.write_text("## §5 复盘\na\nb\nc\n## 附录\n", encoding="utf-8")
    assert cards._retro_written(md) is True


def test_card_for_dispatches_and_brief_lists_active_threads(tmp_path):
    _issue(tmp_path)
    assert cards.card_for(tmp_path, "zucai:00000", now=NOW) is None
    assert cards.card_for(tmp_path, "nope", now=NOW) is None
    threads = [c.thread for c in cards.brief(tmp_path, now=NOW)]
    assert threads[0] == "zucai:26999"
    assert {"jczq:2026-11-17", "inbox", "wallet:2026-11", "ops"} <= set(threads)
    text = cards.render(cards.card_for(tmp_path, "inbox", now=NOW))
    assert text.startswith("inbox｜待签提案")


@pytest.mark.parametrize("thread", ["jczq:2026-11-17", "ops", "wallet:2026-11", "inbox"])
def test_other_cards_render_on_an_empty_data_dir(tmp_path, thread):
    card = cards.card_for(tmp_path, thread, now=NOW)
    assert card is not None and cards.render(card).startswith(thread)
```

- [ ] **Step 2：确认失败**：`uv run pytest tests/agent/test_cards.py -q` → ImportError
- [ ] **Step 3：实现** `nutmeg/agent/cards.py`

```python
"""线程状态卡（类 Super-agent S1，2026-11-17）：到哪一步、缺什么、谁在等、截止时刻。

卡从权威文件推出（期次文件、研究原件、核验侧车、分析包、登记簿、官方赛果与奖金、提案账、
运行账、账房），不从事件账推——事件账漏记不会让卡说错。路由、看门狗、你与任何会话读同一张卡。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

ACTIVE_BEFORE = timedelta(days=4)
ACTIVE_AFTER = timedelta(days=3)
RETRO_MIN_LINES = 3


@dataclass
class Card:
    thread: str
    title: str
    stage: str
    steps: list[tuple[str, bool, str]] = field(default_factory=list)
    waiting: list[str] = field(default_factory=list)
    deadline: str | None = None
    refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"thread": self.thread, "title": self.title, "stage": self.stage,
                "steps": [{"name": n, "done": d, "note": t} for n, d, t in self.steps],
                "waiting": self.waiting, "deadline": self.deadline, "refs": self.refs}


def _stage(steps) -> str:
    return next((name for name, done, _ in steps if not done), "已收尾")


def render(card: Card) -> str:
    head = f"{card.thread}｜{card.title}｜卡在：{card.stage}"
    if card.deadline:
        head += f"｜截止 {card.deadline}"
    lines = [head] + [f"  {'✓' if done else '·'} {name}：{note}" for name, done, note in card.steps]
    return "\n".join(lines + [f"  ⏳ {w}" for w in card.waiting])


def _retro_written(packet_md: Path) -> bool:
    try:
        text = packet_md.read_text(encoding="utf-8")
    except OSError:
        return False
    body, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            if inside:
                break
            inside = line.startswith("## §5")
            continue
        if inside and line.strip():
            body.append(line)
    return len(body) >= RETRO_MIN_LINES


def zucai_card(data_dir, issue: str, *, now: datetime) -> Card | None:
    from nutmeg.decision.betslip import load_slips
    from nutmeg.decision.fact_check import flags, single_candidates
    from nutmeg.decision.packet_doc import check_delivery
    from nutmeg.gym.prizes import load_prizes

    root = Path(data_dir)
    zdir = root / "zucai"
    doc = read_json(zdir / f"{issue}-issue.json", None)
    if not doc:
        return None
    total = len(doc.get("matches") or []) or 14
    deadline = parse_bj(doc.get("sale_deadline"))
    slots = [s for s in ("morning", "afternoon", "revision")
             if (zdir / f"{issue}-prep-{s}.json").exists()]
    research = sorted(p for p in zdir.glob(f"{issue}-research-m*.json")
                      if "rejected" not in p.name)
    candidates = single_candidates(research, data_dir=root, issue=issue)
    flagged = flags(candidates or [])
    anchor = [r["match"] for r in flagged["rows"] if any(h["where"] == "锚方" for h in r["hits"])]
    has_packet = (zdir / f"{issue}-packet.json").exists()
    ready = has_packet and bool(check_delivery(root, issue)["ready"])
    slips = [s for s in load_slips(root, issue=issue) if s.purchased]
    closed = deadline is not None and now >= deadline
    results = (read_json(zdir / "official-results.json", {}) or {}).get(str(issue))
    prizes = str(issue) in load_prizes(zdir)
    retro = _retro_written(zdir / f"{issue}-packet.md")
    if candidates is None:
        checked, check_note = False, "没有 legs-base，还定不了可单选档"
    else:
        checked = flagged["checked"] >= len(candidates)
        check_note = (f"可单选 {len(candidates)} 场、已核 {flagged['checked']}、"
                      f"反证 {len(flagged['rows'])} 场" + (f"（锚方 {'、'.join(anchor)}）"
                                                           if anchor else ""))
    tickets = (f"实购 {len(slips)} 张 ¥{sum(s.stake_yuan for s in slips):,}" if slips
               else "未登记实票")
    steps = [
        ("备料", bool(slots), "、".join(slots) or "未备料"),
        ("研究", len(research) >= total, f"{len(research)}/{total}"),
        ("核验", checked, check_note),
        ("分析包", ready, "packet-check 通过" if ready
         else ("有包、packet-check 未过" if has_packet else "未出包")),
        ("停售", closed, f"截止 {doc.get('sale_deadline')}；{tickets}"),
        ("赛果", bool(results), results or "未开"),
        ("官方奖金", prizes, "已入库" if prizes else "未出"),
        ("复盘", retro, "§5 已写" if retro else "未写"),
    ]
    waiting = []
    if not closed:
        if anchor:
            waiting.append(f"复核锚方反证：{'、'.join(anchor)}（只降不升）")
        if ready and not slips:
            waiting.append(f"Jun：出票或空仓（截止 {doc.get('sale_deadline')}）")
    elif results and not retro:
        waiting.append("写复盘 §5")
    refs = [str(zdir / f"{issue}-packet.md")] if has_packet else []
    return Card(f"zucai:{issue}", f"足彩 {issue}", _stage(steps), steps, waiting,
                doc.get("sale_deadline"), refs)


def active_issues(data_dir, *, now: datetime) -> list[str]:
    """截止在「现在前 3 天 ～ 后 4 天」里的期次，按截止时刻排。"""
    out = []
    for path in Path(data_dir, "zucai").glob("*-issue.json"):
        deadline = parse_bj((read_json(path, {}) or {}).get("sale_deadline"))
        if deadline and now - ACTIVE_AFTER <= deadline <= now + ACTIVE_BEFORE:
            out.append((deadline, path.name.split("-", 1)[0]))
    return [issue for _, issue in sorted(out)]


def jczq_card(data_dir, day: str, *, now: datetime) -> Card:
    from nutmeg.decision.betslip import load_slips

    root = Path(data_dir)
    ddir = root / "jczq" / "daily" / day
    legs = (read_json(ddir / "jczq-legs-base.json", {}) or {}).get("legs") or {}
    research = [p for p in ddir.glob("research-*.json")
                if not p.name.startswith("research-run") and "rejected" not in p.name]
    verdict = (ddir / "verdict.html").exists()
    slips = [s for s in load_slips(root, channel="jczq")
             if str(s.placed_at)[:10] == day and s.purchased]
    results = (read_json(root / "jczq" / "jc-results.json", {}) or {}).get(day) or {}
    steps = [
        ("板面", bool(legs), f"{len(legs)} 场"),
        ("研究", bool(legs) and len(research) >= len(legs), f"{len(research)}/{len(legs)}"),
        ("判决页", verdict, "已生成" if verdict else "未生成"),
        ("实票", True, f"{len(slips)} 张" if slips else "无"),
        ("赛果", bool(legs) and len(results) >= len(legs), f"{len(results)}/{len(legs)}"),
    ]
    return Card(f"jczq:{day}", f"竞彩 {day}", _stage(steps), steps)


def inbox_card(data_dir, *, now: datetime) -> Card:
    from nutmeg.decision.proposals import load

    rows = [r for r in load(data_dir, today=now.date().isoformat()) if r["status"] == "pending"]
    soon_day = (now + timedelta(days=3)).date().isoformat()
    soon = [r for r in rows if r.get("deadline") and str(r["deadline"])[:10] <= soon_day]
    oldest = max((r["age_days"] for r in rows), default=0)
    steps = [("待签", not rows, f"{len(rows)} 条，最老 {oldest} 天"),
             ("三天内到期", not soon, "、".join(r["id"] for r in soon[:5]) or "无")]
    waiting = [f"{r['id']} {str(r.get('title'))[:30]}（{r['age_days']} 天）"
               for r in sorted(rows, key=lambda r: -r["age_days"])[:3]]
    return Card("inbox", "待签提案", "清空" if not rows else "待签", steps, waiting)


def ops_card(data_dir, *, now: datetime) -> Card:
    from nutmeg.decision.ops_run import failed_segments

    failed = failed_segments(Path(data_dir), day=now.date().isoformat())
    steps = ([(label, False, "；".join(rows[-2:])) for label, rows in sorted(failed.items())]
             or [("今天的作业", True, "没有失败段")])
    return Card("ops", "运维", "有失败段" if failed else "正常", steps)


def wallet_card(data_dir, *, now: datetime) -> Card:
    from nutmeg.decision.bankroll import status_line
    from nutmeg.decision.precheck import month_brake

    state = month_brake(Path(data_dir), now.date().isoformat())
    month = now.strftime("%Y-%m")
    steps = [("止损余量", not state["tripped"], status_line(state))]
    waiting = ["已触发月度止损：空仓到月底"] if state["tripped"] else []
    return Card(f"wallet:{month}", f"钱包 {month}", "刹车" if state["tripped"] else "正常",
                steps, waiting)


def card_for(data_dir, thread: str, *, now: datetime) -> Card | None:
    kind, _, key = thread.partition(":")
    if kind == "zucai":
        return zucai_card(data_dir, key, now=now)
    if kind == "jczq":
        return jczq_card(data_dir, key, now=now)
    if thread == "inbox":
        return inbox_card(data_dir, now=now)
    if thread == "ops":
        return ops_card(data_dir, now=now)
    if kind == "wallet":
        return wallet_card(data_dir, now=now)
    return None


def brief(data_dir, *, now: datetime) -> list[Card]:
    """所有在跑的线程：在跑的足彩期次、今天的竞彩、待签、钱包、运维。"""
    out = [c for c in (zucai_card(data_dir, i, now=now) for i in active_issues(data_dir, now=now))
           if c is not None]
    out.append(jczq_card(data_dir, now.date().isoformat(), now=now))
    out += [inbox_card(data_dir, now=now), wallet_card(data_dir, now=now),
            ops_card(data_dir, now=now)]
    return out
```

- [ ] **Step 4：确认通过**：`uv run pytest tests/agent/test_cards.py -q`
- [ ] **Step 5：提交**：`git add nutmeg/agent/cards.py tests/agent/test_cards.py && git commit -m "feat(agent): 线程状态卡——足彩期次、竞彩日、待签、运维、钱包"`

---

### Task 6：命令行 `nutmeg agent`

**Files:** Create `nutmeg/interfaces/cli/agent.py`、`tests/agent/test_cli_agent.py`；Modify `nutmeg/interfaces/cli/__init__.py`

- [ ] **Step 1：写失败的测试** `tests/agent/test_cli_agent.py`

```python
from typer.testing import CliRunner

from nutmeg.agent import events
from nutmeg.interfaces.cli import app


def test_topics_card_brief_timeline(tmp_path):
    r = CliRunner().invoke(app, ["agent", "topics"])
    assert r.exit_code == 0 and "factcheck.done" in r.output
    r = CliRunner().invoke(app, ["agent", "card", "inbox", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and r.output.startswith("inbox｜待签提案")
    r = CliRunner().invoke(app, ["agent", "card", "zucai:00000", "--data-dir", str(tmp_path)])
    assert r.exit_code == 1 and "没有这条线程" in r.output
    r = CliRunner().invoke(app, ["agent", "brief", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "wallet:" in r.output
    events.append(tmp_path, "zucai.prep", "zucai:26166", {"slot": "morning"}, source="t")
    r = CliRunner().invoke(app, ["agent", "timeline", "zucai:26166", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "zucai.prep" in r.output
```

- [ ] **Step 2：确认失败**：`uv run pytest tests/agent/test_cli_agent.py -q` → "No such command 'agent'"
- [ ] **Step 3：实现** `nutmeg/interfaces/cli/agent.py`

```python
"""`nutmeg agent card|brief|timeline|sync|topics`：线程状态卡与事件账（类 Super-agent S1）。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import typer

import nutmeg.interfaces.cli as _cli

agent_app = typer.Typer(help="线程状态卡与事件账：现在到哪了、缺什么、谁在等")
_cli.app.add_typer(agent_app, name="agent")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")


def _now() -> datetime:
    from nutmeg.decision.bj_time import BJ

    return datetime.now(BJ)


def _sync(data_dir: Path) -> int:
    from nutmeg.agent.bridge import sync

    try:
        return sync(data_dir)
    except Exception as exc:  # noqa: BLE001 —— 内核读不出不挡读卡
        typer.echo(f"⚠️内核桥没跑成：{type(exc).__name__}: {exc}", err=True)
        return 0


@agent_app.command("card")
def card(thread: str = typer.Argument(..., help="zucai:<期> / jczq:<日> / inbox / ops / wallet:<月>"),
         as_json: bool = typer.Option(False, "--json"), data_dir: Path = _DATA_DIR) -> None:
    """一条线程的状态卡。"""
    from nutmeg.agent.cards import card_for, render

    found = card_for(data_dir, thread, now=_now())
    if found is None:
        typer.echo(f"{thread}：没有这条线程（期次文件不存在或线程键写错）")
        raise typer.Exit(1)
    typer.echo(json.dumps(found.to_dict(), ensure_ascii=False, indent=1) if as_json
               else render(found))


@agent_app.command("brief")
def brief(data_dir: Path = _DATA_DIR) -> None:
    """所有在跑的线程，一线程一卡。"""
    from nutmeg.agent.cards import brief as build
    from nutmeg.agent.cards import render

    for found in build(data_dir, now=_now()):
        typer.echo(render(found))


@agent_app.command("timeline")
def timeline(thread: str = typer.Argument(...), limit: int = typer.Option(50, "--limit"),
             data_dir: Path = _DATA_DIR) -> None:
    """一条线程最近的事件（先把内核新动作桥过来）。"""
    from nutmeg.agent.events import thread_events

    _sync(data_dir)
    rows = thread_events(data_dir, thread, limit=limit)
    if not rows:
        typer.echo(f"{thread}：事件账里还没有这条线程的事件")
        return
    for e in rows:
        typer.echo(f"{e.occurred_at[5:16]} {e.topic} "
                   f"{json.dumps(e.payload, ensure_ascii=False)[:120]}")


@agent_app.command("sync")
def sync_cmd(data_dir: Path = _DATA_DIR) -> None:
    """把内核新提交的动作桥进事件账。"""
    typer.echo(f"内核桥：新转入 {_sync(data_dir)} 条事件")


@agent_app.command("topics")
def topics() -> None:
    """事件目录。"""
    from nutmeg.agent.events import TOPICS

    for name, text in TOPICS.items():
        typer.echo(f"{name}\t{text}")
```

`nutmeg/interfaces/cli/__init__.py`：在 `from nutmeg.interfaces.cli import account as account  # noqa: E402` 下一行加 `from nutmeg.interfaces.cli import agent as agent  # noqa: E402`。

- [ ] **Step 4：确认通过**：`uv run pytest tests/agent -q`
- [ ] **Step 5：提交**：`git add nutmeg/interfaces/cli/agent.py nutmeg/interfaces/cli/__init__.py tests/agent/test_cli_agent.py && git commit -m "feat(agent): nutmeg agent card|brief|timeline|sync|topics"`

---

### Task 7：文档、入口与生产冒烟

**Files:** Modify `docs/ARCHITECTURE.md`、`CLAUDE.md`、`AGENTS.md`、本计划文件

- [ ] **Step 1**：`docs/ARCHITECTURE.md` 在「### 2.3 人在哪里介入」之后加「### 2.4 事件层与线程（类 Super-agent，2026-11-17 起）」一段：事件账位置与只追加 / 去重 / 游标；十个接缝与内核桥；线程键；状态卡从权威文件推出；`nutmeg agent …` 命令；后续 S2–S5 指向总规划。版本记录加一行（v1.22）。
- [ ] **Step 2**：`CLAUDE.md` 与 `AGENTS.md` 的「触发短语」各加同一行（两处必须同步）：`- "现在到哪了 / 线程状态 / 什么在等我" → uv run nutmeg agent brief（单条线程 nutmeg agent card <线程>，事件 nutmeg agent timeline <线程>）`
- [ ] **Step 3**：`make verify` 全绿（看真实退出码）
- [ ] **Step 4：生产冒烟（只读，外加新建 `.nutmeg-data/agent/events.db`）**：
  - `uv run nutmeg agent sync`（第一次只记下内核最新序号，应输出「新转入 0 条」）
  - `uv run nutmeg agent brief` —— 核对：26165 卡的研究 14/14、核验、分析包、停售、赛果等与实际一致
  - `uv run nutmeg agent card zucai:26165 --json`
- [ ] **Step 5：提交**：`git add docs/ARCHITECTURE.md CLAUDE.md AGENTS.md docs/superpowers/archive/2026-11/plans/2026-11-17-super-agent-s1-events-cards.md && git commit -m "docs(agent): 事件层与线程状态卡写进架构文档与指针层"`
- [ ] **Step 6（次日）**：`uv run nutmeg agent timeline ops`、`uv run nutmeg agent timeline zucai:<当期>`，确认定时作业、备料、研究、核验、推送都写进了事件账；把结果记进证据 `docs/superpowers/evidence/<日>-super-agent-s1.md`。这是 S2 的阶段门 A 的第一条。

---

## 自查

- 设计稿第三节 3.1–3.3 的线程、事件账、状态卡全部有任务对应；3.4 路由、3.5 看门狗与人、3.6 钱包对账在 S2 / S3 计划里。
- 类型与名字一致性：`events.append / emit / after / thread_events / cursor / advance / thread_of / data_dir_of`、`emitters.*`、`bridge.sync / thread_for`、`cards.card_for / brief / render / zucai_card`，在测试与实现里同名。
- 不改任何调度，不调模型；事件账写失败不影响主任务（`emit` 旁路）。
