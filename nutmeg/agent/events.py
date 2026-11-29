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
           "wallet:<YYYY-MM>", "inbox", "ops", "notify", "chat")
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
    "zucai.prizes.official": "足彩官方奖金入库（新的一期）；路由据此结账（钱数读缓存，不读载荷）",
    "notify.sent": "Telegram 推送发出",
    "notify.failed": "Telegram 推送失败",
    "watchdog.alert": "看门狗发现（payload.kind / key / push / retry）",
    "wallet.snapshot": "你报的 500 app 余额快照",
    "rsi.grade": "实验结账读数（内核桥）",
    "rsi.verdict": "实验判决（内核桥）",
    "rsi.deployment": "实验部署 / 退役（内核桥）",
    "read.committed": "判读写入内核（内核桥）",
    "read.drafted": "判读草稿写入内核（内核桥；竞彩 09-30 起只走草稿）。板面入库与每次刷新都会有，"
                    "路由据此起竞彩研究 / 出判决页",
    "match.result": "赛果写入内核（内核桥）",
    "agent.timer": "业务日历定时器到点（payload.kind＝factcheck_due / deadline_soon；"
                   "起草员开着时还有 packet_draft_due；提名开着时还有每周一的 nominate_due）",
    "agent.job.started": "路由起了一个作业",
    "agent.job.ok": "路由起的作业跑完（退出码 0；payload.recovered＝路由重启后按 runs.jsonl 找回）",
    "agent.job.failed": "路由起的作业失败（含进程没起来：payload.exit 为空、带 error）",
    "agent.job.lost": "路由重启后作业进程已不在、runs.jsonl 里各段的行也不全（结局不明）",
    "human.message": "Jun 的自由文本（前台转交 `agent say`；payload.text / channel / who / obj；"
                     "不是签字）",
    "triage.done": "慢路径分诊一条事件的结局"
                   "（payload.seq / kind / verb / reply / reason / applied）",
    "agent.dispatch.requested": "白名单派发请求（前台或分诊；路由复核后才起作业）",
    "agent.dispatch.rejected": "派发请求在路由侧复核没过"
                               "（payload.verb / reason / seq＝请求的事件号）",
    "slow.degraded": "慢路径降级（payload.reason＝auth / limit）",
    # 类 Super-agent S5（2026-11-17）
    "packet.draft.started": "分析包起草员开跑（payload：run_id、mode、input_hash）",
    "packet.draft.ready": "草稿落盘（payload：run_id、mode、check_ok、check_errors、calls、"
                          "cost_usd、lead_hours、superseded_by_session）",
    "packet.draft.failed": "起草失败（payload.failure＝auth/limit/schema/wall/error）",
    "packet.draft.skipped": "起草跳过（payload.reason）",
    "packet.draft.revealed": "shadow 草稿在停售前被人打开（盲测失效，draft-stats 剔除该期）",
    "nominate.freeze": "Jun 冻结批量提名目录（payload：catalog_sha、fd_fingerprint；"
                       "P3 签字后才用）",
    "nominate.batch.done": "一周批量提名跑完（payload：week、tried、revealed、survivors；P3）",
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


SAY_CHANNELS = ("telegram", "claude", "codex", "web")
SAY_MAX_CHARS = 2000


def say(data_dir, text: str, *, channel: str, obj: str = "",
        occurred_at: str | None = None) -> Event:
    """记一条 Jun 的自由文本（`human.message`，线程 chat）。CLI `agent say` 与网页总台共用这一处：
    载荷四个键、来源 `say:<渠道>`。这不是签字，也不调模型；写不进就抛。"""
    if channel not in SAY_CHANNELS:
        raise ValueError(f"channel 须为 {' / '.join(SAY_CHANNELS)}")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text 不能为空")
    return append(data_dir, "human.message", "chat",
                  {"text": text.strip()[:SAY_MAX_CHARS], "channel": channel,
                   "who": f"jun@{channel}", "obj": obj},
                  source=f"say:{channel}", occurred_at=occurred_at)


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


def latest(data_dir) -> int:
    """当前最大序号；没有账 → 0（不建库）。"""
    if not db_path(data_dir).exists():
        return 0
    with closing(connect(data_dir)) as conn:
        row = conn.execute("SELECT MAX(sequence) FROM events").fetchone()
    return int(row[0] or 0)


def seen_keys(data_dir, keys) -> set[str]:
    """这些去重键里已经记过的；没有账 → 空集（不建库）。只读，供 dry-run 判断「会不会响」。"""
    wanted = sorted({str(k) for k in keys})
    if not wanted or not db_path(data_dir).exists():
        return set()
    marks = ", ".join("?" * len(wanted))
    with closing(connect(data_dir)) as conn:
        return {row[0] for row in conn.execute(
            f"SELECT dedupe_key FROM events WHERE dedupe_key IN ({marks})", wanted)}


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


def has_key(data_dir, dedupe_key: str) -> bool:
    """去重键在账上没有。没有账 → False（不建库）。"""
    if not db_path(data_dir).exists():
        return False
    with closing(connect(data_dir)) as conn:
        return conn.execute("SELECT 1 FROM events WHERE dedupe_key = ?",
                            (dedupe_key,)).fetchone() is not None


def recent(data_dir, topic: str, *, limit: int = 20) -> list[Event]:
    """某个 topic 最近 `limit` 条，从新到旧。没有账 → []。"""
    if not db_path(data_dir).exists():
        return []
    with closing(connect(data_dir)) as conn:
        return _events(conn.execute(
            f"SELECT {_COLUMNS} FROM events WHERE topic = ? ORDER BY sequence DESC LIMIT ?",
            (topic, int(limit))))
