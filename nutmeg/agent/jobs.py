"""路由起的作业（类 Super-agent S2，2026-11-17）：同一个键只起一次，跑完把结局记成事件。

作业表与事件账同库（`<data>/agent/events.db` 的 jobs 表）。每个作业是一条
`nutmeg ops-run agent.<规则> '<段>' …`：逐段跑、逐段进 runs.jsonl（运维页与看门狗照常看得到），
退出码回到这里。进程没起来（uv 不在等）→ 当场记 failed，不留 starting；
路由重启后查不到进程、或孤儿作业跑过 LOST_AFTER（PID 多半被复用了）→ 按 runs.jsonl
里这条作业各段的行找回 ok / failed（2026-11-19），段没跑全才记 lost。
读（`running` / `recent` / `exists`）只读：没有账、没有作业表都当没有作业，不建库、不建表。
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
from datetime import timedelta
from pathlib import Path

from nutmeg.agent import events
from nutmeg.decision.bj_time import parse_bj

REPO = Path(__file__).resolve().parents[2]
UV = "/opt/homebrew/bin/uv"          # launchd 没有 PATH：写绝对路径（与 ops/launchd 各 plist 一致）
LOG = "agent.jobs.log"
LOST_AFTER = timedelta(hours=6)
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
_COLUMNS = "job_id, key, rule, thread, commands, status, pid, started_at, finished_at, exit"
_PROCS: dict[int, object] = {}
"""本进程起的作业：作业号 → Popen（只有它拿得到退出码）。"""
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
    """写用：建库、建表。"""
    conn = events.connect(data_dir)
    conn.executescript(_SCHEMA)
    return conn


def _job(row) -> Job:
    return Job(row[0], row[1], row[2], row[3], json.loads(row[4]), row[5], row[6], row[7],
               row[8], row[9])


def _select(data_dir, tail: str, params: tuple = ()) -> list[Job]:
    """只读：没有账 / 还没有作业表 → []（不建库、不建表）。"""
    if not events.db_path(data_dir).exists():
        return []
    with closing(events.connect(data_dir)) as conn:
        try:
            rows = conn.execute(f"SELECT {_COLUMNS} FROM jobs {tail}", params).fetchall()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc):
                return []
            raise
    return [_job(row) for row in rows]


def get(data_dir, job_id: int) -> Job:
    return _select(data_dir, "WHERE job_id = ?", (int(job_id),))[0]


def exists(data_dir, key: str) -> bool:
    return bool(_select(data_dir, "WHERE key = ?", (key,)))


def running(data_dir) -> list[Job]:
    return _select(data_dir, "WHERE status IN ('starting', 'running') ORDER BY job_id")


def recent(data_dir, *, limit: int = 30) -> list[Job]:
    return _select(data_dir, "ORDER BY job_id DESC LIMIT ?", (int(limit),))


def _segments(commands: list[list[str]]) -> list[str]:
    return [" ".join(shlex.quote(str(x)) for x in [UV, "run", "nutmeg", *argv])
            for argv in commands]


def command_line(rule: str, commands: list[list[str]], data_dir) -> list[str]:
    """一个作业＝一条 `ops-run agent.<规则>`，每条命令一段（ops-run 用 `zsh -lc` 跑段）。"""
    return [UV, "run", "nutmeg", "ops-run", f"agent.{rule}", *_segments(commands),
            "--data-dir", str(data_dir)]


def _spawn(argv: list[str], data_dir: Path):
    log = Path(data_dir) / "logs" / LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        # 自成一个会话：路由被 launchd 停掉时，跑到一半的研究不跟着死（结局照样进 runs.jsonl）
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


def _finish(data_dir, job_id: int, status: str, code: int | None, now: str) -> None:
    with closing(_conn(data_dir)) as conn, conn:
        conn.execute("UPDATE jobs SET status = ?, exit = ?, finished_at = ? WHERE job_id = ?",
                     (status, code, now, job_id))


def start(data_dir, *, rule: str, thread: str, key: str, commands: list[list[str]], now: str,
          spawner: Spawner | None = None) -> Job | None:
    """键已存在 → None（同一件事只做一次）；否则记一行、起进程、写 agent.job.started。

    进程起不来 → 这一行当场记 failed（exit 为空）并写 agent.job.failed，返回该作业。"""
    with closing(_conn(data_dir)) as conn, conn:
        try:
            cur = conn.execute(
                "INSERT INTO jobs (key, rule, thread, commands, status, started_at) "
                "VALUES (?, ?, ?, ?, 'starting', ?)",
                (key, rule, thread, json.dumps(commands, ensure_ascii=False), now))
        except sqlite3.IntegrityError:
            return None
        job_id = int(cur.lastrowid)
    try:
        proc = (spawner or _spawn)(command_line(rule, commands, data_dir), Path(data_dir))
    except Exception as exc:  # noqa: BLE001 —— 起不来（uv 不在、日志写不进）也不能留一行 starting
        _finish(data_dir, job_id, "failed", None, now)
        events.emit(data_dir, "agent.job.failed", thread,
                    {"rule": rule, "key": key, "job_id": job_id, "exit": None,
                     "error": f"{type(exc).__name__}: {exc}"[:200]}, source="router")
        return get(data_dir, job_id)
    _PROCS[job_id] = proc
    with closing(_conn(data_dir)) as conn, conn:
        conn.execute("UPDATE jobs SET status = 'running', pid = ? WHERE job_id = ?",
                     (getattr(proc, "pid", None), job_id))
    events.emit(data_dir, "agent.job.started", thread,
                {"rule": rule, "key": key, "job_id": job_id}, source="router")
    return get(data_dir, job_id)


def _orphan_too_old(job: Job, now: str) -> bool:
    started, current = parse_bj(job.started_at), parse_bj(now)
    return started is not None and current is not None and current - started > LOST_AFTER


def _ledger_exit(data_dir, job: Job) -> int | None:
    """孤儿作业的退出码从 runs.jsonl 找回（2026-11-19）：这条作业的每一段——标签、段号、
    命令逐字相同，时刻不早于起作业——都有一行 → 全 0 回 0、否则回 1（ops-run 的口径）；
    有一段没有行（ops-run 中途没了）、或读不出 → None，照旧记 lost。"""
    started = parse_bj(job.started_at)
    segments = _segments(job.commands)
    if started is None or not segments:
        return None
    exits: dict[int, int] = {}
    try:
        lines = (Path(data_dir) / "logs" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        try:
            row = json.loads(line)
            step, at = int(row["step"]), parse_bj(row["ts"])
            mine = (row["label"] == f"agent.{job.rule}" and int(row["n"]) == len(segments)
                    and 1 <= step <= len(segments) and row["cmd"] == segments[step - 1])
            if mine and at is not None and at >= started:
                exits.setdefault(step, int(row["exit"]))
        except (KeyError, TypeError, ValueError):
            continue
    if len(exits) < len(segments):
        return None
    return 1 if any(exits.values()) else 0


def poll(data_dir, *, now: str) -> list[Job]:
    """收作业结局：跑完的记 ok / failed；
    不在本进程手里、进程又没了（或跑过 LOST_AFTER）的先按 runs.jsonl 找回结局
    （事件带 recovered），找不回才记 lost。"""
    finished = []
    for job in running(data_dir):
        proc = _PROCS.get(job.job_id)
        extra: dict = {}
        if proc is None:
            if _alive(job.pid) and not _orphan_too_old(job, now):
                continue
            code = _ledger_exit(data_dir, job)
            extra = {} if code is None else {"recovered": True}
        else:
            code = proc.poll()
            if code is None:
                continue
            _PROCS.pop(job.job_id, None)
        status = "lost" if code is None else ("ok" if code == 0 else "failed")
        _finish(data_dir, job.job_id, status, code, now)
        events.emit(data_dir, f"agent.job.{status}", job.thread,
                    {"rule": job.rule, "key": job.key, "job_id": job.job_id, "exit": code,
                     **extra},
                    source="router")
        finished.append(get(data_dir, job.job_id))
    return finished
