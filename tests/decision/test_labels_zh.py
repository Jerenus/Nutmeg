"""枚举 → 中文标签收成一处（第 ③ 块 ③-0）：旧名字照常可用，显示一个字不变。"""
from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from nutmeg.decision import labels_zh

BJ = ZoneInfo("Asia/Shanghai")
DAY = "2026-09-27"


def test_old_names_still_point_at_the_same_tables():
    from nutmeg.agent import cards
    from nutmeg.decision import betslip, faces, workbench_export

    assert faces.SHORT_ZH is labels_zh.SHORT_ZH
    assert betslip.ZUCAI_CHANNEL_ZH is labels_zh.ZUCAI_CHANNEL_ZH
    assert betslip.CHANNEL_ZH is labels_zh.CHANNEL_ZH
    assert workbench_export._VERDICT_ZH is labels_zh.WORKBENCH_VERDICT
    assert cards._EARLY_ZH is labels_zh.EARLY_STOP


def test_label_wording_is_what_every_surface_showed_before_the_move():
    assert labels_zh.SHORT_ZH == {"home": "主", "draw": "平", "away": "客"}
    assert labels_zh.ZUCAI_CHANNEL_ZH == {"renjiu": "任九", "shengfucai": "胜负彩"}
    assert list(labels_zh.CHANNEL_ZH.items()) == [
        ("jczq", "竞彩"), ("renjiu", "任九"), ("shengfucai", "胜负彩"), ("jinqiucai", "进球彩"),
        ("banquanchang", "半全场")]
    assert labels_zh.WORKBENCH_VERDICT == {"rejected": "已否决", "chosen": "已选",
                                           "considered": "考虑过"}
    assert labels_zh.EARLY_STOP == {"efficacy": "提前成立", "futility": "提前止损"}
    assert labels_zh.STRENGTH_VERDICT == {
        "home_clear": "主队明显强", "home_edge": "主队略强", "even": "均势",
        "away_edge": "客队略强", "away_clear": "客队明显强"}
    assert labels_zh.UNDERDOG_PATH_PAGE == {"none": "不成立", "weak": "弱", "real": "成立",
                                            "strong": "强"}


def test_channel_labels_cover_exactly_the_registered_channels():
    """标签表里的进球彩键是字面量（标签表不反过来依赖 betslip）——和渠道常量对不上就在这里红。"""
    from nutmeg.decision import betslip

    assert set(labels_zh.CHANNEL_ZH) == set(betslip.CHANNELS)
    assert labels_zh.CHANNEL_ZH[betslip.JQC_CHANNEL] == "进球彩"
    assert labels_zh.CHANNEL_ZH[betslip.BQC_CHANNEL] == "半全场"
    assert set(labels_zh.ZUCAI_CHANNEL_ZH) == set(betslip.ZUCAI_CHANNELS)


def _verdict_html(tmp_path, strength_balance: dict) -> str:
    from nutmeg.decision.verdict_page import write_verdict

    day_dir = tmp_path / "jczq" / "daily" / DAY
    day_dir.mkdir(parents=True)
    prior = {"home": 0.454, "draw": 0.23, "away": 0.316}

    def write(name, doc):
        (day_dir / name).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    write("jczq-legs-base.json", {"legs": {"周日003": {
        "match_id": "m3", "name": "格拉夫-登博思", "kickoff_bj": f"{DAY}T20:30:00+08:00",
        "fair": prior}}})
    write("reads.json", [{"match_id": "m3", "prior": prior, "belief": prior,
                          "judgment_tier": "deep_research",
                          "note": "[周日003|格拉夫-登博思|deep_research] x"}])
    write("research-周日003.json", {
        "name": "格拉夫-登博思", "confidence": 2, "summary": "主队垫底",
        "stance": {"face": "3", "structure": "single"}, "strength_balance": strength_balance})
    path = write_verdict(day=DAY, data_dir=tmp_path,
                         now=datetime(2026, 9, 27, 12, 30, tzinfo=BJ))
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize(("verdict", "label"), [
    ("home_clear", "主队明显强"), ("home_edge", "主队略强"), ("even", "均势"),
    ("away_edge", "客队略强"), ("away_clear", "客队明显强"),
    ("not_in_table", "not_in_table"),                                # 表里没有的值原样显示
])
def test_verdict_page_shows_the_strength_balance_label(tmp_path, verdict, label):
    html = _verdict_html(tmp_path, {"verdict": verdict})
    assert f'<span class="tag pine">{label}</span>' in html


@pytest.mark.parametrize(("strength", "label"), [
    ("none", "不成立"), ("weak", "弱"), ("real", "成立"), ("strong", "强"),
    ("not_in_table", "not_in_table"),
])
def test_verdict_page_shows_the_underdog_path_label(tmp_path, strength, label):
    html = _verdict_html(tmp_path, {"verdict": "even", "underdog_path": {"strength": strength}})
    assert f'<span class="tag">弱方路径 {label}</span>' in html


def test_verdict_template_no_longer_keeps_its_own_label_tables():
    from nutmeg.decision.verdict_page import TEMPLATE_DIR

    source = (TEMPLATE_DIR / "verdict.html").read_text(encoding="utf-8")
    assert "set VERDICT" not in source and "set PATH" not in source
    assert "主队明显强" not in source and "不成立" not in source
