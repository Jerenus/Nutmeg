"""路由与看门狗的推送只对生产数据根发（2026-11-19）：对沙盒副本跑不许碰真 Telegram。"""
import pytest

from nutmeg.agent import outbound, router, rules, watchdog

ACTION = rules.Action("retro_ready", "zucai:26999", "retro:zucai:26999", text="写复盘")
FINDING = watchdog.Finding("job_stuck", "ops", "job_stuck:1", "作业卡住", push=True)


@pytest.fixture
def no_telegram(monkeypatch):
    import nutmeg.notifications.notify as notify_module

    calls = []
    monkeypatch.setattr(notify_module, "notify", lambda *a, **k: calls.append((a, k))
                        or notify_module.NotifyResult("sent"))
    return calls


def test_a_sandbox_copy_never_reaches_notify(tmp_path, monkeypatch, no_telegram):
    monkeypatch.setenv("NUTMEG_PRODUCTION_DATA_DIR", str(tmp_path / "production"))
    sandbox = tmp_path / "sandbox"
    assert router.push(ACTION, sandbox) == "sandbox"
    assert watchdog.push(FINDING, sandbox) == "sandbox"
    assert no_telegram == [] and not (sandbox / "notifications").exists()
    assert "sandbox" in router.PUSHED                      # 不进待推表、不算失败


def test_the_production_root_pushes(tmp_path, monkeypatch, no_telegram):
    monkeypatch.setenv("NUTMEG_PRODUCTION_DATA_DIR", str(tmp_path))
    assert router.push(ACTION, tmp_path) == "sent"
    assert watchdog.push(FINDING, tmp_path) == "sent"
    kinds = [args[0] for args, _ in no_telegram]
    assert kinds == ["agent.retro_ready", "watchdog.job_stuck"]
    assert all(k == {"ledger": tmp_path / "notifications" / "ledger.jsonl"}
               for _, k in no_telegram)


def test_a_relative_data_dir_is_resolved_before_comparing(tmp_path, monkeypatch):
    monkeypatch.setenv("NUTMEG_PRODUCTION_DATA_DIR", str(tmp_path / ".nutmeg-data"))
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".nutmeg-data").mkdir()
    assert outbound.is_production(".nutmeg-data")


def test_a_worktree_whose_data_dir_is_a_link_to_a_sandbox_is_not_production(tmp_path,
                                                                           monkeypatch):
    """verify 配方在工作区里 `ln -s $SB .nutmeg-data`：默认生产根解析后就是沙盒，不能当生产。"""
    sandbox = tmp_path / "sb"
    sandbox.mkdir()
    link = tmp_path / "repo" / ".nutmeg-data"
    link.parent.mkdir()
    link.symlink_to(sandbox)
    monkeypatch.delenv("NUTMEG_PRODUCTION_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)                            # 不读仓库里的 .env
    monkeypatch.setattr(outbound, "REPO_DATA", link)
    monkeypatch.setattr(outbound, "_production_root", lambda: (sandbox.resolve(), False))
    assert not outbound.is_production(sandbox)
    assert not outbound.is_production(link)
    monkeypatch.setattr(outbound, "_production_root", lambda: (sandbox.resolve(), True))
    assert outbound.is_production(sandbox)                 # 明写了生产根就按写的算
