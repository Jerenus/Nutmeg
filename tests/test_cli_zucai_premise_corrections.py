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


def test_apply_vets_research_supersedes_and_logs(tmp_path: Path):
    """2026-12-15：`--apply` 与研究后自动回写同一套校验——只收同实体、现行、不晚于本条的 key，
    丢弃的写进留痕；留痕按本期研究文件出现在前提卡「本期研究推翻的旧笔记」一节。"""
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.profile_notes import read_supersede_log
    from nutmeg.decision.store import DecisionStore

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "26186-issue.json").write_text(json.dumps({"matches": [
        {"match_no": 1, "home": "那不勒斯", "away": "米兰"}]}, ensure_ascii=False),
        encoding="utf-8")
    (zdir / "26186-research-m1.json").write_text(json.dumps({"premise_corrections": [{
        "subject": "ita-napoli", "subject_type": "team", "field": "striker_2026_12_16",
        "correct": "中锋已是 Højlund", "evidence": "https://x.test/s", "as_of": "2026-12-16",
        "supersedes": ["striker_lukaku_2026_10_01", "not_there"]}]}, ensure_ascii=False),
        encoding="utf-8")
    store = DecisionStore(tmp_path / "jczq" / "decision")
    store.upsert(Team(team_id="ita-napoli", name_zh="那不勒斯", profile_notes=[
        {"key": "striker_lukaku_2026_10_01", "note": "Lukaku 首发", "evidence": "e",
         "at": "2026-10-01", "family": "striker", "kind": "standing"}]))

    out = runner.invoke(app, ["zucai-premise-corrections", "--issue", "26186",
                              "--research-dir", str(zdir),
                              "--output-dir", str(tmp_path / "jczq"), "--apply"])

    assert out.exit_code == 0, out.output
    assert "推翻 striker_lukaku_2026_10_01；丢弃 not_there（本实体没有这个 key）" in out.output
    notes = {n["key"]: n for n in store.get(Team, "ita-napoli").profile_notes}
    assert notes["striker_2026_12_16"]["supersedes"] == ["striker_lukaku_2026_10_01"]
    assert notes["striker_lukaku_2026_10_01"]["superseded_by"]["key"] == "striker_2026_12_16"
    assert read_supersede_log(store)[0]["file"] == "zucai/26186-research-m1.json"
