"""路由：第一次从最新序号开始、定时器也是事件、同一件事只做一次；dry-run 什么都不写；
常驻循环扛得住一轮失败、SIGTERM 与 Ctrl-C，锁总会放掉。测试一律注入假起进程器与假推送器。"""
import json
import os
import signal
from datetime import datetime, timedelta

from nutmeg.agent import bridge, events, jobs, router, rules
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue
from tests.agent.test_jobs import FakeProc

NOW = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)
FACTCHECK = "factcheck:zucai:26999:2026-11-17T13"
REFRESH = "refresh:zucai:26999:2026-11-17T13"


def _fakes(**extra):
    """假起进程器、假推送器：绝不真起作业、绝不真推。"""
    spawned, pushed = [], []
    kw = {"spawner": lambda argv, d: spawned.append(argv) or FakeProc(),
          "notifier": lambda action, data_dir: pushed.append(action) or "sent", "sync": False,
          **extra}
    return kw, spawned, pushed


def _beat(root):
    return json.loads((root / "agent" / "heartbeat.json").read_text(encoding="utf-8"))


def _tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def test_first_tick_starts_at_the_tip_then_routes_new_events(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    events.append(tmp_path, "zucai.prep", "zucai:26999", {"slot": "morning"}, source="old")
    kw, spawned, pushed = _fakes()
    first = router.tick(tmp_path, now=NOW, **kw)
    assert first.timers == 1 and first.started == [FACTCHECK]      # 旧事件不重放，只处理定时器
    assert "research fact-check --issue 26999" in spawned[0][5]
    events.append(tmp_path, "research.done", "zucai:26999", {"file": "x"}, source="t")
    late = f"factcheck:zucai:26999:x#{events.latest(tmp_path)}"
    second = router.tick(tmp_path, now=NOW, **kw)
    assert second.started == [REFRESH, late]           # 晚到的研究按这一份另起核验（键带事件号）
    third = router.tick(tmp_path, now=NOW, **kw)
    assert third.started == [] and len(spawned) == 3 and pushed == []
    beat = _beat(tmp_path)
    assert beat["at"] == NOW.isoformat(timespec="seconds") and beat["pid"] == os.getpid()
    assert beat["cursor"] == events.cursor(tmp_path, router.CONSUMER)
    assert 0 < beat["cursor"] <= events.latest(tmp_path)
    assert beat["running"] == [j.key for j in jobs.running(tmp_path)] == [FACTCHECK, REFRESH,
                                                                           late]
    assert beat["errors"] == []


def test_finished_jobs_leave_the_heartbeat(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    proc = FakeProc()
    kw, _, _ = _fakes(spawner=lambda argv, d: proc)
    router.tick(tmp_path, now=NOW, **kw)
    proc.code = 0
    report = router.tick(tmp_path, now=NOW, **kw)
    assert report.finished == [FACTCHECK] and _beat(tmp_path)["running"] == []


def test_dry_run_neither_starts_nor_moves_the_cursor(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    events.advance(tmp_path, router.CONSUMER, 0)
    events.append(tmp_path, "research.done", "zucai:26999", {"file": "x"}, source="t")
    kw, spawned, pushed = _fakes()
    report = router.tick(tmp_path, now=NOW, dry_run=True, **kw)
    assert report.started == ["[dry] timer factcheck_due zucai:26999",
                              f"[dry] refresh_after_research {REFRESH}",
                              "[dry] factcheck_when_due factcheck:zucai:26999:x#1"]
    # 定时器那条：同一轮里已经有一份核验要起（它会核全部没核过的研究），不再起第二份
    assert report.timers == 1 and report.events == 1 and spawned == [] and pushed == []
    assert jobs.recent(tmp_path) == [] and events.cursor(tmp_path, router.CONSUMER) == 0
    assert [e.topic for e in events.after(tmp_path, 0)] == ["research.done"]   # 定时器没响
    assert not (tmp_path / "agent" / "heartbeat.json").exists()


def test_a_dry_run_tick_on_an_empty_data_dir_writes_nothing(tmp_path):
    kw, spawned, pushed = _fakes(sync=True)            # dry-run 连内核桥都不跑
    report = router.tick(tmp_path, now=NOW, dry_run=True, **kw)
    assert report.started == [] and report.errors == [] and spawned == [] and pushed == []
    assert not events.db_path(tmp_path).exists()
    assert not (tmp_path / "agent" / "heartbeat.json").exists()
    assert jobs.recent(tmp_path) == [] and _tree(tmp_path) == []      # 没有作业行，什么都没建


def test_a_dry_run_on_a_live_issue_reads_cards_but_writes_nothing(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    before = _tree(tmp_path)
    kw, spawned, pushed = _fakes()
    report = router.tick(tmp_path, now=NOW, dry_run=True, **kw)
    assert report.started == ["[dry] timer factcheck_due zucai:26999",
                              f"[dry] factcheck_when_due {FACTCHECK}"]
    assert _tree(tmp_path) == before and spawned == [] and pushed == []


def test_dry_run_skips_what_the_job_table_already_did(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    events.advance(tmp_path, router.CONSUMER, 0)
    jobs.start(tmp_path, rule="factcheck_when_due", thread="zucai:26999", key=FACTCHECK,
               commands=[["research", "fact-check", "--issue", "26999"]], now="t0",
               spawner=lambda argv, d: FakeProc())
    kw, _, _ = _fakes()
    report = router.tick(tmp_path, now=NOW, dry_run=True, **kw)
    assert report.started == ["[dry] timer factcheck_due zucai:26999"]


def test_an_anchor_contradiction_near_the_deadline_is_pushed_once(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    near = datetime(2026, 11, 17, 18, 0, tzinfo=BJ)
    kw, _, pushed = _fakes()
    router.tick(tmp_path, now=near, **kw)
    hit = {"file": "26999-research-m3.json", "anchor": "home",
           "contradicted": [{"side": "home", "claim": "队长伤愈回归", "published": ""}]}
    events.append(tmp_path, "factcheck.done", "zucai:26999", hit, source="t")
    report = router.tick(tmp_path, now=near, **kw)
    assert report.notified == ["alert:zucai:26999:m3"]
    assert [a.key for a in pushed] == ["alert:zucai:26999:m3"]
    assert pushed[0].text.startswith("足彩 26999 m3 锚方有反证")
    assert router.tick(tmp_path, now=near, **kw).notified == []
    dry = router.tick(tmp_path, now=near, dry_run=True, **kw)
    assert dry.notified == []


def test_a_failed_push_is_an_error_and_is_retried_until_it_goes_out(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    near = datetime(2026, 11, 17, 18, 0, tzinfo=BJ)
    key = "alert:zucai:26999:m3"
    outcomes, tries = ["failed", "boom", "sent"], []

    def flaky(action, data_dir):
        tries.append(action.key)
        outcome = outcomes.pop(0) if outcomes else "deduplicated"
        if outcome == "boom":
            raise OSError("网断了")
        return outcome

    kw, _, _ = _fakes(notifier=flaky)
    router.tick(tmp_path, now=near, **kw)
    hit = {"file": "26999-research-m3.json", "anchor": "home",
           "contradicted": [{"side": "home", "claim": "队长伤愈回归", "published": ""}]}
    events.append(tmp_path, "factcheck.done", "zucai:26999", hit, source="t")
    first = router.tick(tmp_path, now=near, **kw)
    assert first.notified == [] and any(key in e and "failed" in e for e in first.errors)
    assert any(key in e["error"] for e in _beat(tmp_path)["errors"])
    assert events.cursor(tmp_path, router.CONSUMER) == events.latest(tmp_path)
    second = router.tick(tmp_path, now=near, **kw)             # 没有新事件：照样补推
    assert second.notified == [] and any("网断了" in e for e in second.errors)
    third = router.tick(tmp_path, now=near, **kw)
    assert third.notified == [key] and tries == [key, key, key]
    assert router.tick(tmp_path, now=near, **kw).notified == [] and len(tries) == 3


def test_a_push_that_keeps_failing_is_given_up_after_a_while(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    near = datetime(2026, 11, 17, 18, 0, tzinfo=BJ)
    tries = []
    kw, _, _ = _fakes(notifier=lambda action, data_dir: tries.append(action.key) or "failed")
    router.tick(tmp_path, now=near, **kw)
    hit = {"file": "26999-research-m3.json", "anchor": "home",
           "contradicted": [{"side": "home", "claim": "x", "published": ""}]}
    events.append(tmp_path, "factcheck.done", "zucai:26999", hit, source="t")
    router.tick(tmp_path, now=near, **kw)
    later = near + router.PUSH_RETRY_FOR + timedelta(minutes=1)
    report = router.tick(tmp_path, now=later, **kw)
    assert len(tries) == 1 and any("放弃" in e for e in report.errors)
    assert router.tick(tmp_path, now=later, **kw).errors == [] and len(tries) == 1


def test_heartbeat_errors_outlive_a_clean_tick_then_age_out(tmp_path, monkeypatch):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")

    def broken(root):
        raise OSError("内核读不出")

    monkeypatch.setattr(bridge, "sync", broken)
    kw, _, _ = _fakes(sync=True)
    router.tick(tmp_path, now=NOW, **kw)
    clean = router.tick(tmp_path, now=NOW + timedelta(seconds=30), **_fakes()[0])
    assert clean.errors == []
    (kept,) = _beat(tmp_path)["errors"]                        # 下一轮干净，错误还在心跳里
    assert kept["at"] == NOW.isoformat(timespec="seconds") and "内核读不出" in kept["error"]
    router.tick(tmp_path, now=NOW + router.ERROR_TTL + timedelta(minutes=1), **_fakes()[0])
    assert _beat(tmp_path)["errors"] == []


def test_a_live_tick_runs_the_bridge_and_survives_it_failing(tmp_path, monkeypatch):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    calls = []

    def broken(root):
        calls.append(root)
        raise OSError("内核读不出")

    monkeypatch.setattr(bridge, "sync", broken)
    kw, _, _ = _fakes(sync=True)
    report = router.tick(tmp_path, now=NOW, **kw)
    assert calls == [tmp_path.absolute()] and report.started == [FACTCHECK]
    assert any(e.startswith("bridge: OSError") for e in report.errors)
    (timer,) = [e for e in events.after(tmp_path, 0) if e.topic == "agent.timer"]
    assert events.cursor(tmp_path, router.CONSUMER) == timer.sequence     # 游标照走


def test_events_the_bridge_writes_before_the_first_cursor_are_not_replayed(tmp_path, monkeypatch):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    names = iter(["old", "new"])

    def bridged(root):
        events.append(root, "research.done", "zucai:26999", {"file": next(names)},
                      source="kernel")
        return 1

    monkeypatch.setattr(bridge, "sync", bridged)
    kw, _, _ = _fakes(sync=True)
    first = router.tick(tmp_path, now=NOW, **kw)
    assert first.events == 1 and first.started == [FACTCHECK]        # 只有定时器，旧的不重放
    second = router.tick(tmp_path, now=NOW, **kw)
    (new,) = [e for e in events.after(tmp_path, 0) if e.payload.get("file") == "new"]
    assert second.started == [REFRESH, f"factcheck:zucai:26999:new#{new.sequence}"]


def test_a_job_that_cannot_start_is_an_error_not_a_running_job(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")

    def broken(argv, data_dir):
        raise FileNotFoundError(2, "No such file or directory", jobs.UV)

    kw, _, _ = _fakes(spawner=broken)
    report = router.tick(tmp_path, now=NOW, **kw)
    assert report.started == [] and any(FACTCHECK in e for e in report.errors)
    assert [j.status for j in jobs.recent(tmp_path)] == ["failed"]
    assert _beat(tmp_path)["running"] == [] and _beat(tmp_path)["errors"]


def test_a_broken_card_or_rule_is_recorded_and_the_cursor_still_moves(tmp_path, monkeypatch):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    kw, spawned, _ = _fakes()
    router.tick(tmp_path, now=NOW, **kw)

    def boom(*args, **kwargs):
        raise RuntimeError("卡坏了")

    monkeypatch.setattr(router, "card_for", boom)
    events.append(tmp_path, "research.done", "zucai:26999", {"file": "x"}, source="t")
    report = router.tick(tmp_path, now=NOW, **kw)
    assert report.started == [] and any("卡坏了" in e for e in report.errors)
    assert events.cursor(tmp_path, router.CONSUMER) == events.latest(tmp_path)
    monkeypatch.undo()
    monkeypatch.setattr(rules, "evaluate", boom)
    events.append(tmp_path, "research.done", "zucai:26999", {"file": "y"}, source="t")
    report = router.tick(tmp_path, now=NOW, **kw)
    assert any("卡坏了" in e for e in report.errors) and len(spawned) == 1
    assert events.cursor(tmp_path, router.CONSUMER) == events.latest(tmp_path)


def test_push_goes_through_notify_with_the_data_dir_ledger(tmp_path, monkeypatch):
    import nutmeg.notifications.notify as notify_module

    calls = []
    monkeypatch.setattr(notify_module, "notify", lambda *a, **k: calls.append((a, k))
                        or notify_module.NotifyResult("sent"))
    monkeypatch.setenv("NUTMEG_PRODUCTION_DATA_DIR", str(tmp_path))     # 只有生产根才真推
    action = rules.Action("retro_ready", "zucai:26999", "retro:zucai:26999", text="写复盘")
    assert router.push(action, tmp_path) == "sent"
    ((args, kwargs),) = calls
    assert args == ("agent.retro_ready", "retro:zucai:26999", "retro:zucai:26999", "写复盘")
    assert kwargs == {"ledger": tmp_path / "notifications" / "ledger.jsonl"}


def test_a_second_router_cannot_take_the_lock(tmp_path):
    held = router.acquire_lock(tmp_path)
    assert held is not None and router.acquire_lock(tmp_path) is None
    lines = []
    assert router.run(tmp_path, once=True, echo=lines.append) == 1
    assert "另一个路由在跑" in lines[0]
    held.close()
    again = router.acquire_lock(tmp_path)
    assert again is not None
    again.close()


def test_run_survives_a_failing_tick_and_stops_cleanly_on_sigterm(tmp_path, monkeypatch):
    calls = []

    def flaky(data_dir, **kw):
        calls.append(kw)
        if len(calls) == 1:
            raise RuntimeError("这一轮坏了")
        return router.TickReport(started=["k"])

    def nap(seconds):
        if len(calls) >= 2:
            os.kill(os.getpid(), signal.SIGTERM)          # launchd 停作业时发的就是它

    monkeypatch.setattr(router, "tick", flaky)
    previous = signal.getsignal(signal.SIGTERM)
    lines = []
    assert router.run(tmp_path, interval=3, echo=lines.append, sleep=nap) == 0
    assert len(calls) == 2 and calls[0]["dry_run"] is False
    assert any("这一轮失败" in s for s in lines) and any("起 ['k']" in s for s in lines)
    assert signal.getsignal(signal.SIGTERM) == previous
    lock = router.acquire_lock(tmp_path)                    # 锁放掉了
    assert lock is not None
    lock.close()


def test_run_handles_ctrl_c_and_releases_the_lock(tmp_path, monkeypatch):
    def interrupted(data_dir, **kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(router, "tick", interrupted)
    lines = []
    assert router.run(tmp_path, echo=lines.append, sleep=lambda s: None) == 130
    assert any("中断" in s for s in lines)
    lock = router.acquire_lock(tmp_path)
    assert lock is not None
    lock.close()


def test_run_dry_run_takes_no_lock_and_writes_nothing(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    before = _tree(tmp_path)
    kw, spawned, pushed = _fakes()
    del kw["sync"]
    lines = []
    code = router.run(tmp_path, once=True, dry_run=True, echo=lines.append,
                      clock=lambda: NOW, **kw)
    assert code == 0 and _tree(tmp_path) == before and spawned == [] and pushed == []
    assert f"[dry] factcheck_when_due {FACTCHECK}" in lines and "只读" in lines[-1]


def test_one_unreadable_pending_push_row_does_not_block_the_rest(tmp_path):
    """待推表里一行缺键或时刻坏了：丢掉这行并记错，其余照样补推。"""
    import json

    now = datetime(2026, 11, 17, 12, 0, tzinfo=BJ)
    path = tmp_path / "agent" / router.PENDING
    path.parent.mkdir(parents=True, exist_ok=True)
    good = {"rule": "r", "thread": "ops", "key": "k1", "text": "t", "since": now.isoformat()}
    path.write_text(json.dumps([{"rule": "r", "key": "bad"}, {**good, "since": "昨天"}, good]),
                    encoding="utf-8")
    report = router.TickReport()
    router._retry_pending(tmp_path, now, lambda action, root: "sent", report)
    assert report.notified == ["k1"] and len(report.errors) == 2
    assert json.loads(path.read_text(encoding="utf-8")) == []
