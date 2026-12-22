"""Append-only run history for the JCZQ research runner."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from nutmeg.decision.files import read_json, write_text_atomic


def _atomic_json_write(path: Path, document: dict, *, durable: bool = False) -> None:
    write_text_atomic(path, json.dumps(document, ensure_ascii=False, indent=1), durable=durable)


class ResearchRunLedger:
    """Store one immutable JSON document for every research invocation.

    进行中的那一轮另记一份 `<同名>.partial`（2026-12-22）：每次尝试、每场落盘都重写，收尾时换成
    正式的 `.json`。还留着 `.partial`＝那一轮没有收尾（进程被杀、机器崩溃）。`runs()` 只看
    `.json`，所以进行中的一轮不进日投影。"""

    def __init__(self, day_dir: Path) -> None:
        self._runs_dir = Path(day_dir) / "research-runs"

    def _path(self, run: dict) -> Path:
        idempotency_key = str(run.get("idempotency_key", "")).strip()
        if not idempotency_key:
            raise ValueError("research run idempotency_key is required")
        digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        return self._runs_dir / f"{digest}.json"

    def append(self, run: dict) -> dict:
        path = self._path(run)
        if path.exists():
            stored = json.loads(path.read_text(encoding="utf-8"))
        else:
            _atomic_json_write(path, run)
            stored = dict(run)
        path.with_suffix(".partial").unlink(missing_ok=True)
        return stored

    def save_partial(self, run: dict) -> None:
        _atomic_json_write(self._path(run).with_suffix(".partial"), run, durable=True)

    def partials(self) -> list[dict]:
        """没收尾的那几轮。只在拿着当日锁时读：拿到锁说明没有别的轮在跑。"""
        rows = [row for row in map(read_json, self._runs_dir.glob("*.partial")) if row]
        return sorted(rows, key=lambda row: (row["started_at"], row["run_id"]))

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
