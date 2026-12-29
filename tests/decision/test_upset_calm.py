# ruff: noqa: E501  （测试数据一行一场）
"""前瞻实验 F32 翻车面放心档（Jun 2026-12-29「1,442 场，到期 2027-12-31」「照常计」「读研究原件」）。"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from nutmeg.decision import upset_calm as uc
from nutmeg.decision import upset_tier as ut

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
CALM = ({"fav_absence": False, "hole_gate3": False, "fatigue_two_step": False}, "none")
DARK = ({"fav_absence": True, "hole_gate3": False, "fatigue_two_step": False}, "fav")
ALERT = ({"fav_absence": True, "hole_gate3": True, "fatigue_two_step": True}, "fav")
GAP = ({"fav_absence": None, "hole_gate3": False, "fatigue_two_step": False}, "none")


@pytest.fixture(autouse=True)
def _flags(monkeypatch):
    monkeypatch.setattr("nutmeg.decision.s1_situations.situations", lambda v: v.flags)


def _v(key, kind=CALM, *, face="3", p=0.5, day="2027-01-05", prospective=True):
    flags, rel = kind
    fair = {"3": p, "1": 0.27, "0": round(0.73 - p, 4)}
    return SimpleNamespace(key=key, day=day, kickoff=f"{day}T20:00:00+08:00", face=face, fair=fair, fair_c=fair,
                           fav=max("310", key=fair.get), price_src="read_time", flags=flags,
                           research={"prospective": prospective, "hole": {"rel": rel}})


def test_only_prospective_settled_favourites_from_the_start_day_are_counted():
    views = [_v("ok"), _v("early", day="2026-12-31"), _v("weak", p=0.44), _v("open", face=None),
             _v("late-research", prospective=False), _v("gap", GAP)]
    got = uc.rows(views)
    assert [(r["key"], r["tier"]) for r in got] == [("gap", ut.GAP), ("ok", ut.CALM)]
    assert uc.progress(got, n_min=3) == {"n": 1, "gate": 3, "left": 2,
                                         "tiers": {ut.CALM: 1, ut.ALERT: 0, ut.DARK: 0, ut.GAP: 1}}


def test_before_the_gate_no_outcome_is_shown():
    got = uc.reading(uc.rows([_v("a"), _v("b", DARK, face="0")]), n_min=3)
    assert got["crossed"] is False
    assert not {"main", "groups", "side", "verdict"} & set(got)


def test_the_reading_is_calm_minus_the_rest_on_the_first_n_only():
    views = [_v("a", day="2027-01-02"), _v("b", day="2027-01-03"),
             _v("c", DARK, face="1", day="2027-01-04"), _v("d", ALERT, face="0", day="2027-01-05"),
             _v("e", face="0", day="2027-01-06")]                      # 满门槛之后的场不进
    got = uc.reading(uc.rows(views), n_min=4)
    assert got["keys"] == ["a", "b", "c", "d"] and got["groups"][ut.CALM]["n"] == 2
    # 放心：0 − 50 = −50；其余：100 − 50 = +50
    assert got["main"]["metric_pp"] == pytest.approx(-100)
    half = 1.959964 * (0.25 / 2 + 0.25 / 2) ** 0.5 * 100
    assert got["main"]["ci_high_pp"] == pytest.approx(-100 + half)
    assert got["verdict"] == "成立"


def test_reversed_and_unclear_and_empty_group():
    flip = [_v(f"c{i}", face="0") for i in range(8)] + [_v(f"d{i}", DARK) for i in range(8)]
    assert uc.reading(uc.rows(flip), n_min=16)["verdict"] == "方向反了"
    even = [_v(f"{k}{i}", t, face="30"[i % 2]) for i in range(8) for k, t in (("c", CALM), ("d", DARK))]
    assert uc.reading(uc.rows(even), n_min=16)["verdict"] == "看不出"
    assert uc.reading(uc.rows([_v("a")]), n_min=1)["main"] is None


def test_a_changed_tier_definition_stops_the_count(monkeypatch):
    monkeypatch.setattr(ut, "VERSION", "A6/B2-v2")
    with pytest.raises(ValueError, match="口径变了"):
        uc.rows([])


def test_registry_doc_matches_the_code():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F32.json")
    require_external_first(doc)
    assert doc["exp_id"] == uc.EXP_ID and not (REG / "_draft_F32.json").exists() and "draft" not in doc
    assert doc["window"] == {"date_from": uc.DATE_FROM, "n_min": uc.N_MIN, "date_to": "2027-12-31"}
    assert doc["falsifier"]["n_min"] == uc.N_MIN == 1442 and doc["falsifier"]["looks"] == 1
    assert doc["registered_at"] == "2026-12-30" < uc.DATE_FROM
    assert "首次满 1,442 场" in doc["stop_rule"] and "Jun 2026-12-29 对这一条答「照常计」" in doc["stop_rule"]
    assert "比照" not in doc["stop_rule"] and "读研究原件" in doc["stop_rule"]
    assert doc["authorization"]["date"] == "2026-12-29" and "1,442 场，到期 2027-12-31" in doc["authorization"]["words"]
    assert lane(doc) == "display" and is_observation_only(doc) and set(doc["exits"].values()) == {"none"}


def test_page_column_shows_counts_only_from_26191(tmp_path, monkeypatch):
    from nutmeg.decision import hole_catch

    title = "「放心」档的热门，真的比别的场少翻车吗"
    g = uc.progress(uc.rows([_v("a"), _v("b", DARK, face="0"), _v("c", GAP)]))
    page = hole_catch.page_html("26191", [], calm=g)
    assert title in page and "<b>2</b> / 1442 场｜还差 1440 场" in page and "判不了 1 场" in page
    assert title not in hole_catch.page_html("26190", [], calm=g)
    assert "进度这一期写缺" in hole_catch.page_html("26191", [])
    monkeypatch.setattr(uc, "_table_rows", lambda _m: uc.rows([_v("a", day="2027-01-02"), _v("b", day="2027-01-09")]))
    monkeypatch.setattr("nutmeg.decision.s1_monthly.SAMPLES", REG / "F32.json")
    assert uc.page_progress("26195", "2027-01-05 18:00:00")["n"] == 1      # 只数停售日之前开球的场
    assert uc.page_progress("26190", None) is None
    monkeypatch.setattr("nutmeg.decision.s1_monthly.SAMPLES", tmp_path / "none.jsonl")
    assert uc.page_progress("26195", None) is None


def test_expiry_writes_one_short_grade_even_when_a_group_is_empty():
    doc = json.loads((REG / "F32.json").read_text("utf-8"))
    kw = {"window": doc["window"], "falsifier": doc["falsifier"]}
    views = [_v("a"), _v("b", day="2027-12-31"), _v("late", day="2028-01-01")]
    assert uc.grade_f32(views, today="2027-12-31", **kw)[0] is None
    g, _ = uc.grade_f32(views, today="2028-01-01", **kw)
    assert g.n_cum == 2 and (g.ci_low_pp, g.ci_high_pp) == (-100.0, 100.0)
    assert uc.grade_f32([], today="2028-01-01", **kw)[0].n_cum == 0


def test_grade_before_and_after_registration(tmp_path, monkeypatch):
    from datetime import datetime

    from typer.testing import CliRunner

    from nutmeg.decision import match_prospective as mp
    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    views = [_v(f"c{i}") for i in range(300)] + [_v(f"d{i}", DARK, face="30"[i % 2]) for i in range(1000)] + [_v("g", GAP)]
    monkeypatch.setattr(mp, "load", lambda *a, **k: views)
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-06-01T12:00:00+08:00"))

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(tmp_path / "data")])
        assert r.exit_code == 0, r.output
        return r.output

    def latest():
        with OntologyUnitOfWork(rsi_cli._kernel(tmp_path / "data").engine) as uow:
            return uow.rsi.latest_grade("F32", mode="prospective", stratum="pooled")

    grade = ("grade", "--exp", "F32", "--registry-dir", str(REG))
    assert "F32 写好、待登记：满门槛前只看进度：有档可判 1300/1442 场（判不了 1 场不计）" in run(*grade)
    assert "观察型" in run("register", str(REG / "F32.json"), "--by", "Jun")
    out = run(*grade)
    assert "1300/1442 场" in out and "2027-12-31 到期" in out and "放心 " not in out and latest() is None
    views += [_v(f"e{i}", ALERT, face="0", day="2027-02-01") for i in range(200)]
    run(*grade)
    g = latest()
    assert g.n_cum == 1442 and g.ci_high_pp < 0
