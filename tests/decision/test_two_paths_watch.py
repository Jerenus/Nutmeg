# ruff: noqa: E501
"""前瞻实验 F33：两条路写法不同的场，主形盖中得比按价形多吗（Jun 2026-12-30「940 场，约 82 期，到期 2027-12-31」）。"""
import copy
import json
from datetime import datetime
from itertools import product
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import issue_tallies as it
from nutmeg.decision import two_paths as tp
from nutmeg.decision import two_paths_watch as w
from tests.decision.test_two_paths import FAST, _doc, _packet

CLOSES = "2026-12-30T22:00:00+08:00"
ISSUE = "26191"
REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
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


def test_a_final_without_tickets_is_a_gap_not_a_crash():
    """一期的机械计数是一起算的，这里抛错会带掉整期。"""
    packet, _ = _case()
    packet["final"] = {k: v for k, v in packet["final"].items() if k not in ("sfc", "renjiu")}
    got = _by(packet, None)
    assert got["paths.net"]["total"] is None and got["paths.gap"]["hits"] == 1
    assert "本期不计" in "\n".join(w.retro_lines(ISSUE, packet, None, RESULTS, issue_doc={"sale_deadline": CLOSES}))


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


def test_progress_shows_no_outcome():
    got = w.progress([_net(0, 7), _net(1, -3)])
    assert got == {"n": 100, "gate": 940, "left": 840, "issues": 2, "last": "26192", "gap": 0}
    assert w.progress([_net(0, 7), _net(1, -3)], "26191")["n"] == 50


def _mech(tmp_path, issue, packet):
    z = tmp_path / "zucai"
    z.mkdir(exist_ok=True)
    results = ["3"] * 5 + ["1"] + ["3"] * 7 + ["0"]
    for name, doc in ((f"{issue}-packet", packet), (f"{issue}-issue", {"sale_deadline": CLOSES}),
                      ("official-results", {issue: " ".join(results)})):
        (z / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return it.mechanical(z, issue)


def test_ledger_and_page_hide_the_running_total_while_the_retro_shows_the_issue(tmp_path):
    from nutmeg.decision import final_retro, hole_catch

    packet, doc = _case()
    packet["two_paths"] = doc
    assert not [r for r in _mech(tmp_path, "26190", packet) if r["counter"].startswith(w.PREFIX)]
    ledger = tmp_path / "issue-tallies.jsonl"
    it.replace_mechanical(ledger, ISSUE, _mech(tmp_path, ISSUE, packet))
    rows = it.load(ledger)
    assert {r["counter"] for r in rows if r["counter"].startswith(w.PREFIX)} == set(w.COUNTERS)
    n = next(r["total"] for r in rows if r["counter"] == w.MAIN)
    for c in w.COUNTERS:
        line = it.render(rows, counter=c)
        assert f"进度 {n}/940 场" in line and "累计" not in line and "命中" not in line and "活、" not in line, line
    title = "两条路写得不同的场，主形盖中得比按价形多吗"
    assert title not in hole_catch.page_html("26190", rows) and title in hole_catch.page_html(ISSUE, rows)
    head, text = w.page_column(ISSUE, rows).split("登记原文", 1)
    assert f"<b>{n}</b> / 940 场" in head and f"还差 {940 - n} 场" in head and "整期不计 0 期" in head
    assert "「940 场，约 82 期，到期 2027-12-31」" in text and "原件读不到" not in text
    assert "读不到" in w.page_column(ISSUE, None)
    retro = "\n".join(final_retro.steps(tmp_path / "zucai", ISSUE))
    assert "**两条路并排**" in retro and "| 胜负彩 | 按价形 |" in retro


def test_registry_doc_matches_the_code():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F33.json")
    assert doc["exp_id"] == w.EXP_ID
    assert doc["window"]["n_min"] == doc["falsifier"]["n_min"] == w.READ_AT == 940
    assert doc["window"]["issue_from"] == str(w.FROM) == "26191" and doc["window"]["date_to"] == "2027-12-31"
    assert doc["window"]["date_from"] == doc["registered_at"] == "2026-12-30"
    for said in ("940 场，约 82 期，到期 2027-12-31", "遮住累计，逐期表照常给", "照常计", "登记，先出登记稿给我看门槛"):
        assert f"「{said}」" in doc["authorization"]["choice"] or said == doc["authorization"]["words"]
    assert "首次满 940 场" in doc["stop_rule"] and doc["falsifier"]["computed_by"] == "nutmeg.decision.two_paths_watch.reading"
    assert lane(doc) == "display" and is_observation_only(doc)
    require_external_first(doc)


@pytest.mark.parametrize(("low", "high", "verdict", "kernel"), [
    (1, 9, "主形", "survived"), (-9, -1, "按价形", "falsified"), (-3, 5, "看不出", "inconclusive")])
def test_the_kernel_criterion_says_the_same_as_the_reading(monkeypatch, low, high, verdict, kernel):
    from nutmeg.ontology.rsi.models import Falsifier

    monkeypatch.setattr(w, "_sum", lambda rows: {"n": 940, "metric_pp": (low + high) / 2, "ci_low_pp": low, "ci_high_pp": high})
    assert w.reading([_net(0, 1, total=940)])["verdict"] == verdict
    f = Falsifier.from_dict(json.loads((REG / "F33.json").read_text("utf-8"))["falsifier"])
    assert f.evaluate(n_cum=940, ci_low=low, ci_high=high).value == kernel


def test_grade_before_and_after_registration(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data, ledger = tmp_path / "data", tmp_path / "issue-tallies.jsonl"
    (data / "zucai").mkdir(parents=True)

    def put(i, hits, total):
        (data / "zucai" / f"{26191 + i}-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
        it.upsert(ledger, it.record(str(26191 + i), w.MAIN, hits=hits, total=total, expected=total * .1, variance=total * .43))

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(data)])
        assert r.exit_code == 0, r.output
        return r.output

    def latest():
        with OntologyUnitOfWork(rsi_cli._kernel(data).engine) as uow:
            return uow.rsi.latest_grade("F33", mode="prospective", stratum="zucai")

    grade = ("grade", "--exp", "F33", "--registry-dir", str(REG), "--tallies", str(ledger))
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-01-05T12:00:00+08:00"))
    put(0, -2, 12)
    assert "F33 写好、待登记：主组 12/940 场" in run(*grade)
    assert "观察型" in run("register", str(REG / "F33.json"), "--by", "Jun")
    out = run(*grade)
    assert "满门槛前只看进度：主组 12/940 场（1 期）" in out and "2027-12-31 到期" in out and "-2" not in out.replace("2027-12-31", "")
    assert latest() is None
    status = next(x for x in run("status", "--exp", "F33").splitlines() if x.startswith("F33"))
    assert "/940" in status and "CI" not in status
    put(1, 220, 928)
    run(*grade)
    g = latest()
    assert g.n_cum == 940 and g.metric_value_pp == pytest.approx((218 - 94) / 940 * 100) and g.ci_low_pp > 0
