"""分析包报告页：只排版——正文一段不少、决策表与系统一从结构化文件来、缺什么写什么。"""
import json

import pytest
from typer.testing import CliRunner

from nutmeg.decision import packet_page as pp
from nutmeg.interfaces.cli import app

ISSUE = "26999"
MD = """# 足彩 26999 分析包 · 德甲 2（V1）

**V1（11-28 09:00）**：草稿。

## §0 结论屏

**停售 2026-11-28 22:00**｜研究到齐 2/2

**三句结论**

1. **机器默认空仓。** 许可单 0 条。
2. **参考形一张。** 没有许可。

**帽与刹车**：照常。

## §1 决策表

**档·条件**＝按系统最大面归档。

| 场·对阵 | 市场 3/1/0 | 档·条件 | 默认动作 |
|---|---|---|---|
| [1 甲-乙](#m1) | 70/18/12 | B 1/5 | **双 31** |
| [2 丙-丁](#m2) | 36/28/36 | D — | **丢** |

**翻车面与标签**：标真实 1 场。

## §2 胆与票

| 形 | 票面 | 价 | 死法清单 |
|---|---|---|---|
| **主形** | `1·3` | ¥2 | 1开10 30%；前5联合通过 70% |

## 进球彩（只作阅读）

本期没有问。

## 逐场卡（m1–m14）

每张卡的字段顺序固定。

<details id="m1" open><summary><b>1 甲-乙</b>｜德甲 11-28 22:30｜市场 70.2/17.6/12.2</summary>

**1 读法与默认动作**｜甲明显占优。｜研究 3+保 1。

**4 许可条件（五条）**｜许可条件 **1/5**（③）：① ✗ 零封少 ② ✗ 能进球 ③ ✓ 标弱 ④ ? 未出 ⑤ ✗ 中性

**5 反证矩阵（本场的行，机器底稿）**｜场 1 甲-乙

| 证据 | H1 | H2 |
|---|---|---|
| 甲中锋缺阵 | − | + |

**12 系统一类型（试行）**｜五类的市场隐含概率：翻车 30%；点到：一边倒。补充考虑卡：没有

</details>

<details id="m2"><summary><b>2 丙-丁</b>｜德乙 11-28 22:30｜市场 36.0/28.0/36.0｜D —</summary>

**1 读法与默认动作**｜两队接近，丙丁原文在此。

</details>

## §3 桥（Jun 出票前，只走一次）

桥还没有走。

## 页尾 · 跨场原表

<details><summary><b>§1b 人群地图</b></summary>

| 场 | PM |
|---|---|
| 1 甲-乙 | 59.4 |

</details>
"""
ROWS = [
    {"no": "1", "tier": "B", "k": 1, "n": 5, "default": "31",
     "marks": {"1": "✗", "2": "✗", "3": "✓", "4": "?", "5": "✗"},
     "cond": "① ✗ ② ✗ ③ ✓ ④ ? ⑤ ✗", "flip": "乙·弱·价内·定位球 → 1(18)", "dead": "排0 12",
     "watch": "甲谁打中锋", "lineup_at": "21:30", "lineup_before_close": True,
     "cover_if_double": {"keep": "31", "drop": "0", "drop_p": 12.2}, "flags": ["热门带 F10"],
     "draft_kept": True, "converged": True},
    {"no": "2", "tier": "D", "k": None, "n": None, "default": "丢", "dead": "SFC 排1 28",
     "flip": "丁·真实·价内·反击 → 0(36)", "watch": "丁后腰", "lineup_at": "00:30",
     "lineup_before_close": False, "converged": True},
]
PACKET = {"issue": ISSUE, "built_at": "2026-11-28T09:00:00+08:00",
          "default": {"action": "空仓", "reason": "许可单 0 条"}, "rows": ROWS,
          "main_shape": {"label": "主形", "faces": {"1": "3"}, "price": 2, "p": 0.702,
                         "licensed": False},
          "alternatives": []}
RESEARCH = {"name": "甲-乙", "captured_at": "2026-11-28T08:57:00+08:00",
            "price_given": {"home": 0.80, "draw": 0.13, "away": 0.07}}


@pytest.fixture
def before_tiers(monkeypatch):
    """三档起用前（26190 及以前）的一览版式；起用后的在 `test_upset_tier.py`。"""
    monkeypatch.setattr("nutmeg.decision.upset_tier.FROM", int(ISSUE) + 1)


def _issue(tmp_path, *, cards=True):
    from nutmeg.decision.research_supplement import write_card

    z = tmp_path / "zucai"
    z.mkdir(parents=True)
    (z / f"{ISSUE}-packet.md").write_text(MD, encoding="utf-8")
    (z / f"{ISSUE}-packet.json").write_text(json.dumps(PACKET, ensure_ascii=False), "utf-8")
    (z / f"{ISSUE}-issue.json").write_text(json.dumps({
        "issue_id": ISSUE, "sale_deadline": "2026-11-28 22:00", "matches": [
            {"match_no": 1, "competition": "德甲", "home_team": "甲", "away_team": "乙",
             "kickoff_bj": "2026-11-28 22:30"},
            {"match_no": 2, "competition": "德乙", "home_team": "丙", "away_team": "丁",
             "kickoff_bj": "2026-11-28 22:30"}]}, ensure_ascii=False), "utf-8")
    research = z / f"{ISSUE}-research-m1.json"
    research.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    if cards:
        write_card(research, now="2026-11-28T08:59:00+08:00")
    return tmp_path


def test_the_packet_text_is_split_into_sections_and_cards():
    parts = pp.split_packet(MD)
    assert parts["title"].startswith("足彩 26999 分析包") and parts["lead"].startswith("**V1")
    assert [s["heading"][:3] for s in parts["sections"]] == [
        "§0 ", "§1 ", "§2 ", "进球彩", "逐场卡", "§3 ", "页尾 "]
    intro, cards = pp.split_cards(parts["sections"][4]["body"])
    assert intro == "每张卡的字段顺序固定。" and sorted(cards) == [1, 2]
    assert [(n, t) for n, t, _ in cards[1]["items"]] == [
        (1, "读法与默认动作"), (4, "许可条件（五条）"), (5, "反证矩阵（本场的行，机器底稿）"),
        (12, "系统一类型（试行）")]
    assert "| 甲中锋缺阵 | − | + |" in cards[1]["items"][2][2]


def test_the_page_keeps_every_part_of_the_text_and_the_fixed_anchors(tmp_path):
    page = pp.render(pp.load(_issue(tmp_path), ISSUE), now="11-28 09:10")
    for anchor in ('id="s0"', 'id="s1"', 'id="s1x"', 'id="s2"', 'id="s3"', 'id="m1"', 'id="m2"'):
        assert anchor in page, anchor
    # 正文的每一段都在：结论、表后说明、Jun 临时问的一节、卡里的每一格、桥、页尾底稿
    for text in ("机器默认空仓。", "帽与刹车", "标真实 1 场", "本期没有问。", "甲明显占优。",
                 "研究 3+保 1。", "甲中锋缺阵", "两队接近，丙丁原文在此。", "桥还没有走。", "59.4",
                 "补充考虑卡：没有", "按系统最大面归档"):
        assert text in page, text
    assert page.count('class="card"') == 2 and "<details open" in page
    # 结论先于其余头部；逐场卡排在桥之后；Jun 临时问的一节留在原来的相对位置
    assert page.index("机器默认空仓。") < page.index("帽与刹车")
    assert page.index('id="s2"') < page.index("本期没有问。") < page.index('id="s3"')
    assert page.index('id="s3"') < page.index('id="cards"') < page.index("§1b 人群地图")


def test_the_board_comes_from_the_sidecar_not_from_the_text_table(tmp_path, before_tiers):
    page = pp.render(pp.load(_issue(tmp_path), ISSUE))
    board = page[page.index('id="s1"'):page.index('id="s1x"')]
    assert "| 70/18/12 |" not in page and "[1 甲-乙](#m1)" not in page      # 正文的主表被一览取代
    assert board.index("可单选档") < board.index("D 档") and "本期许可单 0 条" in board
    assert '<span class="act dbl">双 31</span>' in board
    assert '<span class="act drop">丢</span>' in board
    assert 'class="seg keep" style="flex:70.2"' in board
    assert 'class="seg cut" style="flex:12.2"' in board
    assert 'class="dot on">③' in board and 'class="dot ask">④' in board and ">1/5<" in board
    assert "乙·弱·价内·定位球 → 1(18)" in board \
        and "热门带 F10" in board
    assert "初稿留（旧版已证伪，新版 26190 起另计；仅供选场参考）" in board
    assert "首发 21:30 · 停售前可见" in board and "首发 00:30 · 停售后才出" in board
    assert "排 0（12%）" in board


def test_system_one_shows_all_three_readings_and_marks_the_flagged_types(tmp_path):
    view = pp.load(_issue(tmp_path), ISSUE)
    card = view["s1"]["1"]
    assert card["flagged"], "夹具里这场应当有被点到的类"
    page = pp.render(view)
    table = page[page.index('id="s1x"'):page.index('id="s2"')]
    top = f"热门兑现 {card['probs']['hot_win'] * 100:.0f}"
    assert top in table and 'class="mt on"' in table and "缺类型卡" in table       # 场 2 没有卡
    assert "不是独立于价格的判断" in table
    assert top in page[page.index('id="s1"'):page.index('id="s1x"')]                # 一览里的画像
    m1 = page[page.index('id="m1"'):page.index('id="m2"')]
    assert 'class="meters"' in m1 and "补充考虑卡：没有" in m1


def test_the_totals_price_is_shown_as_a_market_price_of_its_own(tmp_path, monkeypatch):
    from nutmeg.decision import s1_market

    root = _issue(tmp_path)
    before = pp.load(root, ISSUE)["s1"]["1"]
    assert before["over25"] is None                       # 足彩独有场没有体彩总进球盘
    monkeypatch.setattr(s1_market, "card_over25", lambda path: 0.61)
    view = pp.load(root, ISSUE)
    assert view["s1"]["1"]["probs"] == before["probs"]    # 只展示，不进类型概率
    table = pp.render(view)
    table = table[table.index('id="s1x"'):table.index('id="s2"')]
    assert "大 2.5 球" in table and '<td class="mv">61</td>' in table


def test_conditions_are_listed_one_per_line_with_their_marks(tmp_path):
    page = pp.render(pp.load(_issue(tmp_path), ISSUE))
    m1 = page[page.index('id="m1"'):page.index('id="m2"')]
    assert m1.count("<li>") >= 5 and '<span class="y">③ ✓</span>' in m1
    assert '<span class="q">④ ?</span>' in m1 and '<span class="n">① ✗</span>' in m1


def test_the_ticket_copies_price_probability_and_the_death_list(tmp_path):
    page = pp.render(pp.load(_issue(tmp_path), ISSUE))
    ticket = page[page.index('id="s2"'):page.index("本期没有问。")]
    assert "单未获许可" in ticket and "¥2" in ticket and "70.2%" in ticket
    assert "1 开 10" in ticket and ">30%<" in ticket
    assert "许可单不够规则 a 要的条数" in ticket and "空仓" not in ticket


def test_missing_inputs_are_named_on_the_page_not_raised(tmp_path):
    (tmp_path / "zucai").mkdir()
    page = pp.render(pp.load(tmp_path, ISSUE))
    assert "缺 26999-packet.json" in page and "缺正文 26999-packet.md" in page
    page = pp.render(pp.load(_issue(tmp_path / "x", cards=False), ISSUE))
    assert "这一期没有类型卡" in page and "系统一：缺" in page


def test_cli_writes_the_page_and_refuses_an_issue_with_nothing(tmp_path):
    root = _issue(tmp_path)
    out = tmp_path / "page.html"
    r = CliRunner().invoke(app, ["judgment", "packet-page", "--issue", ISSUE, "--out", str(out),
                                 "--data-dir", str(root)])
    assert r.exit_code == 0, r.output
    assert "决策表 2 行，类型卡 1 张" in r.output
    assert out.read_text("utf-8").startswith("<!DOCTYPE html>")
    r = CliRunner().invoke(app, ["judgment", "packet-page", "--issue", "26000",
                                 "--data-dir", str(root)])
    assert r.exit_code == 1 and "不出页" in r.output
    assert not (root / "zucai" / "26000-packet.html").exists()


# ---------- 瘦身后的正文：逐场卡与页尾底稿由页面从机器文件组装 ----------

SLIM_MD = MD[:MD.index("## 逐场卡")] + MD[MD.index("## §3 桥"):MD.index("## 页尾")]
MATRIX = """## §1c 反证矩阵 · 足彩 26999

### 场 1 甲-乙·31｜H1 锚方面 3 vs H2 翻车面 1｜研究收敛 ✓

| 证据 | 类 | H1 3 | H2 1 |
|---|---|---|---|
| 甲队长停赛（机器底稿） | 事件·major | − | + |

不一致数：H1 1 · H2 0

### 场 2 丙-丁·30｜H1 锚方面 3 vs H2 翻车面 0｜研究收敛 ✓

| 证据 | 类 | H1 3 | H2 0 |
|---|---|---|---|
| 丁门将复出（机器底稿） | 事件·minor | − | + |
"""
ALIGN = """## §1d 结构对准表 · 26999（样本表前瞻行，n_min=20）

| 场 | 格 | n |
|---|---|---|
| 1 甲-乙·31 | B65–79·fav·价内·weak·结构 | 28 |
| 2 丙-丁·30 | D<45·none·价内·real·无 | 41 |
"""
DEAD = """## §1e 近期死亡场同构对位 · 26999（近 7 期）

口径：近 7 期 98 行。

| 场 | 结构键 | 近期同格 |
|---|---|---|
| 1 甲-乙 | B65–79·fail·fav | ✓ 26168-8 巴萨-比利亚雷 78% 票3 开3 |
| 2 丙-丁 | D<45·pass·none | 近期无同格 |
"""
SLIM_RESEARCH = {
    **RESEARCH, "confidence": 3, "summary": "研究摘要原文：甲占优。",
    "hole_location": {"unit": "attack", "side": "home", "priced_in": True, "detail": "甲缺中锋"},
    "strength_balance": {
        "home_state": "甲缺队长。", "away_state": "乙全员可用。",
        "style_matchup": "甲压迫，乙反击。",
        "tactical_scenarios": ["甲早进球后控场"],
        "underdog_path": {"side": "away", "strength": "weak", "routes": ["定位球", "反击"]},
        "events": [{"event": "甲队长停赛", "side": "home", "direction": "down", "grade": "major",
                    "priced_in": True, "source": "https://example.org/a ｜ captain is suspended"}]},
    "schedule": {"home_prev": "甲周中踢了杯赛"},
    "stance": {"face": "3", "structure": "double", "cover": "1", "market_read": "agree",
               "falsifier": "甲 90 分钟内没有领先"},
    "sources_consulted": [{"url": "https://example.org/a", "site": "Example"}],
}


def _slim(tmp_path, *, md=SLIM_MD, results=None):
    root = _issue(tmp_path)
    z = root / "zucai"
    rows = [{**ROWS[0], "read": "旁车里的读法：甲占优。", "anchor": "fail：甲缺中锋", "story": "无",
             "default_note": "排 0 12；B 档 1/5，不生胆",
             "hole": "锚方·进攻·价内", "consistency": "中性", "unknowable": "首发 21:30 出",
             "market": {"3": 70.2, "1": 17.6, "0": 12.2}, "crowd": "PM $59k，钱→甲",
             "c1": {"move": "定位球（兑现数缺）", "q3a": "✓ 乙能进球", "fav": "甲近 6 场零封 1 次"},
             "d1": {"cell": "B65–79·fav·价内·weak·结构", "layer": "档×洞位", "n": 28,
                    "open": "23/3/2", "hot_pct": 82, "p1": 74, "diff": 8}},
            {**ROWS[1], "read": "旁车里的读法：两队接近。", "load": "丙周中踢了欧战，休 2.8 天"}]
    (z / f"{ISSUE}-packet.md").write_text(md, encoding="utf-8")
    (z / f"{ISSUE}-packet.json").write_text(
        json.dumps({**PACKET, "rows": rows, **({"results": results} if results else {})},
                   ensure_ascii=False), "utf-8")
    (z / f"{ISSUE}-counter-matrix.md").write_text(MATRIX, encoding="utf-8")
    (z / f"{ISSUE}-structure-align.md").write_text(ALIGN, encoding="utf-8")
    (z / f"{ISSUE}-dead-align.md").write_text(DEAD, encoding="utf-8")
    (z / f"{ISSUE}-team-load.json").write_text(json.dumps({"rows": [
        {"key": f"{ISSUE}-1", "home_load": {"rest_days": 5, "matches_14d": 2},
         "away_load": {"rest_days": 2, "matches_14d": 4}}]}), encoding="utf-8")
    (z / f"{ISSUE}-research-m1.json").write_text(
        json.dumps(SLIM_RESEARCH, ensure_ascii=False), encoding="utf-8")
    return root


def _between(page, start, end):
    at = page.index(start)
    return page[at:page.index(end, at)]


def test_a_slim_packet_gets_its_cards_from_the_sidecar_and_the_machine_files(tmp_path):
    page = pp.render(pp.load(_slim(tmp_path), ISSUE))
    assert page.count('class="card"') == 2
    m1 = _between(page, 'id="m1"', 'id="m2"')
    for text in ("旁车里的读法：甲占优。", "fail：甲缺中锋", "锚方·进攻·价内",          # 1、2
                 "乙·弱·价内·定位球 → 1(18)", "崩塌故事：无", "一致性：中性",             # 3
                 "弱方固定招——定位球（兑现数缺）", "热门零封/失球——甲近 6 场零封 1 次",
                 '<span class="y">③ ✓</span>',                                            # 4
                 "甲队长停赛（机器底稿）", "不一致数：H1 1 · H2 0",                       # 5
                 "B65–79·fav·价内·weak·结构", "n=28", "热门开出 82% 对市场 74%（差 +8pp",  # 6
                 "26168-8 巴萨-比利亚雷",
                 "休息天数 主/客 5 / 2", "近 14 天场次 主/客 2 / 4",                      # 7
                 "PM $59k，钱→甲", "首发 21:30 出", "赛前看：甲谁打中锋",                 # 9、10
                 "研究摘要原文：甲占优。", "甲缺队长。", "乙全员可用。", "甲压迫，乙反击。",  # 11
                 "甲早进球后控场", "客队·弱·定位球、反击", 'href="https://example.org/a"',
                 "captain is suspended", "甲周中踢了杯赛", "甲 90 分钟内没有领先", "Example",
                 'class="meters"', "（门槛 ", "补充考虑：没有跑。",                        # 12
                 "默认 31（排 0 12；B 档 1/5，不生胆）"):
        assert text in m1, text
    assert "丁门将复出" not in m1                           # 只取本场的矩阵
    assert m1.count("<dt>") == 13 and "<dt><b>8</b>平局判读</dt><dd>缺</dd>" in m1
    assert 'class="seg keep" style="flex:70.2"' in m1       # 卡头的市场价取旁车 market
    m2 = page[page.index('id="m2"'):]
    assert "旁车里的读法：两队接近。" in m2 and "丁门将复出（机器底稿）" in m2
    assert "丙周中踢了欧战，休 2.8 天" in m2 and "D 档不数条件" in m2
    assert "没有研究文件" in m2                             # 场 2 没有研究：取证写明缺什么


def test_what_the_author_wrote_in_a_card_wins_over_the_machine_copy(tmp_path):
    card = ('## 逐场卡\n\n<details id="m1"><summary><b>1 甲-乙</b>｜德甲｜'
            '市场 60.0/25.0/15.0</summary>'
            "\n\n**1 读法与默认动作**｜出包的人手写的读法。\n\n</details>\n\n")
    md = SLIM_MD[:SLIM_MD.index("## §3 桥")] + card + SLIM_MD[SLIM_MD.index("## §3 桥"):]
    m1 = _between(pp.render(pp.load(_slim(tmp_path, md=md), ISSUE)), 'id="m1"', 'id="m2"')
    assert "出包的人手写的读法。" in m1 and "旁车里的读法：甲占优。" not in m1
    assert 'style="flex:60.0"' in m1                        # 卡头写了价就用卡头的
    assert "甲队长停赛（机器底稿）" in m1 and m1.count("<dt>") == 13   # 没写的格照样补齐


def test_the_cross_match_tables_are_appended_once_from_the_machine_files(tmp_path):
    page = pp.render(pp.load(_slim(tmp_path), ISSUE))
    tail = page[page.index('id="tail"'):]
    assert "D&lt;45·none·价内·real·无" in tail and "口径：近 7 期 98 行。" in tail
    assert "丁门将复出" not in tail                         # 反证矩阵已在各场卡里，不再整份贴一遍
    md = SLIM_MD + "\n## 页尾 · 跨场原表\n\n#### §1d 结构对准表 · 26999\n\n出包的人贴的那一份。\n"
    page = pp.render(pp.load(_slim(tmp_path / "b", md=md), ISSUE))
    assert page.count("§1d 结构对准表") == 1 and "出包的人贴的那一份。" in page
    assert "口径：近 7 期 98 行。" in page                  # 没贴的那一张照样补


def test_the_result_strip_shows_what_opened_against_the_default_action(tmp_path):
    root = _slim(tmp_path)
    page = pp.render(pp.load(root, ISSUE))
    assert 'class="results"' in page and "赛果：未开奖" in page
    (root / "zucai" / "official-results.json").write_text(json.dumps({ISSUE: "0 1"}), "utf-8")
    strip = _between(pp.render(pp.load(root, ISSUE)), 'class="results"', "</section>")
    assert "赛果（官方开奖）" in strip and "默认动作盖住 0 / 1 场" in strip
    assert '<div class="rc miss"><span>1</span><b>0</b></div>' in strip       # 双 31 开了 0
    assert '<div class="rc skip"><span>2</span><b>1</b></div>' in strip       # 丢的场不计
    page = pp.render(pp.load(_slim(tmp_path / "b", results={"1": "3"}), ISSUE))
    strip = _between(page, 'class="results"', "</section>")
    assert "赛果（媒体赛报，官方未开奖）" in strip and "默认动作盖住 1 / 1 场" in strip
    assert '<div class="rc ok"><span>1</span><b>3</b></div>' in strip
    assert '<div class="rc wait"><span>2</span><b>·</b></div>' in strip


def test_sub_sections_like_1c_are_not_mistaken_for_the_decision_table(tmp_path):
    md = MD + "\n## §1c 反证矩阵 · 26999\n\n矩阵原文。\n\n## §1d 结构对准表\n\n对准原文。\n"
    root = _issue(tmp_path)
    (root / "zucai" / f"{ISSUE}-packet.md").write_text(md, encoding="utf-8")
    page = pp.render(pp.load(root, ISSUE))
    assert page.count('id="s1"') == 1 and page.count('id="s1x"') == 1
    assert page.count("14 场一览") == 1 and "矩阵原文。" in page and "对准原文。" in page


def test_board_reads_b_tier_licence_by_vetoes_from_26185(tmp_path):
    """2026-12-14 Jun：B/b 档没有否决项就可单（条数只展示）；有否决项的场在一览里点名。"""
    import copy

    root = _issue(tmp_path)
    packet = copy.deepcopy(PACKET)
    packet["rows"][0] |= {"k": 3, "marks": {"1": "✓", "2": "✓", "3": "✓", "4": "?", "5": "✗"}}
    (root / "zucai" / f"{ISSUE}-packet.json").write_text(json.dumps(packet, ensure_ascii=False),
                                                         "utf-8")
    legs = root / "zucai" / f"{ISSUE}-legs-base.json"

    def leg(**kw):
        legs.write_text(json.dumps({"legs": {"1": {
            "anchor_integrity": "pass", "license_questions": {"q5_no_rotation_window": True},
            **kw}}}), "utf-8")
        return pp.render(pp.load(root, ISSUE))

    page = leg()
    board = page[page.index('id="s1"'):page.index('id="s1x"')]
    assert "本期许可单 1 条" in board and "没有否决项" in board
    assert 'class="rd rd-licensed"' in board
    page = leg(anchor_integrity="fail")
    board = page[page.index('id="s1"'):page.index('id="s1x"')]
    assert "本期许可单 0 条" in board and "有否决项的 B/b 场：1" in board
    assert 'class="rd rd-veto"' in board
    packet["rows"][0] |= {"tier": "b", "edge_down": True}          # 边线场按低一档：b → C，不读
    (root / "zucai" / f"{ISSUE}-packet.json").write_text(json.dumps(packet, ensure_ascii=False),
                                                         "utf-8")
    assert 'class="rd rd-' not in pp.render(pp.load(root, ISSUE))


# ---------- 洞卡（2026-12-12 Jun 拍板固定成页首默认格式） ----------

def _hole_issue(tmp_path, rows):
    root = _issue(tmp_path)
    doc = {**PACKET, "rows": rows}
    path = root / "zucai" / f"{ISSUE}-packet.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return root


def test_the_hole_card_sits_on_top_and_the_full_packet_stays_below_as_the_base(tmp_path):
    page = pp.render(pp.load(_issue(tmp_path), ISSUE))
    hole = _between(page, 'id="hole"', 'id="base"')
    assert page.index('id="hole"') < page.index('id="base"') < page.index('id="s0"')
    assert page.index('id="base"') < page.index('id="m1"')
    for title in ("价内的洞不改票", "未价的洞只往弱方加一面，不翻单", "B/b 档没有否决项才单",
                  "热门带", "排平的双约四分之一会死在平局"):
        assert title in hole, title
    assert hole.count('<tr class') == 2 and '<a href="#hole">洞卡</a>' in page
    # 底稿一段不少：原来那些测试里查的正文都还在
    for text in ("机器默认空仓。", "甲明显占优。", "桥还没有走。", "59.4"):
        assert text in page[page.index('id="base"'):], text
    # 夹具的行里没有 hole 与 card.gaps：写「缺」，不补
    assert "洞在 <b>缺</b>" in hole and "：缺</div>" in hole
    assert "双 31，排客胜（12.2），不单（否决：研究缺（锚方/预警核不了））" in hole and "丢" in hole
    assert "本期标热门带的场：1。" in hole


def test_the_hole_card_reads_side_price_and_path_from_the_row_fields(tmp_path):
    rows = [
        {**ROWS[0], "default": "31", "hole": "锚方·门将加中卫·未价（主胜价已掉 5.7 个点）",
         "flip": "乙·真实·未价·定位球 → 0(12)", "flags": ["洞未价"],
         "card": {"gaps": "甲门将手术、另缺三人；乙只缺一人。"}},
        {**ROWS[1], "hole": "弱方·中卫·价内",
         "card": {"gaps": "丁缺后腰；丙中卫停赛；另有一人待定。"}},
    ]
    page = pp.render(pp.load(_hole_issue(tmp_path, rows), ISSUE))
    hole = _between(page, 'id="hole"', 'id="base"')
    one, two = hole.split('<td class="hc-no"')[1:3]
    assert "洞在 <b>锚方·门将加中卫</b>" in one and '<b class="hc-un">未价</b>' in one
    assert '<b>甲</b>（锚方）<span class="hc-at">洞</span>：甲门将手术、另缺三人' in one
    assert "<b>乙</b>（弱方）：乙只缺一人。" in one
    assert "→ <b>0 客胜</b>" in one and "洞卡读法：双 30（与默认分家，Jun 定）" in one
    assert "未价 1 场（1 甲）" in hole and "1：默认 31 → 洞卡 30" in hole
    # 价内的洞：不出洞卡读法；按队名归句，认不出的句子放「另」，不硬归
    assert "价内" in two and "洞卡读法" not in two
    assert "<b>丁</b>（弱方）" in two and "另：另有一人待定。" in two
    assert "（胜负彩" not in two and ">丢<" in two


def test_the_hole_card_rule_adds_one_face_and_never_flips_a_single():
    from nutmeg.decision.packet_hole_card import card_reading, hole_parts

    p = [62.0, 20.0, 18.0]
    row = {"hole": "锚方·中卫·未价", "flip": "乙·真实·未价·反击 → 0(18)"}
    assert card_reading({**row, "default": "3"}, p) == "30"          # 单只加一面
    assert card_reading({**row, "default": "31"}, p) == "30"         # 双留最大面，换成路径的面
    assert card_reading({**row, "default": "30"}, p) is None         # 已盖住
    assert card_reading({**row, "default": "丢"}, p) is None
    assert card_reading({**row, "hole": "锚方·中卫·价内", "default": "3"}, p) is None
    assert card_reading({**row, "hole": "弱方·中卫·未价", "default": "3"}, p) is None
    assert card_reading({**row, "default": "3"}, None) is None
    assert hole_parts("锚方·后腰·价内（Van Dijk 一项未价）") == {
        "side": "锚方", "who": None, "unit": "后腰", "priced": "价内", "note": "Van Dijk 一项未价"}
    assert hole_parts("无洞（切尔西缺中锋）")["side"] == "无洞"
    assert hole_parts(None)["side"] is None
    # 26184 见过的写法：无/无新洞带价态、无带括号、第一段写主队或队名
    assert hole_parts("无新洞·价内") == {
        "side": "无洞", "who": None, "unit": None, "priced": "价内", "note": None}
    assert hole_parts("无·价内")["side"] == "无洞"
    assert hole_parts("无（考文垂缺两名中锋）")["note"] == "考文垂缺两名中锋"
    assert hole_parts("主队·防线·价内") == {
        "side": None, "who": "主队", "unit": "防线", "priced": "价内", "note": None}
    assert hole_parts("米兰·中场插上·价内")["who"] == "米兰"


def test_a_hole_named_by_team_marks_that_team_and_no_hole_rows_are_counted_once(tmp_path):
    rows = [{**ROWS[0], "hole": "客队·中卫·价内", "card": {"gaps": "甲缺一人；乙缺两人。"}},
            {**ROWS[1], "hole": "无新洞·价内", "card": {"gaps": "丙齐；丁齐。"}}]
    page = pp.render(pp.load(_hole_issue(tmp_path, rows), ISSUE))
    hole = _between(page, 'id="hole"', 'id="base"')
    one, two = hole.split('<td class="hc-no"')[1:3]
    assert "洞在 <b>客队·中卫</b>" in one and "缺·" not in one
    assert '<b>乙</b>（弱方）<span class="hc-at">洞</span>' in one
    assert '<b>甲</b>（锚方）：' in one
    assert "洞在 <b>无洞</b>" in two and "hc-at" not in two
    assert "价内 1 场、未价 0 场、无洞 1 场。" in hole


# ---------- 首页四块（2026-12-14 Jun 拍板） ----------

def _save(root, doc):
    path = root / "zucai" / f"{ISSUE}-packet.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")

def _ref(root):
    reports = root / "reports"
    reports.mkdir(exist_ok=True)
    (reports / "2026-12-14-shape-difficulty-summary.json").write_text(json.dumps({
        "sample": {"from": "26035", "to": "26184", "n": 3},
        "log_p9": {"a": -9.0, "b": -1.0, "c": 0.0},
        "fit": {"intercept": 3.0, "slope": -1.0, "resid_sd": 1.0}, "terciles": [-6.0, -0.5],
        "shapes": {"R-1单8双": {"kind": "plain", "channel": "renjiu", "mult": 1, "singles": 1,
                                "doubles": 8, "packs": 0, "hits": 7, "n": 150, "roi": 0.1,
                                "roi_ex_top": -0.3}}}, ensure_ascii=False), "utf-8")


def test_the_front_page_runs_difficulty_pick_hole_card_shapes_then_the_base(tmp_path):
    root = _issue(tmp_path)
    page = pp.render(pp.load(root, ISSUE))
    at = [page.index(f'id="{x}"') for x in ("difficulty", "pick", "hole", "shapes", "base", "s0")]
    assert at == sorted(at)
    front = page[:page.index('id="base"')]
    assert "空仓" not in front                                     # 不再用空仓作结论词
    assert "难度说明奖金量级和命中频率；版型建议照细档回测的事前判据给，判据不过就不换形。" in front
    assert "细档：缺" not in front               # 价不够 9 场时不出细档那一句
    # 旁车没有 pick：写缺；夹具只有两场有价、没有参考文件：P9 与分位写缺
    assert "缺：旁车没有 pick 字段" in _between(page, 'id="pick"', 'id="hole"')
    assert "价不够 9 场，P9 算不出" in _between(page, 'id="difficulty"', 'id="pick"')
    assert "nB 1" in front and "nD 1" in front
    shapes = _between(page, 'id="shapes"', 'id="base"')
    assert "参考文件缺" in shapes and "主形" in shapes
    assert '<a href="#difficulty">难度</a>' in page and '<a href="#draw">平局</a>' in page


def test_difficulty_reads_the_reference_and_shapes_carry_their_record(tmp_path, monkeypatch):
    from nutmeg.decision import packet_front

    root = _issue(tmp_path)
    _ref(root)
    doc = json.loads((root / "zucai" / f"{ISSUE}-packet.json").read_text("utf-8"))
    doc["main_shape"]["faces"] = {"1": "3"} | {str(n): "31" for n in range(2, 10)}
    _save(root, doc)
    board = [{"3": 0.6, "1": 0.25, "0": 0.15}] * 14
    monkeypatch.setattr(packet_front, "board_of", lambda *a, **k: {"board": board, "source": "测"})
    page = pp.render(pp.load(root, ISSUE))
    diff = _between(page, 'id="difficulty"', 'id="pick"')
    assert f"{0.6 ** 9 * 100:.2f}%" in diff and "不高于今天的占 33%" in diff
    assert "落在<b>中</b>段" in diff
    import math
    assert f"¥{math.exp(3.0 - math.log(0.6 ** 9)):,.0f}" in diff
    shapes = _between(page, 'id="shapes"', 'id="base"')
    assert "R-1单8双" in shapes and "7/150" in shapes and "+10%" in shapes and "-30%" in shapes


def test_the_pick_renders_from_the_sidecar_and_names_its_deviations(tmp_path):
    root = _issue(tmp_path)
    doc = json.loads((root / "zucai" / f"{ISSUE}-packet.json").read_text("utf-8"))
    doc["rows"][0]["market"] = {"3": 70.0, "1": 18.0, "0": 12.0}
    doc["pick"] = {"label": "测试票", "faces": {"1": "30"}, "price": 4, "p": 0.82,
                   "summary": "甲稳，防一手乙", "deviations": [
                       {"no": "1", "face": "30", "reason": "乙反击快", "prediction": "乙进球"}]}
    _save(root, doc)
    pick = _between(pp.render(pp.load(root, ISSUE)), 'id="pick"', 'id="hole"')
    for text in ("甲稳，防一手乙", "测试票", "¥4", "82.00%", "乙反击快", "乙进球", "骨架 31",
                 'class="cell double dev"', "pick.faces 要写任九 9 场或胜负彩 14 场"):
        assert text in pick, text


def test_the_draw_read_table_shows_the_final_read_or_the_machine_draft(tmp_path):
    root = _issue(tmp_path)
    doc = json.loads((root / "zucai" / f"{ISSUE}-packet.json").read_text("utf-8"))
    doc["rows"][0]["draw_read"] = {"tier": "最像平", "reason": "研究说两边都踢不开"}
    _save(root, doc)
    page = pp.render(pp.load(root, ISSUE))
    draw = _between(page, 'id="draw"', "</section>")
    assert "<b>最像平</b><div>研究说两边都踢不开</div>" in draw and "机器草稿：" in draw
    assert "<b>缺</b>" in draw and "定稿 1/2 场" in draw
    m1 = _between(page, 'id="m1"', 'id="m2"')
    assert "<dt><b>8</b>平局判读</dt>" in m1 and "研究说两边都踢不开" in m1


# ---------- 合并展示（2026-12-14 Jun 定） ----------

def test_cards_and_board_show_the_merged_lines_and_history(tmp_path):
    import copy

    root = _issue(tmp_path)
    packet = copy.deepcopy(PACKET)
    packet["rows"][0]["flags"] = ["热门带 F10", "锚方fail", "F20 洞在热门"]
    (root / "zucai" / f"{ISSUE}-packet.json").write_text(json.dumps(packet, ensure_ascii=False),
                                                         "utf-8")
    page = pp.render(pp.load(root, ISSUE))
    assert page.count('class="merged"') == len(PACKET["rows"])
    assert "本期各档决策项分布" in page and "同档历史：缺" in page
    hist = {"kind": "tier-decision-merged-history", "first": 26152, "last": 26182, "issues": 31,
            "rows": 432, "tiers": {}}
    path = pp.history_path(root, ISSUE)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(hist), "utf-8")
    page = pp.render(pp.load(root, ISSUE))
    assert "样本 26152–26182" in page
    assert '<span class="tag">热门带 F10</span>' in page
    assert '<span class="tag">锚方fail</span>' not in page
    assert '<span class="tag">F20 洞在热门</span>' not in page


# ---------- 2026-12-15：细档版型建议、推荐票必填、翻车两步 ----------

def test_difficulty_shows_the_fine_band_ladder_and_its_advice(tmp_path, monkeypatch):
    from nutmeg.decision import packet_front

    root = _issue(tmp_path)
    _ref(root)
    path = root / "reports" / "2026-12-14-shape-difficulty-summary.json"
    ref = json.loads(path.read_text("utf-8"))
    item = lambda r, name: {  # noqa: E731
        "rank": r, "name": name, "n": 21, "pct": [0, 50], "p9": [0.001, 0.01], "nine_all": [0, 21],
        "prize_med": 3000, "prize_q": [1000, 9000], "big": 5,
        "shapes": {"R-2单7双": {"hits": 2, "n": 21, "roi_ex_top": -0.5, "med_prize": 300}},
        "advice": {"main": "R-2单7双", "switched": False, "mult": None, "sfc": None,
                   "sfc_hits": {"S-14单0双(¥2·14场单式)": 0},
                   "sfc_exp": {"S-14单0双(¥2·14场单式)": 0.01},
                   "analysis": "高" if r == 1 else "低", "pred_prize": 5000}}
    ref["bands"] = {"cuts": [-3.0], "items": [item(1, "难"), item(2, "易")],
                    "rules": {"switch": "判据甲", "mult": "判据乙", "sfc": "判据丙",
                              "analysis": "判据丁"},
                    "oos": {"first": ["1", "2"], "second": ["3", "4"],
                            "by_band": {"roi": -0.5, "roi_ex_top": -0.6},
                            "fixed": {"roi": -0.5, "roi_ex_top": -0.6}}}
    path.write_text(json.dumps(ref, ensure_ascii=False), "utf-8")
    board = [{"3": 0.6, "1": 0.25, "0": 0.15}] * 14
    monkeypatch.setattr(packet_front, "board_of", lambda *a, **k: {"board": board, "source": "测"})
    page = pp.render(pp.load(root, ISSUE))
    diff = _between(page, 'id="difficulty"', 'id="pick"')
    assert "细档：第 1/2 档「难」" in diff and "本档版型建议" in diff and "不倍投" in diff
    assert '<tr class="on"><td>1 难</td>' in diff and "判据甲" in diff and "不越帽" in diff
    # 推荐票位缺：醒目标缺，说明机械形不能顶替
    pick = _between(page, 'id="pick"', 'id="hole"')
    assert 'class="pk-missing"' in pick and "机械默认形" in pick


def test_the_pick_shows_its_why_the_band_and_a_mechanical_twin(tmp_path, monkeypatch):
    root = _issue(tmp_path)
    doc = json.loads((root / "zucai" / f"{ISSUE}-packet.json").read_text("utf-8"))
    doc["rows"][0]["market"] = {"3": 70.0, "1": 18.0, "0": 12.0}
    doc["main_shape"]["faces"] = {"1": "31"}
    doc["pick"] = {"label": "测试票", "faces": {"1": "31"}, "price": 4, "p": 0.82,
                   "summary": "甲稳", "why": "难段，洞在弱方"}
    _save(root, doc)
    pick = _between(pp.render(pp.load(root, ISSUE)), 'id="pick"', 'id="hole"')
    assert "为什么是这一套</b>：难段，洞在弱方" in pick and "与字典主形同面" in pick
    doc["pick"].pop("why")
    _save(root, doc)
    pick = _between(pp.render(pp.load(root, ISSUE)), 'id="pick"', 'id="hole"')
    assert "缺：pick.why" in pick


def test_cards_carry_the_two_step_fatigue_read_from_the_ledger(tmp_path, before_tiers):
    root = _issue(tmp_path)
    z = root / "zucai"
    (z / f"{ISSUE}-team-load.json").write_text(json.dumps({"rows": {"1": {
        "key": f"{ISSUE}-1", "home_load": {"rest_days": 3, "matches_14d": 4},
        "away_load": {"rest_days": 6, "matches_14d": 2}}}}), "utf-8")
    (z / f"{ISSUE}-legs-base.json").write_text(json.dumps({"legs": {"1": {
        "fair": {"home": 0.7, "draw": 0.18, "away": 0.12},
        "license_questions": {"q3a_opponent_scores": True},
        "strength_balance": {"underdog_path": {"side": "away", "exists": True, "strength": "real",
                                               "routes": ["快速反击"]}}}}}), "utf-8")
    view = pp.load(root, ISSUE)
    assert view["load_rows"]["1"]["home_load"]["rest_days"] == 3      # 台账 rows 是字典也读得到
    page = pp.render(view)
    m1 = _between(page, 'id="m1"', 'id="m2"')
    assert "翻车两步" in m1 and "两步成立" in m1 and "短休 3 天" in m1
    board = page[page.index('id="s1"'):page.index('id="s1x"')]
    assert "疲劳两步·高×高" in board
    hole = _between(page, 'id="hole"', 'id="shapes"')
    assert "翻车两步成立" in hole


def test_two_step_with_missing_inputs_reads_missing_not_none(tmp_path, before_tiers):
    """12-15 晚：热门只有一条信号（短休）、研究没写上一场 → 可能两步成立但缺数据：卡上写「缺」
    并写明缺哪一项，一览一个不标红的「疲劳两步 缺」，洞卡一行小字；不写「热门不疲劳」也不写
    「只成立一步」。"""
    root = _issue(tmp_path)
    z = root / "zucai"
    (z / f"{ISSUE}-team-load.json").write_text(json.dumps({"rows": {"1": {
        "key": f"{ISSUE}-1", "home_load": {"rest_days": 3, "matches_14d": 2},
        "away_load": {"rest_days": 4, "matches_14d": 2}}}}), "utf-8")
    (z / f"{ISSUE}-legs-base.json").write_text(json.dumps({"legs": {"1": {
        "fair": {"home": 0.7, "draw": 0.18, "away": 0.12},
        "license_questions": {"q3a_opponent_scores": True},
        "strength_balance": {"underdog_path": {"side": "away", "exists": True, "strength": "real",
                                               "routes": ["快速反击"]}}}}}), "utf-8")
    page = pp.render(pp.load(root, ISSUE))
    m1 = _between(page, 'id="m1"', 'id="m2"')
    assert "翻车两步：缺（判不了）" in m1 and "研究上一场" in m1
    assert "热门不疲劳" not in m1 and "只成立一步" not in m1
    board = page[page.index('id="s1"'):page.index('id="s1x"')]
    assert "疲劳两步 缺" in board and "疲劳两步·高" not in board
    hole = _between(page, 'id="hole"', 'id="shapes"')
    assert "翻车两步 缺（缺" in hole and "翻车两步成立" not in hole


def test_cards_carry_the_folded_situation_card_and_nearest_matches(tmp_path, before_tiers):
    """④ 系统一局面卡（影子）：每场一格折叠，标明影子；有样本表就列最像的 k 场；写不出的场写缺。"""
    root = _slim(tmp_path)
    z = root / "zucai"
    (z / f"{ISSUE}-team-load.json").write_text(json.dumps({"rows": {"1": {
        "key": f"{ISSUE}-1", "home_load": {"rest_days": 3, "matches_14d": 4},
        "away_load": {"rest_days": 6, "matches_14d": 2}}}}), "utf-8")
    samples = tmp_path / "samples.jsonl"
    fair = {"3": 0.80, "1": 0.13, "0": 0.07}
    samples.write_text("\n".join(json.dumps({
        "key": f"h{i}", "match_id": f"h{i}", "date": f"2026-11-{10 + i:02d}",
        "kickoff": f"2026-11-{10 + i:02d}T20:00:00+08:00", "home": f"H{i}", "away": f"A{i}",
        "competition": "德甲", "price_read_time": {"fair": fair},
        "research": {"prospective": True, "anchor_integrity": "fail"},
        "result": {"face": "3" if i % 2 else "1"}}) for i in range(6)), encoding="utf-8")
    (z / f"{ISSUE}-research-m1.json").write_text(json.dumps(
        {**SLIM_RESEARCH, "anchor_integrity": "fail"}, ensure_ascii=False), encoding="utf-8")
    from nutmeg.decision import packet_situ
    view = pp.load(root, ISSUE)
    view["situ"] = packet_situ.load(root, {no: s for no, s in view["research"].items()},
                                    "2026-11-28", samples=samples, scores=tmp_path / "none.json")
    page = pp.render(view)
    m1 = _between(page, 'id="m1"', 'id="m2"')
    assert "局面卡与最像的历史场（影子）" in m1 and "details class='sec situ'" in m1
    assert "影子 · 只展示，不当第二个证据" in m1 and "锚方 fail" in m1
    assert "同档 A 候选 6 场" in m1 and "没有回测过" in m1
    m2 = page[page.index('id="m2"'):]
    assert "局面卡与最像的历史场（影子）" in m2 and "缺（这一场没有研究文件" in m2
    board = page[page.index('id="s1"'):page.index('id="s1x"')]
    assert "局面 1" in board                               # 一览只多一个小标签


def test_situation_card_shows_the_gate_and_an_old_gate_correction_switched_off():
    from nutmeg.decision import packet_situ

    card = {"situations": {"anchor_fail": True}, "fair_c": {"3": 0.5, "1": 0.3, "0": 0.2},
            "fav": "3", "kickoff": "2026-12-19T20:00:00+08:00", "_source": "现算",
            "model": {"dir": "s1-situ-2026-12-14", "cutoff": "2026-12-14"},
            "predictions": {"fav_win": {"mode": "market", "mode_fit": "situations", "base": 0.5,
                                        "calib": 0.0, "situ": 0.0, "adj": 0.0, "p": 0.5,
                                        "contrib": {}}}}
    entry = {"card": card, "near": None, "reads": {}}
    got = packet_situ.render_item(entry)
    assert "照市场（模型原为局面修正，没过现行门）" in got
    assert "95% 区间整体好于市场" in got and "Jun 2026-12-15" in got
    assert packet_situ.adjusted(entry) == []
    assert "局面修正" not in packet_situ.board_tag(entry)


# ---------- 2026-12-17：翻车一格每场都有读数（只改展示，不动热门线） ----------

def _s1_card(fair):
    from nutmeg.decision import match_types as mt

    return mt.classify(fair, at="2026-12-17T09:00:00+08:00")


def _types():
    from nutmeg.decision import match_types as mt

    return [{"id": t.id, "name": t.name, "axis": t.axis, "flag_at": t.flag_at} for t in mt.TYPES]


def _upset_cell(card):
    cells = pp._meters(card, _types(), cell="td")
    return cells[:cells.index("</td>") + 5]


def test_upset_cell_keeps_the_score_and_the_line_for_a_hot_favourite():
    card = _s1_card({"3": 0.62, "1": 0.22, "0": 0.16})
    cell = _upset_cell(card)
    assert 'class="tick"' in cell and "小热门不胜" not in cell
    assert f'<span class="mv">{card["probs"]["upset"] * 100:.0f}</span>' in cell
    note = pp._s1_note({"types": _types()}, card, {})
    assert f"翻车 {card['probs']['upset'] * 100:.0f}%（门槛 39）" in note


def test_upset_cell_reads_the_mild_miss_for_a_45_to_57_favourite_without_a_line():
    card = _s1_card({"3": 0.551, "1": 0.25, "0": 0.199})
    assert card["probs"]["upset"] == 0 and "upset" not in card["flagged"]      # 类型表照旧
    cell = _upset_cell(card)
    v = f'{card["probs"]["mild_miss"] * 100:.0f}'
    assert 'class="mt mild"' in cell and 'class="tick"' not in cell and " on" not in cell
    assert f'<span class="mv">{v}</span>' in cell and "小热门不胜" in cell
    note = pp._s1_note({"types": _types()}, card, {})
    assert f"小热门不胜 {v}%（热门 45%–57%，不设门槛、不算点到）" in note and "点到：没有" in note


def test_upset_cell_names_a_match_with_no_45_side_and_missing_price_stays_missing():
    card = _s1_card({"3": 0.38, "1": 0.30, "0": 0.32})
    cell = _upset_cell(card)
    assert "无 ≥45% 热门" in cell and "—" not in cell
    assert "翻车：无 ≥45% 热门" in pp._s1_note({"types": _types()}, card, {})
    missing = _s1_card(None)
    assert '<span class="mv">缺</span>' in _upset_cell(missing)


# ---------- 2026-12-17：弱方取胜和翻车格并排（只改展示） ----------

def _dog_cell(card):
    cells = pp._meters(card, _types(), cell="td").split("</td>")
    return cells[1] + "</td>"                       # 紧挨翻车格（第一格）


def test_dog_cell_sits_next_to_upset_and_reads_the_card_number():
    card = _s1_card({"3": 0.62, "1": 0.22, "0": 0.16})
    v = card["probs"]["dog_win"]
    assert 0 < v < card["probs"]["upset"]                     # 翻车含平，弱方取胜只算输的那一半
    cell = _dog_cell(card)
    assert 'class="mt dog"' in cell and 'class="tick"' not in cell
    assert f'<span class="mv">{v * 100:.0f}</span>' in cell
    note = pp._s1_note({"types": _types()}, card, {})
    assert f"弱方取胜 {v * 100:.0f}%（只算输球那一半，不设门槛、不算点到）" in note
    assert "dog_win" not in card["flagged"]


def test_dog_cell_says_none_when_no_side_is_under_30_and_missing_when_card_lacks_it():
    even = _s1_card({"3": 0.36, "1": 0.30, "0": 0.34})
    assert even["probs"]["dog_win"] == 0
    cell = _dog_cell(even)
    assert "无 &lt;30% 的一方" in cell and '<span class="mv">0</span>' not in cell
    assert "弱方取胜：无 <30% 的一方" in pp._s1_note({"types": _types()}, even, {})
    old = _s1_card({"3": 0.62, "1": 0.22, "0": 0.16})
    old["probs"].pop("dog_win")                               # 旧卡没有这个数
    assert '<span class="mv">缺</span>' in _dog_cell(old)
    assert "弱方取胜：缺" in pp._s1_note({"types": _types()}, old, {})
    assert '<span class="mv">缺</span>' in _dog_cell(_s1_card(None))
