# ruff: noqa: E501
"""前瞻实验 F26「被说崩塌的那支队，输得比价格少吗」（Jun 2026-12-21「不做票面规则，只登记成前瞻观察」
「300 场（约 67 期）」「加（交 worker 改终审契约）」）：终审 t4 的 `collapse_teams` 一条一个队·场。"""
import json
from pathlib import Path

import pytest

from nutmeg.decision import collapse_team as ct
from nutmeg.decision import issue_tallies as it

ROOT = Path(__file__).resolve().parents[2]
REG = ROOT / "experiments" / "registry"
HOME = {"3": 50.0, "1": 30.0, "0": 20.0}   # 主队热门
AWAY = {"3": 20.0, "1": 30.0, "0": 50.0}   # 客队热门
CLOSES = "2026-12-23T21:30:00+08:00"
RESULTS = "3 1 3 3 3 * 0 3 0 3 3 3 3 3".split()


def _e(team, side, verdict="故事已进价"):
    return {"team": team, "side": side, "verdict": verdict}


T4 = {
    1: [_e("甲", "主")],                                    # 热门、主场、赢了
    2: [_e("乙", "客", "故事未进价")],                       # 非热门、客场、平
    3: [_e("丙", "主", "价格逆着故事走")],                   # 不计（skip）
    4: [],                                                  # 没有被说崩塌的队
    5: None,                                                # 没写这一格：缺
    6: [_e("丁", "主")],                                    # 作废场：不计、不记缺
    7: [_e("戊", "主"), _e("己", "客")],                     # 两队都被说崩塌：戊（非热门）输、己（热门）赢
    8: [_e("庚", "中")],                                    # 主客写错：缺
    9: [_e("辛", "主"), _e("辛二", "主", "故事未进价")],      # 同一场同一边两条：只算一条，另一条记缺
    10: [_e("壬", "客")],                                   # 没价：缺
}


def _packet(**final):
    rows = [{"no": str(n), "market": AWAY if n == 7 else HOME} for n in range(1, 15)]
    rows[9] = {"no": "10"}
    t4 = []
    for n in range(1, 15):
        row = {"no": n, "grade": "B", "verdict": "故事已进价"}
        got = T4.get(n, [])
        if got is not None:
            row[ct.FIELD] = got
        t4.append(row)
    return {"built_at": "2026-12-22T15:00:00+08:00", "rows": rows,
            "final": {"at": "2026-12-22T16:00+08:00", "t4": t4, **final}}


def test_parse_and_packet_check_lines_report_missing_or_malformed_entries_from_26189():
    assert ct.parse({"no": 1}) == (None, ["没写 collapse_teams（这场被说崩塌的队；没有写 []）"])
    assert ct.parse({ct.FIELD: "甲"})[0] is None
    ok, bad = ct.parse({ct.FIELD: [_e("甲", "主"), _e("", "客", "无故事"), "乙"]})
    assert ok == [_e("甲", "主")] and len(bad) == 2
    assert "没写队名" in bad[0] and "无故事" in bad[0] and "不是对象" in bad[1]
    packet = _packet()
    assert ct.check_lines(packet, "26188") == []
    lines = ct.check_lines(packet, "26189")
    assert len(lines) == 2
    assert lines[0].startswith("final.t4 场 5 没写 collapse_teams") and lines[1].startswith("final.t4 场 8 ")
    assert all(x.endswith("（F26 计数用）") for x in lines)


def test_cells_skip_void_dedupe_and_record_gaps():
    got = ct.cells(_packet(), {}, RESULTS)
    assert [(m["no"], m["team"], m["outcome"], m["fav"], m["wd"], m["top2"]) for m in got["teams"]] == [
        ("1", "甲", "胜", True, "31", "31"), ("2", "乙", "平", False, "10", "31"),
        ("7", "戊", "负", False, "31", "10"), ("7", "己", "胜", True, "10", "10"),
        ("9", "辛", "负", True, "31", "31")]
    assert got["skip"] == ["场 3 丙（主）"]
    assert len(got["gap"]) == 4 and "场 5" in got["gap"][0] and "场 8" in got["gap"][1]
    assert got["gap"][2] == "场 9 辛二（主） 同一场同一边已有一条，不重复计" and got["gap"][3] == "场 10 壬（客） 没价"
    assert got["entries"] == 11


def test_tallies_start_at_26189_and_carry_market_expectation():
    packet = _packet()
    assert ct.tallies("26188", packet, {}, RESULTS, source="x", sale_deadline=CLOSES) == []
    got = {r["counter"]: r for r in ct.tallies("26189", packet, {}, RESULTS, source="x", sale_deadline=CLOSES)}
    assert list(got) == list(ct.COUNTERS)
    main = got["collapse.loss"]
    assert (main["hits"], main["total"]) == (2, 5)
    assert main["expected"] == pytest.approx(0.2 + 0.5 + 0.5 + 0.2 + 0.2)
    assert main["variance"] == pytest.approx(3 * 0.16 + 2 * 0.25)
    assert {s: (got[f"collapse.loss.{s}"]["hits"], got[f"collapse.loss.{s}"]["total"]) for s in ct.STRATA} == {
        "fav": (1, 3), "dog": (1, 2), "home": (2, 3), "away": (0, 2)}
    assert (got["collapse.draw"]["hits"], got["collapse.draw"]["total"]) == (1, 5)
    assert got["collapse.draw"]["expected"] == pytest.approx(1.5)
    assert (got["collapse.wd"]["hits"], got["collapse.top2"]["hits"]) == (3, 4)
    # 防它胜平与价格最大两面不同的只有乙（10 对 31）、戊（31 对 10）：两法之差的方差
    assert got["collapse.wd"]["variance"] == pytest.approx(ct.pair_var(ct.probs({"market": HOME}, None), "10", "31")
                                                           + ct.pair_var(ct.probs({"market": AWAY}, None), "31", "10"))
    assert (got["collapse.skip"]["hits"], got["collapse.skip"]["total"]) == (1, 6)
    assert (got["collapse.gap"]["hits"], got["collapse.gap"]["total"]) == (4, 11)
    late = ct.tallies("26189", _packet(revised_at="2026-12-24T09:00+08:00"), {}, RESULTS, source="x", sale_deadline=CLOSES)
    assert all(r["total"] is None and "停售后改过" in r["note"] for r in late)
    assert ct.tallies("26189", _packet(), {}, RESULTS[:13], source="x", sale_deadline=CLOSES) == []
    for r in got.values():
        it.record("26189", **r)                                      # 计数项都登在 COUNTERS 里


def _mech(tmp_path, issue):
    z = tmp_path / "zucai"
    z.mkdir(exist_ok=True)
    (z / f"{issue}-packet.json").write_text(json.dumps(_packet(), ensure_ascii=False), "utf-8")
    (z / f"{issue}-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
    old = json.loads((z / "official-results.json").read_text("utf-8")) if (z / "official-results.json").exists() else {}
    (z / "official-results.json").write_text(json.dumps({**old, issue: " ".join(RESULTS)}), "utf-8")
    return it.mechanical(z, issue)


def test_mechanical_ledger_page_and_retro_show_progress_only(tmp_path):
    assert not [r for r in _mech(tmp_path, "26188") if r["counter"].startswith(ct.PREFIX)]
    ledger = tmp_path / "issue-tallies.jsonl"
    it.replace_mechanical(ledger, "26189", _mech(tmp_path, "26189"))
    rows = it.load(ledger)
    assert {r["counter"] for r in rows if r["counter"].startswith(ct.PREFIX)} == set(ct.COUNTERS)
    text = it.render(rows)
    assert f"collapse.loss｜{it.COUNTERS['collapse.loss']}：进度 5/{ct.READ_AT} 个队·场" in text
    assert "开0负" not in it.render(rows, counter="collapse.loss")
    assert ct.progress(rows) == {"n": 5, "gate": 300, "left": 295, "issues": 1, "last": "26189", "skip": 1, "gap": 4}
    from nutmeg.decision import hole_catch as hc

    assert ct.REGISTRATION["name"] not in hc.page_html("26188", rows)
    page = hc.page_html("26189", rows)
    assert ct.REGISTRATION["name"] in page and "<b>5</b> / 300 个队·场" in page
    col = ct.page_column("26189", rows)
    assert "负" not in col.split("登记原文")[0] and "开出" not in col.split("登记原文")[0]
    assert ct.page_column("26188", rows) == ""


def test_reading_stops_at_the_issue_that_crosses_the_gate_and_reads_pair_and_strata():
    def row(issue, counter, hits, total, expected, variance):
        return it.record(str(issue), counter, hits=hits, total=total, expected=expected, variance=variance, note="", source="auto：x")

    rows = []
    for k, issue in enumerate((26188, 26189, 26190, 26191)):
        rows += [row(issue, "collapse.loss", 1 + k, 5, 2.0, 1.2), row(issue, "collapse.draw", 1, 5, 1.5, 1.0),
                 row(issue, "collapse.wd", 3, 5, 3.0, 0.8), row(issue, "collapse.top2", 4, 5, 3.4, 0.9),
                 row(issue, "collapse.loss.fav", 0, 2, 0.5, 0.4)]
    r = ct.reading(rows, n_min=10)
    assert r["exp"] == "F26" and r["issues"] == ["26189", "26190"] and r["crossed"] is True
    assert (r["n"], r["hits"], r["expected"]) == (10, 5, 4.0)
    assert r["metric_pp"] == pytest.approx(10.0)
    assert r["ci_low_pp"] == pytest.approx(10.0 - 1.959964 * 2.4 ** 0.5 * 10)
    assert r["pair"]["n"] == 10 and r["pair"]["raw_pp"] == pytest.approx(-20.0)
    assert r["pair"]["metric_pp"] == pytest.approx(-20.0 + 8.0)
    assert r["draw"]["n"] == 10 and r["strata"]["fav"]["n"] == 4 and r["strata"]["away"]["n"] == 0
    assert ct.reading(rows, n_min=100)["crossed"] is False
    with pytest.raises(ValueError, match="缺 variance"):
        ct.reading([row(26189, "collapse.loss", 1, 5, 2.0, None)], n_min=5)


def test_the_registry_doc_carries_the_registration_text_and_older_experiments_stay_frozen():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )
    from nutmeg.ontology.rsi.models import frozen_hash

    for exp, head in (("F23", "7e6dc697"), ("F24", "813259e4"), ("F25", "b2a51005"), ("F25b", "6ea3b899")):
        assert frozen_hash(json.loads((REG / f"{exp}.json").read_text("utf-8"))).startswith(head), exp
    doc = load_registry_doc(REG / "F26.json")
    r = ct.REGISTRATION
    for field in ("name", "hypothesis", "groups", "primary", "baseline", "verdict", "forbidden", "overlap", "background", "read_at_how"):
        assert r[field] in json.dumps(doc, ensure_ascii=False), field
    assert r["read_at"].format(n=ct.READ_AT) in doc["stop_rule"]
    assert doc["authorization"]["choice"] == r["authorization"]
    for words in ("「不做票面规则，只登记成前瞻观察」", "「300 场（约 67 期）」", "「加（交 worker 改终审契约）」"):
        assert words in r["authorization"]
    assert doc["window"] == {"date_from": "2026-12-21", "n_min": 300, "date_to": "2027-12-21", "issue_from": str(ct.FROM)}
    assert doc["exp_id"] == ct.EXP_ID == "F26"
    assert set(doc["exits"].values()) == {"none"}
    f = doc["falsifier"]
    assert (f["bound"], f["direction"], f["threshold_pp"], f["n_min"]) == ("ci_lower", "gt_means_falsified", 0.0, 300)
    assert f["computed_by"] == "nutmeg.decision.collapse_team.reading"
    assert lane(doc) == "display" and is_observation_only(doc)
    require_external_first(doc)


def test_register_f26_and_grade_shows_progress_only(tmp_path, monkeypatch):
    from datetime import datetime

    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data_dir = tmp_path / "data"
    z = data_dir / "zucai"
    z.mkdir(parents=True)
    (z / "26189-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
    ledger = tmp_path / "issue-tallies.jsonl"
    it.upsert(ledger, it.record("26189", "collapse.loss", hits=2, total=5, expected=1.6, variance=0.98),
              it.record("26189", "collapse.wd", hits=3, total=5, expected=3.0, variance=0.5),
              it.record("26189", "collapse.top2", hits=4, total=5, expected=3.4))
    runner = CliRunner()
    r = runner.invoke(app, ["rsi", "register", str(REG / "F26.json"), "--by", "Jun", "--data-dir", str(data_dir)])
    assert r.exit_code == 0 and "观察型" in r.output, r.output
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2026-12-24T12:00:00+08:00"))
    r = runner.invoke(app, ["rsi", "grade", "--exp", "F26", "--data-dir", str(data_dir), "--registry-dir", str(REG), "--tallies", str(ledger)])
    assert r.exit_code == 0 and "F26 [prospective] 满门槛前只看进度：主组 5/300 队·场（1 期）" in r.output, r.output
    assert "2027-12-21 到期" in r.output
    with OntologyUnitOfWork(rsi_cli._kernel(data_dir).engine) as uow:
        assert uow.rsi.experiment("F26").frozen_hash == "b6f355d4e7ccf2372419661f69edb104ab53f23a11ee3a29d8f59ee6f22ee174"
        assert uow.rsi.latest_grade("F26", mode="prospective", stratum="zucai") is None
