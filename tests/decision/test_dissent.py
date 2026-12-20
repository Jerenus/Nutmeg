# ruff: noqa: E501
"""前瞻实验 F25（Jun 2026-12-20「登记，照例走内核正式登记」）：终审对反方 / 第二读写了不同面的格——
口径冻结、机器记数、门槛前只显示进度、页尾一栏、内核登记与结账读同一份账。"""
import json
from pathlib import Path

import pytest

from nutmeg.decision import dissent as ds
from nutmeg.decision import issue_tallies as it

ROOT = Path(__file__).resolve().parents[2]
REG = ROOT / "experiments" / "registry"
P = {"3": 50.0, "1": 30.0, "0": 20.0}
CLOSES = "2026-12-20T21:30:00+08:00"
RESULTS = "3 1 0 1 3 * 3 3 3 3 3 3 3 3".split()


def _c(key, source, no, a, b, *, kind="叙事陷阱", lean="a"):
    return {"key": key, "source": source, "kind": kind, "no": no, "a": "终审", "b": "异议",
            "a_face": a, "b_face": b, "lean": lean, "impact": "", "a_basis": "", "b_basis": ""}


def _packet(conflicts, rulings=None, **final):
    rows = [{"no": str(n), "market": P} for n in range(1, 15)]
    return {"built_at": "2026-12-19T15:00:00+08:00", "rows": rows,
            "final": {"at": "2026-12-19T16:00+08:00", "conflicts": conflicts, "rulings": rulings or {}, **final}}


CONFLICTS = [
    _c("adv:1", "反方", "1", "3", "31"),                    # 开 3：两边都活
    _c("adv:2", "反方", 2, "31", "30", lean="b"),          # 开 1：终审活；倾向 b → 被采
    _c("adv:3", "反方", "2", "3", "0"),                     # 同来源同一场：不重复计（记缺）
    _c("adv:4", "反方", "3", "31", "30"),                   # 开 0：异议活；停售后的裁决不算 → 看倾向 a
    _c("adv:5", "反方", "-", "x", "y", kind="共因"),         # 落不到一场：缺
    _c("adv:6", "反方", "4", None, "31"),                   # 两种面没写全：缺
    _c("adv:7", "反方", "6", "3", "31"),                    # 作废场：不计
    _c("adv:8", "反方", "7", "31", "13"),                   # 面相同：不是面的异议
    _c("r:3", "模型", "3", "31", "30", kind="两读不同"),     # 第二读，与 adv:4 同一对面：合并时去重
    _c("r:5", "模型", "5", "310", "3", kind="两读不同"),     # 开 3：两边都活（异议面是终审面的子集）
    _c("x:m4", "模型", "4", "31", "30", kind="场 4 改面"),   # 终审自己列的待裁项：不计
]
RULINGS = {"adv:4": {"pick": "b", "at": "2026-12-21T10:00+08:00", "by": "jun"},
           "r:5": {"pick": "b", "at": "2026-12-20T11:00+08:00", "by": "nutmeg-delegated"}}


def test_cells_take_dissent_entries_with_two_different_faces_and_dedup():
    got = ds.cells(_packet(CONFLICTS, RULINGS), {}, RESULTS, CLOSES)
    adv = [(m["no"], m["a"], m["b"], m["taken"]) for m in got["by_source"]["adv"]]
    assert adv == [("1", "3", "31", False), ("2", "31", "30", True), ("3", "31", "30", False)]
    assert [(m["no"], m["taken"]) for m in got["by_source"]["r2"]] == [("3", False), ("5", True)]
    assert [(m["no"], m["src"]) for m in got["pooled"]] == [("1", "adv"), ("2", "adv"), ("3", "adv"), ("5", "r2")]
    assert got["gap"] == ["反方 adv:3（场 2 同来源已有一格，不重复计）", "反方 adv:5（落不到一场）",
                          "反方 adv:6（场 4 两种面没写全）"]
    m = got["by_source"]["adv"][1]
    assert (m["pa"], m["pb"], m["ps"]) == (pytest.approx(0.8), pytest.approx(0.7), pytest.approx(0.5))
    assert ds.var_of(m) == pytest.approx(0.2 + 0.3 - 0.01)
    assert [ds.x_of(m) for m in got["pooled"]] == [0, -1, 1, 0]


def test_late_packets_or_final_reviews_count_nothing():
    assert ds.late(_packet([]), CLOSES) is None
    assert "停售后落盘" in ds.late({**_packet([]), "built_at": "2026-12-20T22:00:00+08:00"}, CLOSES)
    assert "停售后才写" in ds.late(_packet([], at="2026-12-20T21:30+08:00"), CLOSES)
    assert ds.late(_packet([], revised_at="2026-12-20T11:45+08:00（当日定稿：票面没有改）"), CLOSES) is None
    assert "停售后改过" in ds.late(_packet([], revised_at="2026-12-21T09:00+08:00（复盘补字）"), CLOSES)
    assert "读不出" in ds.late(_packet([], revised_at="当日定稿"), CLOSES)
    recs = ds.tallies("26188", _packet(CONFLICTS, revised_at="2026-12-21T09:00+08:00"), {}, RESULTS, source="x", sale_deadline=CLOSES)
    assert [r["counter"] for r in recs] == list(ds.COUNTERS)
    assert all(r["total"] is None and "停售后改过" in r["note"] for r in recs)


def test_tallies_start_at_from_and_record_both_faces_with_market_expectation():
    packet = _packet(CONFLICTS, RULINGS)
    assert ds.tallies("26187", packet, {}, RESULTS, source="x", sale_deadline=CLOSES) == []
    assert ds.tallies("26188", {"rows": []}, {}, RESULTS, source="x", sale_deadline=CLOSES) == []
    got = {r["counter"]: r for r in ds.tallies("26188", packet, {}, RESULTS, source="x", sale_deadline=CLOSES)}
    assert {k: (r["hits"], r["total"]) for k, r in got.items()} == {
        "dissent.all.b": (3, 4), "dissent.all.a": (3, 4),
        "dissent.adv.taken.b": (0, 1), "dissent.adv.taken.a": (1, 1),
        "dissent.adv.left.b": (2, 2), "dissent.adv.left.a": (1, 2),
        "dissent.r2.taken.b": (1, 1), "dissent.r2.taken.a": (1, 1),
        "dissent.r2.left.b": (1, 1), "dissent.r2.left.a": (0, 1),
        "dissent.gap": (3, 10)}
    assert got["dissent.all.b"]["expected"] == pytest.approx(0.8 + 0.7 + 0.7 + 0.5)
    assert got["dissent.all.a"]["expected"] == pytest.approx(0.5 + 0.8 + 0.8 + 1.0)
    assert got["dissent.all.b"]["variance"] == pytest.approx(0.21 + 0.49 + 0.49 + 0.25)   # 各格 q1＋q2−(q1−q2)²
    assert "variance" not in got["dissent.all.a"]
    assert got["dissent.r2.left.b"]["note"].startswith("3 终31/异30 开0")
    for r in got.values():
        it.record("26188", **r)                                      # 计数项都登在 COUNTERS 里


def _row(issue, counter, hits, total, expected, variance=None):
    return it.record(str(issue), counter, hits=hits, total=total, expected=expected, variance=variance, note="", source="auto：x")


def test_reading_truncates_at_the_crossing_issue_and_reads_the_excess_over_market():
    rows = [_row(26188, "dissent.all.b", 30, 60, 25.0, 15.0), _row(26188, "dissent.all.a", 24, 60, 28.0),
            _row(26189, "dissent.all.b", 20, 50, 20.0, 12.0), _row(26189, "dissent.all.a", 25, 50, 22.0),
            _row(26190, "dissent.all.b", 9, 9, 1.0, 1.0), _row(26190, "dissent.all.a", 0, 9, 8.0),
            _row(26187, "dissent.all.b", 9, 9, 1.0, 1.0),                                      # 起算前不计
            _row(26188, "dissent.adv.left.b", 5, 10, 4.0, 2.0), _row(26188, "dissent.adv.left.a", 3, 10, 5.0)]
    r = ds.reading(rows, n_min=100)
    assert r["issues"] == ["26188", "26189"] and r["crossed"] and r["n"] == 110
    assert r["metric_pp"] == pytest.approx(((50 - 49) - (45.0 - 50.0)) / 110 * 100)
    half = 1.959964 * 27.0 ** 0.5 / 110 * 100
    assert (r["ci_low_pp"], r["ci_high_pp"]) == (pytest.approx(r["metric_pp"] - half), pytest.approx(r["metric_pp"] + half))
    assert r["groups"]["adv.left"]["metric_pp"] == pytest.approx(((5 - 3) - (4.0 - 5.0)) / 10 * 100)
    assert r["groups"]["r2.taken"]["n"] == 0
    assert ds.reading(rows, n_min=100, keep=lambda i: i != "26189")["issues"] == ["26188", "26190"]
    with pytest.raises(ValueError, match="缺 variance"):
        ds.reading([_row(26188, "dissent.all.b", 1, 2, 1.0)], n_min=100)


def test_retro_tally_records_it_mechanically_and_shows_only_progress(tmp_path):
    z = tmp_path / "zucai"
    z.mkdir()
    (z / "26188-packet.json").write_text(json.dumps(_packet(CONFLICTS, RULINGS), ensure_ascii=False), "utf-8")
    (z / "26188-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
    (z / "official-results.json").write_text(json.dumps({"26188": " ".join(RESULTS)}), "utf-8")
    ledger = tmp_path / "issue-tallies.jsonl"
    it.replace_mechanical(ledger, "26188", it.mechanical(z, "26188"))
    rows = it.load(ledger)
    assert {r["counter"] for r in rows if r["counter"].startswith("dissent.")} == set(ds.COUNTERS)
    text = it.render(rows)
    assert "dissent.all.b｜" in text and f"进度 4/{ds.READ_AT} 个异议格" in text
    assert "开3" not in it.render(rows, counter="dissent.all.b")
    assert ds.progress(rows) == {"n": 4, "gate": ds.READ_AT, "left": ds.READ_AT - 4, "issues": 1, "last": "26188",
                                 "adv": 3, "r2": 2, "gap": 3}
    html = ds.page_column("26188", rows)
    assert "<b>4</b> / 110 个异议格" in html and "开出" not in html.split("登记原文")[0]
    assert ds.page_column("26187", rows) == ""


def test_the_registry_doc_carries_the_frozen_registration_text_and_passes_the_gate():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F25.json")
    r = ds.REGISTRATION
    for field in ("name", "hypothesis", "groups", "primary", "baseline", "verdict", "forbidden", "background", "read_at_how"):
        assert r[field] in json.dumps(doc, ensure_ascii=False), field
    assert r["read_at"].format(n=ds.READ_AT) in doc["stop_rule"]
    assert "不许被引用成任何票面" in doc["claim"] and "不许被引用成任何票面" in r["forbidden"]
    assert doc["authorization"]["choice"] == r["authorization"]
    assert doc["window"]["n_min"] == doc["falsifier"]["n_min"] == ds.READ_AT
    assert doc["window"]["issue_from"] == str(ds.FROM) and doc["exp_id"] == ds.EXP_ID == "F25"
    assert doc["falsifier"]["looks"] == 1 and doc["falsifier"]["computed_by"] == "nutmeg.decision.dissent.reading"
    assert doc["layer"] == "judgment" and doc["min_tier"] == "deep_research" and "external_prescreen" not in doc
    assert lane(doc) == "display" and is_observation_only(doc)
    require_external_first(doc)
    with pytest.raises(ValueError, match="先过外部样本"):
        require_external_first({**doc, "min_tier": "price_only"})


def test_register_then_grade_stays_blind_until_the_gate(tmp_path, monkeypatch):
    from datetime import datetime

    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data_dir = tmp_path / "data"
    z = data_dir / "zucai"
    z.mkdir(parents=True)
    for k in range(3):
        (z / f"{26188 + k}-issue.json").write_text(json.dumps({"sale_deadline": f"2026-12-{20 + k}T21:30:00+08:00"}), "utf-8")
    ledger = tmp_path / "issue-tallies.jsonl"
    it.upsert(ledger, _row(26188, "dissent.all.b", 30, 60, 25.0, 15.0), _row(26188, "dissent.all.a", 24, 60, 28.0),
              _row(26189, "dissent.all.b", 20, 40, 20.0, 12.0), _row(26189, "dissent.all.a", 25, 40, 22.0))
    runner = CliRunner()
    r = runner.invoke(app, ["rsi", "register", str(REG / "F25.json"), "--by", "Jun", "--dry-run", "--data-dir", str(data_dir)])
    assert r.exit_code == 0 and "[dry-run] 未登记" in r.output, r.output
    r = runner.invoke(app, ["rsi", "register", str(REG / "F25.json"), "--by", "Jun", "--data-dir", str(data_dir)])
    assert r.exit_code == 0 and "已登记 F25" in r.output and "观察型" in r.output, r.output
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-01-10T12:00:00+08:00"))
    grade = ["rsi", "grade", "--exp", "F25", "--data-dir", str(data_dir), "--registry-dir", str(REG), "--tallies", str(ledger)]
    r = runner.invoke(app, grade)
    assert r.exit_code == 0 and "满门槛前只看进度：主组 100/110 格（2 期）" in r.output, r.output
    assert "残差" not in r.output
    with OntologyUnitOfWork(rsi_cli._kernel(data_dir).engine) as uow:
        assert uow.rsi.latest_grade("F25", mode="prospective", stratum="zucai") is None
    r = runner.invoke(app, ["rsi", "verdict", "--exp", "F25", "--data-dir", str(data_dir)])
    assert r.exit_code != 0 and "没有 prospective 档" in r.output
    it.upsert(ledger, _row(26190, "dissent.all.b", 10, 20, 9.0, 4.0), _row(26190, "dissent.all.a", 8, 20, 10.0))
    r = runner.invoke(app, grade)
    assert r.exit_code == 0 and "F25 [prospective] n=120" in r.output, r.output
    with OntologyUnitOfWork(rsi_cli._kernel(data_dir).engine) as uow:
        g = uow.rsi.latest_grade("F25", mode="prospective", stratum="zucai")
    want = ds.reading(it.load(ledger), n_min=ds.READ_AT)
    assert g.n_cum == want["n"] == 120 and g.metric_value_pp == pytest.approx(want["metric_pp"])
