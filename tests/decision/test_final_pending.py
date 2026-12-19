# ruff: noqa: E501
"""页首「停售前还要看的」（旁车 `final.pending`，26188 起）：排在人裁清单之后、洞卡之前；没写的期页面不变；
`validate` 当可选字段，结构不对报错。"""
import json

from nutmeg.decision import final_review as fr
from nutmeg.decision import packet_page as pp
from tests.decision.test_final_review import _final, _rows
from tests.decision.test_packet_page import ISSUE, PACKET, _issue

PENDING = {"at": "2026-12-19T16:30+08:00", "rule": "「否决」＝那一格的单不再成立；换不换由 Jun 定。",
           "rows": [{"no": "3", "what": "主队门将在不在", "when": "12-20 21:00", "before_close": True,
                     "veto": "门将缺 → 否决胜负彩单 3", "found": ""},
                    {"no": "5", "what": "后场四人去留", "when": "首发 23:30，停售前拿不到", "before_close": "部分",
                     "veto": "确认缺 → 否决单 0", "found": "没有官方确认"}]}


def test_pending_table_sits_between_rulings_and_hole_and_is_validated(tmp_path):
    root = _issue(tmp_path)
    final = {"sfc": {"faces": {"1": "31", "2": "310"}, "p": 0.1, "why": "示例"},
             "renjiu": {"skeleton": "D0", "tickets": [], "why": ""}, "conflicts": [], "rulings": {},
             "t1": [{"no": "1", "hole_side": "主", "hole_type": "防守", "catch": "不能", "catch_why": "q3a ✗"}],
             "jqc": {"missing": "没取到"}}
    path = root / "zucai" / f"{ISSUE}-packet.json"
    path.write_text(json.dumps({**PACKET, "final": final}, ensure_ascii=False), "utf-8")
    assert 'id="pending"' not in pp.render(pp.load(root, ISSUE))           # 没写 pending：页面不变
    path.write_text(json.dumps({**PACKET, "final": {**final, "pending": PENDING}}, ensure_ascii=False), "utf-8")
    page = pp.render(pp.load(root, ISSUE))
    at = [page.index(f'id="{x}"') for x in ("final", "rulings", "pending", "hole")]
    assert at == sorted(at)
    assert "停售前还要看的" in page and "门将缺 → 否决胜负彩单 3" in page and "（截至 2026-12-19T16:30+08:00）" in page
    assert "<td>能</td>" in page and "<td>部分</td>" in page and "没有官方确认" in page
    # validate：没写不报；写了结构不对报错
    rows = _rows()
    good = _final(rows, pending=PENDING)
    assert not [x for x in fr.validate(good, {"rows": rows, "final": good}, "26188") if "pending" in x]
    bad = _final(rows, pending={"rows": [{"no": "3", "what": "", "when": "x", "veto": "y", "before_close": "也许"}]})
    assert [x for x in fr.validate(bad, {"rows": rows, "final": bad}, "26188") if "pending" in x] == [
        "final.pending 第 1 行缺 what", "final.pending 第 1 行 before_close 只能是 true/false/\"部分\""]
    assert fr.pending_errors([]) == ["final.pending 要写 {at, rule, rows: [...]}，rows 至少一行（没有就别写这个字段）"]


def test_pending_cells_render_inline_markdown_and_stay_escaped():
    """表格单元格与底稿同一套行内转换：反引号→等宽、两个星号→加粗，不留原始记号；尖括号照样转义。"""
    from nutmeg.decision import packet_final as pf

    rows = [{"no": "4", "what": "看 `lineup` 里的 **门将**", "when": "**停售前拿不到**", "before_close": False,
             "veto": "缺 → 否决 `单 2`", "found": "<script>alert(1)</script> 与 <b>x</b> & `<i>`"}]
    out = pf.render_pending({"pending": {"at": "", "rule": "r", "rows": rows}})
    body = out.split("<tbody>")[1]
    assert "<code>lineup</code>" in body and "<strong>门将</strong>" in body
    assert "<strong>停售前拿不到</strong>" in body and "<code>单 2</code>" in body
    assert "`" not in body and "**" not in body
    assert "<script>" not in out and "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "&lt;b&gt;x&lt;/b&gt; &amp; <code>&lt;i&gt;</code>" in body
    assert "<td><b>拿不到</b></td>" in body                         # before_close 的固定标记照旧
