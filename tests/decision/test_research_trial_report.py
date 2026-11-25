"""英文试跑对照报告（第 ② 块 4.4 / 5.1）：只读两边文件，不调模型，不写数据目录。"""
import hashlib
import json
from pathlib import Path

from nutmeg.decision.research_trial_report import HEADLINE, build_report, render_report
from nutmeg.decision.rubric_items import ITEMS

DAY = "2026-11-24"
ISSUE = "26169"


def _research(*, lang=None, verdict="home_clear", face="3", anchor="home", strength="weak",
              answers=None, quotes=(), coverage=None) -> dict:
    """最小研究件：只带对照报告要读的字段。`quotes`＝[(url, 原句)]，写进 events 的 source。"""
    doc = {
        "name": "甲-乙", "summary": "s", "confidence": 3, "anchor_side": anchor,
        "stance": {"face": face, "structure": "single"},
        "strength_balance": {
            "verdict": verdict,
            "underdog_path": {"side": "away", "exists": True, "strength": strength},
            "events": [{"event": f"e{i}", "side": "home", "source": f"{url} | {quote}"}
                       for i, (url, quote) in enumerate(quotes)],
        },
        "rubric": {"version": "r3", "items": {
            item_id: {"answer": answer} for item_id, answer in (answers or {}).items()}},
        "sources_consulted": [{"url": url} for url, _ in quotes],
    }
    if lang:
        doc["lang"] = lang
        doc["names_en"] = {"home": "A", "away": "B", "league": "L"}
    if coverage is not None:
        doc["coverage"] = coverage
    return doc


def _write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _snapshot(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


CONVERGED = {"facts_ok": True, "counter_searched": True, "sources_ok": True, "converged": True}
TWO_GAPS = {"facts_ok": True, "counter_searched": False, "sources_ok": False,
            "converged": False}


def _issue_world(tmp_path: Path) -> Path:
    """26169 三场：场 1 足彩独有（两边都收）；场 2 对到竞彩 周二006（两边都收）；
    场 3 足彩独有（中文收、英文被拒）。"""
    data = tmp_path / ".nutmeg-data"
    zdir, day_dir = data / "zucai", data / "jczq" / "daily" / DAY
    trials = data / "trials" / "research-en"
    _write(zdir / f"{ISSUE}-issue.json", {
        "issue_id": ISSUE, "sale_deadline": f"{DAY} 20:30",
        "matches": [{"match_no": n, "home_team": f"主{n}", "away_team": f"客{n}"}
                    for n in (1, 2, 3)]})
    _write(zdir / f"{ISSUE}-channel-map.json", {"m-6": 2})
    _write(day_dir / "jczq-legs-base.json",
           {"day": DAY, "legs": {"周二006": {"match_id": "m-6", "name": "主2-客2"}}})
    # 场 1：两边一致，只有一道 rubric 题不同、一道英文没答
    _write(zdir / f"{ISSUE}-research-m1.json", _research(
        answers={"F_absence_home": "yes", "S_anchor_side": "home", "F_venue": "none"},
        quotes=[("https://a.example/1", "Kean, also sidelined long term"),
                ("https://b.example/2", "基恩长期伤停，本场缺阵")],
        coverage=CONVERGED))
    _write(trials / ISSUE / f"{ISSUE}-research-m1.json", _research(
        lang="en",
        answers={"F_absence_home": "yes", "S_anchor_side": "none"},
        quotes=[("https://a.example/1", "Kean, also sidelined long term"),
                ("https://c.example/3", "Douvikas leads the line"),
                ("https://d.example/4", "ο τραυματίας Αριάγκα")],
        coverage=CONVERGED))
    # 场 2：天平、表态面、锚方、弱方路径强度都不同
    _write(day_dir / "research-周二006.json", _research(
        answers={"F_absence_home": "no"}, quotes=[("https://a.example/1", "Paz was rested")],
        coverage=CONVERGED))
    _write(trials / DAY / "research-周二006.json", _research(
        lang="en", verdict="home_edge", face="1", anchor="none", strength="real",
        answers={"F_absence_home": "no"}, quotes=[], coverage=TWO_GAPS))
    # 场 3：英文被拒
    _write(zdir / f"{ISSUE}-research-m3.json", _research(coverage=CONVERGED))
    _write(trials / ISSUE / f"{ISSUE}-research-m3.rejected.json",
           {"code": "足彩26169-03", "attempts_total": 2,
            "error": "English run answered in Chinese：summary 的字母里中日韩文字占 97%"})
    # 运行账：轮数与秒数
    _write(day_dir / f"research-run-{DAY}.json", {"day": DAY, "matches": [
        {"code": "足彩26169-01", "status": "done", "seconds": 200.0, "num_turns": 12,
         "attempts": 1},
        {"code": "周二006", "status": "rejected", "seconds": 50.0, "num_turns": 24,
         "attempts": 1},
        {"code": "周二006", "status": "done", "seconds": 300.0, "num_turns": 20, "attempts": 1},
        {"code": "足彩26169-03", "status": "done", "seconds": 100.0, "num_turns": 9,
         "attempts": 1}]})
    _write(trials / DAY / f"research-run-{DAY}.json", {"day": DAY, "matches": [
        {"code": "足彩26169-01", "status": "done", "seconds": 260.0, "num_turns": 14,
         "attempts": 2},
        {"code": "周二006", "status": "done", "seconds": 180.0, "num_turns": None,
         "attempts": 1},
        {"code": "足彩26169-03", "status": "rejected", "seconds": 90.0, "num_turns": 30,
         "attempts": 2}]})
    return data


def test_issue_report_counts_accepted_and_rejected_on_each_side(tmp_path):
    data = _issue_world(tmp_path)
    report = build_report(data, issue=ISSUE)
    assert report["note"] == HEADLINE and report["scope"] == {"issue": ISSUE}
    totals = report["totals"]
    assert totals["zh"] == {"accepted": 3, "rejected": 0, "missing": 0}
    assert totals["en"] == {"accepted": 2, "rejected": 1, "missing": 0}
    assert totals["both"] == 2
    assert [row["match"] for row in report["matches"]] == [
        f"{ISSUE}-01", f"{ISSUE}-02", f"{ISSUE}-03"]
    third = report["matches"][2]
    assert third["en"]["status"] == "rejected"
    assert "English run answered in Chinese" in third["en"]["error"]
    assert third["agreement"] is None            # 不是两边都有，不比


def test_issue_report_finds_the_overlap_match_in_the_jczq_day_dir(tmp_path):
    data = _issue_world(tmp_path)
    second = build_report(data, issue=ISSUE)["matches"][1]
    assert second["zh"]["path"].endswith(f"jczq/daily/{DAY}/research-周二006.json")
    assert second["en"]["path"].endswith(f"trials/research-en/{DAY}/research-周二006.json")
    assert second["zh"]["status"] == second["en"]["status"] == "accepted"


def test_report_counts_sources_quotes_and_the_language_of_quoted_sentences(tmp_path):
    data = _issue_world(tmp_path)
    first = build_report(data, issue=ISSUE)["matches"][0]
    assert first["zh"]["sources"] == {
        # 事实项 F_absence_home 答了 yes 却没带来源：算一条引用、不算带 URL
        "urls": 2, "sites": 2, "cited": 3, "with_url": 2, "with_quote": 2,
        "quote_scripts": {"latin": 1, "cjk": 1, "other": 0},
        "quotes_checked": None, "quotes_found": None}
    assert first["en"]["sources"]["urls"] == 3 and first["en"]["sources"]["with_quote"] == 3
    assert first["en"]["sources"]["quote_scripts"] == {"latin": 2, "cjk": 0, "other": 1}
    totals = build_report(data, issue=ISSUE)["totals"]["sources"]
    # 合计只数两边都有的场（场 1、场 2）
    assert totals["zh"]["with_quote"] == 3 and totals["en"]["with_quote"] == 3
    assert totals["zh"]["quote_scripts"] == {"latin": 2, "cjk": 1, "other": 0}
    assert totals["en"]["quote_scripts"] == {"latin": 2, "cjk": 0, "other": 1}


def test_report_reads_quote_checks_and_coverage_gaps_when_the_file_records_them(tmp_path):
    data = _issue_world(tmp_path)
    path = data / "zucai" / f"{ISSUE}-research-m1.json"
    doc = json.loads(path.read_text("utf-8"))
    doc["evidence_sources"] = {
        "urls": ["https://a.example/1", "https://b.example/2"], "sites": ["a.example"],
        "items_active": 0, "items_with_url": 0, "events": 2, "events_with_url": 2,
        "quotes": {"checked": 2, "found": 1, "missing": 1}}
    _write(path, doc)
    report = build_report(data, issue=ISSUE)
    first, second = report["matches"][0], report["matches"][1]
    assert first["zh"]["sources"]["quotes_checked"] == 2
    assert first["zh"]["sources"]["quotes_found"] == 1
    assert first["zh"]["sources"]["sites"] == 1              # 原件带来源账就用原件的
    assert first["zh"]["coverage_gaps"] == 0 and first["en"]["coverage_gaps"] == 0
    assert second["zh"]["coverage_gaps"] == 0 and second["en"]["coverage_gaps"] == 2
    assert report["totals"]["coverage_gaps"] == {"zh": 0, "en": 2}
    # 没记 coverage 的文件：缺项数是 None，不当成 0
    doc.pop("coverage")
    _write(path, doc)
    assert build_report(data, issue=ISSUE)["matches"][0]["zh"]["coverage_gaps"] is None


def test_report_reads_turns_and_seconds_from_each_sides_run_ledger(tmp_path):
    data = _issue_world(tmp_path)
    report = build_report(data, issue=ISSUE)
    first, second, third = report["matches"]
    assert (first["zh"]["num_turns"], first["zh"]["seconds"], first["zh"]["attempts"]) \
        == (12, 200.0, 1)
    assert (first["en"]["num_turns"], first["en"]["seconds"], first["en"]["attempts"]) \
        == (14, 260.0, 2)
    # 同一场有多行时取落盘的那一行（done）；账上没记轮数就是 None
    assert (second["zh"]["num_turns"], second["zh"]["seconds"]) == (20, 300.0)
    assert (second["en"]["num_turns"], second["en"]["seconds"]) == (None, 180.0)
    assert third["en"]["num_turns"] == 30                    # 被拒的那一轮也报
    medians = report["totals"]["medians"]                    # 只数两边都有的场
    assert medians["seconds"] == {"zh": 250.0, "en": 220.0}
    assert medians["num_turns"] == {"zh": 16.0, "en": 14.0}


def test_report_counts_agreement_per_field_and_per_rubric_item(tmp_path):
    data = _issue_world(tmp_path)
    report = build_report(data, issue=ISSUE)
    first, second = report["matches"][0]["agreement"], report["matches"][1]["agreement"]
    core = ("strength_balance.verdict", "stance.face", "anchor_side",
            "strength_balance.underdog_path.strength")
    assert [first[f] for f in core] == ["same"] * 4
    assert [second[f] for f in core] == ["different"] * 4
    assert first["rubric.F_absence_home"] == "same"
    assert first["rubric.S_anchor_side"] == "different"
    assert first["rubric.F_venue"] == "missing"              # 英文那份没答这一题
    assert first["rubric.M_market_read"] == "missing"        # 两边都没答
    agreement = report["totals"]["agreement"]
    assert set(agreement) == set(core) | {f"rubric.{item_id}" for item_id in ITEMS}
    for field in core:
        assert agreement[field] == {"same": 1, "different": 1, "missing": 0}, field
    assert agreement["rubric.F_absence_home"] == {"same": 2, "different": 0, "missing": 0}
    assert agreement["rubric.S_anchor_side"] == {"same": 0, "different": 1, "missing": 1}
    assert agreement["rubric.F_venue"] == {"same": 0, "different": 0, "missing": 2}


def test_day_report_pairs_the_jczq_board_files_with_the_trial_dir(tmp_path):
    data = _issue_world(tmp_path)
    trials = data / "trials" / "research-en" / DAY
    _write(trials / "research-周二007.json", _research(lang="en"))      # 只有英文
    _write(data / "jczq" / "daily" / DAY / "research-周二008.rejected.json", {"error": "缺字段"})
    report = build_report(data, day=DAY)
    assert report["scope"] == {"day": DAY}
    rows = {row["match"]: row for row in report["matches"]}
    assert sorted(rows) == ["周二006", "周二007", "周二008"]             # 运行账不算研究件
    assert rows["周二007"]["zh"]["status"] == "missing"
    assert rows["周二008"]["zh"]["status"] == "rejected"
    assert rows["周二008"]["en"]["status"] == "missing"
    assert report["totals"]["zh"] == {"accepted": 1, "rejected": 1, "missing": 1}
    assert report["totals"]["en"] == {"accepted": 2, "rejected": 0, "missing": 1}
    assert report["totals"]["both"] == 1


def test_rendered_report_opens_with_the_caveat_and_stays_compact(tmp_path):
    data = _issue_world(tmp_path)
    text = render_report(build_report(data, issue=ISSUE))
    lines = text.splitlines()
    assert lines[0] == HEADLINE
    assert "14 场" in HEADLINE and "只验流水线" in HEADLINE
    assert "中文（现役）收 3 拒 0 缺 0" in text and "英文（试跑）收 2 拒 1 缺 0" in text
    assert "两边都有 2 场" in text
    for needed in (f"{ISSUE}-01", f"{ISSUE}-02", f"{ISSUE}-03", "strength_balance.verdict",
                   "stance.face", "anchor_side", "rubric.F_absence_home", "同 1 异 1 缺 0"):
        assert needed in text, needed
    assert "English run answered in Chinese" in text         # 拒收原因看得见
    assert len(lines) < 45


def test_building_the_report_never_writes_under_the_data_dir(tmp_path):
    data = _issue_world(tmp_path)
    before = _snapshot(data)
    render_report(build_report(data, issue=ISSUE))
    render_report(build_report(data, day=DAY))
    assert _snapshot(data) == before


def test_report_on_an_issue_with_no_files_at_all_is_empty_not_an_error(tmp_path):
    data = tmp_path / ".nutmeg-data"
    report = build_report(data, issue="26999")
    assert report["matches"] == [] and report["totals"]["both"] == 0
    assert render_report(report).splitlines()[0] == HEADLINE
