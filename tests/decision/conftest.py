"""Decision 测试套件环境隔离：每个测试前后清 settings 缓存，免得 env 改动串到下一个测试。"""

import pytest

import nutmeg.config.settings as settings_module


@pytest.fixture(autouse=True)
def _fresh_settings():
    settings_module.get_settings.cache_clear()
    yield
    settings_module.get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _old_packet_layout(monkeypatch):
    """分析包 26190 及以前的版式：各测试的期号（26999 等）写在七步版式之前，断言的是老版式的块序。
    七步版式在 `test_packet_steps.py` 里另测（用 `steps=True` 或把 `FROM` 改回来）。"""
    monkeypatch.setattr("nutmeg.decision.packet_steps.FROM", 10**9)
