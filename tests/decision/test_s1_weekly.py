"""系统一工作版·每周：周界、样本外读数不泄漏、只新增读数文件、学习曲线与新旧口径并排、CLI。"""
import json

import numpy as np
import pytest
from typer.testing import CliRunner

from nutmeg.decision import s1_monthly as sm
from nutmeg.decision import s1_weekly as sw
from nutmeg.decision.s1_calib import TARGETS
from nutmeg.interfaces.cli import app


def _samples(tmp_path, start="2026-09-01", n_days=70, per_day=6):
    from datetime import date, timedelta
    rows = []
    d0 = date.fromisoformat(start)
    for d in range(n_days):
        day = (d0 + timedelta(days=d)).isoformat()
        for k in range(per_day):
            fav_home = (d + k) % 2 == 0
            fair = ({"3": 0.6, "1": 0.24, "0": 0.16} if fav_home
                    else {"3": 0.2, "1": 0.27, "0": 0.53})
            face = ["3", "1", "0"][(d * 7 + k) % 3]
            ft = {"3": [2, 1], "1": [1, 1], "0": [0, 1]}[face]
            rows.append({"key": f"m{d}-{k}", "match_id": f"m{d}-{k}", "date": day,
                         "home": f"H{d}{k}", "away": f"A{d}{k}",
                         "kickoff": f"{day}T20:00:00+08:00", "competition": "Serie A",
                         "price_read_time": {"fair": fair},
                         "price_closing": {"fair": fair, "src": "closing_odds.sharp"},
                         "research": {"prospective": True,
                                      "anchor_integrity": "fail" if k == 0 else "pass"},
                         "result": {"face": face, "ft": ft, "ht": [0, 0]}})
    p = tmp_path / "samples.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    s = tmp_path / "scores.json"
    s.write_text("{}", encoding="utf-8")
    return p, s


def test_monday_and_plus():
    assert sw.monday("2026-12-15") == "2026-12-14"      # 周二 → 周一
    assert sw.monday("2026-12-14") == "2026-12-14"
    assert sw.monday("2026-12-20") == "2026-12-14"      # 周日仍属本周
    assert sw.plus("2026-12-14", -7) == "2026-12-07"


def test_score_window_trains_only_before_the_window(tmp_path):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    got = sw.score_window(views, "2026-10-05", "2026-10-12")
    sc = got["fav_win"]
    assert set(sc.days) <= {f"2026-10-{d:02d}" for d in range(5, 12)} and len(sc.days) == 42
    n_before = sum(1 for v in views if v.day < "2026-10-05")
    assert sc.n_train == n_before
    # 照市场时现役预测为 0，拟合值不一定为 0
    if sc.mode == "market":
        assert np.allclose(sc.p, 0)


def test_weekly_writes_once_and_refuses_non_monday(tmp_path):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    rep = sw.weekly(tmp_path, week="2026-10-05", views=views, model_note="x")
    d = tmp_path / "s1" / "weekly" / "2026-10-05"
    assert (d / "report.md").exists() and "vs_market_raw" in rep["oos"]["fav_win"]
    first = (d / "report.json").read_bytes()
    again = sw.weekly(tmp_path, week="2026-10-05", views=views)
    assert again["skipped"] == "已存在" and (d / "report.json").read_bytes() == first
    with pytest.raises(ValueError):
        sw.weekly(tmp_path, week="2026-10-06", views=views)


def test_curve_weeks_start_after_min_rows_and_end_on_full_weeks(tmp_path):
    p, s = _samples(tmp_path)                             # 09-01 起每天 6 场，到 11-09
    views, _ = sm.load_views(p, s)
    weeks = sw.curve_weeks(views, last_day="2026-11-08")
    assert weeks[0] == "2026-09-14"                       # 第 50 场在 09-09（周三）→ 下周一
    assert weeks[-1] == "2026-11-02" and all(sw.monday(w) == w for w in weeks)


def test_learning_curve_and_paired_features(tmp_path):
    from nutmeg.decision.s1_situations import FEATURES_V1
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    weeks = sw.curve_weeks(views, last_day="2026-11-08")[-3:]
    new = sw.learning_curve(views, weeks)
    old = sw.learning_curve(views, weeks, feats=FEATURES_V1)
    summ = sw.summarize_curve(new, weeks)
    assert summ["fav_win"]["all"]["n"] == 3 * 42
    assert summ["fav_win"]["slope"]["pct_per_100"] is not None
    paired = sw.paired_features(old, new)
    assert set(paired) == {t.id for t in TARGETS}
    assert paired["fav_win"]["n"] == 3 * 42
    # 合成数据里 v2 标签全缺（按 0 计）：新旧两套预测逐场相同，配对差为 0
    assert abs(paired["fav_win"]["raw_pct"]) < 1e-9


def test_write_curve_refuses_existing(tmp_path):
    p, s = _samples(tmp_path)
    views, _ = sm.load_views(p, s)
    weeks = sw.curve_weeks(views, last_day="2026-11-08")[-2:]
    got = sw.write_curve(tmp_path, asof="2026-11-09", views=views, weeks=weeks)
    assert (tmp_path / "s1" / "curve" / "2026-11-09" / "curve.md").exists()
    assert got["paired_v2_minus_v1"] is not None
    with pytest.raises(FileExistsError):
        sw.write_curve(tmp_path, asof="2026-11-09", views=views, weeks=weeks)
    again = sw.write_curve(tmp_path, asof="2026-11-09", views=views, weeks=weeks,
                           name="2026-11-09-ci95", compare=False)     # 补跑另存，不碰原来那份
    assert again["dir"].endswith("2026-11-09-ci95") and again["gate"] == "ci95"
    assert (tmp_path / "s1" / "curve" / "2026-11-09" / "curve.md").exists()


def test_cli_s1_weekly_fits_reports_and_skips_on_rerun(tmp_path):
    p, s = _samples(tmp_path)                             # 最晚赛果 2026-11-08（周日）
    args = ["research", "s1-weekly", "--today", "2026-11-10", "--samples", str(p),
            "--scores", str(s), "--boot", "5", "--data-dir", str(tmp_path)]
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0, r.output
    assert (tmp_path / "models" / "s1-situ-2026-11-09" / "model.json").exists()
    assert (tmp_path / "s1" / "weekly" / "2026-11-02" / "report.md").exists()
    assert (tmp_path / "s1" / "curve" / "2026-11-09" / "curve.md").exists()
    assert "学习曲线" in r.output
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0, r.output
    assert r.output.count("已存在") >= 3
