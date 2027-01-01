# ruff: noqa: E501
"""F39 案例卡每场指一面：和那一面的价比、一场只算一次、价和登记不合格整期记缺、满门槛前不出开出数、原件和代码一致。"""
import json
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import case_lean as cl
from nutmeg.decision import issue_tallies as it

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
CLOSES = "2027-01-10 22:30"
TARGET = {"home": "甲", "away": "乙", "fav_face": "3", "price": {"主胜": 50.0, "平": 30.0, "客胜": 20.0}}
DRAW = ["3"] * 14


def _card(no="1", lean="主胜", sure="小", home=None, cases=("主胜",), sealed="2027-01-10T18:05:00+08:00", kickoff="2027-01-10T23:00:00+08:00"):
    return cl.card({**TARGET, "no": no, "home": home or f"主{no}"}, {"lean": lean, "sure": sure, "why": "w", "wrong_if": "i"},
                   [{"opened": x} for x in cases], kickoff=kickoff, sealed_at=sealed)


def _seal(data, issue, cards, *, gap=(), closes=CLOSES, **over):
    out = data / "case-cards" / issue
    out.mkdir(parents=True)
    (data / "zucai").mkdir(exist_ok=True)
    (data / "zucai" / f"{issue}-issue.json").write_text(json.dumps({"sale_deadline": closes}), "utf-8")
    day = closes[:10]
    pack = {"version": cl.VERSION, "prompt_sha": cl.SHA, "model": cl.MODEL, "effort": cl.EFFORT, "cutoff": cl.FIRST_CUTOFF,
            "registered_at": "2027-01-02T09:00:00+08:00", "price_at": f"{day}T17:20:00+08:00", "at": f"{day}T18:00:00+08:00",
            "matches": {c["no"]: {} for c in cards} | {no: {} for no in gap}, "missing": {"14": "没价"}, **over}
    (out / "pack.json").write_text(json.dumps(pack), "utf-8")
    for c in cards:
        (out / f"call-{c['no']}.json").write_text(json.dumps(c, ensure_ascii=False), "utf-8")
    for no in gap:
        (out / f"pick-{no}.json").write_text(json.dumps({"missing": "没找到够像的"}, ensure_ascii=False), "utf-8")


def _tally(data, issue="27010", results=DRAW, closing=None, closes=CLOSES):
    return {r["counter"]: r for r in cl.tallies(data, issue, closing or {}, results, source="s", sale_deadline=closes)}


def test_there_is_no_way_to_stand_aside():
    assert cl.LEAN_SCHEMA["properties"]["lean"]["enum"] == ["主胜", "平", "客胜"]


@pytest.mark.parametrize("reply, cases", [({"lean": "不动", "sure": "小"}, [{}]), ({"lean": "平", "sure": "很大"}, [{}]), ({"lean": "平", "sure": "小"}, [])])
def test_a_broken_answer_or_no_case_is_not_a_card(reply, cases):
    with pytest.raises(ValueError):
        cl.card({**TARGET, "no": "1"}, {"why": "", "wrong_if": "", **reply}, cases, kickoff=CLOSES, sealed_at=CLOSES)


@pytest.mark.parametrize("built, sealed, ok", [("17:15", "18:00", True), ("15:04", "18:00", False), ("18:30", "18:00", False), ("17:15", "22:30", False), (None, "18:00", False)])
def test_only_the_price_of_the_closing_day_counts(built, sealed, ok):
    at = lambda t: t and f"2027-01-10T{t}:00+08:00"  # noqa: E731
    assert cl.priced_in_time(at(built), at(sealed), CLOSES) is ok


def test_every_counter_of_one_issue(tmp_path):
    cards = [_card("1", "主胜", "小", cases=("平", "平", "主胜")), _card("2", "平", "中", cases=("主胜", "平")), _card("3", "客胜", "大"), _card("4")]
    _seal(tmp_path, "27010", cards, gap=("5",))
    closing = {"1": {"sharp": {"fair_probability": {"home": .53, "draw": .28, "away": .19}}}}
    got = _tally(tmp_path, results=["3", "1", "3", "*", *["3"] * 10], closing=closing)
    assert set(got) == set(cl.COUNTERS)
    assert (got[cl.MAIN]["hits"], got[cl.MAIN]["total"]) == (2, 3) and got[cl.MAIN]["expected"] == pytest.approx(1.0)      # 场 4 作废
    assert got[cl.MAIN]["variance"] == pytest.approx(.25 + .21 + .16)
    assert [got[f"{cl.MAIN}.{s}"]["total"] for s in cl.STRATA] == [1, 1, 1, 1, 1, 1, 3, 0]
    assert (got[cl.FAV]["hits"], got[cl.FAV]["expected"]) == (2, pytest.approx(1.5))
    assert (got[cl.COPY]["hits"], got[cl.COPY]["total"]) == (1, 2)        # 场 1 照抄平没开，场 2 并列不计，场 3 照抄主胜开
    assert got[cl.CLOSE]["hits"] == pytest.approx(3.0) and got[cl.CLOSE]["total"] == 1 and "没数：场 2、3" in got[cl.CLOSE]["note"]
    assert got[cl.GAP]["hits"] == 10 and "场 5 没找到够像的" in got[cl.GAP]["note"] and "场 14 没价" in got[cl.GAP]["note"]


@pytest.mark.parametrize("over, why", [({"price_at": "2027-01-10T15:04:00+08:00"}, "17:15"), ({"at": "2027-01-10T22:31:00+08:00"}, "停售后"),
                                       ({"registered_at": "2027-01-10T18:30:00+08:00"}, "早于登记"), ({"registered_at": None}, "早于登记"),
                                       ({"version": "cc2"}, "不是登记的问法"), ({"prompt_sha": "x"}, "不是登记的问法"), ({"model": "别的"}, "不是登记的问法")])
def test_a_whole_issue_goes_missing(tmp_path, over, why):
    _seal(tmp_path, "27010", [_card()], **over)
    got = _tally(tmp_path)
    assert got[cl.GAP]["hits"] == 14 and why in got[cl.GAP]["note"]
    assert all("total" not in r for c, r in got.items() if c != cl.GAP)


def test_issues_nobody_ran_are_missing_and_old_issues_are_not_counted(tmp_path):
    assert _tally(tmp_path)[cl.GAP]["note"] == "这一期没跑"
    assert _tally(tmp_path, "27001") == {} and _tally(tmp_path, "27002") == {}


def test_a_match_in_two_issues_counts_once_in_the_first_card(tmp_path):
    _seal(tmp_path, "27010", [_card("1", home="甲")])
    _seal(tmp_path, "27011", [_card("9", home="甲", sealed="2027-01-11T18:05:00+08:00"), _card("2", home="丙", sealed="2027-01-11T18:05:00+08:00")], closes="2027-01-11 22:30")
    _seal(tmp_path, "27030", [_card("3", home="甲", sealed="2027-02-10T18:05:00+08:00", kickoff="2027-02-10T23:00:00+08:00")], closes="2027-02-10 22:30")
    assert _tally(tmp_path)[cl.MAIN]["total"] == 1
    second = _tally(tmp_path, "27011", closes="2027-01-11 22:30")
    assert second[cl.MAIN]["total"] == 1 and "场 9" not in second[cl.GAP]["note"]
    assert _tally(tmp_path, "27030", closes="2027-02-10 22:30")[cl.MAIN]["total"] == 1      # 隔了一个月是另一场
    assert any("场 9（27010）" in x for x in cl.retro_lines(tmp_path, "27011", {}, DRAW, sale_deadline="2027-01-11 22:30"))


def test_a_card_sealed_after_the_close_is_missing(tmp_path):
    _seal(tmp_path, "27010", [_card("1", sealed="2027-01-10T22:31:00+08:00"), _card("2")])
    got = _tally(tmp_path)
    assert got[cl.MAIN]["total"] == 1 and "场 1 停售后才封存" in got[cl.GAP]["note"]


def test_the_pool_is_split_by_the_cutoff_it_was_packed_with(tmp_path):
    _seal(tmp_path, "27010", [_card()], cutoff="2027-03-01")
    got = _tally(tmp_path)
    assert got[f"{cl.MAIN}.p_old"]["total"] == 0 and got[f"{cl.MAIN}.p_new"]["total"] == 1


def _rows(i, n, hits, *, fav_hits=None, gap=2):
    def row(counter, h):
        return {"issue": str(27003 + i), "counter": counter, "hits": h, "total": n, "expected": .5 * n, "variance": .25 * n}
    return [row(cl.MAIN, hits), row(cl.FAV, hits if fav_hits is None else fav_hits), row(f"{cl.MAIN}.k_fav", hits), row(f"{cl.MAIN}.s_low", hits),
            {"issue": str(27003 + i), "counter": cl.GAP, "hits": gap, "total": 14}]


def test_the_ledger_hides_openings_until_the_threshold(tmp_path):
    from nutmeg.decision import iteration_loop

    _seal(tmp_path, "27010", [_card("1"), _card("2", "平")])
    (tmp_path / "zucai" / "official-results.json").write_text(json.dumps({"27010": " ".join(DRAW)}), "utf-8")
    ledger = tmp_path / "t.jsonl"
    it.replace_mechanical(ledger, "27010", it.mechanical(tmp_path / "zucai", "27010"))
    rows = it.load(ledger)
    assert {r["counter"] for r in rows if r["counter"].startswith(cl.PREFIX)} == set(cl.COUNTERS)
    for c in cl.COUNTERS:
        line = it.render(rows, counter=c)
        assert "进度 2/480 场" in line and "累计" not in line and "预期" not in line.split("进度", 1)[1], line
    assert any(r["counter"] == cl.MAIN and r["got"] == 2 for r in iteration_loop.counters_progress(rows))
    text = cl.progress_text(cl.progress(rows))
    assert text == "2/480 场（1 期；记缺 12 场）；指热门 1、平 1、弱方 0；把握小 2、中 0、大 0"


def test_nothing_reaches_the_packet_page():
    from nutmeg.decision import hole_catch

    assert "案例卡" not in hole_catch.page_html("27010", _rows(0, 10, 5))


def test_reading_is_taken_once_at_the_first_crossing():
    rows = [*_rows(0, 400, 200), *_rows(1, 100, 60), *_rows(2, 100, 100)]
    r = cl.reading(rows)
    assert r["issues"] == ["27003", "27004"] and r["n"] == 500 and r["verdict"] == "看不出"
    assert cl.reading(rows[:5])["verdict"] is None and cl.verdict_lines(cl.reading(rows[:5])) == []


def test_a_win_no_better_than_the_favourite_is_not_credited_to_the_cases():
    assert "看不出是旧比赛的功劳" in cl.verdict_lines(cl.reading(_rows(0, 480, 300)))[0]
    assert "看不出是旧比赛的功劳" not in cl.verdict_lines(cl.reading(_rows(0, 480, 300, fav_hits=250)))[0]


@pytest.mark.parametrize(("hits", "zh", "kernel"), [(300, "成立", "survived"), (240, "看不出", "inconclusive"), (180, "不成立", "falsified")])
def test_the_kernel_criterion_says_the_same_as_the_reading(hits, zh, kernel):
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS
    from nutmeg.ontology.rsi.models import Falsifier

    doc = json.loads((REG / "F39.json").read_text("utf-8"))
    g = PROSPECTIVE_ADAPTERS["F39"](_rows(0, 480, hits), window=doc["window"], deadlines={"27003": CLOSES})
    assert cl.reading(_rows(0, 480, hits))["verdict"] == zh
    assert Falsifier.from_dict(doc["falsifier"]).evaluate(n_cum=g.n_cum, ci_low=g.ci_low_pp, ci_high=g.ci_high_pp).value == kernel


def test_registry_doc_matches_the_code():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F39.json")
    assert doc["exp_id"] == cl.EXP_ID and doc["window"]["n_min"] == doc["falsifier"]["n_min"] == cl.READ_AT == 480
    assert doc["window"]["issue_from"] == str(cl.FROM) and doc["window"]["date_from"] == doc["registered_at"]
    assert int(doc["window"]["date_to"][:4]) == int(doc["registered_at"][:4]) + 1 and doc["window"]["date_to"][4:] == doc["registered_at"][4:]
    assert all(t in doc["stop_rule"] for t in (cl.SHA, cl.MODEL, cl.EFFORT, cl.PASS_REASON, *cl.LEAN, doc["window"]["date_to"]))
    assert doc["falsifier"]["computed_by"] == "nutmeg.decision.case_lean.reading"
    assert set(doc["exits"].values()) == {"none"} and lane(doc) == "display" and is_observation_only(doc)
    assert (REG.parents[1] / doc["source_doc"]).exists()
    require_external_first(doc)


def test_grade_and_registration(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data, ledger = tmp_path / "data", tmp_path / "t.jsonl"
    (data / "zucai").mkdir(parents=True)

    def put(i, *a, **k):
        (data / "zucai" / f"{27003 + i}-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
        it.upsert(ledger, *(it.record(r["issue"], r["counter"], **{f: r.get(f) for f in ("hits", "total", "expected", "variance")}) for r in _rows(i, *a, **k)))

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(data)])
        assert r.exit_code == 0, r.output
        return r.output

    grade = ("grade", "--exp", "F39", "--registry-dir", str(REG), "--tallies", str(ledger))
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-01-12T12:00:00+08:00"))
    put(0, 12, 7)
    assert "F39 写好、待登记：12/480 场（1 期；记缺 2 场）" in run(*grade)
    with pytest.raises(ValueError, match="还没登记"):
        cl.registered(data)
    assert "[dry-run] 未登记" in run("register", str(REG / "F39.json"), "--by", "Jun", "--dry-run")
    with pytest.raises(ValueError, match="还没登记"):
        cl.registered(data)
    run("register", str(REG / "F39.json"), "--by", "Jun")
    assert datetime.fromisoformat(cl.registered(data))
    out = run(*grade)
    assert "满门槛前只看进度：主组 12/480 场（1 期）" in out and "指热门 12" in out and "2028-01-02 到期" in out and "开 7" not in out
    put(1, 480, 300, fav_hits=250)
    out = run(*grade)
    assert "F39 读数：492 场" in out and "→ 成立，赢了市场价。" in out and "并排，不判" in out
    with OntologyUnitOfWork(rsi_cli._kernel(data).engine) as uow:
        assert uow.rsi.latest_grade("F39", mode="prospective", stratum="zucai").n_cum == 492
    monkeypatch.setattr(cl, "SHA", "换了")
    with pytest.raises(ValueError, match="指纹不符"):
        cl.registered(data)
