"""球队损耗台账 CLI（2026-10-09）。

设计稿：docs/superpowers/specs/2026-10-09-team-load-ledger-design.md。

只展示、只记账：台账不进 belief、不进票面；F16 前瞻实证之前不给任何权重。"""
from __future__ import annotations

from pathlib import Path

import typer

import nutmeg.interfaces.cli as _cli
from nutmeg.decision.bj_time import today_bj

_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")
load_app = typer.Typer(help="球队损耗台账（休息天数 / 14 天场数 / 下一场 / 长歇 + rubric 伤停）")
_cli.app.add_typer(load_app, name="load")


@load_app.command("ledger")
def ledger(
    day: str | None = typer.Option(None, "--day", help="竞彩当日板 + 当天截止的足彩期次"),
    issue: str | None = typer.Option(None, "--issue", help="只算这一期足彩"),
    write: bool = typer.Option(False, "--write", help="落盘（已开球的行保留原样）"),
    data_dir: Path = _DATA_DIR,
) -> None:
    """逐场列出两队损耗；不加 --write 只预览。"""
    from nutmeg.decision.team_load import (
        brief_cell,
        build_index,
        jczq_ledger_rows,
        now_bj,
        write_day_ledgers,
        write_zucai_ledger,
        zucai_ledger_rows,
    )
    from nutmeg.decision.zucai_identity import closing_issues

    if not day and not issue:
        raise typer.BadParameter("需要 --day 或 --issue")
    now = now_bj()
    index = build_index(data_dir)
    boards: list[tuple[str, dict]] = []
    if issue:
        boards.append((f"足彩 {issue}", zucai_ledger_rows(data_dir, issue, now=now, index=index)))
    else:
        boards.append((f"竞彩 {day}", jczq_ledger_rows(data_dir, day, now=now, index=index)))
        for closing, _doc in closing_issues(Path(data_dir) / "zucai", day):
            boards.append((f"足彩 {closing}",
                           zucai_ledger_rows(data_dir, closing, now=now, index=index)))
    for label, rows in boards:
        typer.echo(f"## {label}：{len(rows)} 场" + ("" if write else "（预览，不落盘）"))
        for k, row in sorted(rows.items(), key=lambda kv: (len(kv[0]), kv[0])):
            typer.echo(f"  {k:>6} {row['home']}-{row['away']}  {brief_cell(row)}")
    if write:
        if issue:
            path = write_zucai_ledger(data_dir, issue, now=now, index=index)
            typer.echo(f"→ {path}" if path else "（无期次文件，未写）")
        else:
            out = write_day_ledgers(data_dir, day, now=now, index=index)
            for path in [out["jczq"], *out["zucai"].values()]:
                if path:
                    typer.echo(f"→ {path}")


@load_app.command("fetch-schedule")
def fetch_schedule_cmd(
    day: str | None = typer.Option(None, "--day", help="UTC 日期 YYYY-MM-DD，默认今天"),
    back: int = typer.Option(1, "--back", help="往前几天（免费档只到 today-1）"),
    ahead: int = typer.Option(1, "--ahead", help="往后几天（免费档只到 today+1）"),
    next_days: int = typer.Option(10, "--next-days",
                                  help="另取未来几天的 ESPN 赛程填「下一场」；0＝不取，"
                                       "给了过去的 --day 也不取（不回填）"),
    data_dir: Path = _DATA_DIR,
) -> None:
    """API-Football 全联赛日程按日落盘 `schedule/apifootball/<日>.json`，
    补台账覆盖（2026-10-24）。"""
    from datetime import date, timedelta

    from nutmeg.decision.team_load import fetch_schedule

    base = date.fromisoformat(day) if day else today_bj()
    if next_days > 0 and base == today_bj():
        from nutmeg.decision.team_next import fetch_ahead

        try:
            typer.echo(fetch_ahead(data_dir, base, next_days)["line"])
        except Exception as exc:  # noqa: BLE001 —— 附加的一段，出错不挡原来的日程
            typer.echo(f"下一场赛程没取成：{exc!r}"[:200])
    days = [base + timedelta(days=i) for i in range(-back, ahead + 1)]
    out = fetch_schedule(data_dir, days)
    if out.get("skipped"):
        typer.echo(f"跳过：{out['skipped']}")
        raise typer.Exit(0)
    for d, (path, n) in out["written"].items():
        typer.echo(f"{d}: {n} 场 → {path}")
    for d, err in (out.get("errors") or {}).items():
        typer.echo(f"{d}: ✗ {err}")


@load_app.command("schedule-check")
def schedule_check_cmd(
    day: str | None = typer.Option(
        None, "--day", help="竞彩当日研究（jczq/daily/<日>/research-*.json）"),
    issue: str | None = typer.Option(
        None, "--issue", help="足彩一期 14 场的研究（与分析包同一定位）"),
    data_dir: Path = _DATA_DIR,
) -> None:
    """赛程必答两项（上一场、轮换窗口）每场答了没有——只读（2026-12-15 Jun「让研究每场必答
    轮换和上一场」）。答了 / 查不到（明说了）/ 旧写法（12-15 前的字符串）/ 没答；
    没研究的场写「无研究」。"""
    import glob
    import json

    from nutmeg.decision.fatigue_upset import load_inputs, schedule_answers

    if not day and not issue:
        raise typer.BadParameter("需要 --day 或 --issue")
    docs: dict[str, dict | None] = {}
    if issue:
        nos = [str(n) for n in range(1, 15)]
        _, studies = load_inputs(data_dir, issue, nos)
        docs = {no: studies.get(no) for no in nos}
    else:
        pattern = str(Path(data_dir) / "jczq" / "daily" / day / "research-*.json")
        for path in sorted(glob.glob(pattern)):
            name = Path(path).name
            if name.endswith(".rejected.json") or name.startswith("research-run"):
                continue
            try:
                key = name[len("research-"):-len(".json")]
                docs[key] = json.loads(Path(path).read_text("utf-8"))
            except (OSError, ValueError):
                docs[name] = None
    cols = ("home_prev", "away_prev", "home_rotation", "away_rotation")
    tally = {c: {} for c in cols}
    typer.echo("场 | " + " | ".join(cols))
    for no, doc in docs.items():
        if not isinstance(doc, dict):
            typer.echo(f"{no} | 无研究")
            continue
        got = schedule_answers(doc)
        for c in cols:
            tally[c][got[c]] = tally[c].get(got[c], 0) + 1
        typer.echo(f"{no} | " + " | ".join(got[c] for c in cols))
    for c in cols:
        typer.echo(f"{c}: " + "，".join(f"{k} {v}" for k, v in sorted(tally[c].items())))
    from nutmeg.decision.team_load import unrecognised

    # 台账认队（2026-12-15 Jun「球队别名表补上」）：认不出的队台账接不上英文日程，休息天数会缺
    missing = unrecognised(Path(data_dir), day=day, issue=issue)
    typer.echo("台账认不出的队：" + ("、".join(missing) if missing else "无"))
