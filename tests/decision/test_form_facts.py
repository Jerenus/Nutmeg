"""本季近况数字（2026-12-22）：只写数、缺写缺、取代季前数字类笔记、重跑不重写。"""
import json
from datetime import date, timedelta

import pytest
from typer.testing import CliRunner

from nutmeg.decision.form_facts import apply_plan, facts_text, load_games, plan_team
from nutmeg.decision.ontology import Team
from nutmeg.decision.profile_notes import (
    apply_cleanup,
    assess_notes,
    classify,
    render_profile,
)
from nutmeg.decision.store import DecisionStore
from nutmeg.interfaces.cli import app

TODAY = date(2026, 12, 22)
TEAM = "ger-bayer-leverkusen"
HEAD = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,HxG,AxG"


def _games(n, *, last=date(2026, 12, 20), **over):
    base = {"div": "D1", "gf": 2.0, "ga": 1.0, "xgf": 1.5, "xga": 1.0, "sf": 12.0, "sa": 10.0,
            "sotf": 5.0, "sota": 4.0}
    return [{**base, "day": last - timedelta(days=7 * (n - 1 - i)),
             "venue": "主" if i % 2 else "客", **over} for i in range(n)]


def _note(key, text="上季数字", at="2026-08-20"):
    return {"key": key, "note": text, "evidence": "https://example.org", "at": at}


PRESEASON = [
    _note("strength_baseline_2026_27"), _note("home_away_profile_2025_26"),
    _note("attack_profile_2026_27", "上季进 40 球；无可用跨季球员统计"),
    _note("coach_system_2026_27"), _note("cohesion_2026_27"), _note("summer_window_2026"),
    _note("squad_spine_2026_27"),
]
REPLACED = {"strength_baseline_2026_27", "home_away_profile_2025_26", "attack_profile_2026_27"}


def _store(tmp_path, notes, team_id=TEAM):
    store = DecisionStore(tmp_path / "jczq" / "decision")
    store.upsert(Team(team_id=team_id, name_zh="勒沃库森", profile_notes=notes))
    return store


def _plan(store, games, today=TODAY):
    return plan_team(store.get(Team, TEAM), games, today=today)


def _notes(store):
    return {n["key"]: n for n in store.get(Team, TEAM).profile_notes}


def test_key_is_its_own_timely_family_and_research_form_keeps_its_own():
    assert classify("form_facts_2026_12_22")[:2] == ("form_facts", "timely")
    assert classify("form_2026_12_22")[0] != "form_facts"


def test_text_counts_and_deltas():
    games = [*_games(8, last=date(2026, 11, 1)), *_games(6, gf=0.0, ga=0.0, xgf=0.5)]
    text = facts_text(games)
    assert "全季 14 场 8 胜 6 平 0 负、进 16 失 8，xG 1.07 对 1.00" in text
    assert "近 6 场 0 胜 6 平 0 负、进 0 失 0，xG 0.50 对 1.00，射门 12.0 对 10.0" in text
    assert "近 10 场 4 胜 6 平 0 负" in text
    assert "本季主场 7 场" in text and "本季客场 7 场" in text
    assert "进球 -1.14" in text and "xG -0.57" in text


def test_a_missing_value_is_written_as_missing_not_averaged_over_the_rest():
    games = _games(6)
    games[2]["xgf"] = None
    text = facts_text(games)
    assert "xG 缺 对 1.00" in text and "xG 缺、被 xG +0.00" in text
    assert "本季客场：缺" in facts_text([{**g, "venue": "主"} for g in games])


def test_replaces_only_dated_preseason_number_notes(tmp_path):
    keep = [_note("strength_baseline", at=""),                        # 没有日期
            _note("draw_prone_2026_27")]
    store = _store(tmp_path, [*PRESEASON, *keep])
    apply_plan(store, _plan(store, _games(12)))
    notes = _notes(store)
    assert {k for k, n in notes.items() if n.get("superseded_by")} == REPLACED
    assert len(notes) == len(PRESEASON) + len(keep) + 1               # 旧条都还在库里
    shown = render_profile(list(notes.values()), TODAY, keys=True)
    assert "[form_facts_2026_12_22]" in shown and "[coach_system_2026_27]" in shown
    assert not any(f"[{key}]" in shown for key in REPLACED)


@pytest.mark.parametrize("note", [
    _note("strength_baseline_2026_27", at="2026-12-18"),              # 赛季中改过
    _note("attack_profile_2026_27", "主要产出点：Patrik Schick 16 球"),
])
def test_later_corrections_and_notes_naming_players_stay(tmp_path, note):
    assert _plan(_store(tmp_path, [note]), _games(12))["replaces"] == []


def test_too_few_games_writes_the_card_but_keeps_last_season(tmp_path):
    plan = _plan(_store(tmp_path, list(PRESEASON)), _games(9))
    assert plan["note"] and plan["replaces"] == []


def test_rerun_skips_until_expiry_then_renews_even_without_new_games(tmp_path):
    store, games = _store(tmp_path, list(PRESEASON)), _games(12)
    apply_plan(store, _plan(store, games))
    assert _plan(store, games)["skipped"].startswith("没有新比赛")
    assert _plan(store, games, TODAY + timedelta(days=5))["note"] is None
    later = _plan(store, games, TODAY + timedelta(days=9))            # 冬歇：过期了就续一条
    assert later["note"]["key"] == "form_facts_2026_12_31"
    newer = _plan(store, [*games, *_games(1, last=date(2026, 12, 23))], TODAY + timedelta(days=2))
    apply_plan(store, newer)
    rows = {r.note["key"]: r for r in assess_notes(list(_notes(store).values()),
                                                   TODAY + timedelta(days=2))}
    assert rows["form_facts_2026_12_24"].current
    assert not rows["form_facts_2026_12_22"].current


def test_expiry_and_cleanup_do_not_bring_the_preseason_notes_back(tmp_path):
    store = _store(tmp_path, list(PRESEASON))
    apply_plan(store, _plan(store, _games(12)))
    later = TODAY + timedelta(days=30)
    apply_cleanup(store, later, by="cleanup")
    shown = render_profile(list(_notes(store).values()), later, keys=True)
    assert "form_facts" not in shown and not any(f"[{key}]" in shown for key in REPLACED)


def _csv(data_dir, rows, div="D1"):
    folder = data_dir / "external" / "football-data-live" / "2627"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{div}.csv").write_text("\n".join([HEAD, *rows]) + "\n", encoding="utf-8")


ROWS = ["D1,12/12/2026,Leverkusen,Dortmund,2,1,H,14,9,6,3,1.8,0.9",
        "D1,19/12/2026,Bayern Munich,Leverkusen,3,0,H,20,5,9,1,2.9,0.4",
        "D1,23/12/2026,Leverkusen,Mainz,1,0,H,10,9,4,3,1.1,0.8"]


def test_games_are_read_from_the_teams_side_and_stop_at_the_cutoff(tmp_path):
    _csv(tmp_path, ROWS)
    home, away = load_games(tmp_path, TODAY)[TEAM]
    assert (home["venue"], home["gf"], home["xga"], home["sotf"]) == ("主", 2, 0.9, 6)
    assert (away["venue"], away["gf"], away["ga"], away["xgf"], away["sa"]) == ("客", 0, 3, 0.4, 20)


def _run(tmp_path, *args):
    return CliRunner().invoke(app, ["decision-profile-form-facts", "--data-dir", str(tmp_path),
                                    "--date", "2026-12-22", "--no-fetch", *args])


def test_command_previews_by_default_applies_on_request_and_is_idempotent(tmp_path):
    _csv(tmp_path, ROWS)
    store = _store(tmp_path, list(PRESEASON))
    preview = _run(tmp_path, "--all")
    assert preview.exit_code == 0 and "会写 1 条" in preview.output
    assert "form_facts_2026_12_22" not in _notes(store)
    assert "已写 1 条" in _run(tmp_path, "--all", "--apply").output
    assert "form_facts_2026_12_22" in _notes(store)
    assert "已写 0 条" in _run(tmp_path, "--all", "--apply").output
    assert "不在 store" in _run(tmp_path, "--team", "xx-nobody").output


def test_command_wants_exactly_one_scope(tmp_path):
    assert _run(tmp_path).exit_code == 2
    assert _run(tmp_path, "--all", "--team", TEAM).exit_code == 2


def test_issue_scope_reads_the_issue_file_and_reports_unknown_names(tmp_path):
    _csv(tmp_path, ROWS)
    _store(tmp_path, list(PRESEASON))
    assert _run(tmp_path, "--issue", "26188").exit_code == 2          # 没有期次文件
    (tmp_path / "zucai").mkdir()
    (tmp_path / "zucai" / "26188-issue.json").write_text(json.dumps(
        {"matches": [{"home_team": "勒沃库森", "away_team": "查无此队"}]}), encoding="utf-8")
    got = _run(tmp_path, "--issue", "26188")
    assert "会写 1 条" in got.output and "对不上 store：查无此队" in got.output
