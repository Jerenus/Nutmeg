"""F27 盲读（Jun 2026-12-21「藏起来，只显示进度」）：F27 计数范围的 ≥3 组场在每期对照记录、
滚动汇总、周报（含回放）三处都看不到开出，也不能用合计减 0/1/2 组反推出来。"""
import json

import pytest

from nutmeg.decision import match_prospective as mp
from nutmeg.decision import s1_check as c
from nutmeg.decision import s1_hot as sh
from nutmeg.decision import s1_monthly as sm
from nutmeg.decision import s1_weekly as sw
from tests.decision.test_s1_check import BEFORE, ISSUE, _issue, _model
from tests.decision.test_s1_weekly import _samples

OFF = dict.fromkeys(sh.CORE, False)
ON3 = {**OFF, "fatigue_two_step": True, "hole_gate3": True, "anchor_fail": True}


def _no_leak(t: dict) -> None:
    """两套分组（核心警示五行、翻车两步三行）的场数、市场、开出各自相加相等：合计里没有藏起来的场。"""
    for k in ("n", "won", "market"):
        core = sum(t[g][k] for g in ("core0", "core1", "core2", "core3", "core_na"))
        two = sum(t[g][k] for g in ("two_yes", "two_no", "two_na"))
        assert core == pytest.approx(two)


def test_f27_from_is_the_registry_start():
    assert sh.f27_from() == mp.F27["date_from"] == "2026-12-22"
    assert sh.f27_blind(ON3, "2026-12-22") and not sh.f27_blind(ON3, "2026-12-21")
    assert not sh.f27_blind({**OFF, "warn2": True}, "2027-01-05")      # 0/1/2 组照旧
    assert not sh.f27_blind(ON3, None)


def test_tally_moves_counted_core3_out_of_every_row():
    items = [(ON3, 0.70, True, "2026-12-18"),      # 登记前：背景，照旧在 ≥3 行
             (ON3, 0.66, False, "2026-12-22"),     # F27 计数场
             (ON3, 0.60, True, "2027-01-03"),      # F27 计数场
             (OFF, 0.62, True, "2026-12-23"),
             ({**OFF, "warn2": True}, 0.58, False, "2026-12-24")]
    t = sh.tally(items)
    assert t["f27"] == {"n": 2}
    assert t["core3"] == {"n": 1, "market": 0.7, "won": 1}
    assert t["two_yes"] == {"n": 1, "market": 0.7, "won": 1}             # 翻车两步也不含计数场
    assert t["core0"]["n"] == t["core1"]["n"] == 1
    _no_leak(t)
    m = sh.merge([t, t])
    assert m["f27"] == {"n": 4} and m["core3"]["n"] == 2
    _no_leak(m)
    md = "\n".join(sh.render_table(m, progress="≥3 组 4/25 场"))
    assert "| 核心警示 ≥3 条（登记前的场，背景，不计数） | 2 |" in md
    assert "本表 4 场，不进上面任何一行" in md and "F27 进度 ≥3 组 4/25 场" in md
    assert "rsi grade --exp F27" in md


def test_issue_record_and_rolling_hide_the_counted_match(tmp_path, monkeypatch):
    model, p, s = _model(tmp_path)
    r1, _ = _issue(tmp_path)
    library = c.load_library(tmp_path, p, s)
    sm.score_research(r1, data_dir=tmp_path, model_dir=model, now=BEFORE, library=library)
    (tmp_path / "zucai" / "official-results.json").write_text(json.dumps({ISSUE: "3 0"}), "utf-8")
    # 测试期（2026-12-20 开球）当作登记后、第 1 场的核心警示当作 ≥3
    monkeypatch.setattr(sh, "f27_from", lambda: "2026-12-01")
    real = sh.buckets
    monkeypatch.setattr(sh, "buckets",
                        lambda st, strict=True: ("core3", real(st, strict=strict)[1]))
    assert c.write_issue_record(tmp_path, ISSUE, library=library)["status"] == "written"
    rec = json.loads(c.issue_record_path(tmp_path, ISSUE).read_text("utf-8"))
    t = rec["hot57"]["tally"]
    assert t["f27"] == {"n": 1} and all(t[g]["n"] == 0 for g, _ in sh.GROUPS)
    assert rec["readings"]["signals"] == {} and rec["readings"]["signals_skip_f27"] == 1
    md = c.issue_record_path(tmp_path, ISSUE).with_suffix(".md").read_text("utf-8")
    assert "F27 计数场·不显示" in md and "官方彩果 `· 0`" in md
    assert "3·热门胜" not in md and "热门打出 1" not in md
    assert "逐信号小计不含 F27 计数场 1 场" in md and "本表 1 场" in md
    roll = json.loads((tmp_path / "s1" / "issues" / "rolling.json").read_text("utf-8"))
    assert roll["hot57"]["tally"]["f27"] == {"n": 1} and roll["signals_skip_f27"] == 1
    _no_leak(roll["hot57"]["tally"])
    text = (tmp_path / "s1" / "issues" / "rolling.md").read_text("utf-8")
    assert "| 核心警示 ≥3 条（登记前的场，背景，不计数） | 0 |" in text
    assert "本表 1 场" in text and "热门打出" in text and "| 1 | 1 |" not in text


def test_weekly_and_curve_hide_counted_matches_and_the_week_residual(tmp_path, monkeypatch):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    hidden_day = "2026-10-06"
    monkeypatch.setattr(sh, "f27_blind", lambda st, day: day == hidden_day)
    rep = sw.weekly(tmp_path, week="2026-10-05", views=views)
    doc = json.loads((tmp_path / "s1" / "weekly" / "2026-10-05" / "report.json").read_text("utf-8"))
    hot, oos = doc["hot57"]["table"], doc["hot57"]["oos"]
    week_items = sh.view_items(views, start="2026-10-05", end="2026-10-12")
    k = sum(1 for _, _, _, d in week_items if d == hidden_day)
    assert k > 0 and hot["f27"] == {"n": k} and oos["n_blind"] == k
    _no_leak(hot)
    vis = sum(hot[g]["n"] for g in ("two_yes", "two_no", "two_na"))
    assert vis == oos["n"] - k
    # 「本周 实际 − 市场」只由表里看得见的场组成：用它减 0/1/2 组反推不出藏起来的场
    resid = (sum(hot[g]["won"] for g in ("two_yes", "two_no", "two_na"))
             - sum(hot[g]["market"] for g in ("two_yes", "two_no", "two_na"))) / vis
    assert oos["mean_resid"] == pytest.approx(resid, abs=1e-6)
    md = (tmp_path / "s1" / "weekly" / "2026-10-05" / "report.md").read_text("utf-8")
    assert f"本表 {k} 场" in md and f"不含 F27 计数场 {k}" in md
    assert rep["dir"].endswith("2026-10-05")
    weeks = sw.curve_weeks(views, last_day="2026-11-08")
    model = sh.fit_hot(views, cutoff="2026-11-09", boot=0)
    assert model["baseline"]["strict"]["f27"]["n"] >= k and model["open_resid"]["n_blind"] >= k
    _no_leak(model["baseline"]["strict"])
    sh.write_curve(tmp_path, name="x-hot57", views=views, weeks=weeks, model=model)
    curve = (tmp_path / "s1" / "curve" / "x-hot57" / "curve.md").read_text("utf-8")
    assert "不含 F27 计数场" in curve and "本表" in curve
