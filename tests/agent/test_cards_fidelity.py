"""状态卡保真（S1 复审）：并集池研究、旧版核验、空仓登记、取消场、过期提案、月份钱包、板面日。"""
import json
from datetime import datetime

from nutmeg.agent import cards
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import NOW, _issue
from tests.decision.test_fact_check import RESEARCH


def _borrow_m14(root, z, issue="26999"):
    """把第 14 场的研究挪到竞彩目录（并集池：重叠场在竞彩侧研究）。"""
    (z / f"{issue}-research-m14.json").unlink()
    day = root / "jczq" / "daily" / "2026-11-17"
    day.mkdir(parents=True)
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {"周二009": {
        "match_id": "match-x14", "fair": {"home": 0.4, "draw": 0.3, "away": 0.3}}}}),
        encoding="utf-8")
    (day / "research-周二009.json").write_text(json.dumps(RESEARCH), encoding="utf-8")
    (z / f"{issue}-channel-map.auto.json").write_text(json.dumps({"match-x14": 14}),
                                                     encoding="utf-8")


def _steps(card):
    return {name: (ok, note) for name, ok, note in card.steps}


def test_union_pool_research_on_the_jczq_side_counts(tmp_path):
    z = _issue(tmp_path)
    _borrow_m14(tmp_path, z)
    assert _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["研究"] == (True, "14/14")


def test_missing_research_keeps_factcheck_undone(tmp_path):
    z = _issue(tmp_path)
    (z / "26999-research-m14.json").unlink()
    ok, note = _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["核验"]
    assert not ok and "研究未齐" in note


def test_a_sidecar_for_an_older_research_version_is_not_fresh(tmp_path):
    z = _issue(tmp_path)
    research = json.loads((z / "26999-research-m1.json").read_text(encoding="utf-8"))
    research["captured_at"] = "2026-11-17T12:00:00+08:00"          # 售日重研换了原件
    (z / "26999-research-m1.json").write_text(json.dumps(research), encoding="utf-8")
    ok, note = _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["核验"]
    assert not ok and "旧版研究" in note


def test_a_registered_pass_clears_the_ticket_wait(tmp_path, monkeypatch):
    from nutmeg.decision.day_decisions import append_pass

    z = _issue(tmp_path)
    (z / "26999-packet.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("nutmeg.decision.packet_doc.check_delivery",
                        lambda d, i: {"ready": True, "errors": []})
    append_pass(tmp_path, "2026-11-17", channel="zucai", target="26999", reason="无许可单",
                at="2026-11-17T14:00:00+08:00")
    card = cards.zucai_card(tmp_path, "26999", now=NOW)
    assert not any(w.startswith("Jun：出票或空仓") for w in card.waiting)
    assert "空仓已登记" in _steps(card)["停售"][1]


def test_void_matches_count_as_settled(tmp_path):
    day = tmp_path / "jczq" / "daily" / "2026-11-16"
    day.mkdir(parents=True)
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {"周一001": {}, "周一002": {}}}),
                                             encoding="utf-8")
    (tmp_path / "jczq" / "jc-results.json").write_text(json.dumps({"2026-11-16": {"周一001": {}}}),
                                                       encoding="utf-8")
    (tmp_path / "jczq" / "void-matches.json").write_text(json.dumps({"2026-11-16": ["周一002"]}),
                                                         encoding="utf-8")
    ok, note = _steps(cards.jczq_card(tmp_path, "2026-11-16", now=NOW))["赛果"]
    assert ok and "取消 1" in note


def test_a_lapsed_proposal_with_a_default_is_not_pending(tmp_path):
    from nutmeg.decision.proposals import propose

    propose(tmp_path, title="过期按默认", at="2026-11-01T10:00:00+08:00", default="stale",
            deadline="2026-11-10T00:00:00+08:00")
    propose(tmp_path, title="还在等", at="2026-11-01T10:00:00+08:00", default="stale",
            deadline="2026-12-31T00:00:00+08:00")
    steps = _steps(cards.inbox_card(tmp_path, now=NOW))
    assert steps["待签"][1].startswith("1 条")


def test_wallet_cards_by_month(tmp_path):
    assert cards.card_for(tmp_path, "wallet:2026-10", now=NOW).thread == "wallet:2026-10"
    assert cards.card_for(tmp_path, "wallet:2026-12", now=NOW) is None
    assert cards.card_for(tmp_path, "wallet:garbage", now=NOW) is None


def test_the_jczq_board_day_rolls_at_seven(tmp_path):
    assert cards.business_day(datetime(2026, 11, 17, 0, 56, tzinfo=BJ)) == "2026-11-16"
    assert cards.business_day(datetime(2026, 11, 17, 7, 0, tzinfo=BJ)) == "2026-11-17"
    late = [c.thread for c in cards.brief(tmp_path, now=datetime(2026, 11, 17, 1, 0, tzinfo=BJ))]
    assert "jczq:2026-11-16" in late
