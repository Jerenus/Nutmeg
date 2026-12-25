# ruff: noqa: E501
"""首页换法表（旁车 `final.swaps`）与洞卡「和终审是否一致」一列（`final.hole_compare`），Jun 2026-12-25：
只照旁车排版；没写的期页面不变；`validate` 当可选字段，写了结构不对报错。"""
import copy
import json

from nutmeg.decision import final_review as fr
from nutmeg.decision import packet_page as pp
from nutmeg.decision import packet_swaps as ps
from tests.decision.test_final_review import _final, _rows
from tests.decision.test_packet_page import ISSUE, PACKET, _issue

SWAPS = {
    "at": "2026-12-25T14:37+08:00", "price": "概率按 14:34 的价", "tickets": ["任九", "胜负彩"],
    "notes": ["场 13 首发有变不临场改", "几条同时成立时任九的换法先做"],
    "rows": [
        {"no": "1", "when": "甲缺两名主力", "ask": False, "options": [
            {"changes": {"任九": "1 换 2:30", "胜负彩": "不动"}, "p": {"任九": 0.0747}, "any": 0.0978, "pact": "守"}]},
        {"no": "2", "when": "丙缺<主力>", "ask": True, "options": [
            {"name": "写法一", "changes": {"任九": "2:31", "胜负彩": "照原票"}, "p": {"任九": 0.064, "胜负彩": 0.0023},
             "any": 0.0904, "pact": "破", "pact_why": "场 8"},
            {"name": "写法二", "changes": {"任九": "2:31", "胜负彩": "2:10"}, "p": {"任九": 0.064}, "any": 0.0908, "pact": "守"}]},
        {"no": "2", "when": "丁不首发", "ask": False, "options": [
            {"changes": {"任九": "不动", "胜负彩": "不动"}, "any": None, "pact": "守"}]}]}
COMPARE = {"at": "2026-12-25T14:37+08:00", "note": "以终审为准。", "rows": [
    {"no": "1", "card": "锚方·中轴", "final": "主：中场停赛", "same": True},
    {"no": "2", "card": "无洞", "final": "客：功能洞", "same": False}]}
FINAL = {"sfc": {"faces": {"1": "31", "2": "310"}, "p": 0.1, "why": "示例"},
         "renjiu": {"skeleton": "D0", "tickets": [], "why": ""}, "conflicts": [], "rulings": {},
         "t2": [{"no": "1", "jun_read": "补平", "face": "30"}], "t3": [{"no": "2", "choice": "31"}],
         "jqc": {"missing": "没取到"}}


def _page(tmp_path, final, **over):
    root = tmp_path if (tmp_path / "zucai").exists() else _issue(tmp_path)
    (root / "zucai" / f"{ISSUE}-packet.json").write_text(
        json.dumps({**PACKET, **over, "final": final}, ensure_ascii=False), "utf-8")
    return pp.render(pp.load(root, ISSUE))


def test_swap_table_follows_the_tickets_and_marks_the_rows_that_need_jun(tmp_path):
    page = _page(tmp_path, {**FINAL, "swaps": SWAPS}, decisions=[])
    at = [page.index(x) for x in ("胜负彩定稿（14 场）", 'id="swaps"', "进球彩（只出分析）", 'id="rulings"')]
    assert at == sorted(at) and '<a href="#swaps">换法</a>' in page
    table = page.split('id="swaps"')[1].split("</table>")[0]
    assert table.count('<tr class="ask">') == 2 and table.count("先问 Jun，不自动换") == 1
    assert 'rowspan="2"' in table and "写法一" in table and "写法二" in table
    assert "任九 7.47%" in table and "9.78%" in table and "破（场 8）" in table and "丙缺&lt;主力&gt;" in table
    assert "场 13 首发有变不临场改" in page and "几条同时成立时任九的换法先做" in page


def test_decision_list_names_the_ask_rows_instead_of_saying_none(tmp_path):
    none = "这一期没有要你单独定的事"
    assert none in _page(tmp_path, FINAL, decisions=[])
    ask = _page(tmp_path, {**FINAL, "swaps": SWAPS}, decisions=[]).split('id="dc"')[1].split("<h2>每场四行</h2>")[0]
    assert none not in ask and "有 1 件，触发时才要你定" in ask and "丙缺&lt;主力&gt;，怎么换？" in ask
    assert "写法一" in ask and "写法二" in ask and "承诺破（场 8）" in ask and "甲缺两名主力" not in ask
    # 本来就有要定的事：原来的标题与条目照旧，触发时才定的排在后面
    both = _page(tmp_path, {**FINAL, "swaps": SWAPS}, decisions=[{"q": "先定这件？", "view": "倾向不改"}])
    assert "要你定的 1 件事" in both and both.index("先定这件？") < both.index("触发时才要你定")
    calm = {**SWAPS, "rows": [SWAPS["rows"][0]]}
    assert none in _page(tmp_path, {**FINAL, "swaps": calm}, decisions=[])


def test_hole_card_column_shows_which_hole_and_which_face_differ(tmp_path):
    page = _page(tmp_path, {**FINAL, "hole_compare": COMPARE}).split('id="hole"')[1].split("</section>")[0]
    assert "<th>和终审是否一致</th>" in page and page.count('data-l="和终审一致吗"') == 2
    assert "洞不一致 1 场（2）；面不一致 1 场（1）" in page and "以终审为准。" in page
    assert "洞：一致（主：中场停赛）" in page and "洞卡 无洞<br>终审 客：功能洞" in page
    # 场 1 默认 31、终审 T2 写 30：差在哪一面写出来；场 2 默认丢、没有胜负彩面：写缺，不猜
    assert "洞卡 31，终审 30：终审多客胜，终审少平" in page and "面：缺（洞卡 缺，终审 31）" in page


def test_pages_without_the_fields_do_not_change(tmp_path):
    page = _page(tmp_path, FINAL)
    for x in ("swaps", "首发变动时怎么换", "和终审是否一致", "触发时才要你定", ps.CSS):
        assert x not in page
    assert pp.render(pp.load(_issue(tmp_path / "old"), ISSUE))      # 没有 final 的旧包照出


def test_validate_treats_both_as_optional_and_checks_their_shape():
    rows = _rows()

    def errs(**over):
        good = _final(rows, **over)
        return [x for x in fr.validate(good, {"rows": rows, "final": good}, "26189") if "swaps" in x or "hole_compare" in x]

    assert errs() == [] and errs(swaps=SWAPS, hole_compare=COMPARE) == []
    bad = copy.deepcopy(SWAPS)
    bad["rows"][0]["ask"] = "也许"
    del bad["rows"][0]["options"][0]["changes"]["胜负彩"]
    bad["rows"][1]["options"][0] |= {"pact": "半守", "p": {"任九": 6.4}}
    assert errs(swaps=bad) == [
        "final.swaps 第 1 行 ask 只能是 true/false", "final.swaps 第 1 行 changes 要给每张票各写一句（任九、胜负彩）",
        "final.swaps 第 2 行 pact 只能是 守/破", "final.swaps 第 2 行 p、any 要写 0 到 1 的数，p 按票名写"]
    assert len(errs(swaps=[])) == 1 and len(errs(hole_compare={"rows": []})) == 1
    assert errs(hole_compare={"rows": [{"no": "3", "card": "", "final": "主", "same": True}]}) == [
        "final.hole_compare 第 1 行要写 no、card、final 与 same（true/false）"]
