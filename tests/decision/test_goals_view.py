"""进球分布（市场隐含，只展示；2026-11-20 Jun 同意的「总进球线」第 1 项）。

预筛（experiments/prescreen/2026-11-20-goals-*）三路都没过门槛：这张表不是判断，只是把市场
已有的价格换成「每队四格 / 总进球八档」来读。两条纪律进测试：四格组合从联合比分矩阵折，
不许两队边际相乘；读不到市场 fair / λ 的场整行「—」，不伪造。
"""
import json
from pathlib import Path

import pytest

from nutmeg.decision import dcfit, goals_view

DAY = "2026-11-19"
TTG = {"s0": "22.00", "s1": "7.70", "s2": "3.85", "s3": "3.30", "s4": "4.20", "s5": "6.90",
       "s6": "13.00", "s7": "21.00", "s0f": "0", "goalLine": ""}


def _write(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_goal_cells_fold_the_score_matrix_and_keep_the_two_teams_dependent():
    m = dcfit.matrix(1.6, 1.1, -0.1)
    cells = dcfit.goal_cells(m)

    assert set(cells) == {(i, j) for i in range(4) for j in range(4)}
    assert sum(cells.values()) == pytest.approx(1.0)
    assert cells[(1, 1)] == pytest.approx(m[(1, 1)])
    assert cells[(3, 0)] == pytest.approx(sum(p for (i, j), p in m.items() if i >= 3 and j == 0))
    home1 = sum(p for (i, _), p in cells.items() if i == 1)
    away1 = sum(p for (_, j), p in cells.items() if j == 1)
    assert cells[(1, 1)] > home1 * away1 * 1.03      # 1:1 比两队各自相乘的高：不能拿边际相乘


def test_distribution_gives_four_cells_per_team_top_joint_combos_and_eight_totals():
    d = goals_view.distribution(1.6, 1.1, -0.1)

    assert len(d["home"]) == 4 and sum(d["home"]) == pytest.approx(1.0)
    assert len(d["away"]) == 4 and sum(d["away"]) == pytest.approx(1.0)
    assert len(d["totals"]) == 8 and sum(d["totals"]) == pytest.approx(1.0)
    cells = dcfit.goal_cells(dcfit.matrix(1.6, 1.1, -0.1))
    best = max(cells, key=cells.get)
    assert d["combos"][0] == {"home": goals_view.CELLS[best[0]], "away": goals_view.CELLS[best[1]],
                              "p": pytest.approx(cells[best])}
    ps = [c["p"] for c in d["combos"]]
    assert len(ps) == 3 and ps == sorted(ps, reverse=True)


def test_ttg_fair_reads_the_three_key_spellings_and_refuses_a_partial_pool():
    fair = goals_view.ttg_fair(TTG)
    assert list(fair) == [f"total_{k}" for k in range(8)]
    assert sum(fair.values()) == pytest.approx(1.0)
    assert fair["total_3"] == pytest.approx((1 / 3.30) / sum(1 / float(TTG[f"s{k}"])
                                                           for k in range(8)))
    assert goals_view.ttg_fair({str(k): float(TTG[f"s{k}"]) for k in range(8)}) == fair
    assert goals_view.ttg_fair({k: v for k, v in TTG.items() if k != "s7"}) is None
    assert goals_view.ttg_fair({**TTG, "s2": ""}) is None and goals_view.ttg_fair(None) is None
    assert goals_view.ttg_overround(TTG) == pytest.approx(
        sum(1 / float(TTG[f"s{k}"]) for k in range(8)) - 1)


def _prep(tmp_path: Path, slot: str, records: dict) -> None:
    _write(tmp_path / "zucai" / f"26999-prep-{slot}.json",
           {"issue": "26999", "slot": slot, "run_date": DAY, "captured_at": f"{DAY}T14:00:00",
            "n_matches": len(records), "records": records})


def test_issue_view_rebuilds_the_matrix_from_the_latest_prep_and_never_invents_a_row(tmp_path):
    _prep(tmp_path, "morning", {"1": {"name": "旧-旧", "lambda": [1.0, 1.0, -0.06],
                                      "ttg_anchor": False}})
    _prep(tmp_path, "afternoon", {
        "1": {"name": "拜仁-科隆", "lambda": [2.2, 0.8, -0.1], "ttg_anchor": True,
              "fair_had": {"home": 0.7, "draw": 0.18, "away": 0.12}},
        "2": {"name": "丢锚-场", "fair_had": None, "ttg_anchor": False},
        "10": {"name": "罗达-坎布尔", "lambda": [1.4, 1.2, -0.06], "ttg_anchor": False}})

    view = goals_view.issue_view(tmp_path, "26999")

    assert view["scope"] == "issue" and view["id"] == "26999" and view["source"].endswith(
        "26999-prep-afternoon.json")
    assert [r["key"] for r in view["rows"]] == ["1", "2", "10"]
    one, two, ten = view["rows"]
    assert one["name"] == "拜仁-科隆" and one["home"] == pytest.approx(
        goals_view.distribution(2.2, 0.8, -0.1)["home"])
    assert one["totals_source"] == "matrix_ttg"
    # 没有体彩盘口作形状约束的场：只凭胜平负定不了总量，整行不给数字
    assert ten["home"] is None and ten["totals"] is None and "无总进球盘口" in ten["why"]
    assert two["home"] is None and two["totals"] is None and "fair" in two["why"]
    assert view["overround"] is None                 # 备料里不存体彩八档原价：不写抽水


def test_issue_view_prefers_the_closing_day_morning_over_an_earlier_days_afternoon(tmp_path):
    """与 store-ids 同一个取档函数：前一天手动跑的 afternoon 不压住当天的 morning（26189）。"""
    for slot, run_date in (("afternoon", "2000-01-01"), ("morning", DAY)):
        _write(tmp_path / "zucai" / f"26999-prep-{slot}.json", {
            "run_date": run_date, "records": {"1": {"name": slot, "lambda": [1.0, 1.0, -0.06]}}})
    view = goals_view.issue_view(tmp_path, "26999")
    assert view["source"].endswith("26999-prep-morning.json")
    assert view["rows"][0]["name"] == "morning"


def test_issue_view_unreadable_prep_says_so(tmp_path):
    path = tmp_path / "zucai" / "26999-prep-morning.json"
    path.parent.mkdir(parents=True)
    path.write_text("{", encoding="utf-8")
    view = goals_view.issue_view(tmp_path, "26999")
    assert view["rows"] == [] and "备料读取失败" in view["errors"][0]


def test_issue_view_without_any_prep_says_so(tmp_path):
    view = goals_view.issue_view(tmp_path, "26999")
    assert view["rows"] == [] and "备料" in view["errors"][0]


def _board(tmp_path: Path, rows: list[dict], fair: dict) -> None:
    day_dir = tmp_path / "jczq" / "daily" / DAY
    _write(day_dir / "sporttery_markets.json",
           {"matchInfoList": [{"businessDate": DAY, "subMatchList": rows}], "allUpList": {}})
    _write(day_dir / "jczq-legs-base.json", {"day": DAY, "legs": {
        code: {"match_id": f"m-{code}", "name": "x", "fair": f} for code, f in fair.items()}})


def _row(code: str, *, ttg=TTG, had=("1.62", "3.76", "3.90")) -> dict:
    row = {"matchStatus": "Selling", "businessDate": DAY, "matchNumStr": code,
           "matchDate": DAY, "matchTime": "22:00:00", "homeTeamAbbName": f"主{code[-1]}",
           "awayTeamAbbName": f"客{code[-1]}", "leagueAbbName": "英超",
           "had": {"h": had[0], "d": had[1], "a": had[2]}, "poolList": []}
    if ttg:
        row["ttg"] = ttg
    return row


def test_day_view_takes_totals_from_the_sporttery_pool_and_cells_from_the_matrix(tmp_path):
    fair = {"home": 0.56, "draw": 0.24, "away": 0.20}
    _board(tmp_path, [_row("周四001"), _row("周四002", ttg=None), _row("周四003")],
           {"周四001": fair, "周四002": fair})

    view = goals_view.day_view(tmp_path, DAY)

    assert view["scope"] == "day" and [r["key"] for r in view["rows"]] == [
        "周四001", "周四002", "周四003"]
    one, two, three = view["rows"]
    assert one["name"] == "主1-客1"
    assert one["totals_source"] == "sporttery"
    assert one["totals"] == pytest.approx(list(goals_view.ttg_fair(TTG).values()))
    assert sum(one["totals_matrix"]) == pytest.approx(1.0) and sum(one["home"]) == pytest.approx(1)
    assert one["overround"] == pytest.approx(goals_view.ttg_overround(TTG))
    assert two["home"] is None and two["totals"] is None and "无总进球盘口" in two["why"]
    assert two["overround"] is None
    assert three["home"] is None and "fair" in three["why"]       # 板上有、legs-base 没有市场 fair
    assert view["overround"] == pytest.approx(goals_view.ttg_overround(TTG))   # 当日中位数
    assert view["errors"] == []


def test_day_view_without_a_snapshot_reports_it(tmp_path):
    view = goals_view.day_view(tmp_path, DAY)
    assert view["rows"] == [] and "快照" in view["errors"][0]


def test_markdown_table_marks_the_source_and_writes_dashes_for_missing_rows(tmp_path):
    fair = {"home": 0.56, "draw": 0.24, "away": 0.20}
    _board(tmp_path, [_row("周四001"), _row("周四002", ttg=None), _row("周四003")],
           {"周四001": fair, "周四002": fair})

    md = goals_view.render_md(goals_view.day_view(tmp_path, DAY))

    assert "市场隐含，只展示" in md and "八档合计抽水约 2" in md
    lines = {line.split("|")[1].strip().split()[0]: line for line in md.splitlines()
             if line.startswith("| 周四")}
    assert "体彩盘口" in lines["周四001"] and "无总进球盘口" in lines["周四002"]
    assert lines["周四002"].count("—") >= 4
    assert lines["周四003"].count("—") >= 4
    assert "不能两队各自相乘" in md
    issue_md = goals_view.render_md({"scope": "issue", "id": "26999", "rows": [], "errors": [],
                                     "overround": None, "source": ""})
    assert "抽水" not in issue_md                                   # 没有盘口就不写这半句


def test_fit_is_cached_by_fair_and_pool(tmp_path, monkeypatch):
    fair = {"home": 0.56, "draw": 0.24, "away": 0.20}
    _board(tmp_path, [_row("周四001")], {"周四001": fair})
    calls = []
    real = dcfit.fit_match
    monkeypatch.setattr(goals_view, "fit_match", lambda *a, **k: calls.append(1) or real(*a, **k))
    goals_view._fit.cache_clear()

    goals_view.day_view(tmp_path, DAY)
    goals_view.day_view(tmp_path, DAY)

    assert len(calls) == 1


def test_goals_command_prints_the_table_or_json_and_wants_exactly_one_scope(tmp_path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    _prep(tmp_path, "morning", {"1": {"name": "拜仁-科隆", "lambda": [2.2, 0.8, -0.1],
                                      "ttg_anchor": True}})
    run = CliRunner().invoke

    md = run(app, ["goals", "--issue", "26999", "--data-dir", str(tmp_path)])
    assert md.exit_code == 0 and "| 1 拜仁-科隆 |" in md.output and "只展示" in md.output
    doc = run(app, ["goals", "--issue", "26999", "--data-dir", str(tmp_path), "--format", "json"])
    row = json.loads(doc.output)["rows"][0]
    assert sum(row["home"]) == pytest.approx(1) and sum(row["totals"]) == pytest.approx(1)
    assert run(app, ["goals", "--data-dir", str(tmp_path)]).exit_code == 2
    assert run(app, ["goals", "--issue", "26999", "--day", DAY,
                     "--data-dir", str(tmp_path)]).exit_code == 2
    assert run(app, ["goals", "--issue", "26000", "--data-dir", str(tmp_path)]).exit_code == 1
    assert run(app, ["goals", "--day", DAY, "--data-dir", str(tmp_path)]).exit_code == 1
