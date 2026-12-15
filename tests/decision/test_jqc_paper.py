"""JQ1 进球彩纸面跟踪（2026-12-15）：在售期取数、冻结模型、出票写一次、结账读数、
结账适配器、义务接线。"""
from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import jqc_insale as I
from nutmeg.decision import jqc_model as M
from nutmeg.decision import jqc_paper as P
from nutmeg.decision.bj_time import BJ

ROOT = Path(__file__).resolve().parents[2]

_TEAMS = [("阿贾克", "赫塔费", "12-18 04:00", "欧协联"),
          ("亚特兰", "米亚尔", "12-18 04:00", "欧协联"),
          ("水晶宫", "桑德兰", "12-17 03:30", "英联杯"),
          ("利物浦", "伯恩茅", "12-17 04:00", "英联杯")]
_FULL = {"阿贾克": "阿贾克斯", "赫塔费": "赫塔费", "亚特兰": "亚特兰大", "米亚尔": "米亚尔比",
         "水晶宫": "水晶宫", "桑德兰": "桑德兰", "利物浦": "利物浦", "伯恩茅": "伯恩茅斯"}


def _page(issue: str = "26264", end: str = "12-16 22:00", teams=_TEAMS) -> str:
    rows = "".join(
        f'<tr class="bet-tb-tr" data-isend="0" data-cid="{i}"  data-vs="{h}vs{a}">'
        f'<td class="td td-no">{i}</td><td class="td td-evt"><a href="https://liansai.500.com/'
        f'zuqiu-1/" target="_blank">{lg}</a></td><td class="td td-endtime">{ko}</td>'
        f'<td class="td td-team"><div class="team"> <span class="team-l"><i>[1]</i><a href="x" '
        f'target="_blank" class="team-l">{h}</a></span> <i class="team-vs">VS</i> <span '
        f'class="team-r"><a href="y" target="_blank" class="team-r">{a}</a><i>[2]</i></span>'
        f'</div></td><td><a href="https://odds.500.com/fenxi/ouzhi-{1000 + i}.shtml">欧</a>'
        f'</td></tr>'
        for i, (h, a, ko, lg) in enumerate(teams, start=1))
    return (f'<li class="chked" data-expect="{issue}" ><i class="ico-chk"></i>当前第{issue}期</li>'
            f'<span class="zcfilter-endtime">官方售彩截止时间：{end} </span><table>{rows}</table>')


_TTG = {f"s{i}": v for i, v in enumerate(("9.50", "4.60", "3.40", "3.60", "5.50", "9.00", "16.0",
                                          "25.0"))}


def _calc(skip: set[int] = frozenset(), no_ttg: set[int] = frozenset()) -> dict:
    subs = []
    for i, (h, a, ko, _lg) in enumerate(_TEAMS, start=1):
        if i in skip:
            continue
        d, t = ko.split()
        subs.append({"matchId": 9000 + i, "matchNumStr": f"周三00{i}", "businessDate": "2026-12-16",
                     "matchDate": f"2026-{d}", "matchTime": f"{t}:00",
                     "homeTeamAbbName": _FULL[h], "homeTeamAllName": _FULL[h],
                     "awayTeamAbbName": _FULL[a], "awayTeamAllName": _FULL[a],
                     "had": {"h": "1.80", "d": "3.60", "a": "4.20"},
                     "hhad": {"h": "3.50", "d": "3.40", "a": "1.90", "goalLine": "-1"},
                     "ttg": {} if i in no_ttg else dict(_TTG)})
    return {"matchInfoList": [{"businessDate": "2026-12-16", "subMatchList": subs}]}


NOW = datetime(2026, 12, 16, 9, 0, tzinfo=BJ)


def _view(tmp_path: Path, **calc) -> dict:
    return I.insale_view(tmp_path, now=NOW, html=_page(), live_fetch=lambda: _calc(**calc))


# ── 在售期取数 ────────────────────────────────────────────────────────────────
def test_parse_page_reads_issue_sale_end_and_four_matches_with_year():
    page = I.parse_page(_page(), today=date(2026, 12, 15))
    assert page["issue"] == "26264" and page["sale_end"] == "2026-12-16 22:00"
    assert [m["home"] for m in page["matches"]] == ["阿贾克", "亚特兰", "水晶宫", "利物浦"]
    assert page["matches"][2]["kickoff"] == "2026-12-17 03:30"
    assert page["matches"][0]["fid_500"] == "1001"
    # 跨年：12 月底看 01-02 的截止 → 下一年
    assert I.parse_page(_page(end="01-02 22:00"), today=date(2026, 12, 30))["sale_end"] \
        == "2027-01-02 22:00"
    assert I.parse_page("<html>没有在售期</html>", today=date(2026, 12, 15)) is None
    assert I.parse_page(_page(teams=_TEAMS[:3]), today=date(2026, 12, 15)) is None


def test_insale_view_prices_every_match_from_the_sporttery_board(tmp_path):
    view = _view(tmp_path)
    assert view["complete"] and view["issue"] == "26264"
    m = view["matches"][3]
    assert m["board"]["match_num"] == "周三004" and m["price"]["status"] == "ok"
    assert m["price"]["how"] == "had+ttg" and len(m["price"]["lambda"]) == 2
    assert "伯恩茅" in I.render(view)


def test_missing_board_row_or_missing_totals_is_unknown_never_filled(tmp_path):
    view = _view(tmp_path, skip={1}, no_ttg={2})
    assert not view["complete"]
    assert view["matches"][0]["price"] == {"status": "unknown",
                                           "why": "体彩板上没有这场（开球时刻 + 队名都对不上）"}
    assert view["matches"][1]["price"]["status"] == "unknown"
    assert "总进球" in view["matches"][1]["price"]["why"]


def test_two_board_rows_for_one_match_is_unknown_not_a_guess(tmp_path):
    calc = _calc()
    twin = dict(calc["matchInfoList"][0]["subMatchList"][0], matchId=9999)
    calc["matchInfoList"][0]["subMatchList"].append(twin)
    view = I.insale_view(tmp_path, now=NOW, html=_page(), live_fetch=lambda: calc)
    assert view["matches"][0]["price"]["status"] == "unknown"
    assert "不止一场" in view["matches"][0]["price"]["why"]


def test_local_snapshot_is_the_fallback_when_the_live_calculator_fails(tmp_path):
    day_dir = tmp_path / "jczq" / "daily" / "2026-12-16"
    day_dir.mkdir(parents=True)
    (day_dir / "sporttery_markets.json").write_text(json.dumps(_calc()), encoding="utf-8")

    def boom():
        raise RuntimeError("403")

    view = I.insale_view(tmp_path, now=NOW, html=_page(), live_fetch=boom)
    assert view["complete"]
    assert view["matches"][0]["board"]["source"] == "snapshot:2026-12-16"
    assert any("403" in n for n in view["notes"])


# ── 冻结模型 ──────────────────────────────────────────────────────────────────
_LAMS_26263 = [(0.98, 1.74), (1.8, 1.14), (2.28, 0.72), (1.3, 1.18)]


def test_frozen_model_reproduces_the_topic_report_on_26263():
    """专题报告 T9：同样 192 注，R2 3.46%、R2E 1.86%（期望 1.573）、E2 2.27%（期望 1.195）。"""
    t = M.build_tickets([M.joint(*lam) for lam in _LAMS_26263])
    assert t["R2"]["p_hit"] == pytest.approx(0.03458, abs=5e-5)
    assert t["R2"]["text"] == "0/1·0/1/2/3+；1/2/3+·0/1；3+·0；0/1·0/1"
    assert t["R2E"]["p_hit"] == pytest.approx(0.01857, abs=5e-5)
    assert t["R2E"]["ev_model"] == pytest.approx(1.573, abs=1e-3)
    assert t["E2"]["p_hit"] == pytest.approx(0.02266, abs=5e-5)
    assert t["E2"]["notes"] == 192 and len(set(map(tuple, t["E2"]["combos"]))) == 192
    assert all(v["notes"] <= 192 for v in t.values())


def test_registry_doc_freezes_the_same_parameters_the_code_uses():
    doc = json.loads((ROOT / "experiments" / "registry" / "JQ1.json").read_text("utf-8"))
    f = doc["falsifier"]
    assert f["model"] == M.frozen_model()
    assert f["model_hash"] == M.model_hash()
    assert f["reference_logratio"] == P.REFERENCE_LOGRATIO
    assert f["n_min"] == doc["window"]["n_min"] == 30 and f["looks"] == 1
    assert doc["exits"] == {"on_survived": "none", "on_falsified": "none", "on_expired": "none"}
    assert "30 期只检验大众偏差还在不在，不检验能否盈利" in doc["stop_rule"]
    assert doc["authorization"]["words"] == "开，并登记成正式的前瞻实验"


def test_ticket_hits_counts_cells_for_rect_and_best_single():
    rect = {"kind": "rect", "sets": [[0, 1], [0], [1], [2], [3], [0], [0, 1, 2, 3], [1]]}
    assert M.ticket_hits(rect, (1, 0, 1, 2, 3, 0, 2, 1)) == (8, True)
    assert M.ticket_hits(rect, (2, 0, 1, 2, 3, 0, 2, 0)) == (6, False)
    singles = {"kind": "singles", "combos": [[0] * 8, [1, 1, 1, 1, 0, 0, 0, 0]]}
    assert M.ticket_hits(singles, (1, 1, 1, 1, 0, 0, 0, 3)) == (7, False)


# ── 出票 / 义务一轮 ───────────────────────────────────────────────────────────
def test_run_day_writes_the_ticket_once_and_a_rerun_changes_nothing(tmp_path):
    s1 = P.run_day(tmp_path, day="2026-12-16", now=NOW, due_at=None, view=_view(tmp_path),
                   official={})
    assert s1["status"] == "done" and s1["ticketed"]["fresh"]
    path = P.ticket_path(tmp_path, "26264")
    doc = json.loads(path.read_text("utf-8"))
    assert doc["prospective"] is True and doc["model_hash"] == M.model_hash()
    assert set(doc["tickets"]) == {"R2", "R2E", "E2"} and doc["stake_yuan"] == 384
    assert len(doc["matches"][0]["crowd_share"]) == 4
    before = path.read_bytes()
    later = datetime(2026, 12, 16, 15, 0, tzinfo=BJ)
    s2 = P.run_day(tmp_path, day="2026-12-16", now=later, due_at=None, view=_view(tmp_path),
                   official={})
    assert s2["ticketed"] is None and "已出过票" in s2["skipped"]["why"]
    assert path.read_bytes() == before
    assert not (tmp_path / "betslips.jsonl").exists()


def test_incomplete_prices_defer_while_a_later_sweep_can_still_make_it(tmp_path):
    view = _view(tmp_path, skip={1})
    early = P.run_day(tmp_path, day="2026-12-16", now=NOW, due_at="2026-12-16T19:00:00+08:00",
                      view=view, official={})
    assert early["status"] == "deferred" and early["skipped"]["missing"]
    late = P.run_day(tmp_path, day="2026-12-16",
                     now=datetime(2026, 12, 16, 18, 30, tzinfo=BJ),
                     due_at="2026-12-16T19:00:00+08:00", view=view, official={})
    assert late["status"] == "done" and "缺口" in late["skipped"]["why"]
    assert not P.ticket_path(tmp_path, "26264").exists()


def test_an_issue_closing_on_another_business_day_is_left_for_that_day(tmp_path):
    s = P.run_day(tmp_path, day="2026-12-15", now=datetime(2026, 12, 15, 9, 0, tzinfo=BJ),
                  due_at=None, view=_view(tmp_path), official={})
    assert s["status"] == "done" and s["ticketed"] is None
    assert "2026-12-16" in s["skipped"]["why"]


# ── 结账 ──────────────────────────────────────────────────────────────────────
def _official(cells: str = "2 0 3+ 0 1 2 1 1", count: str = "33",
              sales: str = "4,487,944", issue: str = "26264") -> dict:
    return P.parse_official({
        "lotteryDrawNum": issue, "lotteryDrawResult": cells, "totalSaleAmount": sales,
        "lotterySaleEndtime": "2026-12-16 22:00:00",
        "prizeLevelList": [{"prizeLevel": "一等奖", "stakeCount": count, "stakeAmount": "87,038"}]})


def test_parse_official_reads_cells_void_and_first_prize():
    o = _official()
    assert o["cells"] == [2, 0, 3, 0, 1, 2, 1, 1] and not o["void"]
    assert o["first_prize_count"] == 33 and o["sales"] == 4487944.0
    assert _official("2 0 * 0 1 2 1 1")["void"] is True
    assert P.parse_official({"lotteryDrawResult": "1 2"}) is None


def test_settle_records_the_three_readings(tmp_path):
    P.run_day(tmp_path, day="2026-12-16", now=NOW, due_at=None, view=_view(tmp_path), official={})
    ticket = json.loads(P.ticket_path(tmp_path, "26264").read_text("utf-8"))
    rec = P.settle_ticket(ticket, _official())
    tables = P.tables_of(ticket)
    cells = [2, 0, 3, 0, 1, 2, 1, 1]
    want = math.log(33 / (4487944 / 2)) - M.log_share_of(tables, cells)
    assert rec["reading"] == pytest.approx(want)
    assert rec["ratio_actual_over_pred"] == pytest.approx(math.exp(want))
    assert rec["zero_cells"] == 2 and rec["combo"] == "2 0 3+ 0 1 2 1 1"
    for name in ("R2", "R2E", "E2"):
        right, hit = M.ticket_hits(ticket["tickets"][name], cells)
        assert rec["tickets"][name]["right_cells"] == right and rec["tickets"][name]["hit"] is hit
        assert rec["tickets"][name]["stake_yuan"] == 384
    nobody = P.settle_ticket(ticket, _official(count="0"))
    assert nobody["reading"] is None and "无人中" in nobody["why_no_reading"]
    void = P.settle_ticket(ticket, _official("2 0 * 0 1 2 1 1"))
    assert void["reading"] is None and "作废" in void["why_no_reading"]


def test_settle_pending_waits_for_sale_end_and_the_draw_then_is_idempotent(tmp_path):
    P.run_day(tmp_path, day="2026-12-16", now=NOW, due_at=None, view=_view(tmp_path), official={})
    assert P.settle_pending(tmp_path, now=NOW, official={"26264": _official()}) == []
    after = datetime(2026, 12, 18, 9, 0, tzinfo=BJ)
    assert P.settle_pending(tmp_path, now=after, official={}) == []
    assert P.settle_pending(tmp_path, now=after, official={"26264": _official()}) == ["26264"]
    first = P.settled_path(tmp_path, "26264").read_bytes()
    assert P.settle_pending(tmp_path, now=after, official={"26264": _official()}) == []
    assert P.settled_path(tmp_path, "26264").read_bytes() == first


# ── 结账适配器 ────────────────────────────────────────────────────────────────
def _settled(tmp_path: Path, issue: str, sale_end: str, reading: float, *,
             prospective: bool = True, model_hash: str | None = None) -> None:
    P._write(P.settled_path(tmp_path, issue), {
        "issue": issue, "sale_end": sale_end, "prospective": prospective,
        "model_hash": model_hash or M.model_hash(), "reading": reading,
        "cells": [0] * 8, "log_share_actual": -10.0})


def test_grade_uses_the_first_n_min_valid_readings_in_the_window(tmp_path):
    doc = json.loads((ROOT / "experiments" / "registry" / "JQ1.json").read_text("utf-8"))
    falsifier = dict(doc["falsifier"], n_min=3)
    _settled(tmp_path, "26263", "2026-12-14 22:00", 5.0)                  # 窗口外
    _settled(tmp_path, "26264", "2026-12-16 22:00", -0.10)
    _settled(tmp_path, "26265", "2026-12-17 22:00", -0.12, prospective=False)
    _settled(tmp_path, "26266", "2026-12-18 22:00", -0.30, model_hash="other")
    _settled(tmp_path, "26267", "2026-12-19 21:30", 0.00)
    _settled(tmp_path, "26268", "2026-12-20 22:00", -0.20)
    _settled(tmp_path, "26269", "2026-12-21 22:00", 9.00)                 # 第 4 个，不进
    g = P.grade_jq1(tmp_path, window=doc["window"], falsifier=falsifier)
    assert g.selected_keys == ("26264", "26267", "26268")
    assert g.n_cum == 3 and g.stratum == "jqc"
    ref = P.REFERENCE_LOGRATIO
    assert g.metric_value_pp == pytest.approx(100 * ((-0.10 + 0.0 - 0.20) / 3 - ref))
    assert g.ci_low_pp <= g.metric_value_pp <= g.ci_high_pp
    assert g.cost_axis_pp is None                                          # 不足 5 期不拟 κ


def test_sweep_treats_a_jqc_deferral_as_not_ready_not_failed():
    from nutmeg.decision.rsi_duties import research_deferred_count

    argv = ["uv", "run", "nutmeg", "jqc", "paper", "--day", "2026-12-16"]
    out = "jqc-paper skipped 26264：x\njqc-paper deferred 26264\n"
    assert research_deferred_count(argv, out) == 1
    assert research_deferred_count(argv, "jqc-paper ticketed 26264\n") == 0


# ── 端到端：登记 → 排义务 → jqc paper 履行 → 结账 → rsi grade ────────────────────
def test_register_schedule_paper_and_grade_end_to_end(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app

    data_dir = tmp_path / "data"
    (data_dir / "zucai").mkdir(parents=True)
    (data_dir / "zucai" / "99199-issue.json").write_text(json.dumps(
        {"matches": [{"match_no": 1, "kickoff_bj": "2026-12-16T19:00:00+08:00"}]}), "utf-8")
    runner = CliRunner()
    r = runner.invoke(app, ["rsi", "register", "--by", "jun",
                            str(ROOT / "experiments" / "registry" / "JQ1.json"),
                            "--data-dir", str(data_dir)])
    assert r.exit_code == 0, r.output
    r = runner.invoke(app, ["rsi", "schedule", "--day", "2026-12-16", "--issue", "99199",
                            "--data-dir", str(data_dir)])
    assert r.exit_code == 0, r.output

    view = _view(data_dir)
    monkeypatch.setattr(I, "insale_view", lambda *_a, **_k: view)
    monkeypatch.setattr(P, "fetch_official_list", lambda **_k: {})
    r = runner.invoke(app, ["jqc", "paper", "--day", "2026-12-16", "--now",
                            "2026-12-16T09:00:00+08:00", "--data-dir", str(data_dir)])
    assert r.exit_code == 0, r.output
    assert "jqc-paper ticketed 26264" in r.output and "已登记 JQ1/jqc-paper@2026-12-16" in r.output
    assert (data_dir / "jqc" / "paper" / "runs" / "2026-12-16.json").exists()
    assert not (data_dir / "betslips.jsonl").exists()

    monkeypatch.setattr(P, "fetch_official_list", lambda **_k: {"26264": _official()})
    r = runner.invoke(app, ["jqc", "settle", "--now", "2026-12-18T09:00:00+08:00",
                            "--data-dir", str(data_dir)])
    assert r.exit_code == 0 and "26264" in r.output, r.output
    r = runner.invoke(app, ["rsi", "grade", "--exp", "JQ1", "--data-dir", str(data_dir),
                            "--registry-dir", str(ROOT / "experiments" / "registry")])
    assert r.exit_code == 0, r.output
    assert "JQ1 [prospective] n=1" in r.output
    r = runner.invoke(app, ["jqc", "status", "--data-dir", str(data_dir)])
    assert r.exit_code == 0 and "26264" in r.output and "①有效读数 1 期" in r.output, r.output
