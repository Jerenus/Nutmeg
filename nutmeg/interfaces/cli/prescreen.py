"""`nutmeg rsi prescreen fetch|run|ledger`：标准化预筛跑器（2026-11-16）。

逻辑全在 `nutmeg.decision.prescreen`，这里只是命令行。"""
from __future__ import annotations

import json
from pathlib import Path

import typer

prescreen_app = typer.Typer(help="标准化预筛：固定样本表 + 冻结切分 + 同档对照 + 试验账")

_FD_ROOT = typer.Option(Path(".nutmeg-data/external/football-data"), "--fd-root")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")
_LEDGER = typer.Option(Path("experiments/prescreen/trials.jsonl"), "--ledger")


@prescreen_app.command("fetch")
def fetch(fd_root: Path = _FD_ROOT) -> None:
    """下载 football-data 主表（冻结切分里的赛季 × 22 个联赛）到本地，已有的跳过。
    数据只在本机做个人研究，不进 git、不转发；顺序下载、每个文件间隔半秒。"""
    import time

    from nutmeg.data.http import get_text
    from nutmeg.decision.prescreen import FD_DEV, FD_DIVS, FD_HOLDOUT, FD_URL

    got = skipped = failed = 0
    for season in sorted(FD_DEV | FD_HOLDOUT):
        for div in FD_DIVS:
            path = fd_root / season / f"{div}.csv"
            if path.exists() and path.stat().st_size > 1024:
                skipped += 1
                continue
            try:
                text = get_text(FD_URL.format(season=season, div=div),
                                encodings=("utf-8-sig", "latin-1"), errors="replace",
                                timeout=40.0)
            except Exception as exc:  # noqa: BLE001 —— 单个文件失败只记下，接着下
                failed += 1
                typer.echo(f"  ⚠️ {season}/{div}：{type(exc).__name__}")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            got += 1
            time.sleep(0.5)
    typer.echo(f"football-data：新下 {got}、已有 {skipped}、失败 {failed} → {fd_root}")


def _cells(table: str, fd_root: Path, data_dir: Path):
    from nutmeg.decision.prescreen import fd_cells, jc_cells

    if table == "fd":
        cells = fd_cells(fd_root)
        if not cells:
            typer.echo(f"{fd_root} 下没有数据：先跑 `nutmeg rsi prescreen fetch`")
            raise typer.Exit(1)
        return cells
    if table == "jc":
        return jc_cells(data_dir)
    typer.echo("--table 只许 fd / jc")
    raise typer.Exit(2)


def _line(name: str, part: dict | None) -> str:
    if not part:
        return f"  {name}：未揭（开发段没过 z≥2，留出段不看、不进族）"
    if not part["n"]:
        return f"  {name}：没有选中的格"
    return (f"  {name}：n={part['n']}（{part['clusters']} 簇）超额 {part['excess_pp']:+.2f}pp "
            f"{part['ci']}，生残差 {part['raw_pp']:+.2f}pp，z={part['z']:+.2f}")


@prescreen_app.command("run")
def run_cmd(factor: str = typer.Option(..., "--factor",
                                       help='规则语言 JSON，如 {"field":"face","op":"==","v":"1"}'),
            direction: str = typer.Option(..., "--direction", help="声明方向 pos / neg"),
            table: str = typer.Option("fd", "--table", help="fd（外部）/ jc（竞彩终盘）"),
            trial_id: str = typer.Option(..., "--id", help="给这个试验起个名字"),
            fd_root: Path = _FD_ROOT, data_dir: Path = _DATA_DIR,
            ledger: Path = _LEDGER) -> None:
    """跑一个因子：开发段 z≥2 才揭留出段；每跑一次记进试验账；揭了留出段就给出
    `external_prescreen` 块（原样贴进登记原件）。"""
    from nutmeg.decision.prescreen import append_trial, family, run

    try:
        node = json.loads(factor)
        from nutmeg.decision.prescreen import read_trials, trial_hash

        digest = trial_hash(table, node, direction)
        batch = data_dir / "rsi" / "nominate" / "trials.jsonl"
        if any(r.get("hash") == digest and r.get("revealed") for r in read_trials(batch)):
            typer.echo(f"批量账已揭过这个因子（{digest}）的留出段：手工重跑等于换族洗白，拒跑")
            raise typer.Exit(2)
        result = run(node, _cells(table, fd_root, data_dir), direction=direction, table=table,
                     trial_id=trial_id)
    except ValueError as exc:
        typer.echo(f"因子不合法：{exc}")
        raise typer.Exit(2) from exc
    append_trial(ledger, result)
    typer.echo(f"{trial_id}（{table}，试验 {result['hash']}，声明方向 {direction}）"
               f" 样本 开发 {result['pool']['dev']} 场 / 留出 {result['pool']['holdout']} 场")
    typer.echo(_line("开发段", result["dev"]))
    typer.echo(_line("留出段", result["holdout"]))
    fam = family(ledger)
    mine = next((r for r in fam["rows"] if r["hash"] == result["hash"]), None)
    typer.echo(f"  族：试过 {fam['tries']} 个因子、揭过留出段 {fam['revealed']} 个；"
               + (f"本试验 BH（q={fam['q']}）{'过' if mine['bh_pass'] else '不过'}"
                  if mine else "本试验未进族"))
    if "external_prescreen" in result:
        typer.echo("  external_prescreen（贴进登记原件；登记还要 n≥5000 且区间不含 0）：")
        typer.echo("  " + json.dumps(result["external_prescreen"], ensure_ascii=False))


@prescreen_app.command("ledger")
def ledger_cmd(ledger: Path = _LEDGER) -> None:
    """试验账：试过几个因子、揭过几次留出段、哪些过族级校正。"""
    from nutmeg.decision.prescreen import family

    fam = family(ledger)
    typer.echo(f"试验账 {ledger}：试过 {fam['tries']} 个因子，揭过留出段 {fam['revealed']} 个，"
               f"BH q={fam['q']}")
    for row in sorted(fam["rows"], key=lambda r: r["p_one"]):
        typer.echo(f"  {'✓' if row['bh_pass'] else '·'} {row['id']}（{row['hash']}）"
                   f"超额 {row['excess_pp']:+.2f}pp p={row['p_one']}")
