"""分析包报告页·决策卡：最上面一屏先说要 Jun 定的事，再给每场同一格式的四行。只排版。"""
import json

from nutmeg.decision import packet_decisions as pd
from nutmeg.decision import packet_doc
from nutmeg.decision import packet_page as pp
from tests.decision.test_packet_page import ISSUE, PACKET, _issue

CARD_1 = {"power": "甲明显占优，乙三连败。", "gaps": "甲缺主力中锋。乙人员整齐。",
          "flip": "乙定位球。指向平 18，默认已盖。", "later": "甲首发 21:30 可见。"}
DECISION = {"q": "1 甲当单，还是放双？", "why": "条件五条过了一条。",
            "options": [{"label": "当单", "effect": "省一半的钱。"},
                        {"label": "放双 31", "effect": "多盖平局。"}],
            "view": "我的看法：放双。", "matches": ["1"]}


def _write(tmp_path, *, rows=None, decisions="skip", issue=ISSUE):
    root = _issue(tmp_path)
    doc = {**PACKET, "rows": rows if rows is not None else PACKET["rows"]}
    if decisions != "skip":
        doc["decisions"] = decisions
    (root / "zucai" / f"{issue}-packet.json").write_text(
        json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return root


def _page(root) -> str:
    return pp.render(pp.load(root, ISSUE))


def test_written_decisions_and_cards_come_first_in_the_same_shape_for_every_match(tmp_path):
    rows = [{**PACKET["rows"][0], "card": CARD_1}, {**PACKET["rows"][1], "sfc_default": "30"}]
    page = _page(_write(tmp_path, rows=rows, decisions=[DECISION]))
    assert page.index('id="s0"') < page.index('id="dc"') < page.index('id="s1"')
    card = page[page.index('id="dc"'):page.index('id="s1"')]
    # 要定的事：问题、两个选项各自的后果、看法
    assert "要你定的 1 件事" in card and "1 甲当单，还是放双？" in card
    assert "省一半的钱。" in card and "多盖平局。" in card and "我的看法：放双。" in card
    # 牵涉到的场带上「决定一」的标记
    assert card.count("决定一") == 2
    # 每场四行，标题固定
    for label in ("强弱", "缺口", "怎么翻", "还能等到"):
        assert card.count(f"<dt>{label}</dt>") == 2
    assert "甲明显占优，乙三连败。" in card and "甲首发 21:30 可见。" in card
    # 默认面涂黑：场 1 双 31 → 3、1 两格亮，0 不亮；排除面取自旁车
    one = card[card.index('id="dc1"'):card.index('id="dc2"')]
    assert one.count('class="bx on"') == 2 and 'aria-label="选 主胜、平"' in one
    assert "排客胜 12.2" in one and "B 档 · 1/5" in one
    # 丢的场不进九场，胜负彩的默认另列
    two = card[card.index('id="dc2"'):]
    assert "不进九场" in two and 'aria-label="选 主胜、客胜"' in two
    assert page.index("进九场的 1 场") < page.index("不进九场的 1 场")
    assert '<a href="#dc">决策卡</a>' in page


def test_a_match_without_a_written_card_is_assembled_from_what_the_sidecar_already_has(tmp_path):
    rows = [{**PACKET["rows"][0], "consistency": "同向（实力与状态都说甲）",
             "anchor": "pass：中轴齐", "hole": "无·价内"}, PACKET["rows"][1]]
    card = _page(_write(tmp_path, rows=rows, decisions=[]))
    card = card[card.index('id="dc"'):card.index('id="s1"')]
    assert "同向（实力与状态都说甲）" in card            # 强弱 ← 一致性
    assert "pass：中轴齐" in card and "无·价内" in card   # 缺口 ← 锚方 + 洞
    assert "乙·弱·价内·定位球 → 1(18)" in card           # 怎么翻 ← 翻车面
    assert "甲谁打中锋" in card and "首发 21:30，停售前能看到" in card
    assert "首发 00:30，停售后才出" in card
    assert "这一期没有要你单独定的事" in card            # decisions 写了空表＝明说没有


def test_without_written_decisions_the_page_lists_the_boundary_matches_by_rule(tmp_path):
    marks = {"1": "✗", "2": "✓", "3": "✓", "4": "?", "5": "✓"}
    rows = [{**PACKET["rows"][0], "k": 3, "marks": marks},
            {**PACKET["rows"][1], "default_note": "**分家**：研究第二面是客胜，死门留的是平"}]
    root = _write(tmp_path, rows=rows)
    # 26185 起 B/b 档看否决项：场 1 只因锚方 fail 一项否决
    (root / "zucai" / f"{ISSUE}-legs-base.json").write_text(json.dumps({"legs": {
        "1": {"anchor_integrity": "fail", "license_questions": {"q5_no_rotation_window": True}}}}),
        encoding="utf-8")
    card = _page(root)
    card = card[card.index('id="dc"'):card.index('id="s1"')]
    assert "机器按规则标出" in card
    assert "1 甲-乙 只因一项否决不单" in card and "锚方 fail" in card
    assert "2 丙-丁" in card and "分家" in card
    assert "我的看法" not in card                         # 机器不代写看法


def test_old_packets_without_the_new_fields_still_render(tmp_path):
    page = _page(_issue(tmp_path))
    assert 'id="dc"' in page and "强弱" in page          # 四行从已有字段拼，缺的写「旁车没写」
    assert "旁车没写" in page


def test_four_lines_and_decisions_are_validated_and_kept_short(tmp_path):
    long = "很长" * 60
    rows = [{**PACKET["rows"][0], "card": {**CARD_1, "power": long, "extra": "x"}},
            {**PACKET["rows"][1], "card": "不是对象"}]
    bad = [{"why": "没有问题"}, {**DECISION, "view": ""}, {**DECISION, "options": [{"label": "A"}]},
           {**DECISION, "matches": ["99"]}]
    got = packet_doc.load_packet(_write(tmp_path, rows=rows, decisions=bad), ISSUE)
    text = "\n".join(got["errors"])
    assert "场 1 决策卡 power 超过" in text and "场 1 决策卡多了 extra" in text
    assert "场 2 决策卡不是对象" in text
    assert "要定的事第 1 条缺问题" in text and "第 2 条缺「我的看法」" in text
    assert "第 3 条的选项要写 label 与 effect" in text and "第 4 条牵涉的场 99 不在表里" in text
    ok = packet_doc.load_packet(
        _write(tmp_path / "ok", rows=[{**PACKET["rows"][0], "card": CARD_1}, PACKET["rows"][1]],
               decisions=[DECISION]), ISSUE)
    assert ok["errors"] == [] and ok["decisions"] == [DECISION]


def test_delivery_requires_the_decision_card_from_the_first_issue_after_it_shipped(tmp_path):
    assert packet_doc.DECISION_CARD_FROM == 26177
    assert pd.missing_for_delivery({"rows": PACKET["rows"], "decisions": None}, "26176") == []
    missing = pd.missing_for_delivery({"rows": PACKET["rows"], "decisions": None}, "26177")
    assert "缺「要你定的事」" in missing[0] and any("场 1 缺决策卡四行" in m for m in missing)
    rows = [{**r, "card": CARD_1} for r in PACKET["rows"]]
    assert pd.missing_for_delivery({"rows": rows, "decisions": []}, "26177") == []


def _final_packet(issue, tickets):
    rows = [{**PACKET["rows"][0], "default": "31"},
            {**PACKET["rows"][1], "default": None, "sfc_default": "30"}]
    final = {"renjiu": {"tickets": tickets}, "sfc": {"faces": {"1": "10", "2": "3"}}}
    return {"issue": issue, "rows": rows, "decisions": [], "final": final}


def _split(packet):
    html = pd.render(packet, lambda no: {"name": f"场{no}", "p": (50.0, 30.0, 20.0)})
    return html, html[html.index('id="dc1"'):], html[html.index('id="dc2"'):]


def test_the_nine_follow_the_final_ticket_from_the_gated_issue():
    # 默认动作留场 1，定稿留场 2：分组、黑格、排除面都跟定稿走
    html, one, two = _split(_final_packet("26189", [{"label": "甲票", "faces": {"2": "0"}}]))
    assert html.index("进九场的 1 场") < html.index('id="dc2"') < html.index("不进九场的 1 场")
    assert html.index("不进九场的 1 场") < html.index('id="dc1"')
    two = two[:two.index("</article>")]
    assert 'aria-label="选 客胜"' in two and "排主胜 50.0、平 30.0" in two
    # 不进九场的画终审胜负彩的面，不画旁车默认的 31
    assert "不进九场" in one and 'aria-label="选 平、客胜"' in one and "排主胜 50.0" in one
    assert "按终审任九定稿分组" in html and "黑格是默认选的面" not in html


def test_several_final_nines_group_by_the_first_and_say_which():
    html, _, _ = _split(_final_packet("26189", [{"label": "主票", "faces": {"2": "310"}},
                                                {"label": "补票", "faces": {"1": "3"}}]))
    assert "任九定稿有 2 张，这里按第一张「主票」分组" in html
    assert html.index('id="dc2"') < html.index('id="dc1"')


def test_earlier_issues_and_packets_without_a_final_nine_keep_the_default_split():
    ticket = [{"label": "甲票", "faces": {"2": "0"}}]
    old = _split(_final_packet("26188", ticket))[0]
    bare = {k: v for k, v in _final_packet("26189", ticket).items() if k != "final"}
    empty = _final_packet("26189", [])
    assert old == _split(bare)[0] == _split(empty)[0]
    assert "黑格是默认选的面" in old and old.index('id="dc1"') < old.index('id="dc2"')
