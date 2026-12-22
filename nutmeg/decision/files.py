"""文件读写的唯一实现：宽容读 JSON（2026-10-08 第二轮瘦身 B5；此前十余个模块各写一个
`_read_json`）、原子写与读改写锁（2026-11-23 项目升级；此前七个模块各写一份「临时文件 +
os.replace」，记分牌、期计数账、官方开奖与奖金缓存则是直接 `write_text`）。"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path


def read_json(path, default=None):
    """JSON 文件 → 对象；缺失 / 读不了 / 不是合法 JSON → `default`（不抛）。

    需要把缺失报出来的地方（当日报告的「缺席的输入」）自己判断，不用这个。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _fsync(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_text_atomic(path, text: str, *, durable: bool = False) -> None:
    """整文件重写：同目录临时文件 + `os.replace`。写到一半被打断，旧文件原样、不留半截。
    临时文件名每次不同，两个写手同时写也不会互相截断（谁后 replace 谁生效；要保住
    读-改-写就再套 `locked`）。写出的字节由调用方给的 `text` 决定，本函数不加不减。
    `durable`：换名前后各 fsync 一次——机器断电 / 内核崩溃也不丢、不留空文件（研究原件用，
    2026-12-22；进程被杀不需要它）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        if durable:
            _fsync(temporary)
        os.replace(temporary, path)
        if durable:
            _fsync(path.parent)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


@contextlib.contextmanager
def locked(path) -> Iterator[None]:
    """读-改-写整段加文件锁：同一份文件有几个写手时（记分牌：每日结算、足彩记账、期前定额），
    时间重叠会让后写的覆盖先写的。锁文件放在目标旁边（`<名>.lock`），不进 git。
    同一进程里对同一文件不要嵌套拿锁（flock 按打开的文件描述符算，会自己等自己）。"""
    lock = Path(path).with_name(Path(path).name + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
