# ruff: noqa: E501
"""大奖形的并排对照：指定场次、换格清单、判断排序版、单选否决、停售前存一份（Jun 2026-12-31「都加」）。"""
import json
from datetime import datetime
from math import prod
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import double_basis as db
from nutmeg.decision import fav_miss as fm
from nutmeg.decision import jackpot_ticket as jt
from nutmeg.decision import jackpot_watch as jw
from nutmeg.decision import s1_hot
from nutmeg.interfaces.cli import app

DOC = json.loads((Path(__file__).parents[1] / "fixtures/jackpot_ticket_26186_26188.json").read_text("utf-8"))
FAIR = DOC["fair"]["26188"]
POOL = {"sales": DOC["prizes"]["26188"]["sale_amount_sfc"], "rollover": 0.0, "rollover_known": True}
ISSUE, CLOSES = "27001", "2027-01-01T20:00:00+08:00"
HOT = {n: f for n, (f, _) in jw.favourites(FAIR).items()}


@pytest.fixture(scope="module")
def base():
    return jt.jackpot(FAIR, POOL)


@pytest.fixture(scope="module")
def one():
    return jt.jackpot(FAIR, POOL, tickets=1, total_yuan=384)


def _check(tickets):
    notes = [prod(map(len, t.values())) for t in tickets]
    assert max(notes) <= 256 and sum(notes) <= 384 and min(jt.lowest_prize(t, FAIR, POOL) for t in tickets) >= jt.FLOOR_YUAN - 0.01
    assert len(tickets) == 1 or not jt.overlap(*tickets)


def test_forced_games_hold_on_the_first_ticket(base):
    got = jt.around(FAIR, POOL, base, jt.forced(HOT, ["1"], ["12"]))
    assert HOT["1"] in got[0]["1"] and HOT["12"] not in got[0]["12"] and len(got) == 2
    _check(got)


def test_a_rule_the_ticket_already_meets_changes_nothing(base):
    held = [n for n in HOT if HOT[n] in base[0][n]]
    assert jt.around(FAIR, POOL, base, jt.forced(HOT, held, [n for n in HOT if n not in held])) == base


def test_forced_ticket_is_the_best_one_that_obeys():
    """十场钉死一面，剩四场逐一列完，和求解器比。"""
    from itertools import product

    import numpy as np

    fixed = {n: "3" for n in jt.NOS[4:]}
    rule = jt.forced(HOT, ["1"], ["4"])

    def logs(faces, pick):
        return sum(np.log(pick(db._mass(FAIR, n, f) for f in fs)) for n, fs in faces.items())

    limit = logs({**dict.fromkeys(jt.NOS[:4], "310"), **fixed}, max) - 1.0
    best = max((prod(db._mass(FAIR, n, f) for n, f in t.items()) for fs in product(jt._FACE_SETS, repeat=4)
                if prod(map(len, fs)) <= 12 and HOT["1"] in fs[0] and HOT["4"] not in fs[3]
                and logs(t := {**dict(zip(jt.NOS, fs, strict=False)), **fixed}, max) <= limit), default=None)
    got = jt._best(jt._solve(FAIR, limit, 12, {**fixed, **rule}), 12)
    assert best and got[0] == pytest.approx(best, rel=1e-12)


@pytest.mark.parametrize(("must", "must_not", "word"), [(["1"], ["1"], "同时"), (["15"], [], "没有热门"), (["x"], [], "没有热门")])
def test_bad_games_are_refused(must, must_not, word):
    with pytest.raises(jt.JackpotError, match=word):
        jt.forced(HOT, must, must_not)


def test_swap_list_prices_both_ways(one):
    rows = jw.swaps(FAIR, POOL, one, total_yuan=384, slip_yuan=384)
    assert [r["no"] for r in rows] == list(HOT)
    for r in rows:
        same, other = (r["must"], r["must_not"]) if r["held"] else (r["must_not"], r["must"])
        assert same == {"first": 0.0, "both": 0.0} and (other is None or 0 <= other["first"] < 1)
    lines = jw.swap_lines(rows, 1)
    assert len(lines) == 1 + len(rows) and sum("← 便宜" in x for x in lines) == sum(
        (r["must_not"] if r["held"] else r["must"] or {"first": 1})["first"] <= jw.CHEAP for r in rows)
    assert "做不到" in jw.swap_lines([{**rows[0], "must": None, "must_not": None}], 1)[1]


def test_no_ticket_over_the_floor_reads_as_impossible(base, monkeypatch):
    monkeypatch.setattr(jt, "_solve", lambda *a, **k: {})
    held = next(n for n in HOT if HOT[n] in base[0][n])
    assert jt.around(FAIR, POOL, base, jt.forced(HOT, [], [held])) is None
    got, steps = jw.judged(FAIR, POOL, base, _tiers({held: fm.MISS}))
    assert got == base and (not steps or steps[0]["why"] == "凑不出过门槛的票")


def _tiers(d):
    return {n: {"tier": t, "basis": "x"} for n, t in d.items()}


def test_judged_version_adds_in_a_fixed_order_and_stops_at_the_cap(base):
    favs = jw.favourites(FAIR)
    inside = [n for n in favs if fm.in_range(favs[n][1])]
    tiers = _tiers({n: fm.MISS if i % 2 else fm.WIN for i, n in enumerate(inside)} | {"3": fm.MISS})     # 场 3 是 69%，不在范围
    got, steps = jw.judged(FAIR, POOL, base, tiers)
    _check(got)
    assert [s["no"] for s in steps] == sorted(inside, key=lambda n: (abs(favs[n][1] - 0.5), int(n)))
    assert all((HOT[s["no"]] in got[0][s["no"]]) == (s["want"] == "押") for s in steps if s["done"])
    assert any(s["done"] for s in steps) and any(not s["done"] and "超过 10%" in s["why"] for s in steps)
    assert jw.cost(got, base, FAIR) <= jw.MAX_COST and jw.cost(got, base, FAIR) == [s["cost"] for s in steps if s["done"]][-1]
    assert jw.judged(FAIR, POOL, base, dict(reversed(tiers.items()))) == (got, steps)
    assert jw.judged(FAIR, POOL, base, _tiers({n: fm.SAME for n in inside})) == (base, [])


def test_equally_near_games_go_by_number(base, monkeypatch):
    monkeypatch.setattr(jw, "favourites", lambda fair: {"10": ("3", 0.45), "2": ("3", 0.55), "9": ("3", 0.5)})
    monkeypatch.setattr(jt, "around", lambda *a, **k: base)
    assert [s["no"] for s in jw.judged(FAIR, POOL, base, _tiers(dict.fromkeys(("10", "2", "9"), fm.MISS)))[1]] == ["9", "2", "10"]


def test_veto_takes_most_warnings_then_the_lower_price():
    assert tuple(jw.WARNINGS) == s1_hot.CORE
    singles = [n for n in HOT if n not in ("1", "2")]
    ticket = {n: HOT.get(n, "310") if n in singles else "310" for n in jt.NOS}
    favs = jw.favourites(FAIR)
    low = min(singles, key=lambda n: favs[n][1])
    got = jw.veto([ticket], FAIR, {})
    assert got["no"] == low and "没有一条亮警示" in jw.veto_line(got) and "信号不全" in jw.veto_line(got)
    core = {"3": {"n": 2, "full": True, "on": ["anchor_fail", "warn2"]}, "1": {"n": 4, "full": True, "on": []}}
    got = jw.veto([ticket], FAIR, core)
    assert got["no"] == "3" and "强队骨架缺人；否决项预警 ≥2" in jw.veto_line(got)       # 场 1 警示更多，但票里不是单
    assert jw.veto([dict.fromkeys(jt.NOS, "310")], FAIR, core) is None


# —— 存一份、次日 ————————————————————————————————————————————————————————

def _store(root, *, frozen=True, at="2026-12-31T21:40+08:00", issue=ISSUE):
    z = root / "zucai"
    z.mkdir(parents=True)
    t1 = [{"no": n, "fav_miss": fm.MISS if n in ("12", "4") else fm.SAME, "fav_miss_basis": "主力停赛"} for n in jt.NOS]
    docs = {f"{issue}-packet.json": {"issue": issue, "rows": [], "final": {"at": "2027-01-01T17:30:00+08:00", "t1": t1, fm.AT: at}},
            f"{issue}-issue.json": {"sale_deadline": CLOSES}, "official-prizes.json": {"issues": DOC["prizes"]},
            f"{issue}-legs-base.json": {"built_at": "2027-01-01T17:15:00+08:00", "legs": {n: {"fair": f} for n, f in FAIR.items()}},
            f"{issue}-situ-m12.json": {"situations": dict.fromkeys(s1_hot.CORE, True)}}
    if frozen:
        docs[f"{issue}-system-final.json"] = {"fair": {n: {"3": f["home"], "1": f["draw"], "0": f["away"]} for n, f in FAIR.items()}, "price_at": "p"}
    for name, doc in docs.items():
        (z / name).write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return z


def _now(hm):
    return datetime.fromisoformat(f"2027-01-01T{hm}:00+08:00")


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """巡检真存过一次的目录（换格清单要几秒，几条用例共用）→ (目录, 提示行)。"""
    root = tmp_path_factory.mktemp("saved")
    _store(root)
    return root, jw.auto(root, ISSUE, now=_now("18:00"))


def test_both_versions_are_saved_once_from_the_frozen_price(saved):
    tmp_path, line = saved
    z = tmp_path / "zucai"
    doc = jw.load(z, ISSUE)
    assert "按价版 2 张" in line and doc["price_at"] == "p" and doc["at"].startswith("2027-01-01T18:00") and doc["by"] == "auto"
    assert len(doc["price"]) == len(doc["judged"]) == 2 and doc["steps"] and doc["swaps"] and doc["tiers"]["12"]["tier"] == fm.MISS
    assert doc["core"]["12"] == {"n": 4, "full": True, "on": list(s1_hot.CORE)}
    before = jw.path_of(z, ISSUE).read_bytes()
    assert jw.auto(tmp_path, ISSUE, now=_now("18:15")) is None
    with pytest.raises(jw.WatchError, match="已经存过"):
        jw.save(tmp_path, ISSUE, now=_now("18:15"), by="session")
    assert jw.path_of(z, ISSUE).read_bytes() == before


@pytest.mark.parametrize(("kw", "hm"), [({"frozen": False}, "18:00"), ({}, "20:00")])
def test_nothing_is_saved_without_a_price_or_after_the_deadline(tmp_path, kw, hm):
    z = _store(tmp_path, **kw)
    assert jw.auto(tmp_path, ISSUE, now=_now(hm)) is None and jw.load(z, ISSUE) is None
    with pytest.raises(jw.WatchError):
        jw.save(tmp_path, ISSUE, now=_now(hm), by="session")


def test_untimed_tiers_are_not_used(tmp_path, monkeypatch):
    monkeypatch.setattr(jw, "swaps", lambda *a, **k: [])
    z = _store(tmp_path, at=None)
    jw.auto(tmp_path, ISSUE, now=_now("18:00"))
    doc = jw.load(z, ISSUE)
    assert doc["steps"] == [] and doc["judged"] == doc["price"] and "没用三档" in doc["flags"][0]


def test_next_day_scores_the_games_that_differ(saved):
    doc, results = jw.load(saved[0] / "zucai", ISSUE), ["1"] * 14
    differ = {n for n in jt.NOS if any(sum(x in t["faces"][n] for t in doc["price"]) != sum(x in t["faces"][n] for t in doc["judged"]) for x in "310")}
    ms = jw.cells(doc, results)
    assert {m["no"] for m in ms} == differ and differ
    text = "\n".join(jw.retro_lines(ISSUE, doc, results))
    assert "判断排序版第 1 张" in text and "倒了，开平" in text and text.count("\n| ") == len(ms) + 1
    assert "没存下" in "\n".join(jw.retro_lines(ISSUE, None, results)) and jw.retro_lines("26191", None, results) == []


def test_the_patrol_saves_it(tmp_path, monkeypatch, capsys):
    from nutmeg.interfaces.cli import zucai

    monkeypatch.setattr(jw, "swaps", lambda *a, **k: [])
    z = _store(tmp_path)
    report = {"now": _now("18:00").isoformat(), "issues": {ISSUE: {}}}
    zucai._save_jackpot_watch(tmp_path, report, dry_run=True)
    assert jw.load(z, ISSUE) is None
    zucai._save_jackpot_watch(tmp_path, report, dry_run=False)
    assert jw.load(z, ISSUE) and "大奖形对照" in capsys.readouterr().out
    monkeypatch.setattr(jw, "auto", lambda *a, **k: 1 / 0)
    zucai._save_jackpot_watch(tmp_path, report, dry_run=False)
    assert "没存成" in capsys.readouterr().out


def _run(root, *args):
    return CliRunner().invoke(app, ["judgment", "jackpot-ticket", "--issue", ISSUE, "--data-dir", str(root), *args])


def test_command_prints_the_side_views_and_writes_nothing(tmp_path):
    _store(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    plain = _run(tmp_path)
    assert plain.exit_code == 0 and "【单选否决】" in plain.output and "【换格清单】" not in plain.output and "【判断排序版】" not in plain.output
    out = _run(tmp_path, "--must", "1", "--must-not", "12", "--swaps", "--judged")
    assert out.exit_code == 0, out.output
    assert "必须押热门 场 1，必须不押热门 场 12" in out.output and "【换格清单】" in out.output and "场 12（52.2%）更可能不胜" in out.output
    assert out.output.startswith(plain.output.split("【单选否决】")[0])          # 推荐位那几段一字不变
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    bad = _run(tmp_path, "--must", "1", "--must-not", "1")
    assert bad.exit_code == 1 and "同时写了" in bad.output


def test_the_saved_total_follows_the_month_pool(tmp_path, monkeypatch):
    from nutmeg.decision import recommended

    z = _store(tmp_path)
    side = (z / f"{ISSUE}-packet.json").read_bytes()
    monkeypatch.setattr(jw, "swaps", lambda *a, **k: [])
    monkeypatch.setattr(recommended, "pool_spent", lambda *a: True)
    doc = jw.save(tmp_path, ISSUE, now=_now("18:00"), by="session")
    assert doc["total_yuan"] == 512 and all(sum(t["price"] for t in doc[k]) <= 512 for k in ("price", "judged"))
    assert (z / f"{ISSUE}-packet.json").read_bytes() == side


def test_write_keeps_the_recommended_tickets_free_of_the_side_views(tmp_path, monkeypatch):
    z = _store(tmp_path)
    issue = json.loads((z / f"{ISSUE}-issue.json").read_text("utf-8")) | {"sale_deadline": "2099-01-01T20:00:00+08:00"}
    (z / f"{ISSUE}-issue.json").write_text(json.dumps(issue), "utf-8")

    def written(*args):
        assert _run(tmp_path, "--write", *args).exit_code == 0
        doc = json.loads((z / f"{ISSUE}-packet.json").read_text("utf-8"))
        return set(doc), {k: v for k, v in doc["recommended"].items() if k != "at"}

    assert written() == written("--must-not", "12", "--judged")


def test_command_save_stands_alone(tmp_path, monkeypatch):
    z = _store(tmp_path)
    monkeypatch.setattr(jw, "swaps", lambda *a, **k: [])
    assert _run(tmp_path, "--save", "--write").exit_code == 1
    assert _run(tmp_path, "--save", "--swaps").exit_code == 1 and jw.load(z, ISSUE) is None
    monkeypatch.setattr(jw.system_final, "window", lambda d: tuple(datetime.fromisoformat("2099-01-01T20:00:00+08:00") for _ in range(3)))
    out = _run(tmp_path, "--save")
    assert out.exit_code == 0 and "已存：27001-jackpot-watch.json" in out.output and jw.load(z, ISSUE)["by"] == "session"
    assert _run(tmp_path, "--save").exit_code == 1
