"""承重事实的独立检索核验（试点工具）：不给核验员看原来源，只给比赛与陈述。"""
import json

import pytest

from nutmeg.decision.fact_check import check_file, claims, summarize

RESEARCH = {
    "name": "Belgium vs Italy (UEFA Nations League A)",
    "captured_at": "2026-11-15T13:06:19+08:00",
    "strength_balance": {"events": [
        {"event": "Lukaku back to full fitness", "side": "home", "grade": "minor",
         "source": "https://a.example/1 ｜ Hij is zeker inzetbaar"},
        {"event": "Frattesi and Cambiaghi injured and sent home", "side": "away",
         "grade": "moderate", "source": "https://b.example/2 ｜ costretti a lasciare"},
        {"event": "Coach sacked this week", "side": "away", "grade": "major", "source": "x"},
        {"event": "Minor knock for a reserve", "side": "home", "grade": "minor", "source": "y"},
    ]},
}


def test_claims_take_the_heaviest_events_and_hide_sources():
    out = claims(RESEARCH)
    assert [c["claim"] for c in out] == ["Coach sacked this week",
                                         "Frattesi and Cambiaghi injured and sent home",
                                         "Lukaku back to full fitness"]
    assert all(set(c) == {"i", "side", "claim"} for c in out)       # 来源不给核验员


def test_check_file_writes_sidecar_and_never_touches_research(tmp_path):
    path = tmp_path / "research-周日011.json"
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    seen = {}

    def claude(prompt, stdin):
        seen["stdin"] = stdin
        reply = {"checks": [
            {"i": 0, "verdict": "not_found", "url": "", "quote": ""},
            {"i": 1, "verdict": "confirmed", "url": "https://c.example/9", "quote": "ruled out"},
            {"i": 2, "verdict": "contradicted", "url": "https://d.example/3", "quote": "doubtful",
             "published": "2026-11-16"},
        ]}
        return 0, "说明文字 " + json.dumps(reply), {"cost_usd": 0.2, "web_searches": 4}

    doc = check_file(path, claude=claude, now="2026-11-15T14:00:00+08:00")
    assert "a.example" not in seen["stdin"] and "Belgium vs Italy" in seen["stdin"]
    assert [c["verdict"] for c in doc["checks"]] == ["not_found", "confirmed", "contradicted"]
    assert doc["checks"][1]["claim"] == "Frattesi and Cambiaghi injured and sent home"
    assert doc["telemetry"]["web_searches"] == 4
    assert json.loads((tmp_path / "factcheck-周日011.json").read_text(encoding="utf-8")) == doc
    assert json.loads(path.read_text(encoding="utf-8")) == RESEARCH   # 研究原件只读
    assert doc["checks"][2]["published"] == "2026-11-16" and doc["checks"][0]["published"] == ""
    assert summarize([doc]) == {"files": 1, "claims": 3, "confirmed": 1, "contradicted": 1,
                                "not_found": 1, "contradicted_later": 1, "no_search": 0}


def test_check_file_rejects_malformed_replies(tmp_path):
    path = tmp_path / "research-周日011.json"
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="退出码"):
        check_file(path, claude=lambda p, s: (1, "", {}))
    with pytest.raises(ValueError, match="verdict"):
        check_file(path, claude=lambda p, s: (0, '{"checks": [{"i": 0, "verdict": "maybe"}]}', {}))
    assert not (tmp_path / "factcheck-周日011.json").exists()


def _write(tmp_path, name, doc):
    path = tmp_path / name
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


def test_needs_check_rechecks_new_research_and_older_days(tmp_path):
    from nutmeg.decision.fact_check import needs_check

    path = _write(tmp_path, "26999-research-m3.json", RESEARCH)
    assert needs_check(path, today="2026-11-16")                      # 没核过
    side = {"research_captured_at": RESEARCH["captured_at"],
            "checked_at": "2026-11-16T11:05:00+08:00", "checks": []}
    _write(tmp_path, "26999-factcheck-m3.json", side)
    assert not needs_check(path, today="2026-11-16")                  # 今天核过、研究没换
    assert needs_check(path, today="2026-11-17")                      # 昨天核的 → 售日再核
    _write(tmp_path, "26999-research-m3.json",
           {**RESEARCH, "captured_at": "2026-11-16T13:00:00+08:00"})
    assert needs_check(path, today="2026-11-16")                      # 售日重研了 → 重核


def test_flags_put_each_contradiction_on_the_anchor_or_the_weak_side(tmp_path):
    from nutmeg.decision.fact_check import flags

    research = {**RESEARCH, "anchor_side": "away"}
    path = _write(tmp_path, "26999-research-m12.json", research)
    _write(tmp_path, "26999-factcheck-m12.json", {
        "research_captured_at": research["captured_at"],
        "checked_at": "2026-11-16T11:00:00+08:00",
        "checks": [
            {"i": 0, "side": "away", "claim": "Coach sacked this week", "verdict": "contradicted",
             "url": "https://x.example/a", "quote": "the coach stays", "published": "2026-11-16"},
            {"i": 1, "side": "home", "claim": "Lukaku back", "verdict": "contradicted",
             "url": "https://x.example/b", "quote": "Lukaku out", "published": ""},
            {"i": 2, "side": "home", "claim": "x", "verdict": "confirmed",
             "url": "", "quote": ""}]})
    quiet = _write(tmp_path, "26999-research-m1.json", RESEARCH)          # 没有侧车
    out = flags([quiet, path])
    assert out["checked"] == 1 and out["unchecked"] == ["m1"]
    (row,) = out["rows"]
    assert row["match"] == "m12" and row["anchor"] == "away"
    assert [h["where"] for h in row["hits"]] == ["锚方", "弱方"]
    assert row["hits"][0]["later"] is True and row["hits"][1]["later"] is False
    assert row["rule"].startswith("锚方有反证")


def test_cli_fact_check_skips_fresh_sidecars_and_runs_in_parallel(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    import nutmeg.decision.fact_check as fc
    from nutmeg.interfaces.cli import app

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    for n in (1, 2, 3):
        _write(zdir, f"26999-research-m{n}.json", {**RESEARCH, "anchor_side": "home"})
    calls = []

    def fake(prompt, stdin):
        calls.append(stdin)
        return 0, json.dumps({"checks": [{"i": i, "verdict": "confirmed"} for i in range(3)]}), {}

    monkeypatch.setattr(fc, "_claude_cli", fake)
    args = ["research", "fact-check", "--issue", "26999", "--data-dir", str(tmp_path),
            "--concurrency", "3", "--all"]
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0 and len(calls) == 3 and "核验 3 份 9 条" in r.output, r.output
    r = CliRunner().invoke(app, args)
    assert len(calls) == 3 and "已核过" in r.output                       # 同日再跑不花钱
    r = CliRunner().invoke(app, ["research", "fact-flags", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "反证 0 场" in r.output, r.output


def test_single_candidates_are_matches_at_or_above_the_b_line(tmp_path):
    from nutmeg.decision.fact_check import single_candidates

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    legs = {"1": {"fair": {"home": 0.70, "draw": 0.18, "away": 0.12}},
            "2": {"fair": {"home": 0.50, "draw": 0.28, "away": 0.22}},
            "3": {"prior": {"home": 0.15, "draw": 0.25, "away": 0.60}}}
    (zdir / "26999-legs-base.json").write_text(json.dumps({"legs": legs}), encoding="utf-8")
    paths = [_write(zdir, f"26999-research-m{n}.json", RESEARCH) for n in (1, 2, 3, 4)]
    assert [p.name for p in single_candidates(paths, data_dir=tmp_path, issue="26999")] == [
        "26999-research-m1.json", "26999-research-m3.json"]
    assert single_candidates(paths, data_dir=tmp_path, issue="26000") is None   # 没 legs-base



def test_cli_fact_check_defaults_to_single_candidates(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    import nutmeg.decision.fact_check as fc
    from nutmeg.interfaces.cli import app

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    legs = {"1": {"fair": {"home": 0.70, "draw": 0.18, "away": 0.12}},
            "2": {"fair": {"home": 0.50, "draw": 0.28, "away": 0.22}}}
    (zdir / "26999-legs-base.json").write_text(json.dumps({"legs": legs}), encoding="utf-8")
    for n in (1, 2):
        _write(zdir, f"26999-research-m{n}.json", RESEARCH)
    calls = []
    monkeypatch.setattr(fc, "_claude_cli", lambda p, s: calls.append(s) or (
        0, json.dumps({"checks": [{"i": i, "verdict": "confirmed"} for i in range(3)]}), {}))
    r = CliRunner().invoke(app, ["research", "fact-check", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and len(calls) == 1 and "不在可单选档 1 份" in r.output, r.output
    (zdir / "26999-legs-base.json").unlink()
    r = CliRunner().invoke(app, ["research", "fact-check", "--issue", "26998",
                                 "--data-dir", str(tmp_path)])
    assert "没有 legs-base" in r.output


def test_cli_fact_check_waits_for_a_running_check_and_never_pays_twice(tmp_path, monkeypatch):
    """路由起的核验与备料链起的核验撞在一起：后到的等前一份跑完，再按边车只核没核过的。"""
    import threading
    import time

    import nutmeg.decision.fact_check as fc
    from nutmeg.interfaces.cli.research import _fact_check_lock, fact_check

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    for n in (1, 2):
        _write(zdir, f"26999-research-m{n}.json", {**RESEARCH, "anchor_side": "home"})
    calls = []
    monkeypatch.setattr(fc, "_claude_cli", lambda p, s: calls.append(s) or (
        0, json.dumps({"checks": [{"i": i, "verdict": "confirmed"} for i in range(3)]}), {}))

    def one():
        fact_check(day=None, issue="26999", code=None, concurrency=1, everything=True,
                   data_dir=tmp_path)

    held = _fact_check_lock(tmp_path, day=None, issue="26999")
    runners = [threading.Thread(target=one) for _ in range(2)]
    for t in runners:
        t.start()
    time.sleep(0.3)
    assert calls == []                                       # 锁被占：两份都在等
    held.close()
    for t in runners:
        t.join(timeout=10)
    assert not any(t.is_alive() for t in runners)
    assert len(calls) == 2                                   # 两份研究各核一次，不是四次


def test_cli_fact_check_exits_nonzero_and_names_auth_on_failure(tmp_path, monkeypatch):
    """2026-11-17 S5 前置：此前全失败也退 0，ops-run 看不出核验坏了、登录告警也不触发。"""
    from typer.testing import CliRunner

    import nutmeg.decision.fact_check as fc
    from nutmeg.interfaces.cli import app

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    _write(zdir, "26999-research-m1.json", {**RESEARCH, "anchor_side": "home"})
    monkeypatch.setattr(fc, "_claude_cli",
                        lambda prompt, stdin: (1, "Failed to authenticate. API Error: 401", {}))
    r = CliRunner().invoke(app, ["research", "fact-check", "--issue", "26999", "--data-dir",
                                 str(tmp_path), "--all"])
    assert r.exit_code == 1, r.output
    assert "claude CLI 认证失败" in r.output                   # ops-run 的登录告警据此触发
    assert not (zdir / "26999-factcheck-m1.json").exists()


def test_fact_check_failure_names_the_usage_limit(tmp_path):
    from nutmeg.decision.fact_check import check_file
    from tests.decision.test_claude_models import LIMIT_TEXT

    path = _write(tmp_path, "26999-research-m1.json", RESEARCH)
    with pytest.raises(ValueError, match="额度用尽"):
        check_file(path, claude=lambda p, s: (1, LIMIT_TEXT, {}))
