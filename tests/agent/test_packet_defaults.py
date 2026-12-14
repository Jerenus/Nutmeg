"""起草员的确定性部分：档、默认动作、④ 机械判、板型与规则 a——代码只许往下改。"""
import pytest

from nutmeg.agent.workers import packet_defaults as pdf

FAIR_B = {"home": 0.70, "draw": 0.18, "away": 0.12}


def test_edge_line_downgrades_and_never_upgrades():
    assert pdf.computed_tier({"home": 0.66, "draw": 0.2, "away": 0.14}) == ("b", True)
    assert pdf.computed_tier(FAIR_B) == ("B", False)
    assert pdf.computed_tier({"home": 0.40, "draw": 0.3, "away": 0.3})[0] == "D"


def test_row_default_mapping():
    single = pdf.row_default(tier="B", k=5, n=6, fair=FAIR_B, prescription="31",
                             market_read="agree", anchor_fail=False, coin_rule_b=False)
    assert single["default"] == "3" and single["licensed"] is True
    double = pdf.row_default(tier="B", k=4, n=6, fair=FAIR_B, prescription="31",
                             market_read="agree", anchor_fail=False, coin_rule_b=False)
    assert double["default"] == "31" and "标缺 4/6" in double["default_note"]
    assert double["dead"] == "排 0 12"
    over = pdf.row_default(tier="B", k=6, n=6, fair=FAIR_B, prescription="31",
                           market_read="overpriced", anchor_fail=False, coin_rule_b=False)
    assert over["default"] == "31" and not over["licensed"]          # 读高估不反打
    pack = pdf.row_default(tier="B", k=4, n=6, fair=FAIR_B, prescription="310",
                           market_read="agree", anchor_fail=False, coin_rule_b=False)
    assert pack["sfc_default"] == "310" and "研究包 310" in pack["default_note"]
    d = pdf.row_default(tier="D", k=None, n=None, fair={"home": .4, "draw": .3, "away": .3},
                        prescription="310", market_read=None, anchor_fail=False,
                        coin_rule_b=False)
    assert d["default"] == "丢" and d["sfc_default"] == "310"
    coin = pdf.row_default(tier="C", k=3, n=5, fair={"home": .5, "draw": .28, "away": .22},
                           prescription=None, market_read=None, anchor_fail=False,
                           coin_rule_b=True)
    assert coin["default"] == "丢" and "规则 b" in coin["default_note"]


def test_a_tier_four_of_six_is_not_a_license():
    a = pdf.row_default(tier="A", k=5, n=7, fair={"home": .85, "draw": .1, "away": .05},
                        prescription="3", market_read="agree", anchor_fail=False,
                        coin_rule_b=False)
    assert a["licensed"] is False


@pytest.mark.parametrize("kw,want", [
    ({"contradicted": ["队长伤缺"], "rest_days": 7, "lineup_before_close": True,
      "rotation_window": False}, "✗"),
    ({"contradicted": [], "rest_days": 3, "lineup_before_close": False,
      "rotation_window": False}, "?"),
    ({"contradicted": [], "rest_days": 7, "lineup_before_close": False,
      "rotation_window": True}, "?"),
    ({"contradicted": [], "rest_days": 3, "lineup_before_close": True,
      "rotation_window": False}, None),
])
def test_mechanical_q4(kw, want):
    got = pdf.mechanical_q4(**kw)
    assert (got[0] if got else None) == want


def _row(no, tier, default, licensed, fair):
    return {"no": str(no), "tier": tier, "default": default, "licensed": licensed, "fair": fair}


def _board(rows):
    return {r["no"]: {"belief": r["fair"], "market": r["fair"], "faces": "310", "name": "",
                      "confidence": None, "raw": {}} for r in rows}


def test_cold_board_with_one_license_is_flat_and_still_shows_the_dictionary_shape():
    rows = [_row(1, "B", "3", True, FAIR_B)] + [
        _row(i, "C", "31", False, {"home": .5, "draw": .28, "away": .22}) for i in range(2, 15)]
    out = pdf.decide_shapes(_board(rows), rows, budget_yuan=256)
    assert out["default"]["action"] == "空仓" and "许可单 1 条" in out["default"]["reason"]
    assert "未许可" in out["main_shape"]["label"]
    assert len(out["main_shape"]["faces"]) == 9
    assert out["alternatives"][0]["role"] == "替代"


def test_cold_board_with_two_licenses_tickets_2_singles_7_doubles_at_256():
    rows = [_row(1, "B", "3", True, FAIR_B), _row(2, "B", "3", True, FAIR_B)] + [
        _row(i, "C", "31", False, {"home": .5, "draw": .28, "away": .22}) for i in range(3, 15)]
    out = pdf.decide_shapes(_board(rows), rows, budget_yuan=256)
    assert out["default"]["action"] == "出票"
    assert out["main_shape"]["label"] == "2单7双" and out["main_shape"]["price"] == 256
    assert out["main_shape"]["faces"]["1"] == "3"


def test_brake_budget_below_the_shape_price_is_flat():
    rows = [_row(1, "B", "3", True, FAIR_B), _row(2, "B", "3", True, FAIR_B)] + [
        _row(i, "C", "31", False, {"home": .5, "draw": .28, "away": .22}) for i in range(3, 15)]
    out = pdf.decide_shapes(_board(rows), rows, budget_yuan=128)
    assert out["default"]["action"] == "空仓" and "刹车" in out["default"]["reason"]


def test_b_tier_counts_five_conditions_from_2026_11_23():
    """⑥「不与其他票共享」移出计数（Jun 批）：B/b 档 n=5，≥4/5 才许可单，3/5 双并标缺。"""
    assert pdf.N_BY_TIER["B"] == pdf.N_BY_TIER["b"] == 5
    single = pdf.row_default(tier="B", k=4, n=5, fair=FAIR_B, prescription="31",
                             market_read="agree", anchor_fail=False, coin_rule_b=False)
    assert single["default"] == "3" and single["licensed"] is True
    double = pdf.row_default(tier="B", k=3, n=5, fair=FAIR_B, prescription="31",
                             market_read="agree", anchor_fail=False, coin_rule_b=False)
    assert double["default"] == "31" and "标缺 3/5" in double["default_note"]


def test_b_tier_from_26185_singles_when_there_is_no_veto():
    """2026-12-14 Jun：B/b 档没有否决项就可单（条数只展示）；有否决项双，并写明否决哪条。"""
    two = pdf.row_default(tier="b", k=2, n=5, fair=FAIR_B, prescription="31",
                          market_read="agree", anchor_fail=False, coin_rule_b=False, vetoes=[])
    assert two["default"] == "3" and two["licensed"] is True
    vetoed = pdf.row_default(tier="B", k=5, n=5, fair=FAIR_B, prescription="31",
                             market_read="agree", anchor_fail=False, coin_rule_b=False,
                             vetoes=["预警 2 项（崩塌候选、轮换窗口）"])
    assert vetoed["default"] == "31" and not vetoed["licensed"]
    assert "否决：预警 2 项" in vetoed["default_note"] and "标缺" not in vetoed["default_note"]


def test_more_licences_than_the_shape_wants_take_the_highest_market_p_first():
    hi = {"home": 0.78, "draw": 0.14, "away": 0.08}
    mid = {"home": 0.72, "draw": 0.17, "away": 0.11}
    lo = {"home": 0.60, "draw": 0.24, "away": 0.16}
    rows = [_row(1, "b", "3", True, lo), _row(2, "B", "3", True, mid),
            _row(3, "B", "3", True, hi)] + [
        _row(i, "C", "31", False, {"home": .5, "draw": .28, "away": .22}) for i in range(4, 15)]
    out = pdf.decide_shapes(_board(rows), rows, budget_yuan=1000)
    singles = [no for no, f in out["main_shape"]["faces"].items() if len(f) == 1]
    assert out["main_shape"]["label"] == "2单7双" and sorted(singles) == ["2", "3"]
