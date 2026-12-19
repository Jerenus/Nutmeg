"""DecisionStore — 本体对象的唯一持久层(append-only JSONL,幂等 upsert-by-id)。

演进 judge_ledger 的整批替换幂等纪律(load→剔除同键→重写)。每类型一个文件。
不懂业务:只认对象有 .id / .to_dict / .from_dict。规模 1 万+ 再议 SQLite。
"""
from __future__ import annotations

import contextlib
import functools
import json
import logging
import threading
from pathlib import Path

from nutmeg.decision.files import locked, write_text_atomic

logger = logging.getLogger(__name__)

_FILENAMES = {
    # v1 的 Match/Snapshot/Read/Factor/Ticket/Settlement/FactorVerdict 2026-10-08 退役；
    # 只剩实体画像（decision-profile / 实体同步 / 别名审计 / 前提卡在用）
    "Team": "teams.jsonl",
    "League": "leagues.jsonl",
}


LOCK_NAME = ".decision-store"
"""画像库的写锁（`<store>/.decision-store.lock`，2026-12-19）：球队与联赛两个文件共用一把。
此前 `upsert` 整份读出、整份重写、不拿锁、也不是原子写——研究回写、终审会话手工取代、批量写入、
赛后画像同时写时，后写的会盖掉先写的那支队，读者还可能读到写了一半的文件。"""

_DEPTH = threading.local()


class DecisionStore:
    def __init__(self, base_dir) -> None:
        self.base = Path(base_dir)

    @contextlib.contextmanager
    def lock(self):
        """读-改-写整段拿画像库的写锁（与记分牌 `update_scoreboard` 同一做法：`files.locked`）。
        同一线程里可以嵌套（外层拿到文件锁，内层只计数），所以写入函数外面再套一层不会自己等自己。"""
        key = str(self.base.resolve())
        held = getattr(_DEPTH, "held", None)
        if held is None:
            held = _DEPTH.held = {}
        if held.get(key):
            held[key] += 1
            try:
                yield
            finally:
                held[key] -= 1
            return
        with locked(self.base / LOCK_NAME):
            held[key] = 1
            try:
                yield
            finally:
                held[key] = 0

    def _path(self, cls) -> Path:
        return self.base / _FILENAMES[cls.__name__]

    def load(self, cls) -> list:
        path = self._path(cls)
        if not path.exists():
            return []
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                out.append(cls.from_dict(json.loads(line)))
            except (json.JSONDecodeError, TypeError, KeyError):
                logger.warning("decision store 损坏行已跳过: %r", line[:80])
        return out

    def get(self, cls, obj_id: str):
        for obj in self.load(cls):
            if obj.id == obj_id:
                return obj
        return None

    def upsert(self, obj) -> None:
        """锁内重读、替换这一个对象、原子写回（临时文件 + `os.replace`，不留半截文件）。"""
        cls = type(obj)
        with self.lock():
            kept = [o for o in self.load(cls) if o.id != obj.id]
            kept.append(obj)
            write_text_atomic(self._path(cls), "".join(
                json.dumps(o.to_dict(), ensure_ascii=False) + "\n" for o in kept))


def writes(fn):
    """画像写入函数的装饰器：从读实体到写回整段在 `store.lock()` 里（第一个参数或 `store=` 是
    DecisionStore）。没有它，两个写手先后读到同一支队的旧笔记，后写的把先写的那条冲掉。"""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        store = kwargs.get("store", args[0] if args else None)
        if not isinstance(store, DecisionStore):
            return fn(*args, **kwargs)
        with store.lock():
            return fn(*args, **kwargs)
    return wrapper
