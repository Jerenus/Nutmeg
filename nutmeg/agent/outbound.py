"""路由与看门狗的对外推送（2026-11-19）：只对生产数据根发。

此前 `router.push` / `watchdog.push` 只把通知账指到 `--data-dir`，机器人口令照旧从设置里取——
对生产数据的沙盒副本跑一轮 `agent run` / `agent watchdog`，副本账里没有的键会真的发给 Jun。

判据（唯一一处）：`--data-dir` 解析后等于 `settings.production_data_dir`
（默认＝代码所在仓库的 `.nutmeg-data`，可用 `NUTMEG_PRODUCTION_DATA_DIR` 明写）。
没明写、而仓库的 `.nutmeg-data` 是软链时不算生产——verify 配方在工作区里把它链到沙盒。
生产数据若真要放在软链后面，就明写 `NUTMEG_PRODUCTION_DATA_DIR`。
不是生产根 → 不调 `notify`、不碰通知账，回 `"sandbox"`（调用方按「不用再推」处理）。
"""
from __future__ import annotations

from pathlib import Path

REPO_DATA = Path(__file__).resolve().parents[2] / ".nutmeg-data"
SANDBOX = "sandbox"


def _production_root() -> tuple[Path, bool]:
    """(生产数据根, 是不是明写的)。"""
    from nutmeg.config.settings import AppSettings

    settings = AppSettings()
    return (settings.production_data_dir.resolve(),
            "production_data_dir" in settings.model_fields_set)


def is_production(data_dir) -> bool:
    root, explicit = _production_root()
    if not explicit and REPO_DATA.is_symlink():
        return False
    return Path(data_dir).resolve() == root


def push(kind: str, key: str, text: str, data_dir) -> str:
    """推一条（经通知账：同一键只推一次，失败的下一次同键再试）。返回通知账的结局。"""
    if not is_production(data_dir):
        return SANDBOX
    from nutmeg.notifications.notify import notify

    return notify(kind, key, key, text,
                  ledger=Path(data_dir) / "notifications" / "ledger.jsonl").status
