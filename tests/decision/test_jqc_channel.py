"""进球彩登记通道（P-08b2406b，Jun 2026-11-23 签）：按期登记、按官方一等奖结算，
注金与派奖进月净值与止损口径；不做预审否决，只入账。"""
import json
from datetime import date

import pytest
from typer.testing import CliRunner

from nutmeg.decision import bankroll
from nutmeg.decision.account import lane_ledger, pending_ledger
from nutmeg.decision.betslip import (
    BetslipError,
    load_slips,
    parse_goal_draw,
    parse_goal_faces_row,
    settle_jqc_slip,
)
from nutmeg.decision.precheck import build_slip, precheck, register_reviewed
from nutmeg.decision.retro_encoder import encode_jqc_issue
from nutmeg.interfaces.cli import app

runner = CliRunner()
_FACES = "13 13 13 23 02 13 3 12"        # 26242 实票：128 注 ¥256
_DRAW = "3＋ 0 3＋ 1 3＋ 3＋ 3＋ 2"        # 官方开奖串原样（全角加号）


def _slip(faces=_FACES, **kw):
    return build_slip(slip_id=kw.pop("slip_id", "26242-JQC1"), channel="jinqiucai",
                      placed_at="2026-11-22T16:05:38+08:00", faces=faces, issue="26242", **kw)


def test_goal_faces_row_needs_all_eight_slots_and_only_goal_symbols():
    assert parse_goal_faces_row("13 1,3+ 13 23 02 13 3＋ 12") == {
        "1": "13", "2": "13", "3": "13", "4": "23", "5": "02", "6": "13", "7": "3", "8": "12"}
    with pytest.raises(BetslipError, match="8"):
        parse_goal_faces_row("13 13 13 23 02 13 3")
    with pytest.raises(BetslipError, match="非法"):
        parse_goal_faces_row("13 13 13 23 02 13 3 14")
    assert parse_goal_draw(_DRAW) == ["3", "0", "3", "1", "3", "3", "3", "2"]


def test_a_jinqiucai_slip_counts_notes_and_keeps_its_own_issue_namespace():
    slip = _slip()
    assert (slip.notes, slip.stake_yuan) == (128, 256)
    assert slip.issue == "jqc-26242"          # 进球彩期号与胜负彩期号是两套编号，不能撞
    assert slip.hit_probability is None       # 没有市场价，不算 P


def test_settlement_pays_only_when_all_eight_slots_hit():
    miss = settle_jqc_slip(_slip(), _DRAW)                      # 第 2、4、5 格没中
    assert (miss.payout_yuan, miss.pnl_yuan, miss.won_legs) == (0.0, -256.0, 5)
    assert [d.split(" ")[1] for d in miss.detail if d.startswith("✗")] == ["2", "4", "5"]
    hit = _slip("13 0 13 1 3 3 3 2", multiplier=2)
    assert settle_jqc_slip(hit, _DRAW).payout_yuan is None      # 中了但没给官方奖金：不伪造
    assert settle_jqc_slip(hit, _DRAW, prize_per_note=44200.0).payout_yuan == 88400.0


def test_preview_and_registration_never_veto_but_the_stake_counts_as_pending(tmp_path):
    out = precheck(_slip(slip_id="preview"), tmp_path, log=False)
    assert out["stake"] == 256 and out["vetoed"] is False and out["brake_line"]
    done = register_reviewed(_slip(), tmp_path)
    assert "26242-JQC1" in done["summary"]
    saved = load_slips(tmp_path)[0]
    assert (saved.channel, saved.issue, saved.stake_yuan) == ("jinqiucai", "jqc-26242", 256)
    pend = pending_ledger(tmp_path, "2026-11")
    assert (pend["n"], pend["stake"]) == (1, 256.0)             # 没结账前按全损计进实质余量
    lanes = lane_ledger(tmp_path, "2026-11")                    # 有票才多出一条「进球彩」泳道
    assert lanes["进球彩"] == {"n": 1, "stake": 256.0, "payout": 0.0, "pending": 1}


def test_encoding_a_jqc_issue_puts_it_into_the_month_net(tmp_path):
    register_reviewed(_slip(), tmp_path)

    out = encode_jqc_issue(tmp_path, "26242", draw=_DRAW, prize_per_note=44200.0,
                           day="2026-11-22", now="2026-11-23T12:00:00+08:00")

    assert out == {"issue": "jqc-26242", "slips": 1, "net": -256.0}
    ticket = json.loads((tmp_path / "scoreboard.json").read_text("utf-8"))["tickets"]["jqc-26242"]
    assert (ticket["stake"], ticket["payout"], ticket["net"]) == (256, 0.0, -256.0)
    assert ticket["slips"][0]["id"] == "26242-JQC1" and ticket["day"] == "2026-11-22"
    month = bankroll.month_net(tmp_path, "2026-11")
    assert month["net"] == -256.0 and ("jqc-26242", -256.0) in month["entries"]
    assert pending_ledger(tmp_path, "2026-11")["n"] == 0
    assert bankroll.brake_state(tmp_path, date(2026, 11, 23))["room"] == 8000 - 256
    # 连续全灭的期级刹车只数胜负彩/任九的期，进球彩不进这条计数
    assert bankroll.issue_brake(tmp_path, "26169") is None


def test_cli_registers_and_encodes_a_jinqiucai_ticket(tmp_path):
    r = runner.invoke(app, ["betslip", "register", "--slip-id", "26242-JQC1", "--channel",
                            "jinqiucai", "--placed-at", "2026-11-22", "--issue", "26242",
                            "--faces", _FACES, "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "进球彩" in r.output and "¥256" in r.output
    r = runner.invoke(app, ["retro", "encode", "--jqc-issue", "26242", "--jqc-draw", _DRAW,
                            "--jqc-day", "2026-11-22", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert json.loads(r.stdout.strip().splitlines()[-1])["jqc"]["net"] == -256.0


def test_fetch_jqc_official_reads_the_draw_the_sale_day_and_the_first_prize():
    from nutmeg.decision.zucai_official import fetch_jqc_official

    urls = []

    def fetcher(url):
        urls.append(url)
        return {"value": {"list": [{
            "lotteryDrawNum": "26242", "lotteryDrawResult": _DRAW,
            "lotterySaleEndtime": "2026-11-22 20:30:00", "lotteryDrawTime": "2026-11-23",
            "prizeLevelList": [{"prizeLevel": "一等奖", "stakeCount": "58",
                                "stakeAmount": "44,200"}]}]}}

    got = fetch_jqc_official("26242", fetcher=fetcher)
    assert "gameNo=94" in urls[0]
    assert got == {"issue": "26242", "draw": _DRAW, "day": "2026-11-22",
                   "prize_per_note": 44200.0, "stake_count": 58}
    assert fetch_jqc_official("26243", fetcher=fetcher) is None


def test_month_report_lists_jinqiucai_apart_from_zucai(tmp_path):
    from nutmeg.decision.account import month_report, render_month

    register_reviewed(_slip(), tmp_path)
    encode_jqc_issue(tmp_path, "26242", draw=_DRAW, day="2026-11-22")

    report = month_report(tmp_path, "2026-11")

    assert report["by_channel"] == {"jczq": 0.0, "zucai": 0.0, "jinqiucai": -256.0}
    assert "进球彩 -256" in render_month(report)


def test_a_jinqiucai_slip_hangs_on_its_own_thread_not_on_a_zucai_issue():
    from nutmeg.agent.cards import _parent
    from nutmeg.agent.emitters import slip_thread

    assert slip_thread("jqc-26242", "2026-11-22") == "jqc:26242"
    assert _parent("jqc-26242", "2026-11-22") == ("jqc:26242", "进球彩 26242")
    assert _parent("26168", "2026-11-22") == ("zucai:26168", "足彩 26168")
    assert _parent("", "2026-11-22") == ("jczq:2026-11-22", "竞彩 2026-11-22")
