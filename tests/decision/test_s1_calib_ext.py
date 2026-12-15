"""系统一校准器·外部场版（影子）：读外部联赛表、联赛口径的损耗、拟合与并排上卡。"""
import json

import pytest
from typer.testing import CliRunner

from nutmeg.decision import s1_calib_ext as sx
from nutmeg.decision import s1_monthly as sm
from nutmeg.interfaces.cli import app
from tests.decision.test_s1_monthly import _jczq_day, _samples

HEAD = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA"


def _league(tmp_path, n_days: int = 90, per_day: int = 6):
    """一份外部联赛表：强热门（去水约 0.70）一律赢球，其余按日期轮流——热门胜有明确的正偏差。"""
    root = tmp_path / "external" / "football-data" / "2526"
    root.mkdir(parents=True)
    lines = [HEAD]
    for d in range(n_days):
        day = f"{1 + d % 28:02d}/{8 + d // 28:02d}/2025"
        for k in range(per_day):
            strong = k % 2 == 0
            odds = ("1.35,4.90,8.50,1.33,5.00,9.00" if strong else "2.50,3.20,2.90,2.45,3.20,2.95")
            if strong:
                score = "2,0,1,0"
            else:
                score = ("1,1,0,0", "0,1,0,0", "2,1,1,1")[(d + k) % 3]
            lines.append(f"E0,{day},H{k},A{k},{score},{odds}")
    (root / "E0.csv").write_text("\n".join(lines), encoding="utf-8")
    return root.parent


def test_external_rows_reads_prices_scores_and_skips_incomplete_lines(tmp_path):
    root = _league(tmp_path, n_days=2)
    with (root / "2526" / "E0.csv").open("a", encoding="utf-8") as handle:
        handle.write("\nE0,05/08/2025,X,Y,,,,,2.0,3.0,4.0,,,")          # 没有比分 → 丢
        handle.write("\nE0,06/08/2025,X,Y,1,0,,,2.0,3.0,4.0,,,")        # 没有半场、没有收盘 → 留
    rows = sx.external_rows(root)
    assert len(rows) == 13
    first, last = rows[0], rows[-1]
    assert first["day"] == "2025-08-01" and first["ft"] == (2, 0) and first["ht"] == (1, 0)
    assert abs(sum(first["fair"].values()) - 1) < 1e-9 and first["fair"]["3"] > 0.65
    assert set(first["closing"]) == {"3", "1", "0"}
    assert last["closing"] is None and last["ht"] is None and last["ft"] == (1, 0)


def test_external_views_use_league_only_rest_days(tmp_path):
    rows = [{"id": f"r{i}", "day": day, "home": "Alpha", "away": f"B{i}",
             "fair": {"3": 0.6, "1": 0.24, "0": 0.16}, "closing": None, "ft": (1, 0), "ht": None}
            for i, day in enumerate(("2025-08-02", "2025-08-05", "2025-08-30"))]
    views = sx.external_views(rows)
    assert [v.load_fav["rest_days"] for v in views] == [None, 3, 25]
    assert views[0].load_fav["next_days"] == 3 and views[2].load_fav["long_break"] is True
    assert views[1].face == "3" and views[1].research is None and views[1].closing is None


def test_fit_external_learns_the_favourite_bias_from_outcomes_only(tmp_path):
    views = sx.external_views(sx.external_rows(_league(tmp_path)))
    model = sx.fit_external(views, cutoff="2026-01-01", boot=5)
    fav = model["targets"]["fav_win"]
    assert model["features"] == list(sx.EXT_FEATURES) and fav["n"] == len(views)
    assert fav["mode"] != "market"                       # 偏差明确，不照市场
    strong = next(v for v in views if v.fair["3"] > 0.65)
    assert sx.predict_ext(fav, strong) > 0.05            # 强热门一律赢球 → 往上修
    card = sx.predict(model, strong)
    assert card["fav_win"]["p"] > card["fav_win"]["base"] and "clv_fav" in card
    # 截止日之前没有行的目标照常跳过，不抛错
    empty = sx.fit_external(views, cutoff="2000-01-01", boot=0)
    assert all("skipped" in m for m in empty["targets"].values())


def test_fit_and_save_writes_its_own_dir_and_refuses_overwrite_or_missing_data(tmp_path):
    with pytest.raises(ValueError, match="外部联赛表"):
        sx.fit_and_save(tmp_path, cutoff="2026-01-01", boot=0)
    _league(tmp_path)
    out = sx.fit_and_save(tmp_path, cutoff="2026-01-01", boot=5)
    assert out.name == "s1-ext-2026-01-01"
    model = json.loads((out / "model.json").read_text("utf-8"))
    assert model["version"] == sx.EXT_VERSION and model["rows"]["n"] == 540
    with pytest.raises(FileExistsError):
        sx.fit_and_save(tmp_path, cutoff="2026-01-01", boot=0)
    assert sx.latest_model(tmp_path, "2026-06-01") == out
    assert sx.latest_model(tmp_path, "2025-12-31") is None
    assert sm.latest_model(tmp_path, "2026-06-01") is None      # 现役模型的查找不受它影响


def test_card_gets_a_second_column_only_when_an_external_model_is_given(tmp_path):
    p, s = _samples(tmp_path)
    model_dir = sm.fit_and_save(tmp_path, cutoff="2026-10-20", samples=p, scores=s, boot=10)
    _league(tmp_path)
    ext_dir = sx.fit_and_save(tmp_path, cutoff="2026-01-01", boot=5)
    _, rp = _jczq_day(tmp_path)
    plain = sm.score_research(rp, data_dir=tmp_path, model_dir=model_dir,
                              now="2026-11-30T14:00:00+08:00")
    assert "predictions_ext" not in plain and "model_ext" not in plain
    both = sm.score_research(rp, data_dir=tmp_path, model_dir=model_dir, ext_model_dir=ext_dir,
                             now="2026-11-30T14:00:00+08:00")
    assert both["predictions"] == plain["predictions"]           # 现役那一栏一个数不变
    assert both["model_ext"]["dir"] == "s1-ext-2026-01-01" and both["shadow"] is True
    assert {"fav_win", "draw"} <= set(both["predictions_ext"])


def test_cli_fit_also_fits_the_external_model_and_situations_shows_both(tmp_path):
    p, s = _samples(tmp_path)
    run = CliRunner().invoke
    args = ["research", "s1-fit", "--cutoff", "2026-10-20", "--samples", str(p),
            "--scores", str(s), "--boot", "5", "--data-dir", str(tmp_path)]
    r = run(app, args)                                   # 没有外部联赛表：现役照常，外部场版跳过
    assert r.exit_code == 0 and "外部场版跳过" in r.output, r.output
    assert not (tmp_path / "models" / "s1-ext-2026-10-20").exists()
    _league(tmp_path)
    r = run(app, [*args, "--skip-existing"])             # 现役已在，只补外部场版
    assert r.exit_code == 0 and "s1-ext-2026-10-20" in r.output, r.output
    assert (tmp_path / "models" / "s1-ext-2026-10-20" / "model.json").exists()
    r = run(app, [*args, "--skip-existing"])             # 两个都在：都跳过，不报错
    assert r.exit_code == 0, r.output
    _jczq_day(tmp_path)
    r = run(app, ["research", "situations", "--day", "2026-11-30", "--now",
                  "2026-11-30T14:00:00+08:00", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "外部场版 s1-ext-2026-10-20" in r.output, r.output
    card = json.loads(next((tmp_path / "jczq" / "daily" / "2026-11-30").glob("situ-*.json"))
                      .read_text("utf-8"))
    assert card["predictions_ext"] and card["predictions"]


def test_monthly_report_grades_both_columns_side_by_side(tmp_path):
    p, s = _samples(tmp_path)
    model_dir = sm.fit_and_save(tmp_path, cutoff="2026-10-01", samples=p, scores=s, boot=5)
    _league(tmp_path)
    ext_dir = sx.fit_and_save(tmp_path, cutoff="2026-01-01", boot=5)
    day = tmp_path / "jczq" / "daily" / "2026-10-05"
    day.mkdir(parents=True)
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {
        f"周日00{j}": {"kickoff_bj": "2026-10-05T20:00:00+08:00", "match_id": f"m34-{j}"}
        for j in range(3)}}))
    for k in range(3):
        rp = day / f"research-周日00{k}.json"
        rp.write_text(json.dumps({"captured_at": "2026-10-05T12:00:00+08:00",
                                  "price_given": {"home": 0.6, "draw": 0.24, "away": 0.16}}))
        sm.score_research(rp, data_dir=tmp_path, model_dir=model_dir, ext_model_dir=ext_dir,
                          now="2026-10-05T12:00:00+08:00")
    rep = sm.monthly(tmp_path, month="2026-10", samples=p, scores=s, boot=5)
    ext = rep["grade"]["ext"]
    assert ext["fav_win"]["n"] == 3 and "ext_vs_live" in ext["fav_win"]
    text = (tmp_path / "s1" / "monthly" / "2026-10" / "report.md").read_text("utf-8")
    assert "外部场版并排" in text
