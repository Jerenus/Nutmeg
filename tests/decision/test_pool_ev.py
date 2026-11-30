"""胜负彩滚存期望行：奖池层面返还＝0.64＋滚入÷销量（税前）。"""
import pytest

from nutmeg.decision.pool_ev import carried_in, pool_line, pool_return, sales_forecast


def _row(sale, pool_after, first=(10, 500000.0), second=(300, 4000.0)):
    return {"sale_amount_sfc": sale, "pool_after": pool_after,
            "sfc_first": {"stake_count": first[0], "stake_amount": first[1]},
            "sfc_second": {"stake_count": second[0], "stake_amount": second[1]}}


PRIZES = {
    "26001": _row(20_000_000.0, 0.0),
    "26002": _row(18_000_000.0, 0.0),
    "26003": _row(22_000_000.0, 9_000_000.0, first=(0, 0.0)),   # 无人中一等 → 滚存 900 万
}


def test_carried_in_is_previous_issue_pool_balance():
    assert carried_in(PRIZES, "26004") == 9_000_000.0
    assert carried_in(PRIZES, "26003") == 0.0
    assert carried_in(PRIZES, "26001") is None                 # 上一期不在缓存 → 不猜


def test_sales_forecast_is_median_of_recent_issues():
    assert sales_forecast(PRIZES, "26004") == 20_000_000.0
    assert sales_forecast(PRIZES, "26003") == 19_000_000.0     # 只用更早的期


def test_pool_return_pre_and_post_tax():
    pre, post = pool_return(0.0, 20_000_000.0, taxed_first=1.0, taxed_second=0.0)
    assert pre == pytest.approx(0.64)
    assert post == pytest.approx(0.448 * 0.8 + 0.192)
    pre, post = pool_return(9_000_000.0, 20_000_000.0, taxed_first=1.0, taxed_second=0.5)
    assert pre == pytest.approx(0.64 + 0.45)
    assert post == pytest.approx((0.448 + 0.45) * 0.8 + 0.192 * 0.9)


def test_pool_line_reports_rollover_and_break_even():
    line = pool_line(PRIZES, "26004")
    assert "滚入 ¥9,000,000" in line and "÷销量 0.45" in line
    assert "税前 109%" in line and "过税前保本线" in line
    assert "无滚入" in pool_line(PRIZES, "26003")
    assert "上一期奖池余额未知" in pool_line(PRIZES, "26001")


def test_carried_in_crosses_the_year_boundary():
    """每年第一期的上一期是上一年的最后一期（期号不连续）。"""
    prizes = {"26190": {"pool_after": 1.0}, "26191": {"pool_after": 5_000_000.0},
              "27001": {"pool_after": 0.0}}
    assert carried_in(prizes, "27001") == 5_000_000.0
    assert carried_in(prizes, "27002") == 0.0
    assert carried_in({"27001": {"pool_after": 0.0}}, "27001") is None      # 上一年不在缓存


def test_rollover_note_only_speaks_when_money_rolled_in(tmp_path):
    """P-474aed15（26167）：上一期一等奖无人中、544 万滚入本期，停售前没有任何一屏显示。
    有滚入才给一行（面板与倒计时原样带上）；无滚入、上一期未开都不出声。"""
    import json

    from nutmeg.decision.pool_ev import rollover_note

    z = tmp_path / "zucai"
    z.mkdir()
    assert rollover_note(z, "26167") is None                      # 没有缓存
    issues = {"26165": {"pool_after": 0.0, "sale_amount_sfc": 12_000_000.0},
              "26166": {"pool_after": 5_441_718.02, "sale_amount_sfc": 12_146_692.0}}
    (z / "official-prizes.json").write_text(json.dumps({"issues": issues}), "utf-8")
    assert rollover_note(z, "26166") is None                      # 上一期无滚入
    note = rollover_note(z, "26167")
    assert note and "滚入 ¥5,441,718" in note
    assert rollover_note(z, "26168") is None                      # 上一期（26167）未开奖


def test_rollover_note_never_raises_and_stays_silent_when_sales_cannot_be_estimated(tmp_path):
    """只展示的一行：缓存写坏或销量估不出时不出声，也不能带掉停售倒计时推送。"""
    import json

    from nutmeg.decision.pool_ev import rollover_note

    z = tmp_path / "zucai"
    z.mkdir()
    (z / "official-prizes.json").write_text(json.dumps({"issues": {
        "26166": {"pool_after": 5_000_000.0, "sale_amount_sfc": "坏值"}, "26167": {}}}), "utf-8")
    assert rollover_note(z, "26167") is None
    (z / "official-prizes.json").write_text(json.dumps({"issues": {"26166": {
        "pool_after": 5_000_000.0}}}), "utf-8")
    assert rollover_note(z, "26167") is None          # 有滚入但没有任何销量记录：不估、不出声
