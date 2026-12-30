"""6 场半全场 CLI：在售期取数（`--save` 只写 `<data>/bqc/issues/`）。

登记走 `betslip register`，结算走 `retro encode --bqc-issue`。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import nutmeg.interfaces.cli as _cli

bqc_app = _cli.typer.Typer(help="半全场：在售期取数（不下注、不进净值）")
_cli.app.add_typer(bqc_app, name="bqc")

_DATA_DIR = _cli.typer.Option(Path(".nutmeg-data"), "--data-dir")
_JSON = _cli.typer.Option(False, "--json", help="输出 JSON")
_SAVE = _cli.typer.Option(
    False, "--save", help="存成 bqc/issues/<期>.json（登记归期与标自由票要读）")


@bqc_app.callback()
def _bqc_root() -> None:
    """只有一个子命令时也保留 `nutmeg bqc insale` 这一层。"""


@bqc_app.command("insale")
def insale(data_dir: Path = _DATA_DIR, as_json: bool = _JSON, save: bool = _SAVE) -> None:
    """当前在售期：期号、六场对阵与开球、停售时刻。"""
    from nutmeg.decision import bqc_insale
    from nutmeg.decision.bj_time import BJ

    page = bqc_insale.fetch(now=datetime.now(BJ))
    _cli.typer.echo(json.dumps(page, ensure_ascii=False, indent=1) if as_json
                    else bqc_insale.render(page))
    if page is None:
        raise _cli.typer.Exit(code=1)
    if save:
        path = bqc_insale.save(data_dir, page)
        _cli.typer.echo(f"已存 {path}", err=as_json)
