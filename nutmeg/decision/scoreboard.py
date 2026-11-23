"""记分牌（`.nutmeg-data/scoreboard.json`，战绩的单一事实源）的写入口。"""
from __future__ import annotations

import json
from pathlib import Path

from nutmeg.decision.files import locked, read_json, write_text_atomic


def update_scoreboard(path: Path, mutate) -> dict:
    """记分牌读-改-写的唯一入口（2026-11-23）：整段拿锁、重读现文件、原子写回。
    写手有每日结算（09:45 / 15:45 自动）、足彩与进球彩记账、期前定额；此前各自整份读改写，
    时间重叠时后写的会盖掉先写的那一期。`mutate(sb)` 就地改，改完的整份返回。"""
    with locked(path):
        sb = read_json(path, {}) or {}
        mutate(sb)
        write_text_atomic(path, json.dumps(sb, ensure_ascii=False, indent=1))
    return sb
