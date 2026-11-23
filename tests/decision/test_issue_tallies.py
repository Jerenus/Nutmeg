"""期计数账的结构化存放（P-090f8ff0，Jun 2026-11-23 签 b）：每期每个计数项一条记录，
累计由命令算。"""
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import issue_tallies as it
from nutmeg.interfaces.cli import app

runner = CliRunner()


def test_upsert_keeps_one_record_per_issue_and_counter_and_summary_adds_up(tmp_path):
    ledger = tmp_path / "issue-tallies.jsonl"
    it.upsert(ledger, it.record("≤26161", "d1_flag_direction", hits=25, total=42, note="迁移"))
    it.upsert(ledger, it.record("26167", "d1_flag_direction", hits=2, total=5, note="草稿"))
    it.upsert(ledger, it.record("26167", "d1_flag_direction", hits=3, total=5, note="正差五格"))
    it.upsert(ledger, it.record("26166", "d1_flag_direction", note="三格，方向没记"))

    rows = it.load(ledger)
    assert [(r["issue"], r["hits"]) for r in rows] == [
        ("≤26161", 25), ("26166", None), ("26167", 3)]
    s = it.summary(rows)["d1_flag_direction"]
    # 计入累计的期数不含迁移基线，也不含只有文字的那一期
    assert (s["hits"], s["total"], s["issues"], s["text_only"]) == (28, 47, 1, 1)


def test_a_counter_outside_the_closed_vocabulary_is_rejected():
    with pytest.raises(ValueError, match="没有这个计数项"):
        it.record("26168", "brand_new_count", hits=1, total=1)
    with pytest.raises(ValueError, match="成对"):
        it.record("26168", "d1_flag_direction", hits=1)


def _issue(zdir: Path, issue: str, results: str) -> None:
    zdir.mkdir(parents=True, exist_ok=True)
    (zdir / "official-results.json").write_text(json.dumps({issue: results}), encoding="utf-8")
    fair = {"home": 0.60, "draw": 0.25, "away": 0.15}
    (zdir / f"{issue}-legs-base.json").write_text(json.dumps(
        {"legs": {str(n): {"fair": fair} for n in range(1, 15)}}), encoding="utf-8")
    nine = {str(n): "3" for n in range(1, 10)}
    (zdir / f"{issue}-draft.json").write_text(json.dumps({"candidates": [
        {"label": "初稿", "channel": "renjiu", "faces": nine},
        {"label": "参考·丢光C档形", "channel": "renjiu", "faces": {**nine, "9": "0"}},
        {"label": "初稿", "channel": "shengfucai", "faces": {str(n): "3" for n in range(1, 15)}},
    ]}), encoding="utf-8")
    rows = [{"no": str(n), "tier": "D", "k": None} for n in range(1, 15)]
    rows[0] = {"no": "1", "tier": "B", "k": 1}          # 开主胜＝热门开
    rows[1] = {"no": "2", "tier": "b", "k": 1}          # 开平＝热门没开
    rows[2] = {"no": "3", "tier": "b", "k": 4}          # 作废，不计
    rows[3] = {"no": "4", "tier": "A", "k": 5}          # A 档不在这本账里
    (zdir / f"{issue}-packet.json").write_text(json.dumps(
        {"main_shape": {"label": "W2", "faces": {**nine, "2": "30"}}, "rows": rows}),
        encoding="utf-8")


def test_mechanical_counters_come_from_the_packet_the_draft_and_the_official_draw(tmp_path):
    _issue(tmp_path, "26999", "3 1 * 3 3 3 3 3 3 0 0 0 0 0")

    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26999")}

    assert (got["shape.d0"]["hits"], got["shape.d0"]["total"]) == (0, 1)      # 死 2·3 开平
    assert "8/9" in got["shape.d0"]["note"] and "2·3" in got["shape.d0"]["note"]
    assert got["shape.main"]["hits"] == 0 and got["shape.drop_c"]["hits"] == 0
    assert "shape.white_line" not in got                                       # 这期没有白防线形
    assert (got["licence.k1"]["hits"], got["licence.k1"]["total"]) == (1, 2)
    assert "licence.k4" not in got and "licence.k5" not in got


def test_mechanical_counters_are_empty_until_the_official_draw_exists(tmp_path):
    _issue(tmp_path, "26999", "3 1 * 3 3 3 3 3 3 0 0 0 0 0")
    (tmp_path / "official-results.json").write_text("{}", encoding="utf-8")
    assert it.mechanical(tmp_path, "26999") == []


def test_cli_adds_a_count_and_shows_the_running_total(tmp_path):
    ledger = tmp_path / "t.jsonl"
    it.upsert(ledger, it.record("≤26161", "c_excluded_open", hits=21, total=51, note="迁移"))
    r = runner.invoke(app, ["retro", "tally", "add", "--issue", "26167", "--counter",
                            "c_excluded_open", "--hits", "2", "--total", "5", "--note",
                            "3 排客开客、12 排平开平", "--ledger", str(ledger)])
    assert r.exit_code == 0, r.output
    r = runner.invoke(app, ["retro", "tally", "show", "--counter", "c_excluded_open",
                            "--ledger", str(ledger)])
    assert r.exit_code == 0, r.output
    assert "23/56" in r.output and "26167" in r.output
