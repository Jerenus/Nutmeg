# ruff: noqa: E501  （测试数据一行一场）
"""竞彩终审：挑场、打包、额度闸、起会话、记缺（Jun 2026-12-30「只开终审一个」「到 85% 才停」）。"""
import json
from datetime import datetime, timedelta

import pytest

from nutmeg.decision import jczq_final as jf
from nutmeg.decision import jczq_final_pack as pk
from nutmeg.decision import jczq_final_runner as rn
from nutmeg.decision.bj_time import aware
from nutmeg.decision.claude_models import CallResult
from tests.decision.jczq_final_data import DAY, read

OPEN = {"Current week (all models)": 99, "Current week (Fable)": 84}
NOON = f"{DAY}T11:15:00+08:00"
FORM = {"home": None, "away": None, "missing": ["近况数（测试）"], "marks": {}}


def _board(tmp_path, legs: dict[str, dict], *, issue=()):
    """legs: {场次: {ko, home, away, researched, priced}}；issue: 足彩期次里的场。"""
    data = tmp_path / "data"
    folder = pk.day_dir(data, DAY)
    folder.mkdir(parents=True)
    board, odds, loads = {}, {}, {}
    for code, x in legs.items():
        board[code] = {"match_id": x.get("mid", f"match-{code}"), "home_team": x.get("home", f"主{code}"), "away_team": x.get("away", f"客{code}"),
                       "competition": "测试联赛", "kickoff_bj": f"{DAY}T{x.get('ko', '20:00')}:00+08:00"}
        if x.get("priced", True):
            odds[code] = {"match_winner": {"independent": x.get("intl", True), "bookmaker_count": 15, "opening_odds": {"home": 2.0, "draw": 3.5, "away": 4.0},
                                           "fair_probability": {"home": 0.50, "draw": 0.28, "away": 0.22}}}
        if x.get("researched", "10:30"):
            (folder / f"research-{code}.json").write_text(json.dumps(
                {"captured_at": f"{DAY}T{x.get('researched', '10:30')}:00+08:00", "model": "m", "summary": "s", "stance": {"face": "3"},
                 "coverage": {"x": 1}, **x.get("extra", {})}, ensure_ascii=False), encoding="utf-8")
        loads[code] = {"captured_at": f"{DAY}T10:31:00+08:00", "rest_diff": 1, "flags": []}
    for name, doc in (("jczq-legs-base.json", {"day": DAY, "legs": board}), ("bold_odds.json", odds), ("team-load.json", {"rows": loads})):
        (folder / name).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    (data / "zucai").mkdir()
    (data / "zucai" / "27001-issue.json").write_text(json.dumps(
        {"matches": [{"match_no": i + 1, "home_team": h, "away_team": a, "kickoff_bj": k} for i, (h, a, k) in enumerate(issue)]}, ensure_ascii=False), encoding="utf-8")
    return data


def _call(reads=None, *, failure=None, model="claude-fable-5-2", seen=None):
    def call(system, stdin, **kw):
        pack = json.loads(stdin)
        if seen is not None:
            seen.append({"system": system, "pack": pack, **kw})
        rows = [{"code": m["code"], **read()} for m in pack["matches"]] if reads is None else reads
        text = "" if failure else json.dumps({"matches": rows}, ensure_ascii=False)
        return CallResult(1 if failure else 0, text, {"model": model, "cost_usd": 1.5, "duration_s": 60.0}, failure, "")
    return call


def _run(data, *, at=NOON, call=None, usage=lambda: OPEN, took=timedelta(minutes=10), **kw):
    """跑一次；会话假装用了 `took`。"""
    ticks = iter([aware(at), aware(at)])
    return rn.run(DAY, data_dir=data, samples=data / "none.jsonl", form=lambda leg, fav: dict(FORM), profile=None, call=call or _call(),
                  read_usage=usage, clock=lambda: next(ticks, aware(at) + took), **kw)


def _why(row):
    return {c: m.get("reason", m["status"]) for c, m in row["matches"].items()}


# ---------------- 哪些场 ----------------

def test_picks_by_kickoff_and_leaves_everything_else_with_a_reason(tmp_path):
    data = _board(tmp_path, {
        "周二009": {"ko": "13:00"}, "周二002": {"ko": "20:00"}, "周二001": {"ko": "20:00"}, "周二003": {"ko": "12:29"}, "周二004": {"researched": None},
        "周二005": {"researched": "11:16"}, "周二006": {"priced": False}, "周二007": {"intl": False}, "周二008": {"ko": "11:00"},
        "周二010": {"home": "神户胜利船", "away": "町田泽维亚"}},
        issue=[("神户胜利船", "町田泽维亚", f"{DAY} 20:00")])
    got = pk.select(DAY, data_dir=data, now=aware(NOON), samples=data / "none.jsonl")
    assert got["take"] == ["周二009", "周二001", "周二002"]
    assert got["missing"] == {"周二003": "写晚了", "周二004": "没研究", "周二005": "没研究", "周二006": "没价", "周二007": "没价"}
    assert got["skipped"] == {"周二008": "已开球", "周二010": "足彩同场"}


def test_sample_table_link_also_drops_the_zucai_twin(tmp_path):
    data = _board(tmp_path, {"周二001": {}, "周二002": {}})
    table = tmp_path / "samples.jsonl"
    table.write_text(json.dumps({"key": "a", "match_id": "match-周二002", "src": ["jczq", "zucai"], "zucai": {"issue": "27001", "no": 4}}) + "\n", "utf-8")
    assert pk.select(DAY, data_dir=data, now=aware(NOON), samples=table)["take"] == ["周二001"]


def test_cap_is_fourteen_by_kickoff_and_the_rest_waits_for_the_next_run(tmp_path):
    data = _board(tmp_path, {f"周二{i:03d}": {"ko": f"{21 if i % 2 else 22}:00"} for i in range(1, 18)})
    row = _run(data)
    wrote = [c for c, m in row["matches"].items() if m["status"] == "写成"]
    assert len(wrote) == pk.CAP == 14 and _why(row)["周二012"] == _why(row)["周二014"] == _why(row)["周二016"] == "超上限"
    late = _run(data, at=f"{DAY}T17:45:00+08:00")
    assert _why(late) == {"周二012": "写成", "周二014": "写成", "周二016": "写成"}


def test_a_match_written_on_a_neighbouring_day_is_not_written_again(tmp_path):
    data = _board(tmp_path, {"周二001": {"mid": "same"}})
    other = pk.day_dir(data, "2027-01-04")
    other.mkdir(parents=True)
    (other / "jfinal-周一009.json").write_text('{"match_id": "same"}', "utf-8")
    assert pk.select(DAY, data_dir=data, now=aware(NOON), samples=data / "x")["skipped"] == {"周二001": "已写过"}


def test_no_issue_file_refuses_instead_of_treating_every_match_as_jczq_only(tmp_path):
    data = _board(tmp_path, {"周二001": {}})
    (data / "zucai" / "27001-issue.json").unlink()
    with pytest.raises(ValueError, match="剔不了足彩同场"):
        _run(data)


# ---------------- 包里有什么 ----------------

def test_pack_is_whitelisted_and_never_carries_model_cards_or_results(tmp_path):
    data = _board(tmp_path, {"周二001": {"extra": {"situations": {"x": 1}, "evidence_sources": {"urls": ["u"]}}}})
    folder = pk.day_dir(data, DAY)
    for name in ("situ-周二001.json", "s1-周二001.json", "fi-周二001.json", "closing_odds.json"):
        (folder / name).write_text('{"secret": "不该出现"}', "utf-8")
    seen = []
    _run(data, call=_call(seen=seen))
    m = seen[0]["pack"]["matches"][0]
    assert set(m) == set(pk.MATCH_KEYS) and set(m["research"]) == {"captured_at", "model", "summary", "stance"}
    assert "不该出现" not in json.dumps(seen[0]["pack"], ensure_ascii=False) and m["price"]["fav"] == "主"
    assert jf.ruler_text() in seen[0]["system"] and seen[0]["model"] == rn.MODEL


@pytest.mark.parametrize("extra", [{"stance": {"result": "3"}}, {"stance": {"situ": {}}}, {"rubric": {"closing_fair": 1}}, {"schedule": {"ft": [1, 0]}},
                                   {"summary": "见 situ-周二001.json"}, {"summary": "见 fi-周二001.json"}])
def test_a_leak_inside_an_allowed_block_stops_the_whole_session(tmp_path, extra):
    data = _board(tmp_path, {"周二001": {"extra": extra}, "周二002": {}})
    seen = []
    row = _run(data, call=_call(seen=seen))
    assert seen == [] and _why(row) == {"周二001": "会话失败", "周二002": "会话失败"} and "不许给" in row["matches"]["周二001"]["detail"]


def test_form_rows_after_packing_stop_the_session(tmp_path):
    data = _board(tmp_path, {"周二001": {}})
    pack, _ = pk.build(DAY, ["周二001"], data_dir=data, now=aware(NOON), form=lambda leg, fav: dict(FORM))
    pack["matches"][0]["form"] = {"home": {"last": "2027-01-06"}}
    with pytest.raises(pk.PackError, match="打包以后"):
        pk.check(pack)


# ---------------- 额度闸 ----------------

@pytest.mark.parametrize("pct,starts", [(84, True), (85, False), (97, False)])
def test_gate_only_reads_the_fable_weekly_line(pct, starts):
    assert rn.gate({"Current session": 100, "Current week (all models)": 100, "Current week (Fable)": pct})[0] is starts


def _boom():
    raise TimeoutError("x")


@pytest.mark.parametrize("usage", [lambda: {"Current week (Fable)": 85}, lambda: {}, lambda: {"Current week (all models)": 1}, _boom])
def test_full_or_unreadable_quota_starts_nothing_and_is_never_made_up(tmp_path, usage):
    data, seen = _board(tmp_path, {"周二001": {}, "周二004": {"researched": None}}), []
    row = _run(data, usage=usage, call=_call(seen=seen))
    assert seen == [] and _why(row) == {"周二001": "额度闸", "周二004": "没研究"} and row["gate"]["open"] is False
    assert not list(pk.day_dir(data, DAY).glob("jfinal-周*.json"))
    again = _run(data, at=f"{DAY}T17:45:00+08:00", call=_call(seen=seen))
    assert seen == [] and "不补" in again["skipped"]["周二001"]


def test_quota_is_not_read_when_there_is_nothing_to_judge(tmp_path):
    row = _run(_board(tmp_path, {"周二001": {"researched": None}}), usage=_boom)
    assert row["gate"] is None and _why(row) == {"周二001": "没研究"}


# ---------------- 会话与记缺 ----------------

def test_limit_switches_model_once_and_the_file_names_the_real_one(tmp_path):
    data, asked = _board(tmp_path, {"周二001": {}}), []

    def call(system, stdin, *, model, **kw):
        asked.append(model)
        return (_call(failure="limit") if model == rn.MODEL else _call(model="claude-opus-5-6"))(system, stdin, model=model, **kw)
    row = _run(data, call=call)
    doc = json.loads(jf.final_path(pk.day_dir(data, DAY), "周二001").read_text("utf-8"))
    assert asked == [rn.MODEL, rn.FALLBACK] and doc["model"] == "claude-opus-5-6" == row["sessions"][-1]["model"]


def test_the_model_written_is_the_one_reported_not_the_one_asked(tmp_path):
    data = _board(tmp_path, {"周二001": {}})
    _run(data, call=_call(model="claude-opus-5-5"))
    doc = json.loads(jf.final_path(pk.day_dir(data, DAY), "周二001").read_text("utf-8"))
    assert doc["model"] == "claude-opus-5-5" and doc["run"]["asked"] == rn.MODEL


def test_a_bad_row_loses_only_itself_and_is_not_rewritten_later(tmp_path):
    data = _board(tmp_path, {"周二001": {}, "周二002": {}, "周二003": {}, "周二004": {}})
    rows = [{"code": "周二001", **read()}, {"code": "周二002", **read(win_path="不明")}, {"code": "周二003", **read()}, {"code": "周二003", **read()}]
    row = _run(data, call=_call(rows))
    assert _why(row) == {"周二001": "写成", "周二002": "字段缺", "周二003": "字段缺", "周二004": "字段缺"}
    seen = []
    again = _run(data, at=f"{DAY}T17:45:00+08:00", call=_call(seen=seen))
    assert seen == [] and again["matches"] == {} and set(again["skipped"]) == {"周二001", "周二002", "周二003", "周二004"}


@pytest.mark.parametrize("failure", ["timeout", "auth", "schema", "error", "max_turns"])
def test_a_session_with_no_output_is_recorded_and_may_run_again_the_same_day(tmp_path, failure):
    data = _board(tmp_path, {"周二001": {}})
    assert _why(_run(data, call=_call(failure=failure))) == {"周二001": "会话失败"}
    assert _why(_run(data, at=f"{DAY}T17:45:00+08:00")) == {"周二001": "写成"}


def test_a_session_that_ends_too_late_writes_only_what_is_still_in_time(tmp_path):
    data = _board(tmp_path, {"周二001": {"ko": "12:30"}, "周二002": {"ko": "20:00"}})
    row = _run(data, took=timedelta(minutes=71))
    assert _why(row) == {"周二001": "写晚了", "周二002": "写成"}


def test_every_run_leaves_a_line_and_a_second_run_at_once_does_nothing(tmp_path):
    import fcntl

    data = _board(tmp_path, {"周二001": {}})
    folder = pk.day_dir(data, DAY)
    with open(folder / ".jfinal.lock", "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        assert _run(data)["busy"] is True and pk.log_rows(folder) == []
    row = _run(data)
    assert pk.log_rows(folder)[-1]["run_id"] == row["run_id"] and (folder / "jfinal-runs" / row["run_id"] / "pack.json").exists()
    assert "写成 1 场" in rn.lines(row)[0]


def test_no_board_is_a_quiet_day(tmp_path):
    assert _run(tmp_path)["empty"] is True


def test_as_of_is_refused_on_the_production_root(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.agent import outbound
    from nutmeg.interfaces.cli import app

    monkeypatch.setattr(outbound, "is_production", lambda d: True)
    out = CliRunner().invoke(app, ["research", "jczq-final", "--day", DAY, "--as-of", NOON, "--data-dir", str(tmp_path)])
    assert out.exit_code == 2


def test_dry_run_lists_and_writes_nothing(tmp_path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    data = _board(tmp_path, {"周二001": {}, "周二004": {"researched": None}})
    before = sorted(p for p in data.rglob("*"))
    out = CliRunner().invoke(app, ["research", "jczq-final", "--day", DAY, "--as-of", NOON, "--dry-run", "--data-dir", str(data), "--samples-table", str(data / "x")])
    assert out.exit_code == 0 and "会做 1 场：周二001" in out.output and "周二004 缺：没研究" in out.output
    assert sorted(p for p in data.rglob("*")) == before


def test_times_used_for_the_window_are_the_planned_ones():
    assert aware(NOON) + pk.LEAD == datetime.fromisoformat(f"{DAY}T12:30:00+08:00")
