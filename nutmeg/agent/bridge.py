"""内核 outbox → 事件账（类 Super-agent S1，2026-11-17）。

内核每个动作提交时写一条 outbox（带递增序号，`ontology/repository/outbox.py`），此前没有消费者。
这里只挑业务上有意义的几类动作转成事件；游标记在事件账的 cursors 表（消费者 `kernel-outbox`）。

只读内核：不走工作单元（那会拿写租约），不调 `kernel.initialize()`（那会跑迁移），库不存在就不建；
第一次跑从当前最新序号开始，不回灌历史；历史回放（`historical_replay`）的动作不转。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.agent import events

CONSUMER = "kernel-outbox"
MAP = {"rsi_grade_experiment": "rsi.grade", "rsi_record_verdict": "rsi.verdict",
       "rsi_approve_deployment": "rsi.deployment", "commit_forecast": "read.committed",
       "draft_forecast": "read.drafted", "record_outcome": "match.result"}
_KEEP = ("exp_id", "board_key", "match_id", "score_90", "decision", "mode", "stratum", "n_cum")


def thread_for(request: dict) -> str:
    if request.get("exp_id"):
        return f"exp:{request['exp_id']}"
    if request.get("board_key"):
        return str(request["board_key"])
    if request.get("match_id"):
        return f"match:{request['match_id']}"
    return "ops"


def _bj(value) -> str | None:
    """内核 outbox 的时刻是 UTC；事件账一律北京时间（时间线按字串排、按日切）。"""
    from nutmeg.decision.bj_time import bj_iso

    try:
        return bj_iso(value) if value else None
    except ValueError:
        return None


def sync(data_dir, *, limit: int = 2000, max_batches: int = 50) -> int:
    """把新提交的内核动作转进事件账（一批 `limit` 条，积压时连读 `max_batches` 批）。

    返回这次新记了几条（去重键已在的不算）。"""
    from nutmeg.ontology.paths import OntologyPaths
    from nutmeg.ontology.repository.actions import ActionRepository
    from nutmeg.ontology.repository.connection import build_ontology_engine
    from nutmeg.ontology.repository.outbox import OutboxRepository

    root = Path(data_dir)
    database = OntologyPaths.from_data_dir(root).database
    if not database.exists():
        return 0
    start = events.cursor(root, CONSUMER)
    engine = build_ontology_engine(database)
    converted = 0
    try:
        with engine.connect() as conn:
            outbox = OutboxRepository(conn)
            if start is None:
                events.advance(root, CONSUMER, outbox.latest_sequence())
                return 0
            actions = ActionRepository(conn)
            for _ in range(max_batches):
                rows = outbox.after(start, limit=limit)
                if not rows:
                    break
                for row in rows:
                    payload = row.payload or {}
                    topic = MAP.get(str(payload.get("action_type")))
                    if (topic is None or row.topic != "action.committed"
                            or payload.get("historical_replay")):
                        continue
                    request = actions.request_payload(row.action_id) or {}
                    added = events.append(
                        root, topic, thread_for(request),
                        {"action_type": payload.get("action_type"),
                         **{k: request[k] for k in _KEEP if k in request}},
                        source="kernel", dedupe_key=f"outbox:{row.event_id}",
                        occurred_at=_bj(row.occurred_at))
                    converted += added is not None
                start = rows[-1].sequence
                events.advance(root, CONSUMER, start)
                if len(rows) < limit:
                    break
    finally:
        engine.dispose()
    return converted
