# ruff: noqa: E501
"""前瞻实验 F38：热门不胜三档（Jun 2026-12-31「登记，只记分」「396 格」）。"""
import json
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import fav_miss as w
from nutmeg.decision import final_retro, hole_catch
from nutmeg.decision import issue_tallies as it
from nutmeg.decision.zucai_official import VOID

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
ISSUE, CLOSES = "27001", "2027-01-01T20:00:00+08:00"
AT = "2026-12-31T21:40+08:00"
HOME, AWAY, HOT = {"3": 0.5, "1": 0.25, "0": 0.25}, {"3": 0.25, "1": 0.3, "0": 0.45}, {"3": 0.7, "1": 0.2, "0": 0.1}
# 场 1–6 主 50%，7–8 客 45%，9–13 主 70%（不在范围），14 平局最大（没有热门）
FAIR = {**{str(n): HOME for n in range(1, 7)}, "7": AWAY, "8": AWAY, **{str(n): HOT for n in range(9, 14)}, "14": {"3": 0.3, "1": 0.4, "0": 0.3}}
FROZEN = {"fair": FAIR}
TIERS = {1: (w.MISS, "边锋停赛"), 2: (w.WIN, "对手两名中卫缺"), 3: (w.SAME, None), 4: (w.MISS, " "), 5: ("不胜", "x"),
         6: (w.MISS, "三天前踢满加时"), 7: (w.WIN, "主队定位球防不住"), 9: (w.MISS, "范围外")}
RESULTS = ["1", "3", "3", "0", "3", VOID, "0", "3", "0", "3", "3", "3", "3", "1"]


def _packet(tiers=TIERS, at=AT, final_at="2027-01-01T17:40:00+08:00"):
    t1 = [{"no": str(n), **({w.FIELD: tiers[n][0], w.BASIS: tiers[n][1]} if n in tiers else {})} for n in range(1, 15)]
    return {"issue": ISSUE, "built_at": final_at, "generated_at": final_at,
            "rows": [{"no": str(n)} for n in range(1, 15)], "final": {"at": final_at, "t1": t1, w.AT: at}}


def _tally(packet=None, frozen=FROZEN, watch=None, results=RESULTS, issue=ISSUE):
    return w.tallies(issue, packet or _packet(), frozen, watch, results, source="s", sale_deadline=CLOSES)


def _by(rows):
    return {r["counter"]: r for r in rows}


@pytest.mark.parametrize(("p", "want"), [
    (HOME, ("3", 0.5)), ({"3": 1.0, "1": 0.5, "0": 0.5}, ("3", 0.5)), ({"3": 0.3, "1": 0.4, "0": 0.3}, None),
    ({"3": 0.4, "1": 0.2, "0": 0.4}, None), ({}, None), (None, None)])
def test_the_favourite_is_the_single_biggest_side(p, want):
    assert w.favourite(p) == want


def test_the_range_takes_forty_and_leaves_sixty():
    assert [w.in_range(x) for x in (0.3999, 0.40, 0.5999, 0.60)] == [False, True, True, False]


def test_counts_both_groups_and_lists_what_is_missing():
    got = _by(_tally())
    assert set(got) == set(w.COUNTERS)
    miss, win = got["favmiss.miss"], got["favmiss.win"]
    assert (miss["hits"], miss["total"], miss["expected"], miss["variance"]) == (1, 1, 0.5, 0.25)          # 场 6 作废，场 9 不在范围
    assert (win["hits"], win["total"], win["expected"]) == (0, 2, pytest.approx(0.5 + 0.55))
    assert got[w.MAIN]["total"] == 3 and (got[w.SAME_N]["hits"], got[w.SAME_N]["total"]) == (1, 7)
    assert got[w.GAP]["hits"] == 3 and all(s in got[w.GAP]["note"] for s in ("场 4 写了「更可能不胜」却没有依据", "场 5 fav_miss「不胜」", "场 8 fav_miss「缺」"))
    assert got["favmiss.miss.beta"]["expected"] < 0.5 and "total" not in got[w.JUDGED]


def _watch(**kw):
    ticket = {str(n): "3" for n in range(1, 15)}
    base = {"tiers": w.tiers(_packet()), "fair": FAIR, "price": [{"faces": {**ticket, "1": "10"}}, {"faces": {**ticket, "1": "0"}}],
            "judged": [{"faces": {**ticket, "1": "10", "2": "10"}}, {"faces": {**ticket, "1": "0"}}],
            "core": {"1": {"n": 3, "full": True}, "2": {"n": 0, "full": True}, "7": {"n": 2, "full": False}}}
    return {**base, **kw}


def test_the_saved_copy_feeds_the_side_readings():
    got = _by(_tally(watch=_watch()))
    assert (got["favmiss.miss.off"]["total"], got["favmiss.miss.on"]["total"]) == (1, 0)
    assert (got["favmiss.win.on"]["total"], got["favmiss.win.off"]["total"]) == (1, 1)      # 场 2 押主；场 7 热门是客，没押
    assert (got["favmiss.miss.c2"]["total"], got["favmiss.win.c0"]["total"], got["favmiss.win.c2"]["total"]) == (1, 1, 0)
    judged = got[w.JUDGED]
    assert (judged["hits"], judged["total"]) == (-0.5, 1) and judged["expected"] == pytest.approx(0)        # 场 2 开主：少押一张


def test_a_tier_changed_after_saving_is_a_gap():
    kept = {k: v for k, v in w.tiers(_packet()).items() if k != "2"} | {"1": {"tier": w.WIN, "basis": "x"}}
    note = _by(_tally(watch=_watch(tiers=kept)))[w.GAP]["note"]
    assert "场 1 存过之后改了（比价更可能赢→更可能不胜）" in note and "场 2 存过之后改了（缺→比价更可能赢）" in note


@pytest.mark.parametrize(("change", "word"), [
    ({"frozen": None}, "没有停售前冻住的价"), ({"packet": _packet(final_at="2027-01-01T20:30:00+08:00")}, "停售"),
    ({"packet": _packet(at=None)}, "读不出"), ({"packet": _packet(at="2026-12-31")}, "读不出"),
    ({"packet": _packet(at="2027-01-01T20:00+08:00")}, "停售后才写完")])
def test_the_whole_issue_is_skipped(change, word):
    got = _tally(**change)
    assert len(got) == len(w.COUNTERS) and all("total" not in r and word in r["note"] for r in got)


def test_old_issues_are_not_backfilled():
    assert _tally(issue="26191") == [] and w.page_column("26191", []) == "" and w.check_lines(_packet({}), {}, "26191") == []
    assert w.retro_lines("26191", _packet(), FROZEN, None, RESULTS) == []


def test_packet_check_names_the_missing_cells():
    legs = {n: {"fair": {"home": p["3"], "draw": p["1"], "away": p["0"]}} for n, p in FAIR.items()}
    lines = w.check_lines(_packet(at=None), legs, ISSUE)
    assert len(lines) == 2 and all(f"{n}（" in lines[0] for n in (4, 5, 8)) and "9（" not in lines[0] and w.AT in lines[1]
    good = {n: (w.SAME, None) for n in range(1, 9)}
    assert w.check_lines(_packet(good), legs, ISSUE) == []


def test_retro_shows_one_issue_without_marks():
    text = "\n".join(w.retro_lines(ISSUE, _packet(), FROZEN, _watch(), RESULTS, sale_deadline=CLOSES))
    assert "| 1 | 主 | 50.0% | 更可能不胜 | 边锋停赛 | 没押热门 | 平 | 没赢 |" in text and "记缺：场 4" in text
    assert "✓" not in text and "✗" not in text


# —— 门槛与读数 ————————————————————————————————————————————————————————

def _rows(i, miss, win, miss_hits=None, win_hits=None):
    def row(g, n, hits):
        return {"issue": str(27001 + i), "counter": f"favmiss.{g}", "hits": n // 2 if hits is None else hits, "total": n,
                "expected": n * 0.5, "variance": n * 0.25}
    a, b = row("miss", miss, miss_hits), row("win", win, win_hits)
    return [a, b, {**a, "counter": w.MAIN, "hits": a["hits"] + b["hits"], "total": miss + win, "expected": (miss + win) / 2, "variance": (miss + win) / 4}]


@pytest.mark.parametrize(("miss_hits", "win_hits", "verdict", "gap"), [(130, 70, "成立", 30.3), (100, 99, "看不出", 0.5), (70, 130, "方向反了", -30.3)])
def test_reading_judges_once_at_the_first_full_issue(miss_hits, win_hits, verdict, gap):
    got = w.reading(_rows(0, 198, 198, miss_hits, win_hits) + _rows(1, 100, 100, 100, 0))
    assert got["issues"] == ["27001"] and got["verdict"] == verdict and got["metric_pp"] == pytest.approx(gap, abs=0.05)
    half = w.Z975 * (2 * 0.25 / 198) ** 0.5 * 100
    assert got["ci_high_pp"] - got["metric_pp"] == pytest.approx(half)


def test_a_thin_group_keeps_the_count_going_and_the_totals_hidden():
    rows = _rows(0, 300, 100)
    got = w.reading(rows)
    assert got["verdict"] is None and got["n"] == 400 and got["n_gate"] == 395 and w.verdict_lines(got) == []
    assert it.gate_progress(w.MAIN, rows) == (395, 396) and it.blinded("favmiss.miss", rows) is not None
    rows += _rows(1, 0, 50)                                                    # 300 对 150：刚好三分之一
    assert w.reading(rows)["verdict"] is not None and it.blinded("favmiss.miss", rows) is None
    rows += _rows(2, 200, 0)                                                   # 满过一次就不再遮回去
    assert it.blinded("favmiss.miss", rows) is None and w.reading(rows)["n"] == 450


def test_verdict_text_gives_the_side_readings():
    text = "\n".join(w.verdict_lines(w.reading(_rows(0, 198, 198, 130, 70))))
    assert "并排，不判" in text and "写「更可能不胜」：198 场，热门没赢 130、按价该 99.0" in text and "判断排序版对按价版" in text


# —— 接线 ——————————————————————————————————————————————————————————

def _disk(tmp_path, issue=ISSUE):
    z = tmp_path / "zucai"
    z.mkdir(exist_ok=True)
    system = {"fair": FAIR, "open_move": {}, "tickets": {}, "price_tickets": {}, "unclear": [], "restored": [], "jun_rulings_seen": [],
              "flags": [], "price_at": "x", "at": "2027-01-01T17:45:00+08:00"}
    for name, doc in (("packet", _packet()), ("issue", {"sale_deadline": CLOSES}), ("system-final", system)):
        (z / f"{issue}-{name}.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    (z / "official-results.json").write_text(json.dumps({issue: " ".join(RESULTS)}), "utf-8")
    return z


def test_ledger_and_page_hide_the_total_while_the_retro_shows_the_issue(tmp_path):
    from nutmeg.decision import iteration_loop

    z, ledger = _disk(tmp_path), tmp_path / "t.jsonl"
    it.replace_mechanical(ledger, ISSUE, it.mechanical(z, ISSUE))
    rows = it.load(ledger)
    assert {r["counter"] for r in rows if r["counter"].startswith(w.PREFIX)} == set(w.COUNTERS)
    for c in w.COUNTERS:
        if c != w.JUDGED:
            line = it.render(rows, counter=c)
            assert "进度 3/396 场" in line and "累计" not in line and "预期" not in line.split("进度", 1)[1], line
    assert any(r["counter"] == w.MAIN and r["got"] == 3 for r in iteration_loop.counters_progress(rows))
    head, text = w.page_column(ISSUE, rows).split("登记原文", 1)
    assert "<b>3</b> / 396 场" in head and "没赢" not in head and "记缺 3 场" in head and "原件读不到" not in text
    assert w.TITLE in hole_catch.page_html(ISSUE, rows) and w.TITLE not in hole_catch.page_html("26191", rows)
    steps = "\n".join(final_retro.steps(z, ISSUE))
    assert "热门不胜三档" in steps and "停售前没存下大奖形对照" in steps


def test_registry_doc_matches_the_code():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F38.json")
    assert doc["exp_id"] == w.EXP_ID and doc["window"]["n_min"] == doc["falsifier"]["n_min"] == w.READ_AT == 396
    assert doc["window"]["issue_from"] == str(w.FROM) == "27001" and doc["window"]["date_to"] == "2028-06-30"
    assert doc["window"]["date_from"] == doc["registered_at"]
    assert all(t in doc["stop_rule"] for t in (*w.TIERS, w.FIELD, w.BASIS, w.AT, "三分之一", "jackpot-watch.json"))
    assert doc["falsifier"]["computed_by"] == "nutmeg.decision.fav_miss.reading"
    assert set(doc["exits"].values()) == {"none"} and lane(doc) == "display" and is_observation_only(doc)
    assert (REG.parents[1] / doc["source_doc"]).exists()
    require_external_first(doc)


@pytest.mark.parametrize(("miss_hits", "win_hits", "kernel"), [(130, 70, "survived"), (100, 99, "inconclusive"), (70, 130, "falsified")])
def test_the_kernel_criterion_says_the_same_as_the_reading(miss_hits, win_hits, kernel):
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS
    from nutmeg.ontology.rsi.models import Falsifier

    doc = json.loads((REG / "F38.json").read_text("utf-8"))
    rows, dates = _rows(0, 198, 198, miss_hits, win_hits), {"27001": CLOSES}
    g = PROSPECTIVE_ADAPTERS["F38"](rows, window=doc["window"], deadlines=dates)
    f = Falsifier.from_dict(doc["falsifier"])
    assert f.evaluate(n_cum=g.n_cum, ci_low=g.ci_low_pp, ci_high=g.ci_high_pp).value == kernel
    thin = PROSPECTIVE_ADAPTERS["F38"](_rows(0, 396, 0), window=doc["window"], deadlines=dates)
    assert f.evaluate(n_cum=thin.n_cum, ci_low=thin.ci_low_pp, ci_high=thin.ci_high_pp) is None


def test_grade_and_status_before_and_after_registration(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data, ledger = tmp_path / "data", tmp_path / "t.jsonl"
    (data / "zucai").mkdir(parents=True)

    def put(i, *a):
        (data / "zucai" / f"{27001 + i}-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
        it.upsert(ledger, *(it.record(r["issue"], r["counter"], **{k: r[k] for k in ("hits", "total", "expected", "variance")}) for r in _rows(i, *a)))

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(data)])
        assert r.exit_code == 0, r.output
        return r.output

    grade = ("grade", "--exp", "F38", "--registry-dir", str(REG), "--tallies", str(ledger))
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-01-05T12:00:00+08:00"))
    put(0, 3, 2)
    assert "F38 写好、待登记：5/396 场（「更可能不胜」3、「比价更可能赢」2" in run(*grade)
    assert "[dry-run] 未登记" in run("register", str(REG / "F38.json"), "--by", "Jun", "--dry-run") and "F38" not in run("status")
    assert "观察型" in run("register", str(REG / "F38.json"), "--by", "Jun")
    out = run(*grade)
    assert "满门槛前只看进度：主组 5/396 场（1 期）" in out and "「更可能不胜」3" in out and "2028-06-30 到期" in out and "并排" not in out
    put(1, 195, 196, 128, 70)
    out = run(*grade)
    assert "F38 读数：两档合计 396 场" in out and "→ 成立" in out and "并排，不判" in out
    with OntologyUnitOfWork(rsi_cli._kernel(data).engine) as uow:
        assert uow.rsi.latest_grade("F38", mode="prospective", stratum="zucai").n_cum == 396
