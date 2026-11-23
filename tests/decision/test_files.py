"""文件助手：原子写与读改写锁（2026-11-23 项目升级）。"""
import threading
from pathlib import Path

import pytest

from nutmeg.decision.files import locked, write_text_atomic


def test_atomic_write_keeps_the_old_file_and_leaves_no_temp_when_the_write_is_torn(
        tmp_path, monkeypatch):
    target = tmp_path / "scoreboard.json"
    write_text_atomic(target, '{"net": 1}')
    real_write = Path.write_text

    def torn(self, data, *args, **kwargs):
        real_write(self, data[: len(data) // 2], *args, **kwargs)
        raise OSError("磁盘满")

    monkeypatch.setattr(Path, "write_text", torn)
    with pytest.raises(OSError):
        write_text_atomic(target, '{"net": 2, "padding": "xxxxxxxxxxxxxxxx"}')
    monkeypatch.undo()
    assert target.read_text("utf-8") == '{"net": 1}'
    assert [p.name for p in tmp_path.iterdir()] == ["scoreboard.json"]


def test_atomic_write_writes_exactly_the_text_it_was_given_and_makes_parent_dirs(tmp_path):
    target = tmp_path / "a" / "b" / "ledger.jsonl"
    write_text_atomic(target, "一\n二\n")
    assert target.read_bytes() == "一\n二\n".encode()


def test_locked_makes_read_modify_write_of_two_writers_serial(tmp_path):
    target = tmp_path / "counter.txt"
    target.write_text("0", encoding="utf-8")
    inside = threading.Event()
    release = threading.Event()
    order: list[str] = []

    def slow_writer():
        with locked(target):
            inside.set()
            value = int(target.read_text("utf-8"))
            release.wait(timeout=5)
            write_text_atomic(target, str(value + 1))
            order.append("slow")

    def fast_writer():
        inside.wait(timeout=5)
        with locked(target):
            value = int(target.read_text("utf-8"))
            write_text_atomic(target, str(value + 1))
            order.append("fast")

    threads = [threading.Thread(target=slow_writer), threading.Thread(target=fast_writer)]
    for t in threads:
        t.start()
    inside.wait(timeout=5)
    release.set()
    for t in threads:
        t.join(timeout=5)
    # 没有锁的话 fast 会在 slow 写回之前读到 0，结果是 1
    assert target.read_text("utf-8") == "2"
    assert order == ["slow", "fast"]
