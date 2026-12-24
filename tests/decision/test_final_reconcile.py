# ruff: noqa: E501
"""终审定稿对账（Jun 2026-12-24，26189 起；只报不拦）：本期实际的帽、全对概率、票面与判断。"""
import copy
import json

import pytest

from nutmeg.decision import collapse_team as ct
from nutmeg.decision import dissent as ds
from nutmeg.decision import dissent_b, packet_final
from nutmeg.decision import double_basis as db
from nutmeg.decision import final_reconcile as rc
from nutmeg.decision import final_review as fr
from tests.decision.test_double_basis import _full, _legs

ISSUE = "26189"


def _scoreboard(root, *, wiped=True, standing=True, override=None):
    lost = {"stake": 512, "net": -512, "payout": 0}
    adj = {}
    if standing:
        adj["precommit-standing"] = {"standing": {"from_issue": "26187", "slip_yuan": 512, "issue_yuan": 1024}}
    if override:
        adj["ov"] = {"override": {"issue": ISSUE, **override}}
    (root / "scoreboard.json").write_text(json.dumps(
        {"tickets": {"26186": lost, "26188": lost} if wiped else {}, "adjudications": adj}), "utf-8")
    return root


def _clean():
    """干净的一份：T3 与票面一致，p 照票面现算。"""
    rows, final = _full()
    final["renjiu"]["tickets"][0]["faces"] |= {"4": "3", "5": "3"}
    final["doubles"] = [r for r in final["doubles"] if not (r["ticket"] == "rj1" and r["no"] in "45")]
    final["cut_order"]["rj1"] = ["6", "7", "8", "9"]
    fair = db.fair_of(_legs())
    faces = db.tickets(final)
    final["sfc"]["p"] = round(db.ticket_p(faces["sfc"], fair, sfc=True), 4)
    final["renjiu"]["tickets"][0]["p"] = round(db.ticket_p(faces["rj1"], fair, sfc=False), 4)
    return rows, final


def _lines(rows, final, root):
    return rc.check_lines({"rows": rows, "final": final}, ISSUE, data_dir=root, legs=_legs())


# —— 帽 ——————————————————————————————————————————————————————

def test_caps_take_the_stricter_of_the_brake_and_the_standing_budget(tmp_path):
    cap = rc.caps(_scoreboard(tmp_path), ISSUE)
    assert (cap["slip_yuan"], cap["issue_yuan"]) == (400, 800)
    assert "连续两期全灭（26186、26188）" in cap["reason"] and "常设定额" in cap["reason"]
    cap = rc.caps(_scoreboard(tmp_path, wiped=False), ISSUE)
    assert (cap["slip_yuan"], cap["issue_yuan"]) == (512, 1024)
    cap = rc.caps(_scoreboard(tmp_path, override={"slip_yuan": 512, "issue_yuan": 1152}), ISSUE)
    assert (cap["slip_yuan"], cap["issue_yuan"]) == (512, 1024)          # Jun 覆盖了刹车，常设定额照旧


@pytest.mark.parametrize("text", [None, "[]", "{坏"])
def test_caps_fall_back_to_the_standing_budget_without_a_store_and_say_so(tmp_path, text):
    if text is not None:
        (tmp_path / "scoreboard.json").write_text(text, "utf-8")
    cap = rc.caps(tmp_path, ISSUE)
    assert (cap["slip_yuan"], cap["issue_yuan"]) == (512, 1024) and "代码里的数" in cap["reason"]


def test_a_brake_without_a_standing_entry_is_still_held_to_the_standing_budget(tmp_path):
    cap = rc.caps(_scoreboard(tmp_path, standing=False, override={"slip_yuan": 800, "issue_yuan": 1600}), ISSUE)
    assert (cap["slip_yuan"], cap["issue_yuan"]) == (512, 1024) and "代码里的数" in cap["reason"]


def test_every_ticket_and_the_issue_total_are_checked_against_the_live_caps(tmp_path):
    rows, final = _clean()                                             # 胜负彩 ¥512、任九 ¥32
    lines = _lines(rows, final, _scoreboard(tmp_path))
    assert len(lines) == 1 and lines[0].startswith("胜负彩定稿 ¥512 超过本期单票帽 ¥400，超 ¥112")
    assert "Jun 行权覆盖" in lines[0]
    final["renjiu"]["tickets"][0]["faces"] = {str(n): "31" if n > 1 else "3" for n in range(1, 10)}   # ¥512
    got = rc.cap_lines(final, rc.caps(tmp_path, ISSUE))
    assert [x.split("定稿")[0] for x in got] == ["胜负彩", "任九第 1 张", "整期"] and "超 ¥224" in got[2]


def test_the_page_prints_the_live_caps_only_when_given(tmp_path):
    rows, final = _clean()
    view = {"packet": {"rows": rows, "final": final}, "legs": _legs(), "issue": ISSUE}
    old = packet_final.render_front(view)
    assert "本期实际的帽" not in old and "超过 ¥" not in old
    new = packet_final.render_front({**view, "caps": rc.caps(_scoreboard(tmp_path), ISSUE)})
    assert "单票 ≤¥400、整期 ≤¥800（连续两期全灭" in new and "超过 ¥400 帽" in new and "超 ¥112" in new


# —— 全对概率 ——————————————————————————————————————————————————

def test_a_clean_final_reports_nothing_and_old_issues_are_not_chased(tmp_path):
    rows, final = _clean()
    assert _lines(rows, final, tmp_path) == []
    final["sfc"]["p"] = 0.5
    assert rc.check_lines({"rows": rows, "final": final}, "26188", data_dir=tmp_path, legs=_legs()) == []


@pytest.mark.parametrize("scale, hint", [(100, "百分数"), (1.3, "preview-set"), (0.8, "preview-set")])
def test_a_probability_that_does_not_match_the_ticket_is_reported(tmp_path, scale, hint):
    rows, final = _clean()
    final["renjiu"]["tickets"][0]["p"] *= scale
    lines = _lines(rows, final, tmp_path)
    assert len(lines) == 1 and lines[0].startswith("任九1写的全对概率") and hint in lines[0]


def test_changing_a_double_without_recomputing_p_is_reported(tmp_path):
    rows, final = _clean()
    final["sfc"]["faces"]["14"] = "3"
    assert [x for x in _lines(rows, final, tmp_path) if x.startswith("胜负彩写的全对概率")]


def test_missing_prices_are_said_not_guessed(tmp_path):
    rows, final = _clean()
    legs = _legs()
    del legs["12"]
    lines = rc.check_lines({"rows": rows, "final": final}, ISSUE, data_dir=tmp_path, legs=legs)
    assert lines == ["胜负彩的全对概率没核：legs-base 缺价"]


# —— 票面与判断 —————————————————————————————————————————————————

def _t3(final, no):
    return next(r for r in final["t3"] if r["no"] == str(no))


def test_t3_choice_that_differs_from_the_ticket_is_reported_per_ticket(tmp_path):
    rows, final = _clean()
    _t3(final, 12)["choice"] = "310"                                    # 场 12 不在任九九场里
    lines = _lines(rows, final, tmp_path)
    assert lines == ["胜负彩 场 12 票面 31，T3 选的是 310，没有收成单的行：票面或 T3 有一处没跟着改"]


def _rule(final, key, no, a, b, pick, at=None):
    final["conflicts"].append({"key": key, "kind": "k", "no": str(no), "source": "模型", "a": "a", "b": "b",
                               "a_face": a, "b_face": b, "lean": "a"})
    final["rulings"][key] = {"pick": pick, **({"at": at} if at else {})}


def test_a_ruling_that_the_ticket_does_not_follow_is_reported(tmp_path):
    rows, final = _clean()
    _rule(final, "x:1", 12, "31", "310", "b")
    lines = _lines(rows, final, tmp_path)
    assert len(lines) == 1 and "胜负彩 场 12 票面 31，裁决 x:1 选的是 310" in lines[0]
    _rule(final, "x:2", 12, "31", "310", "a", at="2026-12-25T18:00+08:00")
    final["rulings"]["x:1"]["at"] = "2026-12-25T17:00+08:00"
    assert _lines(rows, final, tmp_path) == []                          # 最近一次裁决改回来了


def test_tied_rulings_never_swallow_a_mismatch(tmp_path):
    rows, final = _clean()
    _rule(final, "x:1", 12, "31", "3", "a")
    _rule(final, "x:2", 12, "31", "3", "b")                             # 两条都没写时刻、选的面不同
    final["sfc"]["faces"]["12"] = "0"
    lines = db.check_lines({"rows": rows, "final": final}, ISSUE) + _lines(rows, final, tmp_path)
    assert any(x.startswith("胜负彩 场 12 票面 0，裁决") for x in lines)


def test_a_ticket_that_follows_a_ruling_against_t3_is_not_reported(tmp_path):
    rows, final = _clean()
    _t3(final, 12)["choice"] = "30"
    _rule(final, "x:1", 12, "30", "31", "b")
    assert _lines(rows, final, tmp_path) == []


def test_a_no_basis_ruling_only_binds_its_own_ticket(tmp_path):
    rows, final = _clean()                                              # 场 7 两张票都写 31
    final["rulings"]["nb:sfc:7"] = {"pick": "b"}
    lines = _lines(rows, final, tmp_path)
    assert len(lines) == 1 and lines[0].startswith("胜负彩 场 7 票面 31，裁决 nb:sfc:7 选的是 310")


# —— 收成单没写行 ————————————————————————————————————————————————

def test_a_double_cut_to_a_single_without_a_row_is_reported_once(tmp_path):
    rows, final = _clean()
    assert db.check_lines({"rows": rows, "final": final}, ISSUE) == []
    final["doubles"] = [r for r in final["doubles"] if not (r["ticket"] == "sfc" and r["no"] == "6")]
    final["cut_order"]["sfc"].remove("6")
    lines = db.check_lines({"rows": rows, "final": final}, ISSUE)
    assert lines == ["final.doubles 缺 胜负彩 场 6：判断是 31（T3），票面是单 3，没写收成单的行（cut 写 true，cut_order 也要排上）"]
    assert _lines(rows, final, tmp_path) == []                          # 同一处不报两遍


def test_judged_double_reads_ruling_then_t3_then_explicit_single_then_default():
    rows, final = _clean()
    row = {"default": "丢", "sfc_default": "30"}
    assert db.judged_double(final, row, "sfc", "2") == ("30", "默认动作")
    assert db.judged_double(final, row, "sfc", "1") is None              # T2 读成单
    fr._by_no(final["t1"])["2"]["direct"] = "3"
    assert db.judged_double(final, row, "sfc", "2") is None              # T1 直接定单
    _rule(final, "x:1", 6, "31", "3", "b")
    assert db.judged_double(final, row, "sfc", "6") is None              # Jun 裁成单


# —— 依据字段 ——————————————————————————————————————————————————

def test_a_basis_written_as_one_string_counts_as_one():
    assert fr.basis_items("一条依据") == ["一条依据"]
    assert fr.basis_items(["a", " ", "b"]) == ["a", "b"]
    assert fr.basis_items(None) == fr.basis_items("") == fr.basis_items([]) == []
    rows, final = _clean()
    final["t1"][3] |= {"quit": True, "quit_basis": "一条依据", "direct": "3"}
    final["t2"][0] |= {"jun_read": "补平", "override_basis": "一条依据"}
    errs = "\n".join(fr.validate(final, {"rows": rows, "final": final}, ISSUE))
    assert "只凭「会放弃」直接定单要 ≥2 条独立依据（现 1 条）" in errs and "推翻要 ≥2 条独立依据（现 1 条）" in errs
    assert "m:quit:4" in {m["key"] for m in fr.mechanical_conflicts(final, {"rows": rows, "final": final}, {})}
    assert fr.sample_marks({"rows": rows, "final": final}, 4)["quit"] is False


# —— F25b / F26 / 时刻 ——————————————————————————————————————————

def test_every_entry_that_f25b_would_count_as_a_gap_is_reported():
    base = {"a": "x", "b": "y", "lean": "a"}
    adv = {**base, "source": "反方", "kind": "叙事陷阱"}
    r2 = {**base, "source": "模型", "kind": "两读不同"}
    conflicts = [{**adv, "key": "adv:1", "no": "3", "b_face": "30", "adv_face": "30"},
                 {**adv, "key": "adv:2", "no": "3、11", "a_face": "31", "adv_face": "30"},
                 {**r2, "key": "r:1", "no": "5", "a_face": "31"},
                 {**r2, "key": "r:2", "no": "6", "a_face": "31", "b_face": "30"},
                 {**r2, "key": "r:3", "no": "6", "a_face": "31", "b_face": "10"},
                 {**r2, "key": "r:4", "no": "9", "a_face": "31", "b_face": "10"},
                 {**adv, "key": "adv:3", "no": "-", "adv_face": "同意"}]
    rows = [{"no": str(n), **({"market": {"3": 60.0, "1": 25.0, "0": 15.0}} if n != 9 else {})} for n in range(1, 15)]
    packet = {"rows": rows, "final": {"conflicts": conflicts}}
    lines = dissent_b.check_lines(packet, ISSUE, legs={})
    assert len(lines) == len(dissent_b.cells(packet, {}, ["3"] * 14)["gap"]) == 5
    text = "\n".join(lines)
    assert "反方 adv:1 进不了 F25b 计数：场 3 缺 a_face（现为 None）" in text
    assert "反方 adv:2 进不了 F25b 计数：场号写成「3、11」" in text
    assert "第二读 r:1 进不了 F25b 计数：场 5 缺 b_face（现为 None）" in text
    assert "第二读 r:3" in text and "不重复计" in text and "第二读 r:4" in text and "没价" in text
    assert not any("没价" in x for x in dissent_b.check_lines(packet, ISSUE))      # 没给 legs：不猜
    assert dissent_b.check_lines(packet, "26188", legs={}) == []


def test_collapse_team_side_is_checked_against_the_fixture():
    teams = ct.fixtures({"matches": [{"match_no": 1, "home_team": "诺丁汉", "away_team": "埃弗顿"},
                                     {"match_no": 2, "home_team": "国际米兰", "away_team": "AC米兰"}]})
    assert teams == {"1": ("诺丁汉", "埃弗顿"), "2": ("国际米兰", "AC米兰")}
    row = lambda no, team, side: {"no": no, ct.FIELD: [{"team": team, "side": side, "verdict": "故事已进价"}]}  # noqa: E731
    run = lambda *t4: ct.check_lines({"final": {"t4": list(t4)}}, ISSUE, teams=teams)  # noqa: E731
    assert run(row("1", "埃弗顿", "客"), row("1", "诺丁汉森林", "主"), row("2", "AC米兰", "客")) == []
    wrong = run(row("1", "埃弗顿", "主"))
    assert len(wrong) == 1 and "「埃弗顿」是主队" in wrong[0] and "它是客队" in wrong[0]
    for unknown in (row("1", "森林狼", "主"), row("2", "米兰", "客")):    # 认不出、两边都像：不猜
        got = run(unknown)
        assert len(got) == 1 and "认不出" in got[0]
    assert ct.check_lines({"final": {"t4": [row("1", "埃弗顿", "主")]}}, ISSUE) == []       # 没给对阵：不核


CLOSES = "2026-12-25T22:00:00+08:00"


@pytest.mark.parametrize("text, want", [
    ("2026-12-25T23:50+08:00（改了场5）", "停售后改过"), ("2026-12-25 23:50（改了场5）", "停售后改过"),
    ("2026-12-25 23:50", "停售后改过"), ("2026-12-25  23:50:10 +08:00 改", "停售后改过"),
    ("2026-12-25T15:50:00Z", "停售后改过"),
    ("2026-12-25", "读不出"), ("2026-12-25（改了场5）", "读不出"), ("刚才", "读不出"),
    ("2026-12-25 19:15（改字）", None), ("2026-12-25T19:15+08:00（12-25 23:50 的说明）", None)])
def test_revised_at_accepts_a_space_and_never_reads_a_bare_date_as_midnight(text, want):
    packet = {"built_at": "2026-12-25T15:00:00+08:00", "final": {"at": "2026-12-25T16:00+08:00", "revised_at": text}}
    got = ds.late(packet, CLOSES)
    assert got is None if want is None else want in got


def test_final_scan_and_packet_check_only_warn(tmp_path, monkeypatch):
    """提醒走 stdout，退出码只由核心结构定。"""
    from typer.testing import CliRunner

    from nutmeg.decision import packet_doc
    from nutmeg.interfaces.cli import app

    rows, final = _clean()
    (tmp_path / "zucai").mkdir()
    (tmp_path / "zucai" / f"{ISSUE}-legs-base.json").write_text(json.dumps({"legs": _legs()}), "utf-8")
    _scoreboard(tmp_path)
    packet = {"rows": rows, "final": copy.deepcopy(final), "by_no": {r["no"]: r for r in rows}}
    monkeypatch.setattr(packet_doc, "load_packet", lambda *a, **k: packet)
    monkeypatch.setattr(packet_doc, "check_delivery", lambda *a, **k: {"ready": True, "errors": [], "scope": "x"})
    run = CliRunner().invoke(app, ["judgment", "packet-check", "--issue", ISSUE, "--data-dir", str(tmp_path)])
    assert run.exit_code == 0 and "⚠ 胜负彩定稿 ¥512 超过本期单票帽 ¥400" in run.output
    scan = CliRunner().invoke(app, ["judgment", "final-scan", "--issue", ISSUE, "--data-dir", str(tmp_path)])
    assert scan.exit_code == 0 and "本期实际的帽：单票 ≤¥400、整期 ≤¥800" in scan.output
