"""F29 类型卡五类外部逐类再校准（2026-12-21 Jun「登记，照例走内核正式登记」）：
系数、取场、读数与进度。"""
from __future__ import annotations

import math
from pathlib import Path

import pytest

from nutmeg.decision import card_recal as cr
from nutmeg.decision import match_types as mt
from nutmeg.decision.rsi_prereg import lane, load_registry_doc, require_external_first
from nutmeg.decision.s1_situations import MatchView, corrected
from nutmeg.ontology.rsi.models import Falsifier, Verdict

_REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
_HEAD = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,AvgCH,AvgCD,AvgCA\n"


def _doc() -> dict:
    return load_registry_doc(_REG / "F29.json")


def test_registry_doc_freezes_the_module_constants():
    doc = _doc()
    assert {t: (v["a"], v["b"]) for t, v in doc["frozen_coefficients"].items()} == cr.COEFS
    assert doc["window"] == {k: cr.F29[k] for k in ("date_from", "n_min", "date_to", "own_min")}
    assert doc["falsifier"]["n_min"] == cr.F29["n_min"] and doc["falsifier"]["looks"] == 1
    assert doc["exits"] == {"on_survived": "none", "on_falsified": "none", "on_expired": "none"}
    assert doc["authorization"]["words"] == "登记，照例走内核正式登记"
    assert lane(doc) == "display" and doc["min_tier"] == "price_only"
    require_external_first(doc)                 # 能回溯 → 要外部证据；§25.2 留出段读数够


def test_recal_is_the_logistic_on_the_logit():
    a, b = cr.COEFS["cagey"]
    p = 0.3
    assert cr.recal(p, "cagey") == pytest.approx(1 / (1 + math.exp(-(a + b * math.log(p / 0.7)))))
    assert 0 < cr.recal(0.0, "rout") < 0.01 and 0.99 < cr.recal(1.0, "rout") < 1


def test_seasons_cross_the_summer():
    assert cr.seasons_between("2026-12-22", "2027-12-31") == ["2627", "2728"]
    assert cr.seasons_between("2026-12-22", "2027-03-01") == ["2627"]


def _csv(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_HEAD + "".join(line + "\n" for line in lines), encoding="utf-8")


def test_fd_rows_scope_dedupe_and_seasons(tmp_path):
    live = tmp_path / "external" / "football-data-live"
    _csv(live / "2627" / "E0.csv", [
        "E0,21/12/2026,15:00,A,B,1,0,1.50,4.20,6.50",      # 登记日：不计
        "E0,22/12/2026,15:00,C,D,2,2,2.10,3.40,3.60",
        "E0,22/12/2026,15:00,C,D,2,2,2.10,3.40,3.60",      # 重复：去重
        "E0,23/12/2026,15:00,E,F,,,2.10,3.40,3.60",        # 没赛果：不计
        "E0,23/12/2026,15:00,G,H,0,0,,3.40,3.60",          # 缺收盘均价：不计
    ])
    _csv(live / "2627" / "SC3.csv", ["SC3,22/12/26,15:00,I,J,0,3,3.00,3.30,2.30"])
    _csv(live / "2728" / "D1.csv", ["D1,15/08/2027,15:30,K,L,1,1,1.90,3.60,4.00"])
    _csv(live / "2627" / "XX.csv", ["XX,22/12/2026,15:00,M,N,1,1,1.90,3.60,4.00"])  # 不在 22 个级别
    rows = cr.fd_rows(tmp_path)
    assert [r["id"] for r in rows] == ["E0|2026-12-22|C|D", "SC3|2026-12-22|I|J",
                                       "D1|2027-08-15|K|L"]
    assert sum(rows[0]["fair"].values()) == pytest.approx(1)
    assert rows[1]["ft"] == (0, 3)


def _view(key, day, *, ft=(1, 0), src="read_time", prospective=True, fav_p=0.6):
    rest = (1 - fav_p) / 2
    fair = {"3": fav_p, "1": rest, "0": rest}
    return MatchView(key=key, day=day, kickoff=f"{day}T20:00:00+08:00", fair=fair,
                     fair_c=corrected(fair), price_src=src, competition="英超", load_fav=None,
                     load_dog=None, research={"prospective": prospective},
                     face=None if ft is None else ("3" if ft[0] > ft[1] else
                                                    "1" if ft[0] == ft[1] else "0"), ft=ft)


def test_own_rows_only_prospective_read_time_scored_from_start():
    views = [_view("a", "2026-12-21"), _view("b", "2026-12-22"),
             _view("c", "2026-12-22", src="sporttery"), _view("d", "2026-12-23", ft=None),
             _view("e", "2026-12-23", prospective=False), _view("f", "2026-12-24")]
    assert [r["id"] for r in cr.own_rows(views)] == ["b", "f"]


def test_row_diffs_match_a_direct_computation():
    fair = {"3": 0.62, "1": 0.22, "0": 0.16}
    rows = [{"id": "x", "day": "2026-12-22", "fair": fair, "ft": (0, 0)}]
    diffs, days = cr.row_diffs(rows)
    cur = mt.implied(fair)
    want = []
    for t, y in (("upset", 1), ("stalemate", 1), ("cagey", 1), ("shootout", 0), ("rout", 0)):
        q = cr.recal(cur[t], t)
        p = min(max(cur[t], 1e-4), 1 - 1e-4)
        want.append((-math.log(q) if y else -math.log(1 - q))
                    - (-math.log(p) if y else -math.log(1 - p)))
    assert diffs == pytest.approx(want, abs=1e-12) and days == ["2026-12-22"] * 5
    cool = [{"id": "y", "day": "2026-12-22", "fair": {"3": 0.5, "1": 0.27, "0": 0.23},
             "ft": (0, 1)}]
    assert len(cr.row_diffs(cool)[0]) == 4      # 不到 57%：翻车不计


def test_pin_refuses_a_changed_type_table(monkeypatch):
    monkeypatch.setattr(mt, "VERSION", "t1")
    with pytest.raises(ValueError, match="rsi amend"):
        cr.row_diffs([{"id": "x", "day": "2026-12-22", "fair": {"3": .5, "1": .3, "0": .2},
                       "ft": (1, 0)}])


def _ext(n, day="2027-01-02"):
    out = []
    for i in range(n):
        fav = 0.45 + (i % 7) * 0.05
        out.append({"id": f"E0|{day}|h{i:03d}|a", "day": day,
                    "fair": {"3": fav, "1": (1 - fav) * 0.55, "0": (1 - fav) * 0.45},
                    "ft": [(0, 0), (1, 0), (2, 2), (3, 0), (0, 1), (1, 1), (2, 1)][i % 7]})
    return out


def test_progress_only_before_the_threshold_and_no_readings_shown():
    win = {"date_from": "2026-12-22", "n_min": 6100, "date_to": "2027-12-31", "own_min": 300}
    g, note = cr.grade_f29(_ext(10), _ext(3), window=win, falsifier={"n_min": 6100},
                           today="2027-01-10")
    assert g is None and "10/6100" in note and "不写 grade" in note
    assert "+" not in note and "−" not in note


def test_grade_composes_the_edge_from_both_conditions():
    win = {"date_from": "2026-12-22", "n_min": 20, "date_to": "2027-12-31", "own_min": 5}
    ext = _ext(14, "2027-01-02") + _ext(14, "2027-01-03")
    own = [{**r, "id": f"own{i}"} for i, r in enumerate(_ext(6, "2027-01-03"))]
    own_late = [{**r, "id": f"late{i}"} for i, r in enumerate(_ext(4, "2027-01-04"))]
    g, note = cr.grade_f29(ext, own + own_late, window=win, falsifier={"n_min": 20},
                           today="2027-02-01")
    r = cr.f29_reading(ext, own + own_late, n_min=20)
    assert r["n_ext"] == 20 and r["n_own"] == 6 and r["cutoff"] == "2027-01-03"
    m, lo, hi = r["ext"]
    assert g.n_cum == 20 and g.metric_value_pp == pytest.approx(m * 1000)
    assert g.ci_low_pp == pytest.approx(lo * 1000)
    assert g.ci_high_pp == pytest.approx(max(hi, r["own"][0]) * 1000)
    assert g.cost_axis_pp == pytest.approx(r["own"][0] * 1000)
    assert "late0" not in g.selected_keys and "外部前 20 场" in note
    f = Falsifier.from_dict(_doc()["falsifier"] | {"n_min": 20})
    # 合成的边：外部上沿与深研点估计都 ≤ 0 才成立；外部下沿 > 0 证伪
    assert f.evaluate(n_cum=20, ci_low=-0.9, ci_high=-0.1) is Verdict.SURVIVED
    assert f.evaluate(n_cum=20, ci_low=-0.9, ci_high=+0.2) is Verdict.INCONCLUSIVE
    assert f.evaluate(n_cum=20, ci_low=+0.1, ci_high=+0.5) is Verdict.FALSIFIED


def test_waits_for_enough_research_matches_then_expires_with_what_it_has():
    win = {"date_from": "2026-12-22", "n_min": 20, "date_to": "2027-12-31", "own_min": 5}
    ext = _ext(25)
    g, note = cr.grade_f29(ext, _ext(2), window=win, falsifier={"n_min": 20},
                           today="2027-02-01")
    assert g is None and "深研场 2（至少 5）" in note
    g, note = cr.grade_f29(ext[:8], [], window=win, falsifier={"n_min": 20},
                           today="2028-01-01")
    assert g.n_cum == 8 and g.cost_axis_pp is None and "到期" in note


def test_cache_reuses_implied_probabilities():
    cache: dict = {}
    rows = _ext(7)
    first = cr.row_diffs(rows, cache=cache)
    assert len(cache) == 7
    assert cr.row_diffs(rows, cache=cache) == first
