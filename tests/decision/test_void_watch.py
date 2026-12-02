"""停售前的作废场信号（26172：荷乙两场改期，各家报价在停售前两个半小时就停了）。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from nutmeg.decision.bj_time import BJ
from nutmeg.decision.void_watch import (
    frozen_matches,
    parse_500_status,
    parse_titan_last_changes,
    run_void_watch,
)

ISSUE = "26999"
DEADLINE = datetime(2026, 11, 27, 22, 0, tzinfo=BJ)
KICK = datetime(2026, 11, 28, 3, 0, tzinfo=BJ)

ROW = """<tr id="a{fid}" status="6" gy="荷乙,甲,乙" lid="154" fid="{fid}" class="bg02" r="1">
    <td align="center" class="">{no}</td>
    <td bgcolor="#FD91B5" class="ssbox_01"><a href="//x/">荷乙</a></td>
    <td align="center">第17轮</td>
    <td align="center">11-28 03:00</td>
    <td align="center"><span class="red">{status}</span></td>
    <td align="right"><a href="//x/team/1/">甲</a></td>
</tr>"""


class Recorder:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def __call__(self, kind, key, fingerprint, text, *, dry_run=False, **_):
        self.sent.append((kind, key, text))
        return "sent"


def _issue(tmp: Path) -> Path:
    z = tmp / "zucai"
    z.mkdir(parents=True, exist_ok=True)
    doc = {"issue_id": ISSUE, "sale_deadline": DEADLINE.strftime("%Y-%m-%d %H:%M"),
           "matches": [{"match_no": i, "home_team": f"主{i}", "away_team": f"客{i}",
                        "kickoff_bj": KICK.strftime("%Y-%m-%d %H:%M")} for i in range(1, 15)]}
    (z / f"{ISSUE}-issue.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return z


def test_500_status_column_is_read_per_match_number():
    html = "<table>" + ROW.format(fid=1, no=10, status="改期") + ROW.format(
        fid=2, no=11, status="未") + ROW.format(fid=3, no=13, status="待定") + "</table>"
    assert parse_500_status(html) == {"10": "改期", "11": "未", "13": "待定"}


def test_titan_last_change_times_are_read_as_utc():
    js = ('var MatchTime="2026,11-1,27,19,00,00"; var game=Array('
          '"281|1|Bet 365|3.1|3.7|2|29.52|24.73|45.75|91.5|3|3.4|2.2|30.81|27.18|42.01|92.42|'
          '0.95|0.92|0.91|2026,11-1,27,06,01,00|36*(英国)|1|0|0.98|1.00|0.83",'
          '"115|2|威廉希尔|3|3.5|2.1|1|1|1|1|3|3.4|2.2|1|1|1|1|1|1|1|2026,11-1,27,11,22,05|x|1|0");')
    assert parse_titan_last_changes(js) == [
        datetime(2026, 11, 27, 6, 1, 0, tzinfo=timezone.utc),
        datetime(2026, 11, 27, 11, 22, 5, tzinfo=timezone.utc)]


def test_frozen_means_nobody_moved_while_the_other_matches_kept_moving():
    now = datetime(2026, 11, 27, 13, 36, tzinfo=timezone.utc)
    old = now - timedelta(minutes=134)
    live = [now - timedelta(minutes=m) for m in (5, 20, 40, 70, 300)]
    changes = {"10": [old] * 200, "11": live * 3, "12": live * 2, "13": [old] * 150}
    flagged = frozen_matches(changes, now=now)
    assert set(flagged) == {"10", "13"}
    assert flagged["10"]["stale_min"] == 134 and flagged["10"]["peers_moving"] >= 8


def test_a_quiet_evening_is_not_a_freeze():
    """同期其它场也没几家在动（深夜、离开球还远）时，不拿「没动」当信号。"""
    now = datetime(2026, 11, 27, 13, 36, tzinfo=timezone.utc)
    old = now - timedelta(minutes=200)
    changes = {"10": [old] * 200, "11": [old] * 200 + [now - timedelta(minutes=10)],
               "12": [old] * 200}
    assert frozen_matches(changes, now=now) == {}


def test_void_status_pushes_once_and_names_the_match(tmp_path: Path):
    _issue(tmp_path)
    rec = Recorder()
    now = DEADLINE - timedelta(minutes=150)
    status = lambda issue: {"10": "改期", "11": "未"}  # noqa: E731
    out = run_void_watch(tmp_path, ISSUE, now=now, notify_fn=rec, fetch_status=status,
                         fetch_changes=lambda issue: {})
    assert out[0]["status"] == "pushed"
    kind, key, text = rec.sent[0]
    assert kind == "zucai.void" and "场 10 主10-客10" in text and "改期" in text
    assert "任放一面" in text and "两个来源" in text
    # 同一批场不重复推；多出一场再推一次
    assert run_void_watch(tmp_path, ISSUE, now=now + timedelta(minutes=15), notify_fn=rec,
                          fetch_status=status,
                          fetch_changes=lambda issue: {})[0]["status"] == "already_pushed"
    more = lambda issue: {"10": "改期", "13": "待定"}  # noqa: E731
    run_void_watch(tmp_path, ISSUE, now=now + timedelta(minutes=30), notify_fn=rec,
                   fetch_status=more, fetch_changes=lambda issue: {})
    assert len(rec.sent) == 2 and "场 13" in rec.sent[1][2]


def test_freeze_alone_is_reported_as_suspected(tmp_path: Path):
    _issue(tmp_path)
    rec = Recorder()
    now = DEADLINE - timedelta(minutes=25)
    utc = now.astimezone(timezone.utc)
    old = utc - timedelta(minutes=134)
    live = [utc - timedelta(minutes=m) for m in (5, 20, 40, 70)]
    run_void_watch(tmp_path, ISSUE, now=now, notify_fn=rec, fetch_status=lambda issue: {},
                   fetch_changes=lambda issue: {"10": [old] * 100, "11": live, "12": live})
    text = rec.sent[0][2]
    assert "场 10" in text and "134 分钟没动" in text and "疑似" in text


def test_outside_the_window_or_on_fetch_errors_it_stays_silent(tmp_path: Path):
    _issue(tmp_path)
    rec = Recorder()
    boom_calls: list[str] = []

    def boom(issue):
        boom_calls.append(issue)
        raise RuntimeError("WAF")

    # 太早、停售后：不打网
    for now in (DEADLINE - timedelta(hours=6), DEADLINE + timedelta(minutes=1)):
        assert run_void_watch(tmp_path, ISSUE, now=now, notify_fn=rec, fetch_status=boom,
                              fetch_changes=boom) == []
    assert boom_calls == []
    # 窗口内取数失败：记一条、不推、不抛
    out = run_void_watch(tmp_path, ISSUE, now=DEADLINE - timedelta(hours=2), notify_fn=rec,
                         fetch_status=boom, fetch_changes=boom)
    assert out[0]["status"] == "no_signal" and rec.sent == []


def test_freeze_check_only_fires_near_the_deadline(tmp_path: Path):
    """各家报价要逐场各取一页：只在停售前 90 / 30 / 10 分钟三个刻度各查一次。"""
    _issue(tmp_path)
    calls: list[str] = []

    def changes(issue):
        calls.append(issue)
        return {}

    kw = dict(notify_fn=Recorder(), fetch_status=lambda issue: {}, fetch_changes=changes)
    run_void_watch(tmp_path, ISSUE, now=DEADLINE - timedelta(hours=3), **kw)
    assert calls == []
    for m in (85, 70, 55, 40, 25, 10):
        run_void_watch(tmp_path, ISSUE, now=DEADLINE - timedelta(minutes=m), **kw)
    assert len(calls) == 3


def test_patrol_only_checks_void_signals_when_asked(tmp_path: Path, monkeypatch):
    """巡检主循环默认不查（测试与手工调用不打网）；launchd 入口传 void_watch=True 才查。"""
    import nutmeg.decision.void_watch as vw
    from nutmeg.decision.lineup_watch import watch

    _issue(tmp_path)
    calls: list[str] = []
    monkeypatch.setattr(vw, "fetch_500_status", lambda issue: calls.append(issue) or {})
    now = DEADLINE - timedelta(hours=2)
    rep = watch(tmp_path, issue=ISSUE, now=now, notify_fn=Recorder(), base_url="")
    assert "void" not in rep["issues"][ISSUE] and calls == []
    rep = watch(tmp_path, issue=ISSUE, now=now, notify_fn=Recorder(), base_url="",
                void_watch=True)
    assert rep["issues"][ISSUE]["void"][0]["status"] == "no_signal" and calls == [ISSUE]
