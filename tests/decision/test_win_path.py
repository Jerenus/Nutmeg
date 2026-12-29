# ruff: noqa: E501  （夹具一行一条，不折行）
"""前瞻实验 F31 弱方赢球路径（Jun 2026-12-29「登记，照例走内核正式登记」「380 场，约 66 期」「照常计」）。"""
import json
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import issue_tallies as it
from nutmeg.decision import win_path as wp

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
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


def _mech(tmp_path, issue):
    z = tmp_path / "zucai"
    z.mkdir(exist_ok=True)
    for name, doc in ((f"{issue}-packet", _packet()), (f"{issue}-issue", {"sale_deadline": CLOSES}),
                      ("official-results", {issue: " ".join(RESULTS)})):
        (z / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return it.mechanical(z, issue)


def test_ledger_page_and_retro_show_progress_only(tmp_path):
    from nutmeg.decision import hole_catch

    assert not [r for r in _mech(tmp_path, "26190") if r["counter"].startswith(wp.PREFIX)]
    ledger = tmp_path / "issue-tallies.jsonl"
    it.replace_mechanical(ledger, "26191", _mech(tmp_path, "26191"))
    rows = it.load(ledger)
    assert {r["counter"] for r in rows if r["counter"].startswith(wp.PREFIX)} == set(wp.COUNTERS)
    for c in wp.COUNTERS[:-1]:                              # 三档、分段也不许在满门槛前露开出数
        line = it.render(rows, counter=c)
        assert "进度 3/380 场" in line and "2/3" not in line and "66" not in line, line
    title = "弱方赢球路径写薄或无，弱方赢得比价格少吗"
    assert title not in hole_catch.page_html("26190", rows)
    assert title in hole_catch.page_html("26191", rows)
    col = wp.page_column("26191", rows)
    head, text = col.split("登记原文", 1)
    assert "<b>3</b> / 380 场" in head and "还差 377 场" in head and "缺 3 场" in head
    assert "380 场，约 66 期" in text and "原件读不到" not in text
    assert wp.page_column("26190", rows) == "" and "读不到" in wp.page_column("26191", None)


def test_registry_doc_matches_the_code():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F31.json")
    assert doc["exp_id"] == wp.EXP_ID
    assert doc["window"]["n_min"] == doc["falsifier"]["n_min"] == wp.READ_AT == 380
    assert doc["window"]["issue_from"] == str(wp.FROM) and doc["window"]["date_to"] == "2027-12-29"
    assert doc["window"]["date_from"] == doc["registered_at"] >= "2026-12-29"      # 登记日两处一起改
    assert "首次满 380 场" in doc["stop_rule"] and "照常计" in doc["stop_rule"]
    assert "210" not in doc["stop_rule"] and "「380 场，约 66 期」" in doc["mechanism"]
    assert doc["falsifier"]["computed_by"] == "nutmeg.decision.win_path.reading"
    assert lane(doc) == "display" and is_observation_only(doc)
    require_external_first(doc)


def test_packet_check_reports_but_does_not_change_the_exit_code(tmp_path, monkeypatch):
    from nutmeg.decision import packet_doc
    from nutmeg.interfaces.cli import app

    monkeypatch.setattr(packet_doc, "load_packet", lambda *a, **k: _packet())
    monkeypatch.setattr(packet_doc, "check_delivery",
                        lambda *a, **k: {"ready": True, "scope": "", "errors": []})
    for issue, want in (("26191", 2), ("26190", 0)):
        r = CliRunner().invoke(app, ["judgment", "packet-check", "--issue", issue,
                                     "--data-dir", str(tmp_path)])
        assert r.exit_code == 0, r.output
        assert r.output.count("win_path 要写 有/薄/无 之一") == want, r.output


def test_grade_before_and_after_registration(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data = tmp_path / "data"
    (data / "zucai").mkdir(parents=True)
    ledger = tmp_path / "issue-tallies.jsonl"

    def put(issue, low, has):
        (data / "zucai" / f"{issue}-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
        it.upsert(ledger, *(it.record(issue, c, hits=h, total=n, expected=n * .25, variance=n * .1875)
                            for c, (h, n) in (("winpath.low", low), ("winpath.has", has))))

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(data)])
        assert r.exit_code == 0, r.output
        return r.output

    grade = ("grade", "--exp", "F31", "--registry-dir", str(REG), "--tallies", str(ledger))
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-01-05T12:00:00+08:00"))
    put("26191", (1, 5), (3, 9))
    assert "F31 写好、待登记：主组 5/380 场" in run(*grade)
    assert "观察型" in run("register", str(REG / "F31.json"), "--by", "Jun")
    out = run(*grade)
    assert "满门槛前只看进度：主组 5/380 场（1 期）" in out and "2027-12-29 到期" in out

    def latest():
        with OntologyUnitOfWork(rsi_cli._kernel(data).engine) as uow:
            return uow.rsi.latest_grade("F31", mode="prospective", stratum="zucai")

    assert latest() is None
    put("26192", (60, 375), (100, 400))
    run(*grade)
    g = latest()
    assert g.n_cum == 380 and g.metric_value_pp == pytest.approx((61 - 95) / 380 * 100)
    assert g.ci_high_pp < 0
