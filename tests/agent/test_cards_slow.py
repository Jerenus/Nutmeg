"""运维卡加一步「慢路径」：关闭 / 开启 n/20 / 降级中：原因；同时显示今日研究成本；读卡不写盘。"""
import json
from datetime import datetime

from nutmeg.agent import budget, cards
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import CallResult

NOW = datetime(2026, 11, 30, 9, 0, tzinfo=BJ)


def _step(root):
    card = cards.ops_card(root, now=NOW)
    return next(s for s in card.steps if s[0] == "慢路径"), card


def _on(root):
    (root / "agent").mkdir(parents=True, exist_ok=True)
    (root / "agent" / "slow.json").write_text(json.dumps({"mode": "on", "classes": ["human"]}),
                                              encoding="utf-8")


def test_off_by_default(tmp_path):
    step, card = _step(tmp_path)
    assert step == ("慢路径", True, "关闭") and card.stage == "正常"
    assert not (tmp_path / "agent").exists()                          # 读卡不建目录


def test_on_shows_usage_and_research_cost(tmp_path):
    _on(tmp_path)
    day = tmp_path / "jczq" / "daily" / "2026-11-30"
    day.mkdir(parents=True)
    (day / "research-run-2026-11-30.json").write_text(json.dumps(
        {"matches": [{"cost_usd": 0.8, "model": "claude-opus-5-5"}]}), encoding="utf-8")
    budget.reserve(tmp_path, seqs=[1], now=NOW)
    step, _ = _step(tmp_path)
    assert step[1] and step[2].startswith("开启 1/20 次") and "今日研究 $0.80" in step[2]


def test_degraded_is_visible_and_reading_writes_nothing(tmp_path):
    _on(tmp_path)
    cid = budget.reserve(tmp_path, seqs=[1], now=NOW)
    budget.settle(tmp_path, cid, CallResult(1, "", {}, "auth"), now=NOW)
    files = [tmp_path / "agent" / n for n in ("budget.json", "slow.json", "events.db")]
    before = [p.stat().st_mtime_ns for p in files]
    step, card = _step(tmp_path)
    assert not step[1] and step[2].startswith("降级中：登录失效") and card.stage == "慢路径降级"
    assert [p.stat().st_mtime_ns for p in files] == before
