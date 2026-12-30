# ruff: noqa: E501
"""前瞻实验 F37：故事响、价不跟，被看衰的队赢得比价多吗（Jun 2026-12-30「登记，294 场」）。"""
import json
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import final_retro, hole_catch
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import story_price as w

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
ISSUE, CLOSES = "27001", "2027-01-01T20:00:00+08:00"
FAIR = {"3": 0.5, "1": 0.25, "0": 0.25}


def _packet(rows, at="2027-01-01T17:40:00+08:00"):
    """rows：{场: (判读, 看衰方, 舆论)}；没列的场写「无故事 / 缺」。"""
    t4 = []
    for n in range(1, 15):
        v, side, crowd = rows.get(n, ("无故事", "缺", "分散"))
        t4.append({"no": str(n), "verdict": v, "crowd": crowd, "price": "未跟", "story": "x", **({} if side is None else {w.FIELD: side})})
    return {"issue": ISSUE, "built_at": at, "generated_at": at, "rows": [{"no": str(n)} for n in range(1, 15)],
            "final": {"at": at, "t4": t4}}


ROWS = {1: ("故事未进价", "主", "一边倒"), 2: ("价格逆着故事走", "客", "分散"), 3: ("故事未进价", "缺", "分散"),
        4: ("故事已进价", "主", "一边倒"), 5: ("故事未进价", "主", "缺")}
FROZEN = {"fair": {str(n): FAIR for n in range(1, 15)}, "open_move": {"1": {"3": -0.7, "1": 0.2, "0": 0.5}}}
CLOSING = {"1": {"sharp": {"fair_probability": {"home": 0.53, "draw": 0.24, "away": 0.23}}},
           "2": {"sharp": {"fair_probability": {"home": 0.52, "draw": 0.25, "away": 0.23}}}}
RESULTS = ["3", "3", "3", "3", "*"] + ["1"] * 9


def _results(void=False):
    from nutmeg.decision.zucai_official import VOID

    return [VOID if r == "*" and void else "1" if r == "*" else r for r in RESULTS]


def _by(rows):
    return {r["counter"]: r for r in rows}


def _tally(packet=None, frozen=FROZEN, results=None, closing=CLOSING, issue=ISSUE):
    return w.tallies(issue, packet or _packet(ROWS), frozen, closing, results or _results(void=True), source="s", sale_deadline=CLOSES)


def test_counts_only_the_two_verdicts_and_the_named_side():
    got = _by(_tally())
    assert set(got) == set(w.COUNTERS)
    main = got[w.MAIN]
    assert (main["hits"], main["total"], main["expected"]) == (1, 2, pytest.approx(0.75))      # 场 1 主赢、场 2 客没赢；场 5 作废
    assert main["variance"] == pytest.approx(0.25 + 0.1875)
    assert (got["story.win.unpriced"]["total"], got["story.win.against"]["total"]) == (1, 1)
    assert (got["story.win.loud"]["hits"], got["story.win.split"]["hits"]) == (1, 0)
    assert got[w.CLOSE]["hits"] == pytest.approx(3 - 2) and got[w.CLOSE]["variance"] == pytest.approx(9 + 4)
    assert (got[w.OPEN]["hits"], got[w.OPEN]["total"]) == (-0.7, 1) and "没数：场 2" in got[w.OPEN]["note"]
    assert (got[w.GAP]["hits"], got[w.GAP]["total"]) == (1, 3) and "场 3" in got[w.GAP]["note"]


def test_a_missing_crowd_stays_out_of_the_crowd_split():
    got = _by(_tally(results=_results()))
    assert got[w.MAIN]["total"] == 3 and got["story.win.loud"]["total"] + got["story.win.split"]["total"] == 2


@pytest.mark.parametrize(("change", "word"), [
    ({"frozen": None}, "没有停售前冻住的价"), ({"packet": _packet(ROWS, at="2027-01-01T20:30:00+08:00")}, "停售")])
def test_the_whole_issue_is_skipped_without_a_presale_price_or_final(change, word):
    got = _tally(**change)
    assert len(got) == len(w.COUNTERS) and all("total" not in r and word in r["note"] for r in got)


def test_old_issues_are_not_backfilled():
    assert _tally(issue="26190") == [] and w.page_column("26190", []) == "" and w.check_lines(_packet({1: ("故事未进价", None, "分散")}), "26190") == []


def test_packet_check_names_the_missing_cell():
    bad = w.check_lines(_packet({**ROWS, 6: ("无故事", None, "分散"), 7: ("无故事", "热门", "分散")}), ISSUE)
    assert len(bad) == 2 and "场 6、7 没写" in bad[0] and "场 3 判" in bad[1]
    assert w.check_lines(_packet({1: ROWS[1]}), ISSUE) == []


def test_retro_uses_one_number_for_both_verdicts_and_no_marks():
    text = "\n".join(w.retro_lines(ISSUE, _packet(ROWS), FROZEN, CLOSING, _results(void=True), sale_deadline=CLOSES))
    assert "| 1 | 故事未进价 | 一边倒 | 主 | -0.7 | 50.0 | 53.0 | +3.0 | 价格没信故事 | 赢 |" in text
    assert "| 2 | 价格逆着故事走 | 分散 | 客 | 缺 | 25.0 | 23.0 | -2.0 | 价格跟了故事 | 没赢 |" in text
    assert "✓" not in text and "✗" not in text and "场 3 没写看衰哪一方" in text and "故事已进价 场 4" in text


def _row(i, hits, total=100, p=0.4, counter=w.MAIN, **kw):
    return {"issue": str(27001 + i), "counter": counter, "hits": hits, "total": total, "expected": total * p, "variance": total * p * (1 - p)} | kw


@pytest.mark.parametrize(("hits", "verdict"), [(60, "成立"), (41, "看不出"), (20, "不成立")])
def test_reading_judges_once_at_the_first_issue_that_fills_the_gate(hits, verdict):
    rows = [_row(i, hits) for i in range(3)] + [_row(3, 100)]
    got = w.reading(rows)
    assert got["issues"] == ["27001", "27002", "27003"] and got["verdict"] == verdict and got["metric_pp"] == pytest.approx(hits - 40)
    assert w.reading(rows[:2])["verdict"] is None and w.verdict_lines(w.reading(rows[:2])) == []


def test_the_side_readings_are_means_in_points():
    rows = [_row(0, 170, total=294), _row(0, 6.0, total=3, counter=w.CLOSE, variance=14.0)]      # 1、2、3
    got = w.reading(rows)
    assert got["close"]["mean"] == 2 and got["close"]["high"] - 2 == pytest.approx(w.Z975 / 3 ** 0.5)
    text = "\n".join(w.verdict_lines(got))
    assert "并排，不判" in text and "3 场，平均 +2.00 个点" in text and "开盘到存价：没有数" in text
    assert "平均 +2.00 个点" in it.render([r | {"note": ""} for r in rows], counter=w.CLOSE)


def _disk(tmp_path, issue=ISSUE):
    z = tmp_path / "zucai"
    z.mkdir(exist_ok=True)
    for name, doc in (("packet", _packet(ROWS)), ("issue", {"sale_deadline": CLOSES}), ("closing-odds", CLOSING),
                      ("system-final", {"fair": FROZEN["fair"], "open_move": FROZEN["open_move"], "tickets": {}, "price_tickets": {}, "unclear": [],
                                        "restored": [], "jun_rulings_seen": [], "flags": [], "price_at": "x", "at": "2027-01-01T17:45:00+08:00"})):
        (z / f"{issue}-{name}.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    (z / "official-results.json").write_text(json.dumps({issue: " ".join(_results())}), "utf-8")
    return z


def test_ledger_and_page_hide_the_total_while_the_retro_shows_the_issue(tmp_path):
    from nutmeg.decision import iteration_loop

    z, ledger = _disk(tmp_path), tmp_path / "t.jsonl"
    it.replace_mechanical(ledger, ISSUE, it.mechanical(z, ISSUE))
    rows = it.load(ledger)
    assert {r["counter"] for r in rows if r["counter"].startswith(w.PREFIX)} == set(w.COUNTERS)
    for c in w.COUNTERS:
        line = it.render(rows, counter=c)
        assert "进度 3/294 场" in line and "累计" not in line and "预期" not in line.split("进度", 1)[1], line
    assert any(r["counter"] == w.MAIN and r["got"] == 3 for r in iteration_loop.counters_progress(rows))
    head, text = w.page_column(ISSUE, rows).split("登记原文", 1)
    assert "<b>3</b> / 294 场" in head and "记缺 1 场" in head and "原件读不到" not in text and "信价格，不信故事" in text
    assert w.TITLE in hole_catch.page_html(ISSUE, rows) and w.TITLE not in hole_catch.page_html("26191", rows)
    assert "从存价到收盘胜率涨了几个点" in "\n".join(final_retro.steps(z, ISSUE))


def test_old_issues_keep_the_old_retro_wording(tmp_path):
    text = "\n".join(final_retro.steps(_disk(tmp_path, "26190"), "26190"))
    assert "收盘价有没有往故事那边走" in text and "从存价到收盘胜率" not in text


def test_system_final_freezes_the_move_since_opening():
    from nutmeg.decision.system_final import _open_move

    micro = {"drift_home_pp": -2.1, "drift_draw_pp": 0.9, "drift_away_pp": 1.2}
    assert _open_move({"matches": [{"match_no": "1", "micro": micro}, {"match_no": "2", "micro": None}]}) == {"1": {"3": -2.1, "1": 0.9, "0": 1.2}}
    assert _open_move(None) == {}


def test_registry_doc_matches_the_code():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F37.json")
    assert doc["exp_id"] == w.EXP_ID and doc["window"]["n_min"] == doc["falsifier"]["n_min"] == w.READ_AT == 294
    assert doc["window"]["issue_from"] == str(w.FROM) == "27001" and doc["window"]["date_to"] == "2027-12-31"
    assert doc["window"]["date_from"] == doc["registered_at"] == "2026-12-31"
    assert doc["authorization"]["words"] == "登记，294 场" and "信价格，不信故事" in doc["claim"]
    assert "首次满 294 场" in doc["stop_rule"] and doc["falsifier"]["computed_by"] == "nutmeg.decision.story_price.reading"
    assert set(doc["exits"].values()) == {"none"} and lane(doc) == "display" and is_observation_only(doc)
    assert (REG.parents[1] / doc["source_doc"]).exists()
    require_external_first(doc)


@pytest.mark.parametrize(("low", "high", "verdict", "kernel"), [
    (1, 9, "成立", "survived"), (-9, -1, "不成立", "falsified"), (-3, 5, "看不出", "inconclusive")])
def test_the_kernel_criterion_says_the_same_as_the_reading(monkeypatch, low, high, verdict, kernel):
    from nutmeg.ontology.rsi.models import Falsifier

    monkeypatch.setattr(w, "_sum", lambda rows: {"n": 294, "metric_pp": (low + high) / 2, "ci_low_pp": low, "ci_high_pp": high})
    assert w.reading([_row(0, 1, total=294)])["verdict"] == verdict
    f = Falsifier.from_dict(json.loads((REG / "F37.json").read_text("utf-8"))["falsifier"])
    assert f.evaluate(n_cum=294, ci_low=low, ci_high=high).value == kernel


def test_grade_and_status_before_and_after_registration(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data, ledger = tmp_path / "data", tmp_path / "t.jsonl"
    (data / "zucai").mkdir(parents=True)

    def put(i, hits, total):
        (data / "zucai" / f"{27001 + i}-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
        it.upsert(ledger, it.record(str(27001 + i), w.MAIN, hits=hits, total=total, expected=total * .4, variance=total * .24))

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(data)])
        assert r.exit_code == 0, r.output
        return r.output

    grade = ("grade", "--exp", "F37", "--registry-dir", str(REG), "--tallies", str(ledger))
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-01-05T12:00:00+08:00"))
    put(0, 3, 4)
    assert "F37 写好、待登记：主组 4/294 场" in run(*grade)
    assert "F37" not in run("status")
    assert "观察型" in run("register", str(REG / "F37.json"), "--by", "Jun")
    out = run(*grade)
    assert "满门槛前只看进度：主组 4/294 场（1 期）" in out and "2027-12-31 到期" in out and "并排" not in out
    status = next(x for x in run("status", "--exp", "F37").splitlines() if x.startswith("F37"))
    assert "/294" in status and "CI" not in status
    put(1, 157, 290)
    out = run(*grade)
    assert "F37 读数：294 场，赢 160" in out and "成立" in out and "并排，不判" in out
    with OntologyUnitOfWork(rsi_cli._kernel(data).engine) as uow:
        g = uow.rsi.latest_grade("F37", mode="prospective", stratum="zucai")
    assert g.n_cum == 294 and g.metric_value_pp == pytest.approx((160 - 117.6) / 294 * 100)
