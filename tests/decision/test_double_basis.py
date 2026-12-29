# ruff: noqa: E501
"""终审双选两处补强（Jun 2026-12-22，26189 起）：排掉的面要写依据（没有具体依据的进人裁清单、不许代裁），
预算放不下时按终审的收单顺序收（第二面最不活的先收）、机器序只展示与计数。"""
import copy

from nutmeg.decision import double_basis as db
from nutmeg.decision import final_review as fr
from nutmeg.decision import packet_final
from tests.decision.test_final_review import _covered, _final, _rows

ISSUE = "26189"
#            1  2  3  4  5  6  7  8  9  10 11 12 13 14
RESULTS = "3 1 0 3 3 3 1 3 0 3 3 3 3 3".split()


def _legs():
    legs = {str(n): {"fair": {"home": 0.6, "draw": 0.25, "away": 0.15}} for n in range(1, 15)}
    legs["9"]["fair"] = {"home": 0.75, "draw": 0.10, "away": 0.15}   # 场 9 平最便宜：机器先收它
    return legs


def _row(ticket, no, *, kind="具体", live="一般", cut=False):
    return {"ticket": ticket, "no": str(no), "face": "31", "drop": "0", "drop_kind": kind,
            "drop_basis": "弱方客场 8 战 1 胜（T1 路径薄）" if kind == "具体" else "只因为客是价格最小面",
            "second": "1", "second_live": live, "second_why": "两队都低产" if live != "不活" else "热门主场压着打",
            "cut": cut}


def _full():
    """胜负彩：判断是 31 的场 6–14（场 6 帽逼成单 3）；任九第 1 张 4–9 写 31。场 7 胜负彩排客没有具体依据。"""
    rows = _rows()
    for r in rows[:3]:
        r["default"] = "3"
    final = _final(rows)
    for r in final["t3"]:
        if r["no"] in "345":
            r["choice"] = "3"                              # 胜负彩场 1–5 写单 3，判断也是单，不是帽逼的
    final = _covered(final, rows)
    final["doubles"] = ([_row("sfc", 6, live="不活", cut=True), _row("sfc", 7, kind="无具体")]
                        + [_row("sfc", n, live="活" if n >= 12 else "一般") for n in range(8, 15)]
                        + [_row("rj1", n) for n in range(4, 10)])
    final["cut_order"] = {"sfc": ["6", "7", "8", "9", "10", "11", "12", "13", "14"],
                          "rj1": ["4", "5", "6", "7", "8", "9"]}
    final["conflicts"].append({"key": "nb:sfc:7", "kind": "排掉的面没有具体依据", "no": "7", "source": db.SOURCE,
                               "a": "维持 31", "a_basis": "价格", "b": "成包 310", "b_basis": "加回客",
                               "lean": "a", "impact": "256→384 注，¥512→¥768", "a_face": "31", "b_face": "310",
                               "reason": "留主平：主场强、客队低产；排客只因为它最便宜，说不出依据",
                               "hole": "洞在主（中卫停赛），对手不能抓（K1 ✗）"})
    return rows, final


def test_old_issues_and_missing_final_are_not_chased():
    rows, final = _full()
    assert db.check_lines({"rows": rows, "final": final}, "26188") == []
    assert db.check_lines({"rows": rows}, ISSUE) == []


def test_complete_doubles_pass_and_validate_accepts_the_new_source():
    rows, final = _full()
    assert db.check_lines({"rows": rows, "final": final}, ISSUE) == []
    errors = fr.validate(final, {"rows": rows, "final": final}, ISSUE)
    assert not [x for x in errors if "conflicts" in x or "source" in x], errors


def test_every_ticket_double_needs_a_row():
    rows, final = _full()
    final["doubles"] = [r for r in final["doubles"] if not (r["ticket"] == "rj1" and r["no"] == "5")]
    final["cut_order"]["rj1"].remove("5")
    lines = db.check_lines({"rows": rows, "final": final}, ISSUE)
    assert lines == ["final.doubles 缺 任九1 场 5（31）：排掉的面依据与第二面活不活"]


def test_field_format_and_ticket_consistency():
    rows, final = _full()
    final["doubles"][2] |= {"drop": "1", "drop_kind": "也许", "second_live": "很活"}
    final["doubles"][0]["cut"] = False                     # 票面场 6 是单 3，写成没收单 → 对不上
    lines = "\n".join(db.check_lines({"rows": rows, "final": final}, ISSUE))
    assert "胜负彩 场 8 drop 要写排掉的那一面（31 排掉的是 0）" in lines
    assert "drop_kind 只能是 具体/无具体" in lines and "second_live 只能是 活/一般/不活" in lines
    assert "胜负彩 场 6 票面是 3，按 cut=false 应是 31" in lines


def test_cut_order_must_put_the_least_live_second_face_first_and_cut_from_the_front():
    rows, final = _full()
    final["cut_order"]["sfc"] = ["12", "6", "7", "8", "9", "10", "11", "13", "14"]   # 活的排到最前
    lines = db.check_lines({"rows": rows, "final": final}, ISSUE)
    assert "final.cut_order.sfc 没按第二面最不活的排前（不活 → 一般 → 活）" in lines
    assert "胜负彩 收成单的格（6）不是收单顺序的前 1 格" in lines
    final["cut_order"]["sfc"] = ["6", "7"]
    assert any(x.startswith("final.cut_order.sfc 要把这张票的双") for x in
               db.check_lines({"rows": rows, "final": final}, ISSUE))


def test_no_basis_cells_go_to_jun_with_reason_and_hole_and_are_never_delegated():
    rows, final = _full()
    good = copy.deepcopy(final)
    final["conflicts"] = [c for c in final["conflicts"] if c["key"] != "nb:sfc:7"]
    lines = db.check_lines({"rows": rows, "final": final}, ISSUE)
    assert lines == ["胜负彩 场 7 排掉的面没有具体依据，要进人裁清单：key nb:sfc:7、source「排面无据」、写 reason（理由）与 hole（洞面）"]
    final = copy.deepcopy(good)
    final["conflicts"][-1].pop("hole")
    final["rulings"] = {"nb:sfc:7": {"pick": "a", "by": "nutmeg-delegated", "note": "按倾向"}}
    lines = db.check_lines({"rows": rows, "final": final}, ISSUE)
    assert "人裁清单 nb:sfc:7 缺 hole（洞面）" in lines
    assert "人裁清单 nb:sfc:7（排面无据）不许代裁：裁决的 by 不能是 nutmeg-delegated，交 Jun 裁" in lines
    # 帽逼成单的格不在票面上当双，不要求进清单
    final = copy.deepcopy(good)
    final["doubles"][0]["drop_kind"] = "无具体"
    assert db.check_lines({"rows": rows, "final": final}, ISSUE) == []


def test_machine_order_puts_the_cheapest_collapse_first():
    _, final = _full()
    order = db.machine_order(final, _legs())
    sfc = order["sfc"]
    assert sfc[0]["no"] == "9" and sfc[0]["keep"] == "3"                 # 场 9 平 10%：收单掉得最少
    assert sfc[0]["drop_pp"] < sfc[1]["drop_pp"] and len(sfc) == 9
    # 全对概率在「判断的票」上算：场 6 先还原成 31
    judged = {**db.tickets(final)["sfc"], "6": "31"}
    base = db.ticket_p(judged, db.fair_of(_legs()), sfc=True)
    after = db.ticket_p({**judged, "9": "3"}, db.fair_of(_legs()), sfc=True)
    assert abs(sfc[0]["drop_pp"] - (base - after) * 100) < 1e-9


def test_renjiu_over_nine_matches_uses_at_least_nine():
    fair = {str(n): {"home": 0.5, "draw": 0.3, "away": 0.2} for n in range(1, 11)}
    faces = {str(n): "3" for n in range(1, 11)}
    p = db.ticket_p(faces, fair, sfc=False)
    assert abs(p - (0.5 ** 10 + 10 * 0.5 ** 10)) < 1e-12


def test_tallies_split_the_two_kinds_and_compare_the_two_cut_orders():
    rows, final = _full()
    got = {r["counter"]: r for r in db.tallies(ISSUE, {"rows": rows, "final": final}, _legs(), RESULTS, source="auto：t")}
    assert db.tallies("26188", {"rows": rows, "final": final}, _legs(), RESULTS, source="x") == []
    # 没有具体依据：胜负彩场 7 排客、开平 → 排掉的面没开
    assert (got["dropbasis.none"]["hits"], got["dropbasis.none"]["total"]) == (0, 1)
    # 有具体依据：胜负彩 8–14 七格 + 任九 4–7 四格（8、9 与胜负彩同场同面不重计）；场 9 开客 → 排掉的面开了
    assert (got["dropbasis.concrete"]["hits"], got["dropbasis.concrete"]["total"]) == (1, 11)
    assert abs(got["dropbasis.concrete"]["expected"] - 11 * 0.15) < 1e-9
    assert (got["dropbasis.gap"]["hits"], got["dropbasis.gap"]["total"]) == (0, 14)
    # 帽逼成的单：胜负彩场 6 单 3、开主 → 对
    assert (got["cutorder.cut"]["hits"], got["cutorder.cut"]["total"]) == (1, 1)
    # 判断序收场 6（开主，单对）；机器序会收场 9（单主，开客 → 错）
    assert (got["cutorder.judge_only"]["hits"], got["cutorder.judge_only"]["total"]) == (1, 1)
    assert (got["cutorder.machine_only"]["hits"], got["cutorder.machine_only"]["total"]) == (0, 1)


def test_retro_lines_and_old_issue_silence():
    rows, final = _full()
    text = "\n".join(db.retro_lines({"rows": rows, "final": final}, _legs(), RESULTS, ISSUE))
    assert "双选排掉的面：有具体依据 11 格、排掉的面开出 1；没有具体依据 1 格、开出 0" in text
    assert "帽逼成的单 1 格（胜负彩场6）：单对 1；判断序与机器序不同的格：判断序收、机器序不收 1 格，1 对（胜负彩场6）；机器序会收、判断序没收 1 格，0 对（胜负彩场9）。" in text
    assert "| 胜负彩 | 7 | 主平 | 客 | 没有具体依据 | 否 | 平 | 没开 ✓ |" in text
    assert db.retro_lines({"rows": rows, "final": _final(rows)}, _legs(), RESULTS, "26188") == []
    assert "终审没写" in "\n".join(db.retro_lines({"rows": rows, "final": _final(rows)}, _legs(), RESULTS, ISSUE))


def test_page_shows_reason_and_hole_and_the_cut_order_table():
    rows, final = _full()
    view = {"issue": ISSUE, "packet": {"rows": rows, "final": final}, "legs": _legs()}
    html = packet_final.render_rulings(view)
    assert "<b>理由</b> 留主平：主场强、客队低产" in html and "<b>洞面</b> 洞在主（中卫停赛），对手不能抓（K1 ✗）" in html
    table = db.render_html(view)
    assert "收单顺序" in table and "<b>收成单 3</b>（帽逼单）" in table
    assert "机器序不收这格" in table and "机器序会收这格" in table
    # 洞面没写时取 T1 标记并注明
    c = dict(final["conflicts"][-1])
    c.pop("hole")
    assert db.conflict_extra(c, final)[1] == "缺（取 T1：洞在主，对手能抓）"
    # 旧期（没有 doubles）：不显示；26189 起没写：一行「缺」
    old = {"issue": "26188", "packet": {"rows": rows, "final": _final(rows)}, "legs": _legs()}
    assert db.render_html(old) == ""
    assert "缺：旁车 final.doubles" in db.render_html({**old, "issue": ISSUE})
    assert db.render_html({**old, "packet": {"rows": rows}}) == ""


def _zero_packet(marks="✗✗✗?✗", tier="b"):
    rows, final = _full()
    row = next(r for r in rows if str(r["no"]) == "6")
    row |= {"tier": tier, "k": None, "n": None,
            "marks": {str(i): m for i, m in enumerate(marks, 1)} if marks else {}}
    return {"rows": rows, "final": final}


def test_zero_condition_cut_singles_are_marked_from_26190():
    p = _zero_packet()                                    # 「?」算不成立
    assert db.zero_cuts(p, "26190") == [{"ticket": "sfc", "no": "6", "face": "3", "gap": None}]
    assert db.zero_cuts(p, "26189") == [] and db.zero_check(p, "26189", None) is None
    assert db.zero_cuts(_zero_packet("✗✗✓✗✗"), "26190") == []      # 有一条成立就不标
    html = packet_final.render_front({"packet": p, "issue": "26190", "legs": _legs()})
    assert 'data-zero-cut="sfc:6"' in html and "场 6（单 3）" in html
    card = packet_final.card_line({"packet": p, "issue": "26190", "legs": _legs()},
                                  next(r for r in p["rows"] if str(r["no"]) == "6"))
    assert "五条全不成立的帽逼单</b> 胜负彩单 3" in card


def test_zero_condition_cut_singles_say_missing_instead_of_guessing():
    assert db.zero_cuts(_zero_packet(None), "26190")[0]["gap"] == "五条条件的标记不全"
    assert db.zero_cuts(_zero_packet(None, "D"), "26190")[0]["gap"] == "D 档不数五条条件"
    p = _zero_packet()
    p["final"]["doubles"] = [r for r in p["final"]["doubles"] if (r["ticket"], r["no"]) != ("sfc", "6")]
    p["final"]["t3"] = [{**r, "choice": "31"} if str(r["no"]) == "6" else r for r in p["final"]["t3"]]
    p["final"]["t3"] += [] if any(str(r["no"]) == "6" for r in p["final"]["t3"]) else [{"no": "6", "choice": "31"}]
    assert [x["gap"] for x in db.zero_cuts(p, "26190")] == ["判断是双、票面是单，没写收单行"]
    assert "缺：场 6" in db.zero_ticket_html(db.zero_cuts(p, "26190"), "sfc")


def test_zero_check_compares_machine_page_and_handwritten_marks():
    p = _zero_packet()
    page = db.zero_ticket_html(db.zero_cuts(p, "26190"), "sfc")
    assert db.zero_check(p, "26190", page) == "五条全不成立的帽逼单：机器得出 胜负彩 场 6；页面标的一致（只报不拦）"
    assert "页面还没出" in db.zero_check(p, "26190", None)
    assert db.zero_check(p, "26190", "<html>").startswith("⚠ ")
    p["final"]["sfc"]["why"] = "【五条全不成立·帽逼单】场 6（单 3）、场 7（单 3）：…场 11 也是五条全不成立，留双"
    assert "旁车手写的是 胜负彩 场 6、7，对不上" in db.zero_check(p, "26190", page)
    p["final"]["sfc"]["why"] = "【五条全不成立·帽逼单】场 6（单 3）：…"
    assert db.zero_check(p, "26190", page).endswith("旁车手写的一致（只报不拦）")
