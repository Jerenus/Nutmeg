# ruff: noqa: E501  （夹具一行一场）
"""足彩独有的深研场补写「读判时价」「体彩价」「赛程损耗」三格，只从 `ZUCAI_PRICE_FROM` 往后（Jun 2026-12-30）。

端到端：小数据目录 → 建表脚本 → 样本表视图 → F27 / F30 / F32 各自的取数口。"""
import importlib.util
import json
from pathlib import Path

import pytest

from nutmeg.decision import first_impression as fi
from nutmeg.decision import match_prospective as mp
from nutmeg.decision import upset_calm as uc

_PATH = Path(__file__).parents[2] / "experiments" / "decision_samples_build.py"
_SPEC = importlib.util.spec_from_file_location("dsb_price", _PATH)
dsb = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(dsb)

INTL = {"home": 0.62, "draw": 0.22, "away": 0.16}
AVG500 = {"home": 0.60, "draw": 0.23, "away": 0.17}
KICKS = {1: "2026-12-30 23:59",      # 起点前一分钟
         2: "2026-12-31 00:00",      # 起点
         3: "2027-01-02 03:30",
         4: "2027-01-02 04:00",      # 国际盘没对上
         5: "2027-01-02 04:30"}      # 也在竞彩板上，竞彩那边没有读判时价


def _dump(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _build(tmp_path, monkeypatch, *, intl_at="2026-12-30T18:30:00", names=None, board=None,
           load_at="2026-12-30T18:45:00+08:00"):
    """`names`：{场号: (主, 客)} 换足彩写法；`board`：另加竞彩 12-30 板面的腿（对号表没连上的）。"""
    names = names or {}
    z, day = tmp_path / ".nutmeg-data" / "zucai", tmp_path / ".nutmeg-data" / "jczq/daily/2027-01-02"
    _dump(z / "27001-issue.json", {
        "issue_id": "27001", "sale_deadline": "2026-12-30 22:00",
        "matches": [{"match_no": n, "competition": "英超", "home_team": names.get(n, (f"{n}号主队",))[0],
                     "away_team": names.get(n, (0, f"{n}号客队"))[1],
                     "kickoff_bj": k, "match_date": k[:10]} for n, k in KICKS.items()]})
    _dump(z / "27001-legs-base.json", {"legs": {
        str(n): {"name": f"{n}号主队-{n}号客队", "prior": AVG500, "fair": AVG500, "match_id": f"match-{n}"}
        for n in KICKS}})
    _dump(z / "27001-odds-intl.json", {
        "issue_id": "27001", "source": "titan007", "captured_at": intl_at,
        "matches": [{"match_no": n, "fair": INTL, "books": 15,
                     "odds": {"home": 1.52, "draw": 4.3, "away": 5.9},
                     "opening_odds": {"home": 1.6, "draw": 4.1, "away": 5.4}} for n in KICKS if n != 4]})
    _dump(z / "27001-team-load.json", {"issue": "27001", "rows": {str(n): {
        "key": f"27001-{n}", "captured_at": load_at, "rest_diff": -4, "load_diff_14": 2, "flags": ["密集:home"],
        "home_load": {"rest_days": 3, "matches_14d": 4}, "away_load": {"rest_days": 7, "matches_14d": 2}}
        for n in KICKS if n != 3}})
    _dump(z / "official-results.json", {"27001": "3 3 3 3 3"})
    for n in KICKS:
        _dump(z / f"27001-research-m{n}.json", {
            "captured_at": "2026-12-30T17:00:00+08:00", "anchor_side": "home", "anchor_integrity": "pass",
            "hole_location": {"unit": "none", "side": "none", "priced_in": True}})
    _dump(day / "jczq-legs-base.json", {"legs": {"周六005": {
        "match_id": "match-5", "home_team": "5号主队", "away_team": "5号客队", "competition": "英超",
        "kickoff_bj": "2027-01-02T04:30+08:00"}}})
    if board:
        early = tmp_path / ".nutmeg-data" / "jczq/daily/2026-12-30"
        _dump(early / "jczq-legs-base.json", {"legs": {c: leg for c, (leg, _) in board.items()}})
        _dump(early / "bold_odds.json", {c: {"match_winner": {"fair_probability": fair, "bookmaker_count": 15}}
                                         for c, (_, fair) in board.items()})
        for c in board:
            _dump(early / f"research-{c}.json", {"captured_at": "2026-12-30T12:00:00+08:00", "anchor_side": "home"})
        _dump(tmp_path / ".nutmeg-data/jczq/jc-results.json", {"2026-12-30": {
            c: {"ft_home": 1, "ft_away": 0, "ht_home": 0, "ht_away": 0} for c in board}})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["build", "--to", "2027-01-03"])
    dsb.main()
    table = tmp_path / "experiments" / "decision-samples-v1.jsonl"
    rows = [json.loads(line) for line in table.read_text(encoding="utf-8").splitlines()]
    return {r["zucai"]["no"]: r for r in rows if r["zucai"]}, table


def test_start_is_the_day_after_jun_signed():
    assert dsb.ZUCAI_PRICE_FROM == "2026-12-31"


def test_only_matches_from_the_start_get_the_two_cells(tmp_path, monkeypatch):
    rows, _ = _build(tmp_path, monkeypatch)
    assert "price_read_time" not in rows[1] and "price_sporttery" not in rows[1]
    for n in (2, 3):
        got = rows[n]["price_read_time"]
        assert got["fair"] == pytest.approx({"3": 0.62, "1": 0.22, "0": 0.16})     # 国际盘，不是 500 的 0.60
        assert (got["books"], got["src"]) == (15, "zucai/27001-odds-intl")
        assert got["fetched_at"] == "2026-12-30T18:30:00"
        assert rows[n]["price_sporttery"]["fair"] is None and rows[n]["price_sporttery"]["missing"]


def test_unaligned_match_is_recorded_as_missing_not_filled_from_500(tmp_path, monkeypatch):
    rows, _ = _build(tmp_path, monkeypatch)
    assert rows[4]["price_read_time"]["fair"] is None
    assert rows[4]["price_read_time"]["missing"] == "国际盘没有对上这一场"
    assert rows[4]["belief"]["market"]["3"] == 0.60


def test_jczq_match_is_left_alone(tmp_path, monkeypatch):
    rows, _ = _build(tmp_path, monkeypatch)
    assert rows[5]["src"] == ["jczq", "zucai"]
    assert "price_read_time" not in rows[5] and "price_sporttery" not in rows[5]


def test_price_captured_after_kickoff_is_missing(tmp_path, monkeypatch):
    rows, _ = _build(tmp_path, monkeypatch, intl_at="2026-12-31T00:05:00")
    assert rows[2]["price_read_time"]["missing"] == "国际盘采集时刻不能证明早于开球"
    assert rows[3]["price_read_time"]["fair"]


def test_match_without_prospective_research_is_left_alone():
    row = {"src": ["zucai"], "kickoff": "2027-01-02T03:30+08:00", "research": {"prospective": None}}
    m = {"fair": INTL}
    kw = {"issue": "27001", "captured_at": "2027-01-01T18:30:00", "seen": dsb.SeenMatches()}
    assert dsb.zucai_only_cells(row, m, None, **kw) == {}
    row["research"]["prospective"] = True
    assert dsb.zucai_only_cells(row, m, None, **kw)


def test_counts_see_only_matches_from_the_start(tmp_path, monkeypatch):
    """起点之前的场进不了 F27 / F32 的视图，F30 也查不到它的赛果。"""
    rows, table = _build(tmp_path, monkeypatch)
    none = tmp_path / "no-scores.json"
    views = mp.load(table, none)
    assert {v.key for v in views} == {rows[2]["key"], rows[3]["key"]}
    assert all(v.price_src == "read_time" for v in views)
    assert set(fi.results_of(mp.load_index(table, none))) == {"match-2", "match-3"}
    assert [r["key"] for r in mp.f27_rows(views)] == ["match-2", "match-3"]
    assert [r["key"] for r in uc.rows(views)] == ["match-3"]        # F32 自己的起点 2027-01-01


@pytest.mark.parametrize("zucai_names, jczq_names", [
    (("国安", "叻武里"), ("北京国安", "叻武里")),            # 两边都在别名表里
    (("国安", "没收录的写法"), ("北京国安", "另一种写法")),    # 客队别名缺，靠主队认出来
])
def test_same_match_already_on_the_jczq_board_is_counted_once(tmp_path, monkeypatch, zucai_names, jczq_names):
    """竞彩按板面日（12-30）、足彩按开球日（12-31）记，对号表与建表都没连上：不当独有场补价。"""
    leg = {"match_id": "match-j", "home_team": jczq_names[0], "away_team": jczq_names[1],
           "competition": "亚冠", "kickoff_bj": "2026-12-31T00:00:00+08:00"}
    rows, table = _build(tmp_path, monkeypatch, names={2: zucai_names}, board={"周三003": (leg, INTL)})
    assert rows[2]["src"] == ["zucai"] and rows[2]["same_match_as"] == "match-j"
    assert "price_read_time" not in rows[2] and "load" not in rows[2]
    none = tmp_path / "no-scores.json"
    views, index = mp.load(table, none), mp.load_index(table, none)
    assert [v.key for v in views if v.day == "2026-12-31"] == ["match-j"]
    assert [r["key"] for r in mp.f27_rows(views)] == ["match-j", "match-3"]
    assert "match-2" not in fi.results_of(index) and "match-j" in fi.results_of(index)
    assert "same_match_as" not in rows[3]


def test_load_cell_starts_the_same_day_and_reaches_the_view(tmp_path, monkeypatch):
    rows, table = _build(tmp_path, monkeypatch)
    assert "load" not in rows[1] and "load" not in rows[5]        # 起点前的场、竞彩也有的场
    got = rows[2]["load"]
    assert (got["home"]["rest_days"], got["away"]["matches_14d"], got["rest_diff"]) == (3, 2, -4)
    assert got["src"] == "zucai/27001-team-load" and "missing" not in got
    views = {v.key: v for v in mp.load(table, tmp_path / "no-scores.json")}
    assert views["match-2"].load_fav["matches_14d"] == 4 and views["match-2"].load_dog["rest_days"] == 7
    assert "match-1" not in views


def test_missing_load_is_recorded_with_a_reason_and_read_as_missing(tmp_path, monkeypatch):
    rows, table = _build(tmp_path, monkeypatch)
    assert rows[3]["load"]["home"] is None and rows[3]["load"]["missing"] == "损耗台账没有这一场"
    view = next(v for v in mp.load(table, tmp_path / "no-scores.json") if v.key == "match-3")
    assert view.load_fav is None and view.load_dog is None


def test_load_captured_after_kickoff_or_one_sided():
    kick = "2027-01-02T03:30+08:00"
    r = {"captured_at": "2027-01-02T03:31:00+08:00", "home_load": {"rest_days": 3}, "away_load": {"rest_days": 5}}
    late = dsb.zucai_load_cell(r, issue="27001", kickoff=kick)
    assert late["home"] is None and late["missing"] == "损耗台账采集时刻不能证明早于开球"
    half = dsb.zucai_load_cell({**r, "captured_at": "2027-01-01T18:45:00+08:00", "away_load": None}, issue="27001", kickoff=kick)
    assert half["home"] == {"rest_days": 3} and half["missing"] == "损耗台账没有客队"
