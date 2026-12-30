"""6 场半全场登记通道（Jun 2026-12-30「做，先核开奖数据从哪取」）：照进球彩的做法只入账。

开奖串、单注奖金都是官方历史页（gameNo=98）的真数：26264 有 1 注中，26153 第 5 场作废（`* *`）。"""
import json
from datetime import date

import pytest
from typer.testing import CliRunner

from nutmeg.decision import bankroll, bqc_insale
from nutmeg.decision import free_allowance as fa
from nutmeg.decision.account import (
    free_ledger,
    lane_ledger,
    month_report,
    pending_ledger,
    render_month,
    vetoed_ledger,
)
from nutmeg.decision.betslip import (
    BetslipError,
    load_slips,
    parse_half_full_draw,
    parse_half_full_row,
    settle_bqc_slip,
)
from nutmeg.decision.bj_time import aware
from nutmeg.decision.precheck import build_slip, precheck, register_reviewed
from nutmeg.decision.retro_encoder import encode_bqc_issue
from nutmeg.interfaces.cli import app

run = CliRunner().invoke
_DRAW = "0 0 1 1 1 1 1 1 0 0 1 0"                      # 26264，一等奖 1 注 ¥316,624
_VOID = "0 1 3 3 1 1 3 3 * * 3 1"                      # 26153，第 5 场作废
_MISS = "10 0 | 10 0 | 13 3 | 13 31 | 10 0 | 0 0"      # 64 注 ¥128


def _slip(faces=_MISS, *, sid="26264-BQC1", issue="26264", at="2026-12-29T20:00:00+08:00", **kw):
    return build_slip(slip_id=sid, channel="banquanchang", placed_at=at, faces=faces,
                      issue=issue, **kw)


# ---------- 票面与注数 ----------

def test_the_row_needs_twelve_cells_of_310():
    assert parse_half_full_row(_MISS)["1"] == "10" and parse_half_full_row(_MISS)["12"] == "0"
    for bad, why in (("10 0 10 0 13 3 13 31 10 0 0", "12 格"), ("10 0 " * 5 + "2 0", "非法"),
                     ("10 0 " * 5 + "* 0", "第 11 格没选")):
        with pytest.raises(BetslipError, match=why):
            parse_half_full_row(bad)
    for bad in ("0 0 1", "0 0 1 1 1 1 1 1 0 0 1 2", "0 0 1 1 1 1 1 1 0 0 1 31"):
        with pytest.raises(BetslipError, match="开奖串"):
            parse_half_full_draw(bad)


def test_notes_multiply_over_the_twelve_cells_and_the_issue_has_its_own_namespace():
    slip = _slip(multiplier=2)
    assert (slip.notes, slip.stake_yuan, slip.issue) == (64, 256, "bqc-26264")
    assert slip.hit_probability is None
    assert _slip(issue="bqc-26264").issue == "bqc-26264"


# ---------- 结算 ----------

def test_only_all_twelve_cells_win_and_a_missing_prize_stays_open():
    miss = settle_bqc_slip(_slip(), _DRAW, prize_per_note=316624.0)
    assert (miss.payout_yuan, miss.pnl_yuan, miss.won_legs) == (0.0, -128.0, 9)
    assert [d.split(" ")[1] for d in miss.detail if d.startswith("✗")] == ["4", "6", "11"]
    hit = _slip("01 0 1 1 1 1 1 1 0 0 1 03", multiplier=2)
    assert settle_bqc_slip(hit, _DRAW).payout_yuan is None          # 中了但没给官方单注：不伪造
    done = settle_bqc_slip(hit, _DRAW, prize_per_note=316624.0)
    assert (done.combos_won, done.payout_yuan) == (1, 633248.0)     # 复式只中一注，× 2 倍


def test_a_void_match_makes_every_choice_in_it_a_winner():
    slip = _slip("0 1 3 3 1 1 3 3 31 310 3 1", issue="26153")       # 作废场两格选了 2 × 3 个
    done = settle_bqc_slip(slip, _VOID, prize_per_note=1000.0)
    assert (slip.notes, done.combos_won, done.payout_yuan) == (6, 6, 6000.0)
    # 上半场踢完才中断：半场照实际、全场任选都算中（规则第十三条第 5 款）
    half = settle_bqc_slip(slip, "0 1 3 3 1 1 3 3 1 * 3 1", prize_per_note=1000.0)
    assert half.combos_won == 3
    dead = _slip("3 1 3 3 1 1 3 3 31 310 3 1", issue="26153")
    assert settle_bqc_slip(dead, _VOID, prize_per_note=1000.0).payout_yuan == 0.0


# ---------- 登记 → 记账 ----------

def test_registration_is_ledger_only_and_the_stake_is_pending(tmp_path):
    out = precheck(_slip(sid="preview"), tmp_path, log=False)
    assert out["vetoed"] is False and out["review_lines"] == [
        "半全场只入账：不做预审否决，注金进月净值与止损口径"]
    done = register_reviewed(_slip(), tmp_path)
    assert "半全场 64 注" in done["summary"] and "半全场只入账" in done["lines"][0]
    assert load_slips(tmp_path)[0].issue == "bqc-26264"
    assert pending_ledger(tmp_path, "2026-12")["stake"] == 128.0
    assert lane_ledger(tmp_path, "2026-12")["半全场"]["pending"] == 1


def test_encoding_puts_the_issue_into_the_month_net_and_nowhere_else(tmp_path):
    from nutmeg.decision import preview_coverage
    from nutmeg.gym.verify import verify_real
    from nutmeg.interfaces.decision_web_ledger import _tickets

    register_reviewed(_slip(), tmp_path)
    out = encode_bqc_issue(tmp_path, "26264", draw=_DRAW, day="2026-12-29", prize_per_note=316624.0)
    assert out == {"issue": "bqc-26264", "slips": 1, "net": -128.0}
    row = json.loads((tmp_path / "scoreboard.json").read_text("utf-8"))["tickets"]["bqc-26264"]
    assert row["slips"][0]["result"] == "9/12 格，错 4、6、11" and row["channel"] == "banquanchang"
    assert bankroll.month_net(tmp_path, "2026-12")["net"] == -128.0
    assert bankroll.brake_state(tmp_path, date(2026, 12, 30))["room"] == 8000 - 128
    assert pending_ledger(tmp_path, "2026-12")["n"] == 0
    report = month_report(tmp_path, "2026-12")
    assert report["by_channel"] == {"jczq": 0.0, "zucai": 0.0, "banquanchang": -128.0}
    assert "半全场 -128" in render_month(report)
    # 不审票、不进回放对账、不混进足彩期
    assert preview_coverage.month(tmp_path, "2026-12")["n"] == 0
    assert vetoed_ledger(tmp_path, "2026-12")["unrecorded"] == 0
    assert verify_real(tmp_path)["period_scoreboard_total"] == 0
    issues, _, jqc, bqc = _tickets(tmp_path, "2026-12")
    assert (issues, jqc, [x["issue"] for x in bqc]) == ([], [], ["bqc-26264"])


def test_unsettled_tickets_are_listed_until_the_prize_is_in(tmp_path):
    from nutmeg.decision.iteration_loop import bqc_unsettled

    register_reviewed(_slip("0 0 1 1 1 1 1 1 0 0 1 0"), tmp_path)
    assert bqc_unsettled(tmp_path) == ["26264-BQC1"]
    encode_bqc_issue(tmp_path, "26264", draw=_DRAW, day="2026-12-29")     # 中了，单注还没到
    assert bqc_unsettled(tmp_path) == ["26264-BQC1"]
    assert pending_ledger(tmp_path, "2026-12")["n"] == 1
    encode_bqc_issue(tmp_path, "26264", draw=_DRAW, day="2026-12-29", prize_per_note=316624.0)
    assert bqc_unsettled(tmp_path) == []
    assert bankroll.month_net(tmp_path, "2026-12")["net"] == 316622.0


def test_the_ticket_hangs_on_its_own_thread():
    from nutmeg.agent.cards import _parent

    assert _parent("bqc-27001", "2027-01-01") == ("bqc:27001", "半全场 27001")
    assert _parent("jqc-27001", "2027-01-01") == ("jqc:27001", "进球彩 27001")
    assert _parent("27001", "2027-01-01") == ("zucai:27001", "足彩 27001")


# ---------- 官方开奖 ----------

def _official(count="1", amount="316,624"):
    return {"value": {"list": [{
        "lotteryDrawNum": "26264", "lotteryDrawResult": _DRAW,
        "lotterySaleEndtime": "2026-12-29 22:00:00", "lotteryDrawTime": "2026-12-30",
        "prizeLevelList": [{"prizeLevel": "一等奖", "stakeCount": count, "stakeAmount": amount}]}]}}


def test_the_official_feed_is_game_98():
    from nutmeg.decision.zucai_official import fetch_bqc_official

    urls = []
    got = fetch_bqc_official("26264", fetcher=lambda url: urls.append(url) or _official())
    assert "gameNo=98" in urls[0]
    assert got == {"issue": "26264", "draw": _DRAW, "day": "2026-12-29",
                   "prize_per_note": 316624.0, "stake_count": 1}
    assert fetch_bqc_official("26265", fetcher=lambda url: _official()) is None
    # 官方单注写 0：不当成「中了派 0 元」
    zero = fetch_bqc_official("26264", fetcher=lambda url: _official("0", "0"))
    assert zero["prize_per_note"] is None


def test_cli_registers_and_settles_from_the_official_draw(tmp_path, monkeypatch):
    from nutmeg.decision import zucai_official

    data = ["--data-dir", str(tmp_path)]
    done = run(app, ["betslip", "register", "--slip-id", "26264-BQC1", "--channel",
                     "banquanchang", "--placed-at", "2026-12-29", "--issue", "26264",
                     "--faces", _MISS, *data])
    assert done.exit_code == 0 and "半全场 64 注 × 1 倍 = ¥128" in done.output
    monkeypatch.setattr(zucai_official, "fetch_history", lambda **kw: _official())
    settled = run(app, ["retro", "encode", "--bqc-issue", "bqc-26264", *data])
    assert json.loads(settled.stdout.strip().splitlines()[-1])["bqc"]["net"] == -128.0
    early = run(app, ["retro", "encode", "--bqc-issue", "26265", *data])
    assert json.loads(early.stdout.strip().splitlines()[-1])["bqc"]["status"] == "no_official_draw"


def test_betslip_settle_does_not_read_a_legless_ticket_as_a_win(tmp_path):
    register_reviewed(_slip(), tmp_path)
    (tmp_path / "r.json").write_text("{}", "utf-8")
    out = run(app, ["betslip", "settle", "--results-file", str(tmp_path / "r.json"),
                    "--prize-per-note", "1000", "--data-dir", str(tmp_path)])
    assert "--bqc-issue" in out.output and "派奖 ¥0" in out.output


# ---------- 在售页 ----------

def _page(rows=6):
    teams = [("水晶宫", "伯恩茅斯"), ("富勒姆", "阿森纳"), ("曼联", "桑德兰"),
             ("纽卡斯尔联", "诺丁汉森林"), ("阿斯顿维拉", "利物浦"), ("伊普斯维奇", "切尔西")]
    body = "".join(
        f'''<tr data-vs="{h},{a} 半"><td rowspan="2">{i}</td>
        <td rowspan="2" class="league"><a href="#">英超</a></td>
        <td rowspan="2"><span class="eng">01-02 0{i + 2}:10</span></td><td>半场</td></tr>'''
        for i, (h, a) in enumerate(teams[:rows], 1))
    return ('<a href="?lotid=15&expect=19123">当前期19123期</a>'
            '<a href="//trade.500.com/zc6/index.php?expect=27001" title="x">选号投注</a>'
            "截止时间： 2027-01-01 22:00:00" + body)


def test_the_sale_page_gives_the_real_issue_and_six_matches():
    page = bqc_insale.parse_page(_page(), today=date(2026, 12, 31))
    assert (page["issue"], page["sale_end"]) == ("27001", "2027-01-01 22:00")   # 不是页首的 19123
    assert page["matches"][0] == {"no": 1, "league": "英超", "home": "水晶宫", "away": "伯恩茅斯",
                                  "kickoff": "2027-01-02 03:10"}                # 跨年照补年份
    assert bqc_insale.parse_page(_page(rows=5), today=date(2026, 12, 31)) is None


# ---------- 自由额度与本期合计（12-31 下单，旧规则；1 月起的在 test_month_pool） ----------

@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(fa, "_now", lambda: aware("2027-01-01 13:00"))
    (tmp_path / "zucai").mkdir()
    (tmp_path / "zucai" / "27001-issue.json").write_text(json.dumps({
        "issue": "27001", "sale_deadline": "2027-01-01 20:00",
        "matches": [{"match_no": n, "kickoff_bj": "2027-01-01 20:30"} for n in range(1, 15)]}),
        "utf-8")
    bqc_insale.save(tmp_path, {**bqc_insale.parse_page(_page(), today=date(2026, 12, 31)),
                               "issue": "27009"})
    (tmp_path / "scoreboard.json").write_text('{"tickets": {}}', "utf-8")
    return tmp_path


def _bqc(sid="27009-BQC1", *, issue="27009", at="2026-12-31T12:30:00+08:00", **kw):
    return _slip(sid=sid, issue=issue, at=at, **kw)


def _renjiu(sid="27001-T1", **kw):
    fair = {str(i): {"home": 0.5, "draw": 0.3, "away": 0.2} for i in range(1, 15)}
    return build_slip(slip_id=sid, channel="renjiu", placed_at="2026-12-31T12:00:00+08:00",
                      faces="31 " * 6 + "3 " * 3 + "* " * 5, issue="27001", fair=fair, **kw)


def test_a_registered_ticket_counts_in_the_issue_that_closes_the_same_day(root):
    early = _bqc(at="2026-12-30T12:00:00+08:00", free=True)          # 提前两天买：按停售日归期
    assert fa.period_of(early, root).key == "27001"
    done = register_reviewed(early, root)
    book = fa.books(root)["27001"]
    assert (book.free_used, book.total) == (128, 128)
    assert any("¥128／¥800" in x for x in done["lines"])
    split = free_ledger(root, "2026-12")
    assert (split["free"]["stake"], split["bqc"]) == (128, 0)        # 登记的票进净额，不算备注


def test_an_unknown_sale_day_falls_back_to_the_purchase_day_and_says_so(root):
    done = register_reviewed(_bqc("27010-BQC1", issue="27010", at="2027-01-03"), root)
    assert fa.books(root)["day-2027-01-03"].total == 128
    assert any("停售日没查到" in x for x in done["lines"])


def test_the_free_mark_closes_at_the_first_kickoff_of_the_six(root, monkeypatch):
    monkeypatch.setattr(fa, "_now", lambda: aware("2027-01-02 03:10"))
    with pytest.raises(BetslipError, match="01-02 03:10"):
        register_reviewed(_bqc(free=True), root)


def test_the_period_total_vetoes_but_never_blocks_registration(root):
    register_reviewed(_renjiu(note="BQC:900"), root)
    out = precheck(_bqc(sid="preview"), root, log=False)
    assert out["vetoed"] is True and "按期玩法合计" in out["discipline"][0]
    assert any("按期玩法合计" in x for x in register_reviewed(_bqc(), root)["lines"])


@pytest.mark.parametrize(("note", "total", "free_used"), [
    ("BQC:128", 256, 0),                    # 备注与登记同额：同一张，只算一次
    ("BQC自由:128", 256, 0),                 # 标记以登记的票为准
    ("BQC:64", 320, 0),                     # 金额对不上：当成另一张
    ("BQC:128 BQC自由:128", 384, 128),       # 两条备注、一张登记：先对上标记相同的那条
])
def test_a_noted_ticket_that_gets_registered_is_not_counted_twice(root, note, total, free_used):
    register_reviewed(_renjiu(note=note), root)
    done = register_reviewed(_bqc(), root)
    book = fa.books(root)["27001"]
    assert (book.total, book.free_used) == (total, free_used)
    text = "\n".join(done["lines"])
    assert ("同一笔" in text) is ("128" in note) and ("另一张照计" in text) is (total > 256)


def test_one_note_may_be_the_sum_of_two_registered_tickets(root):
    register_reviewed(_renjiu(note="BQC:256"), root)
    register_reviewed(_bqc(), root)
    assert fa.books(root)["27001"].total == 128 + 256 + 128          # 只登记了一张：还对不上
    register_reviewed(_bqc("27009-BQC2"), root)
    assert fa.books(root)["27001"].total == 128 + 256


def test_a_note_alone_still_counts_as_before(root):
    register_reviewed(_renjiu(note="BQC自由:128"), root)
    book = fa.books(root)["27001"]
    assert (book.free_used, book.total) == (128, 256)
    assert fa.month_split(root, "2026-12")["bqc"] == 128
    assert [x["channel"] for x in fa.money_view(root, "27001")["bought"]] == ["任九", "半全场"]
