"""CLI for the JCZQ board research bridge."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import typer

import nutmeg.interfaces.cli as _cli
from nutmeg.decision.research_runner import _claude_cli as _claude
from nutmeg.decision.rsi_wiring import _cli_invoke as _fulfill

research_app = typer.Typer(help="竞彩全板深研桥（headless）")
_cli.app.add_typer(research_app, name="research")
_DAY = typer.Option(..., "--day")
_JCZQ_DIR = typer.Option(Path(".nutmeg-data/jczq"), "--jczq-dir")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")
_S1_MODEL = typer.Option(None, "--model",
                         help="本地模型目录（如 .nutmeg-data/models/s1-t0-r3）：并排记模型概率")
_FINAL_SAMPLES = typer.Option(None, "--samples-table",
                              help="样本表（剔足彩同场用；默认仓库那份）")
_FINAL_CODES = typer.Option([], "--code", help="只做这几场（可重复）")
_TRIAL_OUT = typer.Option(None, "--out", help="对照报告同样的内容另存一份 JSON")


def _board_matches(day: str, data_dir: Path) -> list[dict]:
    from nutmeg.config.settings import AppSettings
    from nutmeg.ontology import build_ontology_kernel
    from nutmeg.ontology.identity.models import EntityType
    from nutmeg.ontology.ingest.sporttery import parse_sporttery_markets
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork
    from nutmeg.product.repository import ProductReadRepository

    data_dir = Path(data_dir).resolve()
    kernel = build_ontology_kernel(AppSettings(data_dir=data_dir))
    kernel.initialize()
    market_path = data_dir / "jczq" / "daily" / day / "sporttery_markets.json"
    market_doc = json.loads(market_path.read_text(encoding="utf-8"))
    code_by_match: dict[str, str] = {}
    league_by_match: dict[str, str] = {}
    with OntologyUnitOfWork(kernel.engine) as uow:
        for parsed in parse_sporttery_markets(market_doc, business_date=day):
            match_id = uow.identity.entity_by_external_id(
                EntityType.MATCH,
                provider=parsed.provider,
                external_id=parsed.external_id,
            )
            if match_id:
                code_by_match[match_id] = parsed.match_no
                league_by_match[match_id] = parsed.league_name

    start = datetime.fromisoformat(f"{day}T00:00:00+08:00").astimezone(UTC)
    rows = ProductReadRepository(kernel.engine).board_matches(
        start.isoformat(),
        (start + timedelta(days=2)).isoformat(),
        as_of=datetime.now(UTC).isoformat(),
    )
    return _board_rows(rows, codes=code_by_match, leagues=league_by_match)


def _board_rows(rows: list[dict], *, codes: dict[str, str], leagues: dict[str, str]) -> list[dict]:
    """内核的比赛行 → 板面行（只留销售表上有编号的场）。赛事名以内核为准；内核没给这场挂上
    赛事（多是欧冠、亚冠这类杯赛）时用体彩销售表自带的联赛简称，两边都没有就空着（2026-11-25）。"""
    return [
        {**row, "board_code": codes[row["match_id"]],
         "competition": row.get("competition") or leagues.get(row["match_id"]) or None}
        for row in rows
        if row["match_id"] in codes
    ]


def _profile_lookup(jczq_dir: Path, day: str, data_dir: Path | None = None,
                    lang: str = "zh"):
    from datetime import date

    from nutmeg.decision.entities import load_team_alias_table, profiles_for_board, resolve_team
    from nutmeg.decision.pool import zucai_pool_entries
    from nutmeg.decision.profile_notes import render_profile
    from nutmeg.decision.store import DecisionStore

    board_path = Path(jczq_dir) / "daily" / day / "jczq-legs-base.json"
    # 竞彩板缺（WAF 降级）时足彩并集池照样要研究：没有板就没有竞彩画像可查（2026-09-28）。
    board = (json.loads(board_path.read_text(encoding="utf-8"))
             if board_path.exists() else {"legs": {}})
    legs = list(board["legs"].values())
    # 足彩独有场次同样查画像（2026-10-08）：此前只查竞彩板，并集池的足彩场次 brief 永远是
    # 「画像（无）」——26136 十四份研究全写「画像为空」，而 store 里有其中 12 支队的画像
    if data_dir is not None:
        legs += [entry["leg"] for entry in zucai_pool_entries(day=day, data_dir=Path(data_dir))]
    teams = [team for leg in legs for team in (leg.get("home_team"), leg.get("away_team")) if team]
    profiles = profiles_for_board(
        DecisionStore(Path(jczq_dir) / "decision"),
        [str(leg.get("competition") or "") for leg in legs],
        teams,
    )
    # 只发当前有效的笔记（2026-12-14，26184 勒沃库森带着 11-04 的伤停进了 12-13 的研究）：
    # 退役的不发；时效笔记每族只发最新一天的、过了有效期的不发，发出的标「截至 <日>，须重核」。
    # 每条带 [key]（2026-12-15）：纠正时 supersedes 只能点这里给研究看过的键
    today = date.fromisoformat(day)
    # 按球队 id 建表：同一支队在竞彩板与足彩池各写一种译名时，两个名字都拿得到（2026-12-24）
    notes_by_id = {
        item["team_id"]: render_profile(item.get("profile_notes"), today, lang=lang,
                                           keys=True)
        for item in profiles["teams"]
    }
    table = load_team_alias_table()
    by_match = {
        leg["match_id"]: {
            "home": notes_by_id.get(resolve_team(str(leg.get("home_team") or ""), table), ""),
            "away": notes_by_id.get(resolve_team(str(leg.get("away_team") or ""), table), ""),
            # 前提纠正的落点（premise_corrections.subject）
            "home_id": resolve_team(str(leg.get("home_team") or ""), table),
            "away_id": resolve_team(str(leg.get("away_team") or ""), table),
        }
        for leg in legs
    }
    return lambda match_id: by_match.get(match_id, {})


@research_app.command("board")
def board(
    day: str = _DAY,
    jczq_dir: Path = _JCZQ_DIR,
    data_dir: Path = _DATA_DIR,
) -> None:
    from nutmeg.decision.jczq_board import build_board_legs

    # 空盘 / 未开售（RUNBOOK A1，2026-10-05）：decision-am 入库 0 场时没有 bold_odds.json，
    # 这里打印跳过而不是 FileNotFoundError（2026-10-08 提前拉周五板）。
    if not (Path(jczq_dir) / "daily" / day / "bold_odds.json").exists():
        typer.echo(f"{day} 空盘：跳过（无 bold_odds.json，板面未开售或 WAF 降级）")
        return
    doc = build_board_legs(day=day, matches=_board_matches(day, data_dir), jczq_dir=jczq_dir)
    typer.echo(f"{day} 板面 {len(doc['legs'])} 场 → jczq-legs-base.json（price_only）")


@research_app.command("run")
def run(
    day: str = _DAY,
    jczq_dir: Path = _JCZQ_DIR,
    data_dir: Path = _DATA_DIR,
    code: str | None = typer.Option(None, "--code"),
    budget: int | None = typer.Option(None, "--budget"),
    concurrency: int = typer.Option(2, "--concurrency", min=1),
    probe: bool = typer.Option(True, "--probe/--no-probe",
                               help="研究引用制：落盘前回抓来源 URL、核原句在页（只记录）"),
    lang: str | None = typer.Option(
        None, "--lang", help="深研用哪种语言写：zh｜en；缺省＝开关 NUTMEG_RESEARCH_LANG"),
    trial: bool = typer.Option(
        False, "--trial",
        help="英文试跑通道（要配 --lang en）：产物只落 <data-dir>/trials/research-en/，"
             "不刷新、不进 Read 与内核、不写画像库、不推送；开球后的比赛跳过"),
    trial_fields: bool = typer.Option(
        False, "--trial-fields",
        help="新表试跑通道（结构字段重写第 1 阶段）：中文、同一次调用多填一张事实表；"
             "产物只落 <data-dir>/trials/fields-v1/，同样不刷新、不进内核、不推送；"
             "开球后的比赛跳过。不能与 --trial 同用"),
) -> None:
    from nutmeg.decision.research_fields_trial import FIELDS_SUFFIX, FIELDS_TRIAL
    from nutmeg.decision.research_runner import (
        RESEARCH_DAILY_BUDGET,
        TRIAL_NAME,
        run_day,
        trial_root,
    )
    from nutmeg.decision.research_sources import fetch_pages, probe_sources

    if trial and trial_fields:
        typer.echo("--trial 与 --trial-fields 是两条试跑通道，一次只能走一条")
        raise typer.Exit(2)
    lang = "zh" if trial_fields else _research_lang(lang, trial)
    report = run_day(
        day=day,
        jczq_dir=jczq_dir,
        data_dir=data_dir,
        claude=_claude,
        fulfill=_fulfill,
        profile=_profile_lookup(jczq_dir, day, data_dir, lang=lang),
        budget=budget if budget is not None else RESEARCH_DAILY_BUDGET,
        code=code,
        concurrency=concurrency,
        probe=probe_sources if probe else None,
        pages=fetch_pages if probe else None,
        lang=lang,
        trial=trial or trial_fields,
        trial_name=FIELDS_TRIAL if trial_fields else TRIAL_NAME,
        prompt_suffix=FIELDS_SUFFIX if trial_fields else "",
    )
    if trial:
        typer.echo(f"英文试跑 → {trial_root(data_dir)}（现役目录不动；对照看 "
                   "`nutmeg research trial-report`）")
    if trial_fields:
        typer.echo(f"新表试跑 → {trial_root(data_dir, FIELDS_TRIAL)}（现役目录不动；读数看 "
                   "`uv run python experiments/s1_fields_phase1.py eval`）")
    for row in report["matches"]:
        suffix = f" {row['seconds']}s" if "seconds" in row else ""
        if row.get("urls_cited") is not None:
            suffix += (f" URL {row['urls_cited']}/{row['sites_cited']}站"
                       f" 收敛{'✓' if row.get('converged') else '◇'}")
        typer.echo(f"  {row['code']} {row['status']}{suffix}")
    typer.echo(
        f"used_attempts={report['used_attempts']} written={report['written']}"
    )
    if report.get("recovered"):
        typer.echo(f"接手上一轮断掉时已落盘的研究 {report['recovered']} 场（收尾已补）")
    if (report["written"] or report.get("recovered")) and not (trial or trial_fields):
        # 定时 sweep 只跑 `research run`：新研究落盘后若不重建 Read，F9 读不到该场、
        # 义务永远履约不了（2026-09-26 017–025 全漏）
        # 试跑不刷新：刷新会重建 Read、交内核、投影比对、重写信号面板与损耗台账、叫读者 B
        _refresh(day, data_dir)
    if report.get("auth_failed"):
        # 环境问题不是「今天没场次」：exit 1 让状态页变红（2026-10-06 launchd 下 OAuth 过期）。
        # 登录失效带「claude CLI 认证失败」字样（ops-run 据此发每日一条登录告警）；
        # 额度用尽不带——Jun 无需动手，不推（2026-11-17）
        if "auth" in (report.get("outage") or ["auth"]):
            typer.echo("⚠️ claude CLI 认证失败（登录过期）：本轮已停，未占预算、未记拒绝；"
                       "重新登录后再跑 `nutmeg research run`", err=True)
        else:
            typer.echo("⚠️ claude 额度用尽：本轮已停，未占预算、未记拒绝；"
                       "额度恢复后定时与路由会重跑", err=True)
        raise typer.Exit(code=1)


def _research_lang(lang: str | None, trial: bool) -> str:
    """`research run` 的语言：缺省跟开关。现役英文只在开关是 en 时放行；试跑只有英文。
    不合就一行提示、退出码 2，什么都不跑。"""
    from nutmeg.config.settings import AppSettings

    setting = AppSettings().research_lang
    chosen = (lang or setting).strip().lower()
    if chosen not in ("zh", "en"):
        typer.echo(f"--lang 只许 zh / en，实得 {lang!r}")
        raise typer.Exit(2)
    if trial and chosen != "en":
        typer.echo("--trial 是英文试跑通道：要配 --lang en")
        raise typer.Exit(2)
    if chosen == "en" and not trial and setting != "en":
        typer.echo("现役研究语言是 zh（开关 NUTMEG_RESEARCH_LANG，只由 Jun 改 .env）："
                   "英文只能走试跑 `--lang en --trial`")
        raise typer.Exit(2)
    return chosen


@research_app.command("trial-report")
def trial_report(day: str | None = typer.Option(None, "--day"),
                 issue: str | None = typer.Option(None, "--issue"),
                 out: Path | None = _TRIAL_OUT,
                 data_dir: Path = _DATA_DIR) -> None:
    """英文试跑对照（只读，不调模型）：现役中文研究与 `trials/research-en/` 里的英文研究逐场比——
    收拒份数、来源与原句（含原句语言）、覆盖缺项、轮数与秒数、结论字段与 rubric 各题两边一不一致。
    一期 14 场分不出哪种语言判断得更好，这份报告只验流水线。"""
    from nutmeg.decision.research_trial_report import build_report, render_report

    if bool(day) == bool(issue):
        typer.echo("--day 与 --issue 给且只给一个")
        raise typer.Exit(2)
    report = build_report(data_dir, day=day, issue=issue)
    typer.echo(render_report(report))
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        typer.echo(f"→ {out}")


def _refresh(day: str, data_dir: Path) -> None:
    from nutmeg.decision.judgment_projection import run_projection
    from nutmeg.decision.ontology_adapter import submit_reads
    from nutmeg.decision.pool import RefreshBusy, refresh_day

    try:
        summary = refresh_day(
            day=day,
            data_dir=Path(data_dir),
            made_at=datetime.now().astimezone().isoformat(timespec="seconds"),
            submit=submit_reads,
            # 判断唯一事实 P0：每次刷新后落内核 vs 文件比对（judgment-projection.json）
            project=lambda **board: run_projection(Path(data_dir), **board),
        )
    except RefreshBusy as exc:
        # 同一数据根同时只许一轮刷新；后到的会等，等到超时才到这里。没刷就是没刷：非零退出
        typer.echo(f"⚠️{exc}", err=True)
        raise typer.Exit(code=1) from exc
    jczq = summary["jczq"] or {"reads": 0, "submitted": 0}
    typer.echo(f"并集池刷新：竞彩 Read {jczq['reads']} 条（交本体 {jczq['submitted']}）")
    _echo_projection(jczq, indent="  ")
    for issue, row in summary["zucai"].items():
        typer.echo(f"  足彩 {issue}：Read {row['reads']} 条（交本体 {row['submitted']}）")
        for no, reason in (row.get("missing_market") or {}).items():
            typer.echo(f"    ⚠️场 {no} 未刷新：{reason}", err=True)
        _echo_projection(row, indent="    ")
        # 自动 legs-base 是机器初稿的输入；失败只进 summary 不打印，
        # launchd 日志里就看不见（2026-10-08）
        legs_base = str(row.get("legs_base") or "")
        if legs_base:
            mark = "⚠️" if legs_base.startswith("error") else ""
            typer.echo(f"    {mark}自动 legs-base：{legs_base}", err=bool(mark))
    if summary.get("signals_error"):
        typer.echo(f"⚠️信号面板未重写：{summary['signals_error']}", err=True)
    load = summary.get("team_load") or {}
    written = [p for p in [load.get("jczq"), *(load.get("zucai") or {}).values()] if p]
    if written:
        typer.echo(f"  损耗台账：{len(written)} 份")
    if summary.get("team_load_error"):
        typer.echo(f"⚠️损耗台账未重写：{summary['team_load_error']}", err=True)
    _read_pending(data_dir)
    _profile_writeback(day, data_dir)
    _first_impression(day, data_dir)


def _first_impression(day: str, data_dir: Path) -> None:
    """系统一盲看第一印象（F30，2026-12-22）：刷新末尾给当天并集池里还没有第一印象的研究补上
    （开球前才写，已有的不重问）。旁路：失败只告警、不改刷新的退出码；
    开关 `NUTMEG_FIRST_IMPRESSION`。"""
    from nutmeg.config.settings import AppSettings
    from nutmeg.decision import first_impression as fi
    from nutmeg.decision.profile_notes import day_research_targets

    if not AppSettings().first_impression:
        return
    try:
        report = fi.run_paths(day_research_targets(day, Path(data_dir)), data_dir=Path(data_dir))
    except Exception as exc:  # noqa: BLE001 第一印象是旁路，不能拖垮刷新
        typer.echo(f"⚠️第一印象失败（不影响刷新）：{exc}", err=True)
        return
    if report["todo"] or report["errors"]:
        typer.echo(_fi_summary(report), err=bool(report["missing"] or report["errors"]))


def _fi_summary(report: dict) -> str:
    fails = "、".join(f"{k} {v}" for k, v in report["failures"].items())
    line = (f"第一印象（F30，盲看）：问 {report['todo']} 份，计数 {report['counted']}、"
            f"研究重写另记 {report['later']}、缺 {report['missing']}"
            + (f"（{fails}；开球前下一次刷新补）" if fails else ""))
    if report["errors"]:
        line += f"；出错 {len(report['errors'])} 份：{report['errors'][0]}"
    return line


@research_app.command("first-impression")
def first_impression_cmd(
        day: str | None = typer.Option(None, "--day",
                                       help="当天并集池（竞彩板 + 当天截止的足彩期）"),
        issue: str | None = typer.Option(None, "--issue"),
        code: str | None = typer.Option(None, "--code", help="只做这一场（文件名里的场次）"),
        workers: int = typer.Option(6, "--workers", min=1),
        dry_run: bool = typer.Option(False, "--dry-run", help="只数要问几份、为什么跳过，不调模型"),
        data_dir: Path = _DATA_DIR) -> None:
    """系统一盲看第一印象（F30，影子）：每份深研删价后交 Haiku（claude-haiku-5-5），答热门 90 分钟
    赢的概率（B 题与五类形态只作描述），写侧车 `fi-<场次>.json` / `<期>-fi-m<N>.json`。开球后不写；
    每场以第一份完整研究那次为计数版本，研究重写另记、不改计数版本；失败记「缺」，下一次再补。
    研究原件只读；不进 belief、档位、票面、胆表、人裁清单。`research run` / `research refresh` 的
    刷新末尾已自动跑这一步，这条命令给手动补与 `--dry-run` 看。"""
    from nutmeg.config.settings import AppSettings
    from nutmeg.decision import first_impression as fi
    from nutmeg.decision.profile_notes import day_research_targets, issue_research_targets

    if bool(day) == bool(issue):
        typer.echo("--day 与 --issue 给且只给一个")
        raise typer.Exit(2)
    targets = (day_research_targets(day, Path(data_dir)) if day
               else issue_research_targets(str(issue), Path(data_dir)))
    if code is not None:
        targets = [t for t in targets if code in Path(t[0]).name]
    if not dry_run and not AppSettings().first_impression:
        typer.echo("第一印象的开关关着（NUTMEG_FIRST_IMPRESSION）；先看要问几份加 --dry-run")
        raise typer.Exit(2)
    report = fi.run_paths(targets, data_dir=Path(data_dir), workers=workers, dry_run=dry_run)
    for row in report["rows"]:
        typer.echo(f"  {row['file']} {row['status']}"
                   + (f"｜{fi.line_for(row['row'])}" if row.get("row") else ""))
    skipped = "；".join(f"{k} {v}" for k, v in report["skipped"].items())
    if dry_run:
        typer.echo(f"要问 {report['todo']} 份（每份一次无联网调用）"
                   + (f"；跳过：{skipped}" if skipped else ""))
        return
    typer.echo(_fi_summary(report) + (f"；跳过：{skipped}" if skipped else ""))
    if report["errors"]:
        raise typer.Exit(code=1)


def _profile_writeback(day: str, data_dir: Path) -> None:
    """研究落盘后把分析员核实的双方当前状态写回画像（2026-12-14）。每次刷新都跑：
    定时 `research run` 写的、主循环子 agent 手写进同一路径的研究都在这里回写；同 key 同内容
    跳过，所以重复跑不改 store。失败只告警，不挡刷新。"""
    from nutmeg.decision.profile_notes import day_research_targets, writeback_targets
    from nutmeg.decision.store import DecisionStore

    try:
        store = DecisionStore(Path(data_dir) / "jczq" / "decision")
        report = writeback_targets(store, day_research_targets(day, Path(data_dir)))
    except Exception as exc:  # noqa: BLE001 画像回写是旁路，不能拖垮刷新
        typer.echo(f"⚠️画像回写失败（不影响刷新）：{exc}", err=True)
        return
    if report["files"]:
        typer.echo(f"画像回写：研究 {report['files']} 份，新写 {report['written']} 条"
                   + (f"，跳过 {len(report['skipped'])} 处" if report["skipped"] else ""))


def _read_pending(data_dir: Path) -> None:
    """研究刚落盘：让读者 B 趁开球前读完（2026-10-05）。侧车已在的跳过；失败不挡刷新。"""
    from nutmeg.decision.rubric_reader import pending_research, read_many

    try:
        paths = pending_research(Path(data_dir))
        if not paths:
            return
        out = read_many(paths, workers=4)
    except Exception as exc:  # noqa: BLE001 读者 B 是旁路，不能拖垮刷新
        typer.echo(f"⚠️读者 B 开球前补读失败（不影响刷新）：{exc}", err=True)
        return
    typer.echo(f"读者 B 开球前补读：读 {len(out['done'])} · 失败 {len(out['failed'])}"
               f"（待读 {len(paths)} 份）")


def _echo_projection(row: dict, *, indent: str) -> None:
    if row.get("projection"):
        typer.echo(f"{indent}投影比对：{row['projection']}")
    if row.get("projection_error"):
        typer.echo(f"{indent}⚠️投影比对失败（不影响刷新）：{row['projection_error']}")


@research_app.command("refresh")
def refresh(day: str = _DAY, data_dir: Path = _DATA_DIR) -> None:
    """并集样本池刷新（Jun 2026-09-27）：两渠道重建 Read，未开球场次自动交本体。"""
    _refresh(day, data_dir)


@research_app.command("intake")
def intake(
    day: str = _DAY,
    jczq_dir: Path = _JCZQ_DIR,
    write: bool = typer.Option(False, "--write"),
) -> None:
    from nutmeg.decision.jczq_reads import intake_board

    if not (Path(jczq_dir) / "daily" / day / "jczq-legs-base.json").is_file():
        typer.echo(f"{day} 无竞彩板面（空盘）：入库跳过")
        return
    report = intake_board(day=day, jczq_dir=jczq_dir, write=write)
    suffix = "" if write else "（预演，未写）"
    typer.echo(f"入库 {len(report['ok'])} 场: {' '.join(report['ok'])}{suffix}")
    for code, messages in report["failed"].items():
        typer.echo(f"  ✗ {code}: {'; '.join(messages)}")


@_cli.app.command("jczq-build-reads")
def jczq_build_reads(
    day: str = _DAY,
    jczq_dir: Path = _JCZQ_DIR,
    made_at: str | None = typer.Option(None, "--made-at"),
) -> None:
    from nutmeg.decision.jczq_reads import build_jczq_reads

    if not (Path(jczq_dir) / "daily" / day / "jczq-legs-base.json").is_file():
        # 空盘日：竞彩没有 Read 可建；足彩并集池照常刷新（`research run` 已刷过一次，幂等）
        typer.echo(f"{day} 无竞彩板面（空盘）：竞彩 Read 跳过，只刷新并集池")
        _refresh(day, Path(jczq_dir).parent)
        return
    reads = build_jczq_reads(
        day=day,
        jczq_dir=jczq_dir,
        made_at=made_at or datetime.now().astimezone().isoformat(timespec="seconds"),
    )
    typer.echo(f"{day} 草稿 Read {len(reads)} 条 → daily/{day}/reads.json")
    # 判断唯一事实 P2（2026-10-01）：建完就交本体、再从内核投影覆盖文件，
    # 不再有手工 decision-read 这一步
    _refresh(day, Path(jczq_dir).parent)


@_cli.app.command("jczq-combos")
def jczq_combos(
    day: str = _DAY,
    jczq_dir: Path = _JCZQ_DIR,
    max_legs: int = typer.Option(4, "--max-legs", min=2),
    max_notes: int = typer.Option(4, "--max-notes", min=1),
    top: int = typer.Option(10, "--top", min=1),
    max_pool: int = typer.Option(
        12, "--max-pool", min=2,
        help="只在判断概率最高的 N 条腿里枚举（周末 23 场板全枚举要几小时）"),
) -> None:
    """竞彩只放判断腿（Jun 2026-09-27）：深研过的未开球场次，按判断概率排序，不设赔率目标。"""
    from nutmeg.decision.jczq_combos import enumerate_combos, judgment_legs

    legs = judgment_legs(day=day, jczq_dir=jczq_dir,
                         now=datetime.now().astimezone().isoformat(timespec="seconds"))
    typer.echo(f"{day} 判断腿 {len(legs)} 条（仅深研且未开球；无总进球腿）")
    for leg in legs:
        b, p = leg["belief"], leg["prior"]
        moved = max(abs(b[k] - p[k]) for k in b) * 100
        typer.echo(f"  {leg['code']} {leg['name']} 判断 主{b['home']*100:.1f}/平{b['draw']*100:.1f}"
                   f"/客{b['away']*100:.1f}（偏离市场 {moved:.1f}pp）")
    for combo in enumerate_combos(legs, max_legs=max_legs, max_notes=max_notes, top=top,
                                  max_pool=max_pool):
        text = " + ".join(
            f"{leg['code']}{'让' + leg['line'] if leg['market'] == 'hhad' else ''}:{leg['faces']}"
            for leg in combo["legs"])
        typer.echo(f"P={combo['p']*100:5.1f}%  {combo['notes']}注  全中赔率≈{combo['odds']:.2f}"
                   f"  每元回报≈{combo['return_per_yuan']:.2f}  {text}")


@research_app.command("signals")
def signals(day: str = _DAY, data_dir: Path = _DATA_DIR) -> None:
    """信号面板（Jun 2026-09-27）：研究原判、主循环改判、两渠道研究分歧、未定价事件、改判得失。"""
    from nutmeg.decision.signals import write_signals

    path = write_signals(day=day, data_dir=Path(data_dir))
    typer.echo(path.read_text(encoding="utf-8"))
    typer.echo(f"→ {path}")


@research_app.command("override")
def override(
    day: str = _DAY,
    code: str = typer.Option(..., "--code", help="竞彩编号如 周日003，或足彩 26133-04"),
    note: str = typer.Option(..., "--note", help="改判理由（必填，自由文本）"),
    reason: str | None = typer.Option(
        None, "--reason", help="封闭理由：new_official_info | evidence_tier_too_low | priced_in "
                               "| research_contradiction | market_only"),
    market: bool = typer.Option(False, "--market", help="回到市场（不拨动）"),
    items_json: str | None = typer.Option(
        None, "--items-json", help="改判落到 rubric 项：{\"F_absence_home\": {\"p\": 0.9, "
                                   "\"source\": …, \"captured_at\": …}, …}"),
    tilt_json: str | None = typer.Option(None, "--tilt-json",
                                         help="旧式 tilt JSON（只给无 rubric 的研究）"),
    data_dir: Path = _DATA_DIR,
) -> None:
    """主循环改判：记进 overrides.jsonl，研究原件不动（2026-09-27）；记完立刻刷新，
    改判随即成为内核里一条 kind=override 的新 revision（判断唯一事实 P1，2026-10-01）。
    2026-10-02 判断 rubric r1：有 rubric 的研究，改判必须落到项（--items-json + --reason）
    或 --market。"""
    from nutmeg.decision.overrides import record_override

    given = sum(1 for x in (market, items_json is not None, tilt_json is not None) if x)
    if given != 1:
        raise typer.BadParameter("--market / --items-json / --tilt-json 三选一")
    refresh_for = day
    kickoff = None
    if "-" in code and code[:5].isdigit():
        issue, no = code.split("-", 1)
        zdir = Path(data_dir) / "zucai"
        path = zdir / f"{issue}-research-m{int(no)}.json"
        prior = json.loads((zdir / f"{issue}-store-ids.json").read_text("utf-8"))[
            str(int(no))]["fair"]
        issue_doc = json.loads((zdir / f"{issue}-issue.json").read_text("utf-8"))
        refresh_for = str(issue_doc.get("sale_deadline") or "")[:10] or day
        for m in issue_doc.get("matches") or []:
            if str(m.get("match_no")) == str(int(no)) and m.get("kickoff_bj"):
                kickoff = str(m["kickoff_bj"]).replace(" ", "T")
    else:
        day_dir = Path(data_dir) / "jczq" / "daily" / day
        path = day_dir / f"research-{code}.json"
        leg = json.loads((day_dir / "jczq-legs-base.json").read_text("utf-8"))["legs"][code]
        prior, kickoff = leg["fair"], leg.get("kickoff_bj")
    try:
        row = record_override(
            path, tilt=json.loads(tilt_json) if tilt_json else None,
            items=json.loads(items_json) if items_json else None, reason=reason,
            to_market=market, note=note, kickoff=kickoff,
            at=datetime.now().astimezone().isoformat(timespec="seconds"),
            judge="claude-main-loop", prior=prior)
    except ValueError as exc:
        typer.echo(f"override error: {exc}")
        raise typer.Exit(code=2) from exc
    typer.echo(f"已记改判 {code}［{row['reason']}］：研究原判 {row['research_belief']} → "
               f"终判 {row['final_belief']}")
    _refresh(refresh_for, data_dir)


@research_app.command("fact-check")
def fact_check(day: str | None = typer.Option(None, "--day"),
               issue: str | None = typer.Option(None, "--issue"),
               code: str | None = typer.Option(None, "--code", help="只核这一场（文件名里的场次）"),
               concurrency: int = typer.Option(4, "--concurrency", min=1),
               everything: bool = typer.Option(False, "--all",
                                               help="全部场都核（默认只核可单选档 A/B/b）"),
               data_dir: Path = _DATA_DIR) -> None:
    """承重事实的独立检索核验（只记录）：每份研究取最重的三条事件陈述，不给原来源，
    另起一次检索逐条核对，写 `factcheck-<场次>.json`。今天核过、研究没换的跳过。
    默认只核可单选档（系统 P ≥57%）：r3 下研究事实只决定能不能单，其余场核了也不改决定。
    足彩截止日备料后自动跑（`rsi_wiring.after_prep`）；竞彩要手动；常驻路由按定时器与晚到研究起。
    同一期（日）同时只许一份在核：后到的等前一份跑完，再按边车只核没核过的，不重复花钱。"""
    if bool(day) == bool(issue):
        typer.echo("--day 与 --issue 给且只给一个")
        raise typer.Exit(2)
    lock = _fact_check_lock(data_dir, day=day, issue=issue)
    try:
        _fact_check_locked(day=day, issue=issue, code=code, concurrency=concurrency,
                           everything=everything, data_dir=data_dir)
    finally:
        lock.close()


def _fact_check_lock(data_dir: Path, *, day: str | None, issue: str | None):
    """期次（竞彩按日）排他锁，拿不到就等（2026-11-17：路由与备料链可能同时起核验，
    两份都在边车落盘前判「要核」，同一份研究付两次检索费、边车后写的盖先写的）。"""
    import fcntl

    base = (Path(data_dir) / "zucai" if issue
            else Path(data_dir) / "jczq" / "daily" / str(day))
    base.mkdir(parents=True, exist_ok=True)
    handle = open(base / f".fact-check-{issue or 'day'}.lock", "a")  # noqa: SIM115 — 持有到核完
    fcntl.flock(handle, fcntl.LOCK_EX)
    return handle


def _fact_check_locked(*, day: str | None, issue: str | None, code: str | None,
                       concurrency: int, everything: bool, data_dir: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime

    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.fact_check import (
        check_file,
        issue_candidates,
        issue_research,
        needs_check,
        single_candidates,
        summarize,
    )
    from nutmeg.decision.rubric_reader import research_files

    now = datetime.now(BJ).isoformat(timespec="seconds")
    # 按期：与状态卡同一定位（含落在竞彩目录的并集池研究）；按日：当天竞彩目录
    paths = issue_research(data_dir, issue) if issue else research_files(data_dir, day=day)
    if not everything:
        chosen = (issue_candidates(data_dir, issue, paths) if issue
                  else single_candidates(paths, data_dir=data_dir, day=day))
        if chosen is None:
            typer.echo("没有 legs-base（先跑 research refresh），不核；要全核加 --all")
            return
        if len(chosen) < len(paths):
            typer.echo(f"  不在可单选档 {len(paths) - len(chosen)} 份，不核（要全核加 --all）")
        paths = chosen
    todo = []
    for path in paths:
        if code is not None and code not in path.name:
            continue
        if needs_check(path, today=now[:10]):
            todo.append(path)
        else:
            typer.echo(f"  {path.name} 今天已核过，跳过")

    def one(path):
        # 并集池研究的事件默认只归竞彩日线程；按期核时期次线程也要收到（反证推送按期次看）
        also = (f"zucai:{issue}",) if issue and path.parent.name != "zucai" else ()
        try:
            return path, check_file(path, now=now, also=also), None
        except ValueError as exc:
            return path, None, exc

    docs, failed = [], 0
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        for path, doc, exc in pool.map(one, todo):
            if exc is not None:
                failed += 1
                typer.echo(f"  ⚠️ {path.name}：{exc}")
            elif doc is None:
                typer.echo(f"  {path.name} 没有事件陈述，不核")
            else:
                docs.append(doc)
                for check in doc["checks"]:
                    typer.echo(f"  {path.name} [{check['verdict']}] {check['claim'][:50]}"
                               f" ← {check['url'][:70]}")
    out = summarize(docs)
    typer.echo(f"核验 {out['files']} 份 {out['claims']} 条：证实 {out['confirmed']}、"
               f"相反 {out['contradicted']}（其中反证晚于研究 {out['contradicted_later']}）、"
               f"查不到 {out['not_found']}"
               + (f"；⚠️未检索 {out['no_search']} 份" if out["no_search"] else "")
               + (f"；失败 {failed} 份" if failed else ""))
    if failed:
        # 2026-11-17 S5 前置：此前全失败也退 0，ops-run 看不出核验坏了
        raise typer.Exit(code=1)


@research_app.command("fact-flags")
def fact_flags(day: str | None = typer.Option(None, "--day"),
               issue: str | None = typer.Option(None, "--issue"),
               data_dir: Path = _DATA_DIR) -> None:
    """每场的反证归位（只读）：落在锚方 → 六条件④不得记 ✓、只许降档；落在弱方 → 洞待核。
    分析包 §0 原样抄这一段。"""
    from nutmeg.decision.fact_check import flags, issue_research
    from nutmeg.decision.rubric_reader import research_files

    if bool(day) == bool(issue):
        typer.echo("--day 与 --issue 给且只给一个")
        raise typer.Exit(2)
    out = flags(issue_research(data_dir, issue) if issue
                else research_files(data_dir, day=day))
    head = f"事实反证 {issue or day}：已核 {out['checked']} 份，反证 {len(out['rows'])} 场"
    if out["unchecked"]:
        head += f"；未核 {len(out['unchecked'])} 份（{'、'.join(out['unchecked'][:14])}）"
    typer.echo(head + "（核验员也会错，只读原句、按规则降不升）")
    for row in out["rows"]:
        typer.echo(f"  {row['match']} {row['name'][:40]}：{row['rule']}")
        for hit in row["hits"]:
            when = f"，页面 {hit['published']}" + ("（晚于研究）" if hit["later"] else "") \
                if hit["published"] else ""
            typer.echo(f"    · {hit['where']}「{hit['claim'][:40]}」← {hit['url'][:70]}"
                       f"「{hit['quote'][:60]}」{when}")


def _supplement_paths(*, day: str | None, issue: str | None, data_dir: Path) -> list[Path]:
    from nutmeg.decision.fact_check import issue_research
    from nutmeg.decision.rubric_reader import research_files

    if bool(day) == bool(issue):
        typer.echo("--day 与 --issue 给且只给一个")
        raise typer.Exit(2)
    return issue_research(data_dir, issue) if issue else research_files(data_dir, day=day)


@research_app.command("types")
def types(day: str | None = typer.Option(None, "--day"),
          issue: str | None = typer.Option(None, "--issue"),
          model: Path | None = _S1_MODEL,
          data_dir: Path = _DATA_DIR) -> None:
    """系统一的类型卡：每份研究按它当时看到的市场价，算各比赛类型的市场隐含概率，过门槛的类
    记为「点到」，写 `s1-<场次>.json`。只决定补充考虑问什么，不动 belief、不拦票。
    `--model`：再用本地模型读一遍深研文字，卡里并排记 `model` 一栏（影子：不改「点到」）。
    模型要 torch 与 gliner2：`uv run --with "gliner2[train]==2.2.0" nutmeg research types …`。"""
    from nutmeg.decision import match_types as mt
    from nutmeg.decision import s1_market, s1_model
    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.research_supplement import card_fair, write_card

    paths = _supplement_paths(day=day, issue=issue, data_dir=data_dir)
    add = None
    if model is not None:
        try:
            scorer = s1_model.load_scorer(model)
        except s1_model.S1ModelUnavailable as exc:
            typer.echo(str(exc))
            raise typer.Exit(2) from exc
        loaded = s1_model.load(model)

        def add(research, probs, path):
            return s1_model.model_block(loaded, research, probs, scorer=scorer,
                                        fair=card_fair(research, path)[0],
                                        over25=s1_market.card_over25(path))

    now = datetime.now(BJ).isoformat(timespec="seconds")
    names = {t.id: t.name for t in mt.TYPES}
    hit = 0
    for path in paths:
        card = write_card(path, now=now,
                          model=(lambda r, p, _path=path: add(r, p, _path)) if add else None)
        hit += bool(card["flagged"])
        probs = card["probs"]
        shown = "、".join(f"{names[i]} {round(100 * probs[i])}%" for i in card["flagged"])
        extra = ""
        if card.get("model"):
            extra = s1_model.model_line(card["model"]["probs"], names)
        typer.echo(f"  {path.name} {shown or '—'}{extra}")
    typer.echo(f"系统一 {len(paths)} 份，点到 {hit} 份（类型表 {mt.VERSION}，{len(mt.TYPES)} 类）"
               + (f"；模型 {loaded.version}（影子）" if model is not None else ""))


_S1_SAMPLES = typer.Option(Path("experiments/decision-samples-v1.jsonl"), "--samples")
_S1_SCORES = typer.Option(Path("experiments/s1-scores.json"), "--scores")
_S1_MODEL_DIR = typer.Option(None, "--model-dir", help="缺省取截止日 ≤ 今天的最新模型")


def _pp(x: float) -> str:
    return f"{x * 100:+.2f}pp"


@research_app.command("s1-fit")
def s1_fit_cmd(cutoff: str = typer.Option(..., "--cutoff", help="只用这一天之前开球的样本"),
               samples: Path = _S1_SAMPLES, scores: Path = _S1_SCORES,
               boot: int = typer.Option(300, "--boot", min=0),
               skip_existing: bool = typer.Option(False, "--skip-existing",
                                                  help="模型目录已存在就跳过（月初定时作业用）"),
               external: bool = typer.Option(
                   True, "--external/--no-external",
                   help="顺带拟合外部场版（价格层与赛程层用外部联赛表，影子）；外部表不在就跳过"),
               data_dir: Path = _DATA_DIR) -> None:
    """系统一工作版：局面 × 目标的收缩校准（岭回归，按比赛日分组交叉验证选强度）。
    写 `models/s1-situ-<cutoff>/model.json`（新目录，已存在就拒绝）。影子：不进 belief。
    另写外部场版 `models/s1-ext-<cutoff>/model.json`（2026-12-03，同为影子，并排比）。"""
    from nutmeg.decision import s1_monthly as sm
    from nutmeg.decision.s1_situations import NAMES

    if skip_existing and sm.model_dir_for(data_dir, cutoff).exists():
        typer.echo(f"{sm.model_dir_for(data_dir, cutoff)} 已存在，跳过")
    else:
        _s1_fit_live(sm, NAMES, cutoff=cutoff, samples=samples, scores=scores, boot=boot,
                     data_dir=data_dir)
    if external:
        _s1_fit_external(NAMES, cutoff=cutoff, boot=boot, data_dir=data_dir)


def _s1_fit_external(names: dict, *, cutoff: str, boot: int, data_dir: Path) -> None:
    from nutmeg.decision import s1_calib_ext as sx
    from nutmeg.decision.s1_monthly import MODE

    if sx.model_dir_for(data_dir, cutoff).exists():
        typer.echo(f"{sx.model_dir_for(data_dir, cutoff)} 已存在，跳过")
        return
    try:
        out = sx.fit_and_save(data_dir, cutoff=cutoff, boot=boot)
    except ValueError as exc:
        typer.echo(f"{exc}：外部场版跳过")
        return
    model = json.loads((out / "model.json").read_text(encoding="utf-8"))
    typer.echo(f"外部场版 {out}（截止 {cutoff}，外部场 {model['rows']['n']} 行，影子）")
    for m in model["targets"].values():
        if "beta" not in m:
            typer.echo(f"  {m['name']}：跳过（{m['skipped']}）")
            continue
        top = sorted(m["beta"].items(), key=lambda kv: -abs(kv[1]))[:3]
        tops = "、".join(f"{names[f]} {_pp(b)}" for f, b in top if abs(b) >= 1e-4) or "无"
        d = m["oof_vs_market"]
        typer.echo(f"  {m['name']}：{MODE[m['mode']]} n={m['n']} 常数 {_pp(m['b0'])}；"
                   f"折外误差对市场 {d['rel_pct']:+.2f}% [{d['rel_ci'][0]:+.2f}, "
                   f"{d['rel_ci'][1]:+.2f}]；局面 {tops}")


def _s1_fit_live(sm, NAMES: dict, *, cutoff: str, samples: Path, scores: Path, boot: int,
                 data_dir: Path) -> None:
    try:
        out = sm.fit_and_save(data_dir, cutoff=cutoff, samples=samples, scores=scores, boot=boot)
    except (FileExistsError, ValueError) as exc:
        typer.echo(str(exc))
        raise typer.Exit(2) from exc
    model = json.loads((out / "model.json").read_text(encoding="utf-8"))
    typer.echo(f"系统一工作版 {out}（截止 {cutoff}，样本指纹 {model['fingerprint']}）")
    for m in model["targets"].values():
        if "beta" not in m:
            typer.echo(f"  {m['name']}：跳过（{m['skipped']}）")
            continue
        top = sorted(m["beta"].items(), key=lambda kv: -abs(kv[1]))[:3]
        tops = "、".join(f"{NAMES[f]} {_pp(b)}" for f, b in top if abs(b) >= 1e-4) or "全部收缩到 0"
        d = m["oof_vs_market"]
        mode = {"market": "照市场", "intercept": "只校准常数", "situations": "局面修正"}[m["mode"]]
        if m["mode"] == "market":
            fitted = "、".join(
                f"{NAMES[f]} {_pp(b)}" for f, b in
                sorted(m["beta_fit"].items(), key=lambda kv: -abs(kv[1]))[:3] if abs(b) >= 1e-4)
            tops = "未启用；拟合值 " + (fitted or "全部 0")
        typer.echo(f"  {m['name']}：{mode} n={m['n']} λ={m['lam']:g} 整体校准 {_pp(m['b0_fit'])}；"
                   f"折外误差对市场 {d['rel_pct']:+.2f}% [{d['rel_ci'][0]:+.2f}, "
                   f"{d['rel_ci'][1]:+.2f}]；局面 {tops}")


@research_app.command("s1-hot57")
def s1_hot57_cmd(cutoff: str = typer.Option(..., "--cutoff", help="只用这一天之前开球的样本"),
                 curve: bool = typer.Option(True, "--curve/--no-curve",
                                            help="顺带按周界往前回放（与学习曲线同一组周界）"),
                 curve_name: str | None = typer.Option(None, "--curve-name",
                                                       help="回放读数的目录名前缀（缺省截止日）"),
                 samples: Path = _S1_SAMPLES, scores: Path = _S1_SCORES,
                 boot: int = typer.Option(300, "--boot", min=0),
                 data_dir: Path = _DATA_DIR) -> None:
    """系统一·≥57% 热门影子版（2026-12-17）：只用 ≥57% 热门的训练行拟合「热门胜」，方法同工作版。
    写 `models/s1-hot57-<cutoff>/model.json` 与回放读数 `s1/curve/<cutoff>-hot57/`（都只新增）。
    影子：不进 belief、不改档位 / 许可 / 默认动作 / 票，页面不显示。"""
    from nutmeg.decision import s1_monthly as sm

    views, _ = sm.load_views(samples, scores, data_dir=data_dir)
    _s1_hot57(views, cutoff=cutoff, curve=curve, curve_name=curve_name, samples=samples,
              boot=boot, data_dir=data_dir)


def _s1_hot57(views, *, cutoff: str, curve: bool, curve_name: str | None, samples: Path,
              boot: int, data_dir: Path) -> None:
    from nutmeg.decision import s1_hot as sh
    from nutmeg.decision import s1_monthly as sm
    from nutmeg.decision import s1_weekly as sw

    out = sh.model_dir_for(data_dir, cutoff)
    if out.exists():
        typer.echo(f"{out} 已存在，跳过拟合")
    else:
        try:
            out = sh.fit_and_save(data_dir, cutoff=cutoff, views=views, samples=str(samples),
                                  fingerprint=sm.fingerprint(samples), boot=boot)
        except ValueError as exc:
            typer.echo(f"≥57% 影子版跳过：{exc}")
            return
        typer.echo(f"≥57% 热门影子版 {out}（截止 {cutoff}，影子）")
    model = json.loads((out / "model.json").read_text(encoding="utf-8"))
    for line in sh.render_fit(model):
        if line.startswith("|") or line.startswith("≥57%") or line.startswith("成对差"):
            typer.echo(f"  {line}")
    if not curve:
        return
    weeks = sw.curve_weeks(views, last_day=sw.plus(cutoff, -1))
    try:
        got = sh.write_curve(data_dir, name=f"{curve_name or cutoff}-hot57", views=views,
                             weeks=weeks, model=model)
    except FileExistsError as exc:
        typer.echo(f"{exc}，跳过")
        return
    typer.echo(f"≥57% 影子版回放 {got['dir']}/curve.md（{len(weeks)} 个周界）")
    for k, name in sh.VARIANTS:
        pl = got["pooled"].get(k) or {}
        if "raw_pct" in pl:
            typer.echo(f"  {name}：n={pl['n']} 现役规则 {pl['live_pct']:+.2f}% "
                       f"拟合值 {pl['raw_pct']:+.2f}% "
                       f"[{pl['raw_ci'][0]:+.2f}, {pl['raw_ci'][1]:+.2f}]")


@research_app.command("situations")
def situations_cmd(day: str | None = typer.Option(None, "--day"),
                   issue: str | None = typer.Option(None, "--issue"),
                   model_dir: Path | None = _S1_MODEL_DIR,
                   samples: Path = _S1_SAMPLES, scores: Path = _S1_SCORES,
                   now_at: str | None = typer.Option(None, "--now", hidden=True,
                                                     help="伪造当前时刻（北京时间 ISO），测试用"),
                   data_dir: Path = _DATA_DIR) -> None:
    """系统一工作版·局面卡（影子）：每份研究写 `situ-<场次>.json`——触发了哪些局面、热门 / 平局 /
    四类比分形态的修正、预期盘口走向。`--day` 连当天截止的足彩期一起出（深研定时作业的末段）。
    研究原件与 `s1-` 类型卡不动；不进 belief、不改档位与许可。"""
    from nutmeg.decision import s1_monthly as sm
    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.situ_show import line

    paths = _supplement_paths(day=day, issue=issue, data_dir=data_dir)
    if day:  # 当天截止的足彩期一并出（并集池：足彩独有场的研究在 zucai/）
        from nutmeg.decision.fact_check import issue_research
        from nutmeg.decision.zucai_identity import closing_issues

        for iss, doc in closing_issues(Path(data_dir) / "zucai", day):
            paths += [p for p in issue_research(data_dir, iss, doc) if p not in paths]
    from nutmeg.decision import s1_calib_ext as sx
    from nutmeg.decision import s1_check
    from nutmeg.decision.bj_time import aware

    now = (aware(now_at) if now_at else datetime.now(BJ)).isoformat(timespec="seconds")
    model_dir = model_dir or sm.latest_model(data_dir, now[:10])
    ext_dir = sx.latest_model(data_dir, now[:10])      # 外部场版（影子）：有就并排多放一栏
    library = s1_check.load_library(Path(data_dir), samples, scores)   # 最像的 k 场开球前留存
    late = 0
    for path in paths:
        doc = sm.score_research(path, data_dir=data_dir, model_dir=model_dir, now=now,
                                ext_model_dir=ext_dir, library=library)
        if doc.get("skipped") == "after_kickoff":
            late += 1
            continue
        if doc.get("skipped"):
            typer.echo(f"  {path.name}：没有价，只记局面缺失")
            continue
        on = line(doc) or "—"
        pr = doc.get("predictions") or {}
        extra = ""
        if pr:
            fw, dr = pr.get("fav_win") or {}, pr.get("draw") or {}
            cf, cd = pr.get("clv_fav") or {}, pr.get("clv_draw") or {}
            extra = (f"｜热门 {fw.get('base', 0) * 100:.1f}→{fw.get('p', 0) * 100:.1f}"
                     f" 平 {dr.get('base', 0) * 100:.1f}→{dr.get('p', 0) * 100:.1f}"
                     f"｜预期走向 热门 {_pp(cf.get('adj', 0))} 平 {_pp(cd.get('adj', 0))}")
        typer.echo(f"  {path.name} {on}{extra}")
    used = model_dir.name if model_dir else "无（只记局面）"
    also = f"；外部场版 {ext_dir.name}" if ext_dir else ""
    after = f"；已开球不动 {late} 份" if late else ""
    typer.echo(f"局面卡 {len(paths) - late} 份（影子）；模型 {used}{also}{after}")


@research_app.command("flag-rate")
def flag_rate_cmd(since: str = typer.Option(..., "--since", help="提示词上线日 YYYY-MM-DD"),
                  days: int = typer.Option(14, "--days", min=1),
                  data_dir: Path = _DATA_DIR) -> None:
    """旧旗挂旗率：研究提示词上线前后各两周并排（只读，不看赛果）。"""
    from nutmeg.decision import flag_rate

    try:
        got = flag_rate.compare(data_dir, since, days=days)
    except ValueError as exc:
        typer.echo(f"--since 要写成 YYYY-MM-DD：{exc}")
        raise typer.Exit(2) from exc
    typer.echo(flag_rate.render(got))


@research_app.command("s1-check")
def s1_check_cmd(issue: str | None = typer.Option(None, "--issue"),
                 day: str | None = typer.Option(None, "--day"),
                 samples: Path = _S1_SAMPLES, scores: Path = _S1_SCORES,
                 as_json: bool = typer.Option(False, "--json"),
                 data_dir: Path = _DATA_DIR) -> None:
    """系统一每期自检（只读，影子）：逐场看类型卡、局面卡（开球前写的？当时的最新模型？标签版本与
    启用门是写卡时的现行版？）、两条往后攒的信号、分析包那一格、最像的 k 场。首行
    「系统一本期 N/14 场正常」；缺的逐场列原因。2026-12-15 Jun「每一期都能正确地工作」。"""
    from nutmeg.decision import s1_check

    if bool(issue) == bool(day):
        typer.echo("--issue 与 --day 给一个")
        raise typer.Exit(2)
    rep = (s1_check.check_issue(data_dir, issue, samples=samples, scores=scores) if issue
           else s1_check.check_day(data_dir, day, samples=samples, scores=scores))
    if as_json:
        typer.echo(json.dumps(rep, ensure_ascii=False, indent=1))
        return
    typer.echo(s1_check.render_check(rep))
    if rep["missing"]:
        typer.echo("缺的场：")
        for line in rep["missing"]:
            typer.echo(f"  {line}")


@research_app.command("s1-record")
def s1_record_cmd(issue: str | None = typer.Option(None, "--issue", help="不给＝所有该记没记的期"),
                  samples: Path = _S1_SAMPLES, scores: Path = _S1_SCORES,
                  data_dir: Path = _DATA_DIR) -> None:
    """系统一每期对照记录（只增）：官方彩果出了的期落 `s1/issues/<期>.{json,md}` 并重算滚动汇总。
    已有记录不重写；每日结算的赛后画像之后自动跑同一段，这里是手动补跑口。"""
    from nutmeg.decision import s1_check

    targets = [issue] if issue else s1_check.record_targets(data_dir)
    library = s1_check.load_library(Path(data_dir), samples, scores)
    for iss in targets:
        r = s1_check.write_issue_record(data_dir, iss, library=library)
        extra = f"（开球前有卡 {r['pre_kickoff']}/{r['n']}）" if r["status"] == "written" else ""
        typer.echo(f"{iss}: {r['status']} {r['path']}{extra}")
    if not targets:
        typer.echo("没有该记的期")


@research_app.command("s1-monthly")
def s1_monthly_cmd(month: str = typer.Option(..., "--month", help="YYYY-MM"),
                   samples: Path = _S1_SAMPLES, scores: Path = _S1_SCORES,
                   data_dir: Path = _DATA_DIR) -> None:
    """系统一工作版·月报：用月初之前拟合给本月打分（样本外）、侧车预期走向结账、风格台账。
    写 `s1/monthly/<月>/{report,style}.{md,json}`。"""
    from nutmeg.decision import s1_monthly as sm

    rep = sm.monthly(data_dir, month=month, samples=samples, scores=scores)
    typer.echo(f"月报 {rep['dir']}/report.md、style.md（风格台账 {rep['style_rows']} 行）")
    for r in rep["oos"].values():
        if "vs_market" not in r:
            typer.echo(f"  {r['name']}：{r.get('skipped')}（n={r['n']}）")
            continue
        m = r["vs_market"]
        typer.echo(f"  {r['name']}：n={r['n']} 样本外误差对市场 {m['rel_pct']:+.2f}% "
                   f"[{m['rel_ci'][0]:+.2f}, {m['rel_ci'][1]:+.2f}]")
    g = rep["grade"]
    typer.echo(f"  侧车 {g['sidecars']} 份（对不上终盘 {g['unmatched']}）")


@research_app.command("s1-weekly")
def s1_weekly_cmd(today: str | None = typer.Option(None, "--today",
                                                   help="缺省今天（北京时间）；周界取它所在周的周一"),
                  fit_model: bool = typer.Option(
                      True, "--fit/--no-fit",
                      help="用本周一之前的样本拟合 s1-situ-<本周一>（已存在就跳过）"),
                  curve: bool = typer.Option(True, "--curve/--no-curve",
                                             help="顺带重放学习曲线与新旧口径（s1/curve/<本周一>/，已存在就跳过）"),
                  curve_name: str | None = typer.Option(
                      None, "--curve-name",
                      help="学习曲线另存的目录名（同一截止日补跑用，缺省本周一）"),
                  hot57: bool = typer.Option(
                      True, "--hot57/--no-hot57",
                      help="顺带拟合 ≥57% 热门影子版 s1-hot57-<本周一> 与它的回放（已存在就跳过）"),
                  samples: Path = _S1_SAMPLES, scores: Path = _S1_SCORES,
                  boot: int = typer.Option(300, "--boot", min=0),
                  data_dir: Path = _DATA_DIR) -> None:
    """系统一工作版·每周（2026-12-15）：周一重训 + 上一周的样本外读数 + 学习曲线。
    写 `models/s1-situ-<本周一>/`、`s1/weekly/<上周一>/`、`s1/curve/<本周一>/`，全部只新增。
    2026-12-17 起顺带 ≥57% 热门影子版：`models/s1-hot57-<本周一>/`、`s1/curve/<本周一>-hot57/`；
    周报多两节（判单场景表、≥57% 版样本外）。
    影子：不进 belief、不改档位、许可与默认动作。外部场版仍随月度作业重拟合。"""
    from nutmeg.decision import s1_monthly as sm
    from nutmeg.decision import s1_weekly as sw
    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.s1_situations import NAMES

    day = today or datetime.now(BJ).date().isoformat()
    this_monday = sw.monday(day)
    last_week = sw.plus(this_monday, -sw.WEEK)
    if fit_model:
        if sm.model_dir_for(data_dir, this_monday).exists():
            typer.echo(f"{sm.model_dir_for(data_dir, this_monday)} 已存在，跳过")
        else:
            _s1_fit_live(sm, NAMES, cutoff=this_monday, samples=samples, scores=scores,
                         boot=boot, data_dir=data_dir)
    views, _ = sm.load_views(samples, scores, data_dir=data_dir)
    model = sm.latest_model(data_dir, sw.plus(this_monday, -1))
    note = (f"现役影子模型（上周局面卡用的）：{model.name}。" if model else "上周没有影子模型。")
    rep = sw.weekly(data_dir, week=last_week, views=views, model_note=note, samples=str(samples),
                    fingerprint=sm.fingerprint(samples))
    if rep.get("skipped"):
        typer.echo(f"周报 {rep['dir']} 已存在，跳过")
    else:
        typer.echo(f"周报 {rep['dir']}/report.md（{last_week} 起一周，样本外）")
        for r in rep["oos"].values():
            if "vs_market" not in r:
                typer.echo(f"  {r['name']}：{r.get('skipped')}（n={r['n']}）")
                continue
            m, q = r["vs_market"], r["vs_market_raw"]
            typer.echo(f"  {r['name']}：n={r['n']} 训练 {r['n_train']} {sw.MODE[r['mode']]}；"
                       f"对市场 {sw._rel(m)}；拟合值 {sw._rel(q)}")
    if hot57:
        try:
            _s1_hot57(views, cutoff=this_monday, curve=curve, curve_name=curve_name,
                      samples=samples, boot=boot, data_dir=data_dir)
        except Exception as exc:  # noqa: BLE001 — 影子版出错只留痕，不挡周作业的其余几段
            typer.echo(f"≥57% 影子版失败：{exc!r}"[:300])
    if curve:
        weeks = sw.curve_weeks(views, last_day=sw.plus(this_monday, -1))
        try:
            got = sw.write_curve(data_dir, asof=this_monday, views=views, weeks=weeks,
                                 name=curve_name)
        except FileExistsError as exc:
            typer.echo(f"{exc}，跳过")
            return
        typer.echo(f"学习曲线 {got['dir']}/curve.md（{len(weeks)} 个周界，启用门 {got['gate']}）")
        for s in got["summary"].values():
            if "all" not in s:
                continue
            a, sl = s["all"], s["slope"]
            slope = ("—" if sl["pct_per_100"] is None
                     else f"{sl['pct_per_100']:+.2f}% [{sl['ci'][0]:+.2f}, {sl['ci'][1]:+.2f}]")
            modes = "、".join(f"{sw.MODE[m]} {c}" for m, c in s["modes"].items())
            typer.echo(f"  {s['name']}：n={a['n']} 现役 {a['live_pct']:+.2f}% "
                       f"[{a['live_ci'][0]:+.2f}, {a['live_ci'][1]:+.2f}] 拟合值 "
                       f"{a['raw_pct']:+.2f}%；每多 100 场训练 {slope}；{modes}")


@research_app.command("jczq-final")
def jczq_final_cmd(day: str = _DAY, data_dir: Path = _DATA_DIR,
                   samples: Path = _FINAL_SAMPLES,
                   dry_run: bool = typer.Option(False, "--dry-run",
                                                help="只列这一次会做哪些场：不取数、不起会话、不落盘"),
                   code: list[str] = _FINAL_CODES,
                   as_of: str | None = typer.Option(
                       None, "--as-of", hidden=True,
                       help="试跑历史场：假装现在是这个时刻（北京时间 ISO）；不许用在生产目录，"
                            "不给画像、首发数和联赛场均")) -> None:
    """竞彩终审（纸面）：足彩之外、有赛前研究的场，每天两次各起一个会话，一场一份
    `jfinal-<场次>.json`，开球前 5 分钟冻结。只记分：不出票、不登记、不进净值。"""
    import functools
    import os
    import time

    from nutmeg.agent.outbound import is_production
    from nutmeg.decision import jczq_final_form, jczq_final_pack, jczq_final_runner
    from nutmeg.decision.bj_time import BJ, aware
    from nutmeg.decision.claude_models import run_claude_closed
    from nutmeg.decision.s1_monthly import SAMPLES
    from nutmeg.decision.team_profile_research import read_usage

    if as_of and is_production(data_dir):
        typer.echo("--as-of 只给沙盒试跑用，不许写生产目录", err=True)
        raise typer.Exit(2)
    # 一次写满 14 场约 8 万多 token，CLI 自带的单次输出上限不够；两个模型的上限都是 128k
    os.environ.setdefault("CLAUDE_CODE_MAX_OUTPUT_TOKENS", "128000")
    begun, base = time.monotonic(), aware(as_of) if as_of else None

    def clock() -> datetime:
        return base + timedelta(seconds=time.monotonic() - begun) if base else datetime.now(BJ)

    samples, only = Path(samples or SAMPLES), tuple(code)
    if dry_run:
        got = jczq_final_pack.select(day, data_dir=data_dir, now=clock(), samples=samples,
                                     only=only)
        typer.echo(f"{day} 这一次会做 {len(got['take'])} 场：{'、'.join(got['take']) or '无'}")
        for title, rows in (("缺", got["missing"]), ("不做", got["skipped"])):
            for key, why in rows.items():
                typer.echo(f"  {key} {title}：{why}")
        return

    @functools.cache
    def names():
        from nutmeg.decision.entities import load_team_alias_table
        from nutmeg.decision.postmatch import _english_names

        return _english_names(), load_team_alias_table()

    get = functools.cache(jczq_final_form._get)

    def form(leg: dict, fav: str) -> dict:
        english, table = names()
        return jczq_final_form.build(leg, fav=fav, cut=clock(), english=english, table=table,
                                     live=base is None, get=get)

    profiles = (functools.cache(lambda: _profile_lookup(data_dir / "jczq", day, data_dir))
                if base is None else None)
    row = jczq_final_runner.run(
        day, data_dir=data_dir, samples=samples, form=form,
        profile=(lambda match_id: profiles()(match_id)) if profiles else None,
        call=run_claude_closed, read_usage=read_usage, clock=clock, only=only)
    for line in jczq_final_runner.lines(row):
        typer.echo(line)
    if row.get("failure") == "会话失败":
        if any(s["failure"] == "auth" for s in row["sessions"]):
            typer.echo("⚠️ claude CLI 认证失败（登录过期）：这次各场记缺，"
                       "重新登录后下一次再做", err=True)
        raise typer.Exit(1)


@research_app.command("supplement")
def supplement(day: str | None = typer.Option(None, "--day"),
               issue: str | None = typer.Option(None, "--issue"),
               code: str | None = typer.Option(None, "--code", help="只补这一场（文件名里的场次）"),
               concurrency: int = typer.Option(4, "--concurrency", min=1),
               dry_run: bool = typer.Option(False, "--dry-run", help="只数要补问几份，不调模型"),
               data_dir: Path = _DATA_DIR) -> None:
    """深研第二段「补充考虑」：系统一点到的场，对着研究里已写下的证据答该类型的封闭追问，
    并记追问之后表态改不改。写 `supplement-<场次>.json`；研究原件只读，不进 belief。
    没有类型卡的研究先补一张（零模型）。同一份研究只问一次；售日重研后才再问。
    每场一次无联网调用，开关 `NUTMEG_RESEARCH_SUPPLEMENT` 默认关。"""
    from concurrent.futures import ThreadPoolExecutor

    from nutmeg.config.settings import AppSettings
    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.research_supplement import (
        card_path,
        needs_supplement,
        run_file,
        write_card,
    )

    now = datetime.now(BJ).isoformat(timespec="seconds")
    todo = []
    for path in _supplement_paths(day=day, issue=issue, data_dir=data_dir):
        if code is not None and code not in path.name:
            continue
        card = (json.loads(card_path(path).read_text(encoding="utf-8"))
                if card_path(path).exists() else write_card(path, now=now))
        if card["flagged"] and needs_supplement(path):
            todo.append(path)
    if dry_run:
        typer.echo(f"要补问 {len(todo)} 份（每份一次无联网调用）")
        return
    if not AppSettings().research_supplement:
        typer.echo("补充考虑的开关关着（NUTMEG_RESEARCH_SUPPLEMENT）；先看要问几份加 --dry-run")
        raise typer.Exit(2)

    def one(path):
        try:
            return path, run_file(path, now=now), None
        except ValueError as exc:
            return path, None, exc

    done = changed = failed = 0
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        for path, doc, exc in pool.map(one, todo):
            if exc is not None:
                failed += 1
                typer.echo(f"  ⚠️ {path.name}：{exc}")
            elif doc is not None:
                done += 1
                changed += doc["stance_changed"]
                answers = "；".join(f"{a['id']}={a['answer']}" for a in doc["answers"])
                mark = (f" → 改 {doc['changed_to']}（{doc['reason']}）"
                        if doc["stance_changed"] else "")
                typer.echo(f"  {path.name} {answers}{mark}")
    typer.echo(f"补充考虑 {done} 份，改表态 {changed} 份"
               + (f"；失败 {failed} 份" if failed else ""))
    if failed:
        raise typer.Exit(code=1)


@research_app.command("translate")
def translate(day: str | None = typer.Option(None, "--day"),
              issue: str | None = typer.Option(None, "--issue"),
              concurrency: int = typer.Option(4, "--concurrency", min=1),
              dry_run: bool = typer.Option(False, "--dry-run",
                                           help="只列每份的语言、待译串数与旁车现状，不调模型"),
              force: bool = typer.Option(False, "--force", help="已有最新旁车也重译"),
              data_dir: Path = _DATA_DIR) -> None:
    """展现层回译（第 ③ 块）：英文研究（`lang: en`）里给人看的自由文字译成中文，写旁车
    `zh-<场次>.json` / `<期>-zh-m<N>.json`，逐条做机械核对；研究原件只读，译文不进任何判断。
    中文研究不译。同一份研究、同一版词表只译一次。每份一次无联网调用（读者档模型），
    开关 `NUTMEG_PRESENT_TRANSLATE` 默认关。
    名字表（研究里的英文队名 → 库里的中文名）这里暂不传，接库是 ③-4 的事；没有名字表时
    队名怎么写由译者定，机械核对里「队名已替换、人名没丢」那一项不查。"""
    from concurrent.futures import ThreadPoolExecutor

    from nutmeg.config.settings import AppSettings
    from nutmeg.decision import present_zh

    rows = [(path, present_zh.status(path))
            for path in _supplement_paths(day=day, issue=issue, data_dir=data_dir)]
    english = [(path, st) for path, st in rows if st["lang"] == "en"]
    todo = [(path, st) for path, st in english if force or st["sidecar"] != "current"]
    if dry_run:
        marks = {"current": "最新", "stale": "过期", "missing": "无"}
        for path, st in rows:
            typer.echo(f"  {path.name} en 待译 {st['strings']} 串 旁车{marks[st['sidecar']]}"
                       if st["lang"] == "en" else f"  {path.name} {st['lang']} 不译")
        typer.echo(f"要回译 {len(todo)} 份、{sum(st['strings'] for _, st in todo)} 串"
                   "（每份一次无联网调用）")
        return
    if not AppSettings().present_translate:
        typer.echo("回译的开关关着（NUTMEG_PRESENT_TRANSLATE）；先看要译几份加 --dry-run")
        raise typer.Exit(2)

    def one(path):
        try:
            return path, present_zh.translate_file(path, names=None, force=force), None
        except ValueError as exc:
            return path, None, exc

    done = strings = untranslated = failed = 0
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        for path, doc, exc in pool.map(one, [path for path, _ in todo]):
            if exc is not None:
                failed += 1
                typer.echo(f"  ⚠️ {path.name}：{exc}")
            elif doc is not None:
                checks = doc["checks"]
                done += 1
                strings += checks["total"]
                untranslated += checks["failed"]
                typer.echo(f"  {path.name} 译 {checks['total']} 串，重译 {checks['retried']}，"
                           f"未译 {checks['failed']}")
    current = len(english) - len(todo)
    typer.echo(f"回译 {done} 份，{strings} 串，未译 {untranslated} 串"
               + (f"；已是最新 {current} 份" if current else "")
               + (f"；失败 {failed} 份" if failed else ""))
    if failed:
        raise typer.Exit(code=1)


@research_app.command("verdict")
def verdict(day: str = _DAY, data_dir: Path = _DATA_DIR) -> None:
    """当日判决参考页（Jun 2026-09-27）：主版 12:30 / 晚版 18:45 自动生成，供人工最终裁决。"""
    from nutmeg.decision.verdict_page import write_verdict

    path = write_verdict(day=day, data_dir=Path(data_dir), with_experiments=True)
    typer.echo(f"判决参考页 → {path}")
