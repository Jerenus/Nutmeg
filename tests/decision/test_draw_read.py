"""§1g 平局判读：机器草稿按字段出档、定稿的格式检查、旧排序的机械名次（2026-12-14）。"""
from nutmeg.decision import draw_read as dr


def test_close_three_faces_with_a_high_draw_reads_most_like_a_draw():
    got = dr.draft({"no": "1"}, {}, [36.0, 30.0, 34.0])
    assert got["tier"] == "最像平" and "三面相差 6.0 个点" in got["reason"]


def test_research_cover_low_block_flip_and_both_low_scoring_give_a_clear_reason():
    leg = {"research_stance": {"face": "3", "cover": "1"}}
    assert dr.draft({"no": "1"}, leg, [55.0, 25.0, 20.0])["tier"] == "有明确平局理由"
    flip = {"no": "1", "flip": "乙·真实·价内·低位防守+定位球 → 1(25)"}
    assert dr.draft(flip, {}, [55.0, 25.0, 20.0])["tier"] == "有明确平局理由"
    mode = {"rubric": {"items": {"S_draw_mode": {"answer": "yes"}}}}
    assert "两队都低产" in dr.draft({"no": "1"}, mode, [55.0, 25.0, 20.0])["reason"]
    presc = dr.draft({"no": "1"}, {}, [55.0, 25.0, 20.0], prescription="31")
    assert presc["tier"] == "有明确平局理由" and "处方双 31" in presc["reason"]


def test_an_opponent_that_cannot_score_means_a_favourite_slip_is_mostly_a_draw():
    leg = {"license_questions": {"q3a_opponent_scores": False}}
    assert dr.draft({"no": "1"}, leg, [62.0, 23.0, 15.0])["tier"] == "热门失手多半是平"
    c1 = {"no": "1", "c1": {"q3a": "✗ 研究答进不了球"}}
    assert dr.draft(c1, {}, [62.0, 23.0, 15.0])["tier"] == "热门失手多半是平"


def test_overpriced_favourite_with_the_upset_on_the_other_win_pushes_the_draw_down():
    leg = {"rubric": {"items": {"M_market_read": {"answer": "overpriced_fav"}}}}
    row = {"no": "1", "flip": "乙·真实·价内·反击 → 0(30)"}
    got = dr.draft(row, leg, [45.0, 26.0, 29.0])
    assert got["tier"] == "判断低于价格" and "冷门指向客胜" in got["reason"]
    assert dr.draft(row, leg, [60.0, 22.0, 18.0])["tier"] == "不像平"
    assert dr.draft({"no": "1"}, {}, [60.0, 22.0, 18.0])["tier"] == "不像平"


def test_the_final_read_is_one_of_five_tiers_with_a_reason():
    assert dr.validate({"tier": "最像平", "reason": "三面接近"}) is None
    assert "只能是" in dr.validate({"tier": "很像平", "reason": "x"})
    assert "理由" in dr.validate({"tier": "不像平", "reason": " "})
    assert "要写成" in dr.validate("最像平")


def test_market_rank_orders_by_draw_price_and_skips_unpriced_rows():
    rows = [{"no": "1", "p": [50, 25, 25]}, {"no": "2", "p": [40, 31, 29]},
            {"no": "3", "p": None}, {"no": "4", "p": [45, 25, 30]}]
    assert dr.market_rank(rows, lambda r: r["p"]) == {"2": 1, "1": 2, "4": 3}
