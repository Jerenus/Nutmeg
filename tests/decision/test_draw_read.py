"""§1g 平局判读：机器草稿按字段出档、定稿的格式检查、旧排序的机械名次（2026-12-14）。"""
from nutmeg.decision import draw_read as dr

LOW = "乙·真实·价内·低位防守+定位球 → 1(25)"
COVER = {"research_stance": {"face": "3", "cover": "1"}}


def test_research_cover_alone_is_one_push_and_not_enough_for_a_tier():
    got = dr.draft({"no": "1"}, COVER, [55.0, 25.0, 20.0], draw_rank=5)
    assert got["tier"] == "不像平" and got["up"] == ["研究表态保平"]
    presc = dr.draft({"no": "1"}, {}, [55.0, 25.0, 20.0], prescription="31", draw_rank=5)
    assert presc["tier"] == "不像平" and "处方双 31" in presc["reason"]
    both = dr.draft({"no": "1"}, COVER, [55.0, 25.0, 20.0], prescription="31", draw_rank=5)
    assert len(both["up"]) == 1                       # 表态与处方同一件事，只算一个


def test_a_clear_reason_needs_two_pushes_and_nothing_pulling_down():
    mode = {**COVER, "rubric": {"items": {"S_draw_mode": {"answer": "yes"}}}}
    got = dr.draft({"no": "1"}, mode, [55.0, 25.0, 20.0], draw_rank=5)
    assert got["tier"] == "有明确平局理由" and "两队都低产" in got["reason"]
    s1 = {"flagged": ["shootout"]}
    pulled = dr.draft({"no": "1"}, mode, [55.0, 25.0, 20.0], draw_rank=5, s1_card=s1)
    assert pulled["tier"] == "判断低于价格" and "压低：系统一点到对攻" in pulled["reason"]


def test_most_like_a_draw_needs_a_top_three_market_draw_and_one_push():
    got = dr.draft({"no": "1"}, COVER, [36.0, 30.0, 34.0], draw_rank=3)
    assert got["tier"] == "最像平" and got["reason"].startswith("市场平第 3 位")
    assert dr.draft({"no": "1"}, {}, [36.0, 30.0, 34.0], draw_rank=1)["tier"] == "不像平"
    assert dr.draft({"no": "1"}, COVER, [36.0, 30.0, 34.0], draw_rank=4)["tier"] == "不像平"
    assert dr.draft({"no": "1"}, COVER, [36.0, 30.0, 34.0])["tier"] == "不像平"


def test_an_opponent_that_cannot_score_means_a_favourite_slip_is_mostly_a_draw():
    leg = {"license_questions": {"q3a_opponent_scores": False}}
    assert dr.draft({"no": "1"}, leg, [62.0, 23.0, 15.0], draw_rank=9)["tier"] == "热门失手多半是平"
    c1 = {"no": "1", "c1": {"q3a": "✗ 研究答进不了球"}}
    assert dr.draft(c1, {}, [62.0, 23.0, 15.0], draw_rank=9)["tier"] == "热门失手多半是平"
    flip = {"no": "1", "flip": LOW}
    assert dr.draft(flip, {}, [55.0, 25.0, 20.0], draw_rank=9)["tier"] == "热门失手多半是平"
    two = dr.draft(flip, COVER, [55.0, 25.0, 20.0], draw_rank=9)
    assert two["tier"] == "有明确平局理由" and len(two["up"]) == 2


def test_overpriced_favourite_with_the_upset_on_the_other_win_pushes_the_draw_down():
    leg = {"rubric": {"items": {"M_market_read": {"answer": "overpriced_fav"}}}}
    row = {"no": "1", "flip": "乙·真实·价内·反击 → 0(30)"}
    got = dr.draft(row, leg, [45.0, 26.0, 29.0], draw_rank=6)
    assert got["tier"] == "判断低于价格" and "冷门指向客胜" in got["reason"]
    assert dr.draft(row, leg, [60.0, 22.0, 18.0], draw_rank=6)["tier"] == "不像平"
    assert dr.draft({"no": "1"}, {}, [60.0, 22.0, 18.0])["tier"] == "不像平"


def test_the_final_read_is_one_of_five_tiers_with_a_reason():
    assert dr.validate({"tier": "最像平", "reason": "三面接近"}) is None
    assert "只能是" in dr.validate({"tier": "很像平", "reason": "x"})
    assert "理由" in dr.validate({"tier": "不像平", "reason": " "})
    assert "要写成" in dr.validate("最像平")


def test_market_rank_orders_by_draw_price_and_skips_unpriced_rows():
    rows = [{"no": "1", "p": [50, 25, 25]}, {"no": "2", "p": [40, 31, 29]},
            {"no": "3", "p": None}, {"no": "4", "p": [45, 25, 30]}]
    assert dr.market_rank(rows, lambda r: r["p"]) == {"2": 1, "1": 2, "4": 2}


def test_equal_draw_prices_share_a_rank_and_the_next_rank_skips():
    rows = [{"no": "2", "p": [40, 30.3, 29.7]}, {"no": "13", "p": [39, 30.3, 30.7]},
            {"no": "10", "p": [41, 27.9, 31.1]}, {"no": "11", "p": [29, 27.94, 43.06]},
            {"no": "5", "p": [46, 26.8, 27.2]}]
    rank = dr.market_rank(rows, lambda r: r["p"])
    assert rank == {"2": 1, "13": 1, "10": 3, "11": 3, "5": 5}
    cover = {"research_stance": {"face": "3", "cover": "1"}}
    assert dr.draft({"no": "11"}, cover, [29, 27.9, 43.1], draw_rank=rank["11"])["tier"] == "最像平"
