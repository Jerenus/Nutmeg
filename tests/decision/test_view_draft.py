"""14 场看法稿（Jun 2026-12-14）：读 draft.json 的研究处方；包要留倾向面；逐期记账；
票形只留五形。"""
import json

from typer.testing import CliRunner

from nutmeg.decision import issue_tallies as it
from nutmeg.decision import packet_page as pp
from nutmeg.decision import view_draft
from nutmeg.decision.packet_doc import check_delivery
from nutmeg.interfaces.cli import app
from tests.decision.test_packet_page import ISSUE, _between
from tests.decision.test_packet_page import _issue as _page_issue

runner = CliRunner()
MKT = {"home": 0.6, "draw": 0.25, "away": 0.15}
# 场 1 单 3、场 2 双 31、场 3 包，其余 11 场单 3
FACES = {"1": "3", "2": "31", "3": "310", **{str(n): "3" for n in range(4, 15)}}


def _draft(faces=FACES, *, candidates=()):
    return {"prescription": {"faces": faces, "sfc_stake_yuan": 12,
                             "shape": {"singles": 12, "doubles": 1, "fulls": 1}},
            "legs": {no: {"market": MKT, "belief": MKT} for no in faces},
            "candidates": list(candidates)}


def test_the_view_comes_from_the_prescription_and_prices_at_market():
    doc = view_draft.of_draft(_draft())
    assert doc["counts"] == {"single": 12, "double": 1, "full": 1}
    assert doc["sfc_yuan"] == 12
    assert abs(doc["p"] - 0.6 ** 12 * 0.85 * 1.0) < 1e-12        # 单 0.6、双 31 0.85、包 1
    assert view_draft.of_draft({"prescription": {}}) is None
    assert view_draft.of_draft({"prescription": {"faces": {"1": "01"}}})["faces"] == {"1": "10"}


def test_labels_write_the_lean_of_a_full_cover_or_say_it_is_missing():
    assert view_draft.label("3") == "单 3"
    assert view_draft.label("10") == "双 10"
    assert view_draft.label("310", {"full_lean": "1"}) == "包（倾向 1）"
    assert view_draft.label("310", {}) == "包（倾向 缺）"
    assert view_draft.label("310", {"full_lean": "31"}) == "包（倾向 缺）"


def test_a_full_cover_needs_a_lean_and_a_reason_from_26185_only():
    doc = view_draft.of_draft(_draft())
    assert view_draft.errors(doc, {}, "26184") == []                      # 旧期不追溯
    missing = view_draft.errors(doc, {}, "26185")
    assert len(missing) == 1 and "场 3" in missing[0] and "full_lean" in missing[0]
    ok = {"3": {"full_lean": "0", "full_why": "两队都缺中轴，读不出谁占上风"}}
    assert view_draft.errors(doc, ok, "26185") == []
    bad = {"3": {"full_lean": "30", "full_why": ""}}
    got = view_draft.errors(doc, bad, "26184")                            # 写了就照核格式
    assert any("只能是 3 / 1 / 0" in x for x in got) and any("full_why" in x for x in got)
    assert view_draft.errors(None, {}, "26185")                           # 没处方要报
    assert view_draft.errors(None, {}, "26184") == []


def test_packet_check_reports_a_missing_lean_and_stops_asking_for_an_alternative(tmp_path):
    z = tmp_path / "zucai"
    z.mkdir()
    (z / "26185-draft.json").write_text(json.dumps(_draft()), "utf-8")
    (z / "26185-packet.json").write_text(json.dumps({"issue": "26185", "rows": []}), "utf-8")
    errors = check_delivery(tmp_path, "26185")["errors"]
    assert any(e.startswith("看法稿：场 3") for e in errors)
    assert "缺替代参考票" not in errors                                  # 26185 起没有替代
    (z / "26184-packet.json").write_text(json.dumps({"issue": "26184", "rows": []}), "utf-8")
    old = check_delivery(tmp_path, "26184")["errors"]
    assert "缺替代参考票" in old and not any(e.startswith("看法稿") for e in old)


def _tally_issue(z, issue, results, rows=()):
    z.mkdir(parents=True, exist_ok=True)
    (z / "official-results.json").write_text(json.dumps({issue: results}), "utf-8")
    (z / f"{issue}-draft.json").write_text(json.dumps(_draft(candidates=[
        {"label": "初稿", "channel": "renjiu", "faces": {str(n): "3" for n in range(1, 10)}},
        {"label": "参考·丢光C档形", "channel": "renjiu",
         "faces": {str(n): "3" for n in range(1, 10)}}])), "utf-8")
    (z / f"{issue}-packet.json").write_text(json.dumps({"rows": list(rows)}), "utf-8")


def test_the_view_is_counted_each_issue_with_its_market_expectation(tmp_path):
    # 场 1 单 3 开 0（错）、场 2 双 31 开 1（对）、场 3 包开 1、场 14 作废；其余单 3 开 3
    _tally_issue(tmp_path, "26185", "0 1 1 3 3 3 3 3 3 3 3 3 3 *",
                 rows=[{"no": "3", "full_lean": "1", "full_why": "看不透"}])
    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26185")}
    single, double = got["view.single"], got["view.double"]
    assert (single["hits"], single["total"]) == (10, 11)                 # 场 14 作废不计
    assert abs(single["expected"] - 0.6 * 11) < 1e-9
    assert (double["hits"], double["total"]) == (1, 1) and double["expected"] == 0.85
    assert (got["view.full"]["hits"], got["view.full"]["total"]) == (1, 13)
    lean = got["view.full_lean"]
    assert (lean["hits"], lean["total"], lean["expected"]) == (1, 1, 0.25)
    assert "shape.drop_c" not in got and "shape.d0" in got


def test_an_old_issue_without_a_lean_records_it_as_missing_not_made_up(tmp_path):
    _tally_issue(tmp_path, "26170", "3 1 1 3 3 3 3 3 3 3 3 3 3 3")
    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26170")}
    assert got["view.full_lean"]["hits"] is None
    assert "倾向面缺（旧期没写，不编）" in got["view.full_lean"]["note"]


def test_rerunning_the_tally_keeps_the_retired_drop_c_history_and_only_can_backfill(tmp_path):
    ledger = tmp_path / "t.jsonl"
    old = it.record("26170", "shape.drop_c", hits=1, total=1, note="历史")
    it.upsert(ledger, old, it.record("26170", "licence5.k1", hits=0, total=1, note="旧"))
    _tally_issue(tmp_path / "z", "26170", "3 1 1 3 3 3 3 3 3 3 3 3 3 3")
    r = runner.invoke(app, ["retro", "tally", "auto", "--issue", "26170", "--only", "view.",
                            "--zucai-dir", str(tmp_path / "z"), "--ledger", str(ledger)])
    assert r.exit_code == 0, r.output
    rows = {(x["issue"], x["counter"]): x for x in it.load(ledger)}
    assert ("26170", "view.single") in rows and ("26170", "shape.d0") not in rows   # 只写 view.
    assert rows[("26170", "licence5.k1")]["note"] == "旧"                           # 别族不动
    r = runner.invoke(app, ["retro", "tally", "auto", "--issue", "26170",
                            "--zucai-dir", str(tmp_path / "z"), "--ledger", str(ledger)])
    assert r.exit_code == 0, r.output
    rows = {(x["issue"], x["counter"]): x for x in it.load(ledger)}
    assert rows[("26170", "shape.drop_c")]["note"] == "历史"                       # 退役项不清
    assert ("26170", "licence5.k1") not in rows                     # 整期重算照旧清机械族
    show = it.render(it.load(ledger), counter="view.single")
    assert "市场预期 7.2（60%）" in show and "命中 100%" in show


def test_tally_keys_list_the_view_counters():
    r = runner.invoke(app, ["retro", "tally", "keys"])
    assert r.exit_code == 0
    for key in ("view.single", "view.double", "view.full", "view.full_lean"):
        assert key in r.output


# ---------- 报告页 ----------

def _page_root(tmp_path, *, alternatives=(), lean=None):
    root = _page_issue(tmp_path)
    z = root / "zucai"
    faces = {"1": "31", "2": "310"}
    cands = [{"label": "初稿", "channel": "renjiu", "faces": {"1": "3"}, "stake_yuan": 2,
              "p_all": 0.6},
             {"label": "刹车档", "channel": "renjiu", "faces": {"1": "3"}, "stake_yuan": 2,
              "p_all": 0.6},
             {"label": "初稿", "channel": "shengfucai", "faces": {"1": "3", "2": "310"},
              "stake_yuan": 6, "p_all": 0.6},
             {"label": "参考·白防线形", "channel": "renjiu", "faces": {"1": "31"},
              "stake_yuan": 4, "p_all": 0.85}]
    (z / f"{ISSUE}-draft.json").write_text(json.dumps({
        "prescription": {"faces": faces, "sfc_stake_yuan": 6},
        "legs": {no: {"market": MKT} for no in faces}, "candidates": cands}), "utf-8")
    doc = json.loads((z / f"{ISSUE}-packet.json").read_text("utf-8"))
    doc["alternatives"] = list(alternatives)
    if lean:
        doc["rows"][1] |= {"full_lean": lean, "full_why": "两队都看不清"}
    (z / f"{ISSUE}-packet.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return root


def test_the_shapes_table_keeps_only_the_five_shapes(tmp_path):
    root = _page_root(tmp_path, alternatives=[
        {"label": "3单6双（单 8、12、9）", "role": "替代", "channel": "renjiu",
         "faces": {"1": "3"}, "price": 128, "p": 0.05},
        {"label": "丢光 C 档形", "role": "丢光C档", "faces": {"1": "3"}, "price": 18, "p": 0.04},
        {"label": "帽内 max-P", "role": "参考", "faces": {"1": "310"}, "price": 648, "p": 0.2},
        {"label": "初稿（原价）", "role": "参考", "channel": "renjiu", "faces": {"1": "31"},
         "price": 768, "p": 0.1}])
    page = pp.render(pp.load(root, ISSUE))
    shapes = _between(page, 'id="shapes"', 'id="base"')
    for slot in ("① 14 场看法稿", "② 初稿 D0", "③ 胜负彩初稿", "④ 字典主形", "⑤ 白防线形"):
        assert slot in shapes
    assert "3单6双（单 8" not in shapes and "帽内 max-P</b>" not in shapes and "¥648" not in shapes
    assert "初稿（原价） · 缺 · 取自旁车" in shapes                           # 旁车列了用旁车的
    assert "取自draft.json「参考·白防线形」" in shapes                       # 没列从 draft.json 补
    assert "不是票，不回测" in shapes and "¥6（胜负彩全买）" in shapes
    assert "0单1双1包（14 场）" in shapes


def test_the_d0_slot_switches_to_the_brake_draft_when_the_brake_is_on(tmp_path):
    from nutmeg.decision import packet_front

    root = _page_root(tmp_path)
    view = pp.load(root, ISSUE)
    assert packet_front.five_shapes(view)[1]["shape"]["src"] == "draft.json「初稿」"
    view["brake"] = {"slip_yuan": 400, "issue_yuan": 800, "reason": "测"}
    assert packet_front.five_shapes(view)[1]["shape"]["src"] == "draft.json「刹车档」"


def test_the_standing_cap_of_512_is_not_a_brake(tmp_path):
    """26188、26189 有 Jun 的另裁、没有减半，页面仍写「刹车生效」：26190 起单票上限
    低于 ¥512 才算刹车；旧期重出不变。"""
    from nutmeg.decision import packet_front

    view = pp.load(_page_root(tmp_path), ISSUE)
    view["brake"] = {"slip_yuan": 512, "issue_yuan": 1024, "reason": "另裁"}
    assert packet_front.five_shapes(view)[1]["shape"]["src"] == "draft.json「初稿」"
    assert "刹车生效，初稿取刹车档" not in packet_front.render_shapes(view)
    view["brake"]["slip_yuan"] = 400
    assert "刹车生效，初稿取刹车档" in packet_front.render_shapes(view)
    view["issue"], view["brake"]["slip_yuan"] = "26189", 512
    assert packet_front._braked(view)


def test_board_decision_card_and_ticket_carry_the_view_marks(tmp_path):
    root = _page_root(tmp_path)
    page = pp.render(pp.load(root, ISSUE))
    board = _between(page, 'id="s1"', 'id="s1x"')
    assert "看法 双 31" in board and "看法 包（倾向 缺）" in board
    assert '<span class="dclook">看法 包（倾向 缺）</span>' in page
    ticket = _between(page, 'id="s2"', "</section>")
    assert "14 场看法稿（不计成本，只看不买）" in ticket and "倾 缺" in ticket
    root2 = _page_root(tmp_path / "b", lean="1")
    page2 = pp.render(pp.load(root2, ISSUE))
    assert "看法 包（倾向 1）" in page2 and "两队都看不清" in page2
