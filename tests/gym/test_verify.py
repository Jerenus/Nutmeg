"""gym verify 只回放竞彩与任九/胜负彩；进球彩（只入账的渠道）不进回放，也不进对账合计。"""
import json

from nutmeg.decision.precheck import build_slip, register_reviewed
from nutmeg.decision.retro_encoder import encode_jqc_issue
from nutmeg.gym.verify import verify_real


def test_a_jinqiucai_ticket_does_not_break_the_scoreboard_reproduction(tmp_path):
    slip = build_slip(slip_id="26242-JQC1", channel="jinqiucai", placed_at="2026-11-22",
                      faces="13 13 13 23 02 13 3 12", issue="26242")
    register_reviewed(slip, tmp_path)
    encode_jqc_issue(tmp_path, "26242", draw="3＋ 0 3＋ 1 3＋ 3＋ 3＋ 2", day="2026-11-22")
    assert json.loads((tmp_path / "scoreboard.json").read_text("utf-8"))["tickets"]["jqc-26242"]

    out = verify_real(tmp_path)

    assert out["slips"] == 0 and out["unsupported"] == []
    assert out["period_scoreboard_total"] == 0 and not out["period_diff"]
