# ruff: noqa: E501
"""预审四道门（旁车 `final.gates`，2026-12-20 Jun「缩成一行」）：刹车帽生效时定稿块下一行、明细默认折叠；没生效时
展开；没写的期页面不变；`gates_errors` 只在写了时核结构。"""
import json

from nutmeg.decision import final_review as fr
from nutmeg.decision import packet_final as pf
from nutmeg.decision import packet_page as pp
from tests.decision.test_final_review import _final, _rows
from tests.decision.test_packet_page import ISSUE, PACKET, _issue

GATES = {"at": "2026-12-20 11:25", "brake": True, "source": "fable/d1220/preview_set_main.txt",
         "rows": [{"gate": "承诺", "pass": False, "where": "场 14 单 0"},
                  {"gate": "共享裸单", "pass": False, "where": "场 3、14 两张同押"},
                  {"gate": "同场共排", "pass": True, "where": ""},
                  {"gate": "张数上限", "pass": False, "where": "第二张 +0.00pp <script>x</script>"}]}


def test_brake_on_folds_the_detail_behind_one_line():
    out = pf.render_gates({"gates": GATES})
    line = out[:out.index("<details")]
    assert "预审四道门：3 道不过——共享裸单（场 3、14 两张同押）；张数上限（第二张 +0.00pp &lt;script&gt;x&lt;/script&gt;）；承诺（场 14 单 0）；照实记，不拦票。" in line
    assert "<table" not in line and '<details class="fn-gates"><summary>四道门明细（2026-12-20 11:25，fable/d1220/preview_set_main.txt）（点开看）</summary>' in out
    assert 'fn-gates" open' not in out and "<script>" not in out
    body = out.split("<tbody>")[1]
    assert [body.index(g) for g in fr.GATES] == sorted(body.index(g) for g in fr.GATES)       # 按固定顺序
    assert body.count("<b>不过</b>") == 3 and body.count("<td>过</td>") == 1
    for word in ("建议", "空仓"):
        assert word not in out


def test_brake_off_shows_the_table_and_missing_field_changes_nothing():
    out = pf.render_gates({"gates": {**GATES, "brake": False}})
    assert "<details" not in out and "<table" in out and "3 道不过" in out
    passed = {**GATES, "rows": [{"gate": g, "pass": True} for g in fr.GATES]}
    assert "预审四道门：4 道都过，照实记，不拦票。" in pf.render_gates({"gates": passed})
    assert pf.render_gates({}) == "" and pf.render_gates({"gates": "x"}) == ""


def test_page_puts_the_line_inside_the_final_block(tmp_path):
    root = _issue(tmp_path)
    final = {"sfc": {"faces": {"1": "31", "2": "310"}, "p": 0.1, "why": "示例"},
             "renjiu": {"skeleton": "D0", "tickets": [], "why": ""}, "conflicts": [], "rulings": {},
             "t1": [], "jqc": {"missing": "没取到"}}
    path = root / "zucai" / f"{ISSUE}-packet.json"
    path.write_text(json.dumps({**PACKET, "final": final}, ensure_ascii=False), "utf-8")
    before = pp.render(pp.load(root, ISSUE))
    assert 'id="gates"' not in before and "四道门" not in before                     # 没写：页面不变
    path.write_text(json.dumps({**PACKET, "final": {**final, "gates": GATES}}, ensure_ascii=False), "utf-8")
    page = pp.render(pp.load(root, ISSUE))
    at = [page.index(x) for x in ('id="final"', 'id="gates"', 'id="rulings"')]
    assert at == sorted(at)


def test_gates_errors_only_when_written(tmp_path):
    assert fr.gates_errors(None) == []
    assert fr.gates_errors(GATES) == []
    tools = tmp_path / f"{ISSUE}-tools" / "fable" / "d1220"
    assert fr.gates_errors(GATES, zucai_dir=tmp_path, issue=ISSUE) == [
        f"final.gates.source 找不到文件 fable/d1220/preview_set_main.txt（相对 {ISSUE}-tools/ 或 zucai 目录）"]
    tools.mkdir(parents=True)
    (tools / "preview_set_main.txt").write_text("ok", "utf-8")
    assert fr.gates_errors(GATES, zucai_dir=tmp_path, issue=ISSUE) == []
    bad = {"brake": "是", "source": "", "rows": [{"gate": "共享裸单", "pass": "否"}, {"gate": "V1", "pass": False},
                                                 {"gate": "承诺", "pass": False, "where": ""}]}
    assert fr.gates_errors(bad) == [
        "final.gates.brake 只能是 true/false（刹车帽生效没有）", "final.gates.source 要写 preview-set 的输出文件",
        "final.gates 第 1 行 pass 只能是 true/false", "final.gates 第 2 行 gate 只能是 共享裸单/同场共排/张数上限/承诺",
        "final.gates 第 2 行不过，要写 where（破在哪一格）", "final.gates 第 3 行不过，要写 where（破在哪一格）", "final.gates 要四道门各一行：共享裸单、同场共排、张数上限、承诺"]
    assert fr.gates_errors([]) == ["final.gates 要写 {at, brake, source, rows: [{gate, pass, where}]}（没有就别写这个字段）"]
    rows = _rows()
    good = _final(rows, gates=GATES)
    assert not [x for x in fr.validate(good, {"rows": rows, "final": good}, "26188") if "gates" in x]
    worse = _final(rows, gates={**GATES, "brake": None})
    assert [x for x in fr.validate(worse, {"rows": rows, "final": worse}, "26188") if "gates" in x] == [
        "final.gates.brake 只能是 true/false（刹车帽生效没有）"]
