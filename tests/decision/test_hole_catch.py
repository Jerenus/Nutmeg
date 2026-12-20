# ruff: noqa: E501
"""两条前瞻实验（Jun 2026-12-19「两条都登记」）：口径冻结、26188 起机器记数、门槛前只显示进度、
分析包页面并排展示且不写开出数与内部代号。"""
import json
import re

import pytest

from nutmeg.decision import hole_catch as hc
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import iteration_loop as il
from nutmeg.decision import packet_page as pp

HOME = {"3": 60.0, "1": 25.0, "0": 15.0}          # 主热门
AWAY = {"3": 20.0, "1": 30.0, "0": 50.0}          # 客热门
FLAT = {"3": 30.0, "1": 40.0, "0": 30.0}          # 平局最大：没有热门


def test_the_frozen_readings_match_the_backtest_wording():
    assert hc.hole_in_fav({"hole": "锚方·进攻·价内"}, "3") == "在热门"
    assert hc.hole_in_fav({"hole": "两边·防守"}, "0") == "在热门"
    assert hc.hole_in_fav({"hole": "弱方·体能"}, "3") == "不在热门"
    assert hc.hole_in_fav({"hole": "无"}, "3") == "不在热门"
    assert hc.hole_in_fav({"hole": "主队·伤停"}, "0") == "不在热门"
    assert hc.hole_in_fav({"hole": "客队·伤停"}, "0") == "在热门"
    assert hc.hole_in_fav({"hole": "看不出"}, "3") == "缺"
    assert hc.hole_in_fav({}, "3") == "缺"
    assert hc.flip_label({"flip": "乙·弱·价内 → 1"}) == "弱"
    assert hc.flip_label({"flip": "乙·强/真实·价外 → 0"}) == "真实/强"
    assert hc.flip_label({"flip": "乙·中 → 0"}) is None
    assert hc.flip_label({"flip": "乙 → 0"}) is None
    assert hc.catch_group("不在热门", None) == "不能"
    assert hc.catch_group("在热门", "弱") == "不能"
    assert hc.catch_group("在热门", "真实/强") == "能"
    assert hc.catch_group("缺", "真实/强") == "能"
    assert hc.catch_group("缺", None) is None
    p = {"3": 0.6, "1": 0.25, "0": 0.15}
    assert hc.fav_expect(p, "3") == 0.6
    assert hc.draw_share_expect(p, "3") == pytest.approx(0.25 / 0.40)
    # 价：旁车 market 优先，再退 legs-base fair；平局最大没有热门
    assert hc.market({"market": HOME}, {"fair": {"home": 0.1, "draw": 0.1, "away": 0.8}})[0] == "3"
    assert hc.market({}, {"fair": {"home": 0.2, "draw": 0.2, "away": 0.6}})[0] == "0"
    assert hc.market({"market": FLAT}, None) is None and hc.market({}, None) is None


def test_the_backtest_script_imports_the_same_code():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "experiments" / "final_review_backtest.py"
    spec = importlib.util.spec_from_file_location("frb", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.hole_in_fav is hc.hole_in_fav and mod.flip_label is hc.flip_label
    assert mod.market is hc.market and mod.draw_share_expect is hc.draw_share_expect


def _rows():
    rows = [{"no": str(n), "market": HOME, "hole": "锚方·进攻"} for n in range(1, 15)]
    rows[0] = {"no": "1", "market": HOME, "hole": "弱方·体能"}                     # 甲不在，开主
    rows[1] = {"no": "2", "market": AWAY, "hole": "无", "flip": "甲·真实 → 3"}       # 甲不在，开平：乙不能
    rows[2] = {"no": "3", "market": HOME, "hole": "锚方", "flip": "乙·弱 → 1"}       # 甲在，开负：乙不能（标签弱）
    rows[3] = {"no": "4", "market": HOME, "hole": "看不出"}                         # 洞缺，开平：乙也缺
    rows[4] = {"no": "5", "market": FLAT, "hole": "弱方"}                           # 没有热门：缺
    rows[5] = {"no": "6", "market": HOME, "hole": "弱方"}                           # 作废
    return rows


RESULTS = "3 1 0 1 1 * 3 3 3 3 3 3 1 3".split()


BUILT, CLOSES = "2026-12-20T10:00:00+08:00", "2026-12-20T22:00:00+08:00"


def test_tallies_start_at_26188_and_write_gaps_instead_of_defaults():
    packet = {"rows": _rows(), "built_at": BUILT}
    assert hc.tallies("26187", packet, {}, RESULTS, source="x", sale_deadline=CLOSES) == []
    assert hc.tallies("26188", packet, {}, RESULTS[:13], source="x", sale_deadline=CLOSES) == []
    got = {r["counter"]: r for r in hc.tallies("26188", packet, {}, RESULTS, source="x", sale_deadline=CLOSES)}
    assert {k: (r["hits"], r["total"]) for k, r in got.items()} == {
        "hole_fav.out": (1, 2), "hole_fav.in": (7, 9), "hole_fav.gap": (2, 13),
        "catch_draw.no": (1, 2), "catch_draw.yes": (1, 1), "catch_draw.gap": (1, 4)}
    assert got["hole_fav.out"]["expected"] == pytest.approx(0.6 + 0.5)
    assert got["catch_draw.no"]["expected"] == pytest.approx(0.30 / 0.50 + 0.25 / 0.40)
    assert got["hole_fav.out"]["note"].startswith("1 热3 开3✓、2 热0 开1✗；市场预期 1.10")
    assert got["hole_fav.gap"]["note"] == "缺：4（洞位缺）、5（没价或平局最大）"
    assert got["catch_draw.gap"]["note"] == "缺：4（洞位与翻车面标签都缺）"
    assert "expected" not in got["hole_fav.gap"]
    # 内核结账算区间用：主组与对照组带 Σp(1−p)
    assert got["hole_fav.out"]["variance"] == pytest.approx(0.6 * 0.4 + 0.5 * 0.5)
    q = (0.30 / 0.50, 0.25 / 0.40)
    assert got["catch_draw.no"]["variance"] == pytest.approx(sum(x * (1 - x) for x in q))
    assert "variance" not in got["catch_draw.gap"]
    # 回测重算用 start=None：不看期号
    assert hc.tallies("26170", packet, {}, RESULTS, source="x", start=None)


def _issue(z, issue, rows=None, results=RESULTS, built=BUILT, closes=CLOSES):
    z.mkdir(parents=True, exist_ok=True)
    (z / f"{issue}-packet.json").write_text(json.dumps({"rows": rows or _rows(), "built_at": built},
                                                       ensure_ascii=False), "utf-8")
    (z / f"{issue}-issue.json").write_text(json.dumps({"sale_deadline": closes}), "utf-8")
    path = z / "official-results.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps({**old, issue: " ".join(results)}), "utf-8")


def test_the_retro_tally_records_them_mechanically_and_hides_hits_before_the_gate(tmp_path):
    z = tmp_path / "zucai"
    _issue(z, "26187")
    _issue(z, "26188")
    assert not [r for r in it.mechanical(z, "26187") if r["counter"].startswith(("hole_fav.", "catch_draw."))]
    recs = [r for r in it.mechanical(z, "26188") if r["counter"].startswith(("hole_fav.", "catch_draw."))]
    assert len(recs) == 6 and all(r["source"].startswith(it.AUTO_SOURCE) for r in recs)
    ledger = tmp_path / "issue-tallies.jsonl"
    it.replace_mechanical(ledger, "26188", it.mechanical(z, "26188"))
    rows = it.load(ledger)
    text = it.render(rows)
    assert "hole_fav.out｜" in text and "进度 2/240 场洞不在热门" in text
    assert "catch_draw.yes｜" in text and "进度 2/260 场抓不住组热门没赢" in text
    assert "热3 开3✓" not in it.render(rows, counter="hole_fav.out")
    assert not [c for c in il.counters_ready(rows) if c["counter"].startswith(("hole_fav.", "catch_draw."))]
    prog = {c["family"]: (c["got"], c["gate_n"], c["unit"]) for c in il.counters_progress(rows)}
    assert prog["hole_fav."] == (2, 240, "场洞不在热门") and prog["catch_draw."] == (2, 260, "场抓不住组热门没赢")
    assert it.read_at_n("catch_draw.gap") == 260


def test_the_reading_opens_at_the_gate():
    rows = [it.record(str(26188 + k), "hole_fav.out", hits=4, total=6, expected=3.0, note="", source="auto：x")
            for k in range(40)]
    rows += [it.record(str(26188 + k), "hole_fav.in", hits=5, total=8, expected=5.0, note="", source="auto：x")
             for k in range(40)]
    text = it.render(rows)
    assert "hole_fav.out｜" in text and "累计 160/240（40 期）" in text
    ready = {c["counter"] for c in il.counters_ready(rows)}
    assert {"hole_fav.out", "hole_fav.in"} <= ready


def _ledger_rows():
    rec = it.record
    return [rec("26188", "hole_fav.out", hits=3, total=5, expected=2.5, note="1 热3 开3✓", source="auto：x"),
            rec("26188", "hole_fav.in", hits=6, total=8, expected=5.0, note="", source="auto：x"),
            rec("26188", "hole_fav.gap", hits=1, total=14, note="缺：4", source="auto：x"),
            rec("26188", "catch_draw.no", hits=2, total=3, expected=1.5, note="", source="auto：x"),
            rec("26188", "catch_draw.yes", hits=1, total=2, expected=1.0, note="", source="auto：x"),
            rec("26188", "catch_draw.gap", hits=0, total=5, note="", source="auto：x"),
            rec("26189", "hole_fav.out", hits=4, total=4, expected=2.0, note="", source="auto：x"),
            rec("26187", "hole_fav.out", hits=9, total=9, expected=2.0, note="", source="auto：x")]


def test_the_page_section_shows_progress_side_by_side_without_hits_or_codes():
    assert hc.page_html("26187", _ledger_rows()) == ""
    html = hc.page_html("26188", _ledger_rows())
    assert "前瞻实验（实验，未进规则）" in html and html.count('class="lab-col"') == 3     # 第三栏 F25（2026-12-20）
    assert "<b>5</b> / 240 场洞不在热门｜还差 235 场" in html            # 26189 与 26187 都不算
    assert "<b>3</b> / 260 场抓不住组热门没赢｜还差 257 场" in html
    assert "已记 1 期，记到第 26188 期；对照组 8 场；缺数据 1 场" in html
    later = hc.page_html("26189", _ledger_rows())
    assert "<b>9</b> / 240" in later and "记到第 26189 期" in later
    text = re.sub(r"<style>.*?</style>|<[^>]+>", " ", html, flags=re.S)
    assert not re.search(r"[A-Za-z_]{4,}", text.replace("Fisher", "")), re.findall(r"[A-Za-z_]{4,}", text)
    assert "热3" not in html and "开出 3" not in html
    assert "计数账读不到" in hc.page_html("26188", None)
    assert "已满门槛，等复盘读数" in hc.page_html(
        "26300", [it.record(str(26188 + k), "hole_fav.out", hits=1, total=10, note="", source="auto：x")
                  for k in range(30)])


def test_the_packet_page_puts_the_section_in_the_base_layer(tmp_path, monkeypatch):
    from tests.decision.test_packet_page import ISSUE, _slim

    assert int(ISSUE) >= hc.FROM
    view = pp.load(_slim(tmp_path), ISSUE)
    view["tallies"] = _ledger_rows()
    page = pp.render(view)
    assert '<section id="lab">' in page and '<a href="#lab">实验</a>' in page
    assert page.index('id="base"') < page.index('<section id="lab">')     # 底稿以下，不在首页决策层
    view["tallies"] = None
    assert "计数账读不到" in pp.render(view)


# —— RSI 内核正式登记 F23 / F24（Jun 2026-12-19「现在就走正式登记」） ——————————————————

ROOT = __import__("pathlib").Path(__file__).resolve().parents[2]
REG = ROOT / "experiments" / "registry"


def test_a_packet_built_after_the_sale_deadline_counts_nothing_for_that_issue():
    late = {"rows": _rows(), "built_at": "2026-12-21T09:00:00+08:00"}
    got = hc.tallies("26188", late, {}, RESULTS, source="x", sale_deadline=CLOSES)
    assert [r["counter"] for r in got] == list(hc.COUNTERS)
    assert all(r["hits"] is None and r["total"] is None and "停售后落盘" in r["note"] for r in got)
    unreadable = hc.tallies("26188", {"rows": _rows()}, {}, RESULTS, source="x", sale_deadline=CLOSES)
    assert all(r["total"] is None and "读不出" in r["note"] for r in unreadable)
    # 回测重算（start=None）不看落盘时刻
    assert hc.tallies("26188", late, {}, RESULTS, source="x", start=None)[0]["total"] == 2
    # 经过 record 进账：只有文字的行不进进度
    rows = [it.record("26188", **r) for r in got]
    assert hc.progress(rows)["hole_fav"]["n"] == 0


def _main(issue, n, hits, exp_, var, counter="hole_fav.out"):
    return it.record(str(issue), counter, hits=hits, total=n, expected=exp_, variance=var, note="", source="auto：x")


def test_reading_truncates_at_the_issue_that_first_crosses_the_gate():
    rows = [_main(26190, 100, 70, 60.0, 24.0), _main(26188, 100, 66, 60.0, 24.0),
            _main(26189, 100, 50, 60.0, 24.0), _main(26187, 50, 50, 10.0, 8.0),       # 起算前不计
            it.record("26188", "hole_fav.in", hits=40, total=80, expected=44.0, variance=19.0, note="", source="auto：x"),
            it.record("26190", "hole_fav.in", hits=1, total=1, expected=0.5, variance=0.25, note="", source="auto：x"),
            it.record("26191", "hole_fav.out", hits=None, total=None, note="包在停售后落盘", source="auto：x")]
    r = hc.reading(rows, "hole_fav", n_min=240)
    assert r["issues"] == ["26188", "26189", "26190"] and r["crossed"] and r["n"] == 300
    assert r["metric_pp"] == pytest.approx((186 - 180) / 300 * 100)
    half = 1.959964 * (72.0 ** 0.5) / 300 * 100
    assert (r["ci_low_pp"], r["ci_high_pp"]) == (pytest.approx(2 - half), pytest.approx(2 + half))
    assert r["control"]["n"] == 81 and r["control"]["metric_pp"] == pytest.approx((41 - 44.5) / 81 * 100)
    # 门槛 200：第二期就满，第三期不进这次读数（之后什么时候结账都是同一批期）
    assert hc.reading(rows, "hole_fav", n_min=200)["issues"] == ["26188", "26189"]
    assert hc.reading(rows, "hole_fav", n_min=240, keep=lambda i: i != "26189")["issues"] == ["26188", "26190"]
    assert not hc.reading(rows[:1], "hole_fav", n_min=240)["crossed"]
    with pytest.raises(ValueError, match="缺 variance"):
        hc.reading([it.record("26188", "hole_fav.out", hits=3, total=5, expected=2.5, note="", source="auto：x")],
                   "hole_fav", n_min=240)


def _doc(exp):
    return json.loads((REG / f"{exp}.json").read_text("utf-8"))


@pytest.mark.parametrize("key", ["hole_fav", "catch_draw"])
def test_the_registry_docs_carry_the_frozen_registration_text(key):
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    exp = hc.EXP_ID[key]
    doc = load_registry_doc(REG / f"{exp}.json")
    r = hc.REGISTRATION[key]
    for field in ("name", "hypothesis", "groups", "primary", "baseline", "verdict", "forbidden",
                  "background", "read_at_how"):
        assert r[field] in json.dumps(doc, ensure_ascii=False), field
    assert r["read_at"].format(n=hc.READ_AT[key]) in doc["stop_rule"]
    assert doc["authorization"]["choice"] == r["authorization"]
    assert doc["window"]["n_min"] == doc["falsifier"]["n_min"] == hc.READ_AT[key]
    assert doc["window"]["issue_from"] == str(hc.FROM) and doc["registered_at"] == "2026-12-19"
    assert doc["falsifier"]["looks"] == 1 and doc["falsifier"]["computed_by"] == "nutmeg.decision.hole_catch.reading"
    # 过门：判断类、2026-11-13 之后登记，但出口全 none（展示道）且要研究才能算 → 不要外部样本
    assert doc["layer"] == "judgment" and doc["min_tier"] == "deep_research" and "external_prescreen" not in doc
    assert lane(doc) == "display" and is_observation_only(doc)
    require_external_first(doc)
    with pytest.raises(ValueError, match="先过外部样本"):        # 只用价格就能算的就过不了
        require_external_first({**doc, "min_tier": "price_only"})


def test_the_kernel_verdict_reads_the_ci_edges_as_registered():
    from nutmeg.ontology.rsi.models import Falsifier, Verdict

    f = Falsifier.from_dict(_doc("F23")["falsifier"])
    assert f.evaluate(n_cum=239, ci_low=1.0, ci_high=9.0) is None
    assert f.evaluate(n_cum=240, ci_low=0.0, ci_high=9.0) is Verdict.SURVIVED          # 下界 ≥ 0 → 偏差还在
    assert f.evaluate(n_cum=240, ci_low=-9.0, ci_high=-0.1) is Verdict.FALSIFIED       # 上界 < 0 → 方向反了
    assert f.evaluate(n_cum=240, ci_low=-1.0, ci_high=5.0) is Verdict.INCONCLUSIVE


def test_the_grade_adapters_call_the_frozen_reading_and_respect_the_window():
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS

    rows = [_main(26188, 130, 90, 80.0, 30.0), _main(26189, 130, 80, 80.0, 30.0),
            _main(26188, 3, 2, 1.5, 0.7, counter="catch_draw.no")]
    win = _doc("F23")["window"]
    deadlines = {"26188": "2026-12-20T22:00:00+08:00", "26189": "2027-06-20T22:00:00+08:00"}
    g = PROSPECTIVE_ADAPTERS["F23"](rows, window=win, deadlines=deadlines)
    r = hc.reading(rows, "hole_fav", n_min=240, keep=lambda i: i == "26188")
    assert g.n_cum == 130 and g.selected_keys == ("26188",)                    # 26189 停售在到期日之后
    assert (g.metric_value_pp, g.ci_low_pp, g.ci_high_pp) == (r["metric_pp"], r["ci_low_pp"], r["ci_high_pp"])
    assert g.computed_by == "nutmeg.decision.hole_catch.reading" and g.stratum == "zucai"
    assert PROSPECTIVE_ADAPTERS["F24"](rows, window=_doc("F24")["window"], deadlines=deadlines).n_cum == 3
    with pytest.raises(ValueError, match="读不到停售时刻"):
        PROSPECTIVE_ADAPTERS["F23"](rows, window=win, deadlines={})


def test_register_then_grade_stays_blind_until_the_gate(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data_dir = tmp_path / "data"
    z = data_dir / "zucai"
    z.mkdir(parents=True)
    for k in range(3):
        (z / f"{26188 + k}-issue.json").write_text(json.dumps({"sale_deadline": f"2026-12-{20 + k}T22:00:00+08:00"}), "utf-8")
    ledger = tmp_path / "issue-tallies.jsonl"
    it.upsert(ledger, _main(26188, 100, 70, 60.0, 24.0), _main(26189, 100, 50, 60.0, 24.0))
    runner = CliRunner()
    for exp in ("F23", "F24"):
        r = runner.invoke(app, ["rsi", "register", str(REG / f"{exp}.json"), "--by", "Jun", "--dry-run",
                                "--data-dir", str(data_dir)])
        assert r.exit_code == 0 and "[dry-run] 未登记" in r.output, r.output
        r = runner.invoke(app, ["rsi", "register", str(REG / f"{exp}.json"), "--by", "Jun",
                                "--data-dir", str(data_dir)])
        assert r.exit_code == 0 and f"已登记 {exp}" in r.output and "观察型" in r.output, r.output
    grade = ["rsi", "grade", "--exp", "F23", "--data-dir", str(data_dir), "--registry-dir", str(REG),
             "--tallies", str(ledger)]
    monkeypatch.setattr(rsi_cli, "_now", lambda: __import__("datetime").datetime.fromisoformat("2027-01-10T12:00:00+08:00"))
    r = runner.invoke(app, grade)
    assert r.exit_code == 0 and "满门槛前只看进度：主组 200/240 场（2 期）" in r.output, r.output
    assert "残差" not in r.output and "70" not in r.output
    with OntologyUnitOfWork(rsi_cli._kernel(data_dir).engine) as uow:
        assert uow.rsi.latest_grade("F23", mode="prospective", stratum="zucai") is None
    r = runner.invoke(app, ["rsi", "verdict", "--exp", "F23", "--data-dir", str(data_dir)])
    assert r.exit_code != 0 and "没有 prospective 档" in r.output
    # 第三期过门：写 grade，读数到这一期为止
    it.upsert(ledger, _main(26190, 50, 30, 30.0, 12.0))
    r = runner.invoke(app, grade)
    assert r.exit_code == 0 and "F23 [prospective] n=250" in r.output, r.output
    with OntologyUnitOfWork(rsi_cli._kernel(data_dir).engine) as uow:
        g = uow.rsi.latest_grade("F23", mode="prospective", stratum="zucai")
    want = hc.reading(it.load(ledger), "hole_fav", n_min=240)
    assert g.n_cum == want["n"] == 250 and g.metric_value_pp == pytest.approx(want["metric_pp"])
    # 期计数账与内核登记原件对不上冻结指纹 → 拒绝结账
    bad = tmp_path / "reg"
    bad.mkdir()
    (bad / "F24.json").write_text(json.dumps({**_doc("F24"), "window": {**_doc("F24")["window"], "n_min": 100}}), "utf-8")
    r = runner.invoke(app, ["rsi", "grade", "--exp", "F24", "--data-dir", str(data_dir), "--registry-dir", str(bad),
                            "--tallies", str(ledger)])
    assert r.exit_code != 0 and "冻结指纹不符" in r.output
