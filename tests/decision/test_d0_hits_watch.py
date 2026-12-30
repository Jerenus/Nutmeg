# ruff: noqa: E501
"""前瞻实验 F34：初稿 D0 中的次数，比按价该中的多吗（Jun 2026-12-30「190 期」「看 D0 自己，按价票并排」）。"""
from __future__ import annotations

import copy
import json
from datetime import datetime
from itertools import product
from math import comb
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import d0_hits_watch as w
from nutmeg.decision import draft_d0, iteration_loop
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import two_paths as tp

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
ISSUE, CLOSES = "27001", "2027-01-01 20:00"
NINE = {str(n): f for n, f in zip(range(1, 10), ("31", "31", "31", "31", "10", "3", "3", "310", "3"), strict=True)}
RESULTS = ["3", "1", "3", "3", "0", "3", "3", "0", "3", "1", "1", "0", "3", "3"]      # D0 全中


def _doc(faces=None, **over) -> dict:
    legs = {str(n): {"belief": {"home": 0.40 + 0.02 * n, "draw": 0.30 - 0.01 * n, "away": 0.30 - 0.01 * n}} for n in range(1, 15)}
    cand = {"label": "初稿", "channel": "renjiu", "cap_yuan": 512, "faces": faces or NINE}
    other = {**cand, "label": "刹车档", "faces": {str(n): "3" for n in range(1, 10)}}
    return {"issue": ISSUE, "built_at": "2026-12-31T07:00:00+00:00", "rule": "prescription_faithful", "hash": "aaa", "legs": legs,
            "candidates": [other, cand], "d0_of": {"hash": "aaa", "frozen_at": "2026-12-31T07:00:00+00:00"}} | over


def _by(doc, results=RESULTS, *, issue=ISSUE, late=None, closes=CLOSES) -> dict:
    return {r["counter"]: r for r in w.tallies(issue, doc, late, results, source="auto：t", sale_deadline=closes)}


def _late(p=(0.5, 0.25, 0.25), at="2027-01-01T18:00:00+08:00") -> dict:
    return {"at": at, "fair": {str(n): dict(zip("310", p, strict=True)) for n in range(1, 15)}}


def _prob(doc, faces) -> float:
    out = 1.0
    for n, f in faces.items():
        out *= sum(doc["legs"][n]["belief"][{"3": "home", "1": "draw", "0": "away"}[c]] for c in f)
    return out


def test_counts_the_draft_ticket_at_the_price_frozen_in_the_d0_file():
    doc = _doc()
    got = _by(doc, late=_late())
    assert set(got) == set(w.COUNTERS)
    assert (got[w.MAIN]["hits"], got[w.MAIN]["total"]) == (1, 1) and got[w.MAIN]["expected"] == pytest.approx(_prob(doc, NINE))
    assert _by(doc, ["0", *RESULTS[1:]])[w.MAIN]["hits"] == 0
    fair = {n: x["belief"] for n, x in doc["legs"].items()}
    price = w.price_ticket(w.case(doc, RESULTS, CLOSES)[0])
    assert price == tp.best_single(fair, [str(n) for n in range(1, 15)], 2 ** 5 * 3, pick=9)
    assert got["d0hit.price"]["expected"] == pytest.approx(_prob(doc, price))
    assert got["d0hit.d0_beta"]["expected"] != got[w.MAIN]["expected"] and got["d0hit.d0_beta"]["hits"] == 1
    assert got["d0hit.d0_late"]["expected"] == pytest.approx(0.75 ** 4 * 0.5 * 0.5 ** 3)
    assert _by(doc)["d0hit.d0_late"]["total"] is None and _by(doc)[w.MAIN]["total"] == 1
    assert _by(doc, late=_late(at="2027-01-01T20:00:00+08:00"))["d0hit.d0_late"]["total"] is None


def test_the_difference_variance_matches_a_full_enumeration():
    """两张票同时中的概率：把用到的场逐个赛果列完，比独立假设算出来的更准。"""
    doc = _doc()
    c = w.case(doc, RESULTS, CLOSES)[0]
    price = w.price_ticket(c)
    used = sorted(set(NINE) | set(price), key=int)
    mean = square = 0.0
    alive = [(1.0, True, True)]
    for n in used:                                   # 逐场展开，按（D0 还活、按价票还活）合并
        nxt: dict = {}
        for (p, a, b), (face, key) in product(alive, (("3", "home"), ("1", "draw"), ("0", "away"))):
            k = (a and face in NINE.get(n, "310"), b and face in price.get(n, "310"))
            nxt[k] = nxt.get(k, 0.0) + p * c["fair"][n][key]
        alive = [(p, *k) for k, p in nxt.items()]
    for p, a, b in alive:
        mean, square = mean + p * (a - b), square + p * (a - b) ** 2
    got = _by(doc)["d0hit.diff"]
    assert got["expected"] == pytest.approx(mean) and got["variance"] == pytest.approx(square - mean ** 2)


@pytest.mark.parametrize(("doc", "word"), [
    (None, "没有 D0 文件"),
    (_doc(built_at="2027-01-01T12:00:00+00:00"), "组票不早于停售"),
    (_doc(d0_of={"frozen_at": "2027-01-01T21:00:00+08:00"}), "定版不早于停售"),
    (_doc(d0_of={"frozen_at": "2026-12-31T07:00:00+00:00", "backfilled_from": "工作台"}), "回填"),
    (_doc({str(n): "3" for n in range(1, 9)}), "没有九场"),
    (_doc(rule="another"), "不是登记的那一套"),
    (_doc(candidates=[{**_doc()["candidates"][1], "cap_yuan": 800}]), "不是登记的那一套"),
    (_doc(legs={k: v for k, v in _doc()["legs"].items() if k != "14"}), "只有 13 场有价"),
])
def test_unusable_issues_only_record_the_reason(doc, word):
    got = _by(doc)
    assert word in got[w.MAIN]["note"] and all(got[c]["total"] is None for c in w.COUNTERS if c != "d0hit.gap")
    assert (got["d0hit.gap"]["hits"], got["d0hit.gap"]["total"]) == (1, 1)
    assert word in "\n".join(w.retro_lines(ISSUE, doc, RESULTS, issue_doc={"sale_deadline": CLOSES}))


def test_void_matches_and_the_start_issue():
    doc = _doc()
    assert "选到作废场（1）" in _by(doc, ["*", *RESULTS[1:]])[w.MAIN]["note"]
    price = w.price_ticket(w.case(doc, RESULTS, CLOSES)[0])
    only = next(n for n in price if n not in NINE)
    results = [("*" if str(i) == only else r) for i, r in enumerate(RESULTS, 1)]
    got = _by(doc, results)
    assert got[w.MAIN]["total"] == 1 and got["d0hit.price"]["total"] is None and got["d0hit.diff"]["total"] is None
    assert got["d0hit.gap"]["hits"] == 0
    assert _by(doc, issue="26190") == {} and _by(doc, []) == {} and "读不到停售时刻" in _by(doc, closes=None)[w.MAIN]["note"]


def _mech(z: Path, issue: str, *, d0=None, rolling=None, legs=None) -> list[dict]:
    z.mkdir(exist_ok=True)
    docs = {f"{issue}-issue": {"sale_deadline": CLOSES}, "official-results": {issue: " ".join(RESULTS)},
            f"{issue}-draft": rolling or _doc(), f"{issue}-legs-base": {"legs": legs or {}}}
    for name, doc in (docs | ({f"{issue}-draft-d0": d0} if d0 else {})).items():
        (z / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return it.mechanical(z, issue)


def test_a_rerun_of_the_research_keeps_the_first_d0(tmp_path):
    z = tmp_path / "zucai"
    z.mkdir()
    first, second = _doc(), _doc({**NINE, "1": "0"}, hash="bbb")
    for doc in (first, second):
        draft_d0.freeze(z, ISSUE, {k: v for k, v in doc.items() if k != "d0_of"}, "md", researched=True)
    d0 = draft_d0.d0_doc(z, ISSUE)
    d0["d0_of"]["frozen_at"] = first["d0_of"]["frozen_at"]          # freeze 盖的是跑测试的时刻
    (z / f"{ISSUE}-draft-d0.json").unlink()

    def main(**kw):
        return next(r for r in _mech(z, ISSUE, rolling=second, **kw) if r["counter"] == w.MAIN)

    assert "没有 D0 文件" in main()["note"]                          # 只有滚动初稿：不退回
    got = main(d0=d0)
    assert got["hits"] == 1 and got["note"].startswith("9/9")        # 滚动版写 0、已经死了，数的仍是第一版
    moved = {n: {"fair": {"home": 0.9, "draw": 0.05, "away": 0.05}} for n in map(str, range(1, 15))}
    assert main(d0=d0, legs=moved) == got                            # 停售后刷新的 legs-base 不影响


def test_ledger_loop_and_page_hide_the_running_total_while_the_retro_shows_the_issue(tmp_path):
    from nutmeg.decision import final_retro, hole_catch

    z, ledger = tmp_path / "zucai", tmp_path / "issue-tallies.jsonl"
    assert not [r for r in _mech(z, "26190", d0=_doc()) if r["counter"].startswith(w.PREFIX)]
    it.upsert(ledger, *(it.record(str(26170 + i), "shape.d0", hits=int(i == 0), total=1, note="旧期备注") for i in range(12)))
    it.replace_mechanical(ledger, ISSUE, _mech(z, ISSUE, d0=_doc()))
    rows = it.load(ledger)
    assert next(r for r in rows if (r["issue"], r["counter"]) == (ISSUE, "shape.d0"))["hits"] == 1          # 账照记
    for c in w.COUNTERS:
        line = it.render(rows, counter=c)
        assert "进度 1/190 期" in line and "累计" not in line and "9/9，" not in line, line
    old, new = it.render(rows, counter="shape.d0"), it.render(rows, counter="shape.d0", issue=ISSUE)
    assert "累计 1/12（12 期）" in old and "27001 起已记 1 期，不出中的次数" in old and "旧期备注" in old
    assert "9/9" not in new.replace("机器初稿 9/9", "") and "1/1" not in new and "  27001 1 期" in new
    ready = next(r for r in iteration_loop.counters_ready(rows) if r["counter"] == "shape.d0")
    assert (ready["hits"], ready["total"]) == (1, 12)
    assert next(r for r in iteration_loop.counters_progress(rows) if r["family"] == w.PREFIX)["unit"] == "期"
    title = "初稿 D0 中的次数，比按价该中的多吗"
    assert title not in hole_catch.page_html("26190", rows) and title in hole_catch.page_html(ISSUE, rows)
    head, text = w.page_column(ISSUE, rows).split("登记原文", 1)
    assert "<b>1</b> / 190 期" in head and "还差 189 期" in head and "记缺 0 期" in head and "中 1" not in head
    assert "「190 期」" in text and "原件读不到" not in text and "读不到" in w.page_column(ISSUE, None)
    retro = "\n".join(final_retro.steps(z, ISSUE))
    assert "**初稿 D0 对同注数按价票**" in retro and "| 初稿 D0 | 96 |" in retro and "9/9 | 中 |" in retro
    assert w.retro_lines("26190", _doc(), RESULTS, issue_doc={"sale_deadline": CLOSES}) == []


def test_shape_d0_comes_back_once_the_gate_is_full():
    rows = [it.record(str(27001 + i), c, hits=0, total=1, expected=.1) for i in range(190) for c in (w.MAIN, "shape.d0")]
    assert "累计 0/190" in it.render(rows, counter="shape.d0")
    assert "累计" not in it.render(rows[:-2], counter="shape.d0")


def test_exact_interval_against_hand_calculation():
    low, high = w.exact_interval([0.5, 0.5], 2)                      # 两期都中：下界处 q²=0.025
    assert low == pytest.approx(2 * 0.025 ** 0.5, abs=1e-6) and high == 2.0
    low, high = w.exact_interval([0.5, 0.5], 0)
    assert low == 0.0 and high == pytest.approx(2 * (1 - 0.025 ** 0.5), abs=1e-6)
    assert w._tails([0.2, 0.5], 1) == (pytest.approx(0.9), pytest.approx(0.6))


def _rows(hits: int, n=190, p=19.6 / 190, *, beta=None, own=0.0) -> list[dict]:
    """n 期：前 `hits` 期中；`own`＝按价票少中的比例（0＝按价票同期也中）。"""
    out = []
    for i in range(n):
        hit, issue = int(i < hits), str(27001 + i)
        other = int(i < hits * (1 - own))
        out += [it.record(issue, w.MAIN, hits=hit, total=1, expected=p, variance=p * (1 - p)),
                it.record(issue, "d0hit.d0_beta", hits=hit, total=1, expected=beta or p),
                it.record(issue, "d0hit.diff", hits=hit - other, total=1, expected=0.0, variance=0.1)]
    return out


@pytest.mark.parametrize(("hits", "verdict"), [(28, "看不出"), (29, "多"), (12, "看不出"), (11, "少"), (20, "看不出")])
def test_reading_uses_the_exact_tail(hits, verdict):
    """每期概率都一样时就是二项分布，用组合数独立核一遍；各期不同的分布见下一条。"""
    p = 19.6 / 190
    pmf = [comb(190, k) * p ** k * (1 - p) ** (190 - k) for k in range(191)]
    assert ("多" if sum(pmf[hits:]) < .025 else "少" if sum(pmf[:hits + 1]) < .025 else "看不出") == verdict
    got = w.reading(_rows(hits))
    assert got["crossed"] and got["verdict"] == verdict and got["metric_pp"] == pytest.approx((hits - 19.6) / 1.9, abs=.01)
    assert bool(got["qualifiers"]) == (verdict == "多") and (len(w.verdict_lines(got)) == (3 if verdict == "多" else 1))


def test_the_gate_table_of_the_registration_draft_is_reproduced():
    """登记稿：按 54 期的概率分布取 190 期，该中 19.6，28 次看不出、29 次才算多，11 次算少。"""
    text = (REG.parents[1] / "docs/superpowers/evidence/2026-12-30-d0-hits-prereg-draft.md").read_text("utf-8")
    q = [int(x) / 1000 for x in text.split("Q = np.array([", 1)[1].split("])", 1)[0].replace("\n", " ").split(",")]
    ps = [q[int((i + 0.5) / 190 * len(q))] for i in range(190)]
    assert len(q) == 54 and sum(ps) == pytest.approx(19.6, abs=.05)
    for hits, word in ((28, "看不出"), (29, "多"), (12, "看不出"), (11, "少")):
        low, high = w.exact_interval(ps, hits)
        assert ("多" if low >= sum(ps) else "少" if high < sum(ps) else "看不出") == word


def test_more_is_never_reported_without_its_two_limits():
    got = w.verdict_lines(w.reading(_rows(32, beta=.13)))
    assert "→ D0 中得比按价该中的多" in got[0]
    assert "不再是「多」，多出来的可能只是去水偏差" in got[1] and "看不出是 D0 独有" in got[2]
    got = w.verdict_lines(w.reading(_rows(32, own=1.0)))
    assert "仍是「多」" in got[1] and "整个在 0 以上" in got[2]
    bare = [r for r in _rows(32) if r["counter"] == w.MAIN]           # 并排账缺了：两句仍在，且都往保守写
    got = w.reading(bare)["qualifiers"]
    assert "可能只是去水偏差" in got[0] and "看不出是 D0 独有" in got[1]


def test_reading_stops_at_the_first_full_gate_and_skips_older_issues():
    old = it.record("26190", w.MAIN, hits=1, total=1, expected=.1)
    rows = [old, *_rows(30), it.record("27300", w.MAIN, hits=1, total=1, expected=.1)]
    got = w.reading(rows)
    assert (got["n"], got["hits"], got["issues"][0], got["issues"][-1]) == (190, 30, "27001", "27190")
    assert w.reading(rows, n_min=300)["verdict"] is None and w.verdict_lines(w.reading(rows, n_min=300)) == []
    assert w.progress([old, *_rows(3, 5)]) == {"n": 5, "gate": 190, "left": 185, "last": "27005", "gap": 0}


def test_registry_doc_matches_the_code():
    from nutmeg.decision import zucai_draft
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F34.json")
    assert doc["exp_id"] == w.EXP_ID and doc["window"]["n_min"] == doc["falsifier"]["n_min"] == w.READ_AT == 190
    assert doc["window"]["issue_from"] == str(w.FROM) == "27001" and doc["window"]["date_to"] == "2028-03-31"
    assert doc["window"]["date_from"] == doc["registered_at"] == "2026-12-30" and doc["falsifier"]["looks"] == 1
    for said in ("190 期", "遮住累计，逐期表照常给", "看 D0 自己，按价票并排"):
        assert f"「{said}」" in doc["authorization"]["choice"]
    assert "首次满 190 期" in doc["stop_rule"] and doc["falsifier"]["computed_by"] == "nutmeg.decision.d0_hits_watch.reading"
    assert "读出「多」时必须同时写两句" in doc["stop_rule"] and str(w.BETA) in doc["stop_rule"]
    assert set(doc["exits"].values()) == {"none"} and w.CAP_YUAN == zucai_draft.default_cap(w.FROM)
    assert lane(doc) == "display" and is_observation_only(doc)
    require_external_first(doc)


@pytest.mark.parametrize(("hits", "kernel"), [(30, "survived"), (10, "falsified"), (20, "inconclusive")])
def test_the_kernel_criterion_says_the_same_as_the_reading(hits, kernel):
    from nutmeg.ontology.rsi.models import Falsifier

    f = Falsifier.from_dict(json.loads((REG / "F34.json").read_text("utf-8"))["falsifier"])
    got = w.reading(_rows(hits))
    assert f.evaluate(n_cum=got["n"], ci_low=got["ci_low_pp"], ci_high=got["ci_high_pp"]).value == kernel


def test_grade_before_and_after_registration(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data, ledger = tmp_path / "data", tmp_path / "issue-tallies.jsonl"
    (data / "zucai").mkdir(parents=True)

    def put(rows):
        for r in rows:
            (data / "zucai" / f"{r['issue']}-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
        it.upsert(ledger, *rows)

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(data)])
        assert r.exit_code == 0, r.output
        return r.output

    def latest():
        with OntologyUnitOfWork(rsi_cli._kernel(data).engine) as uow:
            return uow.rsi.latest_grade("F34", mode="prospective", stratum="zucai")

    grade = ("grade", "--exp", "F34", "--registry-dir", str(REG), "--tallies", str(ledger))
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-01-05T12:00:00+08:00"))
    rows = _rows(32, beta=.13)
    put(copy.deepcopy(rows[:6]))
    assert "F34 写好、待登记：2/190 期" in run(*grade)
    assert "观察型" in run("register", str(REG / "F34.json"), "--by", "Jun")
    out = run(*grade)
    assert "满门槛前只看进度：主组 2/190 期（2 期）" in out and "2028-03-31 到期" in out and "实际中" not in out
    assert latest() is None
    status = next(x for x in run("status", "--exp", "F34").splitlines() if x.startswith("F34"))
    assert "/190" in status and "CI" not in status
    put(rows[6:])
    out = run(*grade)
    assert "实际中 32 次 → D0 中得比按价该中的多" in out and "可能只是去水偏差" in out and "看不出是 D0 独有" in out
    g = latest()
    assert g.n_cum == 190 and g.metric_value_pp == pytest.approx((32 - 19.6) / 1.9, abs=.01) and g.ci_low_pp > 0


def test_expiry_before_the_gate_gives_no_direction(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli

    data, ledger = tmp_path / "data", tmp_path / "t.jsonl"
    (data / "zucai").mkdir(parents=True)
    (data / "zucai" / "27001-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
    it.upsert(ledger, *_rows(1, 1))
    clock = {"now": "2027-01-05T12:00:00+08:00"}
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat(clock["now"]))
    run = CliRunner().invoke
    assert run(app, ["rsi", "register", str(REG / "F34.json"), "--by", "Jun", "--data-dir", str(data)]).exit_code == 0
    clock["now"] = "2028-04-01T12:00:00+08:00"
    out = run(app, ["rsi", "grade", "--exp", "F34", "--registry-dir", str(REG), "--tallies", str(ledger), "--data-dir", str(data)])
    assert out.exit_code == 0 and "到期没满 190 期（1 期），不判方向" in out.output and "→ D0" not in out.output
