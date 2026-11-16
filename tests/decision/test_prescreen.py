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
