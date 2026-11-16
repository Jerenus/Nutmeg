"""周决定清单（类 Super-agent S3）：待签一条一行、最老的在前；CLI 读 inbox()（到期没答的先按默认
动作落账，与 /inbox 页同一口径）；测试从不真推。"""
from datetime import datetime

from typer.testing import CliRunner

from nutmeg.decision.bj_time import BJ
from nutmeg.decision.proposals import DIGEST_MAX, answer, digest, inbox, propose
from nutmeg.interfaces.cli import app
from nutmeg.notifications.notify import NotifyResult

FAR = "2099-01-01T00:00:00+08:00"     # 到期落账另有测试；这里要它一直待签


def test_digest_lists_oldest_first_with_defaults(tmp_path):
    propose(tmp_path, title="旧提案", at="2026-10-01T10:00:00+08:00", deadline=FAR)
    propose(tmp_path, title="新提案", at="2026-11-16T10:00:00+08:00", default="stale",
            deadline="2026-11-30T00:00:00+08:00")
    text = digest(inbox(tmp_path, today="2026-11-17"), today="2026-11-17")
    lines = text.splitlines()
    assert lines[0] == "本周待签 2 条（最老 47 天）："
    assert "旧提案" in lines[1] and "2099-01-01 00:00 到期，不答按「不做」" in lines[1]
    assert "新提案" in lines[2] and "11-30 00:00 到期，不答按「不做」" in lines[2]
    assert lines[-1].startswith("答复：/inbox")
    assert digest([], today="2026-11-17") is None


def test_digest_skips_answered_and_caps_the_list(tmp_path):
    ids = [propose(tmp_path, title=f"第{i}条", at=f"2026-11-{i + 1:02d}T10:00:00+08:00",
                   deadline=FAR) for i in range(DIGEST_MAX + 2)]
    answer(tmp_path, ids[0], "sign", words="可以")
    lines = digest(inbox(tmp_path, today="2026-11-17"), today="2026-11-17").splitlines()
    assert lines[0] == f"本周待签 {DIGEST_MAX + 1} 条（最老 15 天）："
    assert "第0条" not in "\n".join(lines) and "第1条" in lines[1] and "第10条" in lines[10]
    assert lines[-2] == "……其余 1 条见 /inbox" and len(lines) == DIGEST_MAX + 3


def test_cli_digest_prints_without_sending(tmp_path):
    propose(tmp_path, title="一条", at="2026-11-16T10:00:00+08:00", deadline=FAR)
    propose(tmp_path, title="过期的", at="2026-10-01T10:00:00+08:00")   # 14 天后到期，早过了
    r = CliRunner().invoke(app, ["inbox", "digest", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "本周待签 1 条" in r.output and "过期的" not in r.output
    assert not (tmp_path / "notifications").exists()


def _no_real_send(monkeypatch, result="sent"):
    calls = []

    def fake_notify(kind, key, fingerprint, text, **kw):
        calls.append({"kind": kind, "key": key, "fingerprint": fingerprint, "text": text, **kw})
        return NotifyResult(result, None if result != "failed" else "boom")

    def no_network(*_a, **_k):
        raise AssertionError("测试里不许真推")

    monkeypatch.setattr("nutmeg.notifications.notify.notify", fake_notify)
    monkeypatch.setattr("nutmeg.notifications.notify._deliver", no_network)
    monkeypatch.setattr("nutmeg.interfaces.cli.inbox._now",
                        lambda: datetime(2026, 11, 16, 9, 30, tzinfo=BJ))
    return calls


def test_cli_digest_send_goes_through_the_notify_ledger_keyed_by_week(tmp_path, monkeypatch):
    calls = _no_real_send(monkeypatch)
    propose(tmp_path, title="一条", at="2026-11-10T10:00:00+08:00", deadline=FAR)
    r = CliRunner().invoke(app, ["inbox", "digest", "--send", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "推送：sent" in r.output
    (call,) = calls
    assert (call["kind"], call["key"], call["fingerprint"]) == (
        "inbox.digest", "2026-W47", "2026-W47")
    assert call["text"].startswith("本周待签 1 条")
    assert call["ledger"] == tmp_path / "notifications" / "ledger.jsonl"


def test_cli_digest_send_failure_exits_nonzero_and_nothing_pending_sends_nothing(
        tmp_path, monkeypatch):
    calls = _no_real_send(monkeypatch, result="failed")
    r = CliRunner().invoke(app, ["inbox", "digest", "--send", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "没有待签" in r.output and calls == []
    propose(tmp_path, title="一条", at="2026-11-10T10:00:00+08:00", deadline=FAR)
    r = CliRunner().invoke(app, ["inbox", "digest", "--send", "--data-dir", str(tmp_path)])
    assert r.exit_code == 1 and "推送：failed（boom）" in r.output and len(calls) == 1
