import json
from datetime import date
from pathlib import Path

from nutmeg.decision.bankroll import (
    MONTHLY_STOP_LOSS_YUAN,
    OLD_STOP_LOSS_YUAN,
    brake_state,
    month_net,
    status_line,
    ticket_month,
)


def _data(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    (data / "zucai").mkdir(parents=True)
    (data / "zucai" / "26134-issue.json").write_text(
        json.dumps({"issue_id": "26134", "sale_deadline": "2026-09-28 22:00"}), encoding="utf-8")
    (data / "zucai" / "26135-issue.json").write_text(
        json.dumps({"issue_id": "26135", "sale_deadline": "2026-10-03 21:00"}), encoding="utf-8")
    (data / "scoreboard.json").write_text(json.dumps({"tickets": {
        "jczq-20260926": {"net": -180, "stake": 180},
        "jczq-20260928": {"net": -350.0, "stake": 350},
        "26134": {"net": -539.0, "stake": 756},
        "26133": {"net": -816, "stake": 816},            # 无 issue.json → 无法归月
        "26135": {"net": -200, "stake": 200},
        "jczq-20261002": {"net": -7900, "stake": 8000},
        "26129": {"net": -1164, "stake": None},
    }}), encoding="utf-8")
    return data


def test_ticket_month_resolves_dates_and_issue_deadlines(tmp_path: Path):
    data = _data(tmp_path)
    assert ticket_month("jczq-20260928", data) == "2026-09"
    assert ticket_month("26134", data) == "2026-09"
    assert ticket_month("26135", data) == "2026-10"
    assert ticket_month("26133", data) is None


def test_month_net_sums_only_the_month_and_reports_unresolved_keys(tmp_path: Path):
    data = _data(tmp_path)
    sep = month_net(data, "2026-09")
    assert sep["net"] == -1069.0 and sep["stake"] == 1286.0
    assert sorted(k for k, _ in sep["entries"]) == ["26134", "jczq-20260926", "jczq-20260928"]
    assert sorted(sep["unknown"]) == ["26129", "26133"]


def test_brake_trips_at_the_stop_loss_and_prints_room_otherwise(tmp_path: Path):
    data = _data(tmp_path)
    # 2026-10-11 Jun 由 3000 改 6000；2026-10-18 改 8000；2027-01-01 起下单改月池 15,000
    assert (OLD_STOP_LOSS_YUAN, MONTHLY_STOP_LOSS_YUAN) == (8000, 15000)
    calm = brake_state(data, date(2026, 9, 30))
    assert calm["tripped"] is False and calm["room"] == 6931.0
    assert "还有 ¥6,931 空间" in status_line(calm) and "2 条无法归月" in status_line(calm)
    tripped = brake_state(data, date(2026, 10, 5))
    assert tripped["net"] == -8100.0 and tripped["tripped"] is True
    assert status_line(tripped).startswith("⛔") and "停买到月底" in status_line(tripped)
    # 2026-10-28：待结实购票按注金全损计（26149/26150 预审报「余 ¥766」实 ¥78 的根因）
    pend = brake_state(data, date(2026, 9, 30), pending={"n": 2, "stake": 7000.0})
    assert pend["effective_net"] == round(calm["net"] - 7000, 2) and pend["tripped"] is True
    assert "待结 2 张 ¥7,000 按全损计 → 实质" in status_line(pend)
    assert status_line(pend).startswith("⛔")


def test_issue_brake_after_two_wiped_issues_or_an_explicit_precommit(tmp_path: Path):
    """期级刹车（2026-10-06 起预审否决）：本期之前有下注的最近两期都全灭 → 帽减半；
    记分牌事前承诺（caps.issue）优先；缺数不猜。"""
    from nutmeg.decision.bankroll import brake_check, issue_brake

    def board(tickets, adjudications=None):
        (tmp_path / "scoreboard.json").write_text(json.dumps(
            {"tickets": tickets, "adjudications": adjudications or {}}), encoding="utf-8")

    board({"26131": {"stake": 310, "payout": 0, "net": -310},
           "26130": {"stake": 0, "payout": 0, "net": 0},           # 空仓期不算
           "26132": {"stake": 1362, "payout": 0, "net": -1362},
           "26134": {"stake": 756, "payout": 217.0, "net": -539.0}})
    assert issue_brake(tmp_path, "26133")["reason"] == "连续两期全灭（26131、26132）"
    assert issue_brake(tmp_path, "26135") is None              # 26134 有派奖
    assert brake_check(tmp_path, "26133", 200) is None          # 帽内
    line = brake_check(tmp_path, "26133", 192, already_yuan=700)
    assert line.startswith("⛔刹车") and "合计 ≤¥800" in line   # 同期合计超帽
    assert brake_check(tmp_path, "26133", 384) is None          # 单张 ≤¥400（单票基准 800 的一半）
    assert brake_check(tmp_path, "26133", 448).startswith("⛔")  # 单张超 ¥400
    board({"26133": {"net": -816}},                            # 缺 stake/payout → 不猜
          {"brake_26135_precommit": {"caps": {"issue": "26135", "issue_yuan": 800}}})
    assert issue_brake(tmp_path, "26134") is None
    pre = issue_brake(tmp_path, "26135")
    assert pre == {"reason": "事前承诺 brake_26135_precommit", "slip_yuan": 400,
                   "issue_yuan": 800}


def test_brake_override_replaces_the_halved_caps_but_precommit_still_tightens(tmp_path: Path):
    """宪法 §4「用户可显式行权覆盖，覆盖入 Adjudication 账」（2026-11-29 26174 Jun 定单票 ¥512、
    整期 ¥800）：`adjudications` 里 `override.issue == 本期` 换掉连续全灭刹车的减半数；
    不越过常规帽；期前定额照样取更严；没有刹车时覆盖不生出刹车。"""
    from nutmeg.decision.bankroll import brake_check, issue_brake

    wiped = {"26172": {"stake": 640, "payout": 0, "net": -640},
             "26173": {"stake": 960, "payout": 0, "net": -960}}

    def board(adjudications, tickets=wiped):
        (tmp_path / "scoreboard.json").write_text(json.dumps(
            {"tickets": tickets, "adjudications": adjudications}), encoding="utf-8")

    over = {"brake-override-26174": {"override": {"issue": "26174", "slip_yuan": 512,
                                                  "issue_yuan": 800}}}
    board(over)
    got = issue_brake(tmp_path, "26174")
    assert (got["slip_yuan"], got["issue_yuan"]) == (512, 800)
    assert "连续两期全灭（26172、26173）" in got["reason"]
    assert "覆盖 brake-override-26174" in got["reason"]
    assert brake_check(tmp_path, "26174", 512) is None
    assert brake_check(tmp_path, "26174", 512, already_yuan=512).startswith("⛔")
    board({"brake-override-26174": {"override": {"issue": "26174", "slip_yuan": 5000,
                                                 "issue_yuan": 9000}}})
    capped = issue_brake(tmp_path, "26174")
    assert (capped["slip_yuan"], capped["issue_yuan"]) == (800, 1600)
    board({**over, "precommit-26174": {"caps": {"issue": "26174", "slip_yuan": 256,
                                                "issue_yuan": 512}}})
    tight = issue_brake(tmp_path, "26174")
    assert (tight["slip_yuan"], tight["issue_yuan"]) == (256, 512)
    board(over, tickets={"26173": {"stake": 960, "payout": 2000, "net": 1040}})
    assert issue_brake(tmp_path, "26174") is None


def test_day_cap_check_counts_all_channels_on_the_same_day():
    """日总帽 ¥2,000（宪法 §4，2026-10-12 入预审）：已买 + 这张 超帽 → ⛔；帽内 None。
    足彩单票基准 800（2026-10-12 Jun 400→800），刹车档取一半。"""
    from nutmeg.decision.bankroll import (
        BRAKE_SLIP_YUAN,
        DAILY_CAP_YUAN,
        ZUCAI_SLIP_CAP_YUAN,
        day_cap_check,
    )

    assert (DAILY_CAP_YUAN, ZUCAI_SLIP_CAP_YUAN, BRAKE_SLIP_YUAN) == (2000, 800, 400)
    assert day_cap_check("2026-10-12", 800, already_yuan=1200) is None           # 正好 2,000
    line = day_cap_check("2026-10-12T15:00:00", 288, already_yuan=1800)
    assert line.startswith("⛔日帽") and "2026-10-12" in line and "¥2,000" in line


def test_precommit_tightens_the_brake_but_never_loosens_it(tmp_path: Path):
    """期前定额（2026-11-08 Jun 批）：事前承诺与连续全灭刹车同时在 → 各取更严的一项。
    此前承诺优先，承诺 ¥800 会把刹车的 ¥400 放宽。"""
    from nutmeg.decision.bankroll import issue_brake

    wiped = {"26159": {"stake": 888, "payout": 0}, "26160": {"stake": 720, "payout": 0}}

    def board(caps):
        (tmp_path / "scoreboard.json").write_text(json.dumps(
            {"tickets": wiped, "adjudications": {"precommit-26162": {"caps": caps}}}),
            encoding="utf-8")

    board({"issue": "26162", "slip_yuan": 600, "issue_yuan": 1200})
    loose = issue_brake(tmp_path, "26162")
    assert (loose["slip_yuan"], loose["issue_yuan"]) == (400, 800)
    assert "连续两期全灭" in loose["reason"] and "事前承诺" in loose["reason"]
    board({"issue": "26162", "slip_yuan": 128, "issue_yuan": 256})
    tight = issue_brake(tmp_path, "26162")
    assert (tight["slip_yuan"], tight["issue_yuan"]) == (128, 256)


def test_write_precommit_records_caps_that_issue_brake_reads(tmp_path: Path):
    from nutmeg.decision.bankroll import brake_check, write_precommit

    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {}}), encoding="utf-8")
    key = write_precommit(tmp_path, "26162", slip_yuan=128, issue_yuan=256, note="期前定额",
                          now="2026-11-08T10:30:00+08:00")
    sb = json.loads((tmp_path / "scoreboard.json").read_text(encoding="utf-8"))
    assert key == "precommit-26162"
    assert sb["adjudications"][key] == {"caps": {"issue": "26162", "slip_yuan": 128,
                                                 "issue_yuan": 256},
                                        "note": "期前定额", "at": "2026-11-08T10:30:00+08:00"}
    assert brake_check(tmp_path, "26162", 128) is None
    assert brake_check(tmp_path, "26162", 256).startswith("⛔刹车：事前承诺 precommit-26162")


def test_standing_precommit_applies_from_its_issue_and_only_tightens(tmp_path: Path):
    """常设期前定额（2026-12-07 Jun：「预算不用每次都问我，每个月8000，每期 1000，单张最多520」；
    2026-12-14 Jun 把单票提到 ¥800，每期 1,000 不变）：写一次，从 from_issue 起每期生效，
    不用再每期写；与连续全灭刹车、刹车覆盖、当期承诺一起取更严——刹车覆盖放不开它，当期承诺还能再收紧；起始期之前的期不管。"""
    from nutmeg.decision.bankroll import (
        STANDING_PRECOMMIT_KEY,
        brake_check,
        issue_brake,
        write_standing_precommit,
    )

    def board(tickets, adjudications=None):
        sb = json.loads((tmp_path / "scoreboard.json").read_text(encoding="utf-8"))
        sb["tickets"] = tickets
        sb.setdefault("adjudications", {}).update(adjudications or {})
        (tmp_path / "scoreboard.json").write_text(json.dumps(sb), encoding="utf-8")

    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {}}), encoding="utf-8")
    # 2026-12-07 定 ¥520/¥1,000；2026-12-14 Jun 把单票提到 ¥800（每期 1,000 不变），自 26185 起
    key = write_standing_precommit(tmp_path, from_issue="26185", slip_yuan=800, issue_yuan=1000,
                                   said="单票帽从 520 提到 800，每期 1000 不变",
                                   now="2026-12-14T13:00:00+08:00")
    sb = json.loads((tmp_path / "scoreboard.json").read_text(encoding="utf-8"))
    assert key == STANDING_PRECOMMIT_KEY == "precommit-standing"
    assert sb["adjudications"][key]["standing"] == {"from_issue": "26185", "slip_yuan": 800,
                                                    "issue_yuan": 1000}
    assert sb["adjudications"][key]["said"] == "单票帽从 520 提到 800，每期 1000 不变"

    board({"26183": {"stake": 0}, "26184": {"stake": 576, "payout": 300, "net": -276}})
    got = issue_brake(tmp_path, "26186")                            # 没有刹车也生效
    assert got == {"reason": "常设定额 precommit-standing", "slip_yuan": 800, "issue_yuan": 1000}
    assert issue_brake(tmp_path, "26184") is None                    # 起始期之前不管
    assert brake_check(tmp_path, "26186", 576) is None               # 旧帽 ¥520 之上、新帽之内
    assert brake_check(tmp_path, "26186", 768) is None               # 1单7双1包 ¥768 在帽内
    assert brake_check(tmp_path, "26186", 1024).startswith("⛔")     # 单张超 ¥800（0单9双）
    assert brake_check(tmp_path, "26186", 256, already_yuan=768).startswith("⛔")  # 合计 1,024

    wiped = {"26182": {"stake": 1152, "payout": 0}, "26184": {"stake": 576, "payout": 0}}
    board(wiped)                                       # 刹车在：取更严 400/800（刹车条款不变）
    both = issue_brake(tmp_path, "26185")
    assert (both["slip_yuan"], both["issue_yuan"]) == (400, 800)
    assert "连续两期全灭（26182、26184）" in both["reason"] and "常设定额" in both["reason"]
    assert brake_check(tmp_path, "26185", 512).startswith("⛔")      # 刹车期单张仍 ≤¥400
    board(wiped, {"brake-override-26185": {"override": {"issue": "26185", "slip_yuan": 800,
                                                        "issue_yuan": 1600}}})
    over = issue_brake(tmp_path, "26185")                            # 覆盖放不开常设帽的合计
    assert (over["slip_yuan"], over["issue_yuan"]) == (800, 1000)
    board(wiped, {"precommit-26185": {"caps": {"issue": "26185", "slip_yuan": 256,
                                               "issue_yuan": 512}}})
    tight = issue_brake(tmp_path, "26185")                           # 当期承诺还能再收紧
    assert (tight["slip_yuan"], tight["issue_yuan"]) == (256, 512)


def test_account_standing_cli_writes_the_standing_caps(tmp_path: Path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {}}), encoding="utf-8")
    out = CliRunner().invoke(app, ["account", "standing", "--from-issue", "26185",
                                   "--slip-yuan", "800", "--issue-yuan", "1000",
                                   "--said", "单票帽从 520 提到 800，每期 1000 不变",
                                   "--data-dir", str(tmp_path)])
    assert out.exit_code == 0, out.output
    assert "常设期前定额：自 26185 期起每期单票 ≤¥800、本期合计 ≤¥1,000" in out.output
    sb = json.loads((tmp_path / "scoreboard.json").read_text("utf-8"))
    assert sb["adjudications"]["precommit-standing"]["standing"]["slip_yuan"] == 800


def test_post_win_check_blocks_raising_stakes_for_three_issues(tmp_path: Path):
    """中奖后三期不加码（2026-11-08 Jun 批）：中奖期之后三期，本期合计不高于中奖前三期均投入。"""
    from nutmeg.decision.bankroll import post_win_check

    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {
        "26149": {"stake": 600, "payout": 0}, "26150": {"stake": 0, "payout": 0},
        "26151": {"stake": 300, "payout": 0}, "26152": {"stake": 300, "payout": 0},
        "26153": {"stake": 400, "payout": 1471.0}}}), encoding="utf-8")
    line = post_win_check(tmp_path, "26154", 256, already_yuan=200)
    assert line.startswith("⛔中奖后不加码：26153 中奖后第 1 期")
    assert "中奖前三期均 ¥400" in line                 # 26149/26151/26152；空仓期不算
    assert post_win_check(tmp_path, "26154", 256) is None
    assert post_win_check(tmp_path, "26156", 512).startswith("⛔中奖后不加码：26153 中奖后第 3 期")
    assert post_win_check(tmp_path, "26157", 2000) is None  # 三期以后不管


def _year_end(tmp_path: Path, tickets: dict) -> Path:
    (tmp_path / "zucai").mkdir()
    for issue in ("26188", "26189", "26190", "27001", "27002"):
        (tmp_path / "zucai" / f"{issue}-issue.json").write_text("{}", encoding="utf-8")
    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": tickets}), encoding="utf-8")
    return tmp_path


def test_post_win_check_counts_issues_across_the_new_year(tmp_path: Path):
    """26190 的下一期是 27001：按期序数，不是期号相减（那样会算成隔 811 期、纪律失效）。"""
    from nutmeg.decision.bankroll import post_win_check

    lost = {k: {"stake": 300, "payout": 0} for k in ("26186", "26187", "26188")}
    data = _year_end(tmp_path, {**lost, "26190": {"stake": 300, "payout": 900.0}})
    for issue, nth in (("27001", 1), ("27002", 2), ("27003", 3)):
        assert f"26190 中奖后第 {nth} 期" in post_win_check(data, issue, 512)
    assert post_win_check(data, "27001", 300) is None
    assert post_win_check(data, "27004", 512) is None


def test_post_win_check_counts_the_issues_left_in_the_old_year(tmp_path: Path):
    from nutmeg.decision.bankroll import issues_since, post_win_check

    data = _year_end(tmp_path, {"26188": {"stake": 300, "payout": 0},
                                "26189": {"stake": 300, "payout": 900.0}})
    assert "26189 中奖后第 2 期" in post_win_check(data, "27001", 512)
    assert "26189 中奖后第 3 期" in post_win_check(data, "27002", 512)
    assert post_win_check(data, "27003", 512) is None
    # 期次文件不全时由官方奖金缓存补上上一年的最后一期
    for path in (data / "zucai").glob("26*-issue.json"):
        path.unlink()
    (data / "zucai" / "official-prizes.json").write_text(
        json.dumps({"issues": {"26189": {}, "26190": {}}}), encoding="utf-8")
    assert issues_since(data, "26189", "27001") == 2
    assert issues_since(data, "25196", "27001") is None


def test_issue_brake_reads_the_last_two_issues_across_the_new_year(tmp_path: Path):
    from nutmeg.decision.bankroll import issue_brake

    lost = {"stake": 300, "payout": 0, "net": -300}
    won = {"stake": 300, "payout": 900, "net": 600}
    data = _year_end(tmp_path, {"26188": won, "26189": lost, "26190": lost})
    assert "26189、26190" in issue_brake(data, "27001")["reason"]
    (data / "scoreboard.json").write_text(json.dumps(
        {"tickets": {"26189": won, "26190": lost, "27001": lost}}), encoding="utf-8")
    assert "26190、27001" in issue_brake(data, "27002")["reason"]


def test_account_precommit_cli_writes_the_caps(tmp_path: Path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {}}), encoding="utf-8")
    out = CliRunner().invoke(app, ["account", "precommit", "--issue", "26162", "--slip-yuan", "128",
                                   "--issue-yuan", "256", "--note", "热板定额",
                                   "--data-dir", str(tmp_path)])
    assert out.exit_code == 0, out.output
    assert "期前定额 26162：单票 ≤¥128、本期合计 ≤¥256" in out.output
    caps = json.loads((tmp_path / "scoreboard.json").read_text("utf-8"))["adjudications"]
    assert caps["precommit-26162"]["caps"] == {"issue": "26162", "slip_yuan": 128,
                                               "issue_yuan": 256}
