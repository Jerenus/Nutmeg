"""竞彩总进球腿的水位与历史回报提醒（2026-11-20，Jun：「只做 1、2」的第 2 项）。

预筛（`experiments/prescreen/2026-11-20-goals-jczq-ttg-pricing.py`）：八档合计抽水约 23%，
6 球与 7+ 球两档长期回报约 0.56 / 0.50，串关回报≈各场回报相乘。这里只提醒、不否决，数字
全部从 `jczq/jc-history.json` 现算——不把预筛读数写死在代码里。
"""
import json
import os
from pathlib import Path

from nutmeg.decision import ttg_pricing
from nutmeg.decision.precheck import build_slip, precheck

DAY = "2026-11-19"


def _history(data: Path, rows: dict[str, dict[str, tuple[str, float]]]) -> Path:
    """{日: {场次码: (开出档, 该档赔率)}} → jc-history.json（每场只存开出那一档）。"""
    doc = {day: {code: {"home": "甲", "away": "乙", "ft_home": 0, "ft_away": 0,
                        "sp": {"had": {"outcome": "平", "odds": 3.1},
                               "ttg": {"outcome": outcome, "odds": odds}}}
                 for code, (outcome, odds) in codes.items()}
           for day, codes in rows.items()}
    path = data / "jczq" / "jc-history.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


# 10 场：2 球开 4 次（3.5）、3 球 3 次（3.6）、6 球 1 次（14）、7+ 1 次（20）、0 球 1 次（10）
_ROWS = {
    "2026-01-01": {"周四001": ("2", 3.5), "周四002": ("2", 3.5), "周四003": ("3", 3.6),
                   "周四004": ("6", 14.0), "周四005": ("0", 10.0)},
    "2026-03-09": {"周一001": ("2", 3.5), "周一002": ("2", 3.5), "周一003": ("3", 3.6),
                   "周一004": ("3", 3.6), "周一005": ("7+", 20.0)},
}


def _board(data: Path, *, with_had: bool = True) -> None:
    """当日板面：两场，八档总进球赔率 + 胜平负。"""
    def sub(num: int, code: str) -> dict:
        row = {"matchNumStr": code, "matchNum": num, "businessDate": DAY, "matchDate": DAY,
               "matchTime": "23:00:00", "matchStatus": "Selling",
               "homeTeamAbbName": f"主{num}", "awayTeamAbbName": f"客{num}",
               "leagueAbbName": "测", "poolList": [],
               "ttg": {"s0": "10.00", "s0f": "0", "s1": "4.50", "s2": "3.40", "s3": "3.60",
                       "s4": "5.50", "s5": "10.00", "s6": "17.00", "s7": "25.00",
                       "goalLine": ""}}
        if with_had:
            row["had"] = {"h": "2.00", "d": "3.30", "a": "3.20"}
        return row
    doc = {"matchInfoList": [{"businessDate": DAY,
                              "subMatchList": [sub(1, "周四001"), sub(2, "周四002")]}]}
    path = data / "jczq" / "daily" / DAY / "sporttery_markets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _slip(legs: list[dict], combo: str):
    return build_slip(slip_id="preview", channel="jczq", placed_at=DAY, legs=legs, combo=combo)


def _ttg(code: str, selections: list[str], odds: list[float]) -> dict:
    return {"key": code, "name": "主-客", "market": "ttg", "selections": selections, "odds": odds}


def test_bin_returns_is_winning_odds_over_all_matches(tmp_path: Path):
    _history(tmp_path, _ROWS)
    out = ttg_pricing.bin_returns(tmp_path)
    assert (out["n"], out["first"], out["last"]) == (10, "2026-01-01", "2026-03-09")
    assert out["returns"] == {"0": 1.0, "1": 0.0, "2": 1.4, "3": 1.08, "4": 0.0, "5": 0.0,
                              "6": 1.4, "7": 2.0}        # 「7+」规约成第 7 档


def test_returns_are_not_rounded_twice(tmp_path: Path):
    """生产数据上 3 球档是 0.82502：先存成 0.825 再按两位显示会变成 0.82。"""
    rows = {"2026-01-01": {f"周四{i:03d}": ("2", 2.0) for i in range(1, 100)}}
    rows["2026-01-01"]["周四100"] = ("3", 82.502)
    _history(tmp_path, rows)
    assert ttg_pricing.bin_returns(tmp_path)["returns"]["3"] == 0.82502
    (line,) = ttg_pricing.reminder_lines(_slip([_ttg("周四001", ["3"], [3.6])], "1"), tmp_path)
    assert "3 球 0.83" in line


def test_bin_returns_missing_or_empty_history_is_none(tmp_path: Path):
    assert ttg_pricing.bin_returns(tmp_path) is None
    _history(tmp_path, {"2026-01-01": {"周四001": ("", 0.0)}})   # 没有总进球开奖赔率
    assert ttg_pricing.bin_returns(tmp_path) is None


def test_bin_returns_is_cached_until_the_file_changes(tmp_path: Path, monkeypatch):
    path = _history(tmp_path, _ROWS)
    calls = []
    real = ttg_pricing.read_json
    monkeypatch.setattr(ttg_pricing, "read_json", lambda *a, **k: calls.append(1) or real(*a, **k))
    first = ttg_pricing.bin_returns(tmp_path)
    assert ttg_pricing.bin_returns(tmp_path) == first and len(calls) == 1
    _history(tmp_path, {**_ROWS, "2026-03-10": {"周二001": ("1", 5.0)}})
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    assert ttg_pricing.bin_returns(tmp_path)["n"] == 11 and len(calls) == 2


def test_overround_needs_every_bin():
    odds = {str(k): 8.0 for k in range(8)}
    assert ttg_pricing.overround(odds, 8) == 0.0
    assert ttg_pricing.overround({"3": 2.0, "1": 3.3, "0": 3.2}, 3) == round(
        1 / 2.0 + 1 / 3.3 + 1 / 3.2 - 1, 4)
    assert ttg_pricing.overround({k: v for k, v in odds.items() if k != "7"}, 8) is None
    assert ttg_pricing.overround(None, 8) is None


def test_one_ttg_leg_states_bins_history_and_both_overrounds(tmp_path: Path):
    _history(tmp_path, _ROWS)
    _board(tmp_path)
    lines = ttg_pricing.reminder_lines(_slip([_ttg("周四001", ["2球", "3球"], [3.4, 3.6])], "1"),
                                       tmp_path)
    assert len(lines) == 1
    (line,) = lines
    assert "周四001" in line and "选 2 球、3 球" in line
    assert "2 球 1.40、3 球 1.08" in line
    assert "10 场" in line and "2026-01-01→2026-03-09" in line
    ttg_take = sum(1 / x for x in (10, 4.5, 3.4, 3.6, 5.5, 10, 17, 25)) - 1
    had_take = 1 / 2.0 + 1 / 3.3 + 1 / 3.2 - 1
    assert f"八档合计抽水 {ttg_take * 100:.1f}%" in line
    assert f"胜平负 {had_take * 100:.1f}%" in line
    assert line.endswith("出处 experiments/prescreen/2026-11-20-goals-jczq-ttg-pricing.py）")
    for word in ("建议", "不要", "别买"):
        assert word not in line


def test_high_bins_get_their_own_line(tmp_path: Path):
    _history(tmp_path, _ROWS)
    lines = ttg_pricing.reminder_lines(_slip([_ttg("周四001", ["6", "7+"], [17.0, 25.0])], "1"),
                                       tmp_path)
    assert len(lines) == 2
    assert "6 球 1.40、7+ 球 2.00" in lines[0]
    assert "周四001" in lines[1] and "6 球 1.40" in lines[1] and "7+ 球 2.00" in lines[1]
    assert "其余六档 0.00–1.40" in lines[1]
    # 只选了 6 球：也点这两档
    lines = ttg_pricing.reminder_lines(_slip([_ttg("周四001", ["6球"], [17.0])], "1"), tmp_path)
    assert len(lines) == 2 and "7+ 球 2.00" in lines[1]


def test_parlay_line_multiplies_the_leg_returns(tmp_path: Path):
    _history(tmp_path, _ROWS)
    legs = [_ttg("周四001", ["2", "3"], [3.4, 3.6]), _ttg("周四002", ["2"], [3.4]),
            {"key": "周四003", "market": "had", "selections": ["home"], "odds": [2.0]}]
    lines = ttg_pricing.reminder_lines(_slip(legs, "3"), tmp_path)
    assert len(lines) == 3                      # 两条腿各一行 + 串关一行；胜平负腿不出行
    last = lines[-1]
    # 复选的腿＝所选各档回报的平均（每档各一注）：(1.40 + 1.08) / 2 = 1.24
    assert "2 条总进球腿串关" in last and "1.24 × 1.40 ≈ 1.74" in last
    assert "各场回报相乘" in last
    # 单关（combo 1）不出串关行
    assert len(ttg_pricing.reminder_lines(_slip(legs, "1"), tmp_path)) == 2
    # 只有一条总进球腿的串关也不出
    assert len(ttg_pricing.reminder_lines(_slip([legs[0], legs[2]], "2"), tmp_path)) == 1


def test_unreadable_history_says_so_and_gives_no_number(tmp_path: Path):
    _board(tmp_path)
    legs = [_ttg("周四001", ["2"], [3.4]), _ttg("周四002", ["3"], [3.6])]
    lines = ttg_pricing.reminder_lines(_slip(legs, "2"), tmp_path)
    assert len(lines) == 2                      # 没有历史回报就没有可相乘的数：不出串关行
    assert all("历史回报读不出" in x and "八档合计抽水" in x for x in lines)
    assert not any("≈" in x for x in lines)


def test_missing_board_drops_only_the_overround_half(tmp_path: Path):
    _history(tmp_path, _ROWS)
    (line,) = ttg_pricing.reminder_lines(_slip([_ttg("周四001", ["2"], [3.4])], "1"), tmp_path)
    assert "2 球 1.40" in line and "抽水" not in line
    _board(tmp_path, with_had=False)            # 这场没开胜平负：只写总进球那半句
    (line,) = ttg_pricing.reminder_lines(_slip([_ttg("周四001", ["2"], [3.4])], "1"), tmp_path)
    assert "八档合计抽水" in line and "胜平负" not in line


def test_selection_outside_the_eight_bins_gets_no_number(tmp_path: Path):
    _history(tmp_path, _ROWS)
    (line,) = ttg_pricing.reminder_lines(_slip([_ttg("周四001", ["九球"], [50.0])], "1"),
                                         tmp_path)
    assert "九球" in line and "认不出" in line


def test_precheck_adds_ttg_reminders_without_vetoing(tmp_path: Path):
    _history(tmp_path, _ROWS)
    _board(tmp_path)
    legs = [_ttg("周四001", ["2", "3"], [3.4, 3.6]), _ttg("周四002", ["6"], [17.0])]
    out = precheck(_slip(legs, "2"), tmp_path, log=False)
    assert len(out["reminders"]) == 4           # 两条腿 + 高档一行 + 串关一行
    assert out["vetoed"] is False               # 提醒不否决
    # V1 仍是原来的结论：腿没给 fair → 未检，不因提醒而变
    assert [v["level"] for v in out["verdicts"] if v["code"] == "V1"] == ["info"]


def test_precheck_without_ttg_legs_adds_nothing(tmp_path: Path):
    _history(tmp_path, _ROWS)
    _board(tmp_path)
    legs = [{"key": "周四001", "market": "had", "selections": ["home"], "odds": [2.0]},
            {"key": "周四002", "market": "had", "selections": ["draw"], "odds": [3.3]}]
    assert precheck(_slip(legs, "2"), tmp_path, log=False)["reminders"] == []
