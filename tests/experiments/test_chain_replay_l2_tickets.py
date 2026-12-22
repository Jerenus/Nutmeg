# ruff: noqa: E501
"""第二层票面文件与计分入口：取终审自己写的票、任九两张取哪张、没跑完不出票、只读一次。赛果全是编的。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments"))

import chain_replay_l2_tickets as lt  # noqa: E402
import chain_replay_score as sc  # noqa: E402

NOS = [str(i) for i in range(1, 15)]


def _masked():
    return {"level": sc.FULL, "legs": {n: {"fair": {"home": 0.5 + int(n) / 100, "draw": 0.3 - int(n) / 200, "away": 0.2 - int(n) / 200}} for n in NOS}, "rows": {},
            "d0": {"rj": {n: "3" for n in NOS[:9]}}}


def _final():
    sfc = {n: "31" if int(n) < 3 else "3" for n in NOS}
    return {"sfc": {"faces": sfc}, "t2": [], "t3": [{"no": n, "choice": f} for n, f in sfc.items()],
            "conflicts": [{"key": "r:5", "no": "5", "a_face": "3", "b_face": "31", "lean": "a"}], "cut_order": {},
            "renjiu": {"tickets": [{"label": "第二张", "faces": {n: "3" for n in NOS[:9]}},
                                   {"label": "任九主票", "faces": {n: "1" for n in NOS[5:]}}]}}


def test_marked_ticket_is_first_otherwise_written_order():
    final = _final()
    assert set(lt.two_renjiu(final)[0]) == set(NOS[5:])
    final["renjiu"]["tickets"][0]["label"] = "也叫主票"
    first, second = lt.two_renjiu(final)
    assert set(first) == set(NOS[:9]) and set(second) == set(NOS[5:])
    final["renjiu"]["tickets"].pop()
    assert lt.two_renjiu(final)[1] is None


def test_row_takes_the_written_ticket_and_counts_a_kept_objection_as_zero_moves():
    final = _final()
    final["sfc"]["faces"]["14"] = "0"                      # 终审收票时自己换的面：以票为准
    row = lt.row(_masked(), final)
    assert row["chain"]["sfc"]["14"] == "0" and row["function"]["sfc"]["14"] == "3"
    assert row["stages"]["second"]["sfc"] == [] and row["stages"]["adverse"] is None and row["stages"]["jun"] is None


def test_no_ticket_file_until_every_issue_is_done(tmp_path):
    d = tmp_path / "layer2" / "26186"
    (d / "final-1").mkdir(parents=True)
    (d / "final.json").write_text("{}", encoding="utf-8")
    state = d / "final-1" / "state.json"
    for bad in ({"state": "断", "freeze": "f"}, {"state": "成", "freeze": "旧版"}):
        state.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(SystemExit):
            lt.collect(tmp_path, ["26186"], "f")
    state.write_text('{"state": "不合格", "freeze": "f", "why": "没写全"}', encoding="utf-8")
    assert lt.collect(tmp_path, ["26186"], "f") == ({}, {"26186": "不合格：没写全"})
    with pytest.raises(SystemExit):
        lt.collect(tmp_path, ["26186", "26185"], "f")


def test_layer2_read_uses_written_tickets_lists_the_rest_and_runs_once(tmp_path, monkeypatch):
    path, record = tmp_path / "t.json", tmp_path / "read.json"
    one = lt.row(_masked(), _final())
    issues = {str(26100 + i): one for i in range(20)}
    path.write_text(json.dumps({"layer": 2, "left_out": {"26162": "记忆探针没过"}, "issues": issues}), encoding="utf-8")
    prize = {"results": " ".join(["3"] * 14)}
    monkeypatch.setattr(sc, "check_holdout", lambda *a: None)
    monkeypatch.setattr(sc, "load_prizes", lambda *a: {i: prize for i in issues})
    monkeypatch.setattr(sc, "settle_zucai", lambda *a: {"payout": None, "stake": 2})
    out = sc.formal_read(path, sc.sha256(path), tmp_path, record)
    assert out["main"]["n"] == 20 and out["reading"] == "v4" and out["layer"] == 2
    rows = next(iter(out["issues"].values()))
    assert rows["rj"]["chain"]["alive"] == 0 and rows["rj2"]["alive"] == 9
    assert out["describe"]["either_renjiu_full"] == 20 and out["describe"]["two_renjiu_issues"] == 20
    with pytest.raises(sc.LockedError):
        sc.formal_read(path, sc.sha256(path), tmp_path, record)
