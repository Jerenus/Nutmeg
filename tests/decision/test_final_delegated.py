# ruff: noqa: E501
"""终审裁决认「代裁」（2026-12-19：Jun 15:55 委托替他裁掉 26187 剩下的条目，旁车 `final.rulings` 带
`by: "nutmeg-delegated"`）：页面标「代裁」、清单顶上一行总数；`final.ruling` 与复盘「Jun 裁决对」只算 Jun
亲裁（`by` 缺或 jun），代裁另记 `final.ruling_delegated`、复盘另起一行；`validate` 不认识的 `by` 报错。"""
import json

from nutmeg.decision import final_retro, packet_final
from nutmeg.decision import final_review as fr
from nutmeg.decision import issue_tallies as it
from tests.decision.test_final_retro import RESULTS, _setup
from tests.decision.test_final_review import _covered, _final, _rows

#   开奖 RESULTS = "3 1 0 3 3 3 1 3 0 3 3 3 3 3"：场 2 开 1、场 3 开 0、场 7 开 1、场 9 开 0


def _conflict(key, no, a_face, b_face, lean="a"):
    return {"key": key, "kind": "x", "no": no, "a": "a", "a_basis": "p", "b": "b", "b_basis": "q",
            "lean": lean, "impact": "-", "source": "模型", "a_face": a_face, "b_face": b_face}


def _mixed(rows):
    """四条可核两面的冲突：一条不写 by（Jun）、一条 by=jun、两条代裁；外加一条没裁。"""
    final = _covered(_final(rows), rows)
    final["conflicts"] += [
        _conflict("j:none", "2", "3", "31"),      # 开 1：b 对
        _conflict("j:jun", "3", "30", "31"),      # 开 0：a 对
        _conflict("d:7", "7", "3", "31"),         # 开 1：b 对
        _conflict("d:9", "9", "30", "31"),        # 开 0：a 对
        _conflict("u:4", "4", "3", "31"),         # 没裁
    ]
    final["rulings"] = {
        "j:none": {"pick": "b"},                                   # 对
        "j:jun": {"pick": "a", "by": "jun"},                       # 对
        "d:7": {"pick": "a", "by": "nutmeg-delegated"},            # 错
        "d:9": {"pick": "a", "by": "nutmeg-delegated"},            # 对
    }
    return final


def test_validate_knows_by_and_rejects_unknown_values():
    rows = _rows()
    final = _mixed(rows)
    errs = [x for x in fr.validate(final, {"rows": rows, "final": final}, "26187") if "rulings" in x]
    assert errs == []
    final["rulings"]["d:7"]["by"] = "someone"
    errs = [x for x in fr.validate(final, {"rows": rows, "final": final}, "26187") if "rulings" in x]
    assert errs == ["final.rulings d:7 的 by 只能是 jun/nutmeg-delegated 或不写（不写＝Jun 亲裁），现为 'someone'"]


def test_page_labels_delegated_rulings_and_counts_them_on_top():
    rows = _rows()
    final = _mixed(rows)
    html = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    assert html.count("代裁 <b>a</b>") == 2
    assert html.count("Jun 裁 <b>") == 2
    n_unruled = len(final["conflicts"]) - 4
    assert f"Jun 亲裁 2、代裁 2、未裁 {n_unruled}" in html
    # 没有代裁的期：不出总数行，折叠块摘要只写条数
    for r in final["rulings"].values():
        r.pop("by", None)
    plain = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    assert "代裁" not in plain and "Jun 亲裁" not in plain and plain.count("Jun 裁 <b>") == 4


def test_ruled_items_fold_behind_the_unruled_ones():
    """2026-12-19：已裁的（亲裁、代裁）默认收进折叠块，摘要写条数；未裁的展开、排在折叠块前；合计行照旧。"""
    rows = _rows()
    final = _mixed(rows)
    html = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    n_unruled = len(final["conflicts"]) - 4
    assert '<details class="fn-ruled"><summary>已裁 4 条：Jun 亲裁 2、代裁 2（点开看）</summary>' in html
    assert "<details class=\"fn-ruled\" open" not in html                       # 默认收起
    fold = html.index('<details class="fn-ruled">')
    assert html.index("未裁 " + str(n_unruled)) < html.index("fn-unruled") < fold   # 合计行 → 未裁表 → 折叠块
    assert html.count("fn-unruled") == n_unruled and html.rindex("fn-unruled") < fold
    assert html.index("代裁 <b>a</b>") > fold and html.index("Jun 裁 <b>") > fold
    # 全部已裁：只剩合计行和折叠块，没有展开的表
    for c in final["conflicts"]:
        final["rulings"].setdefault(c["key"], {"pick": "a", "by": "nutmeg-delegated"})
    html = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    n = len(final["conflicts"])
    head = html[:html.index('<details class="fn-ruled">')]
    assert "<table" not in head and "fn-unruled" not in html
    assert f"Jun 亲裁 2、代裁 {n - 2}、未裁 0" in head
    # 2026-12-20：代裁里只有两面票面不同的（d:7、d:9、u:4）留在已裁块，其余（机械冲突没写两面）进附录
    assert "<summary>已裁 5 条：Jun 亲裁 2、代裁 3（点开看）</summary>" in html
    assert f"<summary>附录：代裁，票面相同 {n - 5} 条" in html
    # 没有代裁：摘要只写条数
    for r in final["rulings"].values():
        r["by"] = "jun"
    html = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    assert f"<summary>已裁 {n} 条（点开看）</summary>" in html and "代裁" not in html


def test_tallies_count_jun_and_delegated_rulings_apart(tmp_path):
    rows = _rows()
    final = _mixed(rows)
    z = tmp_path / "zucai"
    z.mkdir()
    (z / "26187-packet.json").write_text(json.dumps({"rows": rows, "final": final}, ensure_ascii=False), "utf-8")
    (z / "official-results.json").write_text(json.dumps({"26187": RESULTS}), "utf-8")
    got = {r["counter"]: r for r in it.mechanical(z, "26187")}
    assert (got["final.ruling"]["hits"], got["final.ruling"]["total"]) == (2, 2)              # 场 2 31 活、场 3 30 活
    assert (got["final.ruling_delegated"]["hits"], got["final.ruling_delegated"]["total"]) == (1, 2)  # 场 7 3 死、场 9 30 活
    assert got["final.lean"]["total"] == 5                         # 倾向照旧数全部可核两面
    assert it.COUNTERS.get("final.ruling_delegated")
    # 没有代裁：final.ruling 照旧把全部裁决数进去，代裁一行是空的
    for r in final["rulings"].values():
        r.pop("by", None)
    (z / "26187-packet.json").write_text(json.dumps({"rows": rows, "final": final}, ensure_ascii=False), "utf-8")
    got = {r["counter"]: r for r in it.mechanical(z, "26187")}
    assert got["final.ruling"]["total"] == 4 and got["final.ruling_delegated"]["total"] == 0


def test_retro_scores_jun_and_delegated_rulings_side_by_side(tmp_path):
    rows = _rows()
    z, _ = _setup(tmp_path, _mixed(rows))
    text = "\n".join(final_retro.steps(z, "26187"))
    assert "Jun 裁决对 2（未裁、代裁的不算 Jun 裁决对）" in text
    assert "其中代裁 2 条：代裁对 1" in text
    assert "| d:7 | 7 | a | a（代裁） |" in text and "| j:jun | 3 | a | a |" in text


def test_list_keeps_only_ticket_moving_items_and_folds_the_rest_into_an_appendix():
    """2026-12-20 Jun「人裁清单只列动票面的」：未裁、亲裁照列；代裁只列两面票面不同或结构题（`shape: true`、
    机械骨架）；其余收进默认折叠的附录。合计行的数不因折叠而变；有代裁的期，未裁写「待 Jun 裁（暂按倾向出票）」。"""
    rows = _rows()
    final = _mixed(rows)
    final["conflicts"] += [
        _conflict("d:same", "5", "31", "13"),                                   # 同一面（字符集相同）→ 附录
        _conflict("d:none", "6", None, None),                                   # 没写两面 → 附录
        {**_conflict("d:shape", "-", None, None), "shape": True},               # 结构题 → 清单
        {**_conflict("m:skeleton:-", "-", None, None), "kind": "skeleton"},     # 机械骨架 → 清单
        _conflict("j:same", "8", "3", "3"),                                     # 亲裁，票面相同也照列
    ]
    final["rulings"].update({k: {"pick": "a", "by": "nutmeg-delegated"} for k in ("d:same", "d:none", "d:shape", "m:skeleton:-")})
    final["rulings"]["j:same"] = {"pick": "a", "by": "jun"}
    html = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    n = len(final["conflicts"])
    n_del = sum(1 for r in final["rulings"].values() if r.get("by") == "nutmeg-delegated")
    n_jun = len(final["rulings"]) - n_del
    assert f"Jun 亲裁 {n_jun}、代裁 {n_del}、未裁 {n - n_jun - n_del}" in html          # 合计行照旧
    ruled = html.index('<details class="fn-ruled">')
    appx = html.index('<details class="fn-ruled fn-appx">')
    n_appx = n_del - 4                                                                  # d:7、d:9、d:shape、骨架留在清单
    assert ruled < appx and f"<summary>已裁 {n_jun + 4} 条：Jun 亲裁 {n_jun}、代裁 4（点开看）</summary>" in html
    assert f"<summary>附录：代裁，票面相同 {n_appx} 条（两种读法写出的票一样，只留痕；点开看）</summary>" in html
    assert 'fn-appx" open' not in html
    tail = html[appx:]
    assert tail.count("<tr><td>") == n_appx and "代裁 <b>a</b>" in tail
    keep = html[ruled:appx]
    for key_no in ("<tr><td>-</td><td>x<", "<tr><td>8</td>", "<tr><td>7</td>", "<tr><td>9</td>"):
        assert key_no in keep
    assert "<tr><td>5</td>" not in keep and "<tr><td>6</td>" not in keep
    # 留给 Jun 的条目：有代裁的期写「待 Jun 裁（暂按倾向出票）」，展开在最前
    head = html[:ruled]
    assert '<span class="fn-unruled">待 Jun 裁</span>（暂按倾向出票）' in head and "未裁</span>" not in html
    # 没有代裁的旧期：照旧「未裁（按倾向出票）」，没有附录
    final["rulings"] = {k: {"pick": "a"} for k in ("j:none", "j:jun")}
    old = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    assert '<span class="fn-unruled">未裁</span>（按倾向出票）' in old and "待 Jun 裁" not in old and "fn-appx" not in old


def test_shape_flag_is_optional_and_must_be_bool():
    rows = _rows()
    final = _mixed(rows)
    final["conflicts"].append({**_conflict("x:gates", "-", None, None), "shape": True})
    assert not [x for x in fr.validate(final, {"rows": rows, "final": final}, "26188") if "shape" in x]
    final["conflicts"][-1]["shape"] = "是"
    n = len(final["conflicts"])
    assert [x for x in fr.validate(final, {"rows": rows, "final": final}, "26188") if "shape" in x] == [
        f"final.conflicts 第 {n} 项 shape 只能是 true/false（结构题标记，可不写）"]
    assert fr.moves_ticket({"a_face": "310", "b_face": "30"}) and not fr.moves_ticket({"a_face": "31", "b_face": "13"})
    assert not fr.moves_ticket({"a_face": "3"}) and fr.moves_ticket({"kind": "draft_versions"})
