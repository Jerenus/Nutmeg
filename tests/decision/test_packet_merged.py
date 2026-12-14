"""分析包「合并展示」（2026-12-14 Jun 定）：同向同事件并成一行，只展示，不改许可与记账。"""
import html
import json

from nutmeg.decision import packet_merged as pm

MARKS_ALL_X = {"1": "✗", "2": "✗", "3": "✗", "4": "✓", "5": "✓"}


def _leg(q3a=True, side="home", anchor="pass", rotation=True, crash=False):
    leg = {"anchor_integrity": anchor, "fair": {"home": 0.7, "draw": 0.18, "away": 0.12},
           "license_questions": {"q3a_opponent_scores": q3a, "q5_no_rotation_window": rotation},
           "_hole": {"side": side, "priced_in": True}}
    if crash:
        leg["rubric"] = {"items": {"S_crash_candidate": {"answer": "yes"}}}
    return leg


def _row(**kw):
    return {"no": "1", "tier": "B", "k": 2, "n": 5, "marks": dict(MARKS_ALL_X),
            "hole": "锚方·防线·价内", "flip": "都灵·真实·价内·反击 → 1(14)",
            "consistency": "同向（国米更强）", "flags": [], **kw}


def test_weak_side_scores_is_one_conclusion_with_its_sources():
    got = pm.scores(_row(), _leg())
    assert got["value"] is True and not got["conflict"]
    assert got["text"] == "是（q3a ✓ · ②✗ · ③✗ · 翻车真实）"
    weak = "x·弱·价内·低位 → 1(20)"
    no = pm.scores(_row(marks={"2": "✓", "3": "✓"}, flip=weak), _leg(q3a=False))
    assert no["value"] is False and no["text"].startswith("否（")


def test_sources_that_disagree_are_marked_not_majority_voted():
    got = pm.scores(_row(marks={"2": "✗", "3": "✓"}, flip="x·弱·价内·低位 → 1(20)"), _leg())
    assert got["conflict"] and got["value"] is None
    assert got["text"] == "来源不一（q3a ✓ · ②✗ · ③✓ · 翻车弱）"


def test_c_tier_has_no_b_marks_and_q3a_falls_back_to_the_sidecar():
    row = _row(tier="C", c1={"q3a": "✗ 研究答进不了球"})
    got = pm.scores(row, {})
    assert [label for label, _ in got["sources"]] == ["q3a ✗", "翻车真实"]
    assert got["conflict"]


def test_hole_levels_nest_anchor_then_two_gates_then_real_path():
    assert pm.hole_level(_row(hole="弱方·组织·价内"), _leg(), "3")["level"] == 0
    assert pm.hole_level(_row(), _leg(q3a=False), "3")["level"] == 1
    assert pm.hole_level(_row(flip="x·弱·价内·y → 1(2)"), _leg(), "3")["level"] == 2
    top = pm.hole_level(_row(flags=["F20 洞在热门"]), _leg(), "3")
    assert top["level"] == 3 and "价内" in top["text"] and "旗标已写 F20" in top["text"]
    # 洞位写的是队名：看研究洞位是不是热门一方
    named = _row(hole="米兰·中场·价内")
    assert pm.hole_level(named, _leg(side="away"), "0")["level"] == 3
    assert pm.hole_level(_row(hole="米兰·中场·价内"), {}, "3")["level"] is None
    assert "F20" not in pm.hole_level(_row(tier="C"), _leg(), "3")["text"]


def test_veto_line_reads_the_same_three_vetoes_as_the_licence():
    assert pm.vetoes(_row(), _leg())["text"] == "无"
    got = pm.vetoes(_row(), _leg(anchor="fail", crash=True))
    assert got["value"] is True
    assert got["items"] == ["锚方 fail", "预警 2 项（锚方 fail、崩塌候选）"]
    bottom = pm.vetoes(_row(marks={str(i): "✗" for i in range(1, 6)}), _leg())
    assert bottom["items"] == ["底部格（①–⑤ 全不成立）"]
    one = pm.vetoes(_row(), _leg(rotation=False))
    assert one["value"] is False and "另有预警 1 项：轮换窗口" in one["text"]
    c = pm.vetoes(_row(tier="C"), _leg(anchor="fail"))
    assert c["items"] == ["锚方 fail"] and "非 B/b 档" in c["text"]
    assert pm.vetoes(_row(), None)["value"] is None


def test_fight_line_carries_mark_five():
    assert pm.fight(_row())["text"] == "同向（⑤✓）"
    got = pm.fight(_row(consistency="打架（实力说甲）", marks={"5": "✗"}))
    assert got["value"] is True and got["text"] == "打架（⑤✗）"
    assert pm.fight(_row(tier="D", consistency="中性"))["text"] == "中性"


HISTORY = {"kind": "tier-decision-merged-history", "first": 26152, "last": 26182, "issues": 31,
           "rows": 432, "tiers": {"B": {
               "all": {"n": 70, "open_fav": 0.75, "open_draw": 0.14, "open_dog": 0.11,
                       "mkt_fav": 0.71, "mkt_draw": 0.17, "mkt_dog": 0.12},
               "items": {k: {"yes": {"n": 40, "open_fav": 0.5, "mkt_fav": 0.7},
                             "no": {"n": 6, "open_fav": 0.8, "mkt_fav": 0.72}, "unknown": 0}
                         for k in pm.MERGED_KEYS} | {"scores": {
                   "yes": {"n": 40, "open_fav": 0.7, "mkt_fav": 0.7},
                   "no": {"n": 6, "open_fav": 0.8, "mkt_fav": 0.72},
                   "unknown": 24, "conflict": 24}},
               "hole_levels": {str(i): {"n": 10, "open_fav": 0.6, "mkt_fav": 0.7}
                               for i in range(4)}}}}


def test_history_line_bolds_this_match_group_and_flags_small_samples():
    line = pm.history_line(HISTORY, "B", "veto", True)
    assert "<b>成立 40 场，热门开 50%（市场 70%）</b>" in line
    assert "不成立 6 场（样本少）" in line
    assert "来源不一 24 场不计" in pm.history_line(HISTORY, "B", "scores", None)
    assert pm.history_line(HISTORY, "D", "veto", True).startswith("同档历史：缺")
    assert pm.history_line(None, "B", "veto", True) == "同档历史：缺"


def test_window_says_whether_this_issue_is_inside_the_sample():
    assert "不含本期" in pm.window_text(HISTORY, "26183")
    inside = pm.window_text(HISTORY, "26180")
    assert "含本期" in inside and "不含" not in inside


def test_card_block_and_tier_table_render_without_history_as_missing():
    m = pm.merged(_row(), _leg(anchor="fail"), "3")
    block = pm.card_block(m, _row(), "B", None, "26183", html.escape)
    assert "合并读数" in block and "同档历史：缺" in block
    assert "26185 起口径；本期许可仍按条数" in block
    with_hist = pm.card_block(m, _row(), "B", HISTORY, "26183", html.escape)
    assert "样本 26152–26182" in with_hist and "不含本期" in with_hist and "逐级" in with_hist
    table = pm.tier_table([{"no": "1", "tier": "B", "m": m}], HISTORY, "26183", html.escape)
    assert "本期各档决策项分布" in table and "70 场 · 开 75%/14%/11%" in table

def test_weak_side_scores_is_small_text_under_the_hole_row_without_history():
    """2026-12-14 Jun：「弱方能进球降成小字」——不再独立一行、不带同档历史，
    来源与「来源不一」保留。"""
    row = _row(marks={"2": "✗", "3": "✓"}, flip="x·弱·价内·低位 → 1(20)")
    m = pm.merged(row, _leg(), "3")
    block = pm.card_block(m, row, "B", HISTORY, "26183", html.escape)
    assert block.count('class="mg-row"') == 3
    assert '<span class="mg-k">弱方能进球</span>' not in block
    sub = block.split('class="mg-sub', 1)[1].split("</div>", 1)[0]
    assert "弱方能进球" in sub and "来源不一" in sub and "q3a ✓" in sub and "同档历史" not in sub
    assert "弱方能进球＝是" not in block
    assert block.index("洞在热门") < block.index('class="mg-sub') < block.index("否决项")
    chips = pm.board_chips(m, html.escape)
    assert 'class="mchip' not in chips.split("弱方能进球", 1)[0].rsplit("<", 1)[-1]
    assert '<small class="msub conf">弱方能进球 来源不一</small>' in chips


def test_merged_flags_are_recognised_and_others_are_not():
    for f in ("F20 洞在热门", "锚方fail", "崩塌候选", "打架", "全不成立", "洞未价"):
        assert pm.is_merged_flag(f)
    for f in ("热门带", "边线↓", "分家（研究保平）", "研究未收敛◇"):
        assert not pm.is_merged_flag(f)


def test_raw_tier_uses_the_de_vigged_fair_price():
    price = pm.price_of({"fair": {"home": 0.7, "draw": 0.2, "away": 0.15}}, [10, 10, 80])
    assert round(price[0], 1) == 66.7 and pm.raw_tier(price) == "B"
    assert pm.raw_tier([30, 40, 30]) is None
    assert pm.load_history(None) is None


def test_load_history_rejects_other_json(tmp_path):
    p = tmp_path / "h.json"
    p.write_text(json.dumps({"kind": "other"}))
    assert pm.load_history(p) is None
    p.write_text(json.dumps(HISTORY))
    assert pm.load_history(p)["last"] == 26182
