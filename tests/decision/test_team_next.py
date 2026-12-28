"""「下一场」补未来赛程（Jun 2026-12-28）：只喂 next_days、只从取数日往后、分不清就记缺。"""
import json
from datetime import date, timedelta

from typer.testing import CliRunner

from nutmeg.data.espn_match import EspnMatches, parse_ahead
from nutmeg.decision import team_next as tn
from nutmeg.decision.team_load import build_index
from nutmeg.interfaces.cli import app

TODAY = date(2026, 12, 28)
TABLE = {"阿队": "a", "Alpha": "a", "乙队": "b", "Beta": "b", "丙队": "c"}


def _row(day, home, away, hid, aid, hour=12):
    return {"event_id": f"{hid}{aid}{day}", "kickoff": f"{day}T{hour:02d}:00:00+00:00",
            "completed": False, "home": [home], "away": [away], "home_id": hid, "away_id": aid}


class Client:
    def __init__(self, rows, broken=()):
        self.rows, self.broken = rows, broken

    def ahead(self, day):
        if day in self.broken:
            return None
        return [r for r in self.rows if r["kickoff"][:10] == day.isoformat()]


def _root(tmp_path, past=()):
    """中文来源：阿队对乙队 12-20；阿队对丙队 12-28。日板缓存里 12-20 那场认出了两队编号。"""
    z = tmp_path / "zucai"
    z.mkdir(parents=True)
    (z / "26190-issue.json").write_text(json.dumps({"matches": [
        {"home_team": "阿队", "away_team": "乙队", "kickoff_bj": "2026-12-20 20:00"},
        {"home_team": "阿队", "away_team": "丙队", "kickoff_bj": "2026-12-28 20:00"}]}), "utf-8")
    boards = tmp_path / tn.BOARDS
    boards.mkdir(parents=True)
    rows = [_row("2026-12-20", "Alpha", "Beta", "1", "2"), *past]
    (boards / "2026-12-20.json").write_text(json.dumps({"fetched_at": "x", "data": rows}), "utf-8")
    return tmp_path


def _features(root, name, on):
    return build_index(root, TABLE.get).features(name, on)


def test_ahead_fills_next_days_and_nothing_else(tmp_path):
    root = _root(tmp_path)
    before = build_index(root, TABLE.get)
    out = tn.fetch_ahead(root, TODAY, 10, client=Client([
        _row("2026-12-31", "Alpha", "Zeta", "1", "9"),
        _row("2027-01-04", "Alpha", "Beta", "1", "2")]))
    assert out["rows"] == 2 and out["failed"] == []
    after = build_index(root, TABLE.get)
    assert before._days == after._days and before.unsure == after.unsure
    assert before.features("阿队", TODAY)["next_days"] is None
    assert after.features("阿队", TODAY) == {**before.features("阿队", TODAY), "next_days": 3}
    # 日子过了也不算出场：1 月 6 日那场的休息天数、14 天场数仍只看原来的来源
    later = date(2027, 1, 6)
    assert after.features("阿队", later) == before.features("阿队", later)


def test_no_backfill_before_the_capture_day(tmp_path):
    root = _root(tmp_path)
    tn.fetch_ahead(root, TODAY, 10, client=Client([_row("2026-12-30", "Alpha", "Zeta", "1", "9")]))
    assert _features(root, "阿队", TODAY)["next_days"] == 2
    assert _features(root, "阿队", TODAY - timedelta(days=1))["next_days"] is None


def test_a_missing_day_in_between_is_missing_not_no_match(tmp_path):
    root = _root(tmp_path)
    rows = [_row("2027-01-03", "Alpha", "Zeta", "1", "9")]
    tn.fetch_ahead(root, TODAY, 10, client=Client(rows, broken=(date(2026, 12, 30),)))
    assert _features(root, "阿队", TODAY)["next_days"] is None
    tn.fetch_ahead(root, TODAY, 10, client=Client(rows))
    assert _features(root, "阿队", TODAY)["next_days"] == 6


def test_a_namesake_without_a_shared_match_is_not_taken(tmp_path):
    root = _root(tmp_path)
    tn.fetch_ahead(root, TODAY, 10, client=Client([_row("2026-12-31", "Alpha", "Zeta", "77", "9")]))
    assert _features(root, "阿队", TODAY)["next_days"] is None


def test_two_ids_with_similar_votes_are_missing(tmp_path):
    root = _root(tmp_path, past=[_row("2026-12-20", "Alpha", "Beta", "77", "78", hour=8)])
    tn.fetch_ahead(root, TODAY, 10, client=Client([_row("2026-12-31", "Alpha", "Zeta", "1", "9")]))
    assert _features(root, "阿队", TODAY)["next_days"] is None


def test_a_total_failure_keeps_the_previous_snapshot(tmp_path):
    root = _root(tmp_path)
    tn.fetch_ahead(root, TODAY, 10, client=Client([_row("2026-12-31", "Alpha", "Zeta", "1", "9")]))
    days = tuple(TODAY + timedelta(days=i) for i in range(12))
    out = tn.fetch_ahead(root, TODAY + timedelta(days=1), 10, client=Client([], broken=days))
    assert out["path"] is None and "沿用上一份" in out["line"]
    assert _features(root, "阿队", TODAY)["next_days"] == 3


def _event(eid, state, day="2026-12-31T15:00Z"):
    side = [{"homeAway": s, "score": "2", "team": {"id": i, "displayName": n}}
            for s, i, n in (("home", "1", "Alpha"), ("away", "2", "Beta"))]
    return {"id": eid, "date": day, "status": {"type": {"state": state}},
            "competitions": [{"competitors": side}]}


def test_client_keeps_only_matches_not_yet_played_and_writes_no_board_cache(tmp_path):
    doc = {"events": [_event("1", "pre"), _event("2", "post"), _event("3", "in")]}
    got = parse_ahead(doc)
    assert [r["event_id"] for r in got] == ["1"] and "score" not in json.dumps(got)
    client = EspnMatches(tmp_path, get=lambda url: doc, pause=0)
    assert [r["event_id"] for r in client.ahead(date(2026, 12, 31))] == ["1"]
    assert not (tmp_path / tn.BOARDS).exists()


def test_cli_fetches_ahead_only_for_today_and_never_blocks(tmp_path, monkeypatch):
    calls = []

    def fake(data_dir, base, days):
        calls.append(days)
        raise RuntimeError("断网")

    monkeypatch.setattr(tn, "fetch_ahead", fake)
    monkeypatch.setattr("nutmeg.decision.team_load.fetch_schedule",
                        lambda data_dir, days: {"written": {}, "errors": {}})
    run = CliRunner().invoke(app, ["load", "fetch-schedule", "--data-dir", str(tmp_path)])
    assert run.exit_code == 0 and calls == [10] and "没取成" in run.output
    past = ["load", "fetch-schedule", "--day", "2026-12-01", "--data-dir", str(tmp_path)]
    assert CliRunner().invoke(app, past).exit_code == 0 and calls == [10]
