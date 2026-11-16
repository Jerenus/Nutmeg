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
