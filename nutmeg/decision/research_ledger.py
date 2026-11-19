"""Append-only run history for the JCZQ research runner."""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path


def _atomic_text_write(path: Path, text: str) -> None:
    """整文件落盘：同目录临时文件写完再换名，读的人只会看到旧的整份或新的整份。

    临时文件用普通 `open` 建（权限随 umask，与 `write_text` 一样；`NamedTemporaryFile` 建的是
    0600，换名后数据文件会悄悄变成只有属主可读）。写到一半失败：旧文件原样，临时文件删掉。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _atomic_json_write(path: Path, document: dict | list) -> None:
    # 先序列化再建临时文件：文档里有序列化不了的值时，磁盘上什么都不动
    _atomic_text_write(path, json.dumps(document, ensure_ascii=False, indent=1))


class ResearchRunLedger:
    """Store one immutable JSON document for every research invocation."""

    def __init__(self, day_dir: Path) -> None:
        self._runs_dir = Path(day_dir) / "research-runs"

    def append(self, run: dict) -> dict:
        idempotency_key = str(run.get("idempotency_key", "")).strip()
        if not idempotency_key:
            raise ValueError("research run idempotency_key is required")
        digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        path = self._runs_dir / f"{digest}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        _atomic_json_write(path, run)
        return dict(run)

    def runs(self) -> list[dict]:
        if not self._runs_dir.exists():
            return []
        rows = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in self._runs_dir.glob("*.json")
        ]
        return sorted(rows, key=lambda row: (row["started_at"], row["run_id"]))

    def daily_projection(self) -> dict:
        runs = self.runs()
        matches = [
            {**match, "run_id": run["run_id"]}
            for run in runs
            for match in run["matches"]
        ]
        return {
            "day": runs[0]["day"] if runs else None,
            "run_count": len(runs),
            "runs": runs,
            "matches": matches,
        }

    def write_daily_projection(self, path: Path) -> dict:
        projection = self.daily_projection()
        _atomic_json_write(Path(path), projection)
        return projection
