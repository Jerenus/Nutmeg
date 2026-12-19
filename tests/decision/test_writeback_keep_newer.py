# tests/decision/test_writeback_keep_newer.py
"""研究回写不盖库里更新的同名笔记（2026-12-19 26187 场 7：12:30 的 refresh 用 10:37 的研究
把 11:48 / 12:11 终审手改的勒沃库森、法兰克福 state / availability 覆盖回旧文字）。"""
import json
import os
from datetime import datetime

from nutmeg.decision.bj_time import BJ
from nutmeg.decision.entities import add_profile_note
from nutmeg.decision.ontology import Team
from nutmeg.decision.profile_notes import (
    SKIP_NEWER,
    research_landed_at,
    writeback_research,
    writeback_targets,
)
from nutmeg.decision.store import DecisionStore

LEV = "ger-bayer-leverkusen"


def _research(captured_at: str, state: str, absent: str) -> dict:
    return {
        "captured_at": captured_at,
        "strength_balance": {"away_state": f"{state} https://a.test/lev ｜ table"},
        "rubric": {"items": {
            "F_absence_away": {"answer": "yes", "note": absent, "source": "https://a.test/l"},
        }},
    }


MORNING = _research("2026-12-19T10:37:32+08:00", "第3，25分", "缺安德里希、泰里耶")
AFTERNOON = _research("2026-12-19T16:10:05+08:00", "第3，25分，希克回归", "只缺安德里希")


def _store(tmp_path) -> DecisionStore:
    store = DecisionStore(tmp_path / "decision")
    store.upsert(Team(team_id=LEV, name_zh="勒沃库森", profile_notes=[]))
    return store


def _clock(monkeypatch, hhmmss: str) -> None:
    monkeypatch.setattr("nutmeg.decision.profile_notes.now_iso",
                        lambda: f"2026-12-19T{hhmmss}+08:00")


def _notes(store) -> dict:
    return {n["key"]: n for n in store.get(Team, LEV).profile_notes}


def _write(store, research):
    return writeback_research(store, research, home_id=None, away_id=LEV, origin="m7.json")


def test_afternoon_rerun_overwrites_morning_research_note(tmp_path, monkeypatch):
    store = _store(tmp_path)
    _clock(monkeypatch, "12:30:13")
    assert _write(store, MORNING)["written"] == 2
    assert "泰里耶" in _notes(store)["availability_2026_12_19"]["note"]
    _clock(monkeypatch, "16:30:40")                  # 下午重跑的研究 16:10 落盘，晚于 12:30 写入
    report = _write(store, AFTERNOON)
    assert report["written"] == 2
    assert not [s for s in report["skipped"] if SKIP_NEWER in s]
    notes = _notes(store)
    assert notes["availability_2026_12_19"]["note"] == "关键缺阵：只缺安德里希"
    assert notes["state_2026_12_19"]["updated_at"] == "2026-12-19T16:30:40+08:00"


def test_same_research_refreshed_again_changes_nothing(tmp_path, monkeypatch):
    store = _store(tmp_path)
    _clock(monkeypatch, "12:30:13")
    _write(store, MORNING)
    before = (tmp_path / "decision" / "teams.jsonl").read_bytes()
    _clock(monkeypatch, "18:45:02")
    again = _write(store, MORNING)
    assert again["written"] == 0 and again["skipped"] == []     # 同内容：静默，不报「库里更新」
    assert (tmp_path / "decision" / "teams.jsonl").read_bytes() == before
    # 下午新研究写过之后，上午那份旧研究再被刷新一次：不盖回去，逐条报出
    _clock(monkeypatch, "16:30:40")
    _write(store, AFTERNOON)
    after = (tmp_path / "decision" / "teams.jsonl").read_bytes()
    _clock(monkeypatch, "18:45:02")
    stale = _write(store, MORNING)
    assert stale["written"] == 0 and stale["planned"] == []
    assert sorted(s.split(":")[0] for s in stale["skipped"]) == [
        f"{LEV} availability_2026_12_19", f"{LEV} state_2026_12_19"]
    assert all(SKIP_NEWER in s and "晚于研究落盘 2026-12-19T10:37:32+08:00" in s
               for s in stale["skipped"])
    assert (tmp_path / "decision" / "teams.jsonl").read_bytes() == after
    assert _write(store, AFTERNOON) == {"written": 0, "planned": [
        (LEV, "state_2026_12_19"), (LEV, "availability_2026_12_19")],
        "skipped": [], "supersede_log": []}


def test_manual_final_review_note_is_never_overwritten(tmp_path, monkeypatch):
    store = _store(tmp_path)
    _clock(monkeypatch, "12:30:13")
    _write(store, MORNING)
    # 终审手改（正规写入，无研究来源）
    add_profile_note(store, team_id=LEV, key="availability_2026_12_19",
                     note="只缺安德里希，泰里耶已伤愈", evidence="https://k.test/x",
                     at="2026-12-19")
    report = _write(store, AFTERNOON)                # 研究即便更新，也不盖人工 / 终审写的
    assert report["written"] == 1                    # state 照写（库里那条是研究写的、更旧）
    assert any(s.startswith(f"{LEV} availability_2026_12_19: {SKIP_NEWER}")
               and "人工或终审" in s for s in report["skipped"])
    assert _notes(store)["availability_2026_12_19"]["note"] == "只缺安德里希，泰里耶已伤愈"
    assert _notes(store)["state_2026_12_19"]["note"].startswith("第3，25分，希克回归")


def test_correction_does_not_overwrite_manual_note_but_dry_run_reports(tmp_path):
    store = _store(tmp_path)
    add_profile_note(store, team_id=LEV, key="squad_spine_2026_12_19",
                     note="本季中轴：人工核过", evidence="https://espn.test/r", at="2026-12-19")
    research = {"captured_at": "2026-12-19T16:10:05+08:00", "premise_corrections": [
        {"subject": LEV, "subject_type": "team", "field": "squad_spine_2026_12_19",
         "correct": "研究版中轴", "evidence": "https://x.test/k", "as_of": "2026-12-19"}]}
    dry = writeback_research(store, research, home_id=LEV, away_id=None, dry_run=True)
    assert dry["planned"] == [] and SKIP_NEWER in dry["skipped"][0]
    real = writeback_research(store, research, home_id=LEV, away_id=None)
    assert real["written"] == 0
    assert _notes(store)["squad_spine_2026_12_19"]["note"] == "本季中轴：人工核过"


def test_landed_at_takes_file_mtime_when_later(tmp_path, monkeypatch):
    path = tmp_path / "26187-research-m7.json"
    path.write_text(json.dumps(MORNING), encoding="utf-8")
    later = datetime(2026, 12, 19, 13, 0, tzinfo=BJ).timestamp()
    os.utime(path, (later, later))
    assert research_landed_at(MORNING, path=path).isoformat() == "2026-12-19T13:00:00+08:00"
    assert research_landed_at(MORNING).isoformat() == "2026-12-19T10:37:32+08:00"
    assert research_landed_at({}) is None
    # writeback_targets 把文件修改时刻带进来：13:00 落盘的文件盖得过 12:30 写入的研究旧条
    store = _store(tmp_path)
    _clock(monkeypatch, "12:30:13")
    _write(store, AFTERNOON | {"captured_at": "2026-12-19T09:00:00+08:00"})
    monkeypatch.setattr("nutmeg.decision.profile_notes._team_ids", lambda h, a: (None, LEV))
    report = writeback_targets(store, [(path, "x", "勒沃库森")])
    assert report["written"] == 2 and report["skipped"] == []
