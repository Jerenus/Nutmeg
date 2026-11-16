"""逐票注金与派奖（钱包对账与泳道表的唯一来源，与 pending_ledger 同口径）。"""
import json

from nutmeg.decision.account import lane_ledger, pending_ledger, slip_book
from nutmeg.decision.betslip import BetSlip, SlipLeg, register_slip

FAIR = {"home": 0.6, "draw": 0.25, "away": 0.15}
LEGS = {"renjiu": 9, "shengfucai": 14, "jczq": 2}


def _slip(data_dir, sid, channel, placed_at, issue="", *, purchased=True):
    """登记一张 ¥2 的票：任九九场单选 / 胜负彩十四场单选 / 竞彩两腿 2串1（注数校验照真的走）。"""
    n = LEGS[channel]
    legs = [SlipLeg(key=str(i), market="had", selections=("home",), fair=FAIR)
            for i in range(1, n + 1)]
    faces = {} if channel == "jczq" else {str(i): "3" for i in range(1, n + 1)}
    register_slip(data_dir, BetSlip(slip_id=sid, channel=channel, placed_at=placed_at,
                                    legs=legs, combo_sizes=(2,) if channel == "jczq" else (),
                                    faces=faces, issue=issue, purchased=purchased))


def test_book_marks_pending_until_the_scoreboard_pays(tmp_path):
    _slip(tmp_path, "R1", "renjiu", "2026-11-17", issue="26166")
    _slip(tmp_path, "J1", "jczq", "2026-11-17T10:00")
    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {
        "26166": {"net": -2, "stake": 2, "slips": [{"id": "R1", "stake": 2, "payout": 0}]}}}),
        encoding="utf-8")
    book = {r["slip_id"]: r for r in slip_book(tmp_path)}
    assert book["R1"]["payout"] == 0 and book["J1"]["payout"] is None
    assert book["R1"]["pending"] is False and book["J1"]["pending"] is True
    assert (book["R1"]["stake"], book["R1"]["issue"], book["J1"]["issue"]) == (2.0, "26166", "")
    lanes = lane_ledger(tmp_path, "2026-11")
    assert lanes["足彩"]["n"] == 1 and lanes["足彩"]["pending"] == 0
    assert lanes["竞彩"]["pending"] == 1


def test_pending_is_exactly_the_pending_ledger(tmp_path):
    """待结口径与 pending_ledger 一致：试玩不在账上；记分牌起点之前的票（散文账结过）不算待结、
    也没有派奖可记；已结的注金以记分牌为准。"""
    _slip(tmp_path, "26122-T1", "renjiu", "2026-09-14", issue="26122")   # 起点之前
    _slip(tmp_path, "26130-T1", "renjiu", "2026-09-27", issue="26130")   # 待结
    _slip(tmp_path, "26130-T2", "renjiu", "2026-09-27", issue="26130")   # 已结，记分牌注金 ¥4
    _slip(tmp_path, "26130-B1", "renjiu", "2026-09-27", issue="26130", purchased=False)
    _slip(tmp_path, "26130-S1", "shengfucai", "2026-09-28", issue="26130")
    _slip(tmp_path, "20261001-J1", "jczq", "2026-10-01")                   # 别的月
    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {
        "26129": {"net": -100, "stake": 100, "slips": "文字描述"},
        "26130": {"net": 6, "stake": 4,
                  "slips": [{"id": "26130-T2", "stake": 4, "payout": 10}]}}}), encoding="utf-8")
    book = {r["slip_id"]: r for r in slip_book(tmp_path)}
    assert "26130-B1" not in book
    assert (book["26122-T1"]["pending"], book["26122-T1"]["payout"]) == (False, None)
    assert (book["26130-T2"]["stake"], book["26130-T2"]["payout"]) == (4.0, 10.0)
    pend = pending_ledger(tmp_path, "2026-09")
    mine = {i: r["stake"] for i, r in book.items()
            if r["pending"] and r["placed_at"][:7] == "2026-09"}
    assert {r["slip_id"]: r["stake"] for r in pend["slips"]} == mine
    lanes = lane_ledger(tmp_path, "2026-09")
    assert sum(b["pending"] for b in lanes.values()) == pend["n"] == 2
    assert lanes["足彩"] == {"n": 4, "stake": 10.0, "payout": 10.0, "pending": 2}
    assert lanes["竞彩"] == {"n": 0, "stake": 0.0, "payout": 0.0, "pending": 0}


def test_empty_data_dir_has_both_lanes_at_zero(tmp_path):
    assert slip_book(tmp_path) == []
    assert lane_ledger(tmp_path, "2026-11") == {
        "竞彩": {"n": 0, "stake": 0.0, "payout": 0.0, "pending": 0},
        "足彩": {"n": 0, "stake": 0.0, "payout": 0.0, "pending": 0}}
