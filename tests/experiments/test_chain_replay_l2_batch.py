# ruff: noqa: E501
"""第二层连跑：额度读数、等内存、每期核查、撞上限就停。不调用模型。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments"))

import chain_replay_l2 as l2  # noqa: E402
import chain_replay_l2_batch as batch  # noqa: E402


def _log(root, name, used, resets):
    p = root / name / "log" / "turn1.jsonl"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"rate_limit_info": {"unifiedWindows": {batch.WINDOW: {"utilization": used, "resetsAt": resets}}}}), encoding="utf-8")


def test_quota_takes_the_highest_live_window_and_stops_when_unknown(tmp_path):
    with pytest.raises(SystemExit):
        batch.quota(tmp_path)
    _log(tmp_path, "a", 0.95, 100)
    _log(tmp_path, "b", 0.12, 900)
    _log(tmp_path, "c", 0.19, 900)
    assert batch.quota(tmp_path, now=500) == 0.19


def test_new_issue_is_seen(tmp_path):
    (tmp_path / "zucai").mkdir()
    (tmp_path / "zucai" / "26188-issue.json").write_text("{}", encoding="utf-8")
    assert batch.newer_issue(tmp_path) == []
    (tmp_path / "zucai" / "26189-issue.json").write_text("{}", encoding="utf-8")
    assert batch.newer_issue(tmp_path) == ["26189-issue.json"]


def _session(d, model, command, version=batch.CLAUDE):
    (d / "raw").mkdir(parents=True)
    (d / "state.json").write_text('{"state": "成"}', encoding="utf-8")
    msg = {"type": "assistant", "cwd": "/tmp/l2-a/work", "version": version, "message": {"role": "assistant", "id": "m", "model": model, "usage": {},
                       "content": [{"type": "tool_use", "name": "Bash", "input": {"command": command}}]}}
    (d / "raw" / "s.jsonl").write_text(json.dumps(msg), encoding="utf-8")


def test_check_catches_wrong_model_and_network_commands(tmp_path):
    for role, model in l2.ROLES.items():
        _session(tmp_path / "ok" / f"{role}-1", model, "python3 算票.py")
        _session(tmp_path / "bad" / f"{role}-1", "claude-opus-4-8" if role == "second" else model,
                 "curl https://example.com" if role == "final" else "ls 材料")
    assert batch.check(tmp_path / "ok") == []
    bad = batch.check(tmp_path / "bad")
    assert any("second-1：模型" in x for x in bad) and any("final-1：命令可疑" in x for x in bad)


def test_only_paths_that_leave_the_session_dir_are_flagged():
    mat = "/tmp/box/l2-abc/work/材料"
    assert batch.escapes("mkdir -p ../输出 && python3 -I ../dump.py 1", mat) == []
    assert batch.escapes("cd 材料/研究 && ls ../..", "/tmp/box/l2-abc/work") == []
    assert batch.escapes("cat ../../../../secret", mat) == ["../../../../secret"]
    assert batch.escapes("cat x/../../../../y", "/tmp/box/l2-abc/work") == ["x/../../../../y"]
    assert batch.escapes("ls ..", "") == [".."]


def test_check_catches_another_program_version(tmp_path):
    for role, model in l2.ROLES.items():
        _session(tmp_path / f"{role}-1", model, "ls", "2.1.355" if role == "final" else batch.CLAUDE)
    assert batch.check(tmp_path) == ["final-1：会话程序版本 ['2.1.355']，应为 2.1.354"]


def test_waits_until_memory_frees_up():
    seen, slept = iter([4, 9, 10]), []
    batch.wait_memory(lambda: next(seen), slept.append)
    assert slept == [60, 60]
    assert 0 <= batch.mem_free() <= 100


def test_usage_limit_stops_instead_of_waiting():
    with pytest.raises(l2.Broken):
        batch._no_wait(600)


def test_rerun_reuses_finished_roles_but_never_the_final(tmp_path):
    from types import SimpleNamespace
    a = SimpleNamespace(work=tmp_path / "w", scratch=tmp_path)
    for role in ("second", "final"):
        d = a.work / "layer2" / "26186" / f"{role}-1"
        (d / "raw" / "work" / "输出").mkdir(parents=True)
        (d / "raw" / "work" / "输出" / "second.md").write_text("二", encoding="utf-8")
        (d / "state.json").write_text('{"state": "成", "freeze": "f"}', encoding="utf-8")
    ran = []
    session = batch.reuse(lambda *x: ran.append(x[4]))

    def body(box, ask):
        ask("不会真问")
        return (box.work / "输出" / "second.md").read_text(encoding="utf-8")
    assert session(a, {"sha256": "f"}, None, {"issue": "26186"}, "second", body) == "二" and ran == []
    session(a, {"sha256": "别的版本"}, None, {"issue": "26186"}, "second", body)
    session(a, {"sha256": "f"}, None, {"issue": "26186"}, "final", body)
    assert ran == ["second", "final"]
