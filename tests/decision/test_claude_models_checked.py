"""S4 分诊用的调用原语：保留 stderr、超时不漏 argv、失败分类；旧六处调用不受影响。"""
import json
import subprocess

import pytest

from nutmeg.decision import claude_models
from nutmeg.decision.claude_models import CallResult, parse_claude_json_output, run_claude_checked


class _Proc:
    def __init__(self, code=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = code, stdout, stderr


@pytest.fixture(autouse=True)
def _no_real_token(monkeypatch, tmp_path):
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("NUTMEG_CLAUDE_TOKEN_FILE", str(tmp_path / "absent"))


def _fake(monkeypatch, **kw):
    seen = {}

    def run(argv, **k):
        seen["argv"], seen["kw"] = argv, k
        if "raise_" in kw:
            raise kw["raise_"]
        return _Proc(**kw)

    monkeypatch.setattr(subprocess, "run", run)
    return seen


def _envelope(**doc):
    base = {"total_cost_usd": 0.004, "duration_ms": 900, "num_turns": 1,
            "usage": {"input_tokens": 10, "output_tokens": 5},
            "modelUsage": {"claude-sonnet-5-5": {}}}
    return json.dumps({**base, **doc})


def test_success_keeps_meta_and_passes_extra_argv(monkeypatch):
    seen = _fake(monkeypatch, stdout=_envelope(result='{"items": []}'))
    r = run_claude_checked("SYS", "in", model="sonnet", extra_argv=("--tools", ""))
    assert r == CallResult(0, '{"items": []}', r.meta, None, "")
    assert r.meta["cost_usd"] == 0.004 and r.meta["model"] == "claude-sonnet-5-5"
    argv = seen["argv"]
    assert argv[argv.index("--allowedTools") + 1] == "" and argv[-2:] == ["--tools", ""]
    assert argv[argv.index("--max-turns") + 1] == "1" and seen["kw"]["timeout"] == 120


def test_structured_output_wins_over_empty_result(monkeypatch):
    _fake(monkeypatch, stdout=_envelope(result="", structured_output={"items": [{"seq": 1}]}))
    r = run_claude_checked("SYS", "in", model="sonnet")
    assert json.loads(r.text) == {"items": [{"seq": 1}]} and r.failure is None


def test_auth_marker_in_stderr_is_auth(monkeypatch):
    _fake(monkeypatch, code=1, stdout="", stderr="Failed to authenticate. API Error: 401")
    r = run_claude_checked("SYS", "in", model="sonnet")
    assert r.failure == "auth" and "Failed to authenticate" in r.detail


def test_limit_marker_is_limit(monkeypatch):
    _fake(monkeypatch, code=1, stdout="You've reached your Fable limit · resets 3pm. "
                                      "/upgrade or manage usage credits to continue.")
    assert run_claude_checked("SYS", "in", model="sonnet").failure == "limit"


def test_a_reply_that_merely_mentions_usage_limits_is_not_a_failure(monkeypatch):
    _fake(monkeypatch, stdout=_envelope(result='{"items": [{"reply": "usage limit 说明"}]}'))
    assert run_claude_checked("SYS", "in", model="sonnet").failure is None


def test_a_reply_that_merely_quotes_a_login_error_is_not_a_failure(monkeypatch):
    _fake(monkeypatch, stdout=_envelope(
        result='{"items": [{"reply": "disabled Claude subscription access 是什么意思"}]}'))
    assert run_claude_checked("SYS", "in", model="sonnet").failure is None


def test_timeout_never_leaks_argv_or_system_prompt(monkeypatch):
    exc = subprocess.TimeoutExpired(cmd=["claude", "-p", "--system-prompt", "SECRET-SYSTEM"],
                                    timeout=120)
    _fake(monkeypatch, raise_=exc)
    r = run_claude_checked("SECRET-SYSTEM", "in", model="sonnet")
    assert r.failure == "timeout" and r.code == -1
    assert "SECRET-SYSTEM" not in r.text + r.detail and "claude" not in r.detail


def test_is_error_envelope_is_error_and_keeps_cost(monkeypatch):
    _fake(monkeypatch, code=1, stdout=_envelope(is_error=True, subtype="error_max_budget_usd",
                                                result="budget"))
    r = run_claude_checked("SYS", "in", model="sonnet")
    assert r.failure == "error" and r.meta["cost_usd"] == 0.004
    assert r.meta["subtype"] == "error_max_budget_usd"


def test_parser_keeps_cost_when_result_is_missing():
    text, meta = parse_claude_json_output(_envelope(is_error=True))
    assert meta["cost_usd"] == 0.004 and meta["is_error"] is True
    assert text == _envelope(is_error=True)                  # 文本仍是原 stdout，旧调用方照旧
    assert parse_claude_json_output("not json") == ("not json", {})


def test_a_metered_api_key_in_the_environment_is_refused_before_any_call(monkeypatch):
    seen = _fake(monkeypatch, stdout=_envelope(result="{}"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-x")
    r = run_claude_checked("SYS", "in", model="sonnet")
    assert r.failure == "error" and "ANTHROPIC_API_KEY" in r.detail and "argv" not in seen


def test_limit_markers_are_separate_from_auth_markers():
    assert not set(claude_models.LIMIT_MARKERS) & set(claude_models.AUTH_FAILURE_MARKERS)
    assert claude_models.is_limit_failure("You've reached your Fable limit")
    assert not claude_models.is_limit_failure("Invalid API key")
