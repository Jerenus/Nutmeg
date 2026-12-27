"""状态卡从权威文件推出：到哪一步、缺什么、谁在等。"""
import json
from datetime import datetime

import pytest

from nutmeg.agent import cards
from nutmeg.decision.bj_time import BJ
from tests.decision.test_fact_check import RESEARCH

NOW = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)


def _issue(root, issue="26999", deadline="2026-11-17 22:00"):
    z = root / "zucai"
    z.mkdir(parents=True, exist_ok=True)
    matches = [{"match_no": i, "home_team": f"H{i}", "away_team": f"A{i}",
                "kickoff_bj": "2026-11-18 03:45"} for i in range(1, 15)]
    (z / f"{issue}-issue.json").write_text(json.dumps(
        {"issue_id": issue, "sale_deadline": deadline, "matches": matches}), encoding="utf-8")
    legs = {str(i): {"fair": {"home": 0.70 if i == 1 else 0.40, "draw": 0.3, "away": 0.3}}
            for i in range(1, 15)}
    (z / f"{issue}-legs-base.json").write_text(json.dumps({"legs": legs}), encoding="utf-8")
    (z / f"{issue}-prep-morning.json").write_text("{}", encoding="utf-8")
    for i in range(1, 15):
        (z / f"{issue}-research-m{i}.json").write_text(
            json.dumps({**RESEARCH, "anchor_side": "home"}, ensure_ascii=False), encoding="utf-8")
    (z / f"{issue}-research-m2.rejected.json").write_text("{}", encoding="utf-8")   # 不算研究
    (z / f"{issue}-factcheck-m1.json").write_text(json.dumps({
        "research_captured_at": RESEARCH["captured_at"], "checked_at": "2026-11-17T11:00:00+08:00",
        "checks": [{"i": 0, "side": "home", "claim": "x", "verdict": "contradicted",
                    "url": "u", "quote": "q", "published": ""}]}), encoding="utf-8")
    return z


def test_zucai_card_before_the_deadline(tmp_path, monkeypatch):
    z = _issue(tmp_path)
    (z / "26999-packet.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("nutmeg.decision.packet_doc.check_delivery",
                        lambda d, i: {"ready": True, "errors": []})
    card = cards.zucai_card(tmp_path, "26999", now=NOW)
    done = {name: ok for name, ok, _ in card.steps}
    assert done["备料"] and done["研究"] and done["核验"] and done["分析包"]
    assert dict((n, t) for n, _, t in card.steps)["研究"] == "14/14"
    assert card.stage == "停售"
    assert card.waiting[0].startswith("复核锚方反证：m1")
    assert any(w.startswith("Jun：出票或登记不买") for w in card.waiting)


def test_zucai_card_after_the_draw_waits_for_the_retro(tmp_path):
    z = _issue(tmp_path)
    (z / "26999-packet.md").write_text("## §5 复盘\n占位\n", encoding="utf-8")
    (z / "official-results.json").write_text(json.dumps({"26999": "3 " * 13 + "3"}),
                                             encoding="utf-8")
    (z / "official-prizes.json").write_text(json.dumps({"issues": {"26999": {
        "renjiu": {"stake_count": 1, "stake_amount": 100.0}}}}), encoding="utf-8")
    late = datetime(2026, 11, 19, 9, 0, tzinfo=BJ)
    card = cards.zucai_card(tmp_path, "26999", now=late)
    done = {name: ok for name, ok, _ in card.steps}
    assert done["赛果"] and done["官方奖金"] and not done["复盘"]
    assert card.stage == "分析包"            # 没出过 packet-check：最早没完成的一步
    assert "写复盘 §5" in card.waiting


def test_retro_needs_three_lines_under_section_five(tmp_path):
    md = tmp_path / "p.md"
    md.write_text("## §4 x\n\n## §5 复盘\n占位\n\n## 附录\n", encoding="utf-8")
    assert cards._retro_written(md) is False
    md.write_text("## §5 复盘\na\nb\nc\n## 附录\n", encoding="utf-8")
    assert cards._retro_written(md) is True


def test_card_for_dispatches_and_brief_lists_active_threads(tmp_path):
    _issue(tmp_path)
    assert cards.card_for(tmp_path, "zucai:00000", now=NOW) is None
    assert cards.card_for(tmp_path, "nope", now=NOW) is None
    threads = [c.thread for c in cards.brief(tmp_path, now=NOW)]
    assert threads[0] == "zucai:26999"
    assert {"jczq:2026-11-17", "inbox", "wallet:2026-11", "ops"} <= set(threads)
    text = cards.render(cards.card_for(tmp_path, "inbox", now=NOW))
    assert text.startswith("inbox｜待签提案")


def test_a_broken_card_does_not_break_the_brief(tmp_path, monkeypatch):
    _issue(tmp_path)

    def boom(*a, **k):
        raise RuntimeError("坏了")

    monkeypatch.setattr(cards, "zucai_card", boom)
    first = cards.brief(tmp_path, now=NOW)[0]
    assert first.thread == "zucai:26999" and first.stage == "读不出"


@pytest.mark.parametrize("thread", ["jczq:2026-11-17", "ops", "wallet:2026-11", "inbox"])
def test_other_cards_render_on_an_empty_data_dir(tmp_path, thread):
    card = cards.card_for(tmp_path, thread, now=NOW)
    assert card is not None and cards.render(card).startswith(thread)


# —— S5.1 草稿（2026-11-17）：卡片只显示 live 档草稿 ———————————————————————————
def _draft_manifest(root, mode, run_id="20261117T090000-abcdef"):
    d = root / "zucai" / "drafts" / "26999" / run_id
    d.mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({
        "run_id": run_id, "mode": mode, "status": "ready", "check_ok": True, "files": {},
        "deadline": "2026-11-17T22:00:00+08:00"}), encoding="utf-8")


def test_card_shows_live_drafts_but_never_shadow_before_close(tmp_path):
    _issue(tmp_path)
    _draft_manifest(tmp_path, "shadow")
    note = dict((n, t) for n, _, t in cards.zucai_card(tmp_path, "26999", now=NOW).steps)["分析包"]
    assert "草稿" not in note
    _draft_manifest(tmp_path, "live", run_id="20261117T100000-123456")
    note = dict((n, t) for n, _, t in cards.zucai_card(tmp_path, "26999", now=NOW).steps)["分析包"]
    assert "草稿 20261117T100000-123456 就绪·check ✓" in note
