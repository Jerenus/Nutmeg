# ruff: noqa: E501
"""按翻车形式盖（Jun 2026-12-18）：只展示、只计数——每场有热门的场都按两法各盖一次，逐场卡并排写，
计数账 26187 起记，攒满 100 个两法不同格前只显示进度。"""
import json

import pytest

from nutmeg.decision import flip_form as ff
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import iteration_loop as il
from nutmeg.decision import packet_page as pp

FAIR = {"home": 0.56, "draw": 0.23, "away": 0.21}          # 热门主，次面平，最小面客


def _row(no="1", default="31", flip="乙·真实·价内·反击 → 0(21)", **kw):
    return {"no": no, "tier": "C", "default": default, "flip": flip, **kw}


def test_both_covers_are_computed_for_every_match_with_a_favourite():
    leg = {"fair": FAIR}
    got = ff.cover(_row(), leg)
    assert (got["state"], got["price_keep"], got["price_drop"]) == ("differ", "31", "0")
    assert (got["flip"], got["keep"], got["drop"], got["default_keep"]) == ("0", "30", "1", "31")
    same = ff.cover(_row(flip="乙·弱·价内·低位拖平 → 1(23)"), leg)
    assert (same["state"], same["keep"]) == ("same", "31")
    # 单、丢的场也算（2026-12-18 放宽），只是没有默认的双
    for default in ("3", "丢"):
        c = ff.cover(_row(default=default), leg)
        assert (c["state"], c["keep"], c["default_keep"]) == ("differ", "30", None)
    # 写两面、没写面、写的是热门面：判不了，记缺不猜
    assert ff.cover(_row(flip="乙 → 研究第二面 1(23)／系统第二面 0(21)"), leg)["why"] == "翻车面写了两个面"
    assert ff.cover(_row(flip="乙·真实·价内"), leg)["why"] == "翻车面没写面"
    assert ff.cover(_row(flip="甲 → 3(56)"), leg)["why"] == "翻车面写的是热门面"
    assert ff.cover(_row(), {"fair": {"home": 0.3, "draw": 0.4, "away": 0.3}})["why"].startswith("平局")
    # 没有 legs-base 就用行上的市场价
    assert ff.cover(_row(market={"3": 56.0, "1": 23.0, "0": 21.0}), None)["state"] == "differ"


def test_the_card_line_names_both_covers_and_the_ticket_effect_of_a_default_double():
    leg = {"fair": FAIR}
    packet = {"pick": {"faces": {"1": "31", "2": "3"}, "p": 0.20},
              "main_shape": {"faces": {"1": "31"}, "p": 0.10}}
    text = ff.card_line(_row(), leg, packet)
    assert text.startswith("两种盖法：价格法 双 31（排客 21.0）｜翻车形式 双 30（排平 23.0）")
    assert "默认双 31 换成翻车形式，这一格全对 ×0.975，推荐票全对 20.00% → 19.49%" in text
    alt = ff.card_line(_row(), leg, {"pick": {"faces": {"1": "30"}, "p": 0.2},
                                     "main_shape": {"faces": {"1": "31"}, "p": 0.1}})
    assert "主形全对 10.00% → 9.75%" in alt and "推荐票这一场已是翻车形式的盖法" in alt
    # 单与丢的场也写两法各盖哪面，不写全对影响
    single = ff.card_line(_row(default="3"), leg, packet)
    assert single == "两种盖法：价格法 双 31（排客 21.0）｜翻车形式 双 30（排平 23.0）"
    assert ff.card_line(_row(default="丢", flip="乙 → 1(23)"), leg) == "两种盖法相同：双 31（排客 21.0）"
    assert ff.card_line(_row(flip="乙"), leg) == "两种盖法：价格法 双 31（排客 21.0）｜翻车形式 缺（翻车面没写面）"
    assert ff.card_line(_row(), {"fair": {"home": 0.3, "draw": 0.4, "away": 0.3}}).startswith("两种盖法：不比")
    assert ff.card_line(_row(), None) is None                                  # 没有价


def _tally_issue(z, issue, results, rows=None):
    z.mkdir(parents=True, exist_ok=True)
    if rows is None:
        rows = [_row(str(n), default="丢", flip="乙 → 1(23)") for n in range(1, 15)]   # 默认两法相同
        rows[0] = _row("1")                                     # 双、两法不同，开客：B 活 A 死
        rows[1] = _row("2", default="3")                        # 单、两法不同，开平：A 活 B 死
        rows[2] = _row("3", default="丢")                       # 丢、两法不同，开主：都活
        rows[3] = _row("4", flip="乙")                          # 判不了
        rows[4] = _row("5")                                     # 作废
    legs = {str(n): {"fair": FAIR} for n in range(1, 15)}
    (z / f"{issue}-packet.json").write_text(json.dumps({"rows": rows}), "utf-8")
    (z / f"{issue}-legs-base.json").write_text(json.dumps({"legs": legs}), "utf-8")
    path = z / "official-results.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps({**old, issue: results}), "utf-8")


RESULTS = "0 1 3 3 * 3 3 3 3 1 0 3 3 3"


def _flip_rows(z, issue):
    return {r["counter"]: r for r in it.mechanical(z, issue) if r["counter"].startswith("flip_form.")}


def test_the_tally_counts_every_match_with_a_favourite_from_26187(tmp_path):
    z = tmp_path / "zucai"
    _tally_issue(z, "26186", RESULTS)
    _tally_issue(z, "26187", RESULTS)
    assert not _flip_rows(z, "26186")
    got = _flip_rows(z, "26187")
    assert {k: (r["hits"], r["total"]) for k, r in got.items()} == {
        "flip_form.cover": (2, 3), "flip_form.price": (2, 3), "flip_form.same": (8, 9)}
    assert got["flip_form.cover"]["expected"] == pytest.approx(3 * 0.77, abs=1e-4)
    assert got["flip_form.price"]["expected"] == pytest.approx(3 * 0.79, abs=1e-4)
    assert got["flip_form.same"]["expected"] == pytest.approx(9 * 0.79, abs=1e-4)
    note = got["flip_form.cover"]["note"]
    assert note.startswith("1·双选 双30 开0✓、2 双30 开1✗、3 双30 开3✓；市场预期 2.31；价格法活 2/3")
    assert "判不了 4（翻车面没写面）" in note and "5 " not in note
    assert "10 双31 开1✓" in got["flip_form.same"]["note"] and "11 双31 开0✗" in got["flip_form.same"]["note"]
    assert "flip_form." in it.MECHANICAL_PREFIXES
    assert all(r["source"].startswith(it.AUTO_SOURCE) for r in got.values())


def test_an_empty_group_is_still_recorded_as_zero(tmp_path):
    z = tmp_path / "zucai"
    _tally_issue(z, "26188", RESULTS,
                 rows=[_row(str(n), default="3", flip="乙 → 1(23)") for n in range(1, 15)])
    got = _flip_rows(z, "26188")
    assert (got["flip_form.cover"]["hits"], got["flip_form.cover"]["total"]) == (0, 0)
    assert got["flip_form.cover"]["note"].startswith("本期没有两法不同的格")
    assert "expected" not in got["flip_form.cover"]
    assert got["flip_form.same"]["total"] == 13


def _ledger(tmp_path, cells_per_issue, issues):
    ledger = tmp_path / "issue-tallies.jsonl"
    for k in range(issues):
        issue = str(26187 + k)
        it.upsert(ledger,
                  it.record(issue, "flip_form.cover", hits=cells_per_issue - 1, total=cells_per_issue,
                            note="1 双30 开0✓；价格法活 3/4", source=it.AUTO_SOURCE + "x"),
                  it.record(issue, "flip_form.price", hits=cells_per_issue - 2, total=cells_per_issue,
                            note="1 双31 开0✗", source=it.AUTO_SOURCE + "x"),
                  it.record(issue, "flip_form.same", hits=9, total=10, note="同", source=it.AUTO_SOURCE + "x"))
    return ledger


def test_before_100_differing_cells_the_status_shows_progress_only(tmp_path):
    rows = it.load(_ledger(tmp_path, 4, 3))                 # 12 个两法不同格
    text = it.render(rows)
    assert "flip_form.cover｜" in text and "进度 12/100 个两法不同格" in text
    assert "flip_form.same｜" in text and "（本项 30 格，3 期；满 100 前不出胜负）" in text
    assert "累计" not in text and "价格法活 3/4" not in text and "命中" not in text
    detail = it.render(rows, counter="flip_form.price")
    assert "进度 12/100" in detail and "  26187 4 格" in detail and "开0✗" not in detail
    # 只给这一期的记录、门槛按整本账算
    one = it.render([r for r in rows if r["issue"] == "26189"], issue="26189", gate_rows=rows)
    assert "进度 12/100" in one
    # 迭代回路：门槛前不进「到读数门槛」，只有进度行
    assert not [c for c in il.counters_ready(rows) if c["counter"].startswith("flip_form.")]
    prog = [c for c in il.counters_progress(rows) if c["family"] == "flip_form."]
    assert [(c["family"], c["got"], c["gate_n"], c["issues"]) for c in prog] == [("flip_form.", 12, 100, 3)]
    assert il.counters_progress([])[0]["got"] == 0
    assert it.read_at_n("flip_form.same") == 100


def test_at_100_differing_cells_the_reading_opens(tmp_path):
    rows = it.load(_ledger(tmp_path, 10, 10))               # 100 个两法不同格
    text = it.render(rows)
    assert "flip_form.cover｜" in text and "累计 90/100（10 期）" in text and "进度" not in text
    ready = {c["counter"]: c for c in il.counters_ready(rows) if c["counter"].startswith("flip_form.")}
    assert set(ready) == {"flip_form.cover", "flip_form.price", "flip_form.same"}
    assert ready["flip_form.same"]["gate_n"] == 100
    assert [c for c in il.counters_progress(rows) if c["family"] == "flip_form."] == []


def test_the_card_shows_both_covers_under_the_default_action(tmp_path):
    from tests.decision.test_packet_page import ISSUE, _between, _slim

    root = _slim(tmp_path)
    side = root / "zucai" / f"{ISSUE}-packet.json"
    doc = json.loads(side.read_text())
    doc["rows"][0]["flip"] = "乙·真实·价内·定位球 → 0(12)"
    side.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    page = pp.render(pp.load(root, ISSUE))
    m1 = _between(page, 'id="m1"', 'id="m2"')
    assert '<div class="ff">两种盖法：价格法 双 31（排客 12.2）｜翻车形式 双 30（排平 17.6）' in m1
