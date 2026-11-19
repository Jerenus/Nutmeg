# 类 Super-agent S2：业务日历 + 规则路由 实施计划

> **执行者须知**：S1 完成且在生产跑满 3 天后开工。按任务顺序做；每个任务测试先行；`make verify` 后显式路径提交。**装载 `com.nutmeg.agent` 要 Jun 当次明确同意（阶段门 A）**——计划里的代码与 plist 可以先合入，装载那一步单独问。

**目标**：足彩泳道由事件推进，不再只靠固定钟点——备料落盘就研究、研究齐了就刷新判读与初稿、离停售 10 小时就核验、可单选场锚方反证临近截止就提醒、官方奖金出了就提醒复盘。

**架构**：`nutmeg/agent/` 加四个模块。`calendar.py` 从期次文件算定时器（截止前 10 小时、前 3 小时），到点写 `agent.timer` 事件；`rules.py` 是纯函数「事件 × 状态卡 → 动作」，动作只有「起白名单作业」和「推一条消息」；`jobs.py` 是作业表（与事件账同库，键唯一＝同一件事只做一次），作业用 `nutmeg ops-run agent.<规则>` 跑，逐段进 runs.jsonl；`router.py` 一轮做完：内核桥 → 定时器 → 新事件过规则 → 派发 → 收作业结局 → 写心跳。常驻 `nutmeg agent run`（launchd KeepAlive，每 30 秒一轮）。现有 cron 全部保留作兜底：路由的动作与 cron 的动作都是幂等的（研究跳过已研究的场、核验跳过当天核过的）。

**技术栈**：stdlib `sqlite3`、`subprocess`、`fcntl`、`signal`；typer；pytest。零模型调用（起的研究作业本来就会跑，只是提前）。

**验收**：
1. `make verify` 全绿。
2. `uv run nutmeg agent run --once --dry-run` 在生产数据上只打印「会做什么」，不起作业、不推、不前移游标。
3. 门 A 之后装载，跑满一期足彩：`agent timeline zucai:<期>` 能看到「备料 → 研究作业 → 研究落盘 ×N → 刷新与初稿作业 → 定时器 → 核验作业 → 核验结果」，没有人工启动；`agent jobs` 里没有同键两次。

## 文件结构

| 文件 | 动作 | 职责 |
|---|---|---|
| `nutmeg/agent/events.py` | 改 | TOPICS 加 `agent.timer`、`agent.job.*`；加 `latest()` |
| `nutmeg/agent/calendar.py` | 新建 | 业务日历定时器 |
| `nutmeg/agent/rules.py` | 新建 | 规则与动作白名单 |
| `nutmeg/agent/jobs.py` | 新建 | 作业表、起进程、收结局 |
| `nutmeg/agent/router.py` | 新建 | 一轮 `tick` 与常驻 `run` |
| `nutmeg/interfaces/cli/agent.py` | 改 | `agent run`、`agent jobs` |
| `ops/launchd/com.nutmeg.agent.plist` | 新建 | KeepAlive 常驻 |
| `nutmeg/decision/day_runs.py` | 改 | JOBS 加 `com.nutmeg.agent`（证据＝心跳文件） |
| `docs/ARCHITECTURE.md`、`docs/ops/2026-09-20-scheduled-dataflows.md` | 改 | §2.1 作业表、§2.4、数据流行 |
| `tests/agent/test_calendar.py`、`test_rules.py`、`test_jobs.py`、`test_router.py` | 新建 | 测试 |

---

### Task 1：事件目录与 `latest()`

**Files:** Modify `nutmeg/agent/events.py`、`tests/agent/test_events.py`

- [ ] **Step 1：测试**（加到 `tests/agent/test_events.py`）

```python
def test_latest_is_zero_on_an_empty_ledger_then_tracks_the_tip(tmp_path):
    assert events.latest(tmp_path) == 0
    e = events.append(tmp_path, "agent.timer", "zucai:1", {"kind": "factcheck_due"}, source="t")
    assert events.latest(tmp_path) == e.sequence
```

- [ ] **Step 2：确认失败** → `AttributeError: latest`
- [ ] **Step 3：实现**。`TOPICS` 加：

```python
    "agent.timer": "业务日历定时器到点（payload.kind＝factcheck_due / deadline_soon / weekly_digest）",
    "agent.job.started": "路由起了一个作业",
    "agent.job.ok": "路由起的作业跑完（退出码 0）",
    "agent.job.failed": "路由起的作业失败",
    "agent.job.lost": "路由重启后发现作业进程已不在",
```

加函数：

```python
def latest(data_dir) -> int:
    """当前最大序号；没有账 → 0（不建库）。"""
    if not db_path(data_dir).exists():
        return 0
    with closing(connect(data_dir)) as conn:
        row = conn.execute("SELECT MAX(sequence) FROM events").fetchone()
    return int(row[0] or 0)
```

- [ ] **Step 4：通过**：`uv run pytest tests/agent/test_events.py -q`
- [ ] **Step 5：提交**：`git add nutmeg/agent/events.py tests/agent/test_events.py && git commit -m "feat(agent): 事件目录加定时器与作业事件；latest()"`

---

### Task 2：业务日历 `nutmeg/agent/calendar.py`

**Files:** Create `nutmeg/agent/calendar.py`、`tests/agent/test_calendar.py`

- [ ] **Step 1：测试**

```python
from datetime import datetime

from nutmeg.agent import calendar, events
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue


def test_timers_come_from_the_sale_deadline_and_fire_once(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    now = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)
    timers = calendar.zucai_timers(tmp_path, now=now)
    assert {(t.kind, t.at.strftime("%H:%M")) for t in timers} == {
        ("factcheck_due", "12:00"), ("deadline_soon", "19:00")}
    assert calendar.fire(tmp_path, timers, now=now) == 1          # 只有 12:00 那个到点
    assert calendar.fire(tmp_path, timers, now=now) == 0          # 同一个定时器不响两次
    (e,) = events.after(tmp_path, 0)
    assert (e.topic, e.thread, e.payload["kind"]) == ("agent.timer", "zucai:26999",
                                                      "factcheck_due")


def test_closed_issues_have_no_timers(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    later = datetime(2026, 11, 17, 23, 0, tzinfo=BJ)
    assert calendar.zucai_timers(tmp_path, now=later) == []
```

- [ ] **Step 2：确认失败** → ImportError
- [ ] **Step 3：实现**

```python
"""业务日历（类 Super-agent S2）：时刻从数据算，不是固定钟点。

足彩期次：截止前 10 小时该核验（售日上午研究常在 10:00 跑完）、截止前 3 小时进入临近截止。
定时器到点写一条 `agent.timer` 事件（去重键 timer:<kind>:<期>，只响一次），由规则接手。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.agent import events
from nutmeg.agent.cards import active_issues
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

FACTCHECK_BEFORE = timedelta(hours=10)
DEADLINE_SOON = timedelta(hours=3)


@dataclass(frozen=True)
class Timer:
    kind: str
    thread: str
    at: datetime
    key: str


def zucai_timers(data_dir, *, now: datetime) -> list[Timer]:
    out = []
    for issue in active_issues(data_dir, now=now):
        doc = read_json(Path(data_dir) / "zucai" / f"{issue}-issue.json", {}) or {}
        deadline = parse_bj(doc.get("sale_deadline"))
        if deadline is None or deadline <= now:
            continue
        for kind, before in (("factcheck_due", FACTCHECK_BEFORE),
                             ("deadline_soon", DEADLINE_SOON)):
            out.append(Timer(kind, f"zucai:{issue}", deadline - before, f"timer:{kind}:{issue}"))
    return out


def fire(data_dir, timers: list[Timer], *, now: datetime) -> int:
    """到点的定时器各写一条事件；返回这一轮新响了几个。"""
    fired = 0
    for timer in timers:
        if timer.at > now:
            continue
        if events.append(data_dir, "agent.timer", timer.thread,
                         {"kind": timer.kind, "at": timer.at.isoformat(timespec="minutes")},
                         source="calendar", dedupe_key=timer.key) is not None:
            fired += 1
    return fired
```

- [ ] **Step 4：通过**：`uv run pytest tests/agent/test_calendar.py -q`
- [ ] **Step 5：提交**：`git add nutmeg/agent/calendar.py tests/agent/test_calendar.py && git commit -m "feat(agent): 业务日历——截止前 10 小时核验、前 3 小时临近截止"`

---

### Task 3：规则与白名单 `nutmeg/agent/rules.py`

**Files:** Create `nutmeg/agent/rules.py`、`tests/agent/test_rules.py`

- [ ] **Step 1：测试**

```python
from datetime import datetime

import pytest

from nutmeg.agent import rules
from nutmeg.agent.cards import Card
from nutmeg.agent.events import Event
from nutmeg.decision.bj_time import BJ

NOW = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)


def _card(*, research=False, retro=False, refs=("p.md",), deadline="2026-11-17 22:00"):
    steps = [("备料", True, ""), ("研究", research, ""), ("复盘", retro, "")]
    return Card("zucai:26999", "足彩 26999", "研究", steps, [], deadline, list(refs))


def _event(topic, thread="zucai:26999", **payload):
    return Event(1, "e", topic, thread, "t", payload)


CTX = rules.Context("/data", NOW, frozenset())


def test_prep_starts_research_when_the_deadline_is_within_36_hours():
    (a,) = rules.evaluate(_event("zucai.prep", slot="morning"), _card(), CTX)
    assert a.commands == (("research", "run", "--day", "2026-11-17", "--data-dir", "/data"),)
    assert a.key == "research:zucai:26999:morning:2026-11-17"
    assert rules.evaluate(_event("zucai.prep", slot="morning"), _card(research=True), CTX) == []
    far = _card(deadline="2026-11-20 22:00")
    assert rules.evaluate(_event("zucai.prep", slot="morning"), far, CTX) == []
    busy = rules.Context("/data", NOW, frozenset({"research_when_priced"}))
    assert rules.evaluate(_event("zucai.prep", slot="morning"), _card(), busy) == []


def test_complete_research_refreshes_and_drafts_once_an_hour():
    (a,) = rules.evaluate(_event("research.done"), _card(research=True), CTX)
    assert [c[:2] for c in a.commands] == [("research", "refresh"), ("judgment", "brief")]
    assert a.key == "refresh:zucai:26999:2026-11-17T13"


def test_factcheck_runs_on_the_timer_and_on_late_research():
    (a,) = rules.evaluate(_event("agent.timer", kind="factcheck_due"), _card(), CTX)
    assert a.commands[0][:2] == ("research", "fact-check")
    late = rules.Context("/data", datetime(2026, 11, 17, 15, 0, tzinfo=BJ), frozenset())
    acts = rules.evaluate(_event("research.done"), _card(research=True), late)
    assert {x.rule for x in acts} == {"refresh_after_research", "factcheck_when_due"}


def test_anchor_contradiction_alerts_only_close_to_the_deadline():
    e = _event("factcheck.done", file="26999-research-m3.json", anchor="home",
               contradicted=[{"side": "home", "claim": "队长伤愈回归", "published": ""}])
    assert rules.evaluate(e, _card(), CTX) == []                    # 离停售 9 小时：只进卡
    near = rules.Context("/data", datetime(2026, 11, 17, 18, 0, tzinfo=BJ), frozenset())
    (a,) = rules.evaluate(e, _card(), near)
    assert a.text.startswith("足彩 26999 m3 锚方有反证") and a.key == "alert:zucai:26999:m3"


def test_retro_reminder_needs_a_packet_and_no_retro():
    e = _event("zucai.prizes.official")
    (a,) = rules.evaluate(e, _card(), CTX)
    assert "复盘" in a.text and a.key == "retro:zucai:26999"
    assert rules.evaluate(e, _card(retro=True), CTX) == []
    assert rules.evaluate(e, _card(refs=()), CTX) == []


def test_every_command_a_rule_can_emit_is_whitelisted():
    for rule in rules.RULES:
        assert rule.__name__ in rules.RULE_NAMES
    with pytest.raises(ValueError, match="白名单"):
        rules._check(rules.Action("x", "t", "k", (("betslip", "register"),)))
```

- [ ] **Step 2：确认失败** → ImportError
- [ ] **Step 3：实现**

```python
"""路由规则（类 Super-agent S2）：事件 × 线程状态卡 → 动作。纯函数。

动作只有两种：起作业（命令前两段必须在 ALLOWED 里）、推一条消息（只推需要 Jun 动作的）。
下单、登记、签字、部署、改规则、装载定时器都不在白名单——路由永远做不了这些事。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from nutmeg.agent.cards import Card
from nutmeg.agent.events import Event
from nutmeg.decision.bj_time import parse_bj

ALLOWED = frozenset({("research", "run"), ("research", "refresh"), ("research", "fact-check"),
                     ("judgment", "brief")})
RESEARCH_HORIZON = timedelta(hours=36)
FACTCHECK_WINDOW = timedelta(hours=10)
ALERT_WINDOW = timedelta(hours=6)


@dataclass(frozen=True)
class Action:
    rule: str
    thread: str
    key: str
    commands: tuple[tuple[str, ...], ...] = ()
    text: str = ""


@dataclass(frozen=True)
class Context:
    data_dir: str
    now: datetime
    busy: frozenset


def _left(card: Card | None, now: datetime) -> timedelta | None:
    deadline = parse_bj(card.deadline) if card and card.deadline else None
    return None if deadline is None else deadline - now


def _done(card: Card, name: str) -> bool:
    return next((ok for step, ok, _ in card.steps if step == name), False)


def _issue(thread: str) -> str:
    return thread.split(":", 1)[1]


def research_when_priced(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    if e.topic != "zucai.prep" or card is None or _done(card, "研究"):
        return []
    left = _left(card, ctx.now)
    if left is None or left <= timedelta(0) or left > RESEARCH_HORIZON:
        return []
    if "research_when_priced" in ctx.busy:
        return []
    return [Action("research_when_priced", e.thread,
                   f"research:{e.thread}:{e.payload.get('slot')}:{ctx.now.date()}",
                   (("research", "run", "--day", card.deadline[:10], "--data-dir",
                     ctx.data_dir),))]


def refresh_after_research(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    if (e.topic != "research.done" or card is None or not e.thread.startswith("zucai:")
            or not _done(card, "研究")):
        return []
    return [Action("refresh_after_research", e.thread, f"refresh:{e.thread}:{ctx.now:%Y-%m-%dT%H}",
                   (("research", "refresh", "--day", card.deadline[:10], "--data-dir",
                     ctx.data_dir),
                    ("judgment", "brief", "--issue", _issue(e.thread), "--write", "--data-dir",
                     ctx.data_dir)))]


def factcheck_when_due(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    if card is None or not e.thread.startswith("zucai:"):
        return []
    timer = e.topic == "agent.timer" and e.payload.get("kind") == "factcheck_due"
    left = _left(card, ctx.now)
    late = (e.topic == "research.done" and left is not None
            and timedelta(0) < left <= FACTCHECK_WINDOW)
    if not (timer or late):
        return []
    return [Action("factcheck_when_due", e.thread, f"factcheck:{e.thread}:{ctx.now:%Y-%m-%dT%H}",
                   (("research", "fact-check", "--issue", _issue(e.thread), "--data-dir",
                     ctx.data_dir),))]


def alert_anchor_contradiction(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    anchor = e.payload.get("anchor")
    if e.topic != "factcheck.done" or card is None or anchor not in ("home", "away"):
        return []
    hits = [h for h in e.payload.get("contradicted") or [] if h.get("side") == anchor]
    left = _left(card, ctx.now)
    if not hits or left is None or left <= timedelta(0) or left > ALERT_WINDOW:
        return []
    match = str(e.payload.get("file", "")).split("research-", 1)[-1].removesuffix(".json")
    text = (f"{card.title} {match} 锚方有反证（离停售 {left.total_seconds() / 3600:.1f} 小时）："
            + "；".join(str(h.get("claim")) for h in hits[:2])
            + f"。先看原句再改，只降不升（nutmeg research fact-flags --issue {_issue(e.thread)}）")
    return [Action("alert_anchor_contradiction", e.thread, f"alert:{e.thread}:{match}", text=text)]


def retro_ready(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    if e.topic != "zucai.prizes.official" or card is None or _done(card, "复盘") or not card.refs:
        return []
    issue = _issue(e.thread)
    return [Action("retro_ready", e.thread, f"retro:{e.thread}",
                   text=f"{card.title} 官方奖金已出，可以结账并写复盘 §5（/zucai-packet {issue} retro）")]


RULES = (research_when_priced, refresh_after_research, factcheck_when_due,
         alert_anchor_contradiction, retro_ready)
RULE_NAMES = frozenset(rule.__name__ for rule in RULES)


def _check(action: Action) -> Action:
    for argv in action.commands:
        if tuple(argv[:2]) not in ALLOWED:
            raise ValueError(f"动作不在白名单：{' '.join(argv[:2])}（{action.rule}）")
    return action


def evaluate(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    return [_check(action) for rule in RULES for action in rule(e, card, ctx)]
```

- [ ] **Step 4：通过**：`uv run pytest tests/agent/test_rules.py -q`
- [ ] **Step 5：提交**：`git add nutmeg/agent/rules.py tests/agent/test_rules.py && git commit -m "feat(agent): 路由规则——备料即研究、研究齐即刷新初稿、截止前 10 小时核验、临近截止的锚方反证提醒、奖金出即提醒复盘"`

---

### Task 4：作业表 `nutmeg/agent/jobs.py`

**Files:** Create `nutmeg/agent/jobs.py`、`tests/agent/test_jobs.py`

- [ ] **Step 1：测试**

```python
from nutmeg.agent import events, jobs


class FakeProc:
    def __init__(self, code=None):
        self.pid, self.code = 4242, code

    def poll(self):
        return self.code


def test_same_key_starts_once_and_finishes_into_an_event(tmp_path):
    proc = FakeProc()
    spawned = []

    def spawner(argv, data_dir):
        spawned.append(argv)
        return proc

    job = jobs.start(tmp_path, rule="r", thread="zucai:1", key="k1",
                     commands=[["research", "fact-check", "--issue", "1"]], now="t0",
                     spawner=spawner)
    assert job.status == "running" and job.pid == 4242
    assert spawned[0][3:5] == ["ops-run", "agent.r"]
    assert "research fact-check --issue 1" in spawned[0][5]
    assert jobs.start(tmp_path, rule="r", thread="zucai:1", key="k1", commands=[["x"]],
                      now="t1", spawner=spawner) is None
    assert jobs.poll(tmp_path, now="t2") == []               # 还在跑
    proc.code = 0
    (done,) = jobs.poll(tmp_path, now="t3")
    assert (done.status, done.exit) == ("ok", 0)
    assert [e.topic for e in events.after(tmp_path, 0)] == ["agent.job.started", "agent.job.ok"]
    assert jobs.running(tmp_path) == []


def test_a_job_whose_process_vanished_is_marked_lost(tmp_path, monkeypatch):
    jobs.start(tmp_path, rule="r", thread="ops", key="k2", commands=[["research", "run"]],
               now="t0", spawner=lambda argv, d: FakeProc())
    jobs._PROCS.clear()                                       # 模拟路由重启
    monkeypatch.setattr(jobs, "_alive", lambda pid: False)
    (lost,) = jobs.poll(tmp_path, now="t1")
    assert lost.status == "lost"
```

- [ ] **Step 2：确认失败** → ImportError
- [ ] **Step 3：实现**

```python
"""路由起的作业（类 Super-agent S2）：同一个键只起一次，跑完把结局记成事件。

作业表与事件账同库（`<data>/agent/events.db` 的 jobs 表）。每个作业是一条
`nutmeg ops-run agent.<规则> '<段>' …`：逐段跑、逐段进 runs.jsonl（运维页与看门狗照常看得到），
退出码回到这里。路由重启时还挂着的作业查不到进程 → 记 lost。
"""
from __future__ import annotations

import json
import os
import shlex
import sqlite3
import subprocess
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from nutmeg.agent import events

REPO = Path(__file__).resolve().parents[2]
UV = "/opt/homebrew/bin/uv"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  job_id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL UNIQUE,
  rule TEXT NOT NULL,
  thread TEXT NOT NULL,
  commands TEXT NOT NULL,
  status TEXT NOT NULL,
  pid INTEGER,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  exit INTEGER
);
"""
_PROCS: dict[int, object] = {}
Spawner = Callable[[list[str], Path], object]


@dataclass(frozen=True)
class Job:
    job_id: int
    key: str
    rule: str
    thread: str
    commands: list
    status: str
    pid: int | None
    started_at: str
    finished_at: str | None
    exit: int | None


def _conn(data_dir) -> sqlite3.Connection:
    conn = events.connect(data_dir)
    conn.executescript(_SCHEMA)
    return conn


def _job(row) -> Job:
    return Job(row[0], row[1], row[2], row[3], json.loads(row[4]), row[5], row[6], row[7],
               row[8], row[9])


def command_line(rule: str, commands: list[list[str]], data_dir) -> list[str]:
    segments = [" ".join(shlex.quote(x) for x in [UV, "run", "nutmeg", *argv])
                for argv in commands]
    return [UV, "run", "nutmeg", "ops-run", f"agent.{rule}", *segments,
            "--data-dir", str(data_dir)]


def _spawn(argv: list[str], data_dir: Path):
    log = Path(data_dir) / "logs" / "agent.jobs.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        return subprocess.Popen(argv, cwd=REPO, stdout=handle, stderr=subprocess.STDOUT,
                                start_new_session=True)


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def get(data_dir, job_id: int) -> Job:
    with closing(_conn(data_dir)) as conn:
        return _job(conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone())


def running(data_dir) -> list[Job]:
    with closing(_conn(data_dir)) as conn:
        return [_job(r) for r in conn.execute(
            "SELECT * FROM jobs WHERE status IN ('starting', 'running') ORDER BY job_id")]


def recent(data_dir, *, limit: int = 30) -> list[Job]:
    with closing(_conn(data_dir)) as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY job_id DESC LIMIT ?", (limit,))
        return [_job(r) for r in rows]


def start(data_dir, *, rule: str, thread: str, key: str, commands: list[list[str]], now: str,
          spawner: Spawner | None = None) -> Job | None:
    """键已存在 → None（同一件事只做一次）；否则起进程、记一行、写 agent.job.started。"""
    with closing(_conn(data_dir)) as conn, conn:
        try:
            cur = conn.execute(
                "INSERT INTO jobs (key, rule, thread, commands, status, started_at) "
                "VALUES (?, ?, ?, ?, 'starting', ?)",
                (key, rule, thread, json.dumps(commands, ensure_ascii=False), now))
        except sqlite3.IntegrityError:
            return None
        job_id = cur.lastrowid
    proc = (spawner or _spawn)(command_line(rule, commands, data_dir), Path(data_dir))
    _PROCS[job_id] = proc
    with closing(_conn(data_dir)) as conn, conn:
        conn.execute("UPDATE jobs SET status = 'running', pid = ? WHERE job_id = ?",
                     (proc.pid, job_id))
    events.emit(data_dir, "agent.job.started", thread,
                {"rule": rule, "key": key, "job_id": job_id}, source="router")
    return get(data_dir, job_id)


def poll(data_dir, *, now: str) -> list[Job]:
    """收作业结局：跑完的记 ok / failed，进程没了又不在本进程手里的记 lost。"""
    finished = []
    for job in running(data_dir):
        proc = _PROCS.get(job.job_id)
        if proc is None:
            if _alive(job.pid):
                continue
            code, status, topic = None, "lost", "agent.job.lost"
        else:
            code = proc.poll()
            if code is None:
                continue
            _PROCS.pop(job.job_id, None)
            status, topic = ("ok", "agent.job.ok") if code == 0 else ("failed", "agent.job.failed")
        with closing(_conn(data_dir)) as conn, conn:
            conn.execute("UPDATE jobs SET status = ?, exit = ?, finished_at = ? WHERE job_id = ?",
                         (status, code, now, job.job_id))
        events.emit(data_dir, topic, job.thread,
                    {"rule": job.rule, "key": job.key, "job_id": job.job_id, "exit": code},
                    source="router")
        finished.append(get(data_dir, job.job_id))
    return finished
```

- [ ] **Step 4：通过**：`uv run pytest tests/agent/test_jobs.py -q`
- [ ] **Step 5：提交**：`git add nutmeg/agent/jobs.py tests/agent/test_jobs.py && git commit -m "feat(agent): 作业表——同键只起一次、经 ops-run 跑、结局记成事件"`

---

### Task 5：路由 `nutmeg/agent/router.py`

**Files:** Create `nutmeg/agent/router.py`、`tests/agent/test_router.py`

- [ ] **Step 1：测试**

```python
import json
from datetime import datetime

from nutmeg.agent import events, jobs, router
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue
from tests.agent.test_jobs import FakeProc

NOW = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)


def test_first_tick_starts_at_the_tip_then_routes_new_events(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    events.append(tmp_path, "zucai.prep", "zucai:26999", {"slot": "morning"}, source="old")
    spawned, pushed = [], []
    kw = {"spawner": lambda argv, d: spawned.append(argv) or FakeProc(),
          "notifier": lambda action, data_dir: pushed.append(action.key), "sync": False}
    first = router.tick(tmp_path, now=NOW, **kw)
    assert first.started == ["factcheck:zucai:26999:2026-11-17T13"]   # 只处理定时器
    events.append(tmp_path, "research.done", "zucai:26999", {"file": "x"}, source="t")
    second = router.tick(tmp_path, now=NOW, **kw)
    assert second.started == ["refresh:zucai:26999:2026-11-17T13"]
    third = router.tick(tmp_path, now=NOW, **kw)
    assert third.started == [] and len(spawned) == 2
    beat = json.loads((tmp_path / "agent" / "heartbeat.json").read_text(encoding="utf-8"))
    assert beat["cursor"] == events.latest(tmp_path) or beat["cursor"] <= events.latest(tmp_path)


def test_dry_run_neither_starts_nor_moves_the_cursor(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    events.advance(tmp_path, router.CONSUMER, 0)
    events.append(tmp_path, "research.done", "zucai:26999", {"file": "x"}, source="t")
    report = router.tick(tmp_path, now=NOW, sync=False, dry_run=True,
                         spawner=lambda a, d: FakeProc(), notifier=lambda a, d: None)
    assert report.started and all(s.startswith("[dry]") for s in report.started)
    assert jobs.recent(tmp_path) == [] and events.cursor(tmp_path, router.CONSUMER) == 0


def test_a_second_router_cannot_take_the_lock(tmp_path):
    held = router.acquire_lock(tmp_path)
    assert held is not None and router.acquire_lock(tmp_path) is None
    held.close()
```

注意第一条：定时器在第一轮由 `calendar.fire` 写入，序号在游标之后，所以第一轮会处理它（`factcheck_due` 12:00 已过）；更早写进账里的 `zucai.prep` 在游标之前，不会被重放。

- [ ] **Step 2：确认失败** → ImportError
- [ ] **Step 3：实现**

```python
"""路由（类 Super-agent S2）：读事件账 → 按规则起作业或推消息；业务日历到点也是事件。

一轮 `tick`：内核桥 → 定时器 → 新事件逐条过规则 → 派发（作业表唯一键保证同一件事只做一次）
→ 收作业结局 → 写心跳。常驻 `run` 每 30 秒一轮（launchd KeepAlive）。第一次跑游标落在当前最新，
不重放历史事件。现有 cron 保留作兜底：路由动作与 cron 动作都幂等。
"""
from __future__ import annotations

import fcntl
import json
import os
import signal
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from nutmeg.agent import bridge, calendar, events, jobs, rules
from nutmeg.agent.cards import card_for
from nutmeg.decision.bj_time import BJ

CONSUMER = "router"
HEARTBEAT = "heartbeat.json"
LOCK = "router.lock"


@dataclass
class TickReport:
    timers: int = 0
    events: int = 0
    started: list[str] = field(default_factory=list)
    notified: list[str] = field(default_factory=list)
    finished: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def push(action: rules.Action, data_dir) -> None:
    from nutmeg.notifications.notify import notify

    notify(f"agent.{action.rule}", action.key, action.key, action.text,
           ledger=Path(data_dir) / "notifications" / "ledger.jsonl")


def _heartbeat(data_dir, now: datetime, report: TickReport) -> None:
    path = Path(data_dir) / "agent" / HEARTBEAT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "at": now.isoformat(timespec="seconds"), "pid": os.getpid(),
        "cursor": events.cursor(data_dir, CONSUMER),
        "running": [j.key for j in jobs.running(data_dir)], "errors": report.errors[-3:],
    }, ensure_ascii=False), encoding="utf-8")


def tick(data_dir, *, now: datetime, spawner=None, notifier=push, sync: bool = True,
         dry_run: bool = False, limit: int = 500) -> TickReport:
    report = TickReport()
    if sync:
        try:
            bridge.sync(data_dir)
        except Exception as exc:  # noqa: BLE001 —— 内核读不出不挡路由
            report.errors.append(f"bridge: {exc!r}"[:200])
    start = events.cursor(data_dir, CONSUMER)
    if start is None:
        start = events.latest(data_dir)
        events.advance(data_dir, CONSUMER, start)
    report.timers = calendar.fire(data_dir, calendar.zucai_timers(data_dir, now=now), now=now)
    rows = events.after(data_dir, start, limit=limit)
    report.events = len(rows)
    busy = {j.rule for j in jobs.running(data_dir)}
    cards: dict = {}
    for e in rows:
        if e.thread not in cards:
            cards[e.thread] = card_for(data_dir, e.thread, now=now)
        try:
            actions = rules.evaluate(e, cards[e.thread], rules.Context(str(data_dir), now,
                                                                       frozenset(busy)))
        except Exception as exc:  # noqa: BLE001 —— 一条规则炸了不挡其余事件
            report.errors.append(f"{e.topic}#{e.sequence}: {exc!r}"[:200])
            continue
        for action in actions:
            if dry_run:
                report.started.append(f"[dry] {action.rule} {action.key}")
            elif action.text:
                notifier(action, data_dir)
                report.notified.append(action.key)
            elif jobs.start(data_dir, rule=action.rule, thread=action.thread, key=action.key,
                            commands=[list(c) for c in action.commands],
                            now=now.isoformat(timespec="seconds"), spawner=spawner):
                report.started.append(action.key)
                busy.add(action.rule)
    if rows and not dry_run:
        events.advance(data_dir, CONSUMER, rows[-1].sequence)
    report.finished = [j.key for j in jobs.poll(data_dir, now=now.isoformat(timespec="seconds"))]
    _heartbeat(data_dir, now, report)
    return report


def acquire_lock(data_dir):
    path = Path(data_dir) / "agent" / LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def run(data_dir, *, interval: int = 30, once: bool = False, dry_run: bool = False,
        echo=print, sleep=time.sleep) -> int:
    lock = acquire_lock(data_dir)
    if lock is None:
        echo("另一个路由在跑（agent/router.lock 被占），退出")
        return 1
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))
    try:
        while True:
            now = datetime.now(BJ)
            try:
                report = tick(data_dir, now=now, dry_run=dry_run)
            except Exception as exc:  # noqa: BLE001 —— 一轮炸了下一轮再来；看门狗看心跳
                echo(f"⚠️路由这一轮失败：{exc!r}"[:300])
            else:
                if report.started or report.notified or report.finished or report.errors:
                    echo(f"{now:%m-%d %H:%M} 起 {report.started} 推 {report.notified} "
                         f"完 {report.finished} 错 {report.errors}")
            if once or stop["flag"]:
                return 0
            sleep(interval)
    finally:
        lock.close()
```

- [ ] **Step 4：通过**：`uv run pytest tests/agent -q`
- [ ] **Step 5：提交**：`git add nutmeg/agent/router.py tests/agent/test_router.py && git commit -m "feat(agent): 路由——一轮 tick 与常驻 run，单实例锁、心跳、第一次不重放历史"`

---

### Task 6：命令行 `agent run` / `agent jobs`

**Files:** Modify `nutmeg/interfaces/cli/agent.py`、`tests/agent/test_cli_agent.py`

- [ ] **Step 1：测试**（加到 `tests/agent/test_cli_agent.py`）

```python
def test_run_once_dry_and_jobs(tmp_path):
    r = CliRunner().invoke(app, ["agent", "run", "--once", "--dry-run", "--data-dir",
                                 str(tmp_path)])
    assert r.exit_code == 0, r.output
    r = CliRunner().invoke(app, ["agent", "jobs", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "还没有作业" in r.output
```

- [ ] **Step 2：确认失败**
- [ ] **Step 3：实现**（加到 `nutmeg/interfaces/cli/agent.py`）

```python
@agent_app.command("run")
def run_cmd(once: bool = typer.Option(False, "--once"),
            interval: int = typer.Option(30, "--interval"),
            dry_run: bool = typer.Option(False, "--dry-run", help="只打印会做什么，不起作业、不推、不前移游标"),
            data_dir: Path = _DATA_DIR) -> None:
    """常驻路由（launchd com.nutmeg.agent）；--once 跑一轮。"""
    from nutmeg.agent.router import run

    raise typer.Exit(run(data_dir, interval=interval, once=once, dry_run=dry_run,
                         echo=typer.echo))


@agent_app.command("jobs")
def jobs_cmd(limit: int = typer.Option(30, "--limit"), data_dir: Path = _DATA_DIR) -> None:
    """路由起过的作业。"""
    from nutmeg.agent.jobs import recent

    rows = recent(data_dir, limit=limit)
    if not rows:
        typer.echo("还没有作业")
        return
    for j in rows:
        typer.echo(f"#{j.job_id} {j.status:7} {j.started_at[5:16]} {j.rule} {j.key}"
                   + (f" exit={j.exit}" if j.exit is not None else ""))
```

- [ ] **Step 4：通过** → **Step 5：提交**：`git add nutmeg/interfaces/cli/agent.py tests/agent/test_cli_agent.py && git commit -m "feat(agent): nutmeg agent run / jobs"`

---

### Task 7：常驻作业定义与文档（装载单独问）

**Files:** Create `ops/launchd/com.nutmeg.agent.plist`；Modify `nutmeg/decision/day_runs.py`、`tests/decision/test_day_runs.py`、`docs/ARCHITECTURE.md`、`docs/ops/2026-09-20-scheduled-dataflows.md`

- [ ] **Step 1**：`ops/launchd/com.nutmeg.agent.plist`

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.nutmeg.agent</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string><string>-lc</string>
    <string>cd /Users/jz71/Projects/Nutmeg &amp;&amp; /opt/homebrew/bin/uv run nutmeg agent run --data-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data</string>
  </array>
  <key>WorkingDirectory</key><string>/Users/jz71/Projects/Nutmeg</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>60</integer>
  <key>StandardOutPath</key><string>/Users/jz71/Projects/Nutmeg/.nutmeg-data/logs/agent.out.log</string>
  <key>StandardErrorPath</key><string>/Users/jz71/Projects/Nutmeg/.nutmeg-data/logs/agent.err.log</string>
</dict>
</plist>
```

- [ ] **Step 2**：`nutmeg/decision/day_runs.py` 加证据函数与 JOBS 一行（证据＝心跳文件当天有写入）：

```python
def _agent_runs(data_dir: Path, day: str) -> list[Run]:
    """常驻路由的证据：`agent/heartbeat.json` 当天写过（每 30 秒一轮）。"""
    beat = read_json(data_dir / "agent" / "heartbeat.json", None)
    if not beat or str(beat.get("at", ""))[:10] != day:
        return []
    errors = beat.get("errors") or []
    return [Run(at=str(beat["at"])[11:16], status="warn" if errors else "ok",
                summary=f"在线；在跑 {len(beat.get('running') or [])} 个作业"
                        + (f"；最近错误 {errors[-1][:60]}" if errors else ""),
                evidence="agent/heartbeat.json")]
```

JOBS 加：

```python
    "com.nutmeg.agent": JobSpec(
        "智能体路由", "system", "按事件与业务日历起研究 / 核验 / 初稿作业，推需要你动作的消息",
        _agent_runs, rolling_log=True, since=lambda _data_dir: "2026-11-17"),
```

（`read_json`、`Run` 在 day_runs.py 里已有导入就直接用；`Run` 的 status 取值以该文件现有约定为准，没有 "warn" 就用现有的告警值。）`tests/decision/test_day_runs.py` 若有「plist 与 JOBS 一一对应」的断言，按新作业更新。

- [ ] **Step 3**：`docs/ARCHITECTURE.md` §2.1 作业表加一行、§2.4 补「路由」段（规则表、白名单、定时器、作业表、兜底关系、装载状态）、版本记录一行；`docs/ops/2026-09-20-scheduled-dataflows.md` 加 `com.nutmeg.agent` 一行（断流后果：事件驱动的提前动作停摆，cron 兜底照跑）。
- [ ] **Step 4**：`make verify`；生产只读：`uv run nutmeg agent run --once --dry-run`，记录它「会做什么」。
- [ ] **Step 5：提交**：显式列出 plist、day_runs.py、测试与两份文档。
- [ ] **Step 6（门 A，要 Jun 当次同意）**：`launchctl load ~/Library/LaunchAgents/com.nutmeg.agent.plist`（按 `nutmeg_launchd_state` 记忆里的现行装载方式：先 `launchctl list | grep nutmeg` 看现状）。装载后 10 分钟内看 `agent/heartbeat.json` 与 `uv run nutmeg agent jobs`。
- [ ] **Step 7**：跑满一期后写证据 `docs/superpowers/evidence/<日>-super-agent-s2.md`：事件到动作的延迟、无人工启动的步骤数、重复副作用（应为 0）。

## 自查

- 设计稿 3.4 的 Fast Path、业务日历、cron 兜底都有任务对应；Slow Path（LLM）在 S4。
- 规则、动作、作业、路由的名字在测试与实现里一致：`rules.evaluate / Context / Action / RULES / RULE_NAMES / ALLOWED / _check`、`jobs.start / poll / running / recent / get / command_line / _alive / _PROCS`、`router.tick / run / acquire_lock / CONSUMER / push`、`calendar.zucai_timers / fire`。
- 白名单不含下单、登记、签字、部署、装载；有测试守。
