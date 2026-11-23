"""`zucai-premise-corrections` 要跳过拒收件（`<期>-research-m12.rejected.json`）。

2026-10-12 出生事故：26139 场 12 两次拒收后留下 `26139-research-m12.rejected.json`，
glob `*-research-m*.json` 把它也捞进来，`int("12.rejected")` 直接炸，整条命令不可用。
"""
from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from nutmeg.interfaces.cli import app

runner = CliRunner()


def test_rejected_research_files_are_skipped(tmp_path: Path):
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "26139-research-m9.json").write_text(json.dumps({
        "name": "m9",
        "premise_corrections": [{
            "subject": "swe-elfsborg", "subject_type": "team", "field": "coach_2026_02_19",
            "given": "", "correct": "Björn Hamberg", "evidence": "elfsborg.se 2026-02-19",
            "as_of": "2026-10-12",
        }],
    }, ensure_ascii=False), encoding="utf-8")
    (zdir / "26139-research-m12.rejected.json").write_text(json.dumps({
        "code": "足彩26139-12", "attempts": 2, "error": "stance: market_read 不合法",
    }), encoding="utf-8")

    out = runner.invoke(app, ["zucai-premise-corrections", "--issue", "26139",
                              "--research-dir", str(zdir)])

    assert out.exit_code == 0, out.output
    assert "前提纠正 1 条" in out.output and "场9" in out.output


def test_corrections_in_research_filed_under_the_jczq_board_are_collected(tmp_path: Path):
    """2026-11-23：与竞彩板重叠的场，研究落在 `jczq/daily/<日>/research-<编号>.json`，
    回写命令只扫 `<期>-research-m*.json`，这些纠正静默丢失（26154、26162 复盘都记过）。"""
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "26162-issue.json").write_text(json.dumps({
        "sale_deadline": "2026-11-08T21:30:00+08:00",
        "matches": [{"match_no": 3}, {"match_no": 9}]}), encoding="utf-8")
    (zdir / "26162-channel-map.json").write_text(json.dumps({"match-abc": 3}), encoding="utf-8")
    day_dir = tmp_path / "jczq" / "daily" / "2026-11-08"
    day_dir.mkdir(parents=True)
    (day_dir / "jczq-legs-base.json").write_text(json.dumps({
        "legs": {"周日003": {"match_id": "match-abc"}}}), encoding="utf-8")
    correction = {"subject": "eng-arsenal", "subject_type": "team", "field": "coach_2026_11",
                  "given": "", "correct": "Arteta", "evidence": "arsenal.com 2026-11-01",
                  "as_of": "2026-11-08"}
    (day_dir / "research-周日003.json").write_text(json.dumps({
        "name": "阿森纳-切尔西", "premise_corrections": [correction]}, ensure_ascii=False),
        encoding="utf-8")
    (zdir / "26162-research-m9.json").write_text(json.dumps({
        "name": "m9", "premise_corrections": [{**correction, "subject": "swe-elfsborg"}]}),
        encoding="utf-8")

    out = runner.invoke(app, ["zucai-premise-corrections", "--issue", "26162",
                              "--research-dir", str(zdir)])

    assert out.exit_code == 0, out.output
    assert "前提纠正 2 条" in out.output
    assert "场3" in out.output and "eng-arsenal" in out.output and "场9" in out.output
