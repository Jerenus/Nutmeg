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
    # 2026-12-20：代裁按倾向裁的（d:7、d:9）进附录，已裁块只剩亲裁
    assert '<details class="fn-ruled"><summary>已裁 2 条：Jun 亲裁 2、代裁换面 0（点开看）</summary>' in html
    assert "<summary>附录：代裁，按倾向裁，没有换面 2 条" in html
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
    # 2026-12-20：代裁全按倾向裁，全部进附录；已裁块只剩亲裁
    assert "<summary>已裁 2 条：Jun 亲裁 2、代裁换面 0（点开看）</summary>" in html
    assert f"<summary>附录：代裁，按倾向裁，没有换面 {n - 2} 条" in html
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


def test_list_keeps_unruled_jun_and_swapped_delegated_only():
    """2026-12-20 Jun「再收：26188 留 8 条」：清单只留未裁、亲裁、代裁换了面（pick≠lean，条目没写 lean 的也留）；
    其余代裁——含写了两种票面但按倾向裁的、结构题——进默认折叠的附录，每条完整。合计行不变；有代裁的期，
    未裁写「待 Jun 裁（暂按倾向出票）」。"""
    rows = _rows()
    final = _mixed(rows)
    final["conflicts"] += [
        _conflict("d:swap", "5", "31", "30"),                                   # 代裁换面（pick b ≠ lean a）→ 清单
        {**_conflict("d:nolean", "6", None, None), "lean": None},               # 代裁、没写 lean → 清单
        _conflict("d:faces", "8", "3", "31"),                                   # 写了两面、按倾向裁 → 附录
        {**_conflict("m:skeleton:-", "-", None, None), "kind": "skeleton"},     # 结构题、按倾向裁 → 附录
        _conflict("j:same", "10", "3", "3", lean="b"),                          # 亲裁，按倾向也照列
    ]
    final["rulings"].update({"d:swap": {"pick": "b", "by": "nutmeg-delegated"},
                             "d:nolean": {"pick": "a", "by": "nutmeg-delegated"},
                             "d:faces": {"pick": "a", "by": "nutmeg-delegated"},
                             "m:skeleton:-": {"pick": "a", "by": "nutmeg-delegated"},
                             "j:same": {"pick": "b", "by": "jun"}})
    html = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    n = len(final["conflicts"])
    n_del = sum(1 for r in final["rulings"].values() if r.get("by") == "nutmeg-delegated")
    n_jun = len(final["rulings"]) - n_del
    assert f"Jun 亲裁 {n_jun}、代裁 {n_del}、未裁 {n - n_jun - n_del}" in html          # 合计行照旧
    ruled = html.index('<details class="fn-ruled">')
    appx = html.index('<details class="fn-ruled fn-appx">')
    n_appx = n_del - 2                                                                  # 只有 d:swap、d:nolean 留下
    assert ruled < appx and f"<summary>已裁 {n_jun + 2} 条：Jun 亲裁 {n_jun}、代裁换面 2（点开看）</summary>" in html
    assert f"<summary>附录：代裁，按倾向裁，没有换面 {n_appx} 条（每条照旧完整；点开看）</summary>" in html
    assert 'fn-appx" open' not in html
    keep, tail = html[ruled:appx], html[appx:]
    for no in ("5", "6", "10", "2", "3"):                                               # d:swap、d:nolean、j:same、j:none、j:jun
        assert f"<tr><td>{no}</td>" in keep
    assert "<tr><td>8</td>" not in keep and "<tr><td>-</td><td>skeleton" not in keep
    assert tail.count("<tr><td>") == n_appx and "<tr><td>8</td>" in tail and "<tr><td>-</td><td>skeleton" in tail
    assert "<b>a</b> a<div class=\"sub\">p</div>" in tail                                 # 附录里每条两种读法照旧完整
    head = html[:ruled]
    assert '<span class="fn-unruled">待 Jun 裁</span>（暂按倾向出票）' in head and "未裁</span>" not in html
    # 没有代裁的旧期：照旧「未裁（按倾向出票）」，没有附录
    final["rulings"] = {k: {"pick": "a"} for k in ("j:none", "j:jun")}
    old = packet_final.render_rulings({"packet": {"rows": rows, "final": final}, "legs": {}})
    assert '<span class="fn-unruled">未裁</span>（按倾向出票）' in old and "待 Jun 裁" not in old and "fn-appx" not in old
