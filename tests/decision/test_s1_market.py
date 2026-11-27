"""系统一打分时的市场行要和训练样本同源：总进球价从体彩板面取，报价必须早于开球。"""
from __future__ import annotations

import json

from nutmeg.decision import s1_market as sm


def _board(tmp_path, day="2026-11-22", code="周日003", *, update="16:36:13", kick="19:15:00",
           odds=("52.00", "14.00", "7.80", "4.90", "4.52", "4.60", "5.70", "4.60")):
    folder = tmp_path / "jczq" / "daily" / day
    folder.mkdir(parents=True, exist_ok=True)
    ttg = {f"s{i}": v for i, v in enumerate(odds)}
    ttg.update(updateDate=day, updateTime=update)
    match = {"matchNumStr": code, "businessDate": day, "matchDate": day, "matchTime": kick,
             "ttg": ttg}
    (folder / "sporttery_markets.json").write_text(
        json.dumps({"matchInfoList": [{"subMatchList": [match]}]}), encoding="utf-8")
    path = folder / f"research-{code}.json"
    path.write_text("{}", encoding="utf-8")
    return path


def test_over25_for_a_jczq_research_comes_from_that_days_board(tmp_path):
    path = _board(tmp_path)
    inv = [1 / float(v) for v in ("52.00", "14.00", "7.80", "4.90", "4.52", "4.60", "5.70", "4.60")]
    assert sm.card_over25(path) == sum(inv[3:]) / sum(inv)


def test_no_price_when_the_quote_is_not_before_kick_off_or_the_match_is_missing(tmp_path):
    assert sm.card_over25(_board(tmp_path, update="19:20:00")) is None
    other = _board(tmp_path, day="2026-11-23", code="周一001")
    (other.parent / "research-周一009.json").write_text("{}", encoding="utf-8")
    assert sm.card_over25(other.parent / "research-周一009.json") is None


def test_a_zucai_only_research_has_no_lottery_total_goals_price(tmp_path):
    folder = tmp_path / "zucai"
    folder.mkdir()
    path = folder / "26168-research-m10.json"
    path.write_text("{}", encoding="utf-8")
    assert sm.card_over25(path) is None


def test_samples_and_scoring_share_one_lookup():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "s1_samples", Path(__file__).parents[2] / "experiments" / "s1_samples.py")
    s1 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(s1)
    assert s1.lottery_ttg is sm.lottery_ttg


PRIOR = {"home": 0.70, "draw": 0.18, "away": 0.12}


def _read(folder, name, code, *, made="2026-11-22T12:30:00+08:00", prior=PRIOR):
    (folder / name).write_text(json.dumps([{"code": code, "prior": prior, "made_at": made}]),
                               encoding="utf-8")


def test_the_systems_own_pre_match_price_for_a_jczq_research(tmp_path):
    path = _board(tmp_path)                                   # 周日003，19:15 开球
    _read(path.parent, "reads.json", "周日003")
    assert sm.read_prior(path) == {"3": 0.70, "1": 0.18, "0": 0.12}


def test_no_system_price_when_the_read_is_not_before_kick_off_or_incomplete(tmp_path):
    path = _board(tmp_path)
    _read(path.parent, "reads.json", "周日003", made="2026-11-22T19:20:00+08:00")
    assert sm.read_prior(path) is None                        # Read 落笔不早于开球
    _read(path.parent, "reads.json", "周日009")
    assert sm.read_prior(path) is None                        # 没有这一场
    _read(path.parent, "reads.json", "周日003", prior={"home": 0.7, "draw": None, "away": 0.3})
    assert sm.read_prior(path) is None                        # 三面不全
    (path.parent / "reads.json").unlink()
    assert sm.read_prior(path) is None                        # 没有 Read 文件


def test_the_systems_own_pre_match_price_for_a_zucai_only_research(tmp_path):
    folder = tmp_path / "zucai"
    folder.mkdir()
    path = folder / "26171-research-m5.json"
    path.write_text("{}", encoding="utf-8")
    (folder / "26171-issue.json").write_text(json.dumps({"matches": [
        {"match_no": 5, "kickoff_bj": "2026-11-27 01:45"}]}), encoding="utf-8")
    _read(folder, "26171-reads.json", "5", made="2026-11-26T18:45:06+08:00")
    assert sm.read_prior(path) == {"3": 0.70, "1": 0.18, "0": 0.12}
    _read(folder, "26171-reads.json", "5", made="2026-11-27T02:00:00+08:00")
    assert sm.read_prior(path) is None
