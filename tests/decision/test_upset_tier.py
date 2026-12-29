# ruff: noqa: E501
"""翻车面三档（试行，2026-12-29）：判定照回测口径，缺的不当不亮；只展示、停售后不重算、旧期页面不变。"""
import json
from datetime import datetime

import pytest
from typer.testing import CliRunner

from nutmeg.decision import packet_banker, packet_merged, packet_page, packet_situ
from nutmeg.decision import upset_tier as ut
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.cli import app

from .test_packet_page import ISSUE, _issue

FAIR = {"3": 0.60, "1": 0.22, "0": 0.18}
ON = {"hole_gate3": True, "fatigue_two_step": True, "fav_fatigue_high": True, "fav_absence": True,
      "anchor_fail": False, "warn2": False}
OFF = dict.fromkeys(ON, False)


def _row(s, side, fair=FAIR):
    return ut.row("6", {"fair": fair, "situations": s}, {"hole_location": {"side": side, "unit": "defence"}})


@pytest.mark.parametrize("change,rel,want", [
    ({"hole_gate3": True, "fatigue_two_step": True, "fav_absence": True}, "fav", "警报"),
    ({"hole_gate3": True}, "fav", "不亮"),                                  # 只成立一半
    ({}, "none", "放心"), ({}, "dog", "放心"), ({"fatigue_two_step": True}, "none", "放心"),
    ({"fav_absence": True}, "none", "不亮"),
    ({}, "both", "不亮"), ({"fatigue_two_step": True, "fav_absence": None}, "both", "不亮"),   # 两边都有洞
    ({"hole_gate3": True, "fatigue_two_step": None}, "fav", "判不了"),      # 缺疲劳
    ({"fav_absence": None}, "none", "判不了"),                              # 缺缺阵
    ({"fatigue_two_step": None}, "none", "放心"),                           # 洞已否定警报，缺疲劳不影响
    ({}, None, "判不了"),
])
def test_tier_follows_the_backtest_definition_and_missing_is_not_dark(change, rel, want):
    assert ut.tier({**OFF, **change}, rel) == want


def test_row_reads_favourite_side_scope_core_marks_and_what_is_missing():
    got = _row(ON, "home")
    assert (got["tier"], got["fav"], got["hole"], got["core3"]) == ("警报", "3", "fav", False)
    assert got["on"] == ["洞在热门", "对手有具体打法", "热门负担重", "对手有办法打"]
    assert _row({**OFF, "hole_gate3": True, "anchor_fail": True, "warn2": True}, "home")["core3"] is True      # F27 亮而三档不亮
    assert _row(ON, "home", {"3": 0.44, "1": 0.30, "0": 0.26})["tier"] == ut.NA
    assert _row(ON, "home", {"3": 0.20, "1": 0.50, "0": 0.30})["tier"] == ut.NA                                # 平局最大
    assert _row(OFF, "home", {"3": 0.20, "1": 0.22, "0": 0.58})["hole"] == "dog"
    miss = _row({**OFF, "fav_absence": None}, "none")
    assert miss["tier"] == ut.GAP and miss["gap"] == ["热门有没有缺阵"]
    assert ut.row("6", None, None)["tier"] == ut.GAP


def test_labels_carry_the_fixed_sentence_and_dark_prints_nothing_on_the_board():
    alert, calm = _row(ON, "home"), _row(OFF, "none")
    for r, word in ((alert, "警报"), (calm, "放心")):
        for html in (ut.board_html(r), ut.card_html(r)):
            assert word in html and ut.NOTE in html
    dark = _row({**OFF, "fav_absence": True}, "none")
    assert ut.board_html(dark) == "" and "不亮" in ut.card_html(dark)
    core = _row({**OFF, "hole_gate3": True, "anchor_fail": True, "warn2": True}, "home")
    assert ut.CORE_LABEL in ut.board_html(core) and "ut alert" not in ut.board_html(core)


def test_after_the_close_only_the_stored_tiers_are_used():
    situ = {"6": {"card": {"fair": FAIR, "situations": ON}}}
    study = {"6": {"doc": {"hole_location": {"side": "home", "unit": "x"}}}}
    close, before, after = "2026-12-31 22:00", datetime(2026, 12, 31, 21, tzinfo=BJ), datetime(2026, 12, 31, 23, tzinfo=BJ)
    live = ut.for_page(ut.FROM, {}, ["6"], situ, study, close, now=before)
    assert live["rows"][0]["tier"] == "警报" and not live["late"]
    stored = {ut.FIELD: {"at": "x", "rows": [{"no": "6", "tier": "放心"}]}}
    kept = ut.for_page(ut.FROM, stored, ["6"], situ, study, close, now=after)
    assert kept["frozen"] and kept["rows"][0]["tier"] == "放心"
    assert ut.for_page(ut.FROM, {}, ["6"], situ, study, close, now=after)["late"] is True
    assert ut.for_page(ut.FROM - 1, {}, ["6"], situ, study, close, now=before) is None


def test_save_adds_one_field_and_never_writes_after_the_close(tmp_path):
    side = tmp_path / "p.json"
    side.write_text(json.dumps({"rows": [{"no": "6"}], "final": {"at": "t"}}), encoding="utf-8")
    got = {"at": "a", "version": ut.VERSION, "note": ut.NOTE, "rows": [_row(ON, "home")], "frozen": False, "late": False}
    assert not ut.save(side, {**got, "late": True}) and not ut.save(side, {**got, "frozen": True}) and not ut.save(side, None)
    assert ut.save(side, got) and not ut.save(side, {**got, "at": "b"})          # 逐场没变不重写
    doc = json.loads(side.read_text(encoding="utf-8"))
    assert set(doc) == {"rows", "final", ut.FIELD} and doc["final"] == {"at": "t"} and doc[ut.FIELD]["at"] == "a"


def test_check_reports_missing_mismatch_and_final_that_leans_on_the_tiers():
    row = _row(ON, "home")
    got = {"at": "a", "rows": [row], "frozen": False, "late": False}
    side = {"rows": [{"no": "6"}], ut.FIELD: {"rows": [row]}, "final": {}}
    page = ut.block_html(got)
    assert ut.check(side, ut.FROM, page) == ["翻车面三档（试行）：警报 场 6；放心 没有；判不了 没有；和页面一致（只报不拦）"]
    assert "和页面不一致：场 6" in ut.check(side, ut.FROM, page.replace("6:警报", "6:放心"))[0]
    assert "没有 upset_tiers" in ut.check({"rows": [{"no": "6"}]}, ut.FROM, page)[0]
    assert "缺场 7" in ut.check({**side, "rows": [{"no": "6"}, {"no": "7"}]}, ut.FROM, page)[0]
    assert "不能当票面依据" in ut.check({**side, "final": {"why": "警报档，改双"}}, ut.FROM, page)[1]
    assert ut.check(side, ut.FROM - 1, page) == []


def test_always_on_marks_leave_the_board_but_exceptions_stay():
    assert ut.plain_flip("乙·真实·价内·反击 → 1(20)") == "乙·反击 → 1(20)"
    assert ut.plain_flip("乙·弱·未价·反击 → 1(20)") == "乙·弱·未价·反击 → 1(20)"
    m = {"scores": {"conflict": False, "value": True}, "hole": {"level": 3, "priced": "价内"},
         "veto": {"items": ["锚方 fail"]}, "fight": {"value": True}, "fatigue": {"short": "疲劳两步·高×中"}}
    old, new = packet_merged.board_chips(m, str), packet_merged.board_chips(m, str, lit=False)
    assert "洞在热门 3 级·价内" in old and "疲劳两步" in old
    assert "洞在热门" not in new and "疲劳两步" not in new and "锚方 fail" in new and "打架" in new
    entry = {"card": {"situations": {"warn2": True}, "predictions": {}}}
    assert "局面 1" in packet_situ.board_tag(entry) and packet_situ.board_tag(entry, count=False) == ""


def test_banker_says_the_upset_number_is_the_market_price():
    card = {"probs": {"upset": 0.40, "dog_win": 0.18}, "flagged": ["upset"]}
    assert "翻车 40%（过门槛）" in packet_banker._s1_text(card, [])
    new = packet_banker._s1_text(card, [], implied=True)
    assert "翻车 40%（市场价反推，不是独立判断）" in new and "过门槛" not in new


def test_packet_page_writes_the_sidecar_only_for_the_real_page_from_the_start_issue(tmp_path, monkeypatch):
    data = _issue(tmp_path)
    root = data if data is not None else tmp_path
    side = next(root.rglob(f"{ISSUE}-packet.json"))
    base = side.parent.parent
    monkeypatch.setattr(ut, "FROM", int(ISSUE) + 1)          # 旧期：没有区块、没有样式、不写旁车
    assert "ut-box" not in packet_page.render(packet_page.load(base, ISSUE))
    monkeypatch.setattr(ut, "FROM", int(ISSUE))
    real = ut.for_page
    monkeypatch.setattr(ut, "for_page", lambda *a, **k: real(*a, now=datetime(2026, 11, 28, 9, tzinfo=BJ)))
    run = lambda *x: CliRunner().invoke(app, ["judgment", "packet-page", "--issue", ISSUE, "--data-dir", str(base), *x])  # noqa: E731
    before = side.read_text(encoding="utf-8")
    assert run("--out", str(tmp_path / "o.html")).exit_code == 0 and side.read_text(encoding="utf-8") == before
    assert run().exit_code == 0
    doc = json.loads(side.read_text(encoding="utf-8"))
    assert [r["no"] for r in doc[ut.FIELD]["rows"]] == [str(r["no"]) for r in doc["rows"]]
    page = side.with_name(f"{ISSUE}-packet.html").read_text(encoding="utf-8")
    assert ut.NOTE in page and 'id="s1x"' in page and 'id="fi"' in page
    assert "和页面一致" in ut.check(doc, ISSUE, page)[0]


def test_a_hole_side_the_final_changed_is_named_and_the_tier_stays():
    """Jun 2026-12-29「读研究原件」：档位不变，只多一句；没改判、没写、不分档的场不出。"""
    base = {"no": "6", "tier": ut.ALERT, "fav": "3", "p": 0.6, "hole": "fav", "core3": False, "core": [], "on": ["洞在热门"], "gap": []}

    def final(side):
        return {"t1": [{"no": 6, "hole_side": side}]}

    for side, want in (("两边", "两边都有洞"), ("客", "洞在对手"), ("无", "没有洞")):
        card = ut.card_html(base, final(side))
        assert f"终审改判为{want}，三档按研究原件读（洞在热门）" in card and ">警报<" in card
        box = ut.block_html({"rows": [base]}, final(side))
        assert f">场 6</a>（警报）{want}" in box and 'data-upset-tiers="6:警报"' in box
    for r, f in ((base, final("主")), (base, None), (base, {"t1": []}), (base, final("待定")),
                 ({**base, "tier": ut.NA, "hole": None}, final("两边"))):
        assert "改判" not in ut.card_html(r, f) and "改判" not in ut.block_html({"rows": [r]}, f)
    away = {**base, "fav": "0"}
    assert ut.rejudged(away, final("客")) is None and ut.rejudged(away, final("主")) == "洞在对手"
