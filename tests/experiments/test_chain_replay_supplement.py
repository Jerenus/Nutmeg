# ruff: noqa: E501
"""补充读法的计分脚本：平局、四个实验、减法候选、只读一次。赛果和材料全是编的。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments"))

import chain_replay_score as sc  # noqa: E402
import chain_replay_supplement as sp  # noqa: E402

NOS = [str(i) for i in range(1, 15)]
FAIR = {"home": 0.5, "draw": 0.3, "away": 0.2}          # 价格两面＝31，最小面＝0
LEGS = {n: {"fair": FAIR} for n in NOS}
ISSUES = [str(26152 + i) for i in range(21)]


def _packet():
    """场 1 洞在弱方、场 2 洞在热门；反方只在场 3 主张另一面；第二读在场 4 写另一面；场 5 主队被说崩塌。"""
    rows = [{"no": n, "tier": "B", "k": 1, "n": 5, "hole": "弱方·前锋" if n == "1" else "锚方·中卫", "flip": "客队·真实·反击 → 0(20)"} for n in NOS]
    conflicts = [
        {"key": "adv:1", "no": "3", "source": "反方", "kind": "反方", "a_face": "31", "b_face": "30", "adv_face": "30", "lean": "a"},
        {"key": "adv:2", "no": "6", "source": "反方", "kind": "反方", "a_face": "31", "b_face": "30", "adv_face": "同意", "lean": "a"},
        {"key": "r:4", "no": "4", "source": "模型", "kind": "两读不同", "a_face": "31", "b_face": "30", "lean": "b"}]
    t4 = [{"no": n, "collapse_teams": [{"team": "甲", "side": "主", "verdict": "故事已进价"}] if n == "5" else []} for n in NOS]
    return {"rows": rows, "final": {"conflicts": conflicts, "rulings": {}, "t4": t4}}


def _x(sfc=None, base=None):
    sfc = sfc or {n: "30" if int(n) <= 7 else "31" for n in NOS}
    base = base or {n: "31" for n in NOS}
    nine = {n: sfc[n] for n in NOS[:9]}
    fn = {"sfc": {**sfc, "1": "3"}, "rj": None}
    return {"t": {"level": sc.FULL, "chain": {"sfc": sfc, "rj": nine, "rj2": None}, "base": {"sfc": base, "rj": {n: base[n] for n in NOS[:9]}},
                  "function": fn, "stages": {"cut": {"off_sfc": {**sfc, "1": "0"}, "off_rj": None}}},
            "legs": LEGS, "rows": {n: {"no": n, "tier": "D"} for n in NOS}, "packet": _packet()}


def test_draw_cells_keep_void_for_counting_but_not_for_results():
    res = ["1", "*"] + ["3"] * 12
    got = sp.draw_cells({"1": "30", "2": "310", "3": "1"}, LEGS, res)
    assert [(c["cover"], c["same"], c["void"], c["open"], c["size"]) for c in got] == [
        (False, True, False, True, 2), (True, True, True, False, 3), (True, False, False, False, 1)]
    d = sp.draws([{"chain": got, "base": got}])
    assert d["cells"] == 3 and d["void"] == 1 and d["covered"] == {"final": 2, "same_size_price": 2, "price_only": 2}
    assert d["opened_draws"]["on_final_cells"] == 1 and d["opened_draws"]["final_hit"] == 0 and d["opened_draws"]["same_size_hit"] == 1
    assert d["expected_draws"]["all_final_cells"] == pytest.approx(0.9) and d["read"] == "不够读"
    assert d["by_size"]["三选"]["cells"] == 0 and d["by_size"]["双选"]["uncover_open"] == 1


def test_draws_missed_and_draws_saved_read_in_opposite_directions():
    def read(res):
        x = _x()
        return sp.draws([{"chain": sp.draw_cells(x["t"]["chain"]["sfc"], LEGS, res), "base": sp.draw_cells(x["t"]["base"]["sfc"], LEGS, res)}] * 21)

    missed = read(["1"] * 7 + ["3"] * 7)                    # 开平全在没盖平的 7 场
    assert missed["wrote"] == "少写" and missed["cover_diff_vs_same_size"]["value"] == -7
    assert missed["miss_contrast_per100"]["value"] == pytest.approx(100) and missed["read"] == "写得少，漏掉的场开平偏多（线索）"
    assert read(["3"] * 7 + ["1"] * 7)["read"] == "没盖平的场开平反而偏少，省平没有吃亏"
    assert read(["3"] * 14)["read"] == "写得比价格少，看不出代价"


@pytest.mark.parametrize("wrote,lo,hi,want", [
    ("看不出多写少写", 1, 5, "没有写少，是盖平的场挑得不好（线索）"), ("多写", -1, 5, "看不出少写平局"), ("不够读", 1, 5, "不够读")])
def test_draw_verdict_table(wrote, lo, hi, want):
    assert sp.draw_verdict(wrote, {"lo": lo, "hi": hi}) == want


def test_pair_reading_takes_out_the_price_gap():
    res = ["0"] * 10 + ["1"] * 4
    r = sp.pair_reading([sp.pair_cell(n, "31", "30", LEGS[n], res) for n in NOS])
    assert (r["b_alive"], r["a_alive"]) == (10, 4)
    assert r["value"] == pytest.approx(100 * (6 / 14 + 0.1))        # 市场本来就给 30 少 10 个点
    assert sp.pair_cell("1", "31", "30", LEGS["1"], ["*"] * 14) is None and sp.pair_reading([]) == {"n": 0}


@pytest.mark.parametrize("n,lo,hi,want", [
    (59, 1, 5, "看不出（不够读，要 ≥60 格）"), (60, 0.1, 30, "建议留"), (60, -5, 9.9, "建议砍"), (60, -5, 10, "看不出"), (60, -30, -1, "建议砍")])
def test_candidate_verdict_lines(n, lo, hi, want):
    assert sp.candidate_verdict({"n": n, "lo": lo, "hi": hi}) == want


def test_mechanical_faces_only_count_where_they_differ_from_price():
    x = _x()
    x["rows"] = {n: {"no": n} for n in NOS}
    x["rows"]["1"] = {"no": "1", "tier": "B", "k": 3, "n": 5}                                         # 胆表给单
    x["rows"]["2"] = {"no": "2", "tier": "B", "k": 1, "n": 5}                                         # 补平＝价格两面，不算不同
    x["rows"]["3"] = {"no": "3", "tier": "B", "k": 0, "n": 5, "flip": "客队·真实·价内·反击 → 0(20)", "c1": {"q3a": "✓ 能进球"}}
    got = sp.mech_cells(x, ["3"] * 14)
    assert [(c["no"], c["a"], c["b"]) for c in got["dan"]] == [("1", "31", "3")]
    assert [(c["no"], c["a"], c["b"]) for c in got["bu"]] == [("3", "31", "30")]


def test_cut_takes_out_the_expected_gap_and_needs_twenty_issues():
    row = sp.cut_row(_x(), ["3"] * 14)
    assert row["sfc"] == {"moved": 1, "actual": 1, "expected": pytest.approx(0.3)} and row["rj"]["moved"] == 0
    assert sp.cut_reading([row] * 19)["read"].startswith("看不出（不够读")
    good = sp.cut_reading([row] * 20)
    assert good["value"] == pytest.approx(0.7) and good["read"] == "建议留"
    assert sp.cut_reading([sp.cut_row(_x(), ["0"] * 14)] * 20)["read"] == "建议砍（改回机器序）"
    none = _x()
    none["t"]["stages"]["cut"] = None
    assert sp.cut_row(none, ["3"] * 14) is None


def test_experiments_use_the_registered_functions():
    data = {i: _x() for i in ISSUES}
    out = sp.experiments(data, {i: ["3", "1", "0", "0", "3"] + ["3"] * 9 for i in ISSUES})
    assert out["F23"]["n"] == 21 and out["F23"]["hits"] == 21 and out["F23"]["read"] == out["F24"]["read"] == "同一批期重算，不算预筛"
    assert out["F25b"]["n"] == 42 and (out["F25b"]["hits_b"], out["F25b"]["hits_a"]) == (42, 0)      # 反方「同意」不计格
    assert out["F25b"]["read"] == "不够读（要 ≥110）" and out["F26"]["n"] == 21 and out["F26"]["hits"] == 0


def test_experiment_direction_is_flipped_for_the_loses_less_claim():
    r = {"n": 200, "metric_pp": -9, "ci_low_pp": -15, "ci_high_pp": -3}
    assert sp._experiment(r, 90, more_is_same=False)["read"] == "预筛方向和登记的说法一致"
    assert sp._experiment(r, 110, more_is_same=True)["read"] == "预筛方向和登记的说法相反"
    assert sp._experiment(r | {"ci_high_pp": 3}, 90, more_is_same=False)["read"] == "看不出"


# —— 闸 ——


@pytest.fixture
def world(tmp_path, monkeypatch):
    work, prod = tmp_path / "work", tmp_path / "prod" / "zucai"
    prod.mkdir(parents=True)
    x, res = _x(), "3 1 0 0 3 3 3 3 3 3 3 3 3 3"
    masked = {i: {"issue": i, "legs": LEGS, "rows": x["rows"]} for i in ISSUES}
    (work / "masked").mkdir(parents=True)
    index = {}
    for i, b in masked.items():
        sp.load.write_json(work / "masked" / f"{i}.json", b)
        index[i] = {"sha256": sp.load.sha256(work / "masked" / f"{i}.json")}
        d = work / "layer2" / i / "final-1" / "raw" / "work" / "材料"
        d.mkdir(parents=True)
        sp.load.write_json(d / "旁车.json", {"rows": x["packet"]["rows"]})
        sp.load.write_json(work / "layer2" / i / "final.json", x["packet"]["final"])
        sp.load.write_json(prod / f"{i}-issue.json", {"matches": [{"match_no": 1, "kickoff_bj": "2026-11-01 20:00"}]})
    sp.load.write_json(work / "masked" / "index.json", index)
    sp.load.write_json(work / "tickets-layer2.json", {"issues": {i: x["t"] for i in [*ISSUES, "26187"]}})
    sp.load.write_json(prod / "official-prizes.json", {"issues": {i: {"results": res} for i in ISSUES}})
    alive = {k: {w: {"alive": len(sc.alive(x["t"][w][k], res.split()))} for w in ("chain", "base")} for k in ("sfc", "rj")}
    sp.load.write_json(tmp_path / "main.json", {"issues": {i: alive for i in ISSUES}})
    sp.load.write_json(tmp_path / "freeze.json", sp.fingerprints(work))
    monkeypatch.setattr(sc, "BOOTS", 200)
    return {"work": work, "data_dir": tmp_path / "prod", "freeze": tmp_path / "freeze.json", "record": tmp_path / "read.json", "main_record": tmp_path / "main.json"}


def _score(w):
    return sp.run_score(w["work"], w["data_dir"], freeze=w["freeze"], record=w["record"], main_record=w["main_record"])


def test_score_runs_once_and_leaves_out_the_fidelity_issues(world):
    out = _score(world)
    assert out["issues"] == ISSUES and out["draws"]["sfc"]["issues"] == 21 and out["candidates"]["gates"]["read"] == "算不了"
    assert "开3" not in world["record"].read_text(encoding="utf-8")           # 逐场说明不落盘
    with pytest.raises(sc.LockedError, match="已经读过"):
        _score(world)


def test_score_refuses_changed_input_other_results_and_holdout(world):
    prizes = world["data_dir"] / "zucai" / "official-prizes.json"
    kept = prizes.read_text(encoding="utf-8")
    prizes.write_text(kept.replace("3 1 0 0", "0 0 0 0", 1), encoding="utf-8")
    with pytest.raises(sc.LockedError, match="赛果和主读数那次对不上"):
        _score(world)
    prizes.write_text(kept, encoding="utf-8")
    meta = world["data_dir"] / "zucai" / f"{ISSUES[0]}-issue.json"
    meta.write_text(json.dumps({"matches": [{"match_no": 1, "kickoff_bj": "2026-12-23 20:00"}]}), encoding="utf-8")
    with pytest.raises(sp.load.holdout.HoldoutError):
        _score(world)
    (world["work"] / "layer2" / ISSUES[0] / "final.json").write_text("{}", encoding="utf-8")
    with pytest.raises(sc.LockedError, match="指纹对不上"):
        _score(world)
    assert not world["record"].exists()


def test_sizes_do_not_need_results(world):
    got = sp.sizes(sp.read_inputs(world["work"]))
    assert got["期"] == 21 and got["F25b 主组"] == 42 and got["F26 主组"] == 21 and got["第二读"] == 21
