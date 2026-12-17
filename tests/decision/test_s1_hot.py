"""系统一·判单场景读数与 ≥57% 热门影子版（2026-12-17）。"""
import json

import numpy as np
import pytest
from typer.testing import CliRunner

from nutmeg.decision import s1_hot as sh
from nutmeg.decision import s1_monthly as sm
from nutmeg.decision import s1_weekly as sw
from nutmeg.interfaces.cli import app
from tests.decision.test_s1_weekly import _samples

ALL_OFF = dict.fromkeys(sh.CORE, False)


# ---------------- A 口径 ----------------

def test_hot_uses_the_tier_line_on_proportional_price():
    assert sh.is_hot({"3": 0.57, "1": 0.25, "0": 0.18}, "3")     # 恰在线上算线内
    assert not sh.is_hot({"3": 0.5699, "1": 0.25, "0": 0.1801}, "3")
    assert not sh.is_hot(None, "3") and not sh.is_hot({"3": 0.7}, None)


def test_buckets_never_count_a_missing_signal_as_zero():
    assert sh.buckets(ALL_OFF) == ("core0", "two_no")
    assert sh.buckets({**ALL_OFF, "anchor_fail": True, "warn2": True}) == ("core2", "two_no")
    one_missing = {**ALL_OFF, "hole_gate3": None, "anchor_fail": True}
    assert sh.buckets(one_missing) == ("core_na", "two_no")
    # 已亮 3 条：缺的那条补上也还是 ≥3，照记
    assert sh.buckets({"fatigue_two_step": True, "hole_gate3": True, "anchor_fail": True,
                       "warn2": None}) == ("core3", "two_yes")
    assert sh.buckets({**ALL_OFF, "fatigue_two_step": None}) == ("core_na", "two_na")
    assert sh.buckets({}) == ("core_na", "two_na")                    # 旧卡没有这几条：全缺
    # 12-17 核数的旧读法（缺当 0）只给对数用
    assert sh.buckets({**ALL_OFF, "fatigue_two_step": None}, strict=False) == ("core0", "two_no")


def test_tally_skips_unsettled_and_merges():
    items = [(ALL_OFF, 0.7, True), (ALL_OFF, 0.6, False), (ALL_OFF, 0.65, None),
             ({**ALL_OFF, "fatigue_two_step": True}, 0.8, False)]
    t = sh.tally(items)
    assert t["core0"] == {"n": 2, "market": 1.3, "won": 1}
    assert t["core1"]["n"] == 1 and t["two_yes"] == {"n": 1, "market": 0.8, "won": 0}
    assert t["two_no"]["n"] == 2 and t["core_na"]["n"] == 0
    m = sh.merge([t, t, None])
    assert m["core0"] == {"n": 4, "market": 2.6, "won": 2}
    md = "\n".join(sh.render_table(t, baseline=t, ci={"core0": (-0.1, 0.2)}))
    assert ("| 核心警示 0 条 | 2 | 65.0% | 50.0% | -15.0 | [-10.0, +20.0] | "
            "2 · 65.0% · 50.0% · -15.0 |") in md
    assert "| 核心警示 缺 | 0 | — | — | — | — |" in md


# ---------------- B ≥57% 影子版 ----------------

def test_hot_rows_only_take_hot_favourites_before_cutoff(tmp_path):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    rows = sh.hot_rows(views, cutoff="2026-10-01")
    assert rows and all(v.day < "2026-10-01" and v.fair[v.fav] >= 0.57 for v, _ in rows)
    assert len(rows) == sum(1 for v in views if v.day < "2026-10-01" and v.fair[v.fav] >= 0.57)


def test_design_hot_appends_core_count_with_missing_as_zero(tmp_path):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    X = sh.design_hot(views[:12])
    assert X.shape[1] == len(sh.FEATURES_HOT) and sh.FEATURES_HOT[-1] == sh.COUNT
    j = list(sh.FEATURES).index("anchor_fail")
    expect = [float(bool(sm.design([v])[0][j])) for v in views[:12]]
    assert X[:, -1].tolist() == expect                     # 夹具里只有锚方 fail 会亮
    assert sh.design_hot(views[:12], count=False).shape[1] == len(sh.FEATURES)


def test_oof_situ_drops_the_overall_constant():
    rng = np.random.default_rng(1)
    X = np.zeros((60, 3))
    r = 0.05 + rng.normal(0, 0.01, 60)                     # 只有整体常数，没有局面
    days = [f"2026-10-{1 + i % 20:02d}" for i in range(60)]
    assert np.allclose(sh.oof_situ(X, r, days, 10.0), 0)


def test_fit_hot_and_save_is_shadow_and_never_picked_as_the_daily_model(tmp_path):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    out = sh.fit_and_save(tmp_path, cutoff="2026-11-02", views=views, boot=10)
    assert out.name == "s1-hot57-2026-11-02" and not out.name.startswith(sm.MODEL_PREFIX)
    m = json.loads((out / "model.json").read_text("utf-8"))
    assert m["shadow"] is True and m["target"] == "fav_win" and m["features"][-1] == sh.COUNT
    assert m["n_train"] == len(sh.hot_rows(views, cutoff="2026-11-02"))
    assert m["fit"]["gate"] == sm.GATE and m["situ_only"]["gate"] == sm.GATE
    assert {"oof_vs_market", "situ_oof_vs_market"} <= set(m["without_count"])
    assert {"oof_vs_market_live", "oof_vs_market_raw"} <= set(m["current_on_hot"])
    assert m["baseline"]["note"].startswith("样本内")
    core = [g["n"] for k, g in m["baseline"]["strict"].items() if k.startswith("core")]
    assert sum(core) == m["n_train"]
    assert sm.latest_model(tmp_path, "2026-12-31") is None          # 每日局面卡只认 s1-situ-*
    with pytest.raises(FileExistsError):
        sh.fit_and_save(tmp_path, cutoff="2026-11-02", views=views, boot=10)
    with pytest.raises(ValueError):                                  # 样本表太旧
        sh.fit_and_save(tmp_path, cutoff="2027-01-04", views=views, boot=10)


def test_walk_week_trains_only_before_the_week(tmp_path):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    got = sh.walk_week(views, "2026-10-12", "2026-10-19")
    assert set(got["days"]) <= {f"2026-10-{d}" for d in range(12, 19)}
    assert got["n_train"] == len(sh.hot_rows(views, cutoff="2026-10-12"))
    for k, _ in sh.VARIANTS:
        live, raw = got["pred"][k]
        assert len(live) == len(raw) == got["n"]
        if got["modes"][k] == "market":
            assert np.allclose(live, 0)
    assert sh.walk_week(views, "2026-09-01", "2026-09-08")["skipped"] == "样本不足"


def test_write_curve_and_weekly_section(tmp_path):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    weeks = sw.curve_weeks(views, last_day="2026-11-08")
    model = sh.fit_hot(views, cutoff="2026-11-09", boot=0)
    got = sh.write_curve(tmp_path, name="x-hot57", views=views, weeks=weeks, model=model)
    md = (tmp_path / "s1" / "curve" / "x-hot57" / "curve.md").read_text("utf-8")
    assert "≥57% 版·只留局面" in md and "样本内、规则在同批比赛上定" in md
    assert set(got["pooled"]) == {k for k, _ in sh.VARIANTS}
    with pytest.raises(FileExistsError):
        sh.write_curve(tmp_path, name="x-hot57", views=views, weeks=weeks)
    rep = sw.weekly(tmp_path, week="2026-10-05", views=views)
    assert rep["dir"].endswith("2026-10-05")
    doc = json.loads((tmp_path / "s1" / "weekly" / "2026-10-05" / "report.json").read_text("utf-8"))
    hot = doc["hot57"]
    assert hot["table_version"] == sh.TABLE_VERSION
    assert sum(g["n"] for k, g in hot["table"].items() if k.startswith("two")) == hot["oos"]["n"]
    text = (tmp_path / "s1" / "weekly" / "2026-10-05" / "report.md").read_text("utf-8")
    assert "判单场景读数" in text and "≥57% 热门影子版" in text


def test_cli_s1_hot57_writes_once(tmp_path):
    p, s = _samples(tmp_path)
    args = ["research", "s1-hot57", "--cutoff", "2026-11-09", "--samples", str(p),
            "--scores", str(s), "--boot", "5", "--data-dir", str(tmp_path)]
    res = CliRunner().invoke(app, args)
    assert res.exit_code == 0, res.output
    assert (tmp_path / "models" / "s1-hot57-2026-11-09" / "model.json").exists()
    assert (tmp_path / "s1" / "curve" / "2026-11-09-hot57" / "curve.md").exists()
    again = CliRunner().invoke(app, args)
    assert again.exit_code == 0 and "已存在，跳过拟合" in again.output and "已存在" in again.output
