"""月池规则（宪法 §4，Jun 2026-12-31 签）：2027-01-01 起**下单**的票。

旧规则的用例在 test_free_allowance。"""
import json
from datetime import datetime

import pytest
from typer.testing import CliRunner

from nutmeg.decision import bankroll
from nutmeg.decision import free_allowance as fa
from nutmeg.decision.account import (
    budget_text,
    free_ledger,
    month_budget,
    month_report,
    render_month,
    vetoed_ledger,
)
from nutmeg.decision.betslip import BetslipError, load_slips
from nutmeg.decision.bj_time import aware
from nutmeg.decision.precheck import precheck, register_reviewed, set_free
from nutmeg.interfaces.cli import app
from tests.decision.test_free_allowance import (
    _faces,
    _issue_file,
    _jczq,
    _paper,
    _saved,
    _scoreboard,
)
from tests.decision.test_free_allowance import _slip as _any_slip

_NEW = "2027-01-01T12:00:00+08:00"


def _slip(sid, stake, channel="renjiu", *, at=_NEW, **kw):
    return _any_slip(sid, stake, channel, at=at, **kw)


def _new_jczq(sid="20270102-J1", **kw):
    slip = _jczq(**kw)
    slip.slip_id, slip.placed_at = sid, "2027-01-02"
    return slip


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(fa, "_now", lambda: aware("2027-01-01 13:00"))
    _issue_file(tmp_path, "27001", "2027-01-01 20:00", "2027-01-01 20:30")
    _paper(tmp_path, "27001", "2027-01-01 22:00", "2027-01-01 23:00")
    _scoreboard(tmp_path)
    return tmp_path


def _pool(root, net, **kw):
    _scoreboard(root, month="2027-01", net=net, **kw)


_WIPED = {"26189": {"stake": 256, "payout": 0, "net": -256},
          "26190": {"stake": 256, "payout": 0, "net": -256}}


# ---------- 哪条线 ----------

def test_the_rule_follows_the_day_of_purchase():
    assert [bankroll.pool_rules(d) for d in ("2026-12-31T23:59:59+08:00", "2026-12", "", "preview",
                                             "2027-01-01", "2027-01")] == [False] * 4 + [True] * 2
    assert (bankroll.month_line("2026-12-31"), bankroll.month_line("2027-01-01")) == (8000, 15000)
    assert bankroll.stop_loss_on("2026-12-31") == 8000
    assert bankroll.stop_loss_on("2027-01-01") == bankroll.MONTHLY_STOP_LOSS_YUAN


def test_new_years_eve_purchases_of_27001_stay_on_the_old_rules(root):
    old = _slip("27001-T1", 512, at="2026-12-31T20:00:00+08:00")
    out = precheck(old, root, log=False)
    assert out["free"] is False and out["display_only"] is False        # 没标就是常规票
    assert any("／¥800" in x for x in out["review_lines"])
    _scoreboard(root, month="2026-12", net=-9000)
    assert any("≤¥500" in x for x in precheck(old, root, log=False)["discipline"])
    # 12 月的净额不带进 1 月
    assert precheck(_slip("p", 256), root, log=False)["brake_line"].count("月池 ¥15,000") == 1


# ---------- 一期上限与自由票 ----------

def test_the_signed_three_tickets_are_free_and_only_shown(root):
    """任九 ¥256 级一张＋大奖形两张：互相共用单选、还在刹车期，照样不拦、不记破例。"""
    _pool(root, 0, tickets=_WIPED)
    for sid, stake, channel in (("27001-T1", 216, "renjiu"), ("27001-T2", 384, "shengfucai"),
                                ("27001-T3", 384, "shengfucai")):
        out = precheck(_slip(sid, stake, channel), root, log=False)
        assert out["free"] and out["display_only"] and out["vetoed"] is False
        assert not any(x.startswith("⛔") for x in
                       [*out["review_lines"], *out["discipline"], *out["pact_lines"]])
        assert not any(v["level"] == "veto" for v in out["verdicts"])
        done = register_reviewed(_slip(sid, stake, channel), root)
        assert not any(x.startswith("⛔") for x in done["lines"])
    review = _saved(root, "27001-T3").diagnosis["review"]
    assert (review["vetoed"], review["codes"], review["display_only"]) == (False, [], True)
    assert review["shown"]["vetoed"] is True
    assert {"V2", "BRAKE", "TWOCAP", "COEXCL"} <= set(review["shown"]["codes"])
    assert any("只显示｜" in x and "共享裸单" in x for x in done["lines"])
    book = fa.books(root)["27001"]
    assert (book.used(True), book.left(True), book.left(False)) == (984, 16, 500)
    assert vetoed_ledger(root, "2027-01")["n"] == 0
    assert _saved(root, "27001-T1").free and _saved(root, "27001-T1").free_at


def test_the_two_shares_do_not_lend_to_each_other(root):
    register_reviewed(_slip("27001-T1", 512), root)
    register_reviewed(_slip("27001-T2", 486, "shengfucai"), root)
    over = precheck(_slip("27001-T3", 128), root, log=False)            # 998 + 128 > 1,000
    assert over["free"] is False and over["vetoed"] is True
    assert any("⛔本期上限" in x and "已占 ¥998" in x for x in over["discipline"])
    goals = precheck(_slip("J", 486, "jinqiucai"), root, log=False)     # 另一份还是满的
    assert goals["free"] and goals["vetoed"] is False
    assert precheck(_slip("J", 512, "jinqiucai"), root, log=False)["vetoed"] is True


def test_an_over_cap_ticket_is_a_whole_exception_and_does_not_use_the_share(root):
    register_reviewed(_slip("27001-T1", 768), root)
    register_reviewed(_slip("27001-T2", 512, "shengfucai"), root)
    saved = _saved(root, "27001-T2")
    assert saved.free is False and saved.diagnosis["review"]["vetoed"] is True
    assert "BRAKE" in saved.diagnosis["review"]["codes"]
    register_reviewed(_slip("27001-T3", 216), root)                     # 后面放得下的不受影响
    assert _saved(root, "27001-T3").free is True
    ledger = free_ledger(root, "2027-01")
    assert ledger["broke"] == [("27001-T2", "胜负彩", 512)] and ledger["over"] == []
    assert (ledger["free"]["n"], ledger["regular"]["n"]) == (2, 1)
    assert vetoed_ledger(root, "2027-01")["n"] == 1


def test_the_brake_is_quoted_on_over_cap_tickets_without_the_standing_caps(root):
    standing = {"precommit-standing": {"standing": {
        "from_issue": "26187", "slip_yuan": 512, "issue_yuan": 1024}}}
    _pool(root, 0, tickets=_WIPED, adjudications=standing)
    register_reviewed(_slip("27001-T1", 972), root)
    (line,) = [x for x in precheck(_slip("p", 128), root, log=False)["discipline"]
               if "本期上限" in x]
    assert "连续两期全灭" in line and "≤¥800" in line and "standing" not in line
    # 记分牌里那条 512／1,024 仍是分析链主形的预算
    from nutmeg.decision.final_reconcile import caps

    _pool(root, 0, adjudications=standing)
    assert (caps(root, "27001")["slip_yuan"], caps(root, "27001")["issue_yuan"]) == (512, 1024)


def test_the_verdict_is_fixed_at_registration(root):
    register_reviewed(_slip("27001-T1", 768), root)
    register_reviewed(_slip("27001-T2", 512, "shengfucai"), root)       # 放不下
    # 补登一张更早出的：已登记的先占，不把 T1 挤成破例
    early = _slip("27001-T3", 512, at="2027-01-01T09:00:00+08:00")
    register_reviewed(early, root)
    assert [(s.slip_id, s.free) for s in load_slips(root)] == [
        ("27001-T1", True), ("27001-T2", False), ("27001-T3", False)]
    register_reviewed(_slip("27001-T1", 768, scheme_no="A1"), root)     # 补方案号，照当时定的
    assert _saved(root, "27001-T1").free is True
    register_reviewed(_slip("27001-T2", 128, "shengfucai"), root)       # 换了一张更小的：重新判
    assert _saved(root, "27001-T2").free is True


def test_half_full_shares_the_goal_ticket_cap(root):
    """旧的备注写法照认：和进球彩同一份 ¥500，不占任九和胜负彩那份。"""
    register_reviewed(_slip("27001-T1", 216, note="BQC:128"), root)
    book = fa.books(root)["27001"]
    assert (book.used(True), book.used(False), book.total) == (216, 128, 344)
    assert precheck(_slip("J", 256, "jinqiucai"), root, log=False)["free"] is True
    assert precheck(_slip("J", 384, "jinqiucai"), root, log=False)["free"] is False


def test_marks_are_neither_needed_nor_changeable(root):
    register_reviewed(_slip("27001-T1", 512, free=True), root)          # 带了也没事
    with pytest.raises(BetslipError, match="自动算"):
        set_free(root, "27001-T1", on=False)
    with pytest.raises(BetslipError, match="竞彩按天买"):
        register_reviewed(_new_jczq(free=True), root)
    register_reviewed(_slip("27001-B1", 256, trial=True), root)
    assert _saved(root, "27001-B1").free is False
    assert fa.books(root)["27001"].total == 512


def test_eve_and_new_year_tickets_share_one_period(root):
    register_reviewed(_slip("27001-T1", 512, at="2026-12-31T20:00:00+08:00"), root)
    assert precheck(_slip("p", 486), root, log=False)["free"] is True   # 512 + 486 ≤ 1,000
    assert precheck(_slip("p", 512), root, log=False)["free"] is False
    assert _saved(root, "27001-T1").diagnosis["review"].get("display_only") is None


# ---------- 月池用完 ----------

def test_the_pool_runs_out_at_15000_with_pending_at_full_loss(root):
    _pool(root, -14999)
    assert precheck(_slip("p", 972), root, log=False)["free"] is True
    _pool(root, -14500)
    register_reviewed(_slip("27001-T1", 512), root)                     # 待结按全损：−15,012
    out = precheck(_slip("27001-T2", 256), root, log=False)             # 用完前买的也占 ¥750
    assert out["free"] is False and any("还能买 ¥238" in x for x in out["discipline"])
    assert out["brake_line"].startswith("⛔") and "≤¥750" in out["brake_line"]
    assert precheck(_slip("27001-T2", 216), root, log=False)["vetoed"] is False


def test_after_the_pool_only_the_two_main_plays_up_to_750(root):
    _pool(root, -15000)
    three = [("27001-T1", 216, "renjiu"), ("27001-T2", 256, "shengfucai"),
             ("27001-T3", 256, "shengfucai")]
    for row in three:                                                   # 稿里那三张：¥728
        register_reviewed(_slip(*row), root)
        assert _saved(root, row[0]).free and _saved(root, row[0]).underwater
    goals = precheck(_slip("J", 64, "jinqiucai"), root, log=False)
    assert goals["vetoed"] and any("只出纸面" in x for x in goals["discipline"])
    over = register_reviewed(_slip("27001-T4", 24), root)
    assert any("⛔月池已用完" in x for x in over["lines"])
    assert "STOP" in _saved(root, "27001-T4").diagnosis["review"]["codes"]


def test_jczq_stops_and_is_listed_as_an_exception(root):
    calm = precheck(_new_jczq(), root, log=False)
    assert calm["vetoed"] is False and any("剩余额度" in x for x in calm["reminders"])
    _pool(root, -15500)
    out = precheck(_new_jczq(), root, log=False)
    assert out["vetoed"] and any("竞彩停到月底" in x for x in out["discipline"])
    register_reviewed(_new_jczq(), root)                                # 登记是事实，不拦
    saved = _saved(root, "20270102-J1")
    assert saved.underwater and saved.diagnosis["review"]["codes"].count("STOP") == 1
    assert free_ledger(root, "2027-01")["broke"] == [("20270102-J1", "竞彩", 100)]


def test_a_win_refills_the_pool(root):
    _pool(root, -15500)
    register_reviewed(_slip("27001-T1", 512), root)
    _pool(root, -9000)
    assert precheck(_slip("p", 486), root, log=False)["free"] is True   # 512 + 486，恢复 ¥1,000
    assert _saved(root, "27001-T1").underwater is True                  # 登记过的不改


# ---------- 剩余额度 ----------

def _six_left(root):
    """1 月还有 6 期没停售（期次文件都在），近 28 天没有别的期。"""
    for n in range(1, 7):
        _issue_file(root, f"2700{n}", f"2027-01-{25 + n} 20:00", f"2027-01-{25 + n} 20:30")
    return aware("2027-01-26 12:00")


def test_surplus_is_the_pool_minus_1000_per_remaining_issue(root):
    now = _six_left(root)
    _pool(root, -4000)
    got = month_budget(root, "2027-01", now=now)
    assert (got["room"], got["issues_left"], got["keep"], got["surplus"]) == (11000, 6, 6000, 5000)
    assert "剩余额度 ¥5,000：可以买进球彩和半全场" in budget_text(got)
    # 本期任九和胜负彩买完，净额少了 ¥984，留给它们的也少 ¥984：剩余额度不变
    register_reviewed(_slip("27001-T1", 216, at="2027-01-26 12:00"), root)
    register_reviewed(_slip("27001-T2", 384, "shengfucai", at="2027-01-26 12:00"), root)
    register_reviewed(_slip("27001-T3", 384, "shengfucai", at="2027-01-26 12:00"), root)
    after = month_budget(root, "2027-01", now=now)
    assert (after["room"], after["keep"], after["surplus"]) == (10016, 5016, 5000)
    _pool(root, -10000)
    short = month_budget(root, "2027-01", now=now)
    assert short["surplus"] == -1000
    assert "剩余额度 −¥1,000：先只买任九和胜负彩" in budget_text(short)
    # 没有剩余额度照样买进球彩：只报数，不拦、不记破例
    out = precheck(_slip("J", 64, "jinqiucai", at="2027-01-26 12:00"), root, log=False)
    assert out["vetoed"] is False


# ---------- 账房、页面、命令行 ----------

def test_the_january_account_page(root):
    _pool(root, -3000)
    register_reviewed(_slip("27001-T1", 216), root)
    text = render_month(month_report(root, "2027-01", with_draft=False, with_rule_v3=False))
    assert "｜月池 ¥15,000｜还剩 ¥11,784" in text and "止损线" not in text
    assert "**月池与剩余额度**（只报数，不拦）" in text and "配速目标" not in text
    assert "**自由额度**（按期玩法，一期上限之内自动算）" in text
    assert "实购 1 张，开球前审过" in text                                 # 照审的票算进预审分母
    _pool(root, -16000)
    spent = render_month(month_report(root, "2027-01", with_draft=False, with_rule_v3=False))
    assert "⛔池子已用完，超 ¥1,216" in spent and "竞彩停到月底" in spent


def test_the_money_block(root):
    from nutmeg.decision.packet_front import caps_text
    from nutmeg.decision.packet_steps import _money

    now = datetime.fromisoformat("2027-01-01T13:00:00+08:00")
    register_reviewed(_slip("27001-T1", 216), root)
    page = _money(fa.money_view(root, "27001", now=now))
    assert "任九和胜负彩还能买 ¥784；进球彩和半全场还能买 ¥500" in page
    assert "月池 ¥15,000，还有 ¥14,784" in page and "¥216／¥1,500" in page
    _pool(root, -15000)
    page = _money(fa.money_view(root, "27001", now=now))
    assert "这期还能买 ¥534" in page and "竞彩停到月底" in page
    assert "≤¥1,000" in caps_text("27002") and "旧规则" not in caps_text("27002")


def test_the_registration_block_shows_what_is_left(root):
    view = fa.water_view(_slip("p", 216), root)
    assert view["fits"] and "任九和胜负彩用了 ¥216／¥1,000，剩 ¥784" in view["text"]
    over = fa.water_view(_slip("p", 1024), root)
    assert over["fits"] is False and "整张记破例" in over["text"]
    assert fa.water_view(_slip("p", 216, at="2026-12-31"), root) is None


def test_preview_set_passes_the_signed_group(root):
    plan = root / "plan.json"

    def run(*rows):
        plan.write_text(json.dumps([
            {"label": f"P{i}", "channel": channel, "placed_at": "2027-01-01", "issue": "27001",
             "faces": _faces(stake // 2, 9, pads=5) if channel == "renjiu"
             else _faces(stake // 2, 14)} for i, (channel, stake) in enumerate(rows)]), "utf-8")
        return CliRunner().invoke(app, ["betslip", "preview-set", "--plan", str(plan),
                                        "--data-dir", str(root)])

    signed = (("renjiu", 216), ("shengfucai", 384), ("shengfucai", 384))
    good = run(*signed)
    assert good.exit_code == 0 and "否决 0 张" in good.output, good.output
    bad = run(*signed, ("renjiu", 128))
    assert bad.exit_code == 1 and "否决 1 张（P3）" in bad.output
