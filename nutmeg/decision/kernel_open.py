"""决策层打开本体内核的入口。

读路径用 `open_kernel(data_dir, readonly=True)`：库不存在就抛 `KernelMissing`（不建空库），
库存在就不跑迁移——读一页月报、一张实验看板不该顺手在当前数据根建库或改库结构
（2026-11-23：工作区里跑一遍现役链路，当前目录平白多出一个空的 ontology.db）。
写路径（登记、结账、判决）照旧 `readonly=False`：建目录并跑迁移。
"""
from __future__ import annotations

from pathlib import Path


class KernelMissing(FileNotFoundError):
    """数据根下还没有内核库。读路径把它当「没有内容」处理，不替调用方建库。"""


def open_kernel(data_dir: Path | str, *, readonly: bool = False):
    from nutmeg.config.settings import AppSettings
    from nutmeg.ontology import build_ontology_kernel
    from nutmeg.ontology.paths import OntologyPaths

    root = Path(data_dir).expanduser().resolve()
    database = OntologyPaths.from_data_dir(root).database
    if readonly and not database.exists():
        if database.parent.exists() and not database.parent.is_dir():
            # 路径被别的东西占着：这是「读不出」，不是「还没有」
            raise NotADirectoryError(f"内核目录不是目录：{database.parent}")
        raise KernelMissing(f"内核库不存在：{root}")
    kernel = build_ontology_kernel(AppSettings(data_dir=root))
    if not readonly:
        kernel.initialize()
    return kernel
