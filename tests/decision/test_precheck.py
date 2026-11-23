from nutmeg.decision.betslip import load_slips
from nutmeg.decision.precheck import build_slip, precheck, register_reviewed

_FAIR = {str(i): {"home": 0.5, "draw": 0.3, "away": 0.2} for i in range(1, 15)}


def _slip(faces, **kw):
    return build_slip(slip_id=kw.pop("slip_id", "preview"), channel="renjiu",
                      placed_at="2026-10-27", faces=faces, issue="26151", fair=_FAIR, **kw)


def test_precheck_reports_arithmetic_and_v4(tmp_path):
    ten = "3 3 3 3 3 3 3 3 3 3 * * * *"           # 任九 10 场 → V4 否决
    out = precheck(_slip(ten), tmp_path, log=False)
    assert out["notes"] == 10 and out["stake"] == 20   # 任九 >9 场是复式：C(10,9)＝10 注
    assert out["vetoed"] is True
    assert any(v["code"] == "V4" and v["level"] == "veto" for v in out["verdicts"])
    assert out["brake_line"]                       # 月度止损状态行永远在


_NINE = "* 31 * 10 10 * 31 3 3 31 * 10 3 *"     # 3单6双：单 8/9/13，双 2/4/5/7/10/12


def test_precheck_nine_matches_has_p_and_no_v4(tmp_path):
    out = precheck(_slip(_NINE), tmp_path, log=False)
    assert out["notes"] == 64 and out["stake"] == 128
    # 面质量：「3」=0.5，「31」=0.8，「10」=0.5 → 0.5³ × 0.8³ × 0.5³
    assert round(out["p"], 6) == round(0.5 ** 3 * 0.8 ** 3 * 0.5 ** 3, 6)
    assert not any(v["code"] == "V4" for v in out["verdicts"])


def test_register_reviewed_keeps_deviation_and_review_record(tmp_path):
    nine = _NINE
    slip = _slip(nine, slip_id="26151-T1", deviation="fact_self_judged",
                 prediction="门兴 90 分钟赢不了")
    summary = register_reviewed(slip, tmp_path)
    assert "26151-T1" in summary["summary"]
    saved = load_slips(tmp_path, issue="26151")[0]
    assert saved.deviation == "fact_self_judged" and saved.prediction
    assert "review" in saved.diagnosis and "codes" in saved.diagnosis["review"]


def test_precheck_vetoes_a_second_ticket_that_adds_nothing(tmp_path):
    """一期两张上限（2026-11-08）：同面第二张至少中一张增量 0 → 预审否决，登记照收。"""
    register_reviewed(_slip(_NINE, slip_id="26151-T1"), tmp_path)
    out = precheck(_slip(_NINE), tmp_path, log=False)
    assert any(x.startswith("⛔两张上限：第二张") for x in out["discipline"])
    assert out["vetoed"] is True


def test_precheck_vetoes_raising_stakes_right_after_a_win(tmp_path):
    import json

    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {
        "26148": {"stake": 64, "payout": 0}, "26149": {"stake": 64, "payout": 0},
        "26150": {"stake": 64, "payout": 900.0}}}), encoding="utf-8")
    out = precheck(_slip(_NINE), tmp_path, log=False)       # ¥128 > 中奖前均 ¥64
    assert any(x.startswith("⛔中奖后不加码：26150 中奖后第 1 期") for x in out["discipline"])


def test_precheck_reminds_white_doubles_without_vetoing(tmp_path):
    hot = {**_FAIR, "2": {"home": 0.73, "draw": 0.16, "away": 0.11}}
    slip = build_slip(slip_id="preview", channel="renjiu", placed_at="2026-10-27", faces=_NINE,
                      issue="26151", fair=hot)
    out = precheck(slip, tmp_path, log=False)
    assert out["reminders"][0].startswith("ℹ️白防线 0.80：场 2 双 31（一赔条件 0.82）")
    assert not any("白防" in x for x in out["discipline"])


def test_month_brake_reads_the_month_of_a_timestamped_placed_at(tmp_path, monkeypatch):
    """补登跨月的票：`placed_at` 带时刻也要判在它自己的月份，不许静默退回今天。"""
    from nutmeg.decision import account, precheck

    seen = []
    monkeypatch.setattr(account, "pending_ledger",
                        lambda data_dir, month: seen.append(month) or {"n": 0, "stake": 0})
    precheck.month_brake(tmp_path, "2026-10-15T10:00:00+08:00")
    precheck.month_brake(tmp_path, "2026-09-03")
    assert seen == ["2026-10", "2026-09"]


_FOURTEEN = "3 31 3 10 10 3 31 3 3 31 3 3 3 3"       # 胜负彩 2^5＝32 注 ¥64


def _sfc(faces, **kw):
    return build_slip(slip_id=kw.pop("slip_id", "preview"), channel="shengfucai",
                      placed_at="2026-11-24", faces=faces, issue="26169", fair=_FAIR, **kw)


def test_precheck_vetoes_shengfucai_spend_above_100_for_the_issue(tmp_path):
    """P-b3047174（Jun 2026-11-23 签）：胜负彩一期合计只买 ≤¥100；超了预审否决、登记记码不拦。"""
    assert not any("胜负彩上限" in x for x in precheck(_sfc(_FOURTEEN), tmp_path,
                                                       log=False)["discipline"])       # ¥64
    register_reviewed(_sfc(_FOURTEEN, slip_id="26169-T1"), tmp_path)

    out = precheck(_sfc(_FOURTEEN), tmp_path, log=False)                  # 64 + 64 > 100

    assert out["vetoed"] is True
    assert any(x.startswith("⛔胜负彩上限：本期胜负彩合计 ¥128 > ¥100") for x in out["discipline"])
    done = register_reviewed(_sfc(_FOURTEEN, slip_id="26169-T2"), tmp_path)
    assert done["summary"]                                                # 登记是事实，不拦
    codes = load_slips(tmp_path, issue="26169")[-1].diagnosis["review"]["codes"]
    assert "SFCCAP" in codes


def test_the_shengfucai_cap_does_not_touch_renjiu_tickets(tmp_path):
    register_reviewed(_sfc(_FOURTEEN, slip_id="26169-T1"), tmp_path)
    nine = build_slip(slip_id="preview", channel="renjiu", placed_at="2026-11-24", faces=_NINE,
                      issue="26169", fair=_FAIR)
    assert not any("胜负彩上限" in x for x in precheck(nine, tmp_path, log=False)["discipline"])


def test_precheck_vetoes_a_zucai_ticket_above_the_800_slip_cap(tmp_path):
    """宪法 §4「足彩每期单票 ≤¥800」此前只当初稿帽与刹车基数，非刹车期的单票没有检查
    （2026-11-23 盘点，清单 K3）。超了预审否决、登记记码不拦；¥800 整不算超。"""
    nine_doubles = "31 31 31 31 31 31 31 31 31 - - - - -"         # 9 双＝512 注 ¥1,024
    over = build_slip(slip_id="preview", channel="renjiu", placed_at="2026-11-24",
                      faces=nine_doubles, issue="26169", fair=_FAIR)
    out = precheck(over, tmp_path, log=False)
    assert out["vetoed"] is True
    assert any(x.startswith("⛔单票帽：这张 ¥1,024 > 足彩单票基准 ¥800") for x in out["discipline"])

    from nutmeg.decision.bankroll import slip_cap_check

    assert slip_cap_check(800) is None and slip_cap_check(802) is not None
    done = register_reviewed(build_slip(slip_id="26169-T1", channel="renjiu",
                                        placed_at="2026-11-24", faces=nine_doubles,
                                        issue="26169", fair=_FAIR), tmp_path)
    assert done["summary"]                                        # 登记是事实，不拦
    assert "SLIPCAP" in load_slips(tmp_path, issue="26169")[-1].diagnosis["review"]["codes"]
