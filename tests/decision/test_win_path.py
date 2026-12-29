"""弱方赢球路径计数（F31 草稿，Jun 2026-12-29）：没登记、没接线，只测口径。"""
import pytest

from nutmeg.decision import issue_tallies as it
from nutmeg.decision import win_path as wp

CLOSES = "2026-12-31T21:30:00+08:00"
HOME = {"3": 60.0, "1": 24.0, "0": 16.0}
AWAY = {"3": 28.0, "1": 22.0, "0": 50.0}
DRAW = {"3": 30.0, "1": 40.0, "0": 30.0}
RESULTS = "0 1 3 * 3 3 3 3 3 3 3 3 3 3".split()
PATHS = {1: "薄", 2: "无", 3: "薄", 4: "薄", 5: "他首发时薄", 6: None, 7: "薄", 8: "薄"}


def _packet(**final):
    rows = [{"no": str(n), "market": HOME} for n in range(1, 15)]
    rows[2]["market"] = AWAY                                # 场 3 弱方是主队，赢了
    rows[6]["market"] = DRAW                                # 场 7 平局最大：没有弱方
    rows[7] = {"no": "8"}                                   # 场 8 没价
    return {"built_at": "2026-12-31T12:00:00+08:00", "rows": rows,
            "final": {"at": "2026-12-31T14:00:00+08:00",
                      "t1": [{"no": n, "win_path": PATHS.get(n, "有")} for n in range(1, 15)],
                      **final}}


def _by(packet=None, issue="26191"):
    got = wp.tallies(issue, packet or _packet(), {}, RESULTS, source="t", sale_deadline=CLOSES)
    return {r["counter"]: r for r in got}


def test_counts_the_underdog_by_price_and_keeps_gaps_out():
    got = _by()
    assert set(got) == set(wp.COUNTERS)
    low = got["winpath.low"]                                # 场 1、2、3；作废、平局最大、缺的都不进
    assert (low["hits"], low["total"]) == (2, 3)
    assert low["expected"] == pytest.approx(0.16 * 2 + 0.28)
    assert [got[c]["total"] for c in wp.VALUES.values()] == [6, 2, 1]     # 有 / 薄 / 无
    assert [got[c]["total"] for _, c in wp.BANDS] == [2, 0, 1]
    assert got["winpath.gap"]["hits"] == 3                  # 场 5 取值不规整、场 6 没写、场 8 没价


def test_old_issues_and_late_finals_are_not_counted():
    assert _by(issue="26190") == {}
    late = _by(_packet(at="2026-12-31T22:00:00+08:00"))
    assert late["winpath.low"]["total"] is None and "停售后" in late["winpath.low"]["note"]


def test_check_lines_name_irregular_values():
    lines = wp.check_lines(_packet(), "26191")
    assert len(lines) == 2 and "场 5" in lines[0] and "场 6" in lines[1]


def test_reading_stops_at_the_first_issue_that_fills_the_gate():
    def row(issue, counter, hits, total, p):
        return {"issue": issue, "counter": counter, "hits": hits, "total": total,
                "expected": p * total, "variance": p * (1 - p) * total}
    rows = [row(str(26191 + i), "winpath.low", h, 50, 0.2) for i, h in enumerate((5, 5, 40))]
    rows += [row(str(26191 + i), "winpath.has", 15, 50, 0.3) for i in range(3)]
    r = wp.reading(rows, n_min=100)
    assert r["crossed"] and r["issues"] == ["26191", "26192"] and r["n"] == 100
    assert r["metric_pp"] == pytest.approx(-10) and r["ci_high_pp"] < 0
    assert r["diff"]["metric_pp"] == pytest.approx(10)
    assert wp.progress(rows)["n"] == 150


def test_it_is_not_wired_into_the_ledger_yet():
    assert wp.PREFIX not in it.MECHANICAL_PREFIXES
