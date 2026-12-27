"""系统一工作版：拟合存盘、局面卡侧车（不动已有文件）、月报与 CLI。"""
import json

import pytest
from typer.testing import CliRunner

from nutmeg.decision import s1_monthly as sm
from nutmeg.decision.research_supplement import situ_path
from nutmeg.interfaces.cli import app


def _samples(tmp_path, n_days=60):
    rows = []
    for d in range(n_days):
        day = f"2026-{9 + d // 30:02d}-{1 + d % 30:02d}"
        for k in range(6):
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


NOW = "2026-11-30T14:00:00+08:00"
FAIR = {"price_read_time": {"fair": {"3": .5, "1": .3, "0": .2}}}


def test_load_views_dedups_ghost_rows(tmp_path):
    rows = [
        {"key": "ghost", "match_id": "g", "date": "2026-11-28", "home": "H", "away": "A",
         "kickoff": "2026-11-30T20:00:00+08:00", **FAIR},
        {"key": "real", "match_id": "r", "date": "2026-11-30", "home": "H", "away": "A",
         "kickoff": "2026-11-30T20:00:00+08:00", **FAIR,
         "research": {"prospective": True}, "result": {"face": "3", "ft": [1, 0]}},
    ]
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    views, index = sm.load_views(p, tmp_path / "missing.json")
    assert len(views) == 1 and views[0].key == "real"
    assert index["g"] is index["r"]


def _two_names(day):
    return [{"key": f"a{day}", "match_id": f"a{day}", "date": day, "home": "国安", "away": "叻武里",
             "kickoff": f"{day}T20:00:00+08:00", **FAIR},
            {"key": f"b{day}", "match_id": f"b{day}", "date": day, "home": "北京国安",
             "away": "叻武里", "kickoff": f"{day}T20:00:00+08:00", **FAIR,
             "research": {"prospective": True},
             "result": {"face": "3", "ft": [1, 0]}}]


def test_two_spellings_of_one_match_are_one_view_from_the_start_day_only(tmp_path):
    """起用日以前的场照旧各算一场：已写好的模型与旧期读数不跟着变。"""
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join(json.dumps(r) for d in ("2026-12-01", "2026-12-28")
                           for r in _two_names(d)), encoding="utf-8")
    views, index = sm.load_views(p, tmp_path / "missing.json")
    assert [v.key for v in views] == ["a2026-12-01", "b2026-12-01", "b2026-12-28"]
    assert index["a2026-12-28"] is index["b2026-12-28"]


def test_a_result_is_found_by_every_match_id_of_the_same_match(tmp_path):
    """留下的那行没有 match_id：按视图查这场永远「待赛果」，按索引查得到（F30）。"""
    from nutmeg.decision import first_impression as fi
    from nutmeg.decision import match_prospective as mp

    ghost, real = _two_names("2026-12-28")
    real["match_id"] = None
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in (ghost, real)), encoding="utf-8")
    scores = tmp_path / "missing.json"
    assert fi.results_of(mp.load(p, scores)) == {}
    assert fi.results_of(mp.load_index(p, scores)) == {"a2026-12-28": "3"}


def test_fit_and_save_writes_new_dir_and_refuses_overwrite(tmp_path):
    p, s = _samples(tmp_path)
    out = sm.fit_and_save(tmp_path, cutoff="2026-10-20", samples=p, scores=s, boot=20)
    assert out.name == "s1-situ-2026-10-20" and (out / "model.json").exists()
    model = json.loads((out / "model.json").read_text())
    assert {"fav_win", "draw", "clv_fav"} <= set(model["targets"])
    assert model["n_train"] > 0 and model["cutoff"] == "2026-10-20"
    with pytest.raises(FileExistsError):
        sm.fit_and_save(tmp_path, cutoff="2026-10-20", samples=p, scores=s, boot=20)
    assert sm.latest_model(tmp_path, "2026-11-30") == out
    assert sm.latest_model(tmp_path, "2026-10-01") is None


def _jczq_day(tmp_path):
    day = tmp_path / "jczq" / "daily" / "2026-11-30"
    day.mkdir(parents=True)
    research = {"anchor_integrity": "fail", "captured_at": "2026-11-30T13:00:00+08:00",
                "price_given": {"home": 0.25, "draw": 0.25, "away": 0.5}}
    rp = day / "research-周一001.json"
    rp.write_text(json.dumps(research), encoding="utf-8")
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {"周一001": {
        "competition": "Serie A", "kickoff_bj": "2026-12-01T01:30:00+08:00",
        "match_id": "x1"}}}), encoding="utf-8")
    (day / "team-load.json").write_text(json.dumps({"rows": {"周一001": {
        "home_load": {"rest_days": 6}, "away_load": {"rest_days": 3}}}}), encoding="utf-8")
    return day, rp


def test_score_research_writes_sidecar_and_leaves_inputs(tmp_path):
    p, s = _samples(tmp_path)
    model_dir = sm.fit_and_save(tmp_path, cutoff="2026-10-20", samples=p, scores=s, boot=20)
    day, rp = _jczq_day(tmp_path)
    before = {q: q.read_bytes() for q in day.iterdir()}
    doc = sm.score_research(rp, data_dir=tmp_path, model_dir=model_dir,
                            now="2026-11-30T14:00:00+08:00")
    assert situ_path(rp).exists() and doc["shadow"] is True
    assert doc["situations"]["anchor_fail"] is True and doc["match_id"] == "x1"
    assert doc["situations"]["fav_short_rest"] is True and doc["fav"] == "0"
    assert "clv_fav" in doc["predictions"] and doc["model"]["cutoff"] == "2026-10-20"
    for q, b in before.items():
        assert q.read_bytes() == b


def test_score_without_model_still_writes_situations(tmp_path):
    _, rp = _jczq_day(tmp_path)
    doc = sm.score_research(rp, data_dir=tmp_path, model_dir=None, now="2026-11-30T14:00:00+08:00")
    assert doc["predictions"] is None and "anchor_fail" in doc["on"]


def test_monthly_report_and_grading(tmp_path):
    p, s = _samples(tmp_path)
    model_dir = sm.fit_and_save(tmp_path, cutoff="2026-10-01", samples=p, scores=s, boot=10)
    day = tmp_path / "jczq" / "daily" / "2026-10-05"
    day.mkdir(parents=True)
    for k in range(3):
        rp = day / f"research-周日00{k}.json"
        rp.write_text(json.dumps({"captured_at": "2026-10-05T12:00:00+08:00",
                                  "price_given": {"home": 0.6, "draw": 0.24, "away": 0.16}}))
        (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {
            f"周日00{j}": {"kickoff_bj": "2026-10-05T20:00:00+08:00", "match_id": f"m34-{j}"}
            for j in range(3)}}))
        sm.score_research(rp, data_dir=tmp_path, model_dir=model_dir,
                          now="2026-10-05T12:00:00+08:00")
    rep = sm.monthly(tmp_path, month="2026-10", samples=p, scores=s, boot=10)
    d = tmp_path / "s1" / "monthly" / "2026-10"
    assert (d / "report.md").exists() and (d / "style.md").exists()
    assert rep["oos"]["fav_win"]["n"] > 0
    assert rep["grade"]["sidecars"] == 3 and rep["grade"]["clv_fav"]["n"] == 3


def test_cli_fit_situations_monthly(tmp_path):
    p, s = _samples(tmp_path)
    run = CliRunner().invoke
    r = run(app, ["research", "s1-fit", "--cutoff", "2026-10-20", "--samples", str(p),
                  "--scores", str(s), "--boot", "20", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "热门胜" in r.output
    _jczq_day(tmp_path)
    r = run(app, ["research", "situations", "--day", "2026-11-30", "--now", NOW,
                  "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "强队骨架缺人" in r.output
    r = run(app, ["research", "s1-monthly", "--month", "2026-10", "--samples", str(p),
                  "--scores", str(s), "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "report.md" in r.output


def test_fit_refuses_stale_samples(tmp_path):
    p, s = _samples(tmp_path)                    # 最晚赛果 2026-10-30
    with pytest.raises(ValueError, match="重建样本表"):
        sm.fit_and_save(tmp_path, cutoff="2026-12-01", samples=p, scores=s, boot=5)


def test_cli_fit_skip_existing(tmp_path):
    p, s = _samples(tmp_path)
    args = ["research", "s1-fit", "--cutoff", "2026-10-20", "--samples", str(p),
            "--scores", str(s), "--boot", "5", "--data-dir", str(tmp_path)]
    assert CliRunner().invoke(app, args).exit_code == 0
    assert CliRunner().invoke(app, args).exit_code == 2
    r = CliRunner().invoke(app, [*args, "--skip-existing"])
    assert r.exit_code == 0 and "已存在" in r.output


def test_situations_day_includes_closing_zucai_issue(tmp_path):
    _jczq_day(tmp_path)
    z = tmp_path / "zucai"
    z.mkdir()
    (z / "26999-issue.json").write_text(json.dumps({
        "issue_id": "26999", "sale_deadline": "2026-11-30 22:00",
        "matches": [{"match_no": 1, "competition": "德国杯", "kickoff_bj": "2026-12-02 03:45"}]}))
    (z / "26999-store-ids.json").write_text(json.dumps({"1": {"match_id": "z1"}}))
    (z / "26999-research-m1.json").write_text(json.dumps({
        "captured_at": "2026-11-30T13:00:00+08:00",
        "price_given": {"home": 0.73, "draw": 0.15, "away": 0.12}}))
    r = CliRunner().invoke(app, ["research", "situations", "--day", "2026-11-30", "--now", NOW,
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert (z / "26999-situ-m1.json").exists() and "国内杯赛" in r.output


def test_build_card_does_not_write_and_forward_needs_a_team(tmp_path):
    day, rp = _jczq_day(tmp_path)
    before = sorted(q.name for q in day.iterdir())
    doc = sm.build_card(rp, data_dir=tmp_path, model_dir=None, now="2026-11-30T14:00:00+08:00")
    assert sorted(q.name for q in day.iterdir()) == before
    assert doc["forward"] == {"fav_obs_open": None, "fav_profile_stale": None}   # 台账没有 team_id
    assert doc["view_version"] == "v4"


def test_forward_signals_read_the_profile(tmp_path):
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.store import DecisionStore

    store = DecisionStore(tmp_path / "jczq" / "decision")
    team = Team(team_id="ita-x", name_zh="X", profile_notes=[
        {"key": "obs_fav_failed_2026_11_28", "note": "观察项", "at": "2026-11-28",
         "kind": "timely", "family": "observation", "valid_until": "2026-12-19",
         "watch": {"type": "fav_failed"}}])
    store.upsert(team)
    got = sm.forward_signals(tmp_path, {"away_key": "ita-x"}, "away", "2026-11-30", store=store)
    assert got == {"fav_obs_open": True, "fav_profile_stale": False}
    got = sm.forward_signals(tmp_path, {"away_key": "ita-x"}, "away", "2026-12-25", store=store)
    assert got == {"fav_obs_open": False, "fav_profile_stale": True}   # 窗口过了：过期
    team.profile_notes.append({"key": "form_facts_2026_12_24", "note": "数字", "at": "2026-12-24"})
    store.upsert(team)      # 机器批量写的近况数字不算「画像新鲜」
    got = sm.forward_signals(tmp_path, {"away_key": "ita-x"}, "away", "2026-12-25", store=store)
    assert got["fav_profile_stale"] is True
    bulk = {"key": "availability_2026_12_24", "note": "伤停", "at": "2026-12-24", "kind": "timely",
            "family": "availability", "source": "team-research/2026-12/ita-x.json"}
    team.profile_notes.append(bulk)
    store.upsert(team)      # 单队联网研究也是批量写的
    got = sm.forward_signals(tmp_path, {"away_key": "ita-x"}, "away", "2026-12-25", store=store)
    assert got["fav_profile_stale"] is True
    team.profile_notes.append(
        {"key": "availability_2026_12_23", "note": "每场研究写的伤停", "at": "2026-12-23",
         "superseded_by": {"key": bulk["key"], "at": "2026-12-24T10:00:00+08:00"}})
    store.upsert(team)      # 每场研究的那条虽被它取代，信号仍和它没写过时一样
    got = sm.forward_signals(tmp_path, {"away_key": "ita-x"}, "away", "2026-12-25", store=store)
    assert got["fav_profile_stale"] is False
    assert sm.forward_signals(tmp_path, {}, "away", "2026-11-30")["fav_obs_open"] is None


def test_forward_from_sidecars_only_before_kickoff_and_joins_views(tmp_path):
    p, s = _samples(tmp_path)
    day = tmp_path / "jczq" / "daily" / "2026-10-05"
    day.mkdir(parents=True)
    for name, mid, written in (("situ-周日001.json", "m34-0", "2026-10-05T12:00:00+08:00"),
                               ("situ-周日002.json", "m34-1", "2026-10-05T22:00:00+08:00")):
        (day / name).write_text(json.dumps({
            "match_id": mid, "kickoff": "2026-10-05T20:00:00+08:00", "written_at": written,
            "forward": {"fav_obs_open": True, "fav_profile_stale": True}}), encoding="utf-8")
    got = sm.forward_from_sidecars(tmp_path)
    assert set(got) == {"m34-0"}                          # 开球后写的不要
    views, index = sm.load_views(p, s, data_dir=tmp_path)
    assert index["m34-0"].extra == {"fav_obs_open": True, "fav_profile_stale": True}
    assert index["m34-1"].extra is None
