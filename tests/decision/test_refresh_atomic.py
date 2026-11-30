"""`research refresh` 的落盘与并发（2026-11-20，类 Super-agent W2）。

路由的刷新与固定作业的刷新可能撞在同一秒：此前落盘是直接 `write_text`（读者可能读到半截
文件），两次刷新之间也没有锁（板面是「读 → 改 → 写」，后写的会盖掉先写的）。
"""
import ast
import fcntl
import json
import threading
import time
from pathlib import Path

import pytest

from nutmeg.decision import pool
from nutmeg.decision.ontology_adapter import ReadSubmission

ROOT = Path(__file__).resolve().parents[2]

# 刷新一次会走到的落盘函数：模块 → 函数名
REFRESH_WRITERS = {
    "nutmeg/decision/jczq_reads.py": {"_quarantine", "intake_board", "build_jczq_reads"},
    "nutmeg/decision/kernel_submit.py": {"submit_unstarted"},
    "nutmeg/decision/judgment_projection.py": {"write_report", "run_projection"},
    "nutmeg/decision/zucai_auto_judgment.py": {"build_auto_reads", "ensure_auto_legs_base"},
    "nutmeg/decision/team_load.py": {"_write"},
    "nutmeg/decision/signals.py": {"write_signals"},
    "nutmeg/decision/rubric_reader.py": {"read_file"},
}


def test_refresh_writers_never_write_a_file_in_place():
    """守卫：这些函数里不许出现 `.write_text(` / `.write_bytes(` / `open(…, "w")`。"""
    offenders = []
    for rel, names in REFRESH_WRITERS.items():
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        found = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef) or node.name not in names:
                continue
            found.add(node.name)
            for call in ast.walk(node):
                if not isinstance(call, ast.Call):
                    continue
                func = call.func
                if isinstance(func, ast.Attribute) and func.attr in ("write_text", "write_bytes"):
                    offenders.append(f"{rel}:{call.lineno} {node.name} .{func.attr}")
                if isinstance(func, ast.Name) and func.id == "open":
                    offenders.append(f"{rel}:{call.lineno} {node.name} open()")
        assert found == names, f"{rel} 里找不到 {names - found}（改名了就同步这张表）"
    assert offenders == []


def _accept_all(reads):
    return ReadSubmission(total=len(reads), committed=tuple(r["read_id"] for r in reads),
                          rejected=())


def _board(data: Path) -> None:
    zdir = data / "zucai"
    zdir.mkdir(parents=True)
    (zdir / "26133-issue.json").write_text(json.dumps({
        "issue_id": "26133", "sale_deadline": "2026-09-26 20:30",
        "matches": [
            {"match_no": 1, "competition": "友谊赛", "home_team": "中国", "away_team": "新西兰",
             "kickoff_bj": "2026-09-27 19:35"},
            {"match_no": 2, "competition": "欧国联", "home_team": "斯洛文", "away_team": "苏格兰",
             "kickoff_bj": "2026-09-26 21:00"},
        ]}, ensure_ascii=False), encoding="utf-8")
    (zdir / "26133-store-ids.json").write_text(json.dumps({
        str(no): {"match_no": no, "match_id": f"z-{no}", "snapshot_id": f"s-{no}", "name": "x-y",
                  "fair": {"home": 0.36, "draw": 0.28, "away": 0.36}} for no in (1, 2)
    }), encoding="utf-8")
    day_dir = data / "jczq" / "daily" / "2026-09-26"
    day_dir.mkdir(parents=True)
    (day_dir / "jczq-legs-base.json").write_text(json.dumps({"day": "2026-09-26", "legs": {
        "周六001": {"match_id": "m-1", "name": "A-B", "competition": "x",
                  "kickoff_bj": "2026-09-27T03:00:00+08:00",
                  "fair": {"home": 0.5, "draw": 0.3, "away": 0.2}, "hhad_line": None,
                  "judgment_tier": "price_only", "faces": "310"}}}), encoding="utf-8")


def _refresh(data: Path, **kwargs) -> dict:
    return pool.refresh_day(day="2026-09-26", data_dir=data,
                            made_at="2026-09-26T14:15:00+08:00", submit=_accept_all, **kwargs)


def test_refresh_day_writes_every_file_through_a_rename(tmp_path, monkeypatch):
    """刷新期间没有任何就地写；落下来的文件都完整可读，目录里不留临时文件。"""
    _board(tmp_path)
    in_place: list[str] = []
    real_write = Path.write_text

    def spy(self, *a, **k):
        # 只许写 files.write_text_atomic 的同目录临时文件（.<名>.<pid>.<随机>.tmp），再换名
        if not (self.name.startswith(".") and self.name.endswith(".tmp")):
            in_place.append(str(self))
        return real_write(self, *a, **k)

    monkeypatch.setattr(Path, "write_text", spy)

    summary = _refresh(tmp_path)

    assert in_place == []
    assert summary["jczq"]["reads"] == 1 and summary["zucai"]["26133"]["reads"] == 2
    day_dir = tmp_path / "jczq" / "daily" / "2026-09-26"
    for path in (day_dir / "jczq-legs-base.json", day_dir / "reads.json",
                 day_dir / "kernel-submitted.json", tmp_path / "zucai" / "26133-reads.json",
                 tmp_path / "zucai" / "26133-kernel-submitted.json",
                 tmp_path / "zucai" / "26133-legs-base.json",
                 tmp_path / "zucai" / "26133-team-load.json"):
        json.loads(path.read_text(encoding="utf-8"))
    assert (day_dir / "signals.md").read_text(encoding="utf-8")
    assert [p.name for p in tmp_path.rglob("*.tmp")] == []


def _held(data: Path):
    """另一个进程占着刷新锁的样子：另开一个文件描述符拿排他锁。"""
    path = data / pool.REFRESH_LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a")  # noqa: SIM115 —— 测试里手工放
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def test_refresh_holds_the_lock_while_it_runs_and_lets_go_afterwards(tmp_path):
    _board(tmp_path)
    seen = []

    def submit(reads):
        with open(tmp_path / pool.REFRESH_LOCK, "a") as probe:
            try:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                seen.append("free")
            except BlockingIOError:
                seen.append("held")
        return _accept_all(reads)

    pool.refresh_day(day="2026-09-26", data_dir=tmp_path,
                     made_at="2026-09-26T14:15:00+08:00", submit=submit)

    assert seen and set(seen) == {"held"}
    with open(tmp_path / pool.REFRESH_LOCK, "a") as probe:       # 跑完就放
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_a_second_refresh_waits_for_the_first_and_then_runs(tmp_path):
    """后到的不跳过：前一轮开工时新研究可能还没落盘，后一轮看到的才是最新输入。"""
    _board(tmp_path)
    holder = _held(tmp_path)
    done: list[dict] = []
    worker = threading.Thread(
        target=lambda: done.append(_refresh(tmp_path, lock_timeout=10.0, lock_poll=0.01)))
    worker.start()
    time.sleep(0.15)
    assert done == [] and not (tmp_path / "zucai" / "26133-reads.json").exists()   # 还在等

    fcntl.flock(holder, fcntl.LOCK_UN)
    holder.close()
    worker.join(timeout=10)

    assert done and done[0]["zucai"]["26133"]["reads"] == 2
    assert (tmp_path / "zucai" / "26133-reads.json").exists()


def test_a_refresh_that_cannot_get_the_lock_in_time_fails_without_writing(tmp_path):
    _board(tmp_path)
    holder = _held(tmp_path)
    try:
        with pytest.raises(pool.RefreshBusy, match="另一轮刷新"):
            _refresh(tmp_path, lock_timeout=0.05, lock_poll=0.01)
    finally:
        holder.close()
    assert not (tmp_path / "zucai" / "26133-reads.json").exists()


def test_the_lock_is_released_when_a_refresh_blows_up(tmp_path):
    _board(tmp_path)
    (tmp_path / "zucai" / "26133-store-ids.json").write_text("{", encoding="utf-8")   # 坏输入

    with pytest.raises(ValueError):
        _refresh(tmp_path)

    with open(tmp_path / pool.REFRESH_LOCK, "a") as probe:
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
