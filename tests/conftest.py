from __future__ import annotations

import os
from pathlib import Path

import pytest

# S5（2026-11-17）：开关与成本参数一律钉成默认值。环境变量优先于 .env——Jun 本机开了 shadow，
# 测试结果也不变；放在任何 nutmeg import 之前，import 时读设置的模块读到的也是默认值。
S5_DEFAULTS = {"NUTMEG_AGENT_PACKET_DRAFTER": "off", "NUTMEG_AGENT_NOMINATE": "false",
               "NUTMEG_MODEL_PACKET": "", "NUTMEG_PACKET_DRAFT_EFFORT": "",
               "NUTMEG_PACKET_DRAFT_ROW_USD": "0.60", "NUTMEG_PACKET_DRAFT_COMPOSE_USD": "1.50",
               "NUTMEG_PACKET_DRAFT_MAX_RUNS": "2"}
# 深研语言（2026-11-25 第 ② 块）同样钉成默认值：Jun 本机切到 en 之后测试结果也不变。
S5_DEFAULTS["NUTMEG_RESEARCH_LANG"] = "zh"
# 系统一盲看第一印象（F30，2026-12-22）生产默认开：测试里钉成关，刷新链路永远不真调模型
S5_DEFAULTS["NUTMEG_FIRST_IMPRESSION"] = "false"
os.environ.update(S5_DEFAULTS)

from nutmeg.config.settings import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_runtime(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv('NUTMEG_DATA_DIR', str(tmp_path / '.nutmeg-data'))
    monkeypatch.delenv('NUTMEG_API_FOOTBALL_KEY', raising=False)
    # 主仓 .env 里有真 bot token；环境变量优先于 .env，置空＝测试里 notify() 永远是未配置。
    monkeypatch.setenv('NUTMEG_TELEGRAM_BOT_TOKEN', '')
    monkeypatch.setenv('NUTMEG_TELEGRAM_ALLOWED_CHAT_IDS', '')
    for key, value in S5_DEFAULTS.items():
        monkeypatch.setenv(key, value)
    # 保险丝：任何测试走到起草员的默认模型调用就当场失败（测试一律注入 call=）
    from nutmeg.agent.workers import packet_drafter as _drafter

    def _no_real_model(*args, **kwargs):
        raise AssertionError("测试不许真调模型：pd.run 必须注入 call=")

    monkeypatch.setattr(_drafter, "_default_call", _no_real_model)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
