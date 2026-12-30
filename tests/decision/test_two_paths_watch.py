# ruff: noqa: E501
"""前瞻实验草稿 F33：两条路逐期谁盖中得多（Jun 2026-12-30「登记，先出登记稿给我看门槛」；未登记、未接线）。"""
import copy
from itertools import product

import pytest

from nutmeg.decision import issue_tallies
from nutmeg.decision import two_paths as tp
from nutmeg.decision import two_paths_watch as w
from tests.decision.test_two_paths import FAST, _doc, _packet

CLOSES = "2026-12-30T22:00:00+08:00"
ISSUE = "26191"
RESULTS = ["3"] * 14


def _case(**kw):
    packet = _packet() | {"built_at": "2026-12-30T09:00:00+08:00"}
    packet["final"]["at"] = "2026-12-30T09:30:00+08:00"
    return packet, tp.build(packet, _doc(), **{**FAST, "at": "2026-12-30T10:00:00+08:00", **kw})


def _by(packet, doc, results=RESULTS, issue=ISSUE):
    return {r["counter"]: r for r in w.tallies(issue, packet, doc, results, source="t", sale_deadline=CLOSES)}


def _tiny(main: list[dict], price: list[dict], fair: dict) -> dict:
    def path(ts):
        return {"sfc": {"faces": ts[0]}, "renjiu": {"tickets": [{"faces": t} for t in ts[1:]]}}

    return {"fair": fair, "main": path(main), "price": path(price)}


def test_net_reading_is_unbiased_and_its_variance_is_exact_when_a_match_sits_on_several_tickets():
    """市场价要是对的，读数期望正好是 0；同一场在两张票上的格牵连着，方差按场合算。"""
    fair = {"1": {"3": 0.5, "1": 0.3, "0": 0.2}, "2": {"3": 0.4, "1": 0.25, "0": 0.35}}
    doc = _tiny([{"1": "31", "2": "3"}, {"1": "31"}], [{"1": "3", "2": "310"}, {"1": "310"}], fair)
    mean = second = 0.0
    for a, b in product("310", repeat=2):
        ms = w.matches(doc, [a, b])
        p = fair["1"][a] * fair["2"][b]
        gap = sum(m["x"] - m["e"] for m in ms)
        mean, second = mean + p * gap, second + p * gap * gap
    assert mean == pytest.approx(0) and second == pytest.approx(sum(m["var"] for m in w.matches(doc, ["3", "3"])))


def test_covering_more_faces_alone_does_not_win():
    fair = {"1": {"3": 0.5, "1": 0.3, "0": 0.2}}
    (m,) = w.matches(_tiny([{"1": "310"}], [{"1": "3"}], fair), ["1"])
    assert (m["x"], m["e"]) == (1, pytest.approx(0.5))      # 多盖两面，预期就高 0.5
    assert w.matches(_tiny([{"1": "31"}], [{"1": "31"}], fair), ["1"]) == []
    assert w.matches(_tiny([{"1": "31"}], [{"1": "3"}], fair), ["*"]) == []


def test_tallies_cover_the_plan_and_match_the_tickets():
    packet, doc = _case()
    got = _by(packet, doc)
    assert set(got) == set(w.COUNTERS)
    assert got["paths.main_sfc"]["hits"] == 14 and got["paths.main_sfc"]["total"] == 14
    want = sum(sum(doc["fair"][n][f] for f in face) for n, face in doc["main"]["sfc"]["faces"].items())
    assert got["paths.main_sfc"]["expected"] == pytest.approx(want)
    assert (got["paths.main_rj_any"]["hits"], got["paths.main_rj_any"]["expected"]) == (1, doc["main"]["renjiu"]["any"])
    assert got["paths.cell_main"]["total"] == got["paths.cell_price"]["total"] == len(w.cross(doc, RESULTS)) > 0
    assert got["paths.dead_forced"]["total"] == 1 and got["paths.dead_judged"]["total"] >= 5
    assert got["paths.gap"]["hits"] == 0
    kept = {"issue", "counter", "hits", "total", "expected", "variance", "note", "source"}
    assert all({*r, "issue"} <= kept for r in got.values())


def test_flipped_jun_cells_compare_the_ruled_face_with_the_price_face():
    _, doc = _case()
    cell = {"no": "8", "main": "31", "price": "0", "flipped": True, "ruling": {"by": "jun", "face": "31"}}
    doc["cells"] = [cell, {**cell, "ticket": "rj1"}, {**cell, "no": "9", "ruling": {"by": "nutmeg-delegated", "face": "31"}}]
    (got,) = w.flips(doc, RESULTS)
    assert got["ruled"]["hit"] and not got["price"]["hit"]


def test_unusable_issues_only_record_the_reason():
    packet, doc = _case()
    assert _by(packet, doc, issue="26190") == {}
    changed = copy.deepcopy(packet)
    changed["final"]["sfc"]["faces"]["7"] = "30"
    for p, d, word in ((packet, None, "没有 two_paths"), (packet, {**doc, "at": "2026-12-30T22:00:00+08:00"}, "不是停售前"),
                       (changed, doc, "主形改过"), (packet, _case(sfc_cap=64)[1], "不是同一预算")):
        got = _by(p, d)
        assert got["paths.net"]["total"] is None and word in got["paths.net"]["note"]
        assert (got["paths.gap"]["hits"], got["paths.gap"]["total"]) == (1, 1)


def test_void_matches_drop_out():
    packet, doc = _case()
    got = _by(packet, doc, ["*", *RESULTS[1:]])
    assert got["paths.main_sfc"]["total"] == 13 and "paths.main_rj_any" not in got


def test_retro_lines_follow_kickoff_order_and_name_the_kind_of_the_dead_cell():
    packet, doc = _case()
    kick = {"sale_deadline": CLOSES, "matches": [{"match_no": i, "kickoff_bj": f"2026-12-31 {23 - i:02d}:00"} for i in range(1, 15)]}
    results = ["3"] * 5 + ["1"] + ["3"] * 7 + ["0"]
    main = next(r for r in w.survival(packet, doc, results, kick) if (r["path"], r["ticket"]) == ("main", "sfc"))
    assert main["alive"] == 0 and [d[0] for d in main["dead"]] == ["14", "6"]      # 场 14 最早开球
    assert [d[3] for d in main["dead"]][0] == "双的排面" and main["dead"][1][3].startswith("帽逼单")
    text = "\n".join(w.retro_lines(ISSUE, packet, doc, results, issue_doc=kick))
    assert "| 胜负彩 | 主形 | 12/14 | 第 1 场死 |" in text and "按价预期" in text and "累计满门槛前不出" in text
    assert "按场号排" in "\n".join(w.retro_lines(ISSUE, packet, doc, results, issue_doc={"sale_deadline": CLOSES}))
    assert w.retro_lines("26190", packet, doc, results, issue_doc=kick) == []


def _net(i, hits, total=50, expected=5.0, variance=20.0):
    return {"issue": str(26191 + i), "counter": w.MAIN, "hits": hits, "total": total, "expected": expected, "variance": variance}


@pytest.mark.parametrize(("hits", "verdict"), [(30, "主形"), (5, "看不出"), (-20, "按价形")])
def test_reading_judges_once_at_the_first_issue_that_fills_the_gate(hits, verdict):
    rows = [_net(0, hits), _net(1, hits), _net(2, 500)]
    got = w.reading(rows, n_min=100)
    assert got["issues"] == ["26191", "26192"] and got["crossed"] and got["verdict"] == verdict
    assert got["metric_pp"] == pytest.approx(hits * 2 - 10)
    assert w.reading(rows, n_min=1000)["verdict"] is None


def test_progress_shows_no_outcome_and_the_draft_is_not_wired():
    assert w.progress([_net(0, 7), _net(1, -3)]) == {"n": 100, "gate": w.READ_AT, "left": w.READ_AT - 100, "issues": 2}
    assert not any(c.startswith(w.PREFIX) for c in issue_tallies.COUNTERS)
