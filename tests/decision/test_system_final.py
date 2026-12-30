# ruff: noqa: E501
"""「系统对 Jun」同格配对账（2026-12-30，27001 起；只记分）。"""
import copy
import json
from datetime import datetime
from itertools import product
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from nutmeg.decision import final_retro, iteration_loop
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import system_final as sf
from nutmeg.interfaces.cli import app
from tests.decision.test_two_paths import FAST, _doc, _packet

ISSUE = "27001"
CLOSES = "2027-01-01 20:00"


def _at(hm, day="2027-01-01"):
    return datetime.fromisoformat(f"{day}T{hm}:00+08:00")


def _legs(built="2027-01-01T17:16:00+08:00"):
    return {**_doc(), "built_at": built}


def _case(conflicts=(), rulings=None):
    packet = _packet()
    packet["final"] |= {"at": "2027-01-01T17:40:00+08:00", "conflicts": list(conflicts), "rulings": rulings or {}}
    return packet


def _build(packet, now="17:45", closes=CLOSES, legs=None):
    return sf.build(ISSUE, packet, legs or _legs(), closes, now=_at(now), by="session", **FAST)


def _write(tmp_path, packet, legs=None, closes=CLOSES):
    zdir = tmp_path / "zucai"
    zdir.mkdir(exist_ok=True)
    for name, doc in (("packet", packet), ("legs-base", legs or _legs()), ("issue", {"sale_deadline": closes})):
        (zdir / f"{ISSUE}-{name}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return zdir


@pytest.mark.parametrize("closes, want", [
    ("2027-01-01 20:00", ("17:15", "18:00")), ("2027-01-01 22:00", ("17:15", "18:00")),
    ("2027-01-01 18:30", ("15:45", "16:30"))])
def test_the_moment_moves_with_an_early_deadline_only(closes, want):
    got = sf.window(closes)
    assert tuple(t.strftime("%H:%M") for t in got[:2]) == want
    assert sf.window("") is None


def test_saves_once_inside_the_window_and_never_overwrites(tmp_path):
    zdir = _write(tmp_path, _case())
    for hm, word in (("17:14", "才存"), ("20:00", "已停售")):
        with pytest.raises(sf.SystemFinalError, match=word):
            sf.save(tmp_path, ISSUE, now=_at(hm), by="session", **FAST)
    sf.save(tmp_path, ISSUE, now=_at("17:45"), by="session", write=False, **FAST)
    assert not sf.path_of(zdir, ISSUE).exists()
    doc, wrote = sf.save(tmp_path, ISSUE, now=_at("17:45"), by="session", **FAST)
    before = sf.path_of(zdir, ISSUE).read_bytes()
    assert wrote and doc["flags"] == [] and sf.load(zdir, ISSUE) == json.loads(before)
    with pytest.raises(sf.SystemFinalError, match="不覆盖"):
        sf.save(tmp_path, ISSUE, now=_at("17:50"), by="session", **FAST)
    assert sf.auto(tmp_path, ISSUE, now=_at("18:05")) is None
    assert sf.path_of(zdir, ISSUE).read_bytes() == before


def test_the_watch_saves_only_when_nobody_did(tmp_path):
    zdir = _write(tmp_path, _case(), legs=_legs("2027-01-01T14:00:00+08:00"))
    assert sf.auto(tmp_path, ISSUE, now=_at("17:59"), **FAST) is None
    line = sf.auto(tmp_path, ISSUE, now=_at("18:00"), **FAST)
    assert "早于 17:15" in line and sf.load(zdir, ISSUE)["by"] == "auto"
    assert sf.auto(tmp_path, "26191", now=_at("18:00")) is None
    sf.path_of(zdir, ISSUE).unlink()
    (zdir / f"{ISSUE}-packet.json").write_text("{}", encoding="utf-8")
    assert "还没存成" in sf.auto(tmp_path, ISSUE, now=_at("18:15"), **FAST)


def _conflict(key, no, now, other, lean="b", **kw):
    """a＝裁中的写法（现在的票面），b＝系统开口前的写法。"""
    return {"key": key, "no": no, "a": "写法甲", "b": "写法乙", "lean": "a", sf.LEAN: lean, "a_face": now, "b_face": other, **kw}


def test_jun_rulings_are_undone_and_delegated_ones_are_not():
    packet = _case()
    face = packet["final"]["sfc"]["faces"]["7"]
    other = "3" if face != "3" else "0"
    packet["final"]["conflicts"] = [_conflict("j", "7", face, other), _conflict("d", "8", packet["final"]["sfc"]["faces"]["8"], "1")]
    packet["final"]["rulings"] = {"j": {"pick": "a", "by": "jun"}, "d": {"pick": "a", "by": "nutmeg-delegated"}}
    doc = _build(packet)
    assert doc["tickets"]["sfc"]["7"] == other and doc["as_written"]["sfc"]["7"] == face
    assert doc["tickets"]["sfc"]["8"] == doc["as_written"]["sfc"]["8"]
    assert {r["key"] for r in doc["restored"]} == {"j"} and [r["key"] for r in doc["jun_rulings_seen"]] == ["j"]
    assert packet["final"]["sfc"]["faces"]["7"] == face        # 旁车不动


def test_a_cell_ruled_twice_goes_back_to_the_first_lean():
    packet = _case()
    face = packet["final"]["sfc"]["faces"]["7"]
    mid, first = [f for f in ("3", "0", "10") if f != face][:2]
    packet["final"]["conflicts"] = [_conflict("one", "7", mid, first, a="胜负彩写法甲"), _conflict("two", "7", face, mid, a="胜负彩写法甲")]
    packet["final"]["rulings"] = {"one": {"pick": "a", "at": "2027-01-01T12:00+08:00"}, "two": {"pick": "a", "at": "2027-01-01T15:00+08:00"}}
    got = sf.before_jun(packet["final"])
    assert got["tickets"]["sfc"]["7"] == first
    assert {r["ticket"] for r in got["restored"]} == {"sfc"}   # 条目只说胜负彩，任九不动


def test_cells_that_cannot_be_undone_are_named_and_not_counted():
    packet = _case()
    face = packet["final"]["sfc"]["faces"]["7"]
    packet["final"]["conflicts"] = [_conflict("x", "7", face, None), _conflict("money", "-", None, None)]
    packet["final"]["rulings"] = {"x": {"pick": "a"}, "money": {"pick": "a"}}
    doc = _build(packet)
    assert {u["no"] for u in doc["unclear"]} == {"7"} and any("money" in f for f in doc["flags"])
    slips = [("sfc", "T1", {**doc["tickets"]["sfc"], "7": "1" if face != "1" else "0"})]
    got = {r["counter"]: r for r in sf.tallies(ISSUE, doc, slips, ["3"] * 14, source="t")}
    assert got["vsjun.sys_minus_jun.sfc"]["total"] == 0 and "分不清" in got["vsjun.sys_minus_jun.sfc"]["note"]


def test_reading_is_unbiased_when_the_price_is_right_and_covering_more_does_not_win():
    fair = {"1": {"3": 0.5, "1": 0.3, "0": 0.2}, "2": {"3": 0.4, "1": 0.25, "0": 0.35}}
    a, b = [{"1": "31", "2": "3"}, {"1": "3"}], [{"1": "310", "2": "10"}]
    mean = second = 0.0
    for r in product("310", repeat=2):
        ms, _ = sf.matches(a, b, fair, [*r, *"3" * 12])
        gap = sum(m["x"] - m["e"] for m in ms)
        p = fair["1"][r[0]] * fair["2"][r[1]]
        mean, second = mean + p * gap, second + p * gap * gap
    assert mean == pytest.approx(0) and second == pytest.approx(sum(m["var"] for m in ms))
    assert sf.matches([{"1": "3"}], [{"2": "3"}], fair, ["3"] * 14) == ([], 2)     # 只有一方选的场不计
    assert sf.matches([{"1": "3"}], [{"1": "1"}], fair, ["*"] * 14)[0] == []       # 作废场


def _slips(doc):
    f = dict(doc["tickets"]["sfc"])
    f["3"] = "0" if f["3"] != "0" else "3"
    return [("sfc", "27001-T1", f)]


def test_tallies_add_up_and_an_issue_jun_skipped_only_compares_the_price():
    doc = _build(_case())
    results = ["3"] * 14
    got = {r["counter"]: r for r in sf.tallies(ISSUE, doc, _slips(doc), results, source="t")}
    assert set(got) == {c for c in sf.COUNTERS if c.endswith(".sfc")} | {"vsjun.sys_minus_price.rj"}
    a, b, c = (got[f"vsjun.{k}.sfc"] for k in ("sys_minus_jun", "jun_minus_price", "sys_minus_price"))
    for k in ("hits", "expected"):
        assert a[k] + b[k] == pytest.approx(c[k])
    assert {r["counter"] for r in sf.tallies(ISSUE, doc, [], results, source="t")} == {"vsjun.sys_minus_price.sfc", "vsjun.sys_minus_price.rj"}
    assert sf.tallies("26191", doc, [], results, source="t") == []
    (lost,) = sf.tallies(ISSUE, None, [], results, source="t")
    assert lost["note"].startswith("缺")


def test_the_two_price_readings_stay_hidden_with_f33_and_the_jun_one_is_shown():
    doc = _build(_case())
    rows = [it.record(i, **r) for i in map(str, range(27001, 27013)) for r in sf.tallies(i, doc, _slips(doc), ["3"] * 14, source="t")]
    text = it.render(rows)
    shown = next(x for x in text.splitlines() if x.startswith("vsjun.sys_minus_jun.sfc"))
    assert "净多盖中" in shown and "95% 区间" in shown and "命中" not in shown
    for key in sf.SEALED:
        for x in (x for x in text.splitlines() if x.startswith(key)):
            assert "跟 F33 一起遮，满 940 场再看" in x and "净多盖中 " not in x
    assert not [r for r in iteration_loop.counters_ready(rows) if r["counter"].startswith("vsjun.")]


def test_packet_check_names_missing_faces_and_leans_without_blocking():
    ok = _conflict("ok", "7", "3", "1")
    bad = {**_conflict("bad", "8", "3", None), sf.LEAN: None}
    money = _conflict("money", "-", None, None)
    lines = sf.check_lines(_case([ok, bad, money]), ISSUE)
    assert len(lines) == 2 and all("bad" in x and "ok" not in x and "money" not in x for x in lines)
    assert sf.check_lines(_case([ok, money]), ISSUE) == [] == sf.check_lines(_case([bad]), "26191")


def test_retro_and_commands_end_to_end(tmp_path, monkeypatch):
    packet = _case()
    zdir = _write(tmp_path, packet, closes="2026-01-01 20:00")
    run = CliRunner().invoke
    out = run(app, ["judgment", "system-final", "--issue", ISSUE, "--write", "--data-dir", str(tmp_path)])
    assert out.exit_code == 1 and "已停售" in out.output
    _write(tmp_path, packet)
    doc, _ = sf.save(tmp_path, ISSUE, now=_at("17:45"), by="session", **FAST)
    (zdir / "official-results.json").write_text(json.dumps({ISSUE: " ".join(["3"] * 14)}), encoding="utf-8")
    ch, sid, faces = _slips(doc)[0]
    slip = SimpleNamespace(slip_id=sid, channel="shengfucai", purchased=True, faces=faces)
    monkeypatch.setattr("nutmeg.decision.betslip.load_slips", lambda *a, **k: [slip])
    monkeypatch.setattr(final_retro, "_undiscussed_line", lambda *a: "")
    text = "\n".join(final_retro.steps(zdir, ISSUE))
    for word in ("系统定稿（裁决前）·", "按价形（同一刻的价）·", "Jun 实票·胜负彩 27001-T1", "三方不同的格"):
        assert word in text
    assert "三方不同的格" not in "\n".join(final_retro.steps(zdir, "26191"))
    sf.path_of(zdir, ISSUE).unlink()
    assert "没有存下" in "\n".join(final_retro.steps(zdir, ISSUE))
    assert copy.deepcopy(packet) == _case()
