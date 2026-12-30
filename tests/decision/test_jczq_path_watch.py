# ruff: noqa: E501  （测试数据一行一场）
"""前瞻实验 F36 竞彩终审把弱方赢球路径写成薄或无（Jun 2026-12-30「中间档：396 场、289 场」「照常计」）。"""
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from nutmeg.decision import jczq_final as jf
from nutmeg.decision import jczq_path_watch as w
from tests.decision.jczq_final_data import item, read

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
SHOWS_OUTCOME = {"main", "side", "verdict", "keys", "n_read"}


def _v(key, *, face="1", day="2027-01-05", prospective=True, kick=None):
    return SimpleNamespace(key=key, day=day, kickoff=kick or f"{day}T20:00:00+08:00", face=face, research={"prospective": prospective})


def _doc(tmp_path, key, *, day="2027-01-05", model="claude-fable-5-2", fair=None, **change):
    """真走一遍冻结，拿到落盘的那份。"""
    path = jf.freeze(tmp_path, item=item(key, kickoff=f"{day}T20:00:00+08:00", fair=fair), read=read(**change), model=model,
                     run={"id": "r"}, now=datetime.fromisoformat(f"{day}T18:00:00+08:00"))
    return json.loads(path.read_text("utf-8"))


def test_scope_and_every_gap_is_counted_with_its_reason(tmp_path):
    d = {k: _doc(tmp_path, k) for k in ("ok", "wait", "old", "late-research")}
    d |= {"has": _doc(tmp_path, "has", win_path="有"), "none": _doc(tmp_path, "none", win_path="无"),
          "draw": _doc(tmp_path, "draw", fair={"home": .31, "draw": .38, "away": .31}),
          "ruler": {**_doc(tmp_path, "ruler"), "ruler": {"version": "jf2", "sha": "x"}},
          "edited": {**_doc(tmp_path, "edited"), "written_at": "2027-01-05T19:58:00+08:00"}, "moved": _doc(tmp_path, "moved")}
    views = [_v(k) for k in ("ok", "has", "none", "draw", "ruler", "edited", "quota", "never")]
    views += [_v("wait", face=None), _v("old", day="2027-01-03"), _v("late-research", prospective=False), _v("moved", kick="2027-01-05T18:04:00+08:00")]
    got = w.collect(views, d, {"quota": "额度闸", "ok": "会话失败"}, unpriced=["2027-01-06", "2026-12-30"])
    assert got["cells"] == {"写成": 4, "平局最大": 1, "尺子不同": 1, "写晚了": 2, "额度闸": 1, "没起会话": 1, "没研究": 1, "没价": 1}
    p = w.progress(got, n_min=3)
    assert (p["n"], p["left"], p["waiting"], p["written"], p["draw_top"]) == (2, 1, 1, 4, 1)


def test_the_expected_rate_is_the_frozen_price_and_the_hit_is_the_underdog_winning(tmp_path):
    home_fav = _doc(tmp_path, "a")
    away_fav = _doc(tmp_path, "b", fair={"home": .24, "draw": .27, "away": .49})
    rows = w.collect([_v("a", face="0"), _v("b", face="3")], {"a": home_fav, "b": away_fav}, {})["rows"]
    assert [(r["p"], r["hit"]) for r in rows] == [(0.22, 1), (0.24, 1)]
    rows = w.collect([_v("a", face="1"), _v("b", face="0")], {"a": home_fav, "b": away_fav}, {})["rows"]
    assert [r["hit"] for r in rows] == [0, 0]


def test_before_the_gate_no_outcome_is_reachable(tmp_path):
    d = {k: _doc(tmp_path, k) for k in "ab"}
    one, other = (w.reading(w.collect([_v("a", face=x), _v("b", face=y)], d, {}), n_min=3) for x, y in ("01", "10"))
    assert one["crossed"] is False and not SHOWS_OUTCOME & set(one)
    allwin = w.reading(w.collect([_v("a", face="0"), _v("b", face="0")], d, {}), n_min=3)
    assert one == other == allwin and w.progress_text(one) == w.progress_text(allwin)


def test_reads_the_first_n_by_kickoff_once_and_the_side_groups_stop_there(tmp_path):
    days = {"a": "2027-01-05", "b": "2027-01-06", "has": "2027-01-05", "c": "2027-01-07", "has2": "2027-01-08"}
    d = {k: _doc(tmp_path, k, day=v, **({"win_path": "有"} if k.startswith("has") else {}), model="claude-opus-5-6" if k == "b" else "claude-fable-5-2")
         for k, v in days.items()}
    views = [_v(k, day=v, face="0" if k in ("b", "has", "c", "has2") else "1") for k, v in reversed(days.items())]
    got = w.reading(w.collect(views, d, {}), n_min=2)
    assert got["keys"] == ["a", "b"] and got["main"]["metric_pp"] == pytest.approx((1 - 0.44) / 2 * 100)
    half = 1.959964 * (2 * 0.22 * 0.78) ** 0.5 / 2 * 100
    assert got["main"]["ci_high_pp"] == pytest.approx(28 + half)
    s = got["side"]
    assert s["路径有"]["n"] == 1 and s["路径薄"]["n"] == 2 and s["路径无"]["n"] == 0
    assert s["模型 claude-opus-5-6"]["n"] == s["模型 claude-fable-5-2"]["n"] == 1
    assert s["「有」减「薄与无」"]["metric_pp"] == pytest.approx(78 - 28) and s["条件五中性"]["n"] == 2


def test_final_faces_are_compared_only_where_they_differ_from_the_price_faces(tmp_path):
    same = _doc(tmp_path, "same")                                                        # 31，按价也是 31
    diff = {k: _doc(tmp_path, k, face="30", excluded=[{"face": "1", "basis": "x", "specific": False}]) for k in ("d1", "d2")}
    rows = w.collect([_v("same"), _v("d1", face="0"), _v("d2", face="1")], {"same": same, **diff}, {})["rows"]
    assert {r["key"]: r["face_diff"] for r in rows} == {"same": None, "d1": 1, "d2": -1}
    assert w._faces(rows)["n"] == 2 and w._faces(rows)["metric_pp"] == 0


@pytest.mark.parametrize("wins,verdict", [(0, "成立"), (60, "方向反了"), (22, "看不出")])
def test_three_verdicts(tmp_path, wins, verdict):
    doc = _doc(tmp_path, "x")
    views = [_v(f"m{i:03d}", face="0" if i < wins else "1") for i in range(100)]
    assert w.reading(w.collect(views, {v.key: doc for v in views}, {}), n_min=100)["verdict"] == verdict


# ---------------- 从盘上读 ----------------

def _data(tmp_path, rows, *, issue=()):
    data = tmp_path / "data"
    (data / "zucai").mkdir(parents=True)
    (data / "zucai" / "27001-issue.json").write_text(json.dumps({"matches": list(issue)}, ensure_ascii=False), "utf-8")
    table = tmp_path / "samples.jsonl"
    table.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    return data, table


def _row(key, home, away, **change):
    return {"key": key, "date": "2027-01-05", "kickoff": "2027-01-05T20:00:00+08:00", "home": home, "away": away, "match_id": f"match-{key}", "src": ["jczq"],
            "price_read_time": {"fair": {"3": .5, "1": .28, "0": .22}}, "research": {"prospective": True, "stance_face": "3"}, "result": {"face": "0"}, **change}


def test_load_joins_files_and_recorded_reasons_and_drops_twins_found_later(tmp_path):
    data, table = _data(tmp_path, [_row("周二001", "神户胜利", "町田泽维"), _row("周二002", "甲甲", "乙乙"), _row("周二003", "丙丙", "丁丁"), _row("周二004", "戊戊", "己己")],
                        issue=[{"match_no": 1, "home_team": "丙丙", "away_team": "丁丁", "kickoff_bj": "2027-01-05 20:00"}])
    folder = data / "jczq" / "daily" / "2027-01-05"
    folder.mkdir(parents=True)
    for code in ("周二001", "周二003"):
        _doc(folder, code)
    (folder / "jczq-legs-base.json").write_text(json.dumps({"legs": {c: {"match_id": f"match-{c}"} for c in ("周二001", "周二002")}}, ensure_ascii=False), "utf-8")
    (folder / "jfinal-runs.jsonl").write_text(json.dumps({"matches": {"周二002": {"status": "缺", "reason": "额度闸"}, "周二001": {"status": "写成"}}}, ensure_ascii=False) + "\n", "utf-8")
    got = w.load(data, table)
    assert {v.key for v in got["views"]} == {"周二001", "周二002", "周二004"} and got["why"] == {"周二002": "额度闸"}
    cells = w.collect(got["views"], got["finals"], got["why"])["cells"]
    assert cells == {"写成": 1, "额度闸": 1, "没起会话": 1}


# ---------------- 登记原件与结账 ----------------

def test_registry_doc_matches_the_code():
    from nutmeg.decision import jczq_final_pack, jczq_final_runner
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F36.json")
    require_external_first(doc)
    assert doc["exp_id"] == w.EXP_ID and doc["population"] == doc["falsifier"]["stratum"] == "jczq"
    assert doc["window"] == {"date_from": w.DATE_FROM, "n_min": w.N_MIN, "date_to": "2027-12-31"}
    assert doc["falsifier"]["n_min"] == w.N_MIN == 289 and doc["falsifier"]["looks"] == 1
    assert (doc["falsifier"]["bound"], doc["falsifier"]["direction"]) == ("ci_lower", "gt_means_falsified")
    assert doc["registered_at"] < w.DATE_FROM and "首次满 289 场" in doc["stop_rule"]
    assert f"用尺子 {jf.RULER_VERSION}" in doc["stop_rule"] and "换尺子或换终审指令等于换口径" in doc["stop_rule"]
    assert f"最多 {jczq_final_pack.CAP} 场" in doc["stop_rule"] and f"到 {jczq_final_runner.GATE_PCT}% 就不起" in doc["mechanism"]
    assert all(g in doc["stop_rule"] for g in w.GAPS)
    assert lane(doc) == "display" and is_observation_only(doc) and set(doc["exits"].values()) == {"none"}


def test_expiry_writes_one_short_grade(tmp_path):
    doc = json.loads((REG / "F36.json").read_text("utf-8"))
    kw = {"window": doc["window"], "falsifier": doc["falsifier"], "finals": {"a": _doc(tmp_path, "a")}, "why": {}}
    assert w.grade_f36([_v("a")], today="2027-12-31", **kw)[0] is None
    assert w.grade_f36([_v("a")], today="2028-01-01", **kw)[0].n_cum == 1
    empty = w.grade_f36([], today="2028-01-01", **kw)[0]
    assert empty.n_cum == 0 and (empty.ci_low_pp, empty.ci_high_pp) == (-100.0, 100.0)


def test_grade_before_and_after_registration(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    doc = _doc(tmp_path, "x")
    keys = [f"m{i:03d}" for i in range(300)]
    got = {"views": [_v(k) for k in keys[:200]], "unpriced": [], "finals": dict.fromkeys(keys, doc), "why": {}}
    monkeypatch.setattr(w, "load", lambda *a, **k: dict(got))
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-06-01T12:00:00+08:00"))

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(tmp_path / "data")])
        assert r.exit_code == 0, r.output
        return r.output

    def latest():
        with OntologyUnitOfWork(rsi_cli._kernel(tmp_path / "data").engine) as uow:
            return uow.rsi.latest_grade("F36", mode="prospective", stratum="jczq")

    grade = ("grade", "--exp", "F36", "--registry-dir", str(REG))
    assert "F36 写好、待登记：满门槛前只看进度：路径薄或无、已有赛果 200/289 场" in run(*grade)
    assert "观察型" in run("register", str(REG / "F36.json"), "--by", "Jun")
    out = run(*grade)
    assert "200/289 场" in out and "不显示开出数" in out and "路径薄 n=" not in out and latest() is None
    got["views"] = [_v(k) for k in keys]
    run(*grade)
    g = latest()
    assert g.n_cum == 289 and g.metric_value_pp == pytest.approx(-22) and g.ci_high_pp < 0
