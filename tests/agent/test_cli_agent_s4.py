"""S4 命令行：默认关闭时一切安全——分诊拒跑、派发只能 dry-run、开关要签过且对应的提案。"""
from datetime import datetime

from typer.testing import CliRunner

from nutmeg.agent import events, rules
from nutmeg.agent.events import Event
from nutmeg.decision import proposals
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.cli import app
from tests.agent.test_rules import parse_cli


def _run(*args, root):
    return CliRunner().invoke(app, ["agent", *args, "--data-dir", str(root)])


def test_off_by_default_everything_is_safe(tmp_path):
    r = _run("slow", "status", root=tmp_path)
    assert r.exit_code == 0 and "关闭" in r.output
    r = _run("budget", root=tmp_path)
    assert r.exit_code == 0 and "0/20" in r.output and "关闭" in r.output
    r = _run("say", "--text", "现在什么在等我", "--channel", "telegram", root=tmp_path)
    assert r.exit_code == 0 and "只记账" in r.output
    (e,) = events.recent(tmp_path, "human.message")
    assert e.payload["who"] == "jun@telegram" and e.thread == "chat"
    r = _run("triage", "--seq", str(e.sequence), root=tmp_path)
    assert r.exit_code == 1 and "未开启" in r.output
    r = _run("triage", "--seq", str(e.sequence), "--dry-run", root=tmp_path)
    assert r.exit_code == 0 and "<cards>" in r.output and "--json-schema" in r.output
    assert events.recent(tmp_path, "triage.done") == []               # dry-run 不落账
    r = _run("replies", root=tmp_path)
    assert r.exit_code == 0 and "还没有分诊回复" in r.output


def test_dispatch_and_enable_refusals(tmp_path):
    r = _run("dispatch", "register", "zucai:26999", "--dry-run", root=tmp_path)
    assert r.exit_code == 1 and "不在白名单" in r.output
    r = _run("dispatch", "refresh", "zucai:26999", root=tmp_path)
    assert r.exit_code == 1 and "没开" in r.output
    r = _run("slow", "enable", "--proposal", "P-nothere", root=tmp_path)
    assert r.exit_code == 1 and "签" in r.output
    r = _run("say", "--text", "x", "--channel", "email", root=tmp_path)
    assert r.exit_code == 2


def test_slow_propose_drafts_only_and_enable_needs_jun(tmp_path):
    r = _run("slow", "propose", "--classes", "human,news", "--shadow", "watchdog", root=tmp_path)
    assert r.exit_code == 0 and "P-" in r.output and "/inbox" in r.output
    (row,) = proposals.load(tmp_path)
    assert row["status"] == "pending" and row["ref"] == "agent.slow:on:human,news:watchdog"
    r = _run("slow", "enable", "--proposal", row["id"], root=tmp_path)
    assert r.exit_code == 1 and "签" in r.output                      # 机器起草的提案没签：开不了
    r = _run("slow", "status", root=tmp_path)
    assert "关闭" in r.output
    proposals.answer(tmp_path, row["id"], "sign")                     # 测试里模拟 Jun 本人签
    r = _run("slow", "enable", "--proposal", row["id"], "--classes", "human,news,dispatch",
             root=tmp_path)
    assert r.exit_code == 1 and "签" in r.output                      # 比提案宽：拒
    r = _run("slow", "enable", "--proposal", row["id"], root=tmp_path)
    assert r.exit_code == 0 and "已开" in r.output
    r = _run("slow", "disable", root=tmp_path)
    assert r.exit_code == 0 and "关闭" in _run("slow", "status", root=tmp_path).output


def test_the_triage_argv_the_router_emits_parses(tmp_path):
    (tmp_path / "agent").mkdir()
    (tmp_path / "agent" / "slow.json").write_text(
        '{"mode": "on", "classes": ["human"], "shadow": []}', encoding="utf-8")
    e = Event(7, "e", "human.message", "chat", "say", {"text": "x"})
    ctx = rules.Context(str(tmp_path), datetime(2026, 11, 17, 13, 0, tzinfo=BJ), frozenset())
    (a,) = rules.evaluate(e, None, ctx)
    for argv in a.commands:
        assert parse_cli(argv).params["seq"] == 7
