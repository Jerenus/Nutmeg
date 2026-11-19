"""核验与状态卡用同一个定位（2026-11-19）：联赛期重叠场的研究落在竞彩目录，
`research fact-check --issue` 以前只扫 `zucai/<期>-research-m*.json`，卡上的「核验」永远不 ✓。"""
import json

from typer.testing import CliRunner

from nutmeg.agent import cards, events
from tests.agent.test_cards import NOW, _issue
from tests.decision.test_fact_check import RESEARCH


def _union_issue(root, issue="26999"):
    """第 14 场在竞彩侧研究，且那天的竞彩板把它定在可单选档。"""
    z = _issue(root, issue)
    (z / f"{issue}-research-m14.json").unlink()
    day = root / "jczq" / "daily" / "2026-11-17"
    day.mkdir(parents=True)
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {"周二009": {
        "match_id": "match-x14", "fair": {"home": 0.72, "draw": 0.18, "away": 0.10}}}}),
        encoding="utf-8")
    (day / "research-周二009.json").write_text(
        json.dumps({**RESEARCH, "anchor_side": "home"}), encoding="utf-8")
    (z / f"{issue}-channel-map.auto.json").write_text(json.dumps({"match-x14": 14}),
                                                     encoding="utf-8")
    return z, day


def _fake_checker(monkeypatch):
    import nutmeg.decision.fact_check as fc

    calls = []
    monkeypatch.setattr(fc, "_claude_cli", lambda p, s: calls.append(s) or (
        0, json.dumps({"checks": [{"i": i, "verdict": "contradicted", "url": "u", "quote": "q"}
                                  for i in range(3)]}), {}))
    return calls


def _steps(card):
    return {name: (ok, note) for name, ok, note in card.steps}


def test_issue_fact_check_reaches_union_pool_research_and_the_card_ticks(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app

    z, day = _union_issue(tmp_path)
    ok, note = _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["核验"]
    assert not ok and "可单选 2 场、已核 1" in note
    calls = _fake_checker(monkeypatch)
    r = CliRunner().invoke(app, ["research", "fact-check", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert (day / "factcheck-周二009.json").exists(), r.output
    assert "不在可单选档 12 份" in r.output
    assert len(calls) == 2                                  # m1 的旧边车不是今天核的，一并重核
    ok, note = _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["核验"]
    assert ok and "可单选 2 场、已核 2" in note


def test_union_pool_check_is_also_filed_on_the_issue_thread(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app

    _union_issue(tmp_path)
    _fake_checker(monkeypatch)
    r = CliRunner().invoke(app, ["research", "fact-check", "--issue", "26999", "--code", "周二009",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    done = [e for e in events.after(tmp_path, 0) if e.topic == "factcheck.done"]
    assert sorted(e.thread for e in done) == ["jczq:2026-11-17", "zucai:26999"]
    assert all(e.payload["file"] == "research-周二009.json" for e in done)


def test_issue_fact_flags_read_the_same_files(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import app

    _union_issue(tmp_path)
    _fake_checker(monkeypatch)
    CliRunner().invoke(app, ["research", "fact-check", "--issue", "26999",
                             "--data-dir", str(tmp_path)])
    r = CliRunner().invoke(app, ["research", "fact-flags", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "周二009" in r.output, r.output


def test_cards_and_cli_share_one_locator():
    from nutmeg.decision import fact_check

    assert cards.issue_research is fact_check.issue_research
