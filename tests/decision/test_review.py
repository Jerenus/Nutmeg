import json
from pathlib import Path

from nutmeg.decision.betslip import BetSlip, SlipLeg
from nutmeg.decision.review import (
    expected_return_ratio,
    prize_medians,
    prize_model,
    review,
    zucai_return,
)


def _leg(key, sels, odds, fair):
    return SlipLeg(key=key, name=key, market="had", line=None, selections=tuple(sels),
                   odds=tuple(odds), fair=fair)


FAIR_FAV = {"home": 0.75, "draw": 0.15, "away": 0.10}
FAIR_COIN = {"home": 0.40, "draw": 0.30, "away": 0.30}


def test_expected_return_ratio_jczq_parlay_and_veto_levels() -> None:
    fair_pair = BetSlip(slip_id="a", channel="jczq", placed_at="2026-10-02", combo_sizes=(2,),
                        legs=[_leg("周五001", ["home"], [1.20], FAIR_FAV),
                              _leg("周五002", ["home"], [2.20], FAIR_COIN)])
    ratio = expected_return_ratio(fair_pair, prize_model={})
    assert ratio == round(0.75 * 0.40 * 1.20 * 2.20 * 2 / 2, 3)        # 0.792 → info
    out = review(fair_pair, {"shared_naked": []}, prize_model={})
    assert out["vetoed"] is False and out["verdicts"][0]["level"] == "info"

    stacked = BetSlip(slip_id="b", channel="jczq", placed_at="2026-10-02", combo_sizes=(2,),
                      legs=[_leg("周五001", ["home", "draw"], [1.20, 6.0], FAIR_FAV),
                            _leg("周五002", ["home", "draw", "away"], [2.2, 3.1, 3.3], FAIR_COIN)])
    # 2×3=6 注 ¥12；P=0.9×1.0；模态赔率 1.20×2.20 → EV 4.75/12 = 0.40 → 否决
    out = review(stacked, {"shared_naked": []}, prize_model={})
    assert out["ratio"] < 0.5 and out["vetoed"] is True and out["verdicts"][0]["code"] == "V1"

    missing = BetSlip(slip_id="c", channel="jczq", placed_at="2026-10-02", combo_sizes=(2,),
                      legs=[_leg("周五001", ["home"], [1.20], None),
                            _leg("周五002", ["home"], [2.20], FAIR_COIN)])
    out = review(missing, {"shared_naked": []}, prize_model={})
    assert out["ratio"] is None and "未检" in out["verdicts"][0]["text"] and not out["vetoed"]


def test_shared_naked_legs_are_a_veto_and_multiplier_only_warns() -> None:
    slip = BetSlip(slip_id="d", channel="jczq", placed_at="2026-10-02", combo_sizes=(2,),
                   multiplier=20,
                   legs=[_leg("周五001", ["home"], [1.20], FAIR_FAV),
                         _leg("周五002", ["home"], [2.20], FAIR_COIN)])
    diagnosis = {"shared_naked": [{"key": "周五001", "face": "3", "slip_ids": ["d", "x"]}],
                 "joint_death": {"p_all_die_at_least": 0.25}}
    out = review(slip, diagnosis, prize_model={})
    codes = {(v["code"], v["level"]) for v in out["verdicts"]}
    assert ("V2", "veto") in codes and ("V3", "warn") in codes and out["vetoed"]
    assert any("联死 ≥25%" in line for line in out["lines"])


def test_zucai_ratio_falls_back_to_official_prize_median(tmp_path: Path) -> None:
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "official-prizes.json").write_text(json.dumps({"issues": {
        "26131": {"renjiu": {"stake_amount": 300.0}, "sfc_first": {"stake_amount": 10000.0}},
        "26132": {"renjiu": {"stake_amount": 4098.0}, "sfc_first": {"stake_amount": 50000.0}},
        "26133": {"renjiu": {"stake_amount": 5029.0}, "sfc_first": {"stake_amount": 2034299.0}},
    }}), encoding="utf-8")
    medians = prize_medians(tmp_path)
    assert medians == {"renjiu": 4098.0, "shengfucai": 50000.0}
    model = prize_model(tmp_path)                       # 无 prize-model.json → 只有中位数
    assert model == {"renjiu": {"median": 4098.0}, "shengfucai": {"median": 50000.0}}
    faces = {str(i): "3" for i in range(1, 10)}
    legs = [SlipLeg(key=str(i), market="had", selections=("home",), fair={"home": 0.5, "draw": 0.3,
                                                                          "away": 0.2})
            for i in range(1, 10)]
    slip = BetSlip(slip_id="r", channel="renjiu", placed_at="2026-10-02", legs=legs, faces=faces,
                   issue="26135")
    ratio = expected_return_ratio(slip, prize_model=model)
    assert ratio == round(0.5 ** 9 * 4098.0 / 2, 3)                     # ≈ 4.0 → 热门裸单九连
    out = review(slip, {"shared_naked": []}, prize_model=model)
    assert "中位数口径" in out["verdicts"][0]["text"]
    assert prize_medians(tmp_path / "nowhere") == {"renjiu": None, "shengfucai": None}


def _zucai_slip(fair: dict, faces_str: str = "3") -> BetSlip:
    legs = [SlipLeg(key=str(i), market="had",
                    selections=tuple({"3": "home", "1": "draw", "0": "away"}[c] for c in faces_str),
                    fair=fair) for i in range(1, 10)]
    return BetSlip(slip_id="m", channel="renjiu", placed_at="2026-10-02", legs=legs,
                   faces={str(i): faces_str for i in range(1, 10)}, issue="26135")


def test_zucai_return_model_is_flat_under_market_and_pays_a_premium_for_belief() -> None:
    # b = 1：市场口径下任何票面每元期望都一样（= e^{a+sd²/2}·3^5/2），形状不改变 EV
    model = {"renjiu": {"median": 3774.0, "a": -5.2547, "b": 1.0, "resid_sd": 0.62}}
    market = {str(i): {"home": 0.5, "draw": 0.3, "away": 0.2} for i in range(1, 15)}
    single = zucai_return(_zucai_slip(market["1"], "3"), model=model, market=market)
    double = zucai_return(_zucai_slip(market["1"], "31"), model=model, market=market)
    assert single["basis"] == "model" and single["premium"] == 1.0 and double["premium"] == 1.0
    assert single["ratio_market"] == double["ratio_market"] == single["ratio"]
    flat = round(__import__("math").exp(-5.2547 + 0.62 ** 2 / 2) * 3 ** 5 / 2, 3)
    assert single["ratio"] == flat and 0.7 < flat < 0.9
    # 判断把 0.5 的主胜看成 0.6：每腿溢价 1.2，九腿 → 1.2^9
    belief = {"home": 0.6, "draw": 0.25, "away": 0.15}
    tilted = zucai_return(_zucai_slip(belief, "3"), model=model, market=market)
    assert abs(tilted["premium"] - round(1.2 ** 9, 3)) < 0.01
    assert abs(tilted["ratio"] - round(flat * 1.2 ** 9, 3)) < 0.05
    # 判断反向（0.4）→ 溢价 0.8^9 ≈ 0.13 → 期望回报 < 0.5 → V1 否决
    against = {"home": 0.4, "draw": 0.35, "away": 0.25}
    out = review(_zucai_slip(against, "3"), {"shared_naked": []}, prize_model=model,
                 market=market)
    assert out["vetoed"] and out["verdicts"][0]["code"] == "V1"
    assert "判断溢价 0.13" in out["verdicts"][0]["text"]
    # 缺市场分布：未选的 5 场按均匀 1/3 → 3^b 同一常数（b=1 时结果不变）
    assert zucai_return(_zucai_slip(market["1"], "3"), model=model)["ratio"] == flat


def test_v4_vetoes_renjiu_with_more_than_nine_matches() -> None:
    """2026-10-12：任九 >9 场的容错复式渠道不可购，预审否决（注数算法本身支持 >9 场）。"""
    ten = {str(i): "3" for i in range(1, 11)}
    slip = BetSlip(slip_id="r10", channel="renjiu", placed_at="2026-10-12", legs=[],
                   issue="26139", faces=ten)
    assert slip.notes == 10
    out = review(slip, {"shared_naked": []}, prize_model={})
    codes = {v["code"]: v["level"] for v in out["verdicts"]}
    assert codes.get("V4") == "veto" and out["vetoed"] is True
    nine = BetSlip(slip_id="r9", channel="renjiu", placed_at="2026-10-12", legs=[],
                   issue="26139", faces={k: ten[k] for k in list(ten)[:9]})
    out9 = review(nine, {"shared_naked": []}, prize_model={})
    assert "V4" not in {v["code"] for v in out9["verdicts"]}


def test_shared_excluded_faces_are_a_v2_veto_too() -> None:
    """2026-10-14：所有票同时排掉的 ≥30% 面＝共享裸单同类项（26138–26140 四期同死因）。"""
    from nutmeg.decision.betslip import BetSlip, SlipLeg
    from nutmeg.decision.review import review

    faces = {"1": "30", **{str(n): "3" for n in range(2, 10)}}
    slip = BetSlip(slip_id="26140-T1", channel="renjiu", placed_at="2026-10-13", multiplier=1,
                   issue="26140", faces=faces,
                   legs=[SlipLeg(key=no, market="had", line=None, selections=tuple(f),
                                 odds=tuple(1.0 for _ in f),
                                 fair={"home": 0.45, "draw": 0.35, "away": 0.2})
                         for no, f in faces.items()])
    diagnosis = {"shared_naked": [],
                 "shared_excluded": [{"key": "1", "face": "1", "p_face": 0.35,
                                      "slip_ids": ["26140-T1", "plan:26140-T2"]}]}
    out = review(slip, diagnosis, prize_model={})
    v2 = [v for v in out["verdicts"] if v["code"] == "V2"]
    assert len(v2) == 1 and v2[0]["level"] == "veto" and out["vetoed"]
    assert "与同组计划票共享排除面 1 处（1开1 35%）" in v2[0]["text"]


def test_win_prize_estimates_what_a_winning_renjiu_ticket_pays() -> None:
    """2026-11-13（Jun 签 P-f3689160）：任九票「中了大约拿多少」对比票价，只提醒不否决。
    26162：T2 1单8双 ¥512 中了估派约 ¥284，中了也不回本。"""
    import math

    from nutmeg.decision.review import win_prize

    model = {"renjiu": {"median": 3774.0, "a": -5.2547, "b": 1.007, "resid_sd": 0.62, "n": 41}}
    hot = {"home": 0.70, "draw": 0.18, "away": 0.12}
    market = {str(i): hot for i in range(1, 15)}
    # 九条热门单：选中的场只可能开主胜；未选五场按市场分布
    out = win_prize(_zucai_slip(hot, "3"), model=model, market=market)
    low_s = 14 * -math.log(0.70)                       # 十四场全开主胜是最便宜的赛果
    assert out["median"] > math.exp(-5.2547 + 1.007 * low_s)
    assert out["low"] < out["median"] < out["high"] and out["stake"] == 2
    assert out["pays_back"] is True and out["p_short"] < 0.5
    # 九条全双 ¥1,024（2^9 注）：票价涨了 512 倍，中时奖金只涨十几倍 → 多半不回本
    wide = win_prize(_zucai_slip(hot, "31"), model=model, market=market)
    assert wide["stake"] == 1024 and wide["pays_back"] is False and wide["p_short"] > 0.5
    lines = review(_zucai_slip(hot, "31"), {"shared_naked": []}, prize_model=model,
                   market=market)
    v1 = [v for v in lines["verdicts"] if v["code"] == "V1"]
    assert v1[0]["level"] == "info" and "只能当上界读" in v1[0]["text"]   # 2026-11-16
    v6 = [v for v in lines["verdicts"] if v["code"] == "V6"]
    assert v6 and v6[0]["level"] == "warn" and "中了也不回本" in v6[0]["text"]
    assert lines["vetoed"] == any(v["level"] == "veto" for v in lines["verdicts"])
    # 单注奖金过 1 万元才有税后数（2026-11-16，只展示）：热板中位数远低于 1 万 → 不出
    assert out["median_after_tax"] is None and "税后" not in v6[0]["text"]
    cold = {"home": 0.36, "draw": 0.32, "away": 0.32}
    cold_market = {str(i): cold for i in range(1, 15)}
    rich = win_prize(_zucai_slip(cold, "3"), model=model, market=cold_market)
    assert rich["median"] > 10_000 and rich["median_after_tax"] == round(rich["median"] * 0.8)
    # 缺市场分布、没有模型系数、不是任九 → 不给估计（不猜）
    assert win_prize(_zucai_slip(hot, "3"), model=model, market={}) is None
    assert win_prize(_zucai_slip(hot, "3"), model={"renjiu": {"median": 3774.0}},
                     market=market) is None


def test_v1_is_after_tax_when_the_cache_has_winner_counts(tmp_path: Path) -> None:
    """2026-11-16（P-6736c958）：单注超 1 万元扣 20%，按近 30 期奖金额加权的计税占比折算。"""
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "official-prizes.json").write_text(json.dumps({"issues": {
        "26131": {"renjiu": {"stake_count": 100, "stake_amount": 5000.0},
                  "sfc_first": {"stake_count": 2, "stake_amount": 500000.0}},
        "26132": {"renjiu": {"stake_count": 10, "stake_amount": 50000.0},
                  "sfc_first": {"stake_count": 300, "stake_amount": 2000.0}},
    }}), encoding="utf-8")
    model = prize_model(tmp_path)
    assert model["renjiu"]["tax_factor"] == round(1 - 0.2 * 0.5, 4)          # 一半奖金额超 1 万
    assert "tax_factor" not in model["shengfucai"]       # 胜负彩 V1 只建模一等奖，不单扣税
    legs = [SlipLeg(key=str(i), market="had", selections=("home",),
                    fair={"home": 0.5, "draw": 0.3, "away": 0.2}) for i in range(1, 10)]
    slip = BetSlip(slip_id="r", channel="renjiu", placed_at="2026-10-02", legs=legs,
                   faces={str(i): "3" for i in range(1, 10)}, issue="26135")
    ratio = expected_return_ratio(slip, prize_model=model)
    assert ratio == round(slip.hit_probability * model["renjiu"]["median"] / 2 * 0.9, 3)
    out = review(slip, {"shared_naked": []}, prize_model=model)
    assert "税后，×0.90" in out["verdicts"][0]["text"]

