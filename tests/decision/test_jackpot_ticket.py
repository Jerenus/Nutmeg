# ruff: noqa: E501
"""按价两种票：胜负彩大奖形（每个组合估计税后一等奖 ≥¥10 万）与任九高命中形。"""
import json
import math
from itertools import product
from math import prod
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import double_basis as db
from nutmeg.decision import jackpot_ticket as jt
from nutmeg.interfaces.cli import app

DOC = json.loads((Path(__file__).parents[1] / "fixtures/jackpot_ticket_26186_26188.json").read_text("utf-8"))
ISSUES = ("26186", "26187", "26188")
# 2026-12-30 报告里的 ¥384 大奖形：票面、全对（1/N）、最热准许到哪个组合（1/N）。门槛用当期实际销量。
REPORT = {
    "26186": ("10 3 31 3 3 0 310 31 3 30 0 10 10 3", 1921, 223_906),
    "26187": ("3 10 3 10 10 3 3 3 3 310 10 10 31 3", 1595, 222_261),
    "26188": ("10 310 3 3 0 10 3 10 3 30 31 3 10 0", 1829, 223_003),
}
# 报告的求解把热度按 1/500 取整、偏保守；这里不取整，26186 与 26188 各找到一张更好的，26187 同一张
EXACT = {
    "26186": ("10 3 31 10 31 0 10 31 3 310 0 3 3 3", 1813),
    "26187": (REPORT["26187"][0], 1595),
    "26188": ("10 10 3 3 0 10 3 310 3 30 31 3 10 0", 1803),
}
# 报告里 ¥512＋¥256 两张各自的全对（第二张和第一张不重复）
REPORT_PAIR = {"26186": 0.000685780 + 0.000387066, "26187": 0.000726196 + 0.000434963,
               "26188": 0.000692212 + 0.000395957}
# 任九：报告票面（元）。包哪几场概率一样，报告与这里可以包不同的场，单双的格必须相同
RENJIU = {
    ("26186", 128): "1:310 2:3 3:310 4:310 6:0 9:3 11:0 12:30 14:3",
    ("26187", 128): "1:3 2:310 3:3 4:310 5:3 6:310 7:3 9:30 14:3",
    ("26188", 128): "1:310 2:310 3:3 4:3 5:0 6:310 7:31 12:3 14:0",
    ("26186", 256): "1:310 2:3 3:310 4:310 6:0 9:3 11:30 12:30 14:3",
    ("26187", 256): "1:3 2:310 3:3 4:310 5:31 6:310 7:3 9:30 14:3",
    ("26188", 256): "1:310 2:310 3:3 4:310 5:0 7:31 10:30 12:3 14:0",
}


def _faces(text):
    return dict(zip(jt.NOS, text.split(), strict=True))


def _actual(issue):
    """报告的口径：当期实际销量。三期都没有滚入。"""
    return {"sales": DOC["prizes"][issue]["sale_amount_sfc"], "rollover": 0.0, "rollover_known": True}


def _p(faces, issue):
    return db.ticket_p(faces, DOC["fair"][issue], sfc=True)


@pytest.mark.parametrize("issue", ISSUES)
def test_report_numbers_come_back(issue):
    text, one_in, hottest = REPORT[issue]
    faces, fair, pool = _faces(text), DOC["fair"][issue], _actual(issue)
    assert round(1 / _p(faces, issue)) == one_in and int(math.exp(-jt.hottest_allowed(pool))) == hottest
    each = [jt.first_prize(math.log(prod(db._mass(fair, n, f) for n, f in zip(jt.NOS, combo, strict=True))), pool)
            for combo in product(*faces.values())]
    assert min(each) == pytest.approx(jt.lowest_prize(faces, fair, pool)) and min(each) >= jt.FLOOR_YUAN


@pytest.mark.parametrize("issue", ISSUES)
def test_single_jackpot_ticket(issue):
    fair, pool = DOC["fair"][issue], _actual(issue)
    [faces] = jt.jackpot(fair, pool, tickets=1, total_yuan=384)
    text, one_in = EXACT[issue]
    assert faces == _faces(text) and round(1 / _p(faces, issue)) == one_in
    assert prod(map(len, faces.values())) <= 192
    assert _p(faces, issue) >= _p(_faces(REPORT[issue][0]), issue)
    assert jt.lowest_prize(faces, fair, pool) >= jt.FLOOR_YUAN - 0.01


@pytest.mark.parametrize("issue", ISSUES)
def test_two_tickets_never_share_a_combination(issue):
    fair, pool = DOC["fair"][issue], _actual(issue)
    a, b = jt.jackpot(fair, pool)
    notes = [prod(map(len, t.values())) for t in (a, b)]
    assert not jt.overlap(a, b) and max(notes) <= 256 and sum(notes) <= 384
    assert _p(a, issue) + _p(b, issue) >= REPORT_PAIR[issue] - 1e-9
    assert min(jt.lowest_prize(t, fair, pool) for t in (a, b)) >= jt.FLOOR_YUAN - 0.01


@pytest.mark.parametrize("issue,yuan", RENJIU)
def test_renjiu_ticket(issue, yuan):
    fair, report = DOC["fair"][issue], dict(x.split(":") for x in RENJIU[issue, yuan].split())
    got = jt.renjiu(fair, yuan=yuan)
    assert {n: f for n, f in got.items() if len(f) < 3} == {n: f for n, f in report.items() if len(f) < 3}
    assert len(got) == 9 and 2 * prod(map(len, got.values())) <= yuan
    assert db.ticket_p(got, fair, sfc=False) == pytest.approx(db.ticket_p(report, fair, sfc=False), rel=1e-6)


def test_renjiu_ticket_survives_price_rounding():
    for fair in DOC["fair"].values():
        rounded = {n: {k: round(v, 4) for k, v in f.items()} for n, f in fair.items()}
        assert jt.renjiu(fair) == jt.renjiu(rounded)


@pytest.mark.parametrize("cap", [1, 6, 12, 40])
@pytest.mark.parametrize("slack", [0.3, 1.5, 3.0])
def test_solver_matches_brute_force(cap, slack):
    """十场钉死一面，剩四场逐一列完，和求解器比。"""
    fair, fixed = DOC["fair"]["26188"], {n: "3" for n in jt.NOS[4:]}
    base = sum(math.log(db._mass(fair, n, "3")) for n in fixed)

    def hot(faces):
        return base + sum(math.log(max(db._mass(fair, n, f) for f in fs)) for n, fs in zip(jt.NOS, faces, strict=False))

    limit = hot(["310"] * 4) - slack
    p = [prod(db._mass(fair, n, f) for n, f in zip(jt.NOS, fs, strict=False)) * math.exp(base)
         for fs in product(jt._FACE_SETS, repeat=4) if prod(map(len, fs)) <= cap and hot(fs) <= limit]
    got = jt._best(jt._solve(fair, limit, cap, fixed), cap)
    assert (got is None) == (not p)
    if p:
        assert got[0] == pytest.approx(max(p), rel=1e-12) and _p(got[1], "26188") == pytest.approx(got[0])


def test_threshold_is_the_floor():
    pool = _actual("26186")
    assert jt.first_prize(jt.hottest_allowed(pool), pool) == pytest.approx(jt.FLOOR_YUAN)


def test_no_ticket_when_the_pool_is_too_small():
    pool = {"sales": 200_000.0, "rollover": 0.0, "rollover_known": True}
    assert jt.jackpot(DOC["fair"]["26186"], pool) is None


def test_pool_uses_only_what_is_known_before_sale_ends():
    prizes = {str(i): {"sale_amount_sfc": s, "pool_after": 0.0} for i, s in ((26001, 10.0), (26002, 30.0), (26003, 20.0))}
    prizes["26003"]["pool_after"] = 5.0
    prizes["26004"] = {"sale_amount_sfc": 999.0, "pool_after": 7.0}      # 当期自己的数不能用
    assert jt.pool_estimate(prizes, "26004") == {"sales": 25.0, "rollover": 5.0, "rollover_known": True}
    got = jt.pool_estimate(prizes, "26006")                              # 上一期还没开奖
    assert got["rollover"] == 0 and not got["rollover_known"]
    with pytest.raises(jt.JackpotError):
        jt.pool_estimate({}, "26004")


# —— 命令 ————————————————————————————————————————————————————————

def _store(root, issue="26188", *, built_at="2026-12-20T18:45:05+08:00", final=None, **legs):
    z = root / "zucai"
    z.mkdir()
    docs = {f"{issue}-legs-base.json": {"built_at": built_at, "legs": {n: {"fair": f} for n, f in DOC["fair"][issue].items()}, **legs},
            f"{issue}-issue.json": {"sale_deadline": "2026-12-20 21:30"},
            f"{issue}-packet.json": {"issue": issue, "rows": [], **({"final": final} if final else {})},
            "official-prizes.json": {"issues": DOC["prizes"]}}
    for name, doc in docs.items():
        (z / name).write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return z


def _run(root, *args):
    return CliRunner().invoke(app, ["judgment", "jackpot-ticket", "--issue", "26188", "--data-dir", str(root), *args])


def test_command_prints_and_writes_nothing(tmp_path):
    main = _faces(REPORT["26188"][0])
    z = _store(tmp_path, final={"sfc": {"faces": main}, "renjiu": {"tickets": [{"faces": {n: "3" for n in jt.NOS[:9]}}]}})
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    out = _run(tmp_path)
    assert out.exit_code == 0, out.output
    assert "两张组合不重复" in out.output and "还没进规则" in out.output and "｜主形 " in out.output
    assert "场 5：高命中形 0｜任九1 3" in out.output
    assert {p: p.read_bytes() for p in z.parent.rglob("*") if p.is_file()} == before


def test_command_without_a_final_ticket(tmp_path):
    _store(tmp_path)
    out = _run(tmp_path, "--sfc-tickets", "1", "--sfc-total", "384")
    assert out.exit_code == 0 and "不比主形" in out.output and "第 2 张" not in out.output


def test_command_refuses_prices_from_after_the_deadline(tmp_path):
    _store(tmp_path, built_at="2026-12-20T21:30:00+08:00")
    out = _run(tmp_path)
    assert out.exit_code == 1 and "停售后的价" in out.output


def test_command_refuses_missing_prices(tmp_path):
    _store(tmp_path, legs={})
    out = _run(tmp_path)
    assert out.exit_code == 1 and "缺价" in out.output
