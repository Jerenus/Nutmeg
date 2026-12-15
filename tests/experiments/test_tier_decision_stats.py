import json
import math

from experiments.tier_decision_stats import (
    ITEM,
    default_kind,
    direction,
    event_value,
    flip_label,
    group_stats,
    hole_side,
    items_of,
    lift,
    merge_section,
    phi,
    resid,
)


def test_default_kind_is_relative_to_favourite():
    assert default_kind("3", "3") == "单热门"
    assert default_kind("0", "3") == "单非热门"
    assert default_kind("31", "3") == "双(热+平)"
    assert default_kind("30", "0") == "双(热+冷)"
    assert default_kind("10", "3") == "双(平+冷)"
    assert default_kind("310", "0") == "包"
    assert default_kind("丢", "3") == "丢"
    assert default_kind(None, "3") == "丢"


def test_hole_side_and_flip_label_parse_packet_text():
    assert hole_side("锚方（维京）·防线·价内") == "anchor"
    assert hole_side("弱方·组织·价内") == "dog"
    assert hole_side("两边·进攻·价内") == "both"
    assert hole_side("无·价内") == "none"
    assert hole_side(None) is None
    assert flip_label("费耶诺德·真实·价内·打身后 → 0(35)") == "real"
    assert flip_label("格拉茨·弱·价内·低位+定位球 → 1(15)") == "weak"
    assert flip_label("南安普顿·强·价内·长传") == "strong"
    assert flip_label("—") is None


def test_resid_and_lift():
    r = resid([1, 0, 1, 1], [0.5, 0.5, 0.5, 0.5])
    assert r["n"] == 4 and r["hit"] == 3
    assert math.isclose(r["res"], 0.25)
    assert r["lo"] < r["res"] < r["hi"]
    empty = resid([], [])
    assert empty["n"] == 0 and empty["res"] != empty["res"]
    d = lift(r, resid([0, 0], [0.5, 0.5]))
    assert math.isclose(d["d"], 0.75)


def test_phi_extremes():
    assert math.isclose(phi([True, False, True, False], [True, False, True, False]), 1.0)
    assert math.isclose(phi([True, False, True, False], [False, True, False, True]), -1.0)
    assert phi([True, True], [True, False]) != phi([True, True], [True, False])   # 一列恒定 → nan


def _row(y: str, p=(0.6, 0.25, 0.15), **x):
    return {"tier": {"raw": "b"}, "p": dict(zip(("fav", "draw", "dog"), p, strict=True)),
            "y": {o: int(o == y) for o in ("fav", "draw", "dog")}, "x": x}


def test_direction_reads_largest_lift():
    yes = group_stats([_row("draw")] * 6 + [_row("fav")] * 4)
    no = group_stats([_row("fav")] * 9 + [_row("dog")])
    name, d = direction(yes, no)
    assert name == "推平" and d > 0.3
    flat = group_stats([_row("fav")] * 6 + [_row("draw")] * 2 + [_row("dog")] * 2)
    assert direction(flat, flat)[0] == "中性"


def test_items_of_reads_veto_and_flags():
    row = {"tier": "B", "k": 1, "n": 5, "marks": {"1": "✗", "2": "✗", "3": "✓", "4": "✗", "5": "✗"},
           "hole": "锚方·防线·价内", "flip": "某队·真实·价内·定位球 → 1(20)",
           "consistency": "打架（状态）",
           "flags": ["真实·洞在热门 F20", "边线↓"], "default": "31", "converged": True}
    leg = {"fair": {"home": 0.66, "draw": 0.2, "away": 0.14}, "anchor_integrity": "fail",
           "license_questions": {"q3a_opponent_scores": True, "q5_no_rotation_window": False},
           "rubric": {"items": {"S_crash_candidate": {"answer": "no"},
                                "S_draw_mode": {"answer": "no"}}},
           "research_stance": {"face": "3", "structure": "double", "cover": "1", "confidence": 3}}
    x = items_of(row, leg, None, "3", 2)
    assert x["bb3"] is True and x["bb1"] is False and x["bb_bottom"] is False
    assert x["anchor_fail"] is True and x["rotation"] is True and x["warn_ge2"] is True
    assert x["bb_veto_none"] is False
    assert x["f20"] and x["fight"] and x["edge_down"]
    assert x["hole_anchor"] is True and x["two_gates"] is True and x["flip_real"] is True
    assert x["draw_top3"] is True and x["analyst_cover_draw"] is True
    assert x["analyst_not_fav"] is False
    assert x["c1"] is None and x["a_all"] is None          # 档专属条件不跨档
    assert x["c1new"] is False                              # 研究保平＝市场第二面


def test_event_value_flips_negative_items():
    r = {"x": {"bb1": True, "f20": False}}
    assert event_value(r, ITEM["bb1"]) is False     # ① 成立＝「热门不能零封」这件事没发生
    assert event_value(r, ITEM["f20"]) is False
    assert event_value({"x": {}}, ITEM["bb1"]) is None


def test_merge_section_skips_definitional_pairs():
    rows = []
    for i in range(40):
        hole = i < 20
        rows.append({**_row("draw" if hole and i % 2 else "fav"),
                     "x": {"hole_anchor": hole, "two_gates": hole, "f20": hole and i < 10,
                           "hole_unpriced": False, "hole_anchor_unpriced": False}})
    lines, cands = merge_section(rows, ("b",))
    text = "\n".join(lines)
    assert "定义包含/互补" in text          # 洞在锚方 ↔ 两道门 是定义包含
    assert all({c["a"].key, c["b"].key} != {"hole_anchor", "two_gates"} for c in cands)


def test_merged_history_groups_rows_by_raw_tier_and_merged_event():
    from experiments.tier_decision_stats import merged_history

    def row(tier, fav, veto, level):
        return {"tier": {"raw": tier}, "p": {"fav": 0.7, "draw": 0.2, "dog": 0.1},
                "y": {"fav": int(fav), "draw": int(not fav), "dog": 0},
                "m": {"scores": True, "hole": level >= 1, "veto": veto, "fight": None,
                      "hole_level": level, "scores_conflict": False}}
    rows = [row("B", True, False, 0), row("B", False, True, 3), row("B", True, True, 1),
            row("C", True, False, 0)]
    got = merged_history(rows, 26152, 26182, {"issues": 31})
    assert got["kind"] == "tier-decision-merged-history" and got["last"] == 26182
    b = got["tiers"]["B"]
    assert b["all"]["n"] == 3 and abs(b["all"]["open_fav"] - 2 / 3) < 1e-9
    assert b["items"]["veto"]["yes"]["n"] == 2 and b["items"]["veto"]["yes"]["open_fav"] == 0.5
    assert b["items"]["fight"]["unknown"] == 3
    assert b["hole_levels"]["3"]["n"] == 1 and b["hole_levels"]["2"]["n"] == 0
    assert got["tiers"]["A"]["all"]["n"] == 0 and got["tiers"]["A"]["all"]["open_fav"] is None
    json.dumps(got)          # 页面读的是 JSON：不能带 NaN


def test_merged_json_creates_missing_parent_dir(tmp_path, monkeypatch):
    import experiments.tier_decision_stats as tds

    monkeypatch.setattr(tds, "load_rows", lambda data, first, last: ([], {}))
    monkeypatch.setattr(tds, "merged_history", lambda rows, first, last, meta: {"ok": 1})
    out = tmp_path / "reports" / "tier-history" / "26185.json"
    tds.main(["--data", str(tmp_path), "--merged-json", str(out), "--no-report"])
    assert json.loads(out.read_text()) == {"ok": 1}
