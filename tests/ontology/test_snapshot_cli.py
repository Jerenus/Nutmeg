"""`nutmeg ontology snapshot`：内核库的定时快照（2026-11-19，类 Super-agent「持久」）。

此前内核库只有迁移前手工留的快照，最近一份 2026-10-19；本机是唯一副本。
"""
import sqlite3
from pathlib import Path

from nutmeg.interfaces.cli.ontology import snapshot_kernel


def _kernel(data: Path, rows: int = 3) -> Path:
    db = data / "ontology" / "ontology.db"
    db.parent.mkdir(parents=True)
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=WAL")            # 生产库是 WAL
        conn.execute("CREATE TABLE schema_migrations (version INTEGER)")
        conn.execute("INSERT INTO schema_migrations VALUES (7)")
        conn.execute("CREATE TABLE actions (id TEXT)")
        conn.executemany("INSERT INTO actions VALUES (?)", [(str(i),) for i in range(rows)])
    return db


def test_snapshot_copies_the_kernel_and_reports_what_it_holds(tmp_path: Path):
    data = tmp_path / "data"
    _kernel(data)

    report = snapshot_kernel(data, stamp="20261119-093000", keep=6)

    out = Path(report["file"])
    assert out == data / "archive" / "ontology-snapshots" / "ontology-20261119-093000.db"
    with sqlite3.connect(out) as conn:
        assert conn.execute("SELECT COUNT(*) FROM actions").fetchone()[0] == 3
    assert (report["integrity_check"], report["schema_version"], report["actions"]) == ("ok", 7, 3)
    assert report["pruned"] == []
    # 快照是单文件：旁边不留 -wal / -shm
    assert [p.name for p in out.parent.iterdir()] == ["ontology-20261119-093000.db"]


def test_snapshot_keeps_only_the_newest_ones_and_never_touches_other_archive_files(
        tmp_path: Path):
    data = tmp_path / "data"
    _kernel(data)
    snaps = data / "archive" / "ontology-snapshots"
    snaps.mkdir(parents=True)
    for day in ("20261001", "20261008", "20261015"):
        (snaps / f"ontology-{day}-093000.db").write_bytes(b"old")
    handmade = data / "archive" / "ontology-before-rsi-v2-20261019.db"
    handmade.write_bytes(b"keep me")
    (snaps / "notes.txt").write_text("别动", encoding="utf-8")

    report = snapshot_kernel(data, stamp="20261119-093000", keep=2)

    assert sorted(p.name for p in snaps.glob("ontology-*.db")) == [
        "ontology-20261015-093000.db", "ontology-20261119-093000.db"]
    assert [Path(p).name for p in report["pruned"]] == [
        "ontology-20261001-093000.db", "ontology-20261008-093000.db"]
    assert handmade.read_bytes() == b"keep me" and (snaps / "notes.txt").exists()


def test_snapshot_refuses_a_missing_kernel_and_an_existing_target(tmp_path: Path):
    import pytest

    data = tmp_path / "data"
    with pytest.raises(ValueError, match="没有内核库"):
        snapshot_kernel(data, stamp="20261119-093000")
    _kernel(data)
    snapshot_kernel(data, stamp="20261119-093000")
    with pytest.raises(ValueError, match="已存在"):
        snapshot_kernel(data, stamp="20261119-093000")


def test_a_snapshot_that_fails_its_check_is_removed_and_old_ones_stay(tmp_path: Path, monkeypatch):
    import pytest

    import nutmeg.interfaces.cli.ontology as mod

    data = tmp_path / "data"
    _kernel(data)
    snaps = data / "archive" / "ontology-snapshots"
    snaps.mkdir(parents=True)
    (snaps / "ontology-20261001-093000.db").write_bytes(b"old")
    monkeypatch.setattr(mod, "_read_database_facts",
                        lambda _p: {"integrity_check": "broken", "schema_version": 7,
                                    "action_high_water": 0, "table_counts": {}})

    with pytest.raises(ValueError, match="integrity"):
        snapshot_kernel(data, stamp="20261119-093000", keep=1)

    assert sorted(p.name for p in snaps.glob("ontology-*.db")) == ["ontology-20261001-093000.db"]
