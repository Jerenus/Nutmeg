"""decision-am/close/settle 日循环编排(映射旧 6 任务)。

编排只串确定性动词,**不含判读**——判读(Read)由主循环 Claude 在 am 与 close 之间人工
插入(decision-read),express 的 legs 亦来自 Claude 判读(close 读 daily/<date>/legs.json)。
测试注入各动词替身(monkeypatch),断言调用顺序 + dispatch 旗标透传。不打网、不真推。
"""
import pytest
from typer.testing import CliRunner

import nutmeg.decision.ontology_adapter as ontology_adapter
from nutmeg.interfaces.cli import app

runner = CliRunner()
_DATE = "2026-07-08"


def _recorder(calls, name):
    def _fn(*_args, **_kwargs):
        calls.append(name)
        return f"{name}-ok"
    return _fn


# --- am ---------------------------------------------------------------------


# --- close ------------------------------------------------------------------


# --- CLI 旗标透传 -----------------------------------------------------------

def test_decision_am_cli(tmp_path, monkeypatch):
    seen: dict = {}

    def _fake(rd, od, *, issue=None, zucai_dir=None):
        seen.update(rd=rd, issue=issue)
        return "am-ok"

    monkeypatch.setattr(ontology_adapter, "run_decision_am_v2", _fake)
    r = runner.invoke(app, ["decision-am", "--run-date", _DATE,
                            "--output-dir", str(tmp_path), "--issue", "26091"])
    assert r.exit_code == 0, r.output
    assert seen["rd"] == _DATE and seen["issue"] == "26091"


def _am_result(*messages: str):
    from nutmeg.decision.workflow_result import DecisionStepResult, DecisionWorkflowResult

    steps = [DecisionStepResult("fetch", "failed", f"fetch: 失败 — {m}") for m in messages]
    steps.append(DecisionStepResult("sense-v2", "succeeded", "空盘(合法)"))
    return DecisionWorkflowResult("decision-am", _DATE, tuple(steps))


_NOT_ON_SALE = ("Sporttery calculator empty (not a WAF block): "
                "match list 0 Selling / 18 not yet on sale")


def test_decision_am_cli_nothing_on_sale_is_not_a_failure(tmp_path, monkeypatch):
    """2026-11-17：10:00 深研链在体彩还没开售的上午被记成失败段（10-15 起 7 次）。"""
    from nutmeg.decision import rsi_wiring

    called: list = []
    monkeypatch.setattr(ontology_adapter, "run_decision_am_v2",
                        lambda rd, od, **kw: _am_result(_NOT_ON_SALE))
    monkeypatch.setattr(rsi_wiring, "after_am", lambda **kw: called.append(kw))
    r = runner.invoke(app, ["decision-am", "--run-date", _DATE, "--output-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "空盘" in r.output and called == []        # 没板可建，不走 after_am


@pytest.mark.parametrize("message", [
    "Sporttery calculator empty (not a WAF block): match list 1 Selling / 8 not yet on sale",
    "Sporttery returned no matchInfoList (degraded/WAF response)",
    "Sporttery calculator fetch failed: 403",
])
def test_decision_am_cli_real_fetch_failures_still_fail(tmp_path, monkeypatch, message):
    """抓不到板面仍然报失败——绝不静默出假空盘。"""
    monkeypatch.setattr(ontology_adapter, "run_decision_am_v2",
                        lambda rd, od, **kw: _am_result(message))
    r = runner.invoke(app, ["decision-am", "--run-date", _DATE, "--output-dir", str(tmp_path)])
    assert r.exit_code == 1


def test_decision_am_cli_not_on_sale_plus_another_failure_still_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(ontology_adapter, "run_decision_am_v2",
                        lambda rd, od, **kw: _am_result(_NOT_ON_SALE, "store-ids: boom"))
    r = runner.invoke(app, ["decision-am", "--run-date", _DATE, "--output-dir", str(tmp_path)])
    assert r.exit_code == 1


def test_decision_settle_cli_defaults_dry_run(tmp_path, monkeypatch):
    seen: dict = {}

    def _fake(rd, od, *, dispatch, dry_run):
        seen.update(dispatch=dispatch, dry_run=dry_run)
        return "settle-ok"

    monkeypatch.setattr(ontology_adapter, "run_decision_settle_v2", _fake)
    r = runner.invoke(app, ["decision-settle", "--run-date", _DATE,
                            "--output-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert seen == {"dispatch": False, "dry_run": True}    # 默认 dry-run,不推
