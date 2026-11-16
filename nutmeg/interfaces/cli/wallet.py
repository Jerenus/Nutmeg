"""`nutmeg wallet snapshot|status`：500 app 余额快照与对账（类 Super-agent S3，2026-11-17）。

只记录、只提示：快照只追加 `<data_dir>/wallet/snapshots.jsonl`，对账只读，差额不改任何账。
口径见 `nutmeg.agent.wallet`。
"""
from __future__ import annotations

from pathlib import Path

import nutmeg.interfaces.cli as _cli

wallet_app = _cli.typer.Typer(help="钱包：500 app 余额快照与对账（只记录、只提示，不动任何账）")
_cli.app.add_typer(wallet_app, name="wallet")
_DATA_DIR = _cli.typer.Option(Path(".nutmeg-data"), "--data-dir")
_BALANCE = _cli.typer.Option(..., "--balance", help="500 app 此刻余额（元）")
_NOTE = _cli.typer.Option("", "--note", help="一句备注，如「刚充值 ¥500」")
_AT = _cli.typer.Option(None, "--at",
                        help="快照时刻（ISO，补记用）；缺省＝此刻（北京时间）。"
                             "补记只算 at 之前买的票；at 之后才结掉的票补记还原不了，"
                             "下次对账可能差出它的派奖")


def _fail(error: object) -> None:
    _cli.typer.echo(f"wallet error: {error}")
    raise _cli.typer.Exit(code=2)


@wallet_app.command("snapshot")
def wallet_snapshot(balance: float = _BALANCE, note: str = _NOTE, at: str | None = _AT,
                    data_dir: Path = _DATA_DIR) -> None:
    """记一次余额快照（同时记下此刻账上的实购票与待结票）。"""
    from nutmeg.agent.wallet import snapshot, stamp_label

    try:
        row = snapshot(data_dir, balance, at=at, note=note)
    except ValueError as error:
        _fail(error)
    _cli.typer.echo(f"已记 {stamp_label(row['at'])} 余额 ¥{row['balance']:,.2f}"
                    f"（账上实购 {len(row['known'])} 张，待结 {len(row['pending'])} 张）")


@wallet_app.command("status")
def wallet_status(data_dir: Path = _DATA_DIR) -> None:
    """最近快照、两次快照的对账、此刻应有余额、本月泳道表。只读。"""
    from datetime import datetime

    from nutmeg.agent.wallet import lane_line, stamp_label, status
    from nutmeg.decision.account import lane_ledger
    from nutmeg.decision.bj_time import BJ

    state = status(data_dir)
    latest = state["latest"]
    if latest is None:
        _cli.typer.echo("还没报过余额：nutmeg wallet snapshot --balance <元>")
    else:
        _cli.typer.echo(f"最近快照 {latest['at'][:16].replace('T', ' ')} "
                        f"余额 ¥{latest['balance']:,.2f}"
                        + (f"（{latest['note']}）" if latest.get("note") else ""))
        check = state["check"]
        if check:
            mark = "✓" if check["ok"] else "⚠️对不上"
            _cli.typer.echo(
                f"对账 {stamp_label(check['from'])} → {stamp_label(check['to'])}："
                f"应有 ¥{check['expected']:,.2f}（新买 ¥{check['stakes']:,.2f}、"
                f"派奖 ¥{check['payouts']:,.2f}）实报 ¥{check['balance']:,.2f} "
                f"差 {check['diff']:+,.2f} {mark}")
            if not check["ok"]:
                _cli.typer.echo(
                    f"  新登记：{' '.join(check['new']) or '无'}；"
                    f"结掉：{' '.join(check['settled']) or '无'}"
                    + (f"；备注：{check['note']}" if check["note"] else "")
                    + "（补登、派奖在途、扣税、充值 / 提现都会造成差额；只提示，不改账）")
        now = state["now"]
        _cli.typer.echo(f"此刻应有 ¥{now['expected']:,.2f}（之后新买 ¥{now['stakes']:,.2f}、"
                        f"派奖 ¥{now['payouts']:,.2f}）")
    month = datetime.now(BJ).strftime("%Y-%m")
    _cli.typer.echo(f"本月泳道：{lane_line(lane_ledger(data_dir, month))}")
