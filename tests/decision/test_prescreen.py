"""标准化预筛跑器：固定样本表、冻结切分、同概率档对照、开发段过了才揭留出段、试验账与族级校正。"""
import json
import random

import pytest

from nutmeg.decision.prescreen import (
    Cell,
    family,
    fd_cells,
    run,
    trial_hash,
)

HEAD = "Div,Date,HomeTeam,AwayTeam,FTR,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA\n"


def _fd(root, season, div, rows):
    path = root / season / f"{div}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEAD + "".join(rows), encoding="utf-8")


def test_fd_cells_use_closing_average_and_frozen_season_split(tmp_path):
    _fd(tmp_path, "2122", "E0", ["E0,01/08/21,A,B,H,2.0,3.4,3.8,1.8,3.6,4.5\n",
                                 "E0,02/08/21,C,D,D,,,,2.5,3.0,3.0\n",
                                 "E0,03/08/21,E,F,X,2.0,3.4,3.8,1.8,3.6,4.5\n"])   # 坏赛果丢掉
    _fd(tmp_path, "2425", "SC1", ["SC1,01/08/24,G,H,A,1.5,4.0,6.0,1.6,4.0,5.5\n"])
    _fd(tmp_path, "1718", "E0", ["E0,01/08/17,I,J,H,2.0,3.4,3.8,1.8,3.6,4.5\n"])   # 不在冻结切分里
    cells = fd_cells(tmp_path)
    assert len(cells) == 9 and {c.split for c in cells} == {"dev", "holdout"}
    home = next(c for c in cells if c.cluster == "E0|2122" and c.face == "3")
    assert home.hit and home.facts["is_fav"] and home.facts["league_group"] == "top5"
    assert home.facts["move_pp"] > 0                       # 收盘比开盘更看好主队
    draw_row = [c for c in cells if c.cluster == "E0|2122" and c.facts["move_pp"] is None]
    assert len(draw_row) == 3                              # 没有开盘价 → move_pp 缺值，不猜
    assert next(c for c in cells if c.split == "holdout").facts["league_group"] == "other"


def _cells(n, *, lift_draw_when_moved):
    """合成：三面价格固定；平局在 move_pp≥2 时多中 lift。热门统一多中 3pp（模仿去水形状）。"""
    rng = random.Random(3)
    out = []
    for i in range(n):
        split = "dev" if i % 2 else "holdout"
        moved = i % 4 < 2
        p = {"3": 0.55, "1": 0.25, "0": 0.20}
        q = {"3": 0.58, "1": 0.25 + (lift_draw_when_moved if moved else 0.0)}
        q["0"] = 1 - q["3"] - q["1"]
        u = rng.random()
        res = "3" if u < q["3"] else "1" if u < q["3"] + q["1"] else "0"
        for face in "310":
            facts = {"face": face, "p_face": 100 * p[face], "is_fav": face == "3",
                     "move_pp": 3.0 if moved else 0.0}
            out.append(Cell(cluster=f"c{i % 60}", split=split, face=face, p=p[face],
                            hit=res == face, facts=facts))
    return out


DRAW_MOVED = {"all": [{"field": "face", "op": "==", "v": "1"},
                      {"field": "move_pp", "op": ">=", "v": 2}]}


def test_run_reveals_holdout_only_after_dev_passes_and_builds_external_block(tmp_path):
    cells = _cells(24000, lift_draw_when_moved=0.06)
    out = run(DRAW_MOVED, cells, direction="pos", table="fd", trial_id="draw_moved")
    assert out["dev"]["z"] >= 2 and out["revealed"] is True
    assert out["holdout"]["excess_pp"] == pytest.approx(3.0, abs=1.5)
    ext = out["external_prescreen"]
    assert ext["n"] == out["holdout"]["n"] and ext["ci_low_pp"] > 0
    assert out["hash"] in ext["script"]
    null = run(DRAW_MOVED, _cells(24000, lift_draw_when_moved=0.0), direction="pos",
               table="fd", trial_id="draw_moved")
    assert null["revealed"] is False and null["holdout"] is None
    assert "external_prescreen" not in null


def test_band_matched_excess_does_not_rediscover_the_devig_shape():
    cells = _cells(24000, lift_draw_when_moved=0.0)
    fav = run({"field": "is_fav", "op": "==", "v": True}, cells, direction="pos", table="fd",
              trial_id="fav")
    assert fav["dev"]["raw_pp"] == pytest.approx(3.0, abs=1.0)   # 生残差：热门多中 3pp
    assert abs(fav["dev"]["excess_pp"]) < 0.5                     # 同档对照后归零
    assert fav["revealed"] is False


def test_unknown_field_is_rejected_by_the_shared_trigger_language():
    with pytest.raises(ValueError, match="未知字段"):
        run({"field": "pm_rank", "op": "<=", "v": 3}, [], direction="pos", table="fd",
            trial_id="x")


def test_family_applies_bh_over_revealed_trials_and_counts_all_tries(tmp_path):
    ledger = tmp_path / "trials.jsonl"
    rows = [
        {"id": "a", "hash": "h1", "revealed": True, "holdout": {"p_one": 0.001}},
        {"id": "b", "hash": "h2", "revealed": True, "holdout": {"p_one": 0.04}},
        {"id": "c", "hash": "h3", "revealed": False, "holdout": None},
        {"id": "b", "hash": "h2", "revealed": True, "holdout": {"p_one": 0.03}},  # 同一试验重跑
    ]
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    fam = family(ledger)
    assert fam["tries"] == 3 and fam["revealed"] == 2
    passed = {r["id"]: r["bh_pass"] for r in fam["rows"]}
    assert passed == {"a": True, "b": True}
    assert trial_hash("fd", DRAW_MOVED, "pos") == trial_hash("fd", DRAW_MOVED, "pos")
    assert trial_hash("fd", DRAW_MOVED, "pos") != trial_hash("fd", DRAW_MOVED, "neg")


def test_cli_run_writes_ledger_and_hides_holdout_when_dev_fails(tmp_path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    _fd(tmp_path / "fd", "2122", "E0", ["E0,01/08/21,A,B,H,2.0,3.4,3.8,1.8,3.6,4.5\n"] * 30)
    _fd(tmp_path / "fd", "2425", "E0", ["E0,01/08/24,A,B,D,2.0,3.4,3.8,1.8,3.6,4.5\n"] * 30)
    ledger = tmp_path / "trials.jsonl"
    args = ["rsi", "prescreen", "run", "--table", "fd", "--id", "draw_any", "--direction", "pos",
            "--factor", '{"field": "face", "op": "==", "v": "1"}',
            "--fd-root", str(tmp_path / "fd"), "--ledger", str(ledger)]
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0 and "留出段：未揭" in r.output, r.output
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 1
    r = CliRunner().invoke(app, ["rsi", "prescreen", "ledger", "--ledger", str(ledger)])
    assert "试过 1 个因子，揭过留出段 0 个" in r.output
    bad = [*args[:-4], "--factor", '{"field": "pm_rank", "op": "<=", "v": 3}',
           "--fd-root", str(tmp_path / "fd"), "--ledger", str(ledger)]
    r = CliRunner().invoke(app, bad)
    assert r.exit_code == 2 and "未知字段" in r.output
    r = CliRunner().invoke(app, [*args[:-4], "--factor", '{"field": "face", "op": "==", "v": "1"}',
                                 "--fd-root", str(tmp_path / "empty"), "--ledger", str(ledger)])
    assert r.exit_code == 1 and "prescreen fetch" in r.output


HEAD2 = ("Div,Date,HomeTeam,AwayTeam,FTR,AvgH,AvgD,AvgA,AvgCH,AvgCD,AvgCA,MaxCH,MaxCD,MaxCA,"
         "AvgC>2.5,AvgC<2.5\n")


def test_fd_cells_carry_rest_over_under_and_price_spread(tmp_path):
    path = tmp_path / "2122" / "E0.csv"
    path.parent.mkdir(parents=True)
    path.write_text(HEAD2 + "E0,01/08/21,A,B,H,2.0,3.4,3.8,2.0,3.4,3.8,2.2,3.5,4.0,1.9,1.9\n"
                    "E0,05/08/21,A,C,D,2.0,3.4,3.8,2.0,3.4,3.8,2.0,3.4,3.8,1.9,1.9\n"
                    "E0,09/08/21,B,A,A,2.0,3.4,3.8,2.0,3.4,3.8,2.0,3.4,3.8,1.9,1.9\n",
                    encoding="utf-8")
    cells = fd_cells(tmp_path)
    first = [c for c in cells if c.facts["move_pp"] is not None and c.cluster == "E0|2122"][:3]
    assert first[0].facts["rest_days"] is None                    # 表里第一场：前面没比赛
    home3 = next(c for c in cells[6:9] if c.face == "3")   # 第三场：B 主休 8 天、A 客休 4 天
    away3 = next(c for c in cells[6:9] if c.face == "0")
    assert home3.facts["rest_days"] == 8 and home3.facts["rest_diff"] == 4
    assert away3.facts["rest_days"] == 4 and away3.facts["rest_diff"] == -4
    assert next(c for c in cells[6:9] if c.face == "1").facts["rest_days"] is None
    assert first[0].facts["p_over25"] == pytest.approx(50.0)
    assert first[0].facts["spread_pp"] == pytest.approx(100 * (1 / 2.0 - 1 / 2.2), abs=0.01)


def test_register_from_trial_fills_external_evidence_from_the_ledger(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    ledger = tmp_path / "trials.jsonl"
    ext = {"source": "fd 留出段", "n": 6000, "effect_pp": 1.2, "ci_low_pp": 0.4,
           "ci_high_pp": 2.0, "script": "nutmeg rsi prescreen run --table fd （试验 abc123）"}
    rows = [{"id": "x", "hash": "abc123", "revealed": True, "holdout": {"p_one": 0.001},
             "external_prescreen": ext},
            {"id": "y", "hash": "def456", "revealed": False, "holdout": None}]
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    from tests.decision.test_rsi_prereg import GOOD

    doc = {**GOOD, "exp_id": "F40", "layer": "judgment", "registered_at": "2026-11-17",
           "min_tier": "price_only"}
    path = tmp_path / "F40.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr("nutmeg.decision.prescreen.LEDGER", ledger)
    base = ["rsi", "register", str(path), "--by", "jun", "--dry-run", "--data-dir",
            str(tmp_path / "data")]
    r = CliRunner().invoke(app, [*base, "--from-trial", "abc123"])
    assert r.exit_code == 0 and '"trial": "abc123"' in r.output, r.output
    r = CliRunner().invoke(app, [*base, "--from-trial", "def456"])
    assert r.exit_code != 0 and "没揭留出段" in r.output
    r = CliRunner().invoke(app, [*base, "--from-trial", "nope"])
    assert r.exit_code != 0 and "试验账里没有" in r.output


# —— S5 P0 纯函数（2026-11-17）：只算开发段、掩码试验、BH、数据指纹 ——————————————
def test_dev_only_never_computes_the_holdout(monkeypatch):
    import nutmeg.decision.prescreen as ps

    cells = _cells(4000, lift_draw_when_moved=True)
    calls = []
    real = ps._summary
    monkeypatch.setattr(ps, "_summary", lambda v, r, c, s, seed: calls.append(len(v)) or
                        real(v, r, c, s, seed))
    out = ps.run({"all": [{"field": "face", "op": "==", "v": "1"},
                          {"field": "move_pp", "op": ">=", "v": 2}]}, cells, direction="pos",
                 table="fd", trial_id="t", dev_only=True)
    assert out["revealed"] is False and out["holdout"] is None and out["dev_only"] is True
    assert len(calls) == 1                                    # 只算了开发段
    assert out["dev_gate"] == (out["dev"]["z"] >= ps.DEV_GATE_Z)


def test_run_without_dev_only_is_unchanged():
    import nutmeg.decision.prescreen as ps

    cells = _cells(4000, lift_draw_when_moved=True)
    out = ps.run({"all": [{"field": "face", "op": "==", "v": "1"},
                          {"field": "move_pp", "op": ">=", "v": 2}]}, cells, direction="pos",
                 table="fd", trial_id="t")
    assert "dev_only" not in out and "dev_gate" not in out
    assert out["revealed"] == (out["dev"]["z"] >= ps.DEV_GATE_Z)


def test_run_mask_is_dev_only_and_hashes_by_id():
    import numpy as np

    import nutmeg.decision.prescreen as ps

    cells = _cells(600, lift_draw_when_moved=False)
    mask = np.zeros(len(cells), dtype=bool)
    mask[::7] = True
    a = ps.run_mask(mask, cells, table="fd", trial_id="decoy-2026-W47-0")
    assert a["holdout"] is None and a["dev_only"] is True
    assert a["factor"] == {"mask": "decoy-2026-W47-0"}
    assert a["hash"] == ps.run_mask(mask, cells, table="fd", trial_id="decoy-2026-W47-0")["hash"]
    with pytest.raises(ValueError, match="掩码长度"):
        ps.run_mask(mask[:-1], cells, table="fd", trial_id="x")


def test_bh_matches_the_family_cut():
    from nutmeg.decision.prescreen import bh

    assert bh([0.08, 0.9], 0.10) == set()
    assert bh([0.08, 0.9, 0.001, 0.002, 0.003], 0.10) == {0, 2, 3, 4}   # 评审指出的非单调例
    assert bh([], 0.1) == set()


def test_fd_fingerprint_changes_with_any_byte(tmp_path):
    from nutmeg.decision.prescreen import fd_fingerprint

    _fd(tmp_path, "2324", "E0", ["E0,01/08/23,A,B,H,2.0,3.4,3.8,2.0,3.4,3.8\n"])
    first = fd_fingerprint(tmp_path)
    assert first == fd_fingerprint(tmp_path)
    p = tmp_path / "2324" / "E0.csv"
    p.write_text(p.read_text("utf-8") + "\n", "utf-8")
    assert fd_fingerprint(tmp_path) != first


def test_fd_cells_carry_recent_form_and_elo_edge(tmp_path, monkeypatch):
    """2026-11-23（Jun 问能不能把近期状态、强度评分并进条件）：先给预筛两个能回溯的字段。
    近期状态＝同一张联赛表里前 5 场积分；强度＝表内滚动 Elo 的期望得分 − 市场期望得分。"""
    from nutmeg.decision import prescreen

    monkeypatch.setattr(prescreen, "ELO_MIN_GAMES", 1)
    line = "2.0,3.4,3.8,2.0,3.4,3.8,2.0,3.4,3.8,1.9,1.9\n"
    games = [("01/08/21", "A", "B", "H"), ("05/08/21", "A", "C", "H"), ("09/08/21", "A", "D", "D"),
             ("13/08/21", "A", "E", "A"), ("17/08/21", "A", "F", "H"), ("21/08/21", "B", "A", "D"),
             ("25/08/21", "A", "B", "H")]
    path = tmp_path / "2122" / "E0.csv"
    path.parent.mkdir(parents=True)
    path.write_text(HEAD2 + "".join(f"E0,{d},{h},{a},{r},{line}" for d, h, a, r in games), "utf-8")
    cells = fd_cells(tmp_path)

    first = cells[0:3]
    assert all(c.facts["form_pts"] is None and c.facts["elo_edge_pp"] is None for c in first)
    sixth = {c.face: c for c in cells[15:18]}          # B 主 – A 客：A 前五场 3+3+1+0+3＝10 分
    assert sixth["0"].facts["form_pts"] == 10
    assert sixth["3"].facts["form_pts"] is None and sixth["0"].facts["form_diff"] is None
    assert sixth["1"].facts["form_pts"] is None        # 平局面不属于哪一队
    # 第二场 A 主 – C：A 赢过一场（1500 → 1500 + 20×(1 − E)），C 没打过 → 不给
    assert cells[3].facts["elo_edge_pp"] is None
    # 第六场两队都打过：B 1500 − 20×(1 − e0) ... 直接按定义重算
    e0 = 1 / (1 + 10 ** (-65 / 400))
    ra, rb = 1500.0, 1500.0
    ra, rb = ra + 20 * (1 - e0), rb - 20 * (1 - e0)                      # 第 1 场 A 胜 B
    for res in (1.0, 0.5, 0.0, 1.0):                                      # 第 2–5 场 A 对新对手
        ra += 20 * (res - 1 / (1 + 10 ** (-(ra + 65 - 1500) / 400)))
    e_home = 1 / (1 + 10 ** (-(rb + 65 - ra) / 400))
    fair = sixth["3"].p, sixth["1"].p, sixth["0"].p
    assert sixth["3"].facts["elo_edge_pp"] == pytest.approx(
        100 * (e_home - (fair[0] + fair[1] / 2)), abs=0.01)
    assert sixth["0"].facts["elo_edge_pp"] == pytest.approx(
        100 * ((1 - e_home) - (fair[2] + fair[1] / 2)), abs=0.01)
    assert {"form_pts", "form_diff", "elo_edge_pp"} <= prescreen.FIELDS


def test_register_has_no_ledger_option():
    """S5.3（2026-11-30 开工）：登记只认手工族的试验账，批量族不能经 --ledger 换进来。"""
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    r = CliRunner().invoke(app, ["rsi", "register", "x.json", "--by", "jun", "--ledger", "y"])
    assert r.exit_code != 0 and "No such option" in r.output


def test_manual_prescreen_refuses_a_factor_the_batch_already_revealed(tmp_path):
    from typer.testing import CliRunner

    from nutmeg.decision.prescreen import trial_hash
    from nutmeg.interfaces.cli import app

    factor = {"field": "face", "op": "==", "v": "1"}
    batch = tmp_path / "data" / "rsi" / "nominate" / "trials.jsonl"
    batch.parent.mkdir(parents=True)
    batch.write_text(json.dumps({"hash": trial_hash("fd", factor, "pos"), "revealed": True,
                                 "id": "nom-x"}) + "\n", "utf-8")
    r = CliRunner().invoke(app, ["rsi", "prescreen", "run", "--factor", json.dumps(factor),
                                 "--direction", "pos", "--id", "t", "--data-dir",
                                 str(tmp_path / "data"), "--ledger", str(tmp_path / "m.jsonl")])
    assert r.exit_code == 2 and "批量账已揭过" in r.output
