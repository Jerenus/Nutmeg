from typer.testing import CliRunner

from nutmeg.agent import events
from nutmeg.interfaces.cli import app


def test_topics_card_brief_timeline_sync(tmp_path):
    r = CliRunner().invoke(app, ["agent", "topics"])
    assert r.exit_code == 0 and "factcheck.done" in r.output
    r = CliRunner().invoke(app, ["agent", "card", "inbox", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and r.output.startswith("inbox｜待签提案")
    r = CliRunner().invoke(app, ["agent", "card", "zucai:00000", "--data-dir", str(tmp_path)])
    assert r.exit_code == 1 and "没有这条线程" in r.output
    r = CliRunner().invoke(app, ["agent", "brief", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "wallet:" in r.output
    r = CliRunner().invoke(app, ["agent", "timeline", "zucai:26166", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "还没有这条线程的事件" in r.output
    events.append(tmp_path, "zucai.prep", "zucai:26166", {"slot": "morning"}, source="t")
    r = CliRunner().invoke(app, ["agent", "timeline", "zucai:26166", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "zucai.prep" in r.output
    r = CliRunner().invoke(app, ["agent", "sync", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "新转入 0 条" in r.output


def test_run_once_dry_writes_nothing_and_jobs_lists_the_job_table(tmp_path):
    from nutmeg.agent import jobs
    from tests.agent.test_jobs import FakeProc

    r = CliRunner().invoke(app, ["agent", "run", "--once", "--dry-run", "--data-dir",
                                 str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "[dry]" in r.output and "只读" in r.output
    assert list(tmp_path.iterdir()) == []                  # dry-run：不建库、不拿锁、不写心跳
    r = CliRunner().invoke(app, ["agent", "jobs", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "还没有作业" in r.output
    jobs.start(tmp_path, rule="factcheck_when_due", thread="zucai:26999", key="factcheck:x",
               commands=[["research", "fact-check", "--issue", "26999"]],
               now="2026-11-17T13:00:00+08:00", spawner=lambda argv, d: FakeProc())
    r = CliRunner().invoke(app, ["agent", "jobs", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "#1 running 11-17 13:00 factcheck_when_due factcheck:x" in r.output


def test_watchdog_dry_run_lists_without_writing(tmp_path, monkeypatch):
    # 不读本机的 launchctl：路由装载着（2026-11-30 起）时，空数据目录会报「心跳断了」。
    monkeypatch.setattr("nutmeg.decision.ops_status.launchctl_list", lambda: "")
    r = CliRunner().invoke(app, ["agent", "watchdog", "--dry-run", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "看门狗" in r.output and not (tmp_path / "agent").exists()


def test_watchdog_dry_run_reports_a_loaded_router_without_heartbeat(tmp_path, monkeypatch):
    monkeypatch.setattr("nutmeg.decision.ops_status.launchctl_list",
                        lambda: "123\t0\tcom.nutmeg.agent\n")
    r = CliRunner().invoke(app, ["agent", "watchdog", "--dry-run", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "[dry] router_down" in r.output and not (tmp_path / "agent").exists()
