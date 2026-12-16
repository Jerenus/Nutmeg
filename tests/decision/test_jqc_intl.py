"""JQ1 修订（Jun 2026-12-16「体彩板缺的场用国际盘补价（改实验规则和代码）」）：
体彩价优先；本来要记缺票的那一次才对缺价的场用国际盘补价；只有胜平负没有进球数线不出；
票上逐场记价源与取数时刻；读数分「全体彩价 / 含补价」两组展示。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from nutmeg.decision import jqc_intl as X
from nutmeg.decision import jqc_model as M
from nutmeg.decision import jqc_paper as P
from nutmeg.decision.bj_time import BJ
from tests.decision.test_jqc_paper import _official, _view

ROOT = Path(__file__).resolve().parents[2]
FINAL = datetime(2026, 12, 16, 21, 0, tzinfo=BJ)
CLOCK = datetime(2026, 12, 16, 21, 0, 5, tzinfo=BJ)
ALIASES = {"阿贾克斯": "Ajax", "赫塔费": "Getafe", "亚特兰大": "Atalanta",
           "米亚尔比": "Mjallby AIF", "赫塔菲": "Getafe"}


def _titan(fair=None, names=None):
    fair = fair or {"home": 0.646, "draw": 0.200, "away": 0.154}

    def go(matches):
        out = {}
        for m in matches:
            out[m["no"]] = {"fair": dict(fair), "books": 15, "titan007_match_id": f"30{m['no']}",
                            "align_source": "schedule",
                            "names": names or ([{"阿贾克": "阿贾克斯", "亚特兰": "亚特兰大"}
                                                [m["home"]]],
                                               [{"赫塔费": "赫塔菲", "米亚尔": "米亚尔比"}
                                                [m["away"]]])}
        return out
    return go


def _espn(total=True, ml=(-215, 380, 550), line=3.5, home="Ajax Amsterdam",
          away="Getafe", extra=()):
    events = [{"id": "401915731", "date": "2026-12-17T20:00Z", "competitions": [{
        "competitors": [{"homeAway": "home", "team": {"displayName": home}},
                        {"homeAway": "away", "team": {"displayName": away}}]}]},
              {"id": "401915626", "date": "2026-12-17T20:00Z", "competitions": [{
                  "competitors": [{"homeAway": "home", "team": {"displayName": "Atalanta"}},
                                  {"homeAway": "away", "team": {"displayName": "Mjällby AIF"}}]}]},
              {"id": "999", "date": "2026-12-17T20:00Z", "competitions": [{
                  "competitors": [{"homeAway": "home", "team": {"displayName": "Fiorentina"}},
                                  {"homeAway": "away", "team": {"displayName": "Rapid Wien"}}]}]},
              *extra]
    calls = []

    def get(url):
        calls.append(url)
        if "/scoreboard" in url:
            return {"events": events}
        pc = {"provider": {"name": "DraftKings"},
              "homeTeamOdds": {"moneyLine": ml[0]}, "drawOdds": {"moneyLine": ml[1]},
              "awayTeamOdds": {"moneyLine": ml[2]}}
        if total:
            pc.update({"overUnder": line, "overOdds": 135.0, "underOdds": -170.0})
        return {"pickcenter": [pc]}
    get.calls = calls
    return get


def _fill(view, **kw):
    kw.setdefault("titan", _titan())
    kw.setdefault("get", _espn())
    return X.fill_missing(view, aliases=ALIASES, clock=lambda: CLOCK, **kw)


# ── λ 解法 ────────────────────────────────────────────────────────────────────
def test_solve_over_recovers_a_grid_point_from_three_way_and_one_half_line():
    lh, la = 1.9, 0.8
    lh_i, la_i, _m, totals = M._grid()
    g = int(np.argmin(np.abs(M.GRID[lh_i] - lh) + np.abs(M.GRID[la_i] - la)))
    three = M._three_way(0)[g]
    over = float(totals[g, 3:].sum())
    assert M.solve_over(three, 2.5, over) == pytest.approx((lh, la))
    with pytest.raises(ValueError):
        M.solve_over(three, 2.25, over)


# ── 认场 ──────────────────────────────────────────────────────────────────────
def test_english_names_and_hits_tolerate_accents_suffixes_and_translations():
    assert X.english_names("阿贾克", ["阿贾克斯"], ALIASES) == {"Ajax"}
    assert X.english_names("米亚尔", [], ALIASES) == {"Mjallby AIF"}    # 唯一前缀
    assert X.en_hit("Mjallby AIF", ["Mjällby AIF"])
    assert X.en_hit("Ajax", ["Ajax Amsterdam"])
    assert X.en_hit("Bayern München", ["Bayern Munich"])
    assert not X.en_hit("Getafe", ["Rapid Wien"])


# ── 补价 ──────────────────────────────────────────────────────────────────────
def test_fill_missing_prices_only_the_missing_matches_and_records_sources(tmp_path):
    view = _view(tmp_path, skip={1, 2})
    assert not view["complete"]
    out = _fill(view)
    assert out["complete"] and out["intl_filled"] == [1, 2]
    for m, before in zip(out["matches"], view["matches"], strict=True):
        if m["no"] in (3, 4):
            assert m["price"] == before["price"]                       # 体彩价原样
            continue
        p = m["price"]
        assert p["status"] == "ok" and p["how"] == X.HOW and p["goal_line"] == 3.5
        src = p["source"]
        assert src["three"]["source"] == "titan007" and src["three"]["books"] == 15
        assert src["totals"]["source"] == "espn:DraftKings"
        assert src["totals"]["fetched_at"] == CLOCK.isoformat(timespec="seconds")
        over_p = M.fair_list([1 + 135 / 100, 1 + 100 / 170])[0]
        assert p["over_p"] == pytest.approx(over_p)
        assert tuple(p["lambda"]) == M.solve_over(src["three"]["fair"], 3.5, over_p)


def test_three_way_only_without_any_totals_line_is_not_priced(tmp_path):
    out = _fill(_view(tmp_path, skip={1}), get=_espn(total=False))
    assert not out["complete"] and out["intl_filled"] == []
    p = out["matches"][0]["price"]
    assert p["status"] == "unknown" and p["missing"] == ["进球数"]
    assert "体彩" in p["why"] and "大小球" in p["why"]


def test_a_quarter_line_is_not_used(tmp_path):
    out = _fill(_view(tmp_path, skip={1}), get=_espn(line=2.75))
    assert not out["complete"] and "半球线" in out["matches"][0]["price"]["why"]


def test_espn_event_whose_three_way_disagrees_with_titan_is_treated_as_a_wrong_match(tmp_path):
    out = _fill(_view(tmp_path, skip={1}), get=_espn(ml=(300, 250, -120)))
    p = out["matches"][0]["price"]
    assert p["status"] == "unknown" and "疑似认错场" in p["why"]


def test_without_titan_both_names_must_match_and_draftkings_three_way_is_used(tmp_path):
    view = _view(tmp_path, skip={1})
    out = X.fill_missing(view, titan=lambda matches: {}, get=_espn(), clock=lambda: CLOCK,
                         aliases={"阿贾克斯": "Ajax", "赫塔费": "Getafe"})
    p = out["matches"][0]["price"]
    assert p["status"] == "ok" and p["source"]["three"]["source"] == "espn:DraftKings"
    # 只对上一边、又没有 titan 核对 → 不用
    one_side = X.fill_missing(view, titan=lambda matches: {}, get=_espn(), clock=lambda: CLOCK,
                              aliases={"阿贾克斯": "Ajax"})
    q = one_side["matches"][0]["price"]
    assert q["status"] == "unknown" and q["missing"] == ["胜平负", "进球数"]


def test_unreachable_sources_never_raise_they_only_leave_items_missing(tmp_path):
    def boom(_x):
        raise RuntimeError("down")
    out = X.fill_missing(_view(tmp_path, skip={1}), titan=boom, get=boom, aliases=ALIASES,
                         clock=lambda: CLOCK)
    assert not out["complete"] and "titan007" in " ".join(out["notes"])
    assert out["matches"][0]["price"]["missing"] == ["胜平负", "进球数"]


# ── 义务一轮 ──────────────────────────────────────────────────────────────────
def test_intl_fill_runs_only_at_the_attempt_that_would_record_a_gap(tmp_path):
    view = _view(tmp_path, skip={1, 2})
    called = []

    def intl(v):
        called.append(1)
        return _fill(v)
    early = P.run_day(tmp_path, day="2026-12-16", now=datetime(2026, 12, 16, 20, 0, tzinfo=BJ),
                      due_at="2026-12-17T03:30:00+08:00", view=view, official={}, intl=intl)
    assert early["status"] == "deferred" and called == []
    final = P.run_day(tmp_path, day="2026-12-16", now=FINAL, due_at="2026-12-17T03:30:00+08:00",
                      view=view, official={}, intl=intl)
    assert called == [1] and final["status"] == "done"
    assert final["ticketed"]["pricing"] == P.PRICING_INTL
    assert final["ticketed"]["intl_filled"] == [1, 2] and final["intl_fill"]["filled"] == [1, 2]
    doc = json.loads(P.ticket_path(tmp_path, "26264").read_text("utf-8"))
    assert doc["pricing"] == "intl_fill" and doc["intl_filled"] == [1, 2]
    assert doc["pricing_rule"].startswith("2026-12-16") and doc["prospective"] is True
    kinds = [m["price_source"]["kind"] for m in doc["matches"]]
    assert kinds == ["intl", "intl", "sporttery", "sporttery"]
    assert all(m["price_source"]["fetched_at"] for m in doc["matches"])
    assert doc["matches"][0]["sporttery_why"]
    assert set(doc["tickets"]) == {"R2", "R2E", "E2"}
    assert not (tmp_path / "betslips.jsonl").exists()


def test_full_sporttery_prices_never_touch_the_intl_path(tmp_path):
    def intl(_v):
        raise AssertionError("不该调用")
    s = P.run_day(tmp_path, day="2026-12-16", now=FINAL, due_at=None, view=_view(tmp_path),
                  official={}, intl=intl)
    doc = json.loads(P.ticket_path(tmp_path, "26264").read_text("utf-8"))
    assert s["ticketed"]["pricing"] == "sporttery" and doc["intl_filled"] == []
    assert {m["price_source"]["kind"] for m in doc["matches"]} == {"sporttery"}


def test_incomplete_intl_fill_records_the_gap_with_match_and_item(tmp_path):
    s = P.run_day(tmp_path, day="2026-12-16", now=FINAL, due_at=None,
                  view=_view(tmp_path, skip={1, 2}), official={},
                  intl=lambda v: _fill(v, get=_espn(total=False)))
    assert s["status"] == "done" and s["ticketed"] is None and "补价也补不齐" in s["skipped"]["why"]
    assert s["skipped"]["missing_items"] == {"1": ["进球数"], "2": ["进球数"]}
    assert s["skipped"]["missing"][0].startswith("1. 阿贾克-赫塔费：体彩：")
    assert not P.ticket_path(tmp_path, "26264").exists()


# ── 结账与分组 ────────────────────────────────────────────────────────────────
def test_settle_status_and_split_line_show_the_two_pricing_groups(tmp_path):
    P.run_day(tmp_path, day="2026-12-16", now=FINAL, due_at=None,
              view=_view(tmp_path, skip={1, 2}), official={}, intl=_fill)
    P._write(P.settled_path(tmp_path, "26263"), {
        "issue": "26263", "sale_end": "2026-12-16 21:00", "prospective": True,
        "model_hash": M.model_hash(), "reading": -0.2, "cells": [0] * 8,
        "log_share_actual": -10.0})                                   # 修订前的票：没有 pricing
    after = datetime(2026, 12, 18, 9, 0, tzinfo=BJ)
    assert P.settle_pending(tmp_path, now=after, official={"26264": _official()}) == ["26264"]
    rec = json.loads(P.settled_path(tmp_path, "26264").read_text("utf-8"))
    assert rec["pricing"] == "intl_fill" and rec["intl_filled"] == [1, 2]
    st = P.status(tmp_path)
    row = next(r for r in st["rows"] if r["issue"] == "26264")
    assert row["pricing"] == "intl_fill" and row["intl_filled"] == [1, 2]
    g = st["summary"]["by_pricing"]
    assert g["sporttery"]["n"] == 1 and g["intl_fill"]["n"] == 1
    assert g["intl_fill"]["issues"] == ["26264"]
    line = P.split_line(tmp_path, window={"date_from": "2026-12-16"},
                        model_hash=M.model_hash(), n_min=30)
    assert "全体彩价 n=1" in line and "含补价 n=1" in line and "补价期 26264" in line


def test_registry_revision_is_dated_and_leaves_the_frozen_criterion_alone():
    doc = json.loads((ROOT / "experiments" / "registry" / "JQ1.json").read_text("utf-8"))
    rev = doc["revisions"][0]
    assert rev["date"] == "2026-12-16" and rev["valid_readings_at_revision"] == "0/30"
    assert rev["words"] == "体彩板缺的场用国际盘补价（改实验规则和代码）" and rev["by"] == "Jun"
    f = doc["falsifier"]
    assert f["reference_logratio"] == P.REFERENCE_LOGRATIO and f["n_min"] == 30
    assert f["model_hash"] == M.model_hash() and doc["window"]["n_min"] == 30


def test_one_side_name_match_needs_a_three_way_to_check_against_titan(tmp_path):
    view = _view(tmp_path, skip={1})
    aliases = {"阿贾克斯": "Ajax"}                       # 赫塔费没有英文名 → 只对上一边
    ok = X.fill_missing(view, titan=_titan(), get=_espn(), aliases=aliases, clock=lambda: CLOCK)
    assert ok["matches"][0]["price"]["status"] == "ok"
    assert "只对上一边" in ok["matches"][0]["price"]["source"]["totals"]["matched"]

    base = _espn()

    def no_ml(url):
        doc = base(url)
        for pc in doc.get("pickcenter") or []:
            pc.pop("drawOdds", None)
        return doc
    bad = X.fill_missing(view, titan=_titan(), get=no_ml, aliases=aliases, clock=lambda: CLOCK)
    p = bad["matches"][0]["price"]
    assert p["status"] == "unknown" and p["missing"] == ["进球数"] and "核对" in p["why"]
