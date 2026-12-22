# ruff: noqa: E501  （合成夹具一行一条）
"""整条判断链遮挡回放：出票那一步碰不到赛果，保真以外的期默认不许计分。合成夹具，不用真实期的数据。"""
import copy
import importlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import pytest

EXP = Path(__file__).parents[2] / "experiments"


@pytest.fixture(scope="module", autouse=True)
def _on_path():
    sys.path.insert(0, str(EXP))
    yield
    sys.path.remove(str(EXP))


@pytest.fixture
def m(_on_path):
    class M:
        load = importlib.import_module("chain_replay_load")
        tk = importlib.import_module("chain_replay_tickets")
        score = importlib.import_module("chain_replay_score")
        cli = importlib.import_module("chain_replay")
        holdout = importlib.import_module("holdout")
    return M


ISSUE = "26160"
BEFORE = datetime.fromisoformat("2026-11-06T18:00:00+08:00").timestamp()
AFTER = datetime.fromisoformat("2026-11-07T10:00:00+08:00").timestamp()
FAIR = {"home": 0.55, "draw": 0.25, "away": 0.20}


def _put(path: Path, obj, when: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    os.utime(path, (when, when))


def _packet(**extra):
    tiers = ["B", "b", "B", "C", "D"] + ["C"] * 9
    ks = [3, 1, 0] + [2] * 11
    rows = [{"no": str(i + 1), "tier": t, "k": k, "n": 5, "flip": "客队·真实·价内·反击 → 0(20)",
             "c1": {"q3a": "✓ 能进球"}, "read": "长文字不该进包"} for i, (t, k) in enumerate(zip(tiers, ks, strict=True))]
    return {"issue": ISSUE, "built_at": "2026-11-06T17:00:00+08:00", "rows": rows,
            "main_shape": {"faces": {str(i): "31" for i in range(1, 10)}}, **extra}


@pytest.fixture
def data(tmp_path):
    root = tmp_path / "prod"
    z = root / "zucai"
    _put(z / f"{ISSUE}-issue.json", {"sale_deadline": "2026-11-06 22:00", "matches": [
        {"match_no": i, "kickoff_bj": "2026-11-06 23:00"} for i in range(1, 15)]}, BEFORE)
    legs = {str(i): {"fair": FAIR, "research_source": f"{ISSUE}-research-m{i}.json#x",
                     "strength_balance": {"home_state": "长文字", "underdog_path": {
                         "exists": True, "side": "away", "strength": "real", "routes": ["反击"]}},
                     "license_questions": {"q3a_opponent_scores": True}} for i in range(1, 15)}
    _put(z / f"{ISSUE}-legs-base.json", {"legs": legs}, BEFORE)
    _put(z / f"{ISSUE}-research-m1.json", {}, BEFORE - 7200)
    _put(z / f"{ISSUE}-packet.json", _packet(), BEFORE)
    _put(z / f"{ISSUE}-closing-odds.json", {"1": FAIR}, AFTER)
    _put(z / "official-prizes.json", {"issues": {ISSUE: {
        "results": " ".join("3" * 14), "renjiu": {"stake_amount": 1000.0},
        "sfc_first": {"stake_amount": 9000.0}, "sfc_second": {"stake_amount": 90.0}}}}, AFTER)
    events = []
    for at, digest, nine in (("2026-11-06T09:00:00+08:00", "aaa", range(1, 10)),
                             ("2026-11-06T16:30:00+08:00", "bbb", range(3, 12)),
                             ("2026-11-06T23:30:00+08:00", "ccc", range(6, 15))):
        events.append({"kind": "candidate", "obj_id": f"ticket:{ISSUE}", "at": at, "seq": len(events) + 1,
                       "payload": {"version": f"draft:renjiu:初稿@{digest}", "faces": {str(i): "31" for i in nine}}})
    _put(root / "jczq" / "daily" / "2026-11-06" / "workbench.jsonl",
         "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), AFTER)
    return root


def _masked(m, data, work):
    m.load.write_masked(work, {ISSUE: m.load.build_bundle(data, ISSUE)})
    return (work / "masked" / f"{ISSUE}.json").read_bytes()


def test_changing_every_result_leaves_bundle_and_tickets_identical(m, data, tmp_path):
    one = _masked(m, data, tmp_path / "a")
    t1 = m.tk.issue_tickets(m.load.read_masked(tmp_path / "a")[ISSUE])
    z = data / "zucai"
    _put(z / "official-prizes.json", {"issues": {ISSUE: {"results": " ".join("0" * 14)}}}, AFTER)
    _put(z / f"{ISSUE}-closing-odds.json", {"1": {"home": 0.01, "draw": 0.01, "away": 0.98}}, AFTER)
    _put(z / f"{ISSUE}-retro.json", {"results": "0"}, AFTER)
    doc = json.loads((z / f"{ISSUE}-packet.json").read_text(encoding="utf-8"))
    doc["results"] = ["0"] * 14
    for r in doc["rows"]:
        r["open"], r["hit"] = "0", False
    _put(z / f"{ISSUE}-packet.json", doc, BEFORE)      # 就算时刻看着早，白名单也只抄该抄的
    assert _masked(m, data, tmp_path / "b") == one
    assert m.tk.issue_tickets(m.load.read_masked(tmp_path / "b")[ISSUE]) == t1


def test_only_whitelisted_fields_are_copied(m, data):
    bundle, _ = m.load.build_bundle(data, ISSUE)
    assert "长文字" not in json.dumps(bundle, ensure_ascii=False)
    m.load.assert_masked(bundle)


def test_packet_touched_after_the_deadline_is_never_opened(m, data, monkeypatch):
    late = data / "zucai" / f"{ISSUE}-packet.json"
    _put(late, _packet(results=["3"] * 14), AFTER)
    opened = []
    real = m.load._read
    monkeypatch.setattr(m.load, "_read", lambda p: opened.append(Path(p)) or real(p))
    bundle, sources = m.load.build_bundle(data, ISSUE)
    assert bundle["level"] == m.load.REDUCED and bundle["rows"] == {} and sources["packet"] is None
    assert late not in opened
    assert m.load.peek_late(late, m.load.schedule(data / "zucai", ISSUE)["cutoff"]) == m.load.LEAKED


def test_a_snapshot_from_before_the_deadline_restores_the_full_chain(m, data, tmp_path):
    _put(data / "zucai" / f"{ISSUE}-packet.json", _packet(), AFTER)
    snap = tmp_path / "copy.json"
    _put(snap, _packet(), BEFORE)
    assert m.load.build_bundle(data, ISSUE, {ISSUE: snap})[0]["level"] == m.load.FULL
    _put(snap, _packet(), AFTER)
    assert m.load.build_bundle(data, ISSUE, {ISSUE: snap})[0]["level"] == m.load.REDUCED


def test_no_price_from_before_the_deadline_means_no_replay(m, data):
    _put(data / "zucai" / f"{ISSUE}-legs-base.json", {"legs": {}}, AFTER)
    with pytest.raises(m.load.LeakError):
        m.load.build_bundle(data, ISSUE)


def test_d0_is_the_first_draft_after_research_and_never_a_later_one(m, data):
    os.utime(data / "zucai" / f"{ISSUE}-research-m1.json", (BEFORE - 7200, BEFORE - 7200))   # 16:00
    bundle, _ = m.load.build_bundle(data, ISSUE)
    assert bundle["d0"]["hash"] == "bbb" and not bundle["d0"]["approx"]
    os.utime(data / "zucai" / f"{ISSUE}-research-m1.json", (BEFORE, BEFORE))                 # 18:00，停售前没有后续版
    bundle, _ = m.load.build_bundle(data, ISSUE)
    assert bundle["d0"]["hash"] == "bbb" and bundle["d0"]["approx"]


@pytest.mark.parametrize("key", ["results", "open", "prizes", "closing", "retro", "ft"])
def test_ticketing_refuses_a_bundle_with_post_match_fields_or_a_changed_hash(m, data, tmp_path, key):
    _masked(m, data, tmp_path)
    path = tmp_path / "masked" / f"{ISSUE}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["rows"]["1"][key] = "3"
    m.load.write_json(path, doc)
    with pytest.raises(m.load.LeakError):              # 指纹对不上
        m.load.read_masked(tmp_path)
    index = json.loads((tmp_path / "masked" / "index.json").read_text(encoding="utf-8"))
    index[ISSUE]["sha256"] = m.load.sha256(path)
    m.load.write_json(tmp_path / "masked" / "index.json", index)
    with pytest.raises(m.load.LeakError):              # 指纹改成一致，赛后键照样拦
        m.load.read_masked(tmp_path)


_WATCH: dict = {"on": False, "seen": []}


def _audit(event, args):
    if _WATCH["on"] and event == "open" and isinstance(args[0], str | bytes | os.PathLike):
        _WATCH["seen"].append(os.path.abspath(os.fsdecode(args[0])))


def test_ticketing_opens_nothing_but_the_masked_directory(m, data, tmp_path):
    _masked(m, data, tmp_path / "work")
    m.tk.issue_tickets(m.load.read_masked(tmp_path / "work")[ISSUE])     # 先跑一遍，把惰性 import 走完
    sys.addaudithook(_audit)
    _WATCH.update(on=True, seen=[])
    try:
        bundle = m.load.read_masked(tmp_path / "work")[ISSUE]
        m.tk.issue_tickets(bundle)
        m.tk.stage_moves(bundle)
        m.tk.baseline(bundle["legs"], 512, "shengfucai")
    finally:
        _WATCH["on"] = False
    masked = str((tmp_path / "work" / "masked").resolve())
    inside = [p for p in _WATCH["seen"] if os.path.realpath(p).startswith(masked)]
    data_files = [p for p in _WATCH["seen"] if p.endswith((".json", ".jsonl", ".md", ".html"))]
    assert inside and [p for p in data_files if p not in inside] == []


def test_ticketing_module_cannot_reach_results(m):
    src = (EXP / "chain_replay_tickets.py").read_text(encoding="utf-8")
    for word in ("chain_replay_score", "load_prizes", "official-prizes", "data_dir", "open(", "Path("):
        assert word not in src, word


def test_an_issue_with_any_match_in_the_holdout_is_refused_by_prepare_and_score(m, data, tmp_path, monkeypatch, capsys):
    _masked(m, data, tmp_path)
    path = tmp_path / "tickets.json"
    m.load.write_json(path, {"issues": {ISSUE: {}}})
    meta = data / "zucai" / f"{ISSUE}-issue.json"
    doc = json.loads(meta.read_text(encoding="utf-8"))
    doc["matches"][13]["kickoff_bj"] = "2026-12-23 00:00"
    _put(meta, doc, BEFORE)
    with pytest.raises(m.holdout.HoldoutError):
        m.load.build_bundle(data, ISSUE)
    monkeypatch.setattr(m.score, "load_prizes", lambda *_: pytest.fail("段内的期还没拦就去读赛果了"))
    with pytest.raises(m.holdout.HoldoutError):
        m.score.formal_read(path, m.load.sha256(path), data, tmp_path / "r.json")
    assert not (tmp_path / "r.json").exists()
    monkeypatch.setattr(m.load, "ISSUES", [ISSUE])
    m.cli.main(["prepare", "--data-dir", str(data), "--work", str(tmp_path / "w"), "--manifest", str(tmp_path / "mf.json"), "--jobs", "1"])
    assert f"不碰段剔除 1 期 {ISSUE}" in capsys.readouterr().out
    assert m.load.read_masked(tmp_path / "w") == {}


def test_every_replay_script_that_reads_results_checks_the_holdout():
    for path in EXP.glob("chain_replay*.py"):
        src = path.read_text(encoding="utf-8")
        if "load_prizes" in src:
            assert "check_holdout" in src, path.name


# —— 环节开关 ——


def _bundle(m, data, final=None):
    bundle, _ = m.load.build_bundle(data, ISSUE)
    bundle["final"] = m.load.mask_final(final)
    return bundle


def test_banker_table_and_cover_rules_are_the_live_ones(m, data):
    b = _bundle(m, data)
    judged, trace = m.tk.judged_faces(b, m.tk.Options())
    assert (judged["1"], judged["2"], judged["3"], judged["5"]) == ("3", "31", "30", "30")
    assert (trace["1"], trace["2"]) == ("胆表", "补面")
    off, _ = m.tk.judged_faces(b, m.tk.Options(off=frozenset({"dan", "bu"})))
    assert set(off.values()) == {"31"}                 # 全关＝价格最大的两面


def test_rulings_move_faces_and_single_picks_stay_with_the_budget_step(m, data):
    final = {
        "t2": [], "t3": [{"no": "4", "choice": "31"}, {"no": "5", "choice": "30"}, {"no": "6", "choice": "310"}],
        "conflicts": [
            {"key": "x:m4", "no": "4", "a_face": "31", "b_face": "30", "lean": "a"},
            {"key": "adv:1", "no": "5", "a_face": "31", "b_face": "30", "lean": "b"},
            {"key": "r:6", "no": "6", "a_face": "310", "b_face": "3", "lean": "a"},
            {"key": "r:7", "no": "7", "a_face": "30", "b_face": "31", "lean": "a"}],
        "rulings": {"x:m4": {"pick": "b", "by": "jun"}, "r:6": {"pick": "b", "by": "nutmeg-delegated"},
                    "r:7": {"pick": "b", "by": "nutmeg-delegated", "superseded_by": "x:m4"}},
        "sfc": {"faces": {}}, "renjiu": {"tickets": []}}
    b = _bundle(m, data, final)

    def judged(*off):
        return m.tk.judged_faces(b, m.tk.Options(off=frozenset(off)))[0]

    assert (judged()["4"], judged()["5"], judged()["6"], judged()["7"]) == ("30", "30", "310", "30")
    assert judged("jun")["4"] == "31"                  # 亲裁关掉 → 终审倾向
    assert judged("adverse")["5"] == "31"              # 没有反方就没人提换面
    assert judged("final")["6"] == "30"                # 终审关掉 → 机械的面


def test_fit_stops_as_soon_as_it_fits_and_follows_the_judged_order(m, data):
    legs = m.load.build_bundle(data, ISSUE)[0]["legs"]
    judged = {n: "31" for n in legs}
    out, cut = m.tk.fit(judged, legs, 512, sfc=True, order=["14", "2"])
    assert m.tk.stake(out) == 512 and cut[:2] == ["14", "2"] and len(cut) == 6
    assert all(out[n] == "3" for n in cut)
    packs, _ = m.tk.fit({n: "310" for n in legs}, legs, 512, sfc=True)
    assert m.tk.stake(packs) <= 512


def test_stage_without_material_is_reported_as_unmeasurable_not_zero(m, data):
    moves = m.tk.stage_moves(_bundle(m, data))
    assert moves["final"] is None and moves["cut"] is None and moves["jun"] is None
    assert moves["dan"]["judged"] == ["1"] and moves["nine"] is not None


def test_baseline_is_the_retro_function_at_the_same_cap(m, data):
    from nutmeg.decision.zucai_draft import maxp_reference
    legs = {str(i): {"fair": {"home": 0.3 + i / 40, "draw": 0.4 - i / 80, "away": 0.3 - i / 80}} for i in range(1, 15)}
    want = maxp_reference({n: {**leg, "face_status": m.tk.ALIVE} for n, leg in legs.items()},
                          channel="shengfucai", cap_yuan=512)
    got = m.tk.baseline(legs, 512, "shengfucai")
    assert got == want["faces"] and m.tk.stake(got) <= 512


# —— 计分闸 ——


def test_scoring_refuses_every_issue_but_the_two_fidelity_ones(m, data):
    m.score.check_allowed(["26187", "26188"])
    with pytest.raises(m.score.LockedError):
        m.score.check_allowed(["26187", "26186"])


def test_score_counts_alive_cells_and_void_as_alive(m):
    prize = {"results": "3 1 * " + " ".join("3" * 11), "sfc_first": {"stake_amount": 9000.0},
             "sfc_second": {"stake_amount": 90.0}}
    faces = {str(i): "3" for i in range(1, 15)}
    got = m.score.score(faces, "shengfucai", "26187", prize)
    assert got["alive"] == 13 and got["dead"] == ["2"] and got["net"] == 90.0 - 2


def test_main_reading_follows_the_written_rules(m):
    v = m.score.verdict
    assert "不够读" in v([1.0] * 19)["read"]
    assert v([1.0, 2.0] * 15)["read"] == "样本内看着比只按价格多活"
    assert v([-1.0, -2.0] * 15)["read"] == "样本内看着更差"
    flat = v([-1.0, 1.0] * 15)
    assert flat["read"] == "看不出差别" and flat["detectable"] > 0
    assert m.score.stage_verdict([0] * 25, [0] * 25).startswith("基本不动票面")
    assert m.score.stage_verdict([2] * 24, [1, -1] * 12) == "动了，看不出好坏"


def test_price_adjusted_column_describes_and_never_judges(m):
    got = m.score.price_adjusted([-1.0] * 20, [-0.5] * 20)
    assert (got["n"], got["mean"], got["lo"], got["hi"]) == (20, -0.5, -0.5, -0.5)
    assert got["expected_mean"] == -0.5 and "read" not in got
    assert "mean" not in m.score.price_adjusted([-1.0] * 19, [-0.5] * 19)
    # 主读数不受这一列影响
    assert m.score.verdict([-1.0, -2.0] * 15)["read"] == "样本内看着更差"


def test_formal_read_runs_once_and_checks_the_frozen_tickets(m, data, tmp_path):
    _masked(m, data, tmp_path)
    bundle = m.load.read_masked(tmp_path)[ISSUE]
    path = tmp_path / "tickets.json"
    _, row = m.cli._tickets((ISSUE, copy.deepcopy(bundle), m.tk.Options(cap_rj=8)))
    m.load.write_json(path, {"issues": {ISSUE: row}})
    record = tmp_path / "read.json"
    with pytest.raises(m.score.LockedError):
        m.score.formal_read(path, "不是这个指纹", data, record)
    out = m.score.formal_read(path, m.load.sha256(path), data, record)
    assert "不够读" in out["main"]["read"] and out["in_sample"] is True
    assert out["reading"] == "v2" and out["price_adjusted"]["n"] == 1
    with pytest.raises(m.score.LockedError):
        m.score.formal_read(path, m.load.sha256(path), data, record)
