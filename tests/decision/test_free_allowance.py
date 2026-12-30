"""自由额度（宪法 §4，Jun 2026-12-30 签，27001 起）：一期按期玩法合计 ≤¥1,024，其中 ¥800 自由票。"""
import json
from datetime import date, datetime, timedelta
from itertools import combinations

import pytest
from typer.testing import CliRunner

from nutmeg.decision import free_allowance as fa
from nutmeg.decision.account import free_ledger, month_report, render_month, vetoed_ledger
from nutmeg.decision.bankroll import month_net
from nutmeg.decision.betslip import BetSlip, BetslipError, load_slips
from nutmeg.decision.bj_time import aware
from nutmeg.decision.precheck import build_slip, precheck, register_reviewed, set_free
from nutmeg.interfaces.cli import app

_FAIR = {str(i): {"home": 0.5, "draw": 0.3, "away": 0.2} for i in range(1, 15)}
_BUY = "2026-12-31T12:00:00+08:00"
# 这份测的是旧规则：2026-12-31 及以前下单（只剩 12-31 买的 27001 期）；新规则见 test_month_pool


def _faces(notes, games, *, pads=0):
    """凑出正好 `notes` 注的一行票面：先三选、再二选，其余单选；`pads`＝末尾不选的场数。"""
    sizes = []
    while notes % 3 == 0:
        sizes, notes = [*sizes, 3], notes // 3
    while notes % 2 == 0:
        sizes, notes = [*sizes, 2], notes // 2
    assert notes == 1 and len(sizes) <= games
    row = [{3: "310", 2: "31"}[s] for s in sizes] + ["3"] * (games - len(sizes))
    return " ".join(row + ["*"] * pads)


def _slip(sid, stake, channel="renjiu", *, issue="27001", at=_BUY, **kw):
    faces = {"renjiu": lambda n: _faces(n, 9, pads=5), "shengfucai": lambda n: _faces(n, 14),
             "jinqiucai": lambda n: _faces(n, 8)}[channel](stake // 2)
    slip = build_slip(slip_id=sid, channel=channel, placed_at=at, faces=faces, issue=issue,
                      fair=_FAIR, **kw)
    assert slip.stake_yuan == stake
    return slip


def _issue_file(root, issue, deadline, kickoff):
    (root / "zucai").mkdir(exist_ok=True)
    (root / "zucai" / f"{issue}-issue.json").write_text(json.dumps({
        "issue": issue, "sale_deadline": deadline,
        "matches": [{"match_no": n, "kickoff_bj": kickoff} for n in range(1, 15)]}), "utf-8")


def _paper(root, issue, sale_end, kickoff):
    folder = root / "jqc" / "paper" / "tickets"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{issue}.json").write_text(json.dumps(
        {"sale_end": sale_end, "matches": [{"kickoff": kickoff}]}), "utf-8")


def _scoreboard(root, *, month="2026-12", net=0.0, **extra):
    day = month.replace("-", "") + "01"
    tickets = {f"jczq-{day}": {"stake": abs(net), "net": net}} if net else {}
    (root / "scoreboard.json").write_text(json.dumps(
        {"tickets": {**tickets, **extra.pop("tickets", {})}, **extra}), "utf-8")


@pytest.fixture
def clock(monkeypatch):
    def at(text):
        monkeypatch.setattr(fa, "_now", lambda: aware(text))
    at("2026-12-31 13:00")
    return at


@pytest.fixture
def root(tmp_path, clock):
    _issue_file(tmp_path, "27001", "2027-01-01 20:00", "2027-01-01 20:30")
    _paper(tmp_path, "27001", "2027-01-01 22:00", "2027-01-01 23:00")
    _scoreboard(tmp_path)
    return tmp_path


def _saved(root, sid):
    return next(s for s in load_slips(root) if s.slip_id == sid)


# ---------- 哪几张放得下 ----------

def _book(*rows):
    slips = [_slip(f"T{i}", stake, free=free, at=f"2026-12-31T12:{i:02d}:00+08:00")
             for i, (stake, free) in enumerate(rows)]
    return fa._book(fa.Period("27001", "27001"), slips)


def test_exactly_800_fits_and_the_quota_skips_what_does_not():
    assert _book((512, True), (288, True)).free_left == 0            # 正好 ¥800
    book = _book((512, True), (384, True), (256, True))              # 中间那张放不下，后面的照放
    assert [x.fits for x in book.items] == [True, False, True]
    assert (book.free_used, book.free_left, book.regular_yuan(), book.total) == (
        768, 32, 384, 1152)
    assert "超 ¥128，超的部分算在常规票上" in book.text


def test_unmarked_tickets_never_use_the_quota():
    book = _book((512, False), (256, True))
    assert (book.free_used, book.regular_yuan()) == (256, 512)


def test_earlier_purchase_goes_first_whatever_the_registration_order(root):
    late = _slip("27001-T1", 512, free=True, at="2026-12-31 12:30")
    early = _slip("27001-T2", 384, free=True, at="2026-12-31T12:00:00+08:00")
    register_reviewed(late, root)
    register_reviewed(early, root)
    book = fa.books(root)["27001"]
    assert [(x.slip.slip_id, x.fits) for x in book.items] == [
        ("27001-T2", True), ("27001-T1", False)]


# ---------- 「一期」怎么对 ----------

def test_goal_tickets_join_the_issue_that_closes_the_same_day(root):
    slip = _slip("J", 256, "jinqiucai")
    assert fa.period_of(slip, root).key == "27001"
    register_reviewed(_slip("27001-T1", 512, free=True), root)
    register_reviewed(_slip("27001-JQC1", 384, "jinqiucai", free=True), root)
    book = fa.books(root)["27001"]
    assert (book.free_used, book.total) == (512, 896)                # 384 放不下，但占合计


def test_a_day_without_a_zucai_issue_is_its_own_period(root):
    _paper(root, "27005", "2027-01-05 22:00", "2027-01-06 01:00")
    slip = _slip("J", 256, "jinqiucai", issue="27005", at="2027-01-04")
    period = fa.period_of(slip, root)
    assert (period.key, period.issue) == ("day-2027-01-05", "")
    # 没有纸面票文件就用下单日；停售日随记分牌
    assert fa.period_of(_slip("K", 256, "jinqiucai", issue="27006", at="2027-01-04"),
                        root).key == "day-2027-01-04"
    _scoreboard(root, tickets={"jqc-27006": {"day": "2027-01-01", "net": -256}})
    assert fa.period_of(_slip("K", 256, "jinqiucai", issue="27006", at="2027-01-04"),
                        root).key == "27001"


def test_nothing_applies_before_27001(root):
    _issue_file(root, "26190", "2026-12-29 22:00", "2026-12-30 03:30")
    old = _slip("T", 256, issue="26190", at="2026-12-29")
    assert fa.period_of(old, root) is None and fa.book_for(old, root) is None
    goals = _slip("J", 256, "jinqiucai", issue="26271", at="2026-12-29")
    assert fa.period_of(goals, root) is None
    old.free = True
    with pytest.raises(BetslipError, match="27001"):
        register_reviewed(old, root)


def test_each_issue_starts_with_a_full_quota(root):
    _issue_file(root, "27002", "2027-01-02 20:00", "2027-01-02 20:30")
    register_reviewed(_slip("27001-T1", 512, free=True), root)
    assert fa.book_for(_slip("x", 256, issue="27002", free=True), root).free_left == 544


def test_paper_tracking_is_read_not_counted_or_written(root):
    path = root / "jqc" / "paper" / "tickets" / "27001.json"
    before = path.read_bytes()
    register_reviewed(_slip("27001-JQC1", 256, "jinqiucai", free=True), root)
    assert path.read_bytes() == before
    assert fa.books(root)["27001"].total == 256


# ---------- 竞彩 ----------

def _jczq(**kw):
    return build_slip(slip_id="20270101-J1", channel="jczq", placed_at="2026-12-31", combo="1",
                      legs=[{"key": "周五001", "selections": ["home"], "odds": [2.0],
                             "fair": {"home": 0.5, "draw": 0.3, "away": 0.2}}],
                      multiplier=50, **kw)


def test_jczq_neither_uses_the_quota_nor_the_period_total(root):
    register_reviewed(_jczq(), root)
    assert fa.books(root) == {}
    assert fa.book_for(_slip("x", 256, free=True), root).total == 256
    out = precheck(_jczq(), root, log=False)
    assert out["free"] is False and not any("自由额度" in x for x in out["review_lines"])
    with pytest.raises(BetslipError, match="竞彩按天买"):
        register_reviewed(_jczq(free=True), root)


# ---------- 越线与刹车 ----------

def test_underwater_zucai_within_500_is_free_without_a_mark(root):
    _scoreboard(root, net=-8000)                                     # 正好到线就算（口径不改）
    for channel in ("renjiu", "shengfucai"):
        for marked in (False, True):
            out = precheck(_slip("preview", 486, channel, free=marked), root, log=False)
            assert out["free"] is True and out["vetoed"] is False and out["discipline"] == []
    done = register_reviewed(_slip("27001-T1", 486, "shengfucai"), root)
    saved = _saved(root, "27001-T1")
    assert saved.underwater and saved.diagnosis["review"] == {
        "skipped": "free", "vetoed": False, "codes": []}
    assert any("还能买 ¥14" in x for x in done["lines"])
    _scoreboard(root, net=-7999)
    assert precheck(_slip("preview", 486), root, log=False)["free"] is False


def test_underwater_over_500_is_a_whole_ticket_exception(root):
    _scoreboard(root, net=-8500)
    out = precheck(_slip("preview", 512, free=True), root, log=False)
    assert out["free"] is False and out["vetoed"] is True
    assert any(x.startswith("⛔水下") and "放不下" in x for x in out["discipline"])
    register_reviewed(_slip("27001-T1", 512), root)
    assert "STOP" in _saved(root, "27001-T1").diagnosis["review"]["codes"]
    # 已记破例的那张不占 ¥500；后面放得下的照样是自由票，两种玩法合起来算
    register_reviewed(_slip("27001-T2", 256), root)
    register_reviewed(_slip("27001-T3", 128, "shengfucai"), root)
    register_reviewed(_slip("27001-T4", 128), root)                  # 256 + 128 + 128 > 500
    book = fa.books(root)["27001"]
    assert [x.fits for x in book.items] == [False, True, True, False]
    assert (book.water_left, book.total) == (116, 1024)


def test_underwater_goal_and_half_full_tickets_are_paper_only(root):
    _scoreboard(root, net=-8500)
    goals = precheck(_slip("preview", 256, "jinqiucai"), root, log=False)
    assert goals["vetoed"] is True and any("只出纸面" in x for x in goals["discipline"])
    with pytest.raises(BetslipError, match="每期只买任九和胜负彩"):
        register_reviewed(_slip("27001-JQC1", 256, "jinqiucai", free=True), root)
    assert load_slips(root) == []                                    # 被拒就什么都没写
    done = register_reviewed(_slip("27001-JQC1", 256, "jinqiucai"), root)   # 登记不拦
    assert any(x.startswith("⛔水下") for x in done["lines"])
    register_reviewed(_slip("27001-T1", 256, note="BQC:64"), root)
    ledger = free_ledger(root, "2026-12")
    assert ledger["broke"] == [("27001-JQC1", "进球彩", 256), ("27001-T1", "半全场", 64)]


def test_underwater_leaves_jczq_as_it_was(root):
    _scoreboard(root, net=-8500)
    out = precheck(_jczq(), root, log=False)
    assert out["vetoed"] is True and out["brake_line"].startswith("⛔")
    assert not any("⛔水下" in x for x in out["discipline"])


def test_the_state_is_fixed_when_the_ticket_is_registered(root):
    """越线前登记的不追溯；水下登记的，后来回到线上也不改；水下的钱算进越线前已买的。"""
    _scoreboard(root, net=-7700)
    register_reviewed(_slip("27001-T1", 384), root)                  # 买完按全损算越线
    assert _saved(root, "27001-T1").underwater is False
    register_reviewed(_slip("27001-T1", 384, scheme_no="A1"), root)
    assert _saved(root, "27001-T1").underwater is False
    register_reviewed(_slip("27001-T2", 128), root)                  # 384 + 128 > 500
    assert _saved(root, "27001-T2").underwater is True
    assert not fa.books(root)["27001"].is_free(_saved(root, "27001-T2"))
    _scoreboard(root, net=2000)
    register_reviewed(_slip("27001-T2", 128, scheme_no="A2"), root)
    assert _saved(root, "27001-T2").underwater is True


def test_the_brake_does_not_shrink_the_underwater_500(root):
    _scoreboard(root, net=-8500, tickets={"26189": {"stake": 256, "payout": 0, "net": -256},
                                          "26190": {"stake": 256, "payout": 0, "net": -256}})
    assert precheck(_slip("preview", 486), root, log=False)["vetoed"] is False   # 单票 > ¥400


def test_sfc_marked_free_before_the_stop_keeps_its_mark(root):
    _scoreboard(root, net=-7700)
    register_reviewed(_slip("27001-T1", 512, "shengfucai", free=True), root)   # 买完按全损算越线
    register_reviewed(_slip("27001-T1", 512, "shengfucai", scheme_no="A1"), root)
    assert _saved(root, "27001-T1").free is True
    # 改标别的胜负彩不行；已登记未标的那张自己的待结不算在「已越线」里
    _scoreboard(root, net=-7700)
    (root / "betslips.jsonl").unlink()
    register_reviewed(_slip("27001-T2", 512, "shengfucai"), root)
    set_free(root, "27001-T2", on=True)
    assert _saved(root, "27001-T2").free is True


def test_the_stop_is_read_from_the_month_of_the_purchase(root, clock):
    clock("2026-12-31 18:00")
    _scoreboard(root, month="2026-12", net=-9000)
    assert precheck(_slip("preview", 512, at="2026-12-31", free=True), root,
                    log=False)["vetoed"] is True
    clock("2027-01-01 13:00")
    register_reviewed(_slip("27001-T1", 512, "shengfucai", at="2027-01-01 12:00"), root)
    assert _saved(root, "27001-T1").underwater is False


def _braked(root):
    _scoreboard(root, tickets={"26189": {"stake": 256, "payout": 0, "net": -256},
                               "26190": {"stake": 256, "payout": 0, "net": -256}})


def test_the_brake_limits_regular_tickets_only(root):
    _braked(root)
    free = precheck(_slip("preview", 512, free=True), root, log=False)    # 单票 > ¥400
    assert free["vetoed"] is False
    register_reviewed(_slip("27001-T1", 512, free=True), root)
    out = precheck(_slip("preview", 324), root, log=False)               # 512 + 324 > 800
    assert any("⛔刹车" in x and "按期玩法合计 ≤¥800" in x for x in out["discipline"])
    out = precheck(_slip("preview", 256), root, log=False)
    assert not any("⛔刹车" in x for x in out["discipline"])


def test_an_all_free_wipe_still_counts_towards_the_brake(root):
    from nutmeg.decision.bankroll import issue_brake

    register_reviewed(_slip("27001-T1", 512, free=True), root)
    _braked(root)
    assert "连续两期全灭" in issue_brake(root, "27001")["reason"]


# ---------- 审常规票 ----------

def test_the_period_total_counts_goal_tickets_and_free_tickets(root):
    register_reviewed(_slip("27001-JQC1", 384, "jinqiucai"), root)
    register_reviewed(_slip("27001-T1", 384, free=True), root)
    fits = precheck(_slip("preview", 256), root, log=False)             # 384+384+256＝1,024
    assert not any("按期玩法合计" in x for x in fits["discipline"])
    over = precheck(_slip("preview", 324), root, log=False)
    assert any("按期玩法合计 ≤¥1,024" in x for x in over["discipline"]) and over["vetoed"]
    goals = precheck(_slip("preview", 384, "jinqiucai"), root, log=False)
    assert goals["vetoed"] is True                                      # 进球彩也守本期合计
    done = register_reviewed(_slip("27001-T2", 324), root)
    assert any("按期玩法合计" in x for x in done["lines"])
    assert "BRAKE" in _saved(root, "27001-T2").diagnosis["review"]["codes"]


def test_ticket_and_channel_caps_only_count_regular_tickets(root):
    register_reviewed(_slip("27001-T1", 512, free=True), root)
    register_reviewed(_slip("27001-T2", 256, free=True), root)
    out = precheck(_slip("preview", 256), root, log=False)              # 任九共 1,024，常规只有 256
    assert not any("上限" in x for x in out["discipline"])
    assert any(row["slip_ids"] for row in out["diagnosis"]["shared_naked"])   # 仍和自由票比


def test_a_mark_that_does_not_fit_is_reviewed_as_regular(root):
    register_reviewed(_slip("27001-T1", 512, free=True), root)
    done = register_reviewed(_slip("27001-T2", 512, free=True), root)
    assert any("自由额度放不下" in x for x in done["lines"])
    review = _saved(root, "27001-T2").diagnosis["review"]
    assert "skipped" not in review and review["vetoed"] is True


def test_free_tickets_report_both_pacts_without_a_code(root):
    register_reviewed(_slip("27001-T1", 384, free=True), root)
    done = register_reviewed(_slip("27001-T2", 384, free=True), root)
    assert any(x.startswith("同场共排承诺：") for x in done["lines"])
    assert any(x.startswith("本期承诺") for x in done["lines"])
    assert not any(x.startswith("⛔") for x in done["lines"])
    assert _saved(root, "27001-T2").diagnosis["review"] == {
        "skipped": "free", "vetoed": False, "codes": []}


# ---------- 标记的时刻 ----------

def test_the_mark_must_come_before_the_first_kickoff(root, clock):
    clock("2027-01-02 10:00")                                           # 第二天早上才补登记
    with pytest.raises(BetslipError, match="最早开球"):
        register_reviewed(_slip("27001-T1", 512, free=True), root)
    register_reviewed(_slip("27001-T1", 512, free=True), root, free_said_at="2027-01-01 19:00")
    assert _saved(root, "27001-T1").free_at.startswith("2027-01-01T19:00")
    with pytest.raises(BetslipError, match="最早开球"):
        set_free(root, "27001-T1", on=False)
    register_reviewed(_slip("27001-T2", 256), root)
    with pytest.raises(BetslipError, match="最早开球"):
        set_free(root, "27001-T2", on=True)
    for bad in ("2027-01-03 10:00", "昨天", "2027-01-01"):
        with pytest.raises(BetslipError, match="free-said-at"):
            register_reviewed(_slip("27001-T3", 128, free=True), root, free_said_at=bad)


def test_goal_tickets_use_the_paper_kickoff_or_the_sale_day(root, clock):
    clock("2027-01-01 23:30")                                           # 已过纸面票里的开球
    with pytest.raises(BetslipError, match="01-01 23:00"):
        register_reviewed(_slip("J", 256, "jinqiucai", free=True), root)
    (root / "jqc" / "paper" / "tickets" / "27001.json").unlink()
    register_reviewed(_slip("J", 256, "jinqiucai", at="2027-01-01"), root)   # 查不到开球：照记
    assert _saved(root, "J").free is True


def test_marking_and_unmarking_an_already_registered_ticket(root):
    register_reviewed(_slip("27001-T1", 512, deviation="price_instinct", prediction="x"), root)
    set_free(root, "27001-T1", on=True)
    saved = _saved(root, "27001-T1")
    assert saved.free and saved.deviation == "price_instinct"
    set_free(root, "27001-T1", on=False)
    saved = _saved(root, "27001-T1")
    assert (saved.free, saved.free_at) == (False, "") and "skipped" not in saved.diagnosis["review"]


def test_old_rows_and_trial_tickets(root):
    row = _slip("27001-T1", 256).to_dict()
    del row["free"], row["free_at"]
    assert BetSlip.from_dict(row).free is False
    with pytest.raises(BetslipError, match="试玩"):
        register_reviewed(_slip("27001-B1", 256, free=True, trial=True), root)


# ---------- 半全场备注 ----------

def test_half_full_notes_count_until_there_is_a_channel(root, clock):
    done = register_reviewed(
        _slip("27001-T1", 384, free=True, note="另买 BQC自由:128 BQC:64"), root)
    book = fa.books(root)["27001"]
    assert (book.free_used, book.regular_yuan(), book.total) == (512, 64, 576)
    assert any("¥512／¥800" in x for x in done["lines"])
    assert month_net(root, "2027-01")["stake"] == 0                     # 备注不进月净值
    ledger = free_ledger(root, "2026-12")
    assert ledger["bqc"] == 192 and ledger["free"]["stake"] == 384
    warned = register_reviewed(_slip("27001-B1", 256, trial=True, note="BQC:64"), root)
    assert any("没有计入" in x for x in warned["lines"])
    clock("2027-01-02 10:00")
    with pytest.raises(BetslipError, match="半全场"):
        register_reviewed(_slip("27001-T1", 384, free=True, note="BQC自由:416"), root)


# ---------- 账房 ----------

def test_the_two_ledger_lines_add_up_and_free_tickets_are_not_vetoes(root):
    _scoreboard(root, net=-8500)
    register_reviewed(_slip("27001-T1", 486), root)
    register_reviewed(_slip("27001-T2", 512), root)
    register_reviewed(_slip("27001-JQC1", 256, "jinqiucai"), root)
    ledger = free_ledger(root, "2026-12")
    assert (ledger["free"]["stake"], ledger["regular"]["stake"]) == (486, 768)
    assert ledger["over"] == [("27001", 230)]
    vetoed = vetoed_ledger(root, "2026-12")
    assert (vetoed["n"], vetoed["stake"], vetoed["unrecorded"]) == (1, 512, 0)
    text = render_month(month_report(root, "2026-12", with_draft=False, with_rule_v3=False))
    assert "**自由额度**" in text and "27001 超 ¥230" in text
    assert "27001-T2 任九 ¥512、27001-JQC1 进球彩 ¥256" in text
    assert "⛔实质已越线 ¥1,754，本月停买到月底" in text


def test_marking_does_not_change_the_month_net_or_pending(root):
    from nutmeg.decision.account import pending_ledger

    register_reviewed(_slip("27001-T1", 512), root)
    before = (month_net(root, "2027-01"), pending_ledger(root, "2026-12"))
    set_free(root, "27001-T1", on=True)
    assert (month_net(root, "2027-01"), pending_ledger(root, "2026-12")) == before


def test_months_before_the_start_have_no_free_line(tmp_path):
    assert free_ledger(tmp_path, "2026-12") is None


# ---------- 月预算 ----------

def test_the_month_budget_counts_every_play_and_lists_jczq(root):
    """已结按停售日、待结按下单日；竞彩计入合计、另外单列。"""
    from nutmeg.decision.account import budget_text, month_budget

    for n in range(1, 15):                                              # 11-05 … 12-01 共 14 期
        day = (date(2026, 11, 3) + timedelta(days=2 * n)).isoformat()
        _issue_file(root, f"{26180 + n}", f"{day} 22:00", f"{day} 23:00")
    _scoreboard(root, tickets={
        "jczq-20261202": {"stake": 300, "net": -300},
        "26193": {"stake": 999, "net": -999},                           # 11-29 停售：归 11 月
        "jqc-27001": {"stake": 200, "net": -200, "day": "2026-12-01"}})
    register_reviewed(_slip("27001-T1", 512), root)
    now = aware("2026-12-02 09:00")
    got = month_budget(root, "2026-12", now=now)
    assert (got["spent"], got["jczq"], got["left"]) == (1012, 300, 10988)
    assert (got["recent"], got["issues_left"]) == (14, 15)              # 14/28 × 30 天
    assert got["per_issue"] == 733
    text = budget_text(got)
    assert "已花 ¥1,012／¥12,000，还剩 ¥10,988" in text and "估的" in text
    assert text.endswith("其中竞彩 ¥300")
    assert month_budget(root, "2026-11", now=now) is None


def test_an_overspent_month_says_so_and_nothing_is_vetoed(root):
    from nutmeg.decision.account import budget_text, month_budget

    _scoreboard(root, tickets={"jczq-20261202": {"stake": 12500, "payout": 12500, "net": 0}})
    got = month_budget(root, "2026-12", now=aware("2026-12-31 23:00"))
    assert "已超 ¥500" in budget_text(got) and got["per_issue"] is None
    out = precheck(_slip("preview", 256, free=True), root, log=False)
    assert out["vetoed"] is False


# ---------- 最近四期按签下的读法拆 ----------

_FOUR = {   # 期: (开买时已越线, [(票号, 渠道, 注金, 下单, 登记)]) —— 2026-12 登记簿原数
    "26186": (False, [("T1", "shengfucai", 512, "2026-12-18", "15:36:17"),
                      ("T2", "renjiu", 384, "2026-12-18", "15:36:18"),
                      ("J", "jinqiucai", 384, "2026-12-18", "15:36:27"),
                      ("T3", "renjiu", 256, "2026-12-18", "21:16:02")]),
    "26188": (True, [("T1", "shengfucai", 512, "2026-12-20", "19:06:45"),
                     ("T2", "renjiu", 384, "2026-12-20", "19:06:53"),
                     ("T3", "renjiu", 256, "2026-12-20", "19:06:54")]),
    "26189": (True, [("T2", "renjiu", 512, "2026-12-26T19:41:41", ""),
                     ("T3", "renjiu", 256, "2026-12-26T19:42:02", ""),
                     ("J", "jinqiucai", 256, "2026-12-26T19:42:30", ""),
                     ("T1", "shengfucai", 512, "2026-12-26T19:43:13", "")]),
    "26190": (True, [("T1", "shengfucai", 486, "2026-12-29T18:14:24", ""),
                     ("T5", "shengfucai", 128, "2026-12-29T18:14:35", ""),
                     ("J", "jinqiucai", 256, "2026-12-29T18:14:54", ""),
                     ("T2", "renjiu", 324, "2026-12-29T18:15:15", ""),
                     ("T3", "renjiu", 324, "2026-12-29T18:15:27", ""),
                     ("T4", "renjiu", 192, "2026-12-29T18:15:37", "")]),
}


@pytest.mark.parametrize(("issue", "total", "free", "outside"), [
    ("26186", 1536, 768, {"T2", "J"}),
    ("26188", 1152, 640, {"T1"}),
    ("26189", 1536, 768, {"T1", "J"}),
    ("26190", 1710, 772, {"T1", "T5", "T3"}),
])
def test_the_last_four_issues_under_the_signed_reading(issue, total, free, outside):
    """能标的全标上，按出票先后放；四期里先后放与挑最大组合放进额度的钱一样多。"""
    tripped, rows = _FOUR[issue]
    slips = []
    for sid, channel, stake, at, registered in rows:
        slip = _slip(sid, stake, channel, issue=issue, at=at,
                     free=not (tripped and channel == "shengfucai"))
        slip.registered_at = registered
        slips.append(slip)
    book = fa._book(fa.Period(issue, issue), slips)
    assert (book.total, book.free_used) == (total, free)
    assert {x.slip.slip_id for x in book.items if not x.fits} == outside
    can = [s.stake_yuan for s in slips if s.free]
    assert free == max(sum(c) for n in range(len(can) + 1) for c in combinations(can, n)
                       if sum(c) <= fa.OLD_FREE_YUAN)


# ---------- 命令行 ----------

def test_cli_register_preview_and_free(root):
    run, data = CliRunner().invoke, ["--data-dir", str(root)]
    ticket = ["--channel", "renjiu", "--placed-at", "2026-12-31", "--issue", "27001",
              "--faces", _faces(256, 9, pads=5)]
    shown = run(app, ["betslip", "preview", *ticket, "--free", *data])
    assert shown.exit_code == 0 and "自由额度用了 ¥512／¥800" in shown.output
    done = run(app, ["betslip", "register", "--slip-id", "27001-T1", *ticket, "--free", *data])
    assert done.exit_code == 0 and _saved(root, "27001-T1").free
    off = run(app, ["betslip", "free", "--slip-id", "27001-T1", "--off", *data])
    assert off.exit_code == 0 and not _saved(root, "27001-T1").free


def _plan(root, *rows):
    path = root / "plan.json"
    path.write_text(json.dumps([{"label": f"P{i}", "channel": "renjiu", "placed_at": "2026-12-31",
                                 "issue": "27001", "faces": _faces(stake // 2, 9, pads=5),
                                 "free": free} for i, (stake, free) in enumerate(rows)]), "utf-8")
    return CliRunner().invoke(app, ["betslip", "preview-set", "--plan", str(path),
                                    "--data-dir", str(root)])


def test_preview_set_underwater_keeps_the_plan_order(root):
    _scoreboard(root, net=-8500)
    alone = _plan(root, (324, False), (128, False))
    assert alone.exit_code == 0 and "否决 0 张" in alone.output
    over = _plan(root, (324, False), (256, False))                      # 只有后一张放不下
    assert over.exit_code == 1 and "否决 1 张（P1）" in over.output


def test_preview_set_sees_the_line_crossed_inside_the_group(root):
    _scoreboard(root, net=-7700)
    out = _plan(root, (384, True), (128, True)).output                  # 第一张买完就到线
    assert "⛔水下" not in out.split("【P1】")[0] and "⛔水下" in out.split("【P1】")[1]


def test_preview_set_charges_the_overrun_to_the_later_regular_ticket(root):
    out = _plan(root, (256, False), (384, False), (512, True)).output   # 自由票先占 512
    first, second = out.split("【P1】")[0], out.split("【P1】")[1]
    assert "⛔刹车" not in first and "按期玩法合计 ≤¥1,024" in second.split("【P2】")[0]


# ---------- 页面 ----------

def test_the_money_block_shows_the_three_states(root):
    from nutmeg.decision.packet_steps import _money

    now = datetime.fromisoformat("2026-12-31T13:00:00+08:00")
    assert _money(fa.money_view(root, "26190", now=now)) == ""
    plain = _money(fa.money_view(root, "27001", now=now))
    assert "自由额度还剩 ¥800，常规票还能买 ¥1,024" in plain and "没有" in plain
    register_reviewed(_slip("27001-T1", 512, free=True), root)
    _braked(root)
    braked = _money(fa.money_view(root, "27001", now=now))
    assert "自由额度还剩 ¥288，常规票还能买 ¥288" in braked and "连续两期全灭" in braked
    assert "27001-T1 任九 ¥512·自由票" in braked
    _scoreboard(root, net=-8500)
    stopped = _money(fa.money_view(root, "27001", now=now))
    assert "已越线" in stopped and "这期还能买 ¥0" in stopped             # 越线前买的 ¥512 也占
    assert "进球彩、半全场只出纸面" in stopped
    assert "12 月预算" in plain and "所有玩法已花 ¥0／¥12,000" in plain


def test_buying_on_new_years_eve_shows_the_december_stop_too(root):
    from nutmeg.decision.packet_steps import _money

    _scoreboard(root, month="2026-12", net=-9000)
    view = fa.money_view(root, "27001",
                         now=datetime.fromisoformat("2026-12-31T18:00:00+08:00"))
    assert view["month"]["month"] == "2027-01" and view["buy_month"]["tripped"] is True
    page = _money(view)
    assert "今天下单算" in page and "这期还能买 ¥500" in page
    assert "1 月 1 日起下单按 1 月的净额重新看" in page
    assert "12 月预算" in page and "1 月剩余额度" in page
    assert "2027-01-01 起下单改按月池规则" in page


def test_the_budget_sentence_changes_only_from_27001():
    from nutmeg.decision.packet_front import caps_text

    assert "自由额度 ¥800" in caps_text("27001")
    assert caps_text("26190") == ("胜负彩一张 ≤¥512、任九 1–2 张合计 ≤¥512、一期最多 3 张合计 "
                                  "≤¥1,024，止损、刹车照旧，倍投也不越帽。")
