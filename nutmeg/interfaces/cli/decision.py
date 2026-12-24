"""决策本体系统五动词 CLI(spec §3)。M0:sense 可 replay,余为骨架。

仿 cli/jczq.py 模式:@_cli.app.command 注册,由 cli/__init__ 底部 import 触发。
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import nutmeg.interfaces.cli as _cli
from nutmeg.decision.bj_time import today_bj
from nutmeg.decision.zucai_night import run_night_calibrate

# 含嵌套 Path() 构造的 Option 提到模块级单例(避 B008,仿 jczq.py 的
# JCZQ_OUTPUT_DIR_OPTION 惯例);行为与内联默认完全一致。
_OUTPUT_DIR_OPTION = _cli.typer.Option(Path(".nutmeg-data/jczq"), "--output-dir")
_READS_FILE_OPTION = _cli.typer.Option(..., "--reads-file", help="Read JSON 数组文件")
_ZUCAI_DIR_OPTION = _cli.typer.Option(
    Path(".nutmeg-data/zucai"), "--zucai-dir", help="zucai 源快照目录")
_AUDIT_DATA_DIR_OPTION = _cli.typer.Option(Path(".nutmeg-data"), "--data-dir")
_CLEANUP_SHOW_OPTION = _cli.typer.Option(
    [], "--show", help="逐条列出这些 team_id/league_id 的清单（可重复）")
_CLEANUP_BACKUP_OPTION = _cli.typer.Option(
    Path(".nutmeg-data/backups"), "--backup-dir", help="执行前备份 store 的目录")
_RECLASSIFY_OVERRIDES_OPTION = _cli.typer.Option(
    None, "--overrides", help="人审清单 JSON：[{id,key,family,kind,reason}]")
_RECLASSIFY_REPORT_OPTION = _cli.typer.Option(None, "--report", help="逐条清单写到这个 JSON")
_OPS_OPENCLAW_DB_OPTION = _cli.typer.Option(
    None, "--openclaw-db", help="OpenClaw sqlite；默认 ~/.openclaw/state/openclaw.sqlite")


@_cli.app.command("decision-read")
def decision_read(
    reads_file: Path = _READS_FILE_OPTION,
    output_dir: Path = _OUTPUT_DIR_OPTION,
) -> None:
    """决策本体 · 动词二:摄取 Claude 运行时产出的 Read(校验+提交内核)。"""
    from nutmeg.decision.ontology_adapter import run_decision_read_v2

    _cli.typer.echo(run_decision_read_v2(reads_file, output_dir))


def _issue_team_ids(zucai_dir: Path, issue: str) -> list[str]:
    """足彩一期 28 支队的 team_id；对不上画像库的逐个报出来。"""
    import json as _json

    from nutmeg.decision.entities import load_team_alias_table, resolve_team

    path = Path(zucai_dir) / f"{issue}-issue.json"
    if not path.exists():
        _cli.typer.echo(f"❌ 没有 {issue} 期的期次文件：{path}", err=True)
        raise _cli.typer.Exit(code=2)
    doc = _json.loads(path.read_text("utf-8"))
    table, ids = load_team_alias_table(), []
    for match in doc.get("matches") or []:
        for side in ("home_team", "away_team"):
            found = resolve_team(str(match.get(side) or ""), table)
            if found:
                ids.append(found)
            else:
                _cli.typer.echo(f"  ？队名对不上 store：{match.get(side)}")
    return ids


_ROSTER_TEAM_OPTION = _cli.typer.Option([], "--team", help="team_id（可重复）")


@_cli.app.command("decision-profile-roster-refresh")
def decision_profile_roster_refresh(
    output_dir: Path = _OUTPUT_DIR_OPTION,
    team: list[str] = _ROSTER_TEAM_OPTION,
    issue: str = _cli.typer.Option("", "--issue", help="足彩期号：刷新这一期 28 支队"),
    zucai_dir: Path = _ZUCAI_DIR_OPTION,
    season: int = _cli.typer.Option(2026, "--season", help="ESPN 赛季年（2026＝2026-27）"),
    today: str = _cli.typer.Option("", "--date", help="笔记日期 YYYY-MM-DD（默认北京今天）"),
    apply: bool = _cli.typer.Option(False, "--apply", help="真写画像库；不给＝只预演"),
    export_seed: bool = _cli.typer.Option(
        False, "--export-seed", help="写完把库回灌种子文件（同 entities-sync --write-seed）"),
) -> None:
    """按 ESPN 本季联赛名单写带日期的中轴、防线笔记，取代上一条同族笔记（2026-12-19）。

    只写事实（本季首发七成以上的人；上一条点名但首发不到四成、没出场或已不在名单的人），
    上一条写于 14 天内的不动。落库走 decision-profile --add-note 同一入口；不接定时任务。"""
    from nutmeg.decision.entities import export_entities_to_seed
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.roster_refresh import apply_plan, plan_team
    from nutmeg.decision.store import DecisionStore

    store = DecisionStore(Path(output_dir) / "decision")
    ids = [*team, *(_issue_team_ids(zucai_dir, issue) if issue else [])]
    if not ids:
        _cli.typer.echo("❌ 给 --team 或 --issue", err=True)
        raise _cli.typer.Exit(code=2)
    day = date.fromisoformat(today) if today else date.fromisoformat(str(today_bj())[:10])
    written = 0
    for team_id in dict.fromkeys(ids):
        entity = store.get(Team, team_id)
        if entity is None:
            _cli.typer.echo(f"  ？{team_id} 不在 store")
            continue
        plan = plan_team(entity, today=day, season=season)
        for note in plan["notes"]:
            old = "、".join(note.get("supersedes") or []) or "（无上一条）"
            _cli.typer.echo(f"  {team_id} {note['key']} ← {old}：{note['note'][:120]}…")
        for reason in plan["skipped"]:
            _cli.typer.echo(f"  {team_id} 跳过：{reason}")
        if apply and plan["notes"]:
            for message in apply_plan(store, plan):
                _cli.typer.echo(f"    {message}")
            written += len(plan["notes"])
    _cli.typer.echo(f"{'已写' if apply else '预演（没写）'} {written if apply else '—'} 条")
    if export_seed:
        out = export_entities_to_seed(store, dry_run=not apply)
        _cli.typer.echo(f"种子回灌{'' if apply else '预演'}：{out['teams']} 球队；冲突 "
                        f"{out['conflicts']} 项（不覆盖）")


@_cli.app.command("decision-profile-form-facts")
def decision_profile_form_facts(
    data_dir: Path = _AUDIT_DATA_DIR_OPTION,
    team: list[str] = _ROSTER_TEAM_OPTION,
    issue: str = _cli.typer.Option("", "--issue", help="足彩期号：这一期 28 支队"),
    all_teams: bool = _cli.typer.Option(False, "--all", help="画像库全部球队"),
    today: str = _cli.typer.Option("", "--date", help="截止日 YYYY-MM-DD（默认北京今天）"),
    no_fetch: bool = _cli.typer.Option(
        False, "--no-fetch", help="不拉 football-data 当季 CSV，只用本地已有的"),
    apply: bool = _cli.typer.Option(False, "--apply", help="真写画像库；不给＝只预演"),
    verbose: bool = _cli.typer.Option(False, "--verbose", "-v", help="逐条打印笔记正文"),
) -> None:
    """本季近况数字：每队一条 `form_facts_<日>` 时效笔记（2026-12-22，7 天有效）。

    只写数：近 6 / 近 10 场、主客场的胜平负、进失球、xG、射门、射正，近 6 场减全季场均；
    只含联赛，缺的写「缺」。本季满 10 场的队，把季前写的上季战绩、上季主客场、
    没有球员名的进攻产出标为被取代（留库、可恢复）。
    落库走 decision-profile --add-note 同一入口；没有新比赛且未过期的跳过；不接定时任务。"""
    from collections import Counter

    from nutmeg.decision.form_facts import FORM_DIVS, apply_plan, load_games, plan_team
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.postmatch import refresh_live, season_of
    from nutmeg.decision.store import DecisionStore

    if sum((bool(team), bool(issue), all_teams)) != 1:
        _cli.typer.echo("❌ --team、--issue、--all 给且只给一个", err=True)
        raise _cli.typer.Exit(code=2)
    day = date.fromisoformat(today) if today else date.fromisoformat(str(today_bj())[:10])
    store = DecisionStore(Path(data_dir) / "jczq" / "decision")
    entities = {t.id: t for t in store.load(Team)}
    ids = (list(entities) if all_teams else _issue_team_ids(Path(data_dir) / "zucai", issue)
           if issue else list(team))
    if not no_fetch:
        got = refresh_live(Path(data_dir), season_of(day), divs=FORM_DIVS)
        _cli.typer.echo(f"football-data：新拉 {len(got['fetched'])}、未过期 {len(got['fresh'])}、"
                        f"失败 {len(got['failed'])}"
                        + (f"（{'、'.join(got['failed'])}）" if got["failed"] else ""))
    games = load_games(Path(data_dir), day)
    planned = written = 0
    replaced, skipped = Counter(), Counter()
    for team_id in dict.fromkeys(ids):
        entity = entities.get(team_id)
        plan = (plan_team(entity, games.get(team_id) or [], today=day) if entity
                else {"team_id": team_id, "note": None, "replaces": [], "skipped": "不在 store"})
        if plan["skipped"]:
            skipped[plan["skipped"]] += 1
            if not all_teams or verbose:
                _cli.typer.echo(f"  {team_id} 跳过：{plan['skipped']}")
            continue
        note = plan["note"]
        planned += 1
        replaced.update(family for family, _ in plan["replaces"])
        _cli.typer.echo(f"  {team_id} {note['key']}｜标被取代 {len(plan['replaces'])} 条："
                        + ("、".join(key for _, key in plan["replaces"]) or "无")
                        + (f"\n      {note['note']}\n      证据 {note['evidence']}"
                           if verbose else ""))
        if apply:
            _cli.typer.echo(f"    {apply_plan(store, plan)}")
            written += 1
    _cli.typer.echo(f"{f'已写 {written}' if apply else f'预演（没写）：会写 {planned}'} 条；"
                    f"标被取代 {sum(replaced.values())} 条"
                    + (f"（{'、'.join(f'{k} {v}' for k, v in replaced.most_common())}）"
                       if replaced else ""))
    for reason, count in skipped.most_common():
        _cli.typer.echo(f"  跳过 {count} 队：{reason}")


@_cli.app.command("decision-profile-match-shape")
def decision_profile_match_shape(
    data_dir: Path = _AUDIT_DATA_DIR_OPTION,
    team: list[str] = _ROSTER_TEAM_OPTION,
    issue: str = _cli.typer.Option("", "--issue", help="足彩期号：这一期 28 支队"),
    all_teams: bool = _cli.typer.Option(False, "--all", help="画像库全部球队"),
    today: str = _cli.typer.Option("", "--date", help="笔记日期 YYYY-MM-DD（默认北京今天）"),
    refresh: bool = _cli.typer.Option(
        False, "--refresh", help="按最新比赛重算纵轴；横轴保留 12-22 读图值"),
    apply: bool = _cli.typer.Option(False, "--apply", help="真写画像库；不给＝只预演"),
    verbose: bool = _cli.typer.Option(False, "--verbose", "-v", help="逐条打印笔记正文"),
) -> None:
    """比赛形状四象限：每队一条 `match_shape_<日>` 笔记（2026-12-22，45 天有效，进研究提示）。

    图上 150 队用 12-22 读图；图上没有、football-data 有当季数据的队只写纵轴近似。
    只用本地已有的当季 CSV，不拉网络；现行那条没过期就跳过，`--refresh` 才更新纵轴；
    限定句的措辞改过的，把现行那条原地换成新措辞（坐标、象限、有效期不变）。
    落库走 decision-profile --add-note 同一入口；不接定时任务。"""
    from collections import Counter

    from nutmeg.decision.match_shape import apply_plan, plan
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.store import DecisionStore

    if sum((bool(team), bool(issue), all_teams)) != 1:
        _cli.typer.echo("❌ --team、--issue、--all 给且只给一个", err=True)
        raise _cli.typer.Exit(code=2)
    day = date.fromisoformat(today) if today else date.fromisoformat(str(today_bj())[:10])
    store = DecisionStore(Path(data_dir) / "jczq" / "decision")
    entities = {t.id: t for t in store.load(Team)}
    ids = (list(entities) if all_teams else _issue_team_ids(Path(data_dir) / "zucai", issue)
           if issue else list(team))
    kinds, skipped, reworded = Counter(), Counter(), 0
    skipped["不在 store"] = sum(i not in entities for i in dict.fromkeys(ids))
    for item in plan([entities[i] for i in dict.fromkeys(ids) if i in entities], Path(data_dir),
                     today=day, refresh=refresh):
        if item["skipped"]:
            skipped[item["skipped"]] += 1
            if not all_teams or verbose:
                _cli.typer.echo(f"  {item['team_id']} 跳过：{item['skipped']}")
            continue
        kinds[item["kind"]] += 1
        reworded += item["reword"]
        note = item["note"]
        _cli.typer.echo(f"  {item['team_id']} {note['key']}｜{item['kind']}"
                        + ("｜只改措辞" if item["reword"] else "")
                        + (f"\n      {note['note']}\n      证据 {note['evidence']}"
                           if verbose else ""))
        if apply:
            _cli.typer.echo(f"    {apply_plan(store, item)}")
    total = sum(kinds.values())
    _cli.typer.echo(f"{f'已写 {total}' if apply else f'预演（没写）：会写 {total}'} 条"
                    f"（图上 {kinds['图上']}、只有纵轴 {kinds['只有纵轴']}）"
                    + (f"，其中 {reworded} 条只改措辞（坐标、象限、有效期不变）"
                       if reworded else ""))
    for reason, count in skipped.most_common():
        if count:
            _cli.typer.echo(f"  跳过 {count} 队：{reason}")


@_cli.app.command("decision-entities-sync")
def decision_entities_sync(
    output_dir: Path = _OUTPUT_DIR_OPTION,
    write_seed: bool = _cli.typer.Option(
        False, "--write-seed", help="反向:把 store 里领先的实体/笔记回灌种子文件"),
    dry_run: bool = _cli.typer.Option(
        False, "--dry-run", help="只出计划：逐类打印 新增 / 会改 / 冲突 的条数与明细，不写"),
    detail: int = _cli.typer.Option(40, "--detail", help="每类最多打印几行明细"),
) -> None:
    """决策本体 · 实体同步:种子 → store 只新增(新实体/别名/笔记/补空字段);store 里已有的
    笔记与字段不改,两边不同的列「冲突」由人定(2026-12-15 改安全)。"""
    from nutmeg.decision.entities import export_entities_to_seed, format_plan, sync_entities
    from nutmeg.decision.store import DecisionStore

    store = DecisionStore(Path(output_dir) / "decision")
    verb = "预演" if dry_run else "已执行"
    if write_seed:
        out = export_entities_to_seed(store, dry_run=dry_run)
        _cli.typer.echo(
            f"decision-entities-sync --write-seed {verb}: 种子 {out['leagues']} 联赛 / "
            f"{out['teams']} 球队；冲突 {out['conflicts']} 项（不覆盖）")
    else:
        out = sync_entities(store, dry_run=dry_run)
        _cli.typer.echo(
            f"decision-entities-sync {verb}: 新增实体 {out['added']} / 有变化 {out['updated']} / "
            f"未变 {out['unchanged']} / 冲突 {out['conflicts']} 项（不覆盖）")
    for line in format_plan(out, detail=detail):
        _cli.typer.echo(line)


@_cli.app.command("decision-profile")
def decision_profile(
    output_dir: Path = _OUTPUT_DIR_OPTION,
    league: str | None = _cli.typer.Option(None, "--league", help="league_id"),
    team: str | None = _cli.typer.Option(None, "--team", help="team_id"),
    run_date: str | None = _cli.typer.Option(
        None, "--run-date", help="按当日板面列出相关联赛/球队画像"),
    add_note: bool = _cli.typer.Option(False, "--add-note", help="写模式"),
    key: str = _cli.typer.Option("", "--key"),
    note: str = _cli.typer.Option("", "--note"),
    evidence: str = _cli.typer.Option("", "--evidence", help="必填:URL 或数据出处"),
    at: str = _cli.typer.Option("", "--at", help="YYYY-MM-DD"),
    valid_until: str = _cli.typer.Option(
        "", "--valid-until", help="选填 YYYY-MM-DD：这条时效笔记的有效期（不给按族的有效期）"),
    kind: str = _cli.typer.Option(
        "", "--kind", help="选填 standing|timely（不给按 key 分类表）"),
    family: str = _cli.typer.Option("", "--family", help="选填：族名（不给按 key 分类表）"),
    retire_note: bool = _cli.typer.Option(
        False, "--retire-note", help="软退役 --key 那条笔记（留在 store，不进提示）"),
    restore_note: bool = _cli.typer.Option(
        False, "--restore-note", help="恢复已退役（或被显式标取代）的笔记"),
    supersede_note: bool = _cli.typer.Option(
        False, "--supersede-note",
        help="把 --key 那条标为被 --superseded-by 那条取代（留在 store，不进提示）"),
    superseded_by: str = _cli.typer.Option(
        "", "--superseded-by", help="与 --supersede-note 连用：取代者的 key"),
    confirms_coach: str = _cli.typer.Option(
        "", "--confirms-coach",
        help="与 --add-note 连用（主帅记录）：只是确认这位主帅仍在任、不是换帅；依据写 --reason"),
    supersedes: str = _cli.typer.Option(
        "", "--supersedes",
        help="与 --add-note 连用：这条推翻的旧笔记 key（逗号分隔），旧的标被取代、不删"),
    reason: str = _cli.typer.Option("", "--reason", help="退役/恢复的理由（退役必填）"),
    by: str = _cli.typer.Option("", "--by", help="谁做的（退役必填，如 jun / claude）"),
    current: bool = _cli.typer.Option(
        False, "--current", help="只列今天会进研究提示的笔记（时效挑选之后）"),
    supersede_log: bool = _cli.typer.Option(
        False, "--supersede-log",
        help="只读：研究声明取代的留痕（推翻了哪条、丢弃 / 与人审冲突的、需人看的）；"
             "可加 --team / --league 筛"),
) -> None:
    """决策本体 · 联赛/球队画像读写(证据式笔记,evidence 必填)。

    列表模式每条标状态：常设 / 时效·族·截至；退役、被取代、过期的照列（是历史），不进提示。"""
    import json as _json

    from nutmeg.decision.entities import add_profile_note, profiles_for_board
    from nutmeg.decision.ontology import League, Team
    from nutmeg.decision.profile_notes import assess_notes, caveat_text, supersede_targets
    from nutmeg.decision.profile_notes import restore_note as _restore
    from nutmeg.decision.profile_notes import retire_note as _retire
    from nutmeg.decision.profile_notes import supersede_note as _supersede
    from nutmeg.decision.store import DecisionStore

    store = DecisionStore(Path(output_dir) / "decision")
    if supersede_log:
        from nutmeg.decision.profile_notes import read_supersede_log, render_supersede_entry

        rows = read_supersede_log(store, entity=team or league or "")
        review = sum(bool(r.get("needs_review")) for r in rows)
        _cli.typer.echo(f"研究声明取代留痕 {len(rows)} 条（需人看 {review} 条）")
        for row in rows:
            _cli.typer.echo("  " + render_supersede_entry(row))
        return
    if sum((add_note, retire_note, restore_note, supersede_note)) > 1:
        _cli.typer.echo("❌ --add-note / --retire-note / --restore-note / --supersede-note "
                        "一次只做一件", err=True)
        raise _cli.typer.Exit(code=2)
    if add_note or retire_note or restore_note or supersede_note:
        try:
            if add_note:
                message = add_profile_note(
                    store, league_id=league, team_id=team, key=key, note=note,
                    evidence=evidence, at=at, valid_until=valid_until, kind=kind,
                    family=family, supersedes=supersede_targets({"supersedes": supersedes}),
                    confirms_coach=({"coach": confirms_coach, "basis": reason}
                                    if confirms_coach else None))
            elif supersede_note:
                message = _supersede(store, league_id=league, team_id=team, key=key,
                                     superseded_by=superseded_by, by=by, reason=reason)
            elif retire_note:
                message = _retire(store, league_id=league, team_id=team, key=key,
                                  reason=reason, by=by)
            else:
                message = _restore(store, league_id=league, team_id=team, key=key,
                                   reason=reason, by=by or "unknown")
            _cli.typer.echo(message)
        except ValueError as exc:
            _cli.typer.echo(f"❌ {exc}", err=True)
            raise _cli.typer.Exit(code=1) from exc
        return
    if run_date:
        from nutmeg.decision.alias_audit import board_matches
        from nutmeg.decision.market_data import load_sporttery_snapshot

        value = load_sporttery_snapshot(run_date, output_dir) or {}
        rows = board_matches(value)
        payload = profiles_for_board(
            store,
            [str(r.get("leagueAbbName") or "") for r in rows],
            [str(r.get(k) or "") for r in rows
             for k in ("homeTeamAbbName", "awayTeamAbbName")],
        )
        _cli.typer.echo(_json.dumps(payload, ensure_ascii=False, indent=1))
        return
    entities = (
        [store.get(League, league)] if league
        else [store.get(Team, team)] if team
        else [*store.load(League), *store.load(Team)]
    )
    for entity in entities:
        if entity is None:
            _cli.typer.echo("❌ 实体不在 store(先建种子再 decision-entities-sync)", err=True)
            raise _cli.typer.Exit(code=1)
        today = date.fromisoformat(str(today_bj())[:10])
        rows = assess_notes(entity.profile_notes, today)
        shown = [r for r in rows if r.current] if current else rows
        _cli.typer.echo(f"== {entity.id} {entity.name_zh} ({len(entity.profile_notes)} 条，"
                        f"今天进提示 {sum(r.current for r in rows)} 条)")
        for row in shown:
            kind = f"时效·{row.family}·截至 {row.as_of or '无日期'}" if row.timely else "常设"
            state = {"current": "", "retired": "⛔退役", "expired": "⌛过期",
                     "superseded": "↺已取代", "undated": "？无日期",
                     "closed": "✔已结案"}[row.status]
            tail = f"｜{state}：{row.reason}" if state else ""
            if row.current and row.caveat:
                tail = f"｜⚠️{caveat_text(row)}"
            note = row.note
            _cli.typer.echo(
                f"   [{note.get('key')}]（{kind}{tail}） {note.get('note')}"
                f"\n      证据 {note.get('evidence')} · {note.get('at')}")


@_cli.app.command("decision-profile-cleanup")
def decision_profile_cleanup(
    output_dir: Path = _OUTPUT_DIR_OPTION,
    apply: bool = _cli.typer.Option(False, "--apply", help="执行（缺省只预演）"),
    today: str = _cli.typer.Option("", "--today", help="YYYY-MM-DD；缺省北京今天"),
    show_team: list[str] = _CLEANUP_SHOW_OPTION,
    by: str = _cli.typer.Option("cleanup-2026-12-14", "--by", help="退役记在谁名下"),
    backup_dir: Path = _CLEANUP_BACKUP_OPTION,
) -> None:
    """画像一次性清理：已被同族更新笔记取代、或过了有效期、或无日期的**时效**笔记软退役；
    同时给全库笔记补 kind/family（迁移归类）。常设笔记不动。执行前先备份 store。"""
    from collections import Counter

    from nutmeg.decision.profile_notes import apply_cleanup, backup_store, plan_cleanup
    from nutmeg.decision.store import DecisionStore

    store = DecisionStore(Path(output_dir) / "decision")
    day = date.fromisoformat(today) if today else date.fromisoformat(str(today_bj())[:10])
    plan = plan_cleanup(store, day)
    per = Counter(f"{row['id']} {row['name_zh']}" for row in plan)
    status = Counter(row["status"] for row in plan)
    family = Counter(row["family"] for row in plan)
    _cli.typer.echo(f"画像清理预演（今天按 {day}）：退役 {len(plan)} 条，涉及 {len(per)} 个实体")
    _cli.typer.echo("  按理由：" + "、".join(f"{k} {v}" for k, v in status.most_common()))
    _cli.typer.echo("  按族：" + "、".join(f"{k} {v}" for k, v in family.most_common()))
    _cli.typer.echo("  按实体（前 30）：")
    for name, count in per.most_common(30):
        _cli.typer.echo(f"    {count:>3}  {name}")
    for entity_id in show_team:
        _cli.typer.echo(f"  == {entity_id} 逐条：")
        for row in [r for r in plan if r["id"] == entity_id]:
            _cli.typer.echo(f"    [{row['key']}] {row['at']} {row['status']}：{row['reason']}"
                            f"\n       {row['note'][:120]}")
    if not apply:
        _cli.typer.echo("（预演。加 --apply 执行；执行前自动备份 store）")
        return
    target = backup_store(store, backup_dir)
    stats = apply_cleanup(store, day, by=by)
    _cli.typer.echo(f"已备份 → {target}")
    _cli.typer.echo(f"已退役 {stats['retired']} 条（{stats['entities']} 个实体），"
                    f"补归类 {stats['classified']} 条")


@_cli.app.command("decision-profile-reclassify")
def decision_profile_reclassify(
    output_dir: Path = _OUTPUT_DIR_OPTION,
    apply: bool = _cli.typer.Option(False, "--apply", help="执行（缺省只预演）"),
    overrides: Path | None = _RECLASSIFY_OVERRIDES_OPTION,
    report: Path | None = _RECLASSIFY_REPORT_OPTION,
    by: str = _cli.typer.Option("reclassify-2026-12-15", "--by", help="改族记在谁名下"),
    backup_dir: Path = _CLEANUP_BACKUP_OPTION,
) -> None:
    """画像迁移（2026-12-15）：按分类表第二版补存量笔记的 family/kind（错标成常设的伤停、名单、
    帅位笔记归时效族），按人审清单改拿不准的那些；拿不准又没进清单的原样列出。执行前先备份。"""
    import json as _json
    from collections import Counter

    from nutmeg.decision.profile_notes import (
        apply_reclassify,
        backup_store,
        load_overrides,
        plan_reclassify,
    )
    from nutmeg.decision.store import DecisionStore

    store = DecisionStore(Path(output_dir) / "decision")
    table = load_overrides(overrides)
    plan = plan_reclassify(store, overrides=table)
    if plan["missing"]:
        _cli.typer.echo(f"❌ 人审清单里有库中没有的笔记：{plan['missing']}", err=True)
        raise _cli.typer.Exit(code=1)
    for name, label in (("reclassify", "按第二版表改族"), ("override", "按人审清单改族"),
                        ("confirm", "标「确认同一主帅」（不取代 coach_system）"),
                        ("supersede", "按人审清单标被取代"),
                        ("restore", "按人审清单撤销取代（研究以后不能再取代它）"),
                        ("uncertain", "疑似错标、拿不准（不动）")):
        rows = plan[name]
        moves = Counter(f"{'/'.join(r['from'])}→{'/'.join(r['to'])}" for r in rows
                        if name in ("reclassify", "override"))
        _cli.typer.echo(f"{label}：{len(rows)} 条，{len({r['id'] for r in rows})} 个实体"
                        + ("；" + "、".join(f"{k} {v}" for k, v in moves.most_common())
                           if moves else ""))
        for row in rows:
            state = "（已退役）" if row["retired"] else ""
            extra = (f" ← {row['coach']}｜{row['basis']}" if name == "confirm"
                     else f" → 被 {row['superseded_by']} 取代" if name == "supersede"
                     else _restore_label(row) if name == "restore" else "")
            _cli.typer.echo(f"    {row['id']} [{row['key']}]{state}{extra} {row['note'][:60]}")
    if report:
        Path(report).write_text(_json.dumps(plan, ensure_ascii=False, indent=1),
                                encoding="utf-8")
        _cli.typer.echo(f"逐条清单 → {report}")
    if not apply:
        _cli.typer.echo("（预演。加 --apply 执行；执行前自动备份 store）")
        return
    target = backup_store(store, backup_dir)
    stats = apply_reclassify(store, by=by, overrides=table)
    _cli.typer.echo(f"已备份 → {target}")
    _cli.typer.echo(f"已改族 {stats['reclassify']} 条（表）+ {stats['override']} 条（人审），"
                    f"确认主帅 {stats['confirm']} 条，标被取代 {stats['supersede']} 条，"
                    f"撤销取代 {stats['restore']} 条，"
                    f"{stats['entities']} 个实体")


def _restore_label(row: dict) -> str:
    keys = [k for k in [row["superseded_by"], *row["claimed_by"]] if k]
    return f" 撤掉 {'、'.join(dict.fromkeys(keys))} 的取代" if keys else " 只加保护（当前没被取代）"


@_cli.app.command("decision-profile-writeback")
def decision_profile_writeback(
    data_dir: Path = _AUDIT_DATA_DIR_OPTION,
    day: str = _cli.typer.Option("", "--day", help="按日：竞彩板 + 当天截止的足彩并集池"),
    issue: str = _cli.typer.Option("", "--issue", help="按期：该期 14 场研究（含竞彩侧重叠场）"),
    dry_run: bool = _cli.typer.Option(False, "--dry-run", help="只列要写的，不落库"),
) -> None:
    """研究 → 画像回写：分析员核实的双方当前状态（state_<日>、availability_<日>）与
    premise_corrections 写回球队时效笔记，取代同族旧笔记。同 key 同内容跳过（可重复跑）。
    `research refresh` 每次刷新自动跑按日这一路；手工研究落在别处时用这条补。"""
    from nutmeg.decision.profile_notes import (
        day_research_targets,
        issue_research_targets,
        writeback_targets,
    )
    from nutmeg.decision.store import DecisionStore

    if bool(day) == bool(issue):
        _cli.typer.echo("❌ --day 与 --issue 二选一", err=True)
        raise _cli.typer.Exit(code=2)
    targets = (day_research_targets(day, Path(data_dir)) if day
               else issue_research_targets(issue, Path(data_dir)))
    store = DecisionStore(Path(data_dir) / "jczq" / "decision")
    report = writeback_targets(store, targets, dry_run=dry_run)
    verb = "将写" if dry_run else "新写"
    _cli.typer.echo(f"画像回写：研究 {report['files']} 份，{verb} {len(report['planned'])} 条"
                    + ("" if dry_run else f"（实际变更 {report['written']} 条）"))
    for team_id, note_key in report["planned"]:
        _cli.typer.echo(f"  {team_id} ← {note_key}")
    for line in report["skipped"]:
        _cli.typer.echo(f"  ⚠️{line}")


_POSTMATCH_LEDGER_OPTION = _cli.typer.Option(
    Path("experiments/issue-tallies.jsonl"), "--ledger", help="期计数账（watch.* 写这里）")


@_cli.app.command("decision-profile-postmatch")
def decision_profile_postmatch(
    data_dir: Path = _AUDIT_DATA_DIR_OPTION,
    issue: str = _cli.typer.Option("", "--issue", help="足彩期号（官方彩果已出）"),
    day: str = _cli.typer.Option("", "--day", help="竞彩板面日 YYYY-MM-DD（90' 赛果已封存）"),
    today: str = _cli.typer.Option("", "--today", help="判窗口到期用的日子；缺省北京今天"),
    no_fetch: bool = _cli.typer.Option(
        False, "--no-fetch", help="不拉 football-data 当季 CSV 与 ESPN，只用本地已有的"),
    dry_run: bool = _cli.typer.Option(
        False, "--dry-run", help="只列要写的赛后笔记与联赛读数（观察项按现有 store 预演）"),
    fill_only: bool = _cli.typer.Option(
        False, "--fill-only", help="回填旧期：只给已有的赛后笔记补空栏，不新建笔记、不动观察项、"
                                   "联赛读数与计数账"),
    offboard: bool = _cli.typer.Option(
        False, "--offboard", help="板面外的场：有完整画像的俱乐部最近 --days 天踢完的正式比赛"),
    days: int = _cli.typer.Option(5, "--days", help="--offboard 回看几天"),
    ledger: Path = _POSTMATCH_LEDGER_OPTION,
    verbose: bool = _cli.typer.Option(False, "--verbose", "-v", help="逐条打印笔记正文"),
) -> None:
    """赛后表现记录（复盘阶段，2026-12-15）：两队各写一条 `postmatch_<日>` 时效笔记（比分、
    热门是否打出、xG、射门、角球、牌、赛前休息、进球、轮换；football-data 没有的用 ESPN 补，
    都没有的写 unknown），按封闭类型表开 / 结观察项，
    写联赛近 14 天读数，结案的观察项记 `watch.*` 计数。可重复跑（第二次写入 0 条）。
    football-data 当季 CSV 拉到 `.nutmeg-data/external/football-data-live/`（不动预筛冻结副本）。"""
    from nutmeg.decision.postmatch import VERDICT_ZH, run_postmatch
    from nutmeg.decision.store import DecisionStore

    if offboard and not (day or issue):
        return _postmatch_offboard(Path(data_dir), today, days=days, dry_run=dry_run,
                                   online=not no_fetch)
    if offboard or bool(day) == bool(issue):
        _cli.typer.echo("❌ --day、--issue、--offboard 三选一", err=True)
        raise _cli.typer.Exit(code=2)
    store = DecisionStore(Path(data_dir) / "jczq" / "decision")
    as_of = date.fromisoformat(today) if today else date.fromisoformat(str(today_bj())[:10])
    report = run_postmatch(Path(data_dir), store, issue=issue or None, day=day or None,
                           today=as_of, fetch=not no_fetch, dry_run=dry_run,
                           ledger=None if dry_run else ledger, fill_only=fill_only)
    if not report["fixtures"]:
        _cli.typer.echo(f"{report['run']}：没有已结算的场（官方彩果未出或赛果未封存），未写")
        raise _cli.typer.Exit(code=1)
    for season, fetched in (report["fetch"] or {}).items():
        _cli.typer.echo(f"football-data {season}：新拉 {len(fetched['fetched'])}、未过期 "
                        f"{len(fetched['fresh'])}、失败 {len(fetched['failed'])}"
                        + (f"（{'、'.join(fetched['failed'])}）" if fetched["failed"] else ""))
    if report["fd_latest"]:
        _cli.typer.echo("  各级别最新一场：" + "、".join(
            f"{div} {d[5:]}" for div, d in report["fd_latest"].items()))
    got = report["espn"]
    _cli.typer.echo(
        f"ESPN：对上 {got['matched']}/{report['fixtures']} 场"
        + "".join(f"、{why} {n}" for why, n in sorted(got["why"].items()))
        + f"；请求 {got['requests']}、缓存 {got['cached']}、失败 {got['failed']}"
        + (f"（{got['stopped']}，本轮停用）" if got["stopped"] else "")
        + f"；两源不同 {len(got['diffs'])} 处")
    for line in [*got["missed"], *got["diffs"]] if verbose else []:
        _cli.typer.echo(f"  · {line}")
    verb = "将写" if dry_run else "新写"
    _cli.typer.echo(
        f"赛后记录 {report['run']}：{report['fixtures']} 场（有比分 {report['with_score']}、"
        f"有 football-data {report['with_fd']}）；赛后笔记{verb} {report['notes_written']} 条；"
        f"观察项开 {len(report['opened'])}、结案 {len(report['closed'])}；"
        f"联赛读数{verb} {report['league_written']} 条；计数 {len(report['tallies'])} 格")
    for team_id, key, written, text in report["notes"]:
        if verbose or written:
            _cli.typer.echo(f"  {'＋' if written else '＝'} {team_id} {key}"
                            + (f"\n      {text}" if verbose else ""))
    for team_id, key, text in report["opened"]:
        _cli.typer.echo(f"  ◎开 {team_id} {key}" + (f"\n      {text}" if verbose else ""))
    for row in report["closed"]:
        _cli.typer.echo(f"  ✔结 {row['team_id']} {row['key']}：{VERDICT_ZH[row['verdict']]}"
                        f"（{row['via']}）")
    for league_id, key, written, text in report["league"]:
        if verbose or written:
            _cli.typer.echo(f"  {'＋' if written else '＝'} {league_id} {key}"
                            + (f"\n      {text}" if verbose else ""))
    for line in report["skipped"]:
        _cli.typer.echo(f"  ⚠️{line}")


def _postmatch_offboard(data_dir: Path, today: str, *, days: int, dry_run: bool,
                        online: bool) -> None:
    from nutmeg.data.espn_match import EspnMatches
    from nutmeg.decision.postmatch_rest import run_offboard
    from nutmeg.decision.store import DecisionStore

    as_of = date.fromisoformat(today) if today else date.fromisoformat(str(today_bj())[:10])
    got = run_offboard(data_dir, DecisionStore(data_dir / "jczq" / "decision"), today=as_of,
                       espn=EspnMatches(data_dir, online=online), days=days, dry_run=dry_run)
    if not got["teams"]:
        _cli.typer.echo("画像库里没有完整画像的俱乐部，未写")
        return
    verb = "将写" if dry_run else "新写"
    _cli.typer.echo(
        f"板面外赛后记录（{as_of} 回看 {days} 天，{got['teams']} 队）：{got['matched']}/"
        f"{got['matches']} 场可用；{verb} {got['written']} 条、补空栏 {got['filled']} 条；请求 "
        f"{got['requests']}、缓存 {got['cached']}、失败 {got['failed']}"
        + (f"（{got['stopped']}，本轮停用）" if got["stopped"] else "")
        + f"；{got['seconds']:.0f} 秒")
    for label, rows in (("按赛事（队次）", got["by_league"]), ("没用上", got["why"])):
        if rows:
            _cli.typer.echo(f"  {label}：" + "、".join(f"{k} {v}" for k, v in rows.items()))
    if got["unmapped"]:
        _cli.typer.echo("  ⚠️认不出 ESPN 编号：" + "、".join(got["unmapped"]))
    for line in got["conflicts"]:
        _cli.typer.echo(f"  ⚠️伤停与首发矛盾，待核：{line}")



_ISSUE_OPTION = _cli.typer.Option(None, "--issue", help="传统足彩期号(带则纳入 zucai)")


@_cli.app.command("decision-am")
def decision_am(
    run_date: str = _cli.typer.Option(..., "--run-date", help="YYYY-MM-DD"),
    output_dir: Path = _OUTPUT_DIR_OPTION,
    issue: str | None = _ISSUE_OPTION,
    zucai_dir: Path = _ZUCAI_DIR_OPTION,
    format: str = _cli.typer.Option("text", "--format", help="text or json"),
) -> None:
    """决策本体 · 日循环早段:fetch(+可选 zucai)→ sense(+可选 zucai)→ backfill。

    编排不含判读——只数据入库+市场基线;主循环 Claude 在 am 与 close 之间人工插 decision-read。
    """
    from nutmeg.decision.ontology_adapter import run_decision_am_v2

    result = run_decision_am_v2(run_date, output_dir, issue=issue, zucai_dir=zucai_dir)
    _emit_result(result, format=format)
    if not getattr(result, "succeeded", True):
        from nutmeg.decision.market_data import only_nothing_on_sale

        failed = [step.message for step in result.steps if step.status == "failed"]
        if only_nothing_on_sale(failed):
            # 合法空盘（RUNBOOK A1）：退出 0、不建板；说明走 stderr，json 输出保持原样
            # （status 仍是 failed，run-strict 靠它认 empty_board）。
            _cli.typer.echo(
                f"{run_date} 空盘：体彩此刻一场都没开售，不算失败；开售后的备料与下午刷新会入库",
                err=True)
            return
        raise _cli.typer.Exit(code=1)
    from nutmeg.decision.rsi_wiring import after_am

    after_am(day=run_date, data_dir=Path(output_dir).parent)


@_cli.app.command("decision-settle")
def decision_settle(
    run_date: str = _cli.typer.Option(..., "--run-date", help="YYYY-MM-DD"),
    output_dir: Path = _OUTPUT_DIR_OPTION,
    dispatch_telegram: bool = _cli.typer.Option(False, "--dispatch-telegram"),
    dry_run: bool = _cli.typer.Option(True, "--dry-run/--no-dry-run"),
    issue: str | None = _ISSUE_OPTION,
    format: str = _cli.typer.Option("text", "--format", help="text or json"),
) -> None:
    """决策本体 · 日循环结算段:内核 reconcile → calibrate → report(复盘)。"""
    from nutmeg.decision.ontology_adapter import run_decision_settle_v2

    result = run_decision_settle_v2(
        run_date, output_dir, dispatch=dispatch_telegram, dry_run=dry_run)
    _emit_result(result, format=format)
    if not dry_run:
        # RSI 接线（2026-09-18 spec §8.1 第 3 项）：结算落账 → 每条观察中的实验 grade
        # (+到期则 verdict)。失败只打印，不影响结算。dry-run 不碰本体。
        from nutmeg.decision import rsi_wiring

        rsi_wiring.after_settle(
            day=run_date,
            issue=issue,
            data_dir=Path(output_dir).parent,
        )
    if not getattr(result, "succeeded", True):
        raise _cli.typer.Exit(code=1)


def _emit_result(result, *, format: str) -> None:
    if format == "json":
        if not hasattr(result, "to_dict"):
            payload = {"status": "succeeded", "message": str(result)}
        else:
            payload = result.to_dict()
        _cli.typer.echo(_cli.json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return
    if format != "text":
        raise _cli.typer.BadParameter("format must be text or json", param_hint="--format")
    _cli.typer.echo(str(result))


def _warn_if_exposed(host: str, password: str = "") -> bool:
    """非 loopback 绑定 → 必须设 `NUTMEG_DECISION_WEB_PASSWORD`，否则拒绝启动（2026-10-30：
    校园网上谁都连得到，页面能写账本）；设了就打一行提示。返回是否对外。"""
    if host in ("127.0.0.1", "localhost", "::1"):
        return False
    import sys
    if not password:
        print(f"⛔ decision-web 绑定 {host} 需要 NUTMEG_DECISION_WEB_PASSWORD（未设，拒绝启动）。",
              file=sys.stderr)
        raise SystemExit(2)
    print(f"decision-web 绑定 {host}：非本机访问需密码登录。", file=sys.stderr)
    return True


@_cli.app.command("decision-web")
def decision_web(
    output_dir: Path = _OUTPUT_DIR_OPTION,
    host: str = _cli.typer.Option("127.0.0.1", "--host"),
    port: int = _cli.typer.Option(8787, "--port"),
) -> None:
    """Workshop 判读工作台:浏览器审草稿/追问共磨/确认出票(spec workshop-ui)。"""
    from datetime import UTC, datetime

    import uvicorn

    from nutmeg.config.settings import get_settings
    from nutmeg.interfaces.decision_web import create_decision_app
    from nutmeg.interfaces.decision_web_kernel import kernel_day_state, slips_for_date
    from nutmeg.ontology.wiring import build_ontology_kernel
    from nutmeg.product.repository import ProductReadRepository

    web_password = get_settings().decision_web_password
    _warn_if_exposed(host, web_password)
    # decision-read 写内核，工作台就读内核（不双写）。
    kernel = build_ontology_kernel(get_settings())
    kernel.initialize()
    repository = ProductReadRepository(kernel.engine)
    observe_repo = repository
    data_dir = Path(output_dir).parent          # .nutmeg-data/jczq → .nutmeg-data
    kernel_state = lambda date: kernel_day_state(  # noqa: E731
        repository, date, as_of=datetime.now(UTC),
        slips=slips_for_date(data_dir, data_dir / "zucai", date))
    app = create_decision_app(
        output_dir=Path(output_dir),
        kernel_state=kernel_state,
        observe_repo=observe_repo,
        data_dir=Path(output_dir).parent,
        web_password=web_password,
    )
    uvicorn.run(app, host=host, port=port)


@_cli.app.command("decision-web-ip-check")
def decision_web_ip_check(
    dry_run: bool = _cli.typer.Option(False, "--dry-run", help="只打印，不推 Telegram"),
) -> None:
    """内网域名（2026-11-02）：本机 IP 与域名解析不一致 → 推一次 Telegram，
    提醒去 Cloudflare 改 A 记录。同一个新 IP 只推一次（notify 指纹＝新 IP）；
    没配域名或此刻没网就什么都不做。"""
    from nutmeg.config.settings import decision_web_lan, resolve
    from nutmeg.notifications.notify import notify

    lan = decision_web_lan()
    if lan is None or not lan[1] or not lan[2]:
        _cli.typer.echo("未配内网域名或此刻没有局域网 IP：跳过")
        return
    port, domain, ip = lan
    seen = resolve(domain)
    if seen == ip:
        _cli.typer.echo(f"{domain} → {ip} 一致")
        return
    record, _, zone = domain.partition(".")
    text = (f"Mac 的校园网地址变了：{domain} 还指向 {seen or '（解析不到）'}，本机现在是 {ip}。\n"
            f"去 Cloudflare → {zone} → DNS，把 A 记录 {record} 改成 {ip}"
            "（仅 DNS，灰色云朵）。\n"
            f"改好之前推送链接自动用 http://{ip}:{port}；主屏幕图标改好后恢复。")
    result = notify("lan_ip", domain, ip, text, dry_run=dry_run)
    _cli.typer.echo(f"{domain} → {seen or '—'} ≠ 本机 {ip}：{result.status}")


@_cli.app.command("zucai-prep")
def zucai_prep(
    run_date: str | None = _cli.typer.Option(None, "--run-date", help="YYYY-MM-DD,默认今天"),
    slot: str = _cli.typer.Option(
        "afternoon", "--slot",
        help="morning(11:00 早刷新) | afternoon(14:00 备料) | revision(18:30 复核)"),
    issue: str | None = _cli.typer.Option(
        None, "--issue", help="强制期号(手动补跑;省略则自动探测在售期)"),
    zucai_dir: Path = _ZUCAI_DIR_OPTION,
    output_dir: Path = _OUTPUT_DIR_OPTION,
    no_fetch: bool = _cli.typer.Option(False, "--no-fetch", help="不抓取,只用已落盘快照重算"),
    dispatch_telegram: bool = _cli.typer.Option(False, "--dispatch-telegram"),
) -> None:
    """传统足彩备料底座(有期才干活,无期发心跳)。**只出事实与确定性算术,不含判读。**

    旗 / 共振级 / 动作阶梯 / 票面一律留空——判断由主循环 Claude 产出,永不入脚本
    (26102 复盘:预生成的"初稿"会锚定后续判读)。
    """
    from nutmeg.decision.zucai_prep import run_zucai_prep

    result = run_zucai_prep(
        run_date=run_date, slot=slot, issue=issue,
        zucai_dir=zucai_dir, output_dir=output_dir,
        live_fetch=not no_fetch, dispatch=dispatch_telegram,
    )
    _cli.typer.echo(result.summary)
    for label, path in (("备料", result.prep_path), ("brief", result.brief_path),
                        ("位移", result.diff_path)):
        if path:
            _cli.typer.echo(f"  {label} → {path}")
    if result.status == "prepared" and result.issue:
        from nutmeg.agent.emitters import prep_done

        prep_done(Path(output_dir).parent, result.issue, slot, prep_path=result.prep_path,
                  diff_path=result.diff_path)
        # RSI 接线（2026-09-18）：备料完成 → 排当天义务 + 列待办。失败只打印，不影响备料。

        from nutmeg.decision.rsi_wiring import after_prep

        after_prep(issue=result.issue, day=(run_date or today_bj().isoformat()),
                   data_dir=Path(output_dir).parent)
    if not result.succeeded:
        raise _cli.typer.Exit(code=1)


@_cli.app.command("claude-auth-check")
def claude_auth_check() -> None:
    """定时任务用的 claude 无人值守认证自检：token 文件状态 + 真调一次（不打印 token）。

    2026-10-06 launchd 下钥匙串登录过期，深研/读者 B/解读句全挂；修法是
    `claude setup-token` 生成长期 token 放进私有文件（见 `claude_models`）。
    """
    from nutmeg.decision import claude_models

    r = claude_models.auth_check()
    source = {"token_file": "token 文件", "env": "环境变量",
              "inherited_login": "继承登录（钥匙串）"}[r["source"]]
    where = (f"{r['file']}，权限 {r['file_mode']}，写入 {r['file_age_days']} 天前"
             if r["file_exists"] else f"{r['file']} 不存在")
    if r["ok"]:
        _cli.typer.echo(f"claude 无人值守认证：ok｜来源 {source}｜{where}")
        if (r["file_age_days"] or 0) >= 330:
            _cli.typer.echo("⚠️ 长期 token 将满一年，提前用 `claude setup-token` 重新生成")
        return
    kind = "认证失败" if r["auth_failure"] else f"claude 退出码 {r['returncode']}"
    _cli.typer.echo(f"⚠️ claude {kind}｜来源 {source}｜{where}\n  {r['detail']}", err=True)
    _cli.typer.echo("  修法：普通终端运行 `claude setup-token`，把输出的 token 存进上面的文件"
                    "（chmod 600），再跑本命令", err=True)
    raise _cli.typer.Exit(code=1)


_OPS_RUN_LABEL_ARG = _cli.typer.Argument(..., help="作业名（com.nutmeg.<label>）")
_OPS_RUN_COMMANDS_ARG = _cli.typer.Argument(..., help="逐段执行的 shell 命令，每段一个参数")


@_cli.app.command("ops-run")
def ops_run(
    label: str = _OPS_RUN_LABEL_ARG,
    commands: list[str] = _OPS_RUN_COMMANDS_ARG,
    data_dir: Path = _AUDIT_DATA_DIR_OPTION,
) -> None:
    """launchd 作业包装：逐段跑、逐段记 `logs/runs.jsonl`、末行 NUTMEG_OK/FAILED 带时间戳。

    2026-10-12：plist 里 `;` 串联只让最后一段的退出码进 launchctl，`results` 段失败
    被 `settle` 段的 0 盖住。任一段失败仍跑完余段，最后退出 1。
    """
    from nutmeg.decision.ops_run import auth_alert, run_job

    def _alert(result) -> None:
        # 登录失效要 Jun 去终端动手：属于「需要人动作」的那类推送（2026-11-13 连挂两天没人知道）
        from nutmeg.notifications.notify import notify

        kind, key, text = auth_alert(result)
        notify(kind, key, "auth-failure", text,
               ledger=Path(data_dir) / "notifications" / "ledger.jsonl")

    code = run_job(label, list(commands), data_dir=Path(data_dir), cwd=Path.cwd(),
                   on_auth_failure=_alert)
    raise _cli.typer.Exit(code=code)


@_cli.app.command("ops-status")
def ops_status(
    data_dir: Path = _AUDIT_DATA_DIR_OPTION,
    openclaw_db: Path | None = _OPS_OPENCLAW_DB_OPTION,
) -> None:
    """今日状态页：launchd + OpenClaw + 不会自己消失的待办，一屏看全。**只读。**

    出生事故 2026-09-17（我自己踩的）：为判断链路健康，我 `tail` 了
    `decision.am.err.log`，看见一条 WAF 降级失败就报告「今天 08:00 成功、
    17:15 又跑出降级」。**两句都错**——那条错误是 9/15 的（文件 mtime 为证），
    17:15 只是当日数据文件的 mtime。根因是结构不是马虎：`NUTMEG_OK`/
    `NUTMEG_FAILED` 两行**不带时间戳**，out 与 err 各自追加，launchd 与
    OpenClaw 又各管一半链路。

    所以本页第一纪律：**每条结局都与它的时间证据并排打印**；拿不到时间
    就显示「无时间证据」，而不是默认它是今天的。
    """
    import json as _json
    import sqlite3
    from datetime import datetime as _datetime

    from nutmeg.decision.ops_status import (
        FAILED_MARK,
        CronStatus,
        PendingItem,
        agent_status,
        describe_schedule,
        format_status,
        iter_plists,
        launchctl_list,
        launchctl_running,
        parse_launchctl,
        stale_after_days,
        uninstalled_definitions,
    )

    def _read(path: Path) -> tuple[str, _datetime | None]:
        try:
            return path.read_text("utf-8", errors="replace")[-4000:], _datetime.fromtimestamp(
                path.stat().st_mtime
            )
        except OSError:
            return "", None

    listed = launchctl_list()
    loaded = parse_launchctl(listed)
    running = launchctl_running(listed)

    installed_dir = Path.home() / "Library" / "LaunchAgents"
    agents = []
    for plist, spec, error in iter_plists(installed_dir):
        if spec is None:
            # 坏 plist 也要露面（2026-10-13：decision.web 的 `&&` 没转义，状态页静默少一行）
            agents.append(agent_status(
                plist.stem, f"plist 解析失败：{error!r}"[:40],
                loaded=plist.stem in loaded, last_exit=loaded.get(plist.stem, ""),
                err_text=f"{FAILED_MARK} plist 解析失败 {error!r}",
                err_at=_datetime.fromtimestamp(plist.stat().st_mtime),
            ))
            continue
        label = str(spec.get("Label") or plist.stem)
        out_text, out_at = _read(Path(str(spec.get("StandardOutPath") or "")))
        err_text, err_at = _read(Path(str(spec.get("StandardErrorPath") or "")))
        schedule = describe_schedule(spec, minute_word="分钟")
        agents.append(agent_status(
            label, schedule,
            loaded=label in loaded, last_exit=loaded.get(label, ""),
            running=label in running,
            out_text=out_text, out_at=out_at, err_text=err_text, err_at=err_at,
            # 常驻服务的日志只在有访问/重启时更新，不按「久未更新」报警
            stale_after=(10**6 if spec.get("KeepAlive")
                         else stale_after_days(spec.get("StartCalendarInterval"))),
        ))

    jobs = []
    db_path = openclaw_db or (Path.home() / ".openclaw" / "state" / "openclaw.sqlite")
    if db_path.exists():
        try:
            with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
                for row in conn.execute(
                    "SELECT name, enabled, schedule_expr, last_run_status, "
                    "consecutive_errors, last_error FROM cron_jobs "
                    "WHERE lower(name) LIKE '%nutmeg%' ORDER BY schedule_expr"
                ):
                    jobs.append(CronStatus(
                        name=str(row[0]), enabled=bool(row[1]),
                        schedule=str(row[2] or ""), last_status=str(row[3] or ""),
                        consecutive_errors=int(row[4] or 0),
                        last_error=str(row[5] or ""),
                    ))
        except sqlite3.Error as error:
            jobs = []
            _cli.typer.echo(f"（OpenClaw 库读不出：{error}）")

    pending = []
    zucai = Path(data_dir) / "zucai"
    results_path = zucai / "official-results.json"
    results = {}
    if results_path.exists():
        results = _json.loads(results_path.read_text("utf-8"))
    ledger = Path(data_dir) / "betslips.jsonl"
    if ledger.exists():
        seen = set()
        for line in ledger.read_text("utf-8").splitlines():
            if not line.strip():
                continue
            slip = _json.loads(line)
            issue = str(slip.get("issue") or "")
            if not issue or issue in seen or slip.get("channel") == "jczq":
                continue
            seen.add(issue)
            if issue not in results:
                pending.append(PendingItem(
                    "待官方开奖", f"{issue}",
                    f"票 {slip.get('slip_id')} 已登记，official-results 无该期 —— "
                    "重跑 `nutmeg zucai-official --issue " + issue + "`",
                ))
    deadcode = Path(data_dir) / "analytics" / "deadcode" / "latest.json"
    if deadcode.exists():
        summary = _json.loads(deadcode.read_text("utf-8"))
        if summary.get("candidates"):
            pending.append(PendingItem(
                "死代码周报", str(summary.get("day")),
                f"{summary['candidates']} 个候选 / {summary['lines']} 行 → "
                f"analytics/deadcode/{summary.get('report')}（删前照 10-03 审计 §7 核对）",
            ))
    from nutmeg.decision.ops_run import failed_segments

    today = today_bj()
    _cli.typer.echo(format_status(
        agents, jobs, pending, today=today,
        segments=failed_segments(Path(data_dir), day=today.isoformat()),
        uninstalled=uninstalled_definitions(
            Path(__file__).resolve().parents[3] / "ops" / "launchd", installed_dir, loaded=loaded),
    ))


_SNAPSHOT_OUT_OPTION = _cli.typer.Option(None, "--out", help="另存一份 JSON（默认只打印）")
_SNAPSHOT_DAYS_OPTION = _cli.typer.Option(7, "--days", min=1, help="作业成败统计回看几天")


@_cli.app.command("ops-snapshot")
def ops_snapshot(
    data_dir: Path = _AUDIT_DATA_DIR_OPTION,
    out: Path | None = _SNAPSHOT_OUT_OPTION,
    days: int = _SNAPSHOT_DAYS_OPTION,
) -> None:
    """版图快照：代码规模、内核表、作业定义与装载、近几天作业成败、实验状态、待签积压。**只读。**

    系统版图页的数字原先靠手工逐项核查；这条命令把同一组数字出成一份 JSON，
    两次快照一比就知道结构变了什么。只数结构，不带票面、资金与账号。"""
    import json as _json
    import subprocess
    from datetime import datetime as _datetime
    from datetime import timedelta as _timedelta

    from nutmeg.decision import system_snapshot as snap
    from nutmeg.decision.ops_status import launchctl_list, parse_launchctl

    root = Path(__file__).resolve().parents[3]
    now = _datetime.now().astimezone()

    def _git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                              check=True).stdout

    def _leaves(command) -> int:
        subs = getattr(command, "commands", None)
        return sum(_leaves(c) for c in subs.values()) if subs else 1

    def _code() -> dict:
        return {**snap.code_stats(root),
                "cli_leaf_commands": _leaves(_cli.typer.main.get_command(_cli.app))}

    def _working_tree() -> dict:
        status = _git("status", "--porcelain").splitlines()
        return {"commit": _git("rev-parse", "--short", "HEAD").strip(),
                "tracked_modified": sum(not ln.startswith("??") for ln in status),
                "untracked_paths": sum(ln.startswith("??") for ln in status)}

    def _inbox() -> dict:
        from nutmeg.decision.proposals import inbox

        # 快照只读：不替人让到期提案落账（2026-11-19）
        return snap.inbox_stats(inbox(data_dir, today=now.date().isoformat(),
                                      settle_due=False))

    def _deadcode() -> dict:
        path = Path(data_dir) / "analytics" / "deadcode" / "latest.json"
        return _json.loads(path.read_text(encoding="utf-8"))

    doc = snap.snapshot({
        "working_tree": _working_tree,
        "code": _code,
        "kernel": lambda: snap.kernel_stats(Path(data_dir) / "ontology" / "ontology.db"),
        "launchd": lambda: snap.launchd_stats(
            root / "ops" / "launchd", Path.home() / "Library" / "LaunchAgents",
            loaded=parse_launchctl(launchctl_list())),
        "runs": lambda: snap.runs_stats(
            data_dir, since=(now.date() - _timedelta(days=days - 1)).isoformat()),
        "rsi": lambda: snap.rsi_stats(data_dir, root / "experiments" / "registry"),
        "inbox": _inbox,
        "deadcode": _deadcode,
    }, captured_at=now.isoformat(timespec="seconds"))
    text = _json.dumps(doc, ensure_ascii=False, indent=2)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    _cli.typer.echo(text)


@_cli.app.command("zucai-official")
def zucai_official(
    issue: str = _cli.typer.Option(..., "--issue", help="期号 如 26103"),
    zucai_dir: Path = _ZUCAI_DIR_OPTION,
) -> None:
    """官方赛果/奖金(gameNo=90,90分钟口径)——结算与回填的唯一权威源。

    ⚠️AET 守卫:赛果只取官方 lotteryDrawResult 串,永不接触 API-Football 的 goals
    (含加时;2026-08-11 博德实测 90' 2-2 / goals 3-2)。未开奖 → 明确报"尚未开奖",退出码 1。
    """
    from nutmeg.decision.zucai_official import (
        fetch_official,
        format_draw,
        record_official_result,
    )

    draw = fetch_official(issue)
    if draw is None:
        _cli.typer.echo(f"⚠️ {issue} 尚未开奖(官方列表未出现)——不可当作赛果为空")
        raise _cli.typer.Exit(code=1)
    _cli.typer.echo(format_draw(draw))
    _cli.typer.echo(f"  赛果串 → {record_official_result(draw, zucai_dir)}")


@_cli.app.command("decision-alias-propose")
def decision_alias_propose(
    run_date: str | None = _cli.typer.Option(None, "--run-date", help="YYYY-MM-DD（竞彩板）"),
    issue: str | None = _cli.typer.Option(
        None, "--issue", help="足彩期号：截短队名 → 种子实体（经 zgzcw 全名/同联赛前缀）"),
    output_dir: Path = _OUTPUT_DIR_OPTION,
    zucai_dir: Path = _ZUCAI_DIR_OPTION,
    apply: bool = _cli.typer.Option(False, "--apply", help="把'恰一个候选'的提案写入别名表"),
) -> None:
    """别名自愈提案器(Roadmap C1):audit 缺口 → 对手推断(确定性,零LLM) → 人一键确认。

    双边都未解析的场推断不了,如实报出;多候选/零候选只报告不写入。
    `--issue`(2026-10-08):足彩截短名(「埃因霍」「西班人」)写进种子实体 aliases——
    前提卡与深研 brief 靠它找到画像与 store id。
    """
    from nutmeg.decision.alias_propose import run_propose, run_propose_zucai

    if issue:
        _cli.typer.echo(run_propose_zucai(issue, zucai_dir, apply=apply))
        return
    if not run_date:
        raise _cli.typer.BadParameter("需要 --run-date 或 --issue")
    _cli.typer.echo(run_propose(run_date, output_dir, apply=apply))


@_cli.app.command("zucai-night-calibrate")
def zucai_night_calibrate(
    issue: str = _cli.typer.Option(..., "--issue", help="期号 如 26111"),
    date: str = _cli.typer.Option(
        ..., "--date",
        help="竞彩板面日 YYYY-MM-DD(jc-results 的键;北京凌晨场归前一天板面)"),
    zucai_dir: Path = _ZUCAI_DIR_OPTION,
    dispatch_telegram: bool = _cli.typer.Option(False, "--dispatch-telegram"),
    dry_run: bool = _cli.typer.Option(True, "--dry-run/--no-dry-run"),
):
    """夜间结果校准:板面日 jc-results→身份链→90'彩果→票面存活(不写 rx/scoreboard)。"""
    import hashlib

    report = run_night_calibrate(issue, date, zucai_dir)
    _cli.typer.echo(report)
    if not dispatch_telegram:
        return
    from nutmeg.notifications.notify import notify

    outcome = notify(
        "zucai.night-calibration", f"{issue}:{date}",
        hashlib.sha256(report.encode("utf-8")).hexdigest(), report, dry_run=dry_run,
    )
    _cli.typer.echo(f"notification: {outcome.status}")
    if not outcome.is_success:
        raise _cli.typer.Exit(code=1)


_EXPORT_OUT_OPTION = _cli.typer.Option(None, "--out", help="不给则打印到 stdout")


def _kernel_state_factory(output_dir: Path):
    """回放的内核读侧（与 decision-web 同一份）：判读与实票活在内核与登记簿里，不在 jsonl。"""
    from datetime import UTC, datetime

    from nutmeg.config.settings import get_settings
    from nutmeg.interfaces.decision_web_kernel import kernel_day_state, slips_for_date
    from nutmeg.ontology.wiring import build_ontology_kernel
    from nutmeg.product.repository import ProductReadRepository

    kernel = build_ontology_kernel(get_settings())
    kernel.initialize()
    repository = ProductReadRepository(kernel.engine)
    data_dir = Path(output_dir).parent          # .nutmeg-data/jczq → .nutmeg-data
    return lambda date: kernel_day_state(
        repository, date, as_of=datetime.now(UTC),
        slips=slips_for_date(data_dir, data_dir / "zucai", date))


@_cli.app.command("workbench-export")
def workbench_export(
    date: str = _cli.typer.Option(..., "--date"),
    output_dir: Path = _OUTPUT_DIR_OPTION,
    out: Path | None = _EXPORT_OUT_OPTION,
) -> None:
    """事件流 → Markdown 复盘底稿(只排版不总结)。

    走与网页回放同一份合并流（内核判读/实票在先，文件事件在后）；只读文件流会把判读与
    实票漏成「（无）」——day.settle 每天导出昨天，10-05 的 5 张实票就这样丢了。
    """
    from nutmeg.decision.workbench import read_events
    from nutmeg.decision.workbench_export import events_to_markdown

    try:
        kernel_events = _kernel_state_factory(Path(output_dir))(date)["events"]
        events = ([e for e in kernel_events if e.get("kind") != "attention"]
                  + read_events(Path(output_dir), date))
    except Exception as exc:  # noqa: BLE001 — 内核不可达时仍出文件流底稿，但要说出来
        _cli.typer.echo(f"⚠️ 内核读侧不可用，回放只含文件事件：{exc}", err=True)
        events = None
    md = events_to_markdown(Path(output_dir), date, events=events)
    if out:
        Path(out).write_text(md, encoding="utf-8")
        _cli.typer.echo(f"→ {out}")
    else:
        _cli.typer.echo(md)


@_cli.app.command("goals")
def goals(
    issue: str | None = _cli.typer.Option(None, "--issue", help="足彩期号（读最新一份备料里的 λ）"),
    day: str | None = _cli.typer.Option(None, "--day", help="竞彩板面日 YYYY-MM-DD"),
    data_dir: Path = _AUDIT_DATA_DIR_OPTION,
    format: str = _cli.typer.Option("md", "--format", help="md or json"),
) -> None:
    """进球分布（市场隐含，只展示）：每队四格 0/1/2/3+、总进球八档、最可能的主·客格。

    只读、零模型调用、不是判断：不进档位、条件、默认动作、死门与否决。分析包「§1 附表·进球分布」
    的数字只许取自这条命令的输出（禁嘴算）。来源与纪律见 `nutmeg/decision/goals_view.py`。
    """
    import json

    from nutmeg.decision.goals_view import day_view, issue_view, render_md

    if bool(issue) == bool(day):
        _cli.typer.echo("--issue 与 --day 给且只给一个", err=True)
        raise _cli.typer.Exit(code=2)
    if format not in ("md", "json"):
        _cli.typer.echo(f"invalid --format {format!r}: expected 'md' or 'json'", err=True)
        raise _cli.typer.Exit(code=2)
    view = issue_view(data_dir, issue) if issue else day_view(data_dir, day)
    _cli.typer.echo(json.dumps(view, ensure_ascii=False, indent=1) if format == "json"
                    else render_md(view), nl=format == "json")
    if view["errors"] and not view["rows"]:
        raise _cli.typer.Exit(code=1)
