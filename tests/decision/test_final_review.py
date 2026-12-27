# ruff: noqa: E501
"""终审（Jun 2026-12-19）：旁车 `final` 的契约与 packet-check、机械冲突、翻车面新规则、本地模型三组合、
计数（26187 起）与首页排版。判断由终审模型写；代码只核结构、现算注数金额、机械扫冲突。"""
import json

import pytest

from nutmeg.decision import final_review as fr
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import packet_page as pp
from tests.decision.test_packet_page import ISSUE, PACKET, _issue

MARKET = {"3": 60.0, "1": 25.0, "0": 15.0}


def _rows():
    rows = []
    for n in range(1, 15):
        tier = "B" if n <= 2 else "C" if n <= 8 else "D"
        row = {"no": str(n), "tier": tier, "default": "31" if tier != "D" else "丢", "market": MARKET,
               "flip": "乙·真实·价内·反击 → 0(15)"}
        if tier in ("B", "C"):
            k = 2 if n == 1 else 0
            row |= {"k": k, "n": 5, "marks": {str(i): "✓" if i <= k else "✗" for i in range(1, 6)}}
        rows.append(row)
    return rows


def _final(rows, **over):
    t2 = [{"no": r["no"], "jun_read": "单" if r["no"] == "1" else "规避", "face": "3", "override_basis": []}
          for r in rows if r["tier"] in fr.T2_TIERS]
    t3 = [{"no": r["no"], "hole": "无明确洞", "collapse": False, "collapse_buy": None, "choice": "31",
           "combos": {c: {"strength": "中", "sources": ["同格开出分布"]} for c in fr.COMBOS}}
          for r in rows if r["tier"] in ("C", "D")]
    faces = {r["no"]: ("3" if int(r["no"]) <= 6 else "31") for r in rows}          # 2^8 注 ¥512
    final = {
        "t1": [{"no": r["no"], "hole_side": "主", "hole_type": "防守·单位", "catch": "能", "catch_why": "q3a ✓",
                "dog_big_hole": False, "quit": False, "quit_basis": [], "direct": None} for r in rows],
        "t2": t2, "t3": t3,
        "t4": [{"no": r["no"], "crowd": "分散", "sources_n": 1, "same_dir": False, "price": "未跟",
                "story": False, "verdict": "无故事"} for r in rows],
        "conflicts": [], "rulings": {}, "adversary": {"by": "子 agent", "at": "2026-12-19 12:00", "items": 0},
        "sfc": {"faces": faces, "p": 0.001, "why": "按终审"},
        "renjiu": {"skeleton": "D0", "why": "D0 骨架",
                   "tickets": [{"label": "A", "faces": {str(n): "3" if n <= 3 else "31" for n in range(1, 10)}, "p": 0.05}]},
        "jqc": {"issue": "26265", "matches": [{"no": i, "home": "甲", "away": "乙", "read": "主队进球偏多"} for i in range(1, 5)]},
    }
    final.update(over)
    return final


def _packet(rows, final):
    return {"rows": rows, "final": final}


def _covered(final, rows, legs=None):
    """把机械冲突都抄进人裁清单（每条写两种读法与倾向）。"""
    final["conflicts"] = [{"key": m["key"], "kind": m["kind"], "no": m["no"], "a": "a", "a_basis": "x",
                           "b": "b", "b_basis": "y", "lean": "a", "impact": "不改", "source": "机械"}
                          for m in fr.mechanical_conflicts(final, _packet(rows, final), legs or {})]
    return final


def test_ticket_match_numbers_must_be_1_to_14(tmp_path):
    """场号写「01」「15」，按数量也是 14 格：以前算得出价、不报错，页面那一格是空的。"""
    rows = _rows()

    def errors(edit):
        final = _final(rows)
        edit(final)
        return [e for e in fr.validate(_covered(final, rows), _packet(rows, final), "26190") if "1–14" in e]

    def rename(faces, old, new):
        faces[new] = faces.pop(old)

    assert errors(lambda f: None) == []
    (e,) = errors(lambda f: rename(f["sfc"]["faces"], "1", "01"))
    assert "final.sfc.faces" in e and "认不出 01" in e and "缺 1）" in e
    (e,) = errors(lambda f: rename(f["renjiu"]["tickets"][0]["faces"], "9", "15"))
    assert "final.renjiu 第 1 张" in e and "认不出 15" in e and "缺" not in e


def test_final_is_required_from_26187_and_old_issues_are_not_chased():
    rows = _rows()
    assert fr.validate(None, {"rows": rows}, "26186") == []
    assert fr.validate(None, {"rows": rows}, "26187")[0].startswith("缺 final")


def test_a_complete_final_passes_and_the_money_is_counted_from_the_faces(tmp_path):
    rows = _rows()
    final = _covered(_final(rows), rows)
    assert fr.validate(final, _packet(rows, final), "26187") == []
    assert fr.sfc_cost(final["sfc"]["faces"]) == {"notes": 256, "price": 512}
    assert fr.renjiu_cost(final["renjiu"]["tickets"][0]["faces"]) == {"notes": 64, "price": 128}
    # 留痕文件只在给了目录时查
    assert any("缺终审留痕" in x for x in fr.validate(final, _packet(rows, final), "26187", zucai_dir=tmp_path))
    fr.log_path(tmp_path, "26187").write_text("# 留痕\n", "utf-8")
    assert fr.validate(final, _packet(rows, final), "26187", zucai_dir=tmp_path) == []


def test_budget_caps_and_ticket_count_are_checked():
    rows = _rows()
    over = _final(rows)
    over["sfc"]["faces"]["7"] = "310"                                     # 3×2^7 注 ¥768
    errs = fr.validate(_covered(over, rows), _packet(rows, over), "26187")
    assert any("胜负彩定稿 ¥768 超过每期 ¥512" in x for x in errs)
    t = {"label": "B", "faces": {str(n): "31" for n in range(1, 10)}, "p": 0.01}       # 512 注 ¥1,024
    many = _final(rows, renjiu={"skeleton": "D0", "why": "x", "tickets": [t]})
    assert any("任九定稿合计 ¥1024 超过 ¥512" in x for x in fr.validate(_covered(many, rows), _packet(rows, many), "26187"))
    three = _final(rows)
    three["renjiu"]["tickets"] *= 3
    assert any("1–2 张" in x for x in fr.validate(_covered(three, rows), _packet(rows, three), "26187"))


def test_quit_needs_two_bases_and_overriding_a_two_of_five_single_needs_two_bases():
    rows = _rows()
    final = _final(rows)
    final["t1"][3] |= {"quit": True, "quit_basis": ["战意"], "direct": "3"}
    final["t2"][0] |= {"jun_read": "补平", "override_basis": ["一条"]}
    errs = fr.validate(_covered(final, rows), _packet(rows, final), "26187")
    assert any("只凭「会放弃」直接定单要 ≥2 条" in x for x in errs)
    assert any("条件 2/5 按 Jun 读法是单，推翻要 ≥2 条独立依据" in x for x in errs)
    kinds = {m["kind"] for m in fr.mechanical_conflicts(final, _packet(rows, final), {})}
    assert "quit" in kinds


def test_jqc_is_analysis_only():
    rows = _rows()
    final = _final(rows, jqc={"issue": "26265", "cells": ["1"] * 8,
                              "matches": [{"no": i, "read": "x"} for i in range(1, 5)]})
    assert any("只出分析、不出票" in x for x in fr.validate(_covered(final, rows), _packet(rows, final), "26187"))


def test_every_mechanical_conflict_must_be_in_the_ruling_list():
    rows = _rows()
    final = _final(rows)
    final["sfc"]["faces"]["7"] = "30"                 # 终审 30 对默认 31 → default 冲突
    got = {m["key"] for m in fr.mechanical_conflicts(final, _packet(rows, final), {})}
    assert "m:default:7" in got and "m:licence:2" not in got
    # 场 1：Jun 读法单（2/5）；机器许可是否决项口径（研究缺 → 不可单）→ licence 冲突
    assert "m:licence:1" in got
    errs = fr.validate(final, _packet(rows, final), "26187")
    assert any("漏了机械冲突 m:default:7" in x for x in errs)
    assert not any("漏了" in x for x in fr.validate(_covered(final, rows), _packet(rows, final), "26187"))


def test_the_flip_rule_puts_the_draw_when_the_opponent_cannot_catch():
    row = _rows()[2]
    assert fr.flip_rule(row, None, {"catch": "不能"}) | {} == {"orig": "0", "rule": "1", "catch": "不能",
                                                             "source": "终审", "fav": "3"}
    assert fr.flip_rule(row, None, {"catch": "能"})["rule"] == "0"
    assert fr.flip_rule(row, None)["source"] == "机械"


def test_model_combos_reads_the_situation_card_and_near_and_cell_counts():
    card = {"fav": "3", "fair_c": {"3": 0.6, "1": 0.25, "0": 0.15},
            "predictions": {"fav_win": {"p": 0.62, "mode": "situations"}, "draw": {"p": 0.24, "mode": "market"}}}
    near = {"outcomes": {"fav": 6, "draw": 3, "dog": 1}}
    got = fr.model_combos(card, near, {"d1": {"open": "22/1/2", "n": 25}})
    zp = got["combos"]["正平"]
    assert zp["faces"] == "31" and zp["model"] == pytest.approx(0.86) and zp["market"] == pytest.approx(0.85)
    assert zp["near"] == {"covered": 9, "k": 10} and zp["cell"] == {"covered": 23, "n": 25}
    assert got["combos"]["平反"]["faces"] == "10" and got["best"] == "正平"     # 0.62+0.24 最大
    assert got["upset_draw"] is None and got["upset_draw_market"] == pytest.approx(0.625)
    assert fr.model_combos({"fav": "1", "fair_c": card["fair_c"]}, None) is None


def test_the_upset_draw_target_learns_only_on_matches_the_favourite_did_not_win():
    from types import SimpleNamespace

    from nutmeg.decision.s1_calib import TARGET_BY_ID

    t = TARGET_BY_ID["upset_draw"]
    v = SimpleNamespace(fav="3", fair_c={"3": 0.6, "1": 0.25, "0": 0.15}, face="3")
    assert t.y(v) is None and t.base(v) == pytest.approx(0.625)
    assert t.y(SimpleNamespace(**{**vars(v), "face": "1"})) == 1.0
    assert t.y(SimpleNamespace(**{**vars(v), "face": "0"})) == 0.0


def test_tallies_from_26187(tmp_path):
    z = tmp_path / "zucai"
    z.mkdir()
    rows = _rows()
    final = _final(rows)
    final["conflicts"] = [{"key": "m:x:3", "kind": "x", "no": "3", "a": "a", "a_basis": "x", "b": "b",
                           "b_basis": "y", "lean": "a", "impact": "-", "source": "模型", "a_face": "31", "b_face": "30"}]
    final["rulings"] = {"m:x:3": {"pick": "b"}}
    final["t1"][3]["catch"] = "不能"
    for issue in ("26186", "26187"):
        (z / f"{issue}-packet.json").write_text(json.dumps({"rows": rows, "final": final}, ensure_ascii=False), "utf-8")
        (z / f"{issue}-situ-m3.json").write_text(json.dumps({
            "fav": "3", "fair_c": {"3": 0.6, "1": 0.25, "0": 0.15},
            "predictions": {"fav_win": {"p": 0.6}, "draw": {"p": 0.25}}}), "utf-8")
    results = "3 1 0 0 3 3 3 3 3 3 3 3 3 3"
    (z / "official-results.json").write_text(json.dumps({"26186": results, "26187": results}), "utf-8")
    assert not [r for r in it.mechanical(z, "26186") if r["counter"].startswith(("final.", "flip_rule."))]
    got = {r["counter"]: r for r in it.mechanical(z, "26187")}
    hv = {k: (r["hits"], r["total"]) for k, r in got.items() if k.startswith(("final.", "flip_rule.", "shape.final"))}
    assert hv["final.jun_single"] == (1, 1)                 # 场 1 单 3，开 3
    assert hv["final.double"] == (8, 8)                     # 7–14 双 31，都开 3
    assert hv["final.lean"] == (0, 1) and hv["final.ruling"] == (1, 1)     # 场 3 开 0：倾向 31 死，裁决 30 活
    assert hv["flip_rule.orig"] == (2, 3) and hv["flip_rule.rule"] == (1, 3)  # 场 2 开 1、3/4 开 0；场 4 规则改平（死）
    assert hv["final.guide_model"] == (0, 1) and hv["final.guide_price"] == (0, 1) and hv["final.guide_final"] == (0, 1)
    assert hv["shape.final_sfc"] == (0, 1)
    assert got["final.double"]["expected"] == pytest.approx(8 * 0.85)
    assert all(it.COUNTERS.get(k) for k in hv)


def test_the_front_page_puts_the_final_review_where_the_pick_was(tmp_path):
    root = _issue(tmp_path)
    page = pp.render(pp.load(root, ISSUE))
    assert 'id="pick"' in page and 'id="final"' not in page                    # 没写 final：照旧排推荐票
    assert "缺：旁车没有 final（终审）" in page
    # 跳转条在页头下面、难度前面（2026-12-19），新旧包都一样
    assert page.index("</header>") < page.index('<nav class="jump"') < page.index('id="difficulty"')
    rows = PACKET["rows"]
    final = {"sfc": {"faces": {"1": "31", "2": "310"}, "p": 0.1, "why": "示例"},
             "renjiu": {"skeleton": "D0", "tickets": [], "why": ""}, "conflicts": [], "rulings": {},
             "t1": [{"no": "1", "hole_side": "主", "hole_type": "防守", "catch": "不能", "catch_why": "q3a ✗"}],
             "jqc": {"missing": "没取到"}}
    (root / "zucai" / f"{ISSUE}-packet.json").write_text(json.dumps({**PACKET, "rows": rows, "final": final}, ensure_ascii=False), "utf-8")
    page = pp.render(pp.load(root, ISSUE))
    at = [page.index(f'id="{x}"') for x in ("difficulty", "final", "rulings", "hole", "shapes", "base")]
    assert at == sorted(at) and 'id="pick"' not in page
    assert page.index("</header>") < page.index('<nav class="jump"') < page.index('id="difficulty"')
    assert page.count('<nav class="jump"') == 1
    assert "胜负彩定稿（14 场）" in page and "进球彩（只出分析）" in page and "缺——没取到" in page
    assert "对手能抓：不能（终审）——q3a ✗" in page and "热门不胜时开平 缺（12-21 重训后有）" in page


def test_catch_criteria_list_each_reading_and_keep_the_mechanical_default():
    """2026-12-19 回测：候选尺子统计上分不开 → 机械口径不换，逐条判据只展示。"""
    row = {"no": "1", "tier": "C", "market": MARKET, "hole": "弱方·中轴·价内", "flip": "乙·弱·价内 → 1(25)",
           "c1": {"q3a": "✓ 但进攻低产"}, "marks": {"1": "✓", "2": "✗", "3": "✗", "4": "✓", "5": "✓"}, "k": 3, "n": 5}
    got = {c["name"]: c["read"] for c in fr.catch_criteria(row, None)}
    assert got["机械（疲劳可抓，现行）"] == fr.catch_mech(row, None)["catch"]
    assert got["洞位"] == "不能" and got["翻车面标签"] == "不能" and got["q3a 弱方能进球"] == "不能"
    assert got["C 档条件 ③"] == "不能" and got["候选：洞不在热门或标签弱（未启用）"] == "不能"
    assert fr.flip_rule(row, None)["catch"] == fr.catch_mech(row, None)["catch"]      # 规则仍读机械口径
    row2 = dict(row, hole="锚方·防守·未价", flip="乙·真实·价内 → 0(15)", c1={"q3a": "✓"}, tier="B")
    got2 = {c["name"]: c["read"] for c in fr.catch_criteria(row2, None)}
    assert got2["洞位"] == "能" and got2["翻车面标签"] == "能" and "C 档条件 ③" not in got2
    assert fr.hole_in_fav({"hole": "主队·中轴"}, "0") == "不在" and fr.hole_in_fav({"hole": "?"}, "3") is None


def test_final_marks_go_into_the_sample_row_but_not_into_training():
    from nutmeg.decision import s1_situations as s1

    rows = _rows()
    final = _final(rows)
    final["t1"][0] |= {"hole_side": "两边", "catch": "不能", "quit": True, "quit_basis": ["战意", "轮换"]}
    final["t4"][0] |= {"verdict": "故事未进价"}
    packet = {"rows": rows, "final": final, "built_at": "2026-12-19T10:00:00+08:00"}
    got = fr.sample_marks(packet, 1, deadline="2026-12-19T22:00:00+08:00")
    assert got == {"hole_side": "两边", "hole_in_fav": True, "catch": "不能", "quit": True, "direct": None,
                   "t3_choice": None, "t3_combo": None, "t4_verdict": "故事未进价", "t4_crowd": "分散",
                   "t4_price": "未跟", "prospective": True}
    assert fr.sample_marks(packet, 3)["t3_combo"] == "正平"           # C 档选 31，热门主 → 正平
    assert fr.sample_marks({"rows": rows}, 1) is None
    cands = s1.final_candidates({"final_review": got})
    assert cands["fr_catch_no"] is True and cands["fr_quit"] is True and cands["fr_story_unpriced"] is True
    assert s1.final_candidates({}) == {cid: None for cid, _, _ in s1.FINAL_CANDIDATES}
    assert not {cid for cid, _, _ in s1.FINAL_CANDIDATES} & {s.id for s in s1.SITUATIONS}   # 不进训练特征


def test_jqc_team_leans_are_required_from_26188_and_compared_with_the_market():
    rows = _rows()
    final = _covered(_final(rows), rows)
    assert fr.validate(final, _packet(rows, final), "26187") == []          # 26187 旧字段照过
    errs = fr.validate(final, _packet(rows, final), "26188")
    assert any("script" in x for x in errs) and any("home_lean" in x for x in errs)
    for m in final["jqc"]["matches"]:
        m |= {"script": "闷局", "home_lean": "1", "away_lean": "0",
              "home_basis": {"attack": "场均 1.1", "defense": "对手失球少", "lineup": "缺"},
              "away_basis": {"attack": "客场哑火", "defense": "缺", "lineup": "前锋伤"}}
    assert fr.validate(final, _packet(rows, final), "26188") == []
    final["jqc"]["matches"][0]["home_lean"] = "4"
    assert any("home_lean" in x for x in fr.validate(final, _packet(rows, final), "26187"))   # 写了就查格式
    assert fr.jqc_vs_market("2", [0.2, 0.38, 0.31, 0.11]) == "倾向 2 球：市场 31%；市场最像 1 球 38%"
    assert fr.jqc_vs_market("1", [0.2, 0.38, 0.31, 0.11]) == "倾向 1 球：市场 38%，与市场最像的一格相同"
    assert fr.jqc_vs_market("3+", None) is None


def test_jqc_page_shows_each_team_lean_against_the_market():
    from nutmeg.decision import packet_final as pf

    table = [[0.10, 0.08, 0.04, 0.01], [0.12, 0.10, 0.05, 0.02], [0.09, 0.08, 0.04, 0.02], [0.08, 0.10, 0.04, 0.03]]
    jq1 = {"issue": "26265", "notes": 16, "stake_yuan": 32, "matches": [{"home": "丙", "away": "丁"}, {"home": "甲", "away": "乙", "table": table}]}
    jqc = {"issue": "26265", "matches": [{"no": 1, "home": "甲", "away": "乙", "read": "闷", "script": "闷局",
                                           "home_lean": "1", "away_lean": "0",
                                           "home_basis": {"attack": "低产", "defense": "缺", "lineup": "缺"},
                                           "away_basis": {"attack": "哑火", "defense": "强", "lineup": "缺"}}]}
    html = pf._jqc(jqc, jq1)
    assert "这场：闷局" in html and "主队 倾向 1 球：市场 29%" in html and "客队 倾向 0 球：市场 39%" in html
    assert "进攻 低产" in html and "JQ1 纸面票" in html


def test_jqc_market_is_matched_by_team_names_not_by_position():
    """场次换了顺序：按队名（简称、别名都认）对上同一场；对不上写缺，不拿同一行的别的场顶上。"""
    from nutmeg.decision import packet_final as pf

    low = [[0.7, 0.1, 0.0, 0.0], [0.1, 0.1, 0.0, 0.0], [0.0] * 4, [0.0] * 4]
    high = [[0.0] * 4, [0.0] * 4, [0.0, 0.0, 0.1, 0.1], [0.0, 0.0, 0.1, 0.7]]
    jq1 = {"issue": "26269", "notes": 16, "stake_yuan": 32, "matches": [
        {"home": "热刺", "away": "伯恩茅", "table": low},
        {"home": "纽卡斯", "away": "曼彻斯特城", "table": high}]}

    def cells(home, away):
        html = pf._jqc({"issue": "26269", "matches": [
            {"no": 1, "home": home, "away": away, "read": "x"}]}, jq1)
        return html[html.index("<tbody>"):html.index("</tbody>")]

    assert pf._dist(pf._marginals(high)[0]) in cells("纽卡斯尔", "曼城")
    assert pf._dist(pf._marginals(low)[0]) in cells("热刺", "伯恩茅斯")
    for pair in (("曼城", "纽卡斯尔"), ("埃弗顿", "桑德兰"), ("", "")):
        assert "主 缺<br>客 缺" in cells(*pair)


def test_reasons_written_in_the_final_are_shown_on_the_page():
    """packet-check 要求写、以前页面上找不到的几格（Jun 2026-12-24 同意补显示）。"""
    from nutmeg.decision import packet_final as pf

    rows = _rows()
    final = _final(rows)
    c_no = next(r["no"] for r in rows if r["tier"] == "C")
    b_no = next(r["no"] for r in rows if r["tier"] in fr.T2_TIERS)
    t3 = next(r for r in final["t3"] if r["no"] == c_no)
    t3 |= {"hole": "主队缺后腰", "d1_note": "不是档分错"}
    t3["combos"]["正平"]["sources"] = ["研究双 31", "价格法"]
    next(r for r in final["t2"] if r["no"] == b_no)["note"] = "按读法规避"
    t4 = next(r for r in final["t4"] if r["no"] == c_no)
    t4 |= {"story": "六轮<不胜>", "collapse_teams": [{"team": "甲", "side": "主", "verdict": "故事已进价"}]}
    final["fav_combos"] = [{"no": b_no, "正平": {"strength": "强", "sources": ["守得住"]},
                            "正反": {"strength": "弱", "sources": []}, "平反": {"strength": "缺"}},
                           {"no": c_no, **t3["combos"]}]
    view = {"issue": "26190", "packet": {"rows": rows, "final": final}, "legs": {}}
    line = {r["no"]: pf.card_line(view, r) for r in rows}
    for text in ("洞：主队缺后腰", "正平＝研究双 31、价格法", "§1d 差：不是档分错", "叙事：六轮&lt;不胜&gt;",
                 "被说崩塌的队：甲（主）·故事已进价"):
        assert text in line[c_no], text
    assert "三格强弱" not in line[c_no]                       # 与补面相同就不重复
    assert "胆表说明：按读法规避" in line[b_no]
    assert "正平 强 · 正反 弱 · 平反 缺" in line[b_no] and "正平＝守得住" in line[b_no]


def test_ruling_time_and_the_missing_list_are_shown():
    from nutmeg.decision import packet_final as pf

    final = {"conflicts": [{"key": "k", "no": "1", "kind": "x", "a": "3", "b": "31", "lean": "a"}],
             "rulings": {"k": {"pick": "b", "by": "jun", "at": "2026-12-25T00:15+08:00"}}}
    assert "12-25 00:15" in pf.render_rulings({"packet": {"rows": [], "final": final}, "legs": {}})
    html = pf.render_pending({"pending": {
        "rows": [{"no": "1", "what": "首发", "when": "22:00", "before_close": True, "veto": "单"}],
        "missing": [{"what": "投注比例", "state": "缺", "why": "不公布"}],
        "k1_fill": {"at": "12-19 16:25", "source": "赛程接口",
                    "rows": [{"no": "2", "dog": "水晶宫（客）", "k1": "✗"}], "note": "算术"}}})
    for text in ("投注比例", "不公布", "水晶宫（客）", "赛程接口", "12-19 16:25", "算术"):
        assert text in html
