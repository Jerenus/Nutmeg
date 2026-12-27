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
    assert not any(w.startswith("Jun：出票或登记不买") for w in card.waiting)
    assert "已登记不买" in _steps(card)["停售"][1]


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


# ── 2026-11-20：竞彩卡的截止与判决页新鲜度、足彩卡的「结账」一步 ───────────────────

def _board(root, day="2026-11-17", kickoffs=("2026-11-17T21:00:00+08:00",
                                             "2026-11-18T03:45:00+08:00")):
    ddir = root / "jczq" / "daily" / day
    ddir.mkdir(parents=True, exist_ok=True)
    legs = {f"周二00{i}": {"match_id": f"m{i}", **({"kickoff_bj": k} if k else {})}
            for i, k in enumerate(kickoffs, 1)}
    (ddir / "jczq-legs-base.json").write_text(json.dumps({"legs": legs}), encoding="utf-8")
    return ddir


def _stamp(path, hhmm, day="2026-11-17"):
    import os

    at = datetime.fromisoformat(f"{day}T{hhmm}:00").replace(tzinfo=BJ).timestamp()
    os.utime(path, (at, at))


def test_jczq_card_deadline_is_the_last_kickoff_on_the_board(tmp_path):
    _board(tmp_path)
    card = cards.jczq_card(tmp_path, "2026-11-17", now=NOW)
    assert card.deadline == "2026-11-18 03:45"                    # 与足彩卡同一种写法
    assert "截止 2026-11-18 03:45" in cards.render(card)
    # 读不出的开球时刻不算；一场都读不出、或没有板面 → 没有截止
    _board(tmp_path, kickoffs=("2026-11-17T21:00:00+08:00", "不是时间", None))
    assert cards.jczq_card(tmp_path, "2026-11-17", now=NOW).deadline == "2026-11-17 21:00"
    _board(tmp_path, kickoffs=(None, ""))
    assert cards.jczq_card(tmp_path, "2026-11-17", now=NOW).deadline is None
    assert cards.jczq_card(tmp_path, "2026-11-16", now=NOW).deadline is None


def test_jczq_verdict_page_must_not_be_older_than_the_latest_research(tmp_path):
    ddir = _board(tmp_path)
    assert _steps(cards.jczq_card(tmp_path, "2026-11-17", now=NOW))["判决页"] == (False, "未生成")
    for i, hhmm in ((1, "10:05"), (2, "10:06")):
        (ddir / f"research-周二00{i}.json").write_text("{}", encoding="utf-8")
        _stamp(ddir / f"research-周二00{i}.json", hhmm)
    page = ddir / "verdict.html"
    page.write_text("<html>", encoding="utf-8")
    _stamp(page, "12:30")
    assert _steps(cards.jczq_card(tmp_path, "2026-11-17", now=NOW))["判决页"] == (True, "已生成")
    # 晚到一份研究（17:15 临场加场、18:03 研究落盘）：12:30 的页面过期
    _stamp(ddir / "research-周二002.json", "18:03")
    ok, note = _steps(cards.jczq_card(tmp_path, "2026-11-17", now=NOW))["判决页"]
    assert not ok and note == "已过期：页面 12:30，最新研究 18:03"
    assert cards.jczq_card(tmp_path, "2026-11-17", now=NOW).stage == "判决页"
    # 同一时刻不算过期（刚出的页不会因为与研究同刻而被反复重出）
    _stamp(page, "18:03")
    assert _steps(cards.jczq_card(tmp_path, "2026-11-17", now=NOW))["判决页"][0]
    # 被拒收的研究、研究运行记录不是研究原件：不让页面过期
    for name in ("research-周二001.rejected.json", "research-run-2026-11-17.json"):
        (ddir / name).write_text("{}", encoding="utf-8")
        _stamp(ddir / name, "19:00")
    assert _steps(cards.jczq_card(tmp_path, "2026-11-17", now=NOW))["判决页"][0]


def _drawn(tmp_path):
    """26999 已停售、赛果与官方奖金都在。"""
    z = _issue(tmp_path, deadline="2026-11-16 22:00")
    (z / "official-results.json").write_text(json.dumps({"26999": "3 " * 13 + "3"}),
                                             encoding="utf-8")
    (z / "official-prizes.json").write_text(json.dumps({"issues": {"26999": {
        "draw_date": "2026-11-17",
        "renjiu": {"stake_count": 1, "stake_amount": 100.0}}}}), encoding="utf-8")
    return z


def _scoreboard(root, row):
    (root / "scoreboard.json").write_text(json.dumps({"tickets": {"26999": row}}),
                                          encoding="utf-8")


def test_zucai_card_has_a_settle_step_between_prizes_and_the_retro(tmp_path):
    _drawn(tmp_path)
    card = cards.zucai_card(tmp_path, "26999", now=NOW)
    assert [name for name, _, _ in card.steps] == [
        "备料", "研究", "核验", "分析包", "停售", "赛果", "官方奖金", "结账", "复盘"]
    assert _steps(card)["结账"] == (False, "记分牌里还没有这一期")
    # 空仓期：`retro encode` 照样写一行（开奖串、空票行），这就算结了
    _scoreboard(tmp_path, {"draw": "3 3", "slips": [], "stake": 0, "payout": None, "net": None,
                           "prize_per_note": None, "encoded_at": "2026-11-17T10:00:00+08:00"})
    assert _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["结账"] == (
        True, "没买的期，已编码 2026-11-17")
    # 只有散文、没有结构化票行的旧式条目不算
    _scoreboard(tmp_path, {"note": "手写的一段"})
    assert not _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["结账"][0]


def test_zucai_settle_step_needs_every_registered_slip_paid(tmp_path):
    from tests.decision.test_account_slip_book import _slip

    _drawn(tmp_path)
    _slip(tmp_path, "26999-T1", "renjiu", "2026-11-16", issue="26999")
    _slip(tmp_path, "26999-T2", "renjiu", "2026-11-16", issue="26999")
    _slip(tmp_path, "26999-X", "renjiu", "2026-11-16", issue="26999", purchased=False)   # 试玩不算
    base = {"draw": "3 3", "encoded_at": "2026-11-17T10:00:00+08:00"}
    # 奖金出之前编码过：票行在、派奖留空 → 还没结
    _scoreboard(tmp_path, {**base, "slips": [{"id": "26999-T1", "stake": 2, "payout": None},
                                             {"id": "26999-T2", "stake": 2, "payout": None}]})
    assert _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["结账"] == (
        False, "2 张实票里 2 张还没派奖数字")
    # 编码之后又补登了一张：记分牌里没有它
    _scoreboard(tmp_path, {**base, "slips": [{"id": "26999-T1", "stake": 2, "payout": 0.0}]})
    assert _steps(cards.zucai_card(tmp_path, "26999", now=NOW))["结账"] == (
        False, "2 张实票里 1 张还没派奖数字")
    _scoreboard(tmp_path, {**base, "net": 113.0, "slips": [
        {"id": "26999-T1", "stake": 2, "payout": 0.0},
        {"id": "26999-T2", "stake": 2, "payout": 117.0}]})
    card = cards.zucai_card(tmp_path, "26999", now=NOW)
    assert _steps(card)["结账"] == (True, "2 张已结，净 +113，编码 2026-11-17")
    assert cards.zucai_settled(tmp_path, "26999")[0] is True
