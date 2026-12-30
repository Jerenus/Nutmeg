# ruff: noqa: E501  （夹具一行一场）
"""前瞻实验 BQ1 半全场纸面跟踪（Jun 2026-12-30「60 个有效读数」）：冻结模型、出票只写一次、价不齐记缺、
结账读数、累计遮住、登记前后的 `rsi grade` / `rsi status`、义务接线。"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from nutmeg.decision import bqc_model as M
from nutmeg.decision import bqc_paper as P
from nutmeg.decision.bj_time import BJ

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
HAFU = {"hh": "2.50", "hd": "15.0", "ha": "30.0", "dh": "5.00", "dd": "5.50", "da": "8.00", "ah": "25.0", "ad": "15.0", "aa": "6.00",
        "updateDate": "2027-01-04", "updateTime": "08:30:00"}
TEAMS = [("甲一", "乙一"), ("甲二", "乙二"), ("甲三", "乙三"), ("甲四", "乙四"), ("甲五", "乙五"), ("甲六", "乙六")]
PAGE = {"issue": "27004", "sale_end": "2027-01-04 22:00", "source_url": "x",
        "matches": [{"no": i, "league": "英超", "home": h, "away": a, "kickoff": "2027-01-05 03:30"} for i, (h, a) in enumerate(TEAMS, 1)]}
NOW = datetime(2027, 1, 4, 9, 0, tzinfo=BJ)
AFTER = datetime(2027, 1, 6, 9, 0, tzinfo=BJ)
DRAW = "3 3 1 3 3 3 1 1 3 3 0 0"


def _calc(skip=(), no_hafu=()) -> dict:
    subs = [{"matchId": 100 + i, "matchNumStr": f"周一00{i}", "businessDate": "2027-01-04", "matchDate": "2027-01-05", "matchTime": "03:30:00",
             "homeTeamAbbName": h, "awayTeamAbbName": a, "hafu": {} if i in no_hafu else dict(HAFU)}
            for i, (h, a) in enumerate(TEAMS, 1) if i not in skip]
    return {"matchInfoList": [{"businessDate": "2027-01-04", "subMatchList": subs}]}


def _view(tmp_path, **kw) -> dict:
    return P.insale_view(tmp_path, now=NOW, page=PAGE, live_fetch=lambda: _calc(**kw))


def _official(draw=DRAW, count="12", sales="700,000", issue="27004") -> dict:
    return P.parse_official({"lotteryDrawNum": issue, "lotteryDrawResult": draw, "totalSaleAmount": sales,
                             "prizeLevelList": [{"prizeLevel": "一等奖", "stakeCount": count, "stakeAmount": "18,666"}]})


def _run(tmp_path, *, now=NOW, day="2027-01-04", due_at=None, official=None, **kw) -> dict:
    return P.run_day(tmp_path, day=day, now=now, due_at=due_at, view=_view(tmp_path, **kw), official=official or {})


# ---------------- 模型与票 ----------------

def test_crowd_share_follows_the_frozen_formula():
    fair = M.fair_cells(HAFU)
    assert sum(fair) == pytest.approx(1) and M.fair_cells({**HAFU, "ha": ""}) is None and M.fair_cells({}) is None
    b, half_draw, turn = M.CROWD
    raw = [p ** b * math.exp({"d": half_draw}.get(c[0], turn if c[0] != c[1] else 0)) for p, c in zip(fair, M.CELLS, strict=True)]
    assert M.crowd_shares([fair])[0] == pytest.approx([x / sum(raw) for x in raw])
    assert M.cell_index(DRAW.split()) == [0, 3, 0, 4, 0, 8]


def test_tickets_stay_in_the_note_cap_and_probabilities_add_up():
    fair = [M.fair_cells(HAFU)] * 6
    t = M.build_tickets(fair)
    rect, value = t["rect"], t["value"]
    assert rect["notes"] == math.prod(len(f) for f in rect["faces"]) <= M.NOTES and len(rect["faces"]) == 12
    box = [sum(p for p, c in zip(fair[k], M.CELL_FACES, strict=True) if c[0] in rect["faces"][2 * k] and c[1] in rect["faces"][2 * k + 1]) for k in range(6)]
    assert rect["p_hit"] == pytest.approx(math.prod(box))
    assert value["notes"] == len({tuple(c) for c in value["combos"]}) == 192
    assert value["p_hit"] == pytest.approx(sum(math.prod(fair[k][i] for k, i in enumerate(c)) for c in value["combos"]))


def test_best_rectangle_beats_every_other_shape_on_a_small_cap():
    from itertools import product

    fair = np.array([M.fair_cells({**HAFU, "hh": f"{2 + k / 3:.2f}", "dd": f"{4 + k:.2f}"}) for k in range(6)])
    one = max(p for p, *_ in [M.best_rectangle(fair, 1)])
    assert one == pytest.approx(math.prod(r.max() for r in fair))
    two = max(math.prod(fair[k][cells].sum() if k == j else fair[k].max() for k in range(6))
              for j, (h, f, cells) in product(range(6), M._BOXES) if len(h) * len(f) <= 2)
    assert M.best_rectangle(fair, 2)[0] == pytest.approx(two)


def test_ticket_hits_counts_twelve_cells():
    draw = DRAW.split()
    assert M.ticket_hits({"faces": ["31"] * 10 + ["0", "0"]}, draw) == (12, True)
    assert M.ticket_hits({"faces": ["3"] * 12}, draw) == (7, False)
    assert M.ticket_hits({"combos": [[0] * 6, M.cell_index(draw)]}, draw) == (12, True)


# ---------------- 出票 ----------------

def test_ticket_is_written_once_and_never_reaches_the_books(tmp_path):
    out = _run(tmp_path)
    path = tmp_path / "bqc" / "paper" / "tickets" / "27004.json"
    before = path.read_bytes()
    doc = json.loads(before)
    assert out["ticketed"]["issue"] == "27004" and doc["model_hash"] == M.model_hash() and doc["matches"][0]["board"]["match_num"] == "周一001"
    assert doc["matches"][0]["odds_time"] == "2027-01-04 08:30:00"
    again = _run(tmp_path, now=NOW.replace(hour=15))
    assert again["ticketed"] is None and "只写一次" in again["skipped"]["why"] and path.read_bytes() == before
    assert {p.name for p in tmp_path.iterdir()} == {"bqc"}


def test_missing_prices_wait_then_record_a_gap_without_filling(tmp_path):
    early = _run(tmp_path, skip={2}, no_hafu={5}, due_at="2027-01-04T19:00:00+08:00")
    assert early["status"] == "deferred" and len(early["skipped"]["missing"]) == 2 and "没开半全场" in early["skipped"]["missing"][1]
    late = _run(tmp_path, now=NOW.replace(hour=18, minute=30), skip={2}, due_at="2027-01-04T19:00:00+08:00")
    assert late["status"] == "done" and "记缺" in late["skipped"]["why"] and late["ticketed"] is None
    assert not (tmp_path / "bqc").exists()
    P.write_run(tmp_path, late)
    assert "缺：27004" in P.render_status(tmp_path)


def test_other_days_and_closed_issues_get_no_ticket(tmp_path):
    assert "不是 2027-01-03" in _run(tmp_path, day="2027-01-03")["skipped"]["why"]
    assert _run(tmp_path, now=NOW.replace(hour=22, minute=1))["skipped"]["why"] == "已过停售"
    with pytest.raises(ValueError, match="已过停售"):
        P.build_ticket(_view(tmp_path), created_at=NOW.replace(hour=22))


# ---------------- 结账 ----------------

def test_settle_waits_for_the_draw_and_reads_the_log_ratio(tmp_path):
    _run(tmp_path)
    assert P.settle_pending(tmp_path, now=NOW, official={"27004": _official()}) == []
    assert P.settle_pending(tmp_path, now=AFTER, official={}) == []
    assert P.settle_pending(tmp_path, now=AFTER, official={"27004": _official(sales="")}) == []
    assert P.settle_pending(tmp_path, now=AFTER, official={"27004": _official()}) == ["27004"]
    assert P.settle_pending(tmp_path, now=AFTER, official={"27004": _official(count="1")}) == []
    rec = json.loads((tmp_path / "bqc" / "paper" / "settled" / "27004.json").read_text("utf-8"))
    share = M.crowd_shares([M.fair_cells(HAFU)])[0]
    want = math.prod(share[i] for i in M.cell_index(DRAW.split()))
    assert rec["reading"] == pytest.approx(math.log(12 / 350_000 / want)) and rec["expected_count"] == pytest.approx(350_000 * want)
    assert rec["prospective"] and set(rec["tickets"]) == {"rect", "value"}


def test_no_winner_and_void_have_no_reading_but_different_sides(tmp_path):
    ticket = P.build_ticket(_view(tmp_path), created_at=NOW)
    nobody = P.settle_ticket(ticket, _official(count="0"))
    assert nobody["reading"] is None and nobody["expected_count"] > 0 and nobody["why_no_reading"] == "无人中一等奖"
    void = P.settle_ticket(ticket, _official("3 3 * * 3 3 1 1 3 3 0 0"))
    assert void["reading"] is None and void["expected_count"] is None and void["tickets"] == {}
    assert P.parse_official({"lotteryDrawResult": "3 1"}) is None


# ---------------- 门槛与登记 ----------------

def _settled(root, i, *, reading=0.1, sale_end=None, **change) -> None:
    day = datetime(2027, 1, 1 + i % 28 if i < 28 else 1, 22) if i < 28 else datetime(2027, 2 + (i - 28) // 28, 1 + (i - 28) % 28, 22)
    rec = {"issue": f"{27001 + i}", "sale_end": sale_end or day.strftime("%Y-%m-%d %H:%M"), "prospective": True, "model_hash": M.model_hash(),
           "reading": reading, "first_prize_count": 0 if reading is None else 12, "expected_count": 10.0, "log_share_pred": -9.0,
           "tickets": {k: {"hit": False, "p_hit": 0.04} for k in P.TICKETS}, "why_no_reading": None if reading is not None else "无人中一等奖", **change}
    P._write(P.paper_dir(root) / "settled" / f"{rec['issue']}.json", rec)


def test_window_is_by_sale_day_and_only_prospective_matching_tickets(tmp_path):
    _settled(tmp_path, 0, sale_end="2026-12-31 22:00")
    _settled(tmp_path, 1, prospective=False)
    _settled(tmp_path, 2, model_hash="other")
    _settled(tmp_path, 3, sale_end="2027-01-01 22:00")
    _settled(tmp_path, 4, reading=None)
    _settled(tmp_path, 5, sale_end="2027-09-01 22:00")
    recs = P.collect(tmp_path, date_to="2027-08-31")
    assert [r["issue"] for r in recs] == ["27004", "27005"]
    assert P.progress(recs) == {"n": 1, "gate": 60, "left": 59, "settled": 2, "why": {"无人中一等奖": 1}}


def test_registry_doc_matches_the_code():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "BQ1.json")
    require_external_first(doc)
    f = doc["falsifier"]
    assert doc["exp_id"] == P.EXP_ID and f["model"] == M.frozen_model() and f["model_hash"] == M.model_hash() and M.model_hash() in doc["stop_rule"]
    assert f["reference_logratio"] == P.REFERENCE_LOGRATIO and f"{P.REFERENCE_LOGRATIO:.6f}".replace("-", "−") in doc["stop_rule"]
    assert doc["window"] == {"date_from": P.DATE_FROM, "n_min": P.N_MIN, "date_to": "2027-08-31"} and f["n_min"] == P.N_MIN == 60 and f["looks"] == 1
    assert f["stratum"] == P.STRATUM and doc["registered_at"] < P.DATE_FROM and doc["authorization"]["words"] == "60 个有效读数"
    assert lane(doc) == "display" and is_observation_only(doc) and set(doc["exits"].values()) == {"none"}
    assert [d["name"] for d in doc["duties"]] == [P.DUTY_NAME]


def test_grade_is_masked_until_the_gate_then_reads_the_first_sixty(tmp_path):
    doc = json.loads((REG / "BQ1.json").read_text("utf-8"))
    kw = {"window": doc["window"], "falsifier": doc["falsifier"]}
    for i in range(59):
        _settled(tmp_path, i, reading=0.1 if i % 2 else 0.3)
    g, note = P.grade_bq1(tmp_path, today="2027-04-01", **kw)
    assert g is None and "59/60" in note and "÷" not in note
    assert P.status_line(tmp_path, **kw)[0] == 59
    early, note = P.grade_bq1(tmp_path, today="2027-09-01", **kw)
    assert early.n_cum == 59 and "不判方向" in note
    _settled(tmp_path, 59, reading=None)
    _settled(tmp_path, 60, reading=0.1)
    _settled(tmp_path, 61, reading=99.0)
    g, note = P.grade_bq1(tmp_path, today="2027-04-01", **kw)
    assert g.n_cum == 60 and "27062" not in g.selected_keys and g.metric_value_pp == pytest.approx(100 * (0.2 + 0.056903)) and g.ci_low_pp > 0
    assert "61 期，含无人中奖的" in note and "1.18" in note and "复式票中 0 次，按概率该中 2.4 次" in note


def test_expiry_with_nothing_still_writes_a_grade(tmp_path):
    doc = json.loads((REG / "BQ1.json").read_text("utf-8"))
    g, _ = P.grade_bq1(tmp_path, window=doc["window"], falsifier=doc["falsifier"], today="2027-09-01")
    assert g.n_cum == 0 and g.ci_low_pp < 0 < g.ci_high_pp


def test_sweep_treats_a_deferral_as_not_ready():
    from nutmeg.decision.rsi_duties import research_deferred_count

    argv = ["uv", "run", "nutmeg", "bqc", "paper", "--day", "2027-01-04"]
    assert research_deferred_count(argv, "bqc-paper skipped 27004：x\nbqc-paper deferred 27004\n") == 1
    assert research_deferred_count(argv, "bqc-paper ticketed 27004\n") == 0


def test_register_schedule_paper_settle_and_grade_end_to_end(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli

    data = tmp_path / "data"
    (data / "zucai").mkdir(parents=True)
    (data / "zucai" / "99199-issue.json").write_text(json.dumps({"matches": [{"match_no": 1, "kickoff_bj": "2027-01-05T03:30:00+08:00"}]}), "utf-8")
    monkeypatch.setattr(rsi_cli, "_now", lambda: AFTER)

    def run(*args):
        r = CliRunner().invoke(app, [*args, "--data-dir", str(data)])
        assert r.exit_code == 0, r.output
        return r.output

    grade = ("rsi", "grade", "--exp", "BQ1", "--registry-dir", str(REG))
    assert "BQ1 写好、待登记：有效读数 0/60" in run(*grade)
    assert "观察型" in run("rsi", "register", str(REG / "BQ1.json"), "--by", "Jun")
    run("rsi", "schedule", "--day", "2026-12-31", "--issue", "99199")
    assert "BQ1" not in run("rsi", "due", "--day", "2026-12-31", "--now", "2026-12-31T09:00:00+08:00")
    run("rsi", "schedule", "--day", "2027-01-04", "--issue", "99199")
    view = _view(data)
    monkeypatch.setattr(P, "insale_view", lambda *a, **k: view)
    out = run("bqc", "paper", "--day", "2027-01-04", "--now", "2027-01-04T09:00:00+08:00")
    assert "bqc-paper ticketed 27004" in out and "已登记 BQ1/bqc-paper@2027-01-04" in out
    monkeypatch.setattr(P, "fetch_official_list", lambda **k: {"27004": _official()})
    assert "settled 27004" in run("bqc", "settle", "--now", "2027-01-06T09:00:00+08:00")
    assert "有效读数 1/60" in run("bqc", "status")
    out = run(*grade)
    assert "1/60" in out and "不写 grade" in out and "残差" not in out
    status = run("rsi", "status", "--exp", "BQ1", "--registry-dir", str(REG))
    assert "n=   1/60" in status and "BQ1 有效读数 1/60" in status and "CI[" not in status and "orphan" not in status
    assert not (data / "betslips.jsonl").exists()
