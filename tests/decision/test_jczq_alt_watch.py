# ruff: noqa: E501  （测试数据一行一场）
"""前瞻实验 F35 竞彩场热门没赢时研究指平还是指负（Jun 2026-12-30「中间档：396 场、289 场」「照常计」）。"""
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from nutmeg.decision import jczq_alt_watch as w

REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"
FAIR = {"3": 0.50, "1": 0.28, "0": 0.22}
SHOWS_OUTCOME = {"main", "side", "verdict", "keys", "n_read"}


def _v(key, *, face="1", alt="1", first="3", fair=None, day="2027-01-05", prospective=True, src="read_time"):
    fair = fair or FAIR
    return SimpleNamespace(key=key, day=day, kickoff=f"{day}T20:00:00+08:00", face=face, fair=fair, fav=max("310", key=fair.get),
                           price_src=src, research={"prospective": prospective, "stance_face": first, "stance_alt": alt})


def test_scope_and_every_gap_is_counted_with_its_reason():
    views = [_v("ok"), _v("old", day="2026-12-31"), _v("late-research", prospective=False), _v("no-price", src="sporttery"),
             _v("draw-top", fair={"3": .3, "1": .4, "0": .3}), _v("other-pick", first="1"), _v("no-alt", alt=None),
             _v("alt-is-fav", alt="3"), _v("open", face=None), _v("fav-won", face="3")]
    got = w.collect(views, unpriced=["2027-01-06", "2026-12-30"])
    assert [r["key"] for r in got["rows"]] == ["ok"]
    assert got["cells"] == {"计数": 1, "没有赛前研究": 1, "没有读判时的价": 2, "平局最大": 1, "研究首选不是热门": 1,
                            "研究没写指哪面": 2, "等赛果": 1, "热门赢了": 1}
    p = w.progress(got, n_min=3)
    assert (p["n"], p["left"], p["waiting"], p["in_scope"]) == (1, 2, 1, 3)


def test_market_share_uses_only_the_two_losing_faces_on_either_side():
    row = w.collect([_v("a")])["rows"][0]
    assert row["p"] == pytest.approx(0.56) and row["hit"] == 1
    away = w.collect([_v("b", fair={"3": .22, "1": .28, "0": .50}, first="0", alt="3", face="1")])["rows"][0]
    assert away["p"] == pytest.approx(0.44) and away["hit"] == 0 and away["second"] == "1"


def test_before_the_gate_no_right_or_wrong_is_reachable():
    views = [_v("a"), _v("b", face="0")]
    got = w.reading(w.collect(views), n_min=3)
    assert got["crossed"] is False and not SHOWS_OUTCOME & set(got)
    flipped = w.reading(w.collect([_v("a", face="0"), _v("b", face="1")]), n_min=3)
    assert got == flipped                                    # 对错换了，满门槛前看到的一个字都不变
    assert w.progress_text(got) == w.progress_text(flipped)


def test_reads_the_first_n_by_kickoff_once():
    views = [_v("late", face="0", day="2027-01-09"), _v("a", day="2027-01-02"), _v("b", alt="0", face="0", day="2027-01-03")]
    got = w.reading(w.collect(views), n_min=2)
    assert got["keys"] == ["a", "b"] and got["main"]["metric_pp"] == pytest.approx((0.44 + 0.56) / 2 * 100)
    half = 1.959964 * (2 * 0.56 * 0.44) ** 0.5 / 2 * 100
    assert got["main"]["ci_low_pp"] == pytest.approx(50 - half)
    assert got["side"]["指平"]["n"] == got["side"]["指负"]["n"] == got["side"]["和价格第二面不同"]["n"] == 1


@pytest.mark.parametrize("faces,verdict", [("1", "成立"), ("0", "方向反了"), ("10", "看不出")])
def test_verdicts(faces, verdict):
    views = [_v(f"m{i:02d}", face=faces[i % len(faces)]) for i in range(40)]
    assert w.reading(w.collect(views), n_min=40)["verdict"] == verdict


# ---------------- 剔足彩同场 ----------------

def _row(key, home, away, *, src=("jczq",), zucai=None, kick="2027-01-05T20:15:00+08:00", price=True):
    fair = {"fair": FAIR}
    return {"key": key, "match_id": key, "date": kick[:10], "home": home, "away": away, "kickoff": kick, "src": list(src),
            "zucai": zucai, "price_read_time": fair if price else None, "result": {"face": "1"},
            "research": {"prospective": True, "stance_face": "3", "stance_alt": "1"}}


def _data(tmp_path, rows, *, issue=True):
    z = tmp_path / "zucai"
    z.mkdir()
    if issue:
        (z / "26195-issue.json").write_text(json.dumps({"matches": [
            {"match_no": 1, "home_team": "国安", "away_team": "叻武里", "kickoff_bj": "2027-01-05 00:00"},
            {"match_no": 2, "home_team": "甲队", "away_team": "乙队", "kickoff_bj": "2027-01-05 20:15"}]}, ensure_ascii=False), "utf-8")
        (z / "26195-channel-map.auto.json").write_text(json.dumps({"mapped": 2}), "utf-8")
    table = tmp_path / "samples.jsonl"
    table.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    return tmp_path, table


def test_zucai_twins_are_dropped_by_any_of_the_three_checks(tmp_path):
    rows = [_row("mapped", "译名一", "译名二"),                                        # 只有对号表连上
            _row("merged", "丙队", "丁队", src=("jczq", "zucai"), zucai={"issue": "26194", "no": 3}),   # 只有样本表连上
            _row("neither", "北京国安", "叻武里"),                                      # 两张表都没有，靠队名别名
            _row("zucai-row", "国安", "叻武里", src=("zucai",), zucai={"issue": "26195", "no": 1}, kick="2027-01-05T00:00+08:00"),
            _row("next-round", "北京国安", "叻武里", kick="2027-01-12T20:15:00+08:00"),   # 同两队另一场，不剔
            _row("jczq-only", "神户胜利", "町田泽维"), _row("bare", "戊队", "己队", price=False)]
    data, table = _data(tmp_path, rows)
    views, unpriced = w.load(data, table)
    assert {v.key for v in views} == {"next-round", "jczq-only"} and unpriced == ["2027-01-05"]


def test_zucai_row_pointing_at_a_jczq_row_drops_that_row(tmp_path):
    """建表时只有一队认得出的同场不并行，足彩那行用 `same_match_as` 指着竞彩行：照剔。"""
    twin = _row("z", "甲队", "认不出的写法", src=("zucai",), zucai={"issue": "26195", "no": 2}, price=False)
    rows = [_row("pointed", "甲队全称", "另一种写法"), twin | {"same_match_as": "pointed"}, _row("jczq-only", "神户胜利", "町田泽维")]
    data, table = _data(tmp_path, rows)
    views, unpriced = w.load(data, table)
    assert {v.key for v in views} == {"jczq-only"} and unpriced == []


def test_without_any_issue_file_it_refuses_instead_of_counting_everything(tmp_path):
    data, table = _data(tmp_path, [_row("a", "神户胜利", "町田泽维")], issue=False)
    with pytest.raises(ValueError, match="剔不了足彩同场"):
        w.load(data, table)


# ---------------- 登记原件与结账 ----------------

def test_registry_doc_matches_the_code():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )

    doc = load_registry_doc(REG / "F35.json")
    require_external_first(doc)
    assert doc["exp_id"] == w.EXP_ID and doc["population"] == doc["falsifier"]["stratum"] == "jczq"
    assert doc["window"] == {"date_from": w.DATE_FROM, "n_min": w.N_MIN, "date_to": "2027-12-31"}
    assert doc["falsifier"]["n_min"] == w.N_MIN == 396 and doc["falsifier"]["looks"] == 1
    assert doc["registered_at"] < w.DATE_FROM and "首次满 396 场" in doc["stop_rule"]
    assert "396 场、289 场" in doc["authorization"]["words"] and doc["authorization"]["date"] == "2026-12-30"
    assert lane(doc) == "display" and is_observation_only(doc) and set(doc["exits"].values()) == {"none"}


def test_expiry_writes_one_short_grade():
    doc = json.loads((REG / "F35.json").read_text("utf-8"))
    kw = {"window": doc["window"], "falsifier": doc["falsifier"]}
    views = [_v("a"), _v("late", day="2028-01-01")]
    assert w.grade_f35(views, today="2027-12-31", **kw)[0] is None
    assert w.grade_f35(views, today="2028-01-01", **kw)[0].n_cum == 1
    empty = w.grade_f35([], today="2028-01-01", **kw)[0]
    assert empty.n_cum == 0 and (empty.ci_low_pp, empty.ci_high_pp) == (-100.0, 100.0)


def test_grade_before_and_after_registration(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    views = [_v(f"m{i:03d}") for i in range(300)]
    monkeypatch.setattr(w, "load", lambda *a, **k: (views, []))
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2027-06-01T12:00:00+08:00"))

    def run(*args):
        r = CliRunner().invoke(app, ["rsi", *args, "--data-dir", str(tmp_path / "data")])
        assert r.exit_code == 0, r.output
        return r.output

    def latest():
        with OntologyUnitOfWork(rsi_cli._kernel(tmp_path / "data").engine) as uow:
            return uow.rsi.latest_grade("F35", mode="prospective", stratum="jczq")

    grade = ("grade", "--exp", "F35", "--registry-dir", str(REG))
    assert "F35 写好、待登记：满门槛前只看进度：热门没赢 300/396 场" in run(*grade)
    assert "观察型" in run("register", str(REG / "F35.json"), "--by", "Jun")
    out = run(*grade)
    assert "300/396 场" in out and "不显示对错" in out and "指平" not in out and latest() is None
    views += [_v(f"n{i:03d}", day="2027-02-01") for i in range(100)]
    run(*grade)
    g = latest()
    assert g.n_cum == 396 and g.ci_low_pp > 0
