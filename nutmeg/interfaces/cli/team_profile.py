"""单队联网研究 CLI（2026-12-22）：`decision-profile-team-research`。"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import typer

import nutmeg.interfaces.cli as _cli
from nutmeg.decision.bj_time import today_bj

_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")
_TEAM = typer.Option([], "--team", help="team_id（可重复）")
_LEAGUE = typer.Option([], "--league", help="league_id（可重复），如 eng-premier")
_FILE = typer.Option(None, "--teams-file", help="名单文件：每行一个 team_id 或队名，# 开头是注释")
_PLISTS = typer.Option(Path("ops/launchd"), "--job-defs", help="定时作业定义目录（算避让时段）")


def _select(teams: dict, *, ids: list[str], leagues: list[str], names: Path | None,
            all_common: bool) -> list[tuple]:
    from nutmeg.decision.entities import load_team_alias_table, resolve_team
    from nutmeg.decision.team_profile_research import DUPLICATES, LEAGUES

    wanted = list(ids)
    if names is not None:
        table = load_team_alias_table()
        for line in names.read_text(encoding="utf-8").splitlines():
            name = line.split("#")[0].strip()
            if name:
                wanted.append(name if name in teams else resolve_team(name, table) or name)
    for league in [*leagues, *(LEAGUES if all_common else ())]:
        wanted += [t.id for t in teams.values() if league in t.competition_ids]
    out = []
    for team_id in dict.fromkeys(wanted):
        if team_id not in teams:
            typer.echo(f"  ？{team_id} 不在画像库")
        elif team_id in DUPLICATES:
            typer.echo(f"  －{team_id} 不研究：{DUPLICATES[team_id]}")
        else:
            team = teams[team_id]
            league = next((LEAGUES[c] for c in team.competition_ids if c in LEAGUES),
                          "、".join(team.competition_ids) or "未知")
            out.append((team, league))
    return out


def _show(plan: dict, *, verb: str, verbose: bool) -> None:
    typer.echo(f"  {plan['team_id']}：{verb} {len(plan['notes'])} 条"
               f"（内容没变 {plan['unchanged']}）｜不再进提示的旧笔记 {len(plan['superseded'])} 条"
               f"｜校验拒收 {len(plan['rejected'])} 条")
    for line in plan["skipped"]:
        typer.echo(f"    ⚠️{line}")
    for line in plan["inactive"]:
        typer.echo(f"    ⚠️写入但不进提示 {line}")
    if not verbose:
        return
    for note in plan["notes"]:
        typer.echo(f"    [{note['key']}]（{note['at']}）{note['note']}\n"
                   f"      证据 {note['evidence']}")
    for row in plan["superseded"]:
        typer.echo(f"    ↺ {row['key']}（{row['at']}）{row['reason']}")
    for row in plan["rejected"]:
        typer.echo(f"    ✗ {row['slot']}：{row['reason']}｜{row['text']}")
    for row in plan["missing"]:
        typer.echo(f"    缺 {row.get('slot')}：{row.get('tried')}")
    for row in plan["outdated"]:
        typer.echo(f"    ？旧笔记可能不成立 {row.get('key')}：{row.get('why')} {row.get('url')}")


@_cli.app.command("decision-profile-team-research")
def decision_profile_team_research(
    data_dir: Path = _DATA_DIR,
    team: list[str] = _TEAM,
    league: list[str] = _LEAGUE,
    teams_file: Path | None = _FILE,
    all_common: bool = typer.Option(False, "--all-common", help="足彩常见的九个国内联赛"),
    batch: str = typer.Option("", "--batch", help="批次名（成品、日志、花费按批次记；默认年-月）"),
    research: bool = typer.Option(
        False, "--research", help="真开联网会话（花额度）；不给＝只看已有成品"),
    apply: bool = typer.Option(False, "--apply", help="真写画像库；不给＝只预演"),
    redo: bool = typer.Option(False, "--redo", help="已有成品的队也重新研究"),
    concurrency: int = typer.Option(2, "--concurrency", min=1, max=4),
    max_usd: float = typer.Option(250.0, "--max-usd", help="本批次累计折算花费停线"),
    max_week_pct: int = typer.Option(88, "--max-week-pct", help="任一条七天额度的停线（百分比）"),
    effort: str = typer.Option("high", "--effort"),
    today: str = typer.Option("", "--date", help="研究日期 YYYY-MM-DD（默认北京今天）"),
    job_defs: Path = _PLISTS,
    verbose: bool = typer.Option(False, "--verbose", "-v", help="打印笔记、取代与拒收全文"),
) -> None:
    """单队联网研究：每队一次会话，更新常设画像（主帅、体系、打法、强弱项、主客场、目标、阵容变化）
    和当前状态（伤停、轮换、冬窗、赛程负担），取代季前写的体系、名单连续性、夏窗、主帅笔记。

    默认什么都不花、什么都不写：只列哪些队有成品、写进去会怎样。`--research` 开会话，
    `--apply` 写库，两个一起给就是做完一队写一队。已有成品的队不重跑；
    同内容重复写跳过。写库前自动备份。"""
    from nutmeg.decision import team_profile_research as tpr
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.profile_notes import backup_store
    from nutmeg.decision.research_sources import fetch_pages
    from nutmeg.decision.store import DecisionStore

    day = date.fromisoformat(today) if today else date.fromisoformat(str(today_bj())[:10])
    store = DecisionStore(Path(data_dir) / "jczq" / "decision")
    teams = {t.id: t for t in store.load(Team)}
    chosen = _select(teams, ids=team, leagues=league, names=teams_file, all_common=all_common)
    if not chosen:
        typer.echo("❌ 没有要做的队：给 --team、--league、--teams-file 或 --all-common", err=True)
        raise typer.Exit(code=2)
    batch = batch or f"{day:%Y-%m}"
    root = tpr.batch_dir(data_dir, batch)
    products = {t.id: tpr.load_product(root, t.id) for t, _ in chosen}
    todo = [(t, lg) for t, lg in chosen if redo or products[t.id] is None]
    ready = [t for t, _ in chosen if t.id not in {x.id for x, _ in todo}]
    typer.echo(f"批次 {batch}：{len(chosen)} 队，已有成品 {len(ready)}，待研究 {len(todo)}；"
               f"本批次已花 ${tpr.spent_usd(root):.2f}（折算）")
    if apply and (ready or (research and todo)):
        typer.echo(f"画像库备份：{backup_store(store, Path(data_dir) / 'backups')}")
    written = 0

    def land(product: dict) -> None:
        nonlocal written
        if apply:
            plan = tpr.apply_team(store, product["team_id"], product, today=day)
            written += plan["written"]
            tpr.append_log(root, {
                "event": "apply", "team_id": product["team_id"], "written": plan["written"],
                "unchanged": plan["unchanged"], "rejected": len(plan["rejected"]),
                "superseded": [r["key"] for r in plan["superseded"]], "skipped": plan["skipped"]})
        else:
            plan = tpr.plan_team(store.get(Team, product["team_id"]), product, today=day)
        _show(plan, verb="写了" if apply else "会写", verbose=verbose)

    for entity in ready:
        land(products[entity.id])
    if not research:
        if todo:
            typer.echo("待研究（加 --research 才开会话）：" + "、".join(t.id for t, _ in todo))
        typer.echo(f"已写 {written} 条" if apply else "预演，没写")
        return
    report = tpr.run_batch(
        todo, root=root, concurrency=concurrency, max_usd=max_usd, max_week_pct=max_week_pct,
        times=tpr.job_times(job_defs), echo=typer.echo, on_done=land,
        research=lambda t, lg: tpr.research_team(t, league=lg, batch=batch, today=day,
                                                 effort=effort, pages=fetch_pages))
    typer.echo(f"研究完成 {len(report['done'])} 队，失败 {len(report['failed'])}，"
               f"没做 {len(report['left'])}；本批次累计 ${tpr.spent_usd(root):.2f}（折算）；"
               + (f"已写 {written} 条" if apply else "预演，没写"))
    for row in report["failed"]:
        typer.echo(f"  ✗ {row['team_id']}：{row['error']}")
    if report["stop"]:
        typer.echo(f"⛔ 停线：{report['stop']}；没做的："
                   + "、".join(r["team_id"] for r in report["left"]))
        raise typer.Exit(code=3)
    if report["failed"]:
        typer.echo(json.dumps({"failed": [r["team_id"] for r in report["failed"]]}))
        raise typer.Exit(code=1)
