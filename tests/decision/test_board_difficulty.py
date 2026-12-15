"""今日盘面难度：P9 的算法与回测同口径、参考分布的读法、票形对上回测成绩（2026-12-14）。"""
import json
import math

import pytest

from nutmeg.decision import board_difficulty as bd


def _board(tops):
    """每场最大面给定，另两面平分余下的概率（P9 只看最大面）。"""
    return [{"3": t, "1": (1 - t) / 2, "0": (1 - t) / 2} for t in tops]


def test_p9_multiplies_the_nine_strongest_favourites_and_drops_the_rest():
    tops = [0.40, 0.80, 0.55, 0.62, 0.70, 0.45, 0.66, 0.50, 0.75, 0.58, 0.35, 0.42, 0.48, 0.60]
    want = math.prod(sorted(tops, reverse=True)[:9])
    assert bd.p9(_board(tops)) == pytest.approx(want)
    assert bd.log_p9(_board(tops)) == pytest.approx(math.log(want))
    # 最大面可以在任一面：客队热门也一样取它
    away = [{"3": 0.2, "1": 0.25, "0": 0.55}] * 9
    assert bd.p9(away) == pytest.approx(0.55 ** 9)


def test_p9_needs_nine_priced_matches():
    assert bd.p9(_board([0.6] * 8)) is None
    assert bd.p9(_board([0.6] * 8) + [{"3": 0.5, "1": None, "0": 0.2}]) is None


def test_p9_matches_the_backtest_metric_on_the_same_board():
    """回测的 lfav9 现在就是 log_p9；这里钉住它与旧写法（排序取前 9 求 log 和）相等。"""
    board = _board([0.71, 0.52, 0.66, 0.48, 0.81, 0.44, 0.59, 0.63, 0.57, 0.39, 0.46, 0.68])
    ps = sorted((max(m.values()) for m in board), reverse=True)
    assert bd.log_p9(board) == pytest.approx(sum(math.log(p) for p in ps[:9]))


REF = {"log_p9": {"1": -6.0, "2": -5.5, "3": -5.0, "4": -4.5, "5": -4.0},
       "fit": {"intercept": 3.46, "slope": -0.977, "resid_sd": 1.91},
       "terciles": [-5.2, -4.4], "sample": {"from": "1", "to": "5", "n": 5},
       "shapes": {
           "R-2单7双": {"kind": "plain", "channel": "renjiu", "mult": 1, "singles": 2,
                       "doubles": 7, "packs": 0, "hits": 27, "n": 150, "roi": 0.10,
                       "roi_ex_top": -0.32},
           "R-2单7双×2(¥512)": {"kind": "plain", "channel": "renjiu", "mult": 2, "singles": 2,
                               "doubles": 7, "packs": 0, "hits": 27, "n": 150},
           "R-2单7双(比值挑单)": {"kind": "ratio", "channel": "renjiu", "mult": 1, "singles": 2,
                                "doubles": 7, "packs": 0, "hits": 28, "n": 150},
           "R-白防线(¥256)": {"kind": "white_line", "channel": "renjiu", "mult": 1,
                             "budget": 256, "hits": 23, "n": 150},
           "R-白防线(¥512)": {"kind": "white_line", "channel": "renjiu", "mult": 1,
                             "budget": 512, "hits": 25, "n": 150},
           "R-丢光C(帽520)": {"kind": "drop_c", "channel": "renjiu", "mult": 1, "hits": 20,
                             "n": 149},
           "S-7单7双(¥256)": {"kind": "plain", "channel": "sfc", "mult": 1, "singles": 7,
                             "doubles": 7, "packs": 0, "hits": 0, "n": 150}}}


def test_read_places_today_in_the_reference_and_converts_with_the_regression():
    got = bd.read(-5.0, REF)
    assert got["pct"] == pytest.approx(3 / 5) and got["n"] == 5 and got["band"] == "中"
    mu = 3.46 - 0.977 * -5.0
    assert got["median"] == pytest.approx(math.exp(mu))
    assert got["lo"] == pytest.approx(math.exp(mu - 1.2816 * 1.91))
    assert got["hi"] == pytest.approx(math.exp(mu + 1.2816 * 1.91))
    assert bd.read(-6.0, REF)["band"] == "难" and bd.read(-4.0, REF)["band"] == "易"
    assert bd.read(None, REF) is None and bd.read(-5.0, None) is None


def test_reference_reads_the_latest_summary_and_rejects_broken_files(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    assert bd.reference(tmp_path) is None
    (reports / "2026-12-01-shape-difficulty-summary.json").write_text(json.dumps(REF), "utf-8")
    (reports / "2026-12-14-shape-difficulty-summary.json").write_text(
        json.dumps({**REF, "sample": {"n": 150}}), "utf-8")
    ref = bd.reference(tmp_path)
    assert ref["file"] == "2026-12-14-shape-difficulty-summary.json" and ref["sample"]["n"] == 150
    (reports / "2026-12-15-shape-difficulty-summary.json").write_text(
        json.dumps({"log_p9": {}}), "utf-8")
    assert bd.reference(tmp_path) is None


def test_packet_shapes_find_their_mechanical_twin_in_the_backtest():
    nine = {str(n): "31" for n in range(1, 8)} | {"8": "3", "9": "0"}
    assert bd.history_for({"label": "字典主形 2单7双", "faces": nine}, REF)["name"] == "R-2单7双"
    white = {"label": "2单7双（白防线形）", "faces": nine, "price": 256}
    assert bd.history_for(white, REF)["name"] == "R-白防线(¥256)"
    assert bd.history_for({**white, "price": 512}, REF)["name"] == "R-白防线(¥512)"
    assert bd.history_for({"label": "丢光 C 档形", "faces": nine}, REF)["name"] == "R-丢光C(帽520)"
    assert bd.history_for({"label": "初稿（刹车档）", "faces": nine}, REF) is None
    packed = {**nine, "1": "310"}
    assert bd.history_for({"label": "帽内 max-P", "faces": packed}, REF) is None
    fourteen = {str(n): ("3" if n <= 7 else "31") for n in range(1, 15)}
    sfc = bd.history_for({"label": "胜负彩参考", "faces": fourteen}, REF)
    assert sfc["name"] == "S-7单7双(¥256)"
    assert bd.history_for({"label": "x", "faces": {"1": "3"}}, REF) is None
    assert bd.history_for({"label": "x", "faces": nine}, None) is None


def test_reference_prefers_the_800_cap_summary_and_falls_back_to_the_old_one(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "2026-12-14-shape-difficulty-summary.json").write_text(json.dumps(REF), "utf-8")
    assert bd.reference(tmp_path)["file"] == "2026-12-14-shape-difficulty-summary.json"
    (reports / "2026-12-13-shape-difficulty-summary-800.json").write_text(
        json.dumps({**REF, "slip_cap": 800}), "utf-8")
    ref = bd.reference(tmp_path)
    assert ref["file"] == "2026-12-13-shape-difficulty-summary-800.json" and ref["slip_cap"] == 800


REF800 = {**REF, "slip_cap": 800, "shapes": {
    "R-丢光C(帽800)": {"kind": "drop_c", "channel": "renjiu", "mult": 1, "cap": 800,
                      "hits": 22, "n": 149},
    **REF["shapes"],
    "R-2单6双1包(¥384)": {"kind": "plain", "channel": "renjiu", "mult": 1, "singles": 2,
                         "doubles": 6, "packs": 1, "hits": 30, "n": 150},
    "R-白防线(¥768)": {"kind": "white_line", "channel": "renjiu", "mult": 1, "budget": 768,
                      "hits": 25, "n": 150}}}


def test_the_800_cap_summary_matches_drop_c_at_800_the_pack_shape_and_the_768_white_line():
    nine = {str(n): "31" for n in range(1, 8)} | {"8": "3", "9": "0"}
    drop = bd.history_for({"label": "丢光 C 档形", "faces": nine}, REF800)
    assert drop["name"] == "R-丢光C(帽800)"
    packed = {**nine, "1": "310"}
    got = bd.history_for({"label": "2单6双1包（跟踪）", "faces": packed}, REF800)
    assert got["name"] == "R-2单6双1包(¥384)"
    white = {"label": "白防线形", "faces": nine}
    assert bd.history_for({**white, "price": 256}, REF800)["name"] == "R-白防线(¥256)"
    assert bd.history_for({**white, "price": 300}, REF800)["name"] == "R-白防线(¥512)"
    assert bd.history_for({**white, "price": 768}, REF800)["name"] == "R-白防线(¥768)"
    assert bd.history_for(white, REF800)["name"] == "R-白防线(¥256)"


def _item(rank, name, *, mult=None, sfc=None, switched=False, analysis="中"):
    return {"rank": rank, "name": name, "n": 21, "pct": [0, 14.3], "p9": [0.001, 0.0034],
            "nine_all": [1, 21], "prize_med": 10904, "prize_q": [1766, 17707], "big": 11,
            "shapes": {"R-2单7双": {"hits": 3, "n": 21, "roi": 1.53, "roi_ex_top": -0.81,
                                  "med_prize": 784}},
            "advice": {"main": "R-2单7双", "switched": switched, "best_alt": "R-白防线(¥256)",
                       "best_alt_ex_top": -0.48, "mult": mult, "sfc": sfc,
                       "sfc_hits": {"S-14单0双(¥2·14场单式)": 0, "S-6单7双1包(¥768)": 1},
                       "sfc_exp": {"S-14单0双(¥2·14场单式)": 0.004}, "analysis": analysis,
                       "pred_prize": 11480}}


FINE = {**REF, "bands": {"n_bands": 3, "cuts": [-5.2, -4.4],
                         "items": [_item(1, "难"), _item(2, "中", mult="×3 ¥768"), _item(3, "易")]}}


def test_fine_band_follows_the_cuts_and_needs_a_consistent_block():
    assert bd.fine_band(-6.0, FINE)["rank"] == 1 and bd.fine_band(-6.0, FINE)["of"] == 3
    assert bd.fine_band(-5.2, FINE)["rank"] == 2 and bd.fine_band(-1.0, FINE)["rank"] == 3
    assert bd.read(-5.0, FINE)["fine"]["name"] == "中"
    assert bd.fine_band(-5.0, REF) is None and bd.fine_band(None, FINE) is None
    broken = {**REF, "bands": {"cuts": [-5.0], "items": [_item(1, "a")] * 3}}
    assert bd.fine_band(-5.0, broken) is None


def test_advice_lines_say_what_the_backtest_says_including_no():
    lines = dict(bd.advice_lines(bd.fine_band(-6.0, FINE)))
    assert lines["任九主形"].startswith("2单7双：本档 3/21 期中") and "-81%" in lines["任九主形"]
    assert lines["倍投"].startswith("不倍投")
    assert lines["14 场"].startswith("不冲（本档 14 场单式一等 0/21")
    assert "6单7双1包 ¥768 1/21" in lines["14 场"]
    assert lines["分析价值"].startswith("中（") and "¥11,480" in lines["分析价值"]
    assert "不够换形" in lines["样本内另一形"]
    assert dict(bd.advice_lines(bd.fine_band(-5.0, FINE)))["倍投"] == "可以，×3 ¥768"
    assert bd.advice_lines(None) == []
