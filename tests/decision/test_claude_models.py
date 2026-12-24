import os

import pytest

from nutmeg.config.settings import AppSettings
from nutmeg.decision.claude_models import TOKEN_ENV, claude_env, model_argv, model_label


def test_model_argv_and_label_treat_empty_as_inherit():
    assert model_argv("") == [] and model_argv(None) == [] and model_argv(" ") == []
    assert model_argv("haiku") == ["--model", "haiku"]
    assert model_label("") == "default" and model_label("opus") == "opus"


def test_settings_default_to_cheap_logic_and_inherited_research(monkeypatch):
    monkeypatch.delenv("NUTMEG_MODEL_LOGIC", raising=False)
    monkeypatch.delenv("NUTMEG_MODEL_RESEARCH", raising=False)
    settings = AppSettings(_env_file=None)
    assert settings.model_logic == "sonnet" and settings.model_research == ""
    monkeypatch.setenv("NUTMEG_MODEL_RESEARCH", "sonnet")
    assert AppSettings(_env_file=None).model_research == "sonnet"


# —— 无人值守认证：长期 token（2026-10-06 launchd 下 OAuth 过期，12 场深研全挂）————
@pytest.fixture
def token_file(tmp_path, monkeypatch):
    path = tmp_path / "claude-oauth-token"
    monkeypatch.setenv("NUTMEG_CLAUDE_TOKEN_FILE", str(path))
    monkeypatch.delenv(TOKEN_ENV, raising=False)
    return path


def test_claude_env_injects_the_long_lived_token_from_the_private_file(token_file):
    token_file.write_text("sk-ant-oat01-test\n", encoding="utf-8")
    token_file.chmod(0o600)
    env = claude_env()
    assert env[TOKEN_ENV] == "sk-ant-oat01-test"
    assert env["PATH"] == os.environ["PATH"]          # 其余环境原样继承


def test_claude_env_inherits_unchanged_without_a_token_file(token_file):
    assert TOKEN_ENV not in claude_env()


def test_claude_env_keeps_an_explicitly_set_token(token_file, monkeypatch):
    token_file.write_text("from-file", encoding="utf-8")
    monkeypatch.setenv(TOKEN_ENV, "explicit")
    assert claude_env()[TOKEN_ENV] == "explicit"


def test_claude_env_tightens_a_token_file_others_can_read(token_file):
    token_file.write_text("sk-ant-oat01-test", encoding="utf-8")
    token_file.chmod(0o644)
    assert claude_env()[TOKEN_ENV] == "sk-ant-oat01-test"
    assert token_file.stat().st_mode & 0o077 == 0


def test_every_scheduled_claude_call_passes_the_token_env(token_file, monkeypatch):
    """深研、读者 B、brief 解读句三处 `claude -p` 都要带上 token 环境。"""
    import subprocess

    from nutmeg.decision import brief_writer, research_runner, rubric_reader

    token_file.write_text("sk-ant-oat01-test", encoding="utf-8")
    token_file.chmod(0o600)
    seen = []

    def fake_run(argv, **kwargs):
        seen.append((kwargs.get("env") or {}).get(TOKEN_ENV))
        return subprocess.CompletedProcess(argv, 0, stdout="{}", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    research_runner._claude_cli("sys", "brief")
    rubric_reader._claude_cli("sys", "in")
    brief_writer._claude_cli("sys", "in")
    assert seen == ["sk-ant-oat01-test"] * 3


def _proc(code, out="", err=""):
    import subprocess
    return lambda argv, **kw: subprocess.CompletedProcess(argv, code, stdout=out, stderr=err)


def test_auth_check_reports_ok_and_the_token_source_without_leaking_it(token_file):
    from nutmeg.decision.claude_models import auth_check

    token_file.write_text("sk-ant-oat01-secret", encoding="utf-8")
    token_file.chmod(0o600)
    report = auth_check(run=_proc(0, "ok"))
    assert report["ok"] is True and report["source"] == "token_file"
    assert report["file_mode"] == "600" and report["file_age_days"] == 0
    assert "sk-ant-oat01-secret" not in repr(report)


def test_auth_check_names_an_expired_login(token_file):
    from nutmeg.decision.claude_models import auth_check

    report = auth_check(run=_proc(
        1, "Failed to authenticate: OAuth session expired and could not be refreshed\n"))
    assert report["ok"] is False and report["auth_failure"] is True
    assert report["source"] == "inherited_login" and report["file_exists"] is False


def test_cli_auth_check_exits_nonzero_and_tells_how_to_fix(monkeypatch):
    from typer.testing import CliRunner

    import nutmeg.decision.claude_models as cm
    from nutmeg.interfaces.cli import app

    monkeypatch.setattr(cm, "auth_check", lambda **kw: {
        "ok": False, "returncode": 1, "auth_failure": True, "source": "inherited_login",
        "file": "/x/claude-oauth-token", "file_exists": False, "file_mode": None,
        "file_age_days": None, "detail": "Failed to authenticate"})
    bad = CliRunner().invoke(app, ["claude-auth-check"])
    assert bad.exit_code == 1 and "认证失败" in bad.output and "setup-token" in bad.output

    monkeypatch.setattr(cm, "auth_check", lambda **kw: {
        "ok": True, "returncode": 0, "auth_failure": False, "source": "token_file",
        "file": "/x/claude-oauth-token", "file_exists": True, "file_mode": "600",
        "file_age_days": 340, "detail": ""})
    good = CliRunner().invoke(app, ["claude-auth-check"])
    assert good.exit_code == 0 and "ok" in good.output and "满一年" in good.output


def test_claude_bin_falls_back_to_the_user_install_when_path_lacks_it(tmp_path, monkeypatch):
    """launchd 的 PATH 不一定含 ~/.local/bin（rsi.loop 的 plist 没设，launchctl submit 也没有）：
    10-06 12:37 复验时 `claude` 直接 FileNotFoundError。"""
    from nutmeg.decision.claude_models import claude_bin

    home = tmp_path / "home"
    exe = home / ".local" / "bin" / "claude"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    exe.chmod(0o755)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    assert claude_bin() == str(exe)


def test_every_scheduled_claude_call_uses_the_resolved_binary(token_file, tmp_path, monkeypatch):
    import subprocess

    import nutmeg.decision.claude_models as cm
    from nutmeg.decision import brief_writer, research_runner, rubric_reader

    exe = tmp_path / "home" / ".local" / "bin" / "claude"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    exe.chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    seen = []
    monkeypatch.setattr(subprocess, "run", lambda argv, **kw: (
        seen.append(argv[0]) or subprocess.CompletedProcess(argv, 0, stdout="{}", stderr="")))
    research_runner._claude_cli("sys", "brief")
    rubric_reader._claude_cli("sys", "in")
    brief_writer._claude_cli("sys", "in")
    cm.auth_check()
    assert seen == [str(exe)] * 4


def test_research_first_attempt_gets_the_turn_budget_that_actually_finishes(monkeypatch):
    """10-06 起 18/18 场第一次都撞 12 轮上限、24 轮重试才成：白烧一次尝试，40 次/日预算
    实际只够 20 场。首轮给 24 轮，带标记的重试再放宽到 36。"""
    import subprocess

    from nutmeg.decision import research_runner

    seen = []
    monkeypatch.setattr(subprocess, "run", lambda argv, **kw: (
        seen.append(argv[argv.index("--max-turns") + 1])
        or subprocess.CompletedProcess(argv, 0, stdout="{}", stderr="")))
    research_runner._claude_cli("sys", "brief")
    research_runner._claude_cli("sys", "brief " + research_runner.RETRY_MARKER)
    assert seen == ["24", "36"]


def test_claude_runs_in_one_fixed_neutral_directory(token_file, monkeypatch, tmp_path):
    """2026-10-26：cwd 进了 CLI 的缓存前缀，每次新建临时目录＝每场重建 ~1.85 万 token 系统提示
    缓存（$0.15 → 固定目录第二次 $0.0075）。目录固定、为空、存在。"""
    import subprocess

    import nutmeg.decision.claude_models as cm

    monkeypatch.setattr(cm.tempfile, "gettempdir", lambda: str(tmp_path))
    seen = []

    def fake_run(argv, **kw):
        seen.append(kw["cwd"])
        return subprocess.CompletedProcess(argv, 0, stdout="ok", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    cm.run_claude("sys", "in", model=None)
    cm.run_claude("sys", "in", model=None)
    assert seen[0] == seen[1] == str(tmp_path / "nutmeg-claude-neutral")
    assert list((tmp_path / "nutmeg-claude-neutral").iterdir()) == []


def test_json_output_parser_keeps_num_turns_as_the_search_count_proxy():
    """2026-10-27 P1：json 输出没有工具调用明细，num_turns 是「搜了几次」的最近代理。"""
    import json

    from nutmeg.decision.claude_models import parse_claude_json_output

    text, meta = parse_claude_json_output(json.dumps(
        {"result": "{}", "num_turns": 17, "duration_ms": 1500, "total_cost_usd": 0.02,
         "usage": {"input_tokens": 1}, "modelUsage": {"claude-opus-5-5": {}}}))
    assert text == "{}" and meta["num_turns"] == 17 and meta["model"] == "claude-opus-5-5"
    assert parse_claude_json_output("not json")[1] == {}


def test_json_output_parser_reads_web_search_count_from_model_usage():
    """2026-11-16：usage.server_tool_use 实测搜过也是 0，modelUsage 的 webSearchRequests 才可靠。"""
    import json

    from nutmeg.decision.claude_models import parse_claude_json_output

    doc = {"result": "{}", "usage": {"server_tool_use": {"web_search_requests": 0}},
           "modelUsage": {"claude-opus-5-5": {"webSearchRequests": 6},
                          "claude-haiku-5-5": {"webSearchRequests": 1}}}
    assert parse_claude_json_output(json.dumps(doc))[1]["web_searches"] == 7
    doc["modelUsage"] = {"claude-opus-5-5": {"webSearchRequests": 0}}
    assert parse_claude_json_output(json.dumps(doc))[1]["web_searches"] == 0
    doc["modelUsage"] = {"claude-opus-5-5": {}}                      # 旧版输出没有这个键 → 不猜
    assert parse_claude_json_output(json.dumps(doc))[1]["web_searches"] is None



# —— S5 前置（2026-11-17）：失败带回 stderr 尾部；额度用尽＝环境停摆 ————————————————
def _fake_run(monkeypatch, *, code, stdout="", stderr=""):
    import subprocess

    seen = {}

    def fake(argv, **kw):
        seen["argv"], seen["kw"] = argv, kw
        return subprocess.CompletedProcess(argv, code, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(subprocess, "run", fake)
    return seen


LIMIT_TEXT = ("You've reached your Fable limit · resets 3am (Asia/Shanghai). "
              "Run /usage to manage usage credits to continue.")


def test_failed_call_carries_the_stderr_tail_so_auth_markers_are_seen(token_file, monkeypatch):
    import nutmeg.decision.claude_models as cm

    _fake_run(monkeypatch, code=1, stdout="", stderr="boom\nFailed to authenticate. API Error: 401")
    code, text = cm.run_claude("sys", "in", model=None)
    assert code == 1 and cm.is_auth_failure(text) and "[stderr]" in text
    code, text, meta = cm.run_claude_json("sys", "in", model=None)
    assert code == 1 and cm.is_auth_failure(text) and meta == {}


def test_successful_call_ignores_stderr_noise(token_file, monkeypatch):
    import nutmeg.decision.claude_models as cm

    _fake_run(monkeypatch, code=0, stdout="hello", stderr="warning: something")
    assert cm.run_claude("sys", "in", model=None) == (0, "hello")


def test_limit_messages_are_outages_but_not_auth():
    from nutmeg.decision.claude_models import is_auth_failure, is_limit_failure, is_outage

    assert is_limit_failure(LIMIT_TEXT) and not is_auth_failure(LIMIT_TEXT)
    assert is_outage(LIMIT_TEXT) and is_outage("Please run /login")
    assert not is_outage("claude 退出码 1")


def test_account_level_wordings_are_recognised_with_either_apostrophe():
    """2026-12-24 复查：CLI 还有几种账号级报错认不出，整批比赛被记成永久拒绝（12-14 五场）。"""
    from nutmeg.decision.claude_models import is_auth_failure, is_limit_failure

    for text in ("You've hit your limit · resets 5pm", "You’ve hit your limit · resets 5pm",
                 "You've hit your session limit", "You've hit your weekly limit",
                 "You’ve hit your Opus 5.6 limit", "You've hit your org's monthly usage limit",
                 "You're out of extra usage", "You’re out of extra usage · resets 3am",
                 "You’ve reached your Fable limit"):
        assert is_limit_failure(text) and not is_auth_failure(text), text
    disabled = ("Your organization has disabled Claude subscription access for Claude Code · "
                "Use an Anthropic API key instead")
    assert is_auth_failure(disabled) and not is_limit_failure(disabled)
    for text in ("claude 退出码 1", "they hit your nerves; the squad has no limit",
                 "API Error: Request blocked (HTTP 403)"):
        assert not is_limit_failure(text) and not is_auth_failure(text), text


# —— 闭合调用（S5，2026-11-17）：S4 run_claude_checked 的薄包装 ——————————————————
def test_closed_argv_has_no_tools_no_customizations_and_a_budget(token_file, monkeypatch):
    import json

    import nutmeg.decision.claude_models as cm

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    seen = _fake_run(monkeypatch, code=0, stdout=json.dumps({"result": '{"a": 1}'}))
    cm.run_claude_closed("SYS", "in", model="sonnet", schema={"type": "object"},
                         budget_usd=0.6, timeout=10, max_turns="3")
    argv = seen["argv"]
    for flag in ("--safe-mode", "--disable-slash-commands", "--strict-mcp-config",
                 "--no-session-persistence", "--json-schema", "--max-budget-usd"):
        assert flag in argv
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--allowedTools") + 1] == ""          # S4 原语自带：零放行
    assert argv[argv.index("--max-budget-usd") + 1] == "0.60"
    assert argv[argv.index("--max-turns") + 1] == "3"
    assert "--add-dir" not in argv and "--bare" not in argv
    assert argv[argv.index("--model") + 1] == "sonnet"
    assert seen["kw"]["cwd"] == cm.neutral_cwd()


def test_env_scrubs_session_vars_keeps_token(token_file, monkeypatch):
    from nutmeg.decision.claude_models import TOKEN_ENV, claude_env

    token_file.write_text("tok", encoding="utf-8")
    token_file.chmod(0o600)
    for key in ("CLAUDE_EFFORT", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID",
                "CLAUDE_CODE_MESSAGING_PORT"):
        monkeypatch.setenv(key, "x")
    env = claude_env(scrub_session=True)
    assert env[TOKEN_ENV] == "tok"
    assert not {"CLAUDE_EFFORT", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID",
                "CLAUDE_CODE_MESSAGING_PORT"} & set(env)
    assert "CLAUDE_EFFORT" in claude_env()                 # 默认不清：其它调用点行为不变


def test_closed_call_runs_with_the_scrubbed_env(token_file, monkeypatch):
    import json

    import nutmeg.decision.claude_models as cm

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CLAUDE_EFFORT", "max")
    seen = _fake_run(monkeypatch, code=0, stdout=json.dumps({"result": '{"a": 1}'}))
    cm.run_claude_closed("S", "in", model=None, schema={}, budget_usd=1.0, timeout=10)
    assert "CLAUDE_EFFORT" not in seen["kw"]["env"]


def test_closed_call_parses_result_or_structured_output_and_classifies(token_file, monkeypatch):
    import json

    import nutmeg.decision.claude_models as cm

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    schema = {"type": "object", "required": ["a"]}
    ok = json.dumps({"result": "", "structured_output": {"a": 1}, "total_cost_usd": 0.2,
                     "modelUsage": {"m": {}}, "duration_ms": 1000})
    _fake_run(monkeypatch, code=0, stdout=ok)
    res = cm.run_claude_closed("S", "in", model=None, schema=schema, budget_usd=1.0, timeout=10)
    assert res.failure is None and json.loads(res.text) == {"a": 1}
    assert res.meta["cost_usd"] == 0.2
    _fake_run(monkeypatch, code=0, stdout=json.dumps({"result": "not json"}))
    assert cm.run_claude_closed("S", "in", model=None, schema=schema, budget_usd=1.0,
                                timeout=10).failure == "schema"
    _fake_run(monkeypatch, code=0, stdout=json.dumps({"result": '{"b": 1}'}))
    assert cm.run_claude_closed("S", "in", model=None, schema=schema, budget_usd=1.0,
                                timeout=10).failure == "schema"
    _fake_run(monkeypatch, code=1, stderr=LIMIT_TEXT)
    assert cm.run_claude_closed("S", "in", model=None, schema=schema, budget_usd=1.0,
                                timeout=10).failure == "limit"
    _fake_run(monkeypatch, code=1, stderr="Please run /login")
    assert cm.run_claude_closed("S", "in", model=None, schema=schema, budget_usd=1.0,
                                timeout=10).failure == "auth"


def test_closed_meta_kept_without_result_and_max_turns_classified(token_file, monkeypatch):
    import json

    import nutmeg.decision.claude_models as cm

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    _fake_run(monkeypatch, code=1, stdout=json.dumps({"subtype": "error_max_turns",
                                                       "total_cost_usd": 0.31, "num_turns": 3}))
    res = cm.run_claude_closed("S", "in", model=None, schema={"type": "object"}, budget_usd=1.0,
                               timeout=10)
    assert res.failure == "max_turns" and res.meta["cost_usd"] == 0.31


def test_closed_timeout_text_has_no_argv(token_file, monkeypatch):
    import subprocess

    import nutmeg.decision.claude_models as cm

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def boom(argv, **kw):
        raise subprocess.TimeoutExpired(argv, kw["timeout"])

    monkeypatch.setattr(subprocess, "run", boom)
    res = cm.run_claude_closed("SECRET-SYSTEM-PROMPT", "in", model=None, schema={},
                               budget_usd=1.0, timeout=7)
    assert res.failure == "timeout" and "SECRET" not in res.text + res.detail
    assert res.meta["duration_s"] == 7.0


# —— S5 开关（2026-11-17）：一律默认关闭；测试与 .env 隔离 ———————————————————————
def test_s5_switches_default_off(monkeypatch):
    monkeypatch.delenv("NUTMEG_AGENT_PACKET_DRAFTER", raising=False)
    monkeypatch.delenv("NUTMEG_AGENT_NOMINATE", raising=False)
    s = AppSettings(_env_file=None)
    assert s.agent_packet_drafter == "off" and s.agent_nominate is False
    assert s.model_packet == "" and s.packet_draft_max_runs == 2
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "LIVE ")
    assert AppSettings(_env_file=None).agent_packet_drafter == "live"
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "on")
    with pytest.raises(ValueError):
        AppSettings(_env_file=None)


def test_s5_switches_are_pinned_off_even_if_dotenv_turns_them_on(tmp_path):
    env = tmp_path / ".env"
    env.write_text("NUTMEG_AGENT_PACKET_DRAFTER=live\nNUTMEG_AGENT_NOMINATE=true\n", "utf-8")
    s = AppSettings(_env_file=env)
    # 环境变量（conftest 钉的默认值）胜出
    assert s.agent_packet_drafter == "off" and s.agent_nominate is False


# ---------- 模型分工（2026-12-03 Jun：核验换最新 Opus；能发挥判断力的环节尽量用 Fable）----------

def test_with_limit_fallback_retries_only_on_usage_limit():
    from nutmeg.decision.claude_models import with_limit_fallback

    calls = []

    def run(replies):
        def inner(model):
            calls.append(model)
            return replies[model]
        return inner

    out = with_limit_fallback(run({"a": (1, "You've reached your Fable limit"), "b": (0, "ok")}),
                              "a", "b")
    assert out == (0, "ok") and calls == ["a", "b"]
    calls.clear()
    out = with_limit_fallback(run({"a": (1, "Failed to authenticate"), "b": (0, "ok")}), "a", "b")
    assert out[0] == 1 and calls == ["a"]            # 登录失效不是换模型能解决的
    calls.clear()
    assert with_limit_fallback(run({"a": (1, "usage limit")}), "a", "")[0] == 1 and calls == ["a"]
    calls.clear()
    assert with_limit_fallback(run({"a": (1, "usage limit")}), "a", "a")[0] == 1 and calls == ["a"]


def test_judgment_and_factcheck_models_default_to_the_logic_model(monkeypatch):
    from nutmeg.config import settings as st
    from nutmeg.decision import claude_models as cm

    monkeypatch.setenv("NUTMEG_MODEL_LOGIC", "sonnet")
    for key in ("JUDGMENT", "JUDGMENT_FALLBACK", "FACTCHECK"):
        monkeypatch.setenv(f"NUTMEG_MODEL_{key}", "")
    st.get_settings.cache_clear()
    assert (cm.judgment_model(), cm.judgment_fallback_model(), cm.factcheck_model()) == (
        "sonnet", "", "sonnet")
    monkeypatch.setenv("NUTMEG_MODEL_JUDGMENT", "fable-x")
    monkeypatch.setenv("NUTMEG_MODEL_JUDGMENT_FALLBACK", "opus")
    monkeypatch.setenv("NUTMEG_MODEL_FACTCHECK", "opus")
    st.get_settings.cache_clear()
    assert (cm.judgment_model(), cm.judgment_fallback_model(), cm.factcheck_model()) == (
        "fable-x", "opus", "opus")


def test_judgment_stages_and_factcheck_call_their_own_models(monkeypatch):
    """追问、解读句、应答员走判断档（带额度回退）；事实核验走核验档；入库转录仍走逻辑层。"""
    from nutmeg.decision import asks, brief_writer, fact_check, research_supplement
    from nutmeg.decision import claude_models as cm

    seen = []
    monkeypatch.setattr(cm, "judgment_model", lambda: "fable-x")
    monkeypatch.setattr(cm, "judgment_fallback_model", lambda: "opus")
    monkeypatch.setattr(cm, "factcheck_model", lambda: "opus-fc")

    def fake_text(prompt, stdin, *, model, **kw):
        seen.append(model)
        return (1, "You've reached your Fable limit") if model == "fable-x" else (0, "{}")

    def fake_json(prompt, stdin, *, model, **kw):
        seen.append(model)
        return (1, "usage limit", {}) if model == "fable-x" else (0, "{}", {})

    monkeypatch.setattr(cm, "run_claude", fake_text)
    monkeypatch.setattr(cm, "run_claude_json", fake_json)
    assert research_supplement._claude_cli("sys", "in")[0] == 0
    assert brief_writer._claude_cli("sys", "in")[0] == 0
    assert asks._default_runner("sys", "in", data_dir=asks.REPO)[0] == 0
    assert seen == ["fable-x", "opus"] * 3
    seen.clear()
    fact_check._claude_cli("sys", "in")
    assert seen == ["opus-fc"]


def test_json_output_parser_takes_the_main_model_not_the_first_key():
    """2026-12-19：26187 场 9 研究 $4.72、2.08 万输出 token 却记成 Haiku——modelUsage 第一个键
    是 CLI 顺带调的辅助小模型。主模型＝费用最大，费用相同比输出 token，都没有按出现顺序。"""
    import json

    from nutmeg.decision.claude_models import parse_claude_json_output

    doc = {"result": "{}", "modelUsage": {
        "claude-haiku-5-5": {"outputTokens": 900, "costUSD": 0.0123, "webSearchRequests": 0},
        "claude-fable-5-2": {"outputTokens": 20790, "costUSD": 4.7094, "webSearchRequests": 7}}}
    meta = parse_claude_json_output(json.dumps(doc))[1]
    assert meta["model"] == "claude-fable-5-2" and meta["web_searches"] == 7
    doc["modelUsage"] = {"claude-haiku-5-5": {"outputTokens": 50},  # 无费用 → 比输出
                         "claude-opus-5-5": {"outputTokens": 9000}}
    assert parse_claude_json_output(json.dumps(doc))[1]["model"] == "claude-opus-5-5"
    doc["modelUsage"] = {"claude-opus-5-5": {}, "claude-haiku-5-5": {}}     # 什么都没有 → 第一个
    assert parse_claude_json_output(json.dumps(doc))[1]["model"] == "claude-opus-5-5"
    doc["modelUsage"] = {}
    assert parse_claude_json_output(json.dumps(doc))[1]["model"] is None
