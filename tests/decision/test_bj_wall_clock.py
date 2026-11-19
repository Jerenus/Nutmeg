"""按日切片与落盘时刻一律按北京时间，不跟主机时区走（2026-11-18 清理）。

主机在北京时两者相同；这里把 `TZ` 换到纽约，证明换了主机时区之后日期与时刻不变。
"""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from nutmeg.decision.bj_time import BJ

# 北京 2026-11-18 00:30 ＝ 纽约 2026-11-17 11:30：按主机时区切片会落到前一天
STAMP = datetime(2026, 11, 18, 0, 30, tzinfo=BJ).timestamp()
DAY = "2026-11-18"


@pytest.fixture
def new_york(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def _touch(path: Path, text: str = "x\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (STAMP, STAMP))
    return path


def test_day_runs_slice_file_evidence_by_beijing_day(tmp_path: Path, new_york):
    from nutmeg.decision import day_runs

    _touch(tmp_path / "logs" / "decision.web.out.log")
    _touch(tmp_path / "analytics" / "deadcode" / f"{DAY}.md", "# 周报\n\n**零引用 3 处**\n")
    _touch(tmp_path / "analytics" / "account" / "2026-10.md", "**净值** −1\n")
    _touch(tmp_path / "jczq" / "daily" / DAY / "reads.json", "[]")
    _touch(tmp_path / "logs" / "demo.out.log", "done\n")
    assert [r.at for r in day_runs._web_runs(tmp_path, DAY)] == ["00:30"]
    assert day_runs._web_runs(tmp_path, "2026-11-17") == []
    assert [r.at for r in day_runs._deadcode_runs(tmp_path, DAY)] == ["00:30"]
    assert [r.at for r in day_runs._account_runs(tmp_path, DAY)] == ["00:30"]
    assert [r.at for r in day_runs._research(tmp_path, DAY)] == ["00:30"]
    assert [r.at for r in day_runs._log_tail_today("demo")(tmp_path, DAY)] == ["00:30"]


def test_launchd_rows_stamp_log_evidence_in_beijing_time(tmp_path: Path, new_york):
    from nutmeg.decision.day_ops import _log_evidence

    _touch(tmp_path / "rsi.loop.out.log", "ok\n")
    tail, at = _log_evidence(tmp_path, "com.nutmeg.rsi.loop")
    assert tail == "ok" and at.isoformat(timespec="minutes") == "2026-11-18T00:30+08:00"
    assert at.date().isoformat() == DAY


def test_default_clocks_write_beijing_offsets(tmp_path: Path, new_york):
    import subprocess

    from nutmeg.decision.bankroll import write_precommit
    from nutmeg.decision.crowd_source import fetch_issue
    from nutmeg.decision.ops_run import run_job

    out: list[str] = []
    run_job("demo", ["true"], data_dir=tmp_path, cwd=tmp_path, echo=out.append,
            runner=lambda cmd: subprocess.CompletedProcess(cmd, 0, "", ""))
    assert out[-1].endswith("+08:00")
    row = json.loads((tmp_path / "logs" / "runs.jsonl").read_text("utf-8").splitlines()[0])
    assert row["ts"].endswith("+08:00")

    key = write_precommit(tmp_path, "26166", slip_yuan=256, issue_yuan=512)
    sb = json.loads((tmp_path / "scoreboard.json").read_text("utf-8"))
    assert sb["adjudications"][key]["at"].endswith("+08:00")

    raw = {"matchInfo": [{"europeSp": "2.00 3.30 3.60", "hostName": "甲", "guestName": "乙"}]}
    path = fetch_issue(tmp_path, "26166", fetcher=lambda url: raw)
    assert json.loads(path.read_text("utf-8"))["snapshots"][0]["fetched_at"].endswith("+08:00")


def test_account_months_follow_the_beijing_calendar(monkeypatch):
    from nutmeg.decision import account

    class _Clock(datetime):
        @classmethod
        def now(cls, tz=None):                      # 北京已是 2027-01-01 01:00，UTC 还在 12-31
            return datetime(2026, 12, 31, 17, 0, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(account, "datetime", _Clock, raising=False)
    assert account.current_month() == "2027-01"
    assert account.previous_month() == "2026-12"
