"""对照账（清单 M2）：每列＝如果那样做。"""
from types import SimpleNamespace

from nutmeg.decision.compare_ledger import compare_issue, render_compare


def _slip(slip_id, stake, codes=None, vetoed=None):
    review = None if codes is None else {"codes": codes, "vetoed": bool(codes) if vetoed is None
                                         else vetoed}
    return SimpleNamespace(slip_id=slip_id, stake_yuan=stake, diagnosis={"review": review})


def test_each_column_keeps_only_the_tickets_that_rule_would_have_let_through():
    slips = [_slip("T1", 400, ["V2"]),               # 审票否决
             _slip("T2", 300, ["STOP", "BRAKE"]),    # 钱的纪律否决：这张中了
             _slip("T3", 100, []),                   # 没被否决
             _slip("T4", 50, None)]                  # 登记时没存审票结论：当作没被否决
    settled = {"T1": {"stake": 400, "payout": 0.0}, "T2": {"stake": 300, "payout": 9000.0},
               "T3": {"stake": 100, "payout": 0.0}, "T4": {"stake": 50, "payout": 0.0}}
    got = compare_issue(slips, settled)
    assert got["actual"] == (4, 850.0, 9000.0)
    assert got["obey_review"] == (3, 450.0, 9000.0)          # 不买 T1
    assert got["obey_money"] == (3, 550.0, 0.0)              # 不买 T2：中的那张没了
    assert got["obey_stop"] == (3, 550.0, 0.0)
    assert got["obey_all"] == (2, 150.0, 0.0)


def test_an_issue_with_an_unsettled_ticket_stays_out_of_every_column():
    slips = [_slip("T1", 400, []), _slip("T2", 300, [])]
    assert compare_issue(slips, {"T1": {"stake": 400, "payout": 0.0}}) is None
    assert compare_issue(slips, {"T1": {"stake": 400, "payout": 0.0},
                                 "T2": {"stake": 300, "payout": None}}) is None


def test_render_shows_the_gap_to_actual_and_says_what_was_left_out():
    col = {"issues": 1, "tickets": 1, "stake": 100.0, "payout": 0.0, "net": -100.0,
           "hit_issues": []}
    actual = {"issues": 2, "tickets": 3, "stake": 500.0, "payout": 900.0, "net": 400.0,
              "hit_issues": ["26152"]}
    report = {"start": "26136", "end": None,
              "columns": {k: (actual if k == "actual" else col) for k in (
                  "actual", "obey_review", "obey_money", "obey_stop", "obey_all", "machine",
                  "flat")},
              "pending_issues": ["26169"], "no_review_tickets": 2,
              "per_issue": [{"issue": "26152", "actual": 400.0, "obey_all": -100.0,
                             "machine": 0.0}]}
    text = render_compare(report)
    assert "| 实际 | 2 | 3 | 500 | 900 | +400 | — | 26152 |" in text
    assert "| 空仓 | 1 | 1 | 100 | 0 | -100 | -500 | — |" in text
    assert "没存审票结论的票 2 张" in text and "26169" in text
