# ruff: noqa: E501
"""「没讨论过的改动」计数（Jun 2026-12-19「设这个计数」）：两个基准各记改错 / 改对 / 无影响，只记数。

26186 的实票、初稿、讨论版与赛果原样搬进来，数字必须与当期复盘手数一致：
对初稿 17 格 错 6 对 1 无影响 10；对讨论版 10 格 错 4 对 1 无影响 5。"""
import json

import pytest
from typer.testing import CliRunner

from nutmeg.decision import final_retro
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import undiscussed as ud
from nutmeg.decision.betslip import (
    BetslipError,
    load_slips,
    mark_discussed,
    parse_faces_row,
    register_slip,
)
from nutmeg.decision.precheck import build_slip
from nutmeg.interfaces.cli import app

runner = CliRunner()

RESULTS = "3 3 3 1 0 0 3 3 3 1 0 1 0 3"          # 26186 官方开奖
T1 = "1:1 2:3 3:0 4:30 5:10 6:0 7:30 8:1 9:10 10:31 11:0 12:30 13:10 14:31"
T2 = "1:31 2:3 3:10 4:30 6:10 9:310 11:0 12:30 14:31"
T3 = "2:31 3:30 4:30 5:30 6:10 9:31 11:0 12:30 14:3"
D0_RJ = "2:31 3:30 4:31 5:30 6:10 9:31 11:0 12:30 14:31"
D0_SFC = "1:31 2:3 3:30 4:3 5:30 6:0 7:30 8:10 9:3 10:30 11:0 12:30 13:30 14:3"
TALK_SFC = "1 3 30 31 30 0 30 1 10 30 0 0 10 31"
TALK_RJ = "1:31 2:3 3:30 4:31 6:0 9:31 11:30 12:30 14:31"


def _buy(data_dir, slip_id, channel, faces, issue="26186"):
    register_slip(data_dir, build_slip(slip_id=slip_id, channel=channel, placed_at="2026-12-18",
                                       faces=faces, issue=issue, fair={}, data_dir=data_dir))


def _issue_26186(tmp_path, *, built_at="2026-12-18T14:20:10+08:00"):
    z = tmp_path / "zucai"
    z.mkdir(parents=True)
    (z / "official-results.json").write_text(json.dumps({"26186": RESULTS}), "utf-8")
    (z / "26186-draft.json").write_text(json.dumps({"built_at": built_at, "candidates": [
        {"label": "初稿", "channel": "renjiu", "faces": parse_faces_row(D0_RJ)},
        {"label": "刹车档", "channel": "renjiu", "faces": {"1": "3"}},
        {"label": "初稿", "channel": "shengfucai", "faces": parse_faces_row(D0_SFC)}]}), "utf-8")
    _buy(tmp_path, "26186-T1", "shengfucai", T1)
    _buy(tmp_path, "26186-T2", "renjiu", T2)
    _buy(tmp_path, "26186-T3", "renjiu", T3)
    _buy(tmp_path, "26186-B1", "renjiu", T3)              # 试玩票不算（下面改成 purchased=False）
    rows = [json.loads(x) for x in (tmp_path / "betslips.jsonl").read_text("utf-8").splitlines()]
    for r in rows:
        if r["slip_id"] == "26186-B1":
            r["purchased"] = False
    (tmp_path / "betslips.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    return z


def _mark_all(tmp_path):
    mark_discussed(tmp_path, "26186-T1", parse_faces_row(TALK_SFC), "12-18 上午 Jun 胜负彩草案")
    mark_discussed(tmp_path, "26186-T2", parse_faces_row(TALK_RJ), "12-18 上午 Jun 任九草案")
    mark_discussed(tmp_path, "26186-T3", parse_faces_row(T3), "12-18 定稿推荐票")


def _by_counter(rows):
    return {r["counter"]: r for r in rows}


@pytest.mark.parametrize("base,real,opened,kind", [
    ("31", "1", "3", "wrong"),      # 基准活、实票死
    ("30", "31", "1", "right"),     # 基准死、实票活
    ("3", "30", "1", "neutral"),    # 两边都死
    ("31", "3", "3", "neutral"),    # 两边都活
    (None, "31", "3", "neutral"),   # 加场且活
    (None, "31", "0", "wrong"),     # 加场且死
    ("30", None, "1", "right"),     # 丢了一场本来会死的
    ("30", None, "0", "neutral"),   # 丢了一场本来会活的
    ("3", "0", "*", "neutral"),     # 作废场按活
])
def test_each_cell_is_judged_by_which_version_lived(base, real, opened, kind):
    assert ud.classify(base, real, opened) == kind


def test_26186_backfill_matches_the_hand_count_for_both_baselines(tmp_path):
    z = _issue_26186(tmp_path)
    _mark_all(tmp_path)
    got = _by_counter(it.mechanical(z, "26186"))

    draft = [got[f"undiscussed.draft.{k}"] for k in ud.KINDS]
    assert [(r["hits"], r["total"]) for r in draft] == [(6, 17), (1, 17), (10, 17)]
    assert got["undiscussed.draft.wrong"]["note"].startswith(
        "改错 6/17：T1·1 31→1 开3、T1·3 30→0 开3、T1·9 3→10 开3、T2·3 30→10 开3、T2·4 31→30 开1、T3·4 31→30 开1")
    assert got["undiscussed.draft.right"]["note"].startswith("改对 1/17：T1·10 30→31 开1")
    assert "T2·1 加场 31 开3" in got["undiscussed.draft.neutral"]["note"]
    assert "T2·5 丢场（原 30） 开0" in got["undiscussed.draft.neutral"]["note"]
    assert "26186-draft.json「初稿」（同渠道；built_at 2026-12-18T14:20:10+08:00）" in got["undiscussed.draft.wrong"]["source"]

    talk = [got[f"undiscussed.talk.{k}"] for k in ud.KINDS]
    assert [(r["hits"], r["total"]) for r in talk] == [(4, 10), (1, 10), (5, 10)]
    assert got["undiscussed.talk.wrong"]["note"].startswith(
        "改错 4/10：T1·3 30→0 开3、T1·4 31→30 开1、T2·3 30→10 开3、T2·4 31→30 开1")
    assert "T3＝12-18 定稿推荐票（补标）" in got["undiscussed.talk.wrong"]["note"]
    assert "undiscussed." in it.MECHANICAL_PREFIXES           # 整期重算一起替换


def test_slips_without_a_discussed_mark_are_named_not_guessed(tmp_path):
    z = _issue_26186(tmp_path)
    got = _by_counter(it.mechanical(z, "26186"))
    assert got["undiscussed.talk.wrong"]["hits"] is None
    assert got["undiscussed.talk.wrong"]["note"].startswith("缺：本期实票都没有讨论版标记（T1")
    assert "undiscussed.talk.right" not in got
    assert got["undiscussed.draft.wrong"]["hits"] == 6          # 对初稿照记

    mark_discussed(tmp_path, "26186-T1", parse_faces_row(TALK_SFC), "草案")
    got = _by_counter(it.mechanical(z, "26186"))
    assert (got["undiscussed.talk.wrong"]["hits"], got["undiscussed.talk.wrong"]["total"]) == (2, 5)
    assert "不进本项 T2（没有讨论版标记）、T3（没有讨论版标记）" in got["undiscussed.talk.wrong"]["note"]


def test_a_draft_rebuilt_after_kickoff_is_flagged(tmp_path):
    z = _issue_26186(tmp_path, built_at="2026-12-19T09:00:00+08:00")
    rows = [json.loads(x) for x in (tmp_path / "betslips.jsonl").read_text("utf-8").splitlines()]
    for r in rows:
        r["first_kickoff"] = "2026-12-19T01:00:00+08:00"
    (tmp_path / "betslips.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    got = _by_counter(it.mechanical(z, "26186"))
    assert "⚠ 在本期最早开球之后重建过" in got["undiscussed.draft.wrong"]["source"]


def test_issues_before_26186_are_not_backfilled(tmp_path):
    assert ud.tallies(tmp_path, "26185", RESULTS.split()) == []


def test_mark_discussed_only_touches_that_field(tmp_path):
    _issue_26186(tmp_path)
    before = {json.loads(x)["slip_id"]: json.loads(x) for x in (tmp_path / "betslips.jsonl").read_text("utf-8").splitlines()}
    out = mark_discussed(tmp_path, "26186-T2", parse_faces_row(TALK_RJ), "草案")
    assert out == "26186-T2 讨论版：草案；与实票不同 5 格（3、4、6、9、11）"
    after = {json.loads(x)["slip_id"]: json.loads(x) for x in (tmp_path / "betslips.jsonl").read_text("utf-8").splitlines()}
    changed = {k: [f for f in set(after[k]) | set(before[k]) if after[k].get(f) != before[k].get(f)] for k in after}
    assert changed == {"26186-T1": [], "26186-T2": ["discussed"], "26186-T3": [], "26186-B1": []}
    assert after["26186-T2"]["discussed"]["at_registration"] is False
    with pytest.raises(BetslipError, match="没有 26186-T9"):
        mark_discussed(tmp_path, "26186-T9", {"1": "3"}, "x")
    with pytest.raises(BetslipError, match="哪一版"):
        mark_discussed(tmp_path, "26186-T1", {"1": "3"}, " ")


def test_register_records_the_discussed_version_and_reregister_keeps_it(tmp_path):
    (tmp_path / "zucai").mkdir()
    res = runner.invoke(app, ["betslip", "register", "--slip-id", "26999-T1", "--channel", "renjiu",
                              "--placed-at", "2026-12-20", "--issue", "26999", "--faces", T2,
                              "--discussed-faces", TALK_RJ, "--discussed-label", "桥后票 B1",
                              "--data-dir", str(tmp_path)])
    assert res.exit_code == 0, res.output
    slip = load_slips(tmp_path, issue="26999")[0]
    assert slip.discussed["label"] == "桥后票 B1" and slip.discussed["at_registration"] is True
    assert slip.discussed["faces"] == parse_faces_row(TALK_RJ)

    res = runner.invoke(app, ["betslip", "register", "--slip-id", "26999-T1", "--channel", "renjiu",
                              "--placed-at", "2026-12-20", "--issue", "26999", "--faces", T2,
                              "--scheme-no", "补方案号", "--data-dir", str(tmp_path)])
    assert res.exit_code == 0, res.output
    assert load_slips(tmp_path, issue="26999")[0].discussed["label"] == "桥后票 B1"

    res = runner.invoke(app, ["betslip", "discussed", "--slip-id", "26999-T1", "--faces", T2,
                              "--label", "改口：买的就是讨论版", "--data-dir", str(tmp_path)])
    assert res.exit_code == 0 and "与实票不同 0 格" in res.output


def test_retro_line_shows_this_issue_and_the_running_total(tmp_path, monkeypatch):
    z = _issue_26186(tmp_path)
    _mark_all(tmp_path)
    ledger = tmp_path / "ledger.jsonl"
    it.upsert(ledger, *[it.record("26190", c, hits=h, total=3, note="", source="auto：")
                        for c, h in (("undiscussed.draft.wrong", 2), ("undiscussed.draft.right", 0),
                                     ("undiscussed.draft.neutral", 1))])
    # 本期已经在账里也不重复计：累计只取账里其余期＋本期现算
    it.upsert(ledger, it.record("26186", "undiscussed.draft.wrong", hits=99, total=99, source="auto："))
    monkeypatch.setattr(it, "LEDGER", ledger)
    line = final_retro.steps(z, "26186")[-2]
    assert line == ("**未讨论的改动**（只记数，不改规则、不拦票；`undiscussed.*`）："
                    "本期对初稿 17 格：改错 6、改对 1、无影响 10；对讨论版 10 格：改错 4、改对 1、无影响 5"
                    "｜累计 2 期（26186 起）对初稿 20 格：改错 8、改对 1、无影响 11；对讨论版 10 格：改错 4、改对 1、无影响 5"
                    "｜基准：初稿＝停售前最后一版 `<期>-draft.json`「初稿」（同渠道），讨论版＝登记时标的 `discussed`。")
