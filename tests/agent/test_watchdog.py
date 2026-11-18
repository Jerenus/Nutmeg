"""看门狗：时限分档、路由心跳、连续失败、作业卡住、钱包、周一决定清单；只观察、记账、推。"""
import json
from datetime import datetime

from nutmeg.agent import events, jobs, watchdog
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue
from tests.agent.test_jobs import FakeProc


def _kinds(found):
    return sorted((f.kind, f.key) for f in found)


def test_issue_sla_tiers(tmp_path):
    z = _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    (z / "26999-research-m14.json").unlink()                      # 研究 13/14
    at = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)                 # 离停售 7 小时
    research = [f for f in watchdog.issue_findings(tmp_path, now=at) if f.kind == "research_late"]
    assert [(f.key, f.push, f.retry) for f in research] == [
        ("research_late:26999:10h", False, True)]
    later = datetime(2026, 11, 17, 17, 0, tzinfo=BJ)              # 离停售 5 小时
    found = watchdog.issue_findings(tmp_path, now=later)
    research = [f for f in found if f.kind == "research_late"]
    assert [(f.key, f.push, f.retry) for f in research] == [
        ("research_late:26999:10h", False, True), ("research_late:26999:6h", True, False)]
    assert any(f.kind == "packet_late" and f.push for f in found)
    closed = datetime(2026, 11, 17, 23, 0, tzinfo=BJ)
    assert watchdog.issue_findings(tmp_path, now=closed) == []    # 停售后不追时限


def test_router_heartbeat_only_when_loaded(tmp_path):
    now = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)
    loaded = "123\t0\tcom.nutmeg.agent\n"
    assert watchdog.router_findings(tmp_path, now=now, launchctl_text="") == []
    (f,) = watchdog.router_findings(tmp_path, now=now, launchctl_text=loaded)
    assert f.kind == "router_down" and f.push
    beat = tmp_path / "agent" / "heartbeat.json"
    beat.parent.mkdir(parents=True, exist_ok=True)
    beat.write_text(json.dumps({"at": "2026-11-17T14:55:00+08:00"}), encoding="utf-8")
    assert watchdog.router_findings(tmp_path, now=now, launchctl_text=loaded) == []
    watchdog_only = "123\t0\tcom.nutmeg.agent.watchdog\n"           # 只装了看门狗不算装了路由
    assert watchdog.router_findings(tmp_path, now=datetime(2026, 11, 18, tzinfo=BJ),
                                    launchctl_text=watchdog_only) == []


def test_repeated_failures_and_stuck_jobs(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    rows = [{"ts": f"2026-11-17T1{i}:00:00+08:00", "label": "zucai.prep", "step": 1, "n": 1,
             "exit": 1, "cmd": "x", "tail": "boom"} for i in range(2)]
    (logs / "runs.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    jobs.start(tmp_path, rule="r", thread="ops", key="k", commands=[["research", "run"]],
               now="2026-11-17T10:00:00+08:00", spawner=lambda a, d: FakeProc())
    now = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)
    assert _kinds(watchdog.job_findings(tmp_path, now=now)) == [
        ("job_failing", "job_failing:zucai.prep:2026-11-17"), ("job_stuck", "job_stuck:1")]
    # 同一条线程上又卡住两个：还是一条、键不变（同一件事不说三遍）；别的线程另算
    for key, thread in (("k2", "ops"), ("k3", "ops"), ("k4", "zucai:26999")):
        jobs.start(tmp_path, rule="r2", thread=thread, key=key, commands=[["research", "run"]],
                   now="2026-11-17T11:00:00+08:00", spawner=lambda a, d: FakeProc())
    found = [f for f in watchdog.job_findings(tmp_path, now=now) if f.kind == "job_stuck"]
    assert [(f.thread, f.key) for f in found] == [("ops", "job_stuck:1"),
                                                  ("zucai:26999", "job_stuck:4")]
    assert "3 个路由作业卡住" in found[0].text and "#1 r、#2 r2、#3 r2" in found[0].text


def test_wallet_mismatch_is_pushed_once_per_snapshot(tmp_path):
    from nutmeg.agent import wallet

    wallet.snapshot(tmp_path, 1000, at="2026-11-16T20:00:00+08:00")
    wallet.snapshot(tmp_path, 990, at="2026-11-17T20:00:00+08:00")
    (f,) = watchdog.wallet_findings(tmp_path, now=datetime(2026, 11, 17, 21, 0, tzinfo=BJ))
    assert f.kind == "wallet_mismatch" and f.thread == "wallet:2026-11" and "-10.00" in f.text


def test_run_records_once_and_hands_pushes_to_the_notifier(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    now = datetime(2026, 11, 17, 17, 0, tzinfo=BJ)
    pushed = []
    first = watchdog.run(tmp_path, now=now, launchctl_text="",
                         notifier=lambda f, d: pushed.append(f.key) or "sent")
    again = watchdog.run(tmp_path, now=now, launchctl_text="",
                         notifier=lambda f, d: pushed.append(f.key) or "deduplicated")
    assert first and all(r["new"] for r in first) and not any(r["new"] for r in again)
    half = len(pushed) // 2
    assert half and pushed[:half] == pushed[half:]                  # 推送去重交给通知账
    alerts = [e for e in events.after(tmp_path, 0) if e.topic == "watchdog.alert"]
    assert len(alerts) == len(first)


def test_dry_run_writes_nothing(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    rows = watchdog.run(tmp_path, now=datetime(2026, 11, 17, 17, 0, tzinfo=BJ),
                        launchctl_text="", notifier=lambda f, d: 1 / 0, dry_run=True)
    assert rows and not any(r["new"] for r in rows)
    assert not (tmp_path / "agent").exists()


def test_dry_run_on_monday_does_not_book_expired_proposals(tmp_path):
    """周一的 dry-run 也要读待签清单，但不许顺手把到期提案按默认动作落账。"""
    from nutmeg.decision.proposals import load, propose

    pid = propose(tmp_path, title="早就到期", at="2020-01-01T10:00:00+08:00", default="stale",
                  deadline="2020-01-10T21:00:00+08:00")
    before = (tmp_path / "proposals.jsonl").read_text(encoding="utf-8")
    watchdog.run(tmp_path, now=datetime(2026, 11, 16, 9, 30, tzinfo=BJ), launchctl_text="",
                 notifier=lambda f, d: 1 / 0, dry_run=True)
    assert (tmp_path / "proposals.jsonl").read_text(encoding="utf-8") == before
    assert next(r for r in load(tmp_path) if r["id"] == pid)["status"] == "pending"


def test_a_failed_ledger_write_does_not_drop_the_remaining_alerts(tmp_path, monkeypatch):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    (tmp_path / "zucai" / "26999-research-m14.json").unlink()
    calls = []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("disk full")
        return {"seq": len(calls)}

    monkeypatch.setattr(events, "append", flaky)
    pushed = []
    rows = watchdog.run(tmp_path, now=datetime(2026, 11, 17, 17, 0, tzinfo=BJ), launchctl_text="",
                        notifier=lambda f, d: pushed.append(f.key) or "sent")
    assert len(calls) == len(rows) >= 2                     # 第一条记账失败，后面的照记照推
    assert rows[0]["new"] is False and "OSError" in rows[0]["error"]
    assert pushed


def test_weekly_digest_only_on_monday_morning(tmp_path):
    from nutmeg.decision.proposals import propose

    propose(tmp_path, title="一条", at="2026-11-10T10:00:00+08:00", default="stale",
            deadline="2026-12-31T00:00:00+08:00")
    monday = datetime(2026, 11, 16, 9, 30, tzinfo=BJ)
    (f,) = watchdog.digest_findings(tmp_path, now=monday)
    assert f.key == "digest:2026-W47" and f.text.startswith("本周待签 1 条")
    assert watchdog.digest_findings(tmp_path, now=monday.replace(hour=8)) == []
    assert watchdog.digest_findings(tmp_path, now=datetime(2026, 11, 17, 9, 30, tzinfo=BJ)) == []


def test_one_broken_check_does_not_hide_the_others(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("坏了")

    monkeypatch.setattr(watchdog, "wallet_findings", boom)
    found = watchdog.check(tmp_path, now=datetime(2026, 11, 17, 15, 0, tzinfo=BJ),
                           launchctl_text="123\t0\tcom.nutmeg.agent\n")
    assert {f.kind for f in found} >= {"router_down", "check_failed"}


def test_packet_late_mentions_only_live_drafts_and_push_count_unchanged(tmp_path):
    """S5.1（2026-11-17）：shadow 草稿停售前不进看门狗文案；live 草稿写明去哪看，推送种类不变。"""
    from tests.agent.test_cards import _draft_manifest

    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    later = datetime(2026, 11, 17, 17, 0, tzinfo=BJ)
    base = [f for f in watchdog.issue_findings(tmp_path, now=later) if f.kind == "packet_late"]
    _draft_manifest(tmp_path, "shadow")
    (f,) = [f for f in watchdog.issue_findings(tmp_path, now=later) if f.kind == "packet_late"]
    assert "草稿" not in f.text and "packet drafts" not in f.text and len(base) == 1
    _draft_manifest(tmp_path, "live", run_id="20261117T100000-123456")
    (f,) = [f for f in watchdog.issue_findings(tmp_path, now=later) if f.kind == "packet_late"]
    assert "草稿 20261117T100000-123456" in f.text and "packet drafts" in f.text and f.push
