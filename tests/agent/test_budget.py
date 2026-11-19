"""慢路径预算：日 20 次 / 时 6 次 / $3；调用前就计数；健康判定零模型；登录失效即降级。"""
import json
import threading
from datetime import datetime, timedelta

from nutmeg.agent import budget, events
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import CallResult

NOW = datetime(2026, 11, 30, 8, 0, tzinfo=BJ)


def _on(root, mode="on"):
    (root / "agent").mkdir(parents=True, exist_ok=True)
    (root / "agent" / "slow.json").write_text(json.dumps(
        {"mode": mode, "classes": ["human", "news", "watchdog", "dispatch"], "shadow": []}),
        encoding="utf-8")


def _run_row(root, at, *, exit_, cmd="uv run nutmeg research run --day 2026-11-30", tail=""):
    path = root / "logs" / "runs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": at.isoformat(timespec="seconds"), "label": "jczq.research",
                             "step": 1, "n": 1, "cmd": cmd, "exit": exit_, "secs": 3,
                             "tail": tail}) + "\n")


def test_off_and_rules_modes_never_allow_a_call(tmp_path):
    assert budget.gate(tmp_path, now=NOW).reason == "off"
    _on(tmp_path, mode="rules")
    assert budget.gate(tmp_path, now=NOW).reason == "rules"
    assert budget.gate(tmp_path, now=NOW, check_mode=False).ok
    assert not (tmp_path / budget.PATH).exists()                     # 读闸门不写盘


def test_daily_cap_counts_before_the_call(tmp_path):
    ids = [budget.reserve(tmp_path, seqs=[i], now=NOW + timedelta(minutes=11 * i))
           for i in range(21)]
    assert all(ids[:20]) and ids[20] is None
    assert budget.gate(tmp_path, now=NOW + timedelta(hours=4), check_mode=False).reason == "cap"
    assert budget.load(tmp_path, now=NOW + timedelta(days=1))["used"] == 0      # 北京日翻页


def test_hourly_and_cost_caps(tmp_path):
    for i in range(6):
        assert budget.reserve(tmp_path, seqs=[i], now=NOW)
    assert budget.reserve(tmp_path, seqs=[7], now=NOW) is None
    assert budget.gate(tmp_path, now=NOW, check_mode=False).reason == "hourly"
    later = NOW + timedelta(hours=2)
    cid = budget.reserve(tmp_path, seqs=[8], now=later)
    budget.settle(tmp_path, cid, CallResult(0, "{}", {"cost_usd": 3.01, "model": "m"}, None),
                  now=later)
    assert budget.gate(tmp_path, now=later, check_mode=False).reason == "cost"


def test_health_reads_runs_and_notifications_and_recovers_on_a_later_success(tmp_path):
    assert budget.health(tmp_path, now=NOW) is None
    _run_row(tmp_path, NOW - timedelta(hours=1), exit_=1, tail="Failed to authenticate. 401")
    assert budget.health(tmp_path, now=NOW) == "auth"
    _run_row(tmp_path, NOW - timedelta(minutes=10), exit_=0)
    assert budget.health(tmp_path, now=NOW) is None                   # 之后研究成功过＝已恢复
    _run_row(tmp_path, NOW - timedelta(minutes=5), exit_=1,
             tail="You've reached your Fable limit · manage usage credits to continue.")
    assert budget.health(tmp_path, now=NOW) == "limit"


def test_auth_notification_counts_as_a_bad_signal(tmp_path):
    path = tmp_path / "notifications" / "ledger.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"ts": (NOW - timedelta(hours=2)).isoformat(),
                                "kind": "ops.claude-auth", "key": "2026-11-30",
                                "status": "sent"}) + "\n", encoding="utf-8")
    assert budget.health(tmp_path, now=NOW) == "auth"
    assert budget.model_down(tmp_path, now=NOW) == "auth"


def test_auth_failure_degrades_once_and_resume_clears(tmp_path):
    cid = budget.reserve(tmp_path, seqs=[1], now=NOW)
    budget.settle(tmp_path, cid, CallResult(1, "", {}, "auth", "Invalid API key"), now=NOW)
    assert budget.gate(tmp_path, now=NOW, check_mode=False).reason == "auth"
    assert budget.load(tmp_path, now=NOW)["calls"][0]["failure"] == "auth"
    cid2 = budget.reserve(tmp_path, seqs=[2], now=NOW)
    assert cid2 is None
    assert len(events.recent(tmp_path, "slow.degraded")) == 1
    assert budget.resume(tmp_path, now=NOW)["reason"] == "auth"
    assert budget.gate(tmp_path, now=NOW, check_mode=False).ok


def test_a_later_successful_research_segment_clears_auth_degrade(tmp_path):
    cid = budget.reserve(tmp_path, seqs=[1], now=NOW)
    budget.settle(tmp_path, cid, CallResult(1, "", {}, "auth"), now=NOW)
    _run_row(tmp_path, NOW + timedelta(minutes=30), exit_=0,
             cmd="uv run nutmeg research fact-check --issue 26999")
    assert budget.gate(tmp_path, now=NOW + timedelta(hours=1), check_mode=False).ok


def test_concurrent_reserves_are_serialised(tmp_path, monkeypatch):
    monkeypatch.setattr(budget, "HOURLY_CAP", 100)
    got = []
    threads = [threading.Thread(target=lambda: got.extend(
        budget.reserve(tmp_path, seqs=[0], now=NOW) for _ in range(5))) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len([g for g in got if g]) == 10 and budget.load(tmp_path, now=NOW)["used"] == 10


def test_manual_resume_also_clears_todays_bad_run_signal_until_a_new_one(tmp_path):
    """`agent slow resume` 之后闸门不许还读着恢复之前的失败段；之后再坏一次才重新拦。"""
    bad = "Invalid API key · Please run /login"
    _run_row(tmp_path, NOW - timedelta(hours=1), exit_=1, tail=bad)
    assert budget.model_down(tmp_path, now=NOW) == "auth"
    budget.resume(tmp_path, now=NOW)
    assert budget.health(tmp_path, now=NOW) is None
    assert budget.model_down(tmp_path, now=NOW) is None
    assert budget.gate(tmp_path, now=NOW, check_mode=False).ok
    later = NOW + timedelta(hours=2)
    _run_row(tmp_path, NOW + timedelta(hours=1), exit_=1, tail=bad)
    assert budget.model_down(tmp_path, now=later) == "auth"
