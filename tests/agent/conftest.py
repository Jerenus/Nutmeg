import pytest


@pytest.fixture(autouse=True)
def _forget_job_processes():
    """`jobs._PROCS` 按作业号记本进程起的进程；每个测试一个新库、作业号都从 1 起，测试之间清掉。"""
    from nutmeg.agent import jobs

    jobs._PROCS.clear()
    yield
    jobs._PROCS.clear()


@pytest.fixture(autouse=True)
def _no_real_model_calls(monkeypatch, tmp_path):
    """S4：tests/agent 里绝不真调 `claude -p`（分诊一律注入假 caller）；也不读真 token 文件
    （`claude_env` 读到权限宽的文件会顺手 chmod，那是测试对仓外文件的写）。"""
    from nutmeg.decision import claude_models

    def refuse(*args, **kwargs):
        raise AssertionError("tests/agent 里不许真调 claude -p：给 triage.run 注入 caller")

    # 否则 run_claude_checked 先拒调，守卫测不到
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    monkeypatch.setenv("NUTMEG_CLAUDE_TOKEN_FILE", str(tmp_path / "no-token"))
    monkeypatch.setattr(claude_models, "_run_claude_proc", refuse)
