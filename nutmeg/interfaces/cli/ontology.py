"""``nutmeg ontology`` — kernel init/status operations (Package 1).

``init`` applies migrations and is idempotent; ``status`` is strictly read-only
and never initializes the database. ``status`` exits non-zero when the kernel is
uninitialized or its integrity check is not ``ok``, so it doubles as a health
gate. Every CLI-package global is reached through ``_cli`` to preserve the test
monkeypatch conventions.
"""
from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import nutmeg.interfaces.cli as _cli
from nutmeg.config.settings import AppSettings
from nutmeg.ontology.repository.migrations import MIGRATIONS
from nutmeg.ontology.wiring import build_ontology_kernel
from nutmeg.product.operator_runtime import OntologyWriterLease

ontology_app = _cli.typer.Typer(help="Ontology Kernel v2 operations")
_cli.app.add_typer(ontology_app, name="ontology")


def _require_format(fmt: str) -> None:
    if fmt not in ("text", "json"):
        _cli.typer.echo(f"invalid --format {fmt!r}: expected 'text' or 'json'", err=True)
        raise _cli.typer.Exit(code=2)


def _read_database_facts(database: Path) -> dict[str, object]:
    """Read the migration and row-count facts used to prove a faithful backup."""
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        tables = tuple(
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        )
        counts = {
            table: connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for table in tables
        }
        schema_version = counts.get("schema_migrations", 0)
        if "schema_migrations" in tables:
            row = connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
            schema_version = row[0] or 0
        action_high_water = 0
        if "actions" in tables:
            row = connection.execute("SELECT COALESCE(MAX(rowid), 0) FROM actions").fetchone()
            action_high_water = row[0]
    return {
        "integrity_check": integrity,
        "schema_version": schema_version,
        "action_high_water": action_high_water,
        "table_counts": counts,
    }


def _assert_healthy_facts(facts: dict[str, object], *, label: str) -> None:
    if facts["integrity_check"] != "ok":
        raise ValueError(f"{label} ontology integrity check failed")


def _assert_backup_matches_source(
    source: dict[str, object], backup: dict[str, object]
) -> None:
    if source != backup:
        raise ValueError("backup ontology facts do not match source")


def _assert_migration_preserved_source(
    before: dict[str, object], after: dict[str, object]
) -> None:
    if after["action_high_water"] != before["action_high_water"]:
        raise ValueError("migration changed Action high water")
    before_counts = before["table_counts"]
    after_counts = after["table_counts"]
    assert isinstance(before_counts, dict)
    assert isinstance(after_counts, dict)
    mutable_migration_tables = {
        "schema_migrations",
        "action_permissions",
        "selection_definitions",
    }
    for table, count in before_counts.items():
        if table in mutable_migration_tables:
            continue
        # 基线重排（2026-10-13）会删掉空表：表消失只在它本来就是 0 行时放行
        if after_counts.get(table, 0) != count:
            raise ValueError(f"migration changed row count for {table}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def guarded_initialize(
    *,
    settings: AppSettings,
    data_dir: Path,
    backup_file: Path,
    stage_hook: Callable[[str], None] | None = None,
) -> dict[str, object]:
    """Back up and migrate the configured production ontology under one lease."""
    if not data_dir.is_absolute() or not backup_file.is_absolute():
        raise ValueError("data and backup paths must be absolute")
    production_dir = settings.production_data_dir.resolve()
    resolved_data_dir = data_dir.resolve()
    resolved_backup = backup_file.resolve()
    archive_dir = (production_dir / "archive").resolve()
    if resolved_data_dir != production_dir:
        raise ValueError("data directory must match configured production directory")
    if not resolved_backup.is_relative_to(archive_dir):
        raise ValueError("backup file must be inside the production archive directory")
    if resolved_backup.exists():
        raise ValueError("backup file already exists")

    source_database = resolved_data_dir / "ontology" / "ontology.db"
    if not source_database.is_file():
        raise ValueError("production ontology source does not exist")
    hook = stage_hook or (lambda _stage: None)
    lease = OntologyWriterLease.exclusive(resolved_data_dir)
    lease.acquire()
    try:
        source_before = _read_database_facts(source_database)
        _assert_healthy_facts(source_before, label="source")
        hook("source_audited")

        resolved_backup.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(source_database)) as source_connection:
            with sqlite3.connect(str(resolved_backup)) as backup_connection:
                source_connection.backup(backup_connection)
        hook("backup_created")

        backup_facts = _read_database_facts(resolved_backup)
        _assert_healthy_facts(backup_facts, label="backup")
        _assert_backup_matches_source(source_before, backup_facts)
        hook("backup_audited")

        guarded_settings = settings.model_copy(update={"data_dir": resolved_data_dir})
        kernel = build_ontology_kernel(guarded_settings)
        migration_report = kernel.initialize()
        hook("migration_applied")

        source_after = _read_database_facts(source_database)
        _assert_healthy_facts(source_after, label="migrated source")
        _assert_migration_preserved_source(source_before, source_after)
        if source_after["schema_version"] != MIGRATIONS[-1].version:
            raise ValueError("production ontology did not reach the current schema")
        hook("source_verified")
        return {
            "schema_version": source_after["schema_version"],
            "backup_file": str(resolved_backup),
            "backup_sha256": _sha256_file(resolved_backup),
            "action_high_water": source_after["action_high_water"],
            "lease": {
                "data_dir": str(resolved_data_dir),
                "mode": "exclusive",
                "path": str(lease.path),
            },
            "source_before": source_before,
            "backup": backup_facts,
            "applied_versions": list(migration_report.applied_versions),
            "source_after": source_after,
        }
    finally:
        lease.release()


SNAPSHOT_DIR = ("archive", "ontology-snapshots")
SNAPSHOT_KEEP = 6


def snapshot_kernel(data_dir: Path, *, stamp: str, keep: int = SNAPSHOT_KEEP) -> dict[str, object]:
    """内核库的一致快照（sqlite 在线备份，不抢写锁）→ `<data>/archive/ontology-snapshots/`。

    本机是内核库唯一的副本，此前只有迁移前手工留的快照（2026-11-19 时最近一份是 10-19）。
    落盘后查完整性，不过就删掉这份、旧快照一份不动；过了才按 `keep` 只清本目录里
    `ontology-<时刻>.db` 形状的旧文件，手工快照与别的文件不碰。"""
    data_dir = Path(data_dir)
    source = data_dir / "ontology" / "ontology.db"
    if not source.is_file():
        raise ValueError(f"没有内核库：{source}")
    folder = data_dir.joinpath(*SNAPSHOT_DIR)
    target = folder / f"ontology-{stamp}.db"
    if target.exists():
        raise ValueError(f"快照已存在：{target}")
    folder.mkdir(parents=True, exist_ok=True)
    source_connection = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    target_connection = sqlite3.connect(str(target))
    try:
        source_connection.backup(target_connection)
        # 生产库是 WAL：快照改回单文件日志，否则每次打开它都会在旁边留 -wal / -shm
        target_connection.execute("PRAGMA journal_mode=DELETE")
    finally:
        target_connection.close()
        source_connection.close()
    try:
        facts = _read_database_facts(target)
        _assert_healthy_facts(facts, label="snapshot")
    except (sqlite3.Error, ValueError):
        target.unlink(missing_ok=True)
        raise
    older = sorted(p for p in folder.glob("ontology-*.db") if p != target)
    pruned = older[: max(0, len(older) - (max(1, keep) - 1))]
    for path in pruned:
        path.unlink()
    return {
        "file": str(target),
        "bytes": target.stat().st_size,
        "integrity_check": facts["integrity_check"],
        "schema_version": facts["schema_version"],
        "actions": facts["table_counts"].get("actions", 0),
        "pruned": [str(path) for path in pruned],
    }


@ontology_app.command("snapshot")
def ontology_snapshot(
    keep: Annotated[int, _cli.typer.Option("--keep", help="本目录留几份定时快照")] = SNAPSHOT_KEEP,
    format: Annotated[str, _cli.typer.Option("--format", help="text or json")] = "text",
) -> None:
    """内核库快照：在线备份到 archive/ontology-snapshots/，查完整性，只留最近几份。"""
    from datetime import datetime

    from nutmeg.decision.bj_time import BJ

    _require_format(format)
    try:
        report = snapshot_kernel(_cli.get_settings().data_dir,
                                 stamp=datetime.now(BJ).strftime("%Y%m%d-%H%M%S"), keep=keep)
    except (OSError, sqlite3.Error, ValueError) as error:
        _cli.typer.echo(str(error), err=True)
        raise _cli.typer.Exit(code=1) from error
    if format == "json":
        _cli.typer.echo(_cli.json.dumps(report, indent=2, sort_keys=True))
        return
    _cli.console.print(
        f"内核快照 {report['file']}（{int(report['bytes']) // (1024 * 1024)} MB，"
        f"schema {report['schema_version']}，动作 {report['actions']} 条，"
        f"清掉旧快照 {len(report['pruned'])} 份）")


@ontology_app.command("guarded-init")
def ontology_guarded_init(
    data_dir: Annotated[Path, _cli.typer.Option("--data-dir")],
    backup_file: Annotated[Path, _cli.typer.Option("--backup-file")],
    format: Annotated[str, _cli.typer.Option("--format", help="text or json")] = "text",
) -> None:
    """Back up and migrate the configured production ontology under an exclusive lease."""
    _require_format(format)
    try:
        report = guarded_initialize(
            settings=_cli.get_settings(),
            data_dir=data_dir,
            backup_file=backup_file,
        )
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as error:
        _cli.typer.echo(str(error), err=True)
        raise _cli.typer.Exit(code=1) from error
    if format == "json":
        _cli.typer.echo(_cli.json.dumps(report, indent=2, sort_keys=True))
        return
    _cli.console.print(
        f"ontology guarded migration complete: schema_version={report['schema_version']}"
    )
    _cli.console.print(f"backup={report['backup_file']}")


@ontology_app.command("status")
def ontology_status(
    format: str = _cli.typer.Option("text", "--format", help="text or json"),
) -> None:
    _require_format(format)
    settings = _cli.get_settings()
    status = _cli.build_ontology_kernel(settings).status()
    healthy = status.initialized and status.integrity_check == "ok"
    if format == "json":
        _cli.typer.echo(
            _cli.json.dumps(status.to_dict(), indent=2, sort_keys=True, default=str)
        )
    else:
        _cli.console.print(
            f"ontology initialized={status.initialized} "
            f"schema_version={status.schema_version} integrity={status.integrity_check}"
        )
    raise _cli.typer.Exit(code=0 if healthy else 1)
