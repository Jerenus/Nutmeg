"""作业表：同键只起一次、经 ops-run 跑、结局记成事件；起不来记 failed；读不建库不建表。"""
import shlex
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from nutmeg.agent import events, jobs
from tests.agent.test_rules import parse_cli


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
    assert job.status == "running" and job.pid == 4242 and job.started_at == "t0"
    assert spawned[0][3:5] == ["ops-run", "agent.r"]
    assert "research fact-check --issue 1" in spawned[0][5]
    assert jobs.start(tmp_path, rule="r", thread="zucai:1", key="k1", commands=[["x"]],
                      now="t1", spawner=spawner) is None
    assert len(spawned) == 1 and jobs.exists(tmp_path, "k1") and not jobs.exists(tmp_path, "k9")
    assert [j.key for j in jobs.running(tmp_path)] == ["k1"]
    assert jobs.poll(tmp_path, now="t2") == []               # 还在跑
    proc.code = 0
    (done,) = jobs.poll(tmp_path, now="t3")
    assert (done.status, done.exit, done.finished_at) == ("ok", 0, "t3")
    assert [e.topic for e in events.after(tmp_path, 0)] == ["agent.job.started", "agent.job.ok"]
    assert jobs.running(tmp_path) == [] and [j.key for j in jobs.recent(tmp_path)] == ["k1"]


def test_a_failing_job_is_recorded_as_failed(tmp_path):
    jobs.start(tmp_path, rule="r", thread="zucai:1", key="k1", commands=[["research", "run"]],
               now="t0", spawner=lambda argv, d: FakeProc(code=1))
    (done,) = jobs.poll(tmp_path, now="t1")
    assert (done.status, done.exit) == ("failed", 1)
    last = events.after(tmp_path, 0)[-1]
    assert last.topic == "agent.job.failed" and last.payload["exit"] == 1


def test_a_job_that_cannot_spawn_is_failed_not_left_starting(tmp_path):
    def broken(argv, data_dir):
        raise FileNotFoundError(2, "No such file or directory", jobs.UV)

    job = jobs.start(tmp_path, rule="r", thread="zucai:1", key="k3",
                     commands=[["research", "run", "--day", "2026-11-17"]], now="t0",
                     spawner=broken)
    assert (job.status, job.exit, job.pid, job.finished_at) == ("failed", None, None, "t0")
    assert jobs.running(tmp_path) == []
    (e,) = events.after(tmp_path, 0)
    assert e.topic == "agent.job.failed" and e.payload["exit"] is None
    assert "FileNotFoundError" in e.payload["error"]
    assert jobs.start(tmp_path, rule="r", thread="zucai:1", key="k3", commands=[["x"]],
                      now="t1", spawner=broken) is None          # 同键不再起
    assert [j.status for j in jobs.recent(tmp_path)] == ["failed"]


def test_a_job_whose_process_vanished_is_marked_lost(tmp_path, monkeypatch):
    jobs.start(tmp_path, rule="r", thread="ops", key="k2", commands=[["research", "run"]],
               now="t0", spawner=lambda argv, d: FakeProc())
    jobs._PROCS.clear()                                       # 模拟路由重启
    monkeypatch.setattr(jobs, "_alive", lambda pid: True)
    assert jobs.poll(tmp_path, now="t1") == []                # 进程还在：接着等
    monkeypatch.setattr(jobs, "_alive", lambda pid: False)
    (lost,) = jobs.poll(tmp_path, now="t2")
    assert lost.status == "lost" and lost.exit is None
    assert events.after(tmp_path, 0)[-1].topic == "agent.job.lost"


def test_an_orphan_running_past_six_hours_is_lost_even_if_its_pid_answers(tmp_path, monkeypatch):
    jobs.start(tmp_path, rule="r", thread="ops", key="k2", commands=[["research", "run"]],
               now="2026-11-17T08:00:00+08:00", spawner=lambda argv, d: FakeProc())
    jobs._PROCS.clear()                                       # 重启（或重启机器）后 PID 被复用
    monkeypatch.setattr(jobs, "_alive", lambda pid: True)
    assert jobs.poll(tmp_path, now="2026-11-17T13:00:00+08:00") == []
    (lost,) = jobs.poll(tmp_path, now="2026-11-17T14:30:00+08:00")
    assert lost.status == "lost"


def test_reading_jobs_creates_neither_the_ledger_nor_the_table(tmp_path):
    assert jobs.running(tmp_path) == [] and jobs.recent(tmp_path) == []
    assert not jobs.exists(tmp_path, "k") and jobs.poll(tmp_path, now="t0") == []
    assert not events.db_path(tmp_path).exists()
    events.append(tmp_path, "zucai.prep", "zucai:1", source="t")      # 账在、作业表还没建
    assert jobs.recent(tmp_path) == [] and jobs.running(tmp_path) == []
    with closing(sqlite3.connect(events.db_path(tmp_path))) as conn:
        assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'jobs'").fetchone() \
            is None


def test_the_command_line_is_one_ops_run_job_the_real_cli_accepts(tmp_path):
    data = tmp_path / "数据 目录"
    argv = jobs.command_line(
        "refresh_after_research",
        [["research", "refresh", "--day", "2026-11-17", "--data-dir", str(data)],
         ["judgment", "brief", "--issue", "26999", "--write", "--data-dir", str(data)]], data)
    assert argv[:5] == [jobs.UV, "run", "nutmeg", "ops-run", "agent.refresh_after_research"]
    ctx = parse_cli(argv[3:])
    assert ctx.params["label"] == "agent.refresh_after_research"
    assert Path(ctx.params["data_dir"]) == data
    first, second = ctx.params["commands"]
    for segment, issue_or_day in ((first, ("day", "2026-11-17")), (second, ("issue", "26999"))):
        words = shlex.split(segment)                          # ops-run 用 zsh -lc 跑每一段
        assert words[:3] == [jobs.UV, "run", "nutmeg"]
        params = parse_cli(words[3:]).params
        assert params[issue_or_day[0]] == issue_or_day[1] and Path(params["data_dir"]) == data


def test_the_real_spawner_logs_under_the_data_dir_in_its_own_session(tmp_path):
    """真起进程器只拿一个无害的 python -c 试：自成会话（路由被停时作业不跟着死）、输出进日志。"""
    probe = "import os; print('session-leader', os.getsid(0) == os.getpid())"
    proc = jobs._spawn([sys.executable, "-c", probe], tmp_path)
    assert proc.wait(timeout=30) == 0
    text = (tmp_path / "logs" / jobs.LOG).read_text(encoding="utf-8")
    assert "session-leader True" in text


def test_uv_is_an_absolute_path_that_exists():
    assert Path(jobs.UV).is_absolute() and Path(jobs.UV).exists()   # launchd 没有 PATH
    assert (jobs.REPO / "pyproject.toml").exists()


def _segment_rows(tmp_path, job, exits, *, ts="2026-11-17T08:05:00+08:00", label=None):
    """按 ops-run 的格式往 runs.jsonl 写这条作业各段的结局。"""
    import json

    argv = jobs.command_line(job.rule, job.commands, tmp_path)
    segments = argv[5:-2]
    ledger = tmp_path / "logs" / "runs.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as fh:
        for step, code in enumerate(exits, 1):
            fh.write(json.dumps({"ts": ts, "label": label or argv[4], "step": step,
                                 "n": len(segments), "cmd": segments[step - 1], "exit": code,
                                 "secs": 1.0, "tail": ""}, ensure_ascii=False) + "\n")


def _orphan(tmp_path, monkeypatch, commands):
    job = jobs.start(tmp_path, rule="factcheck_when_due", thread="zucai:26999", key="k9",
                     commands=commands, now="2026-11-17T08:00:00+08:00",
                     spawner=lambda argv, d: FakeProc())
    jobs._PROCS.clear()                                       # 路由重启：拿不到退出码了
    monkeypatch.setattr(jobs, "_alive", lambda pid: False)
    return job


def test_an_orphan_that_finished_while_the_router_was_down_is_settled_from_the_run_ledger(
        tmp_path, monkeypatch):
    """路由重启后 Popen 没了，但 ops-run 把每段结局写进了 runs.jsonl：按它结成 ok，
    依赖 agent.job.ok 的规则（核验完起草稿）不断链。"""
    job = _orphan(tmp_path, monkeypatch, [["research", "fact-check", "--issue", "26999"],
                                          ["research", "refresh", "--day", "2026-11-17"]])
    _segment_rows(tmp_path, job, [0, 0])
    (done,) = jobs.poll(tmp_path, now="2026-11-17T08:10:00+08:00")
    assert done.status == "ok" and done.exit == 0
    last = events.after(tmp_path, 0)[-1]
    assert last.topic == "agent.job.ok" and last.payload["rule"] == "factcheck_when_due"
    assert last.payload["recovered"] is True


def test_an_orphan_with_a_failed_segment_is_settled_as_failed(tmp_path, monkeypatch):
    job = _orphan(tmp_path, monkeypatch, [["research", "fact-check", "--issue", "26999"],
                                          ["research", "refresh", "--day", "2026-11-17"]])
    _segment_rows(tmp_path, job, [2, 0])
    (done,) = jobs.poll(tmp_path, now="2026-11-17T08:10:00+08:00")
    assert done.status == "failed" and done.exit == 1         # ops-run 有段失败退 1
    assert events.after(tmp_path, 0)[-1].topic == "agent.job.failed"


def test_an_orphan_is_still_lost_when_the_ledger_cannot_vouch_for_it(tmp_path, monkeypatch):
    job = _orphan(tmp_path, monkeypatch, [["research", "fact-check", "--issue", "26999"],
                                          ["research", "refresh", "--day", "2026-11-17"]])
    _segment_rows(tmp_path, job, [0])                                   # 只跑完第一段就没了
    _segment_rows(tmp_path, job, [0, 0], ts="2026-11-17T07:00:00+08:00")  # 起作业之前的旧行
    _segment_rows(tmp_path, job, [0, 0], label="agent.other_rule")      # 别的规则的行
    (lost,) = jobs.poll(tmp_path, now="2026-11-17T08:10:00+08:00")
    assert lost.status == "lost" and lost.exit is None
    assert events.after(tmp_path, 0)[-1].topic == "agent.job.lost"
