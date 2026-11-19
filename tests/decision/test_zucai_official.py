# tests/decision/test_zucai_official.py
import json

import pytest

from nutmeg.decision.zucai_official import (
    fetch_history,
    fetch_official,
    format_draw,
    parse_draw,
    record_official_result,
    settle_results,
)

# 26102 官方真实数据(2026-08-10 开奖,已用 API 实测核对)作 fixture
_ITEM = {
    "lotteryDrawNum": "26102",
    "lotteryDrawTime": "2026-08-10",
    "lotteryDrawResult": "3 0 3 3 1 3 1 3 0 0 1 3 1 0",
    "prizeLevelListRj": [{"prizeLevel": "任选9场", "stakeCount": "408", "stakeAmount": "21,018"}],
    "prizeLevelList": [
        {"prizeLevel": "一等奖", "stakeCount": "2", "stakeAmount": "4,567,569"},
        {"prizeLevel": "二等奖", "stakeCount": "61", "stakeAmount": "48,401"},
    ],
    "totalSaleAmountRj": "13,399,134",
}


def test_parse_draw_official_string_is_the_authority():
    d = parse_draw(_ITEM)
    assert d.results["1"] == "3" and d.results["14"] == "0" and len(d.results) == 14
    assert d.renjiu == {"stake_count": 408, "stake_amount": 21018.0}
    assert d.sfc_first["stake_amount"] == 4567569.0
    assert d.sale_amount_rj == 13399134.0


def test_fetch_history_uses_official_game_90_payload():
    seen = {}

    def fetcher(url):
        seen["url"] = url
        return {"value": {"list": [_ITEM]}}

    payload = fetch_history(fetcher=fetcher, page_size=37)

    assert "gameNo=90" in seen["url"] and "pageSize=37" in seen["url"]
    assert payload["value"]["list"][0]["lotteryDrawNum"] == "26102"


def test_parse_rejects_malformed_result_string():
    """赛果串不是 14 个合法码必须抛错——宁死不猜,静默降级是最贵的坏。"""
    bad = dict(_ITEM, lotteryDrawResult="3 0 3")
    with pytest.raises(ValueError):
        parse_draw(bad)
    bad2 = dict(_ITEM, lotteryDrawResult="3 0 3 3 1 3 1 3 0 0 1 3 1 X")
    with pytest.raises(ValueError):
        parse_draw(bad2)


def test_aet_guard_source_never_touches_goals():
    """D3 守卫:本模块不得引用 API-Football 的 goals 字段(含加时)。

    2026-08-11 博德实测:90' 2-2 / goals 3-2 —— 用 goals 结算会把平局记成主胜。
    官方 lotteryDrawResult 是 90 分钟口径,是唯一权威。
    """
    import inspect

    import nutmeg.decision.zucai_official as mod
    src = inspect.getsource(mod)
    assert "api-sports" not in src.lower()
    assert '"goals"' not in src and "['goals']" not in src


def test_fetch_returns_none_when_not_drawn():
    payload = {"value": {"list": [_ITEM]}}
    assert fetch_official("26103", fetcher=lambda _u: payload) is None
    got = fetch_official("26102", fetcher=lambda _u: payload)
    assert got and got.issue == "26102"


def test_record_official_result_upserts_the_draw_string(tmp_path):
    (tmp_path / "official-results.json").write_text(
        json.dumps({"26101": "3 3 3 3 3 3 3 3 3 3 3 3 3 3"}), "utf-8")
    d = parse_draw(_ITEM)

    record_official_result(d, tmp_path)
    record_official_result(d, tmp_path)

    doc = json.loads((tmp_path / "official-results.json").read_text("utf-8"))
    assert doc == {"26101": "3 3 3 3 3 3 3 3 3 3 3 3 3 3",
                   "26102": "3 0 3 3 1 3 1 3 0 0 1 3 1 0"}


def test_record_official_result_creates_the_file(tmp_path):
    record_official_result(parse_draw(_ITEM), tmp_path)
    doc = json.loads((tmp_path / "official-results.json").read_text("utf-8"))
    assert doc["26102"].split()[4] == "1"


# 作废场（延期 / 腰斩）：官方串里写 `*`。142 期官方历史里 5 期有（2026-11-19 只读生产缓存取出）
VOID_DRAWS = {
    "26072": "3 1 3 3 0 3 3 0 3 1 1 1 3 *",
    "26077": "1 0 1 3 0 3 0 0 0 0 0 3 * 3",
    "26092": "0 0 1 0 0 0 3 3 3 3 1 * 3 0",
    "26106": "1 3 1 3 * 1 3 3 0 * 0 0 3 3",
    "26127": "3 3 0 0 3 3 1 3 3 0 3 0 3 *",
}


@pytest.mark.parametrize("issue", sorted(VOID_DRAWS))
def test_parse_draw_accepts_void_matches_and_keeps_the_star(issue, tmp_path):
    """带作废场的期此前 `parse_draw` 直接抛错，整期结不了账。"""
    text = VOID_DRAWS[issue]
    draw = parse_draw(dict(_ITEM, lotteryDrawNum=issue, lotteryDrawResult=text))
    assert " ".join(draw.results[str(i)] for i in range(1, 15)) == text
    record_official_result(draw, tmp_path)
    assert json.loads((tmp_path / "official-results.json").read_text("utf-8")) == {issue: text}
    assert text in format_draw(draw)


def test_settle_results_maps_the_star_to_the_void_result():
    """结算入口的唯一换算：`*` → `{"void": True}`（`betslip._leg_result` 认的那个），不猜赛果。"""
    results = settle_results(VOID_DRAWS["26106"])
    assert results["5"] == results["10"] == {"void": True}
    assert results["1"] == {"outcome_90": "1", "goals_h": None, "goals_a": None}
    assert len(results) == 14 and sum("void" in r for r in results.values()) == 2


def test_parse_still_rejects_codes_that_are_neither_a_result_nor_void():
    with pytest.raises(ValueError):
        parse_draw(dict(_ITEM, lotteryDrawResult="3 0 3 3 1 3 1 3 0 0 1 3 1 -"))
