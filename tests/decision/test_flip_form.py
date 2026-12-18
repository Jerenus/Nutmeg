# ruff: noqa: E501
"""按翻车形式盖双（Jun 2026-12-18）：只展示、只计数——逐场卡并排写另一种盖法，计数账 26187 起记。"""
import json

import pytest

from nutmeg.decision import flip_form as ff
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import packet_page as pp

FAIR = {"home": 0.56, "draw": 0.23, "away": 0.21}          # 热门主，次面平，最小面客


def _row(no="1", default="31", flip="乙·真实·价内·反击 → 0(21)", **kw):
    return {"no": no, "tier": "C", "default": default, "flip": flip, **kw}


def test_two_covers_differ_only_when_the_flip_face_is_the_cheapest_face():
    leg = {"fair": FAIR}
    got = ff.cover(_row(), leg)
    assert (got["state"], got["price_keep"], got["price_drop"]) == ("differ", "31", "0")
    assert (got["flip"], got["keep"], got["drop"]) == ("0", "30", "1")
    same = ff.cover(_row(flip="乙·弱·价内·低位拖平 → 1(23)"), leg)
    assert (same["state"], same["keep"]) == ("same", "31")
    # 写两面、没写面、写的是热门面：判不了，记缺不猜
    assert ff.cover(_row(flip="乙 → 研究第二面 1(23)／系统第二面 0(21)"), leg)["state"] == "na"
    assert ff.cover(_row(flip="乙·真实·价内"), leg)["why"] == "翻车面没写面"
    assert ff.cover(_row(flip="甲 → 3(56)"), leg)["why"] == "翻车面写的是热门面"
    # 平局最大没有热门；默认不是双的场不比
    assert ff.cover(_row(), {"fair": {"home": 0.3, "draw": 0.4, "away": 0.3}})["why"].startswith("平局")
    assert ff.cover(_row(default="3"), leg) is None
    assert ff.cover(_row(default="丢"), leg) is None
    # 没有 legs-base 就用行上的市场价
    assert ff.cover(_row(market={"3": 56.0, "1": 23.0, "0": 21.0}), None)["state"] == "differ"


def test_the_card_line_names_the_other_cover_and_its_effect_on_the_ticket():
    leg = {"fair": FAIR}
    packet = {"pick": {"faces": {"1": "31", "2": "3"}, "p": 0.20},
              "main_shape": {"faces": {"1": "31"}, "p": 0.10}}
    text = ff.card_line(_row(), leg, packet)
    assert text.startswith("按翻车形式盖：双 30（排平 23.0），这一格全对 ×0.975")
    assert "推荐票全对 20.00% → 19.49%" in text                # 推荐票优先于主形
    alt = ff.card_line(_row(), leg, {"pick": {"faces": {"1": "30"}, "p": 0.2},
                                     "main_shape": {"faces": {"1": "31"}, "p": 0.1}})
    assert "主形全对 10.00% → 9.75%" in alt and "推荐票这一场已是这个盖法" in alt
    assert ff.card_line(_row(flip="乙 → 1(23)"), leg) == "按翻车形式盖：双 31，同默认"
    assert ff.card_line(_row(flip="乙"), leg) == "按翻车形式盖：缺（翻车面没写面）"
    assert ff.card_line(_row(default="3"), leg) is None


def _tally_issue(z, issue, results):
    z.mkdir(parents=True, exist_ok=True)
    rows = [{"no": str(n), "tier": "D", "default": "丢", "flip": "→ 1(25)"} for n in range(1, 15)]
    rows[0] = _row("1")                                        # 两法不同，开客：B 活 A 死
    rows[1] = _row("2")                                        # 两法不同，开平：A 活 B 死
    rows[2] = _row("3", flip="乙 → 1(23)")                     # 两法相同
    rows[3] = _row("4", flip="乙")                             # 判不了
    rows[4] = _row("5")                                        # 作废
    rows[5] = _row("6", default="3")                           # 单，不比
    legs = {str(n): {"fair": FAIR} for n in range(1, 15)}
    (z / f"{issue}-packet.json").write_text(json.dumps({"rows": rows}), "utf-8")
    (z / f"{issue}-legs-base.json").write_text(json.dumps({"legs": legs}), "utf-8")
    old = json.loads((z / "official-results.json").read_text()) if (z / "official-results.json").exists() else {}
    (z / "official-results.json").write_text(json.dumps({**old, issue: results}), "utf-8")


def test_the_tally_counts_both_covers_on_the_cells_where_they_differ_from_26187(tmp_path):
    z = tmp_path / "zucai"
    results = "0 1 3 3 * 3 3 3 3 3 3 3 3 3"
    _tally_issue(z, "26186", results)
    _tally_issue(z, "26187", results)
    assert not [r for r in it.mechanical(z, "26186") if r["counter"].startswith("flip_form.")]
    got = {r["counter"]: r for r in it.mechanical(z, "26187") if r["counter"].startswith("flip_form.")}
    assert (got["flip_form.cover"]["hits"], got["flip_form.cover"]["total"]) == (1, 2)
    assert (got["flip_form.price"]["hits"], got["flip_form.price"]["total"]) == (1, 2)
    assert got["flip_form.cover"]["expected"] == pytest.approx(2 * 0.77, abs=1e-4)
    assert got["flip_form.price"]["expected"] == pytest.approx(2 * 0.79, abs=1e-4)
    note = got["flip_form.cover"]["note"]
    assert note.startswith("1 双30 开0✓、2 双30 开1✗；市场预期 1.54；价格法活 1/2")
    assert "两法相同 3" in note and "判不了 4（翻车面没写面）" in note and "5 双" not in note
    assert "flip_form." in it.MECHANICAL_PREFIXES
    assert all(r["source"].startswith(it.AUTO_SOURCE) for r in got.values())


def test_an_issue_without_differing_cells_still_records_a_zero_row(tmp_path):
    z = tmp_path / "zucai"
    _tally_issue(z, "26188", "0 1 3 3 * 3 3 3 3 3 3 3 3 3")
    rows = json.loads((z / "26188-packet.json").read_text())["rows"]
    for r in rows[:2]:
        r["flip"] = "乙 → 1(23)"
    (z / "26188-packet.json").write_text(json.dumps({"rows": rows}), "utf-8")
    got = {r["counter"]: r for r in it.mechanical(z, "26188") if r["counter"].startswith("flip_form.")}
    assert (got["flip_form.cover"]["hits"], got["flip_form.cover"]["total"]) == (0, 0)
    assert got["flip_form.cover"]["note"].startswith("本期没有两法不同的双选格")
    assert "expected" not in got["flip_form.cover"]


def test_the_card_shows_the_flip_form_cover_beside_the_double(tmp_path):
    from tests.decision.test_packet_page import ISSUE, _between, _slim

    root = _slim(tmp_path)
    side = root / "zucai" / f"{ISSUE}-packet.json"
    doc = json.loads(side.read_text())
    doc["rows"][0]["flip"] = "乙·真实·价内·定位球 → 0(12)"
    side.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    page = pp.render(pp.load(root, ISSUE))
    m1 = _between(page, 'id="m1"', 'id="m2"')
    assert '<div class="ff">按翻车形式盖：双 30（排平 17.6）' in m1
    assert 'class="ff"' not in _between(page, 'id="m2"', "</details>")   # 丢的场不写
