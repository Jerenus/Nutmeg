"""`nutmeg day run --job …`：把一天的自动作业落到 daily/<日>/（设计 §4–§5）。

与 rsi_loop 同一纪律：子进程编排、可注入 runner/now、只追加、失败只记一行不抛。
⛔不 approve Read、不 choose/commit、不 register/deploy、不登记实票、不推送购买。
"""
from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date as _date
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision.day_brief import compile_brief, write_brief
from nutmeg.decision.day_decisions import build_decisions, write_decisions
from nutmeg.decision.day_paths import BRIEF, DECISIONS, RESULTS_90, RETRO, day_dir
from nutmeg.decision.day_session import render_session_md, write_session
from nutmeg.decision.day_timeline import JobRecord, append_job, read_timeline
from nutmeg.decision.files import read_json

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess]
Now = Callable[[], datetime]
Claude = Callable[[str, str], tuple[int, str]]

JOBS = ("settle", "brief", "session", "results", "broadcast")
RESULTS_LOOKBACK_DAYS = 3  # 赛果桥追补：美洲晚场 09:45 常未封存，回看三天补缺（2026-09-30）
POSTMATCH_LOOKBACK_DAYS = 3
"""赛后画像（2026-12-15 Jun「挂进去，每天自动跑」）每次结算回看的天数：竞彩板面日 D-1…D-3 里
赛果已封存的、最后一场开球在 D-4 之后且官方彩果已出的足彩期。都是幂等的，重跑写 0 条。"""


@dataclass
class DayContext:
    root: Path
    data_dir: Path
    date: str
    runner: Runner
    now: Now
    sender: Callable[[str], None] | None = None
    claude: Claude | None = None
    postmatch: Callable[..., dict] | None = None  # 测试注入；None＝postmatch.run_postmatch
    offboard: Callable[..., dict] | None = None   # 测试注入；None＝postmatch_rest.run_offboard

    @property
    def out_dir(self) -> Path:
        return day_dir(self.data_dir, self.date)


def default_runner(cmd: Sequence[str]) -> subprocess.CompletedProcess:
    return subprocess.run(list(cmd), capture_output=True, text=True, check=False)


def _yesterday(date: str) -> str:
    return (_date.fromisoformat(date) - timedelta(days=1)).isoformat()


def _tail(text: str, lines: int = 3) -> str:
    chunks = [line for line in (text or "").strip().splitlines() if line.strip()]
    return " / ".join(chunks[-lines:])[:600]


def planned_commands(ctx: DayContext, job: str) -> list[list[str]]:
    uv = ["uv", "run", "nutmeg"]
    if job != "settle":
        return []
    data = ["--data-dir", str(ctx.data_dir)]
    cmds = [[*uv, "workbench-export", "--date", _yesterday(ctx.date),
             "--output-dir", str(ctx.data_dir / "jczq"), "--out", str(ctx.out_dir / RETRO)]]
    results = ctx.out_dir / RESULTS_90
    if results.exists():
        cmds.append([*uv, "betslip", "settle", "--results-file", str(results), *data])
    # 人群线索赛后结算（2026-10-07）：扫所有有线索、赛果已出、尚未结算的期。
    cmds.append([*uv, "crowd", "settle", "--pending", *data])
    return cmds


def _run_commands(ctx: DayContext, cmds: list[list[str]]) -> tuple[list[dict], int]:
    rows, exit_code = [], 0
    for cmd in cmds:
        proc = ctx.runner(cmd)
        text = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        rows.append({"cmd": " ".join(cmd[2:]), "exit": proc.returncode, "tail": _tail(text)})
        if proc.returncode != 0:
            exit_code = 1
    return rows, exit_code


def _encode_retro(ctx: DayContext, day: str) -> str:
    """复盘编码器（2026-09-30）：板面日 day 的实票与判断记分进 scoreboard；无赛果只留痕。"""
    from nutmeg.decision.retro_encoder import encode_jczq_day

    try:
        out = encode_jczq_day(ctx.data_dir, day, now=ctx.now().isoformat(timespec="seconds"))
    except Exception as exc:  # noqa: BLE001 — 只留痕不抛
        return f"｜复盘编码失败 {exc!r}"[:200]
    if out is None:
        return f"｜复盘编码 jczq-{day}：无赛果"
    return (f"｜复盘编码 jczq-{day}：{out['slips']} 票 净 {out['net']}，{out['n_matches']} 场 "
            f"Brier 市场 {out['market_brier']} / 终判 {out['final_brier']}")


def postmatch_targets(data_dir: Path, date: str) -> list[tuple[str, str]]:
    """这一轮结算要记赛后画像的 [("day", 板面日) | ("issue", 期号)]，按比赛先后排。"""
    from nutmeg.decision.match_results import board_outcomes

    data_dir = Path(data_dir)
    today = _date.fromisoformat(date)
    out: list[tuple[str, str, str]] = []
    for back in range(1, POSTMATCH_LOOKBACK_DAYS + 1):
        day = (today - timedelta(days=back)).isoformat()
        if board_outcomes(data_dir, day):
            out.append((day, "day", day))
    floor = (today - timedelta(days=POSTMATCH_LOOKBACK_DAYS + 1)).isoformat()
    draws = read_json(data_dir / "zucai" / "official-results.json", {}) or {}
    for issue, draw in draws.items():
        if not str(draw or "").strip():
            continue
        doc = read_json(data_dir / "zucai" / f"{issue}-issue.json", {}) or {}
        kicks = [str(m.get("kickoff_bj") or m.get("match_date") or "")[:10]
                 for m in doc.get("matches") or []]
        last = max((k for k in kicks if k), default="")
        if last and floor <= last <= date:
            out.append((last, "issue", str(issue)))
    return [(kind, key) for _, kind, key in sorted(out)]


def _offboard(ctx: DayContext, espn) -> tuple[str, dict | None]:
    """板面外的场（有完整画像的俱乐部，回看 5 天）：排在板面场之后，与它共用一个 ESPN 取数口。
    没有完整画像的队＝不联网、不留行；出错只留痕，不影响结算前面几步。"""
    from nutmeg.decision.store import DecisionStore

    run = ctx.offboard
    if run is None:
        from nutmeg.decision.postmatch_rest import run_offboard as run
    cmd = "decision-profile-postmatch --offboard"
    try:
        got = run(ctx.data_dir, DecisionStore(ctx.data_dir / "jczq" / "decision"),
                  today=ctx.now().date(), espn=espn)
    except Exception as exc:  # noqa: BLE001 — 只留痕不抛
        return f"｜板面外赛后记录失败 {exc!r}"[:300], {"cmd": cmd, "exit": 1,
                                                "tail": repr(exc)[:600]}
    if not got["teams"]:
        return "", None
    text = (f"板面外 {got['matched']}/{got['matches']} 场·新写 {got['written']}·补 "
            f"{got['filled']}·请求 {got['requests']}·{got['seconds']:.0f} 秒"
            + (f"·取数失败 {got['failed']}" if got["failed"] else ""))
    if got["conflicts"]:
        text += f"；伤停与首发矛盾 {len(got['conflicts'])} 处待核：" + "、".join(got["conflicts"])
    return f"｜{text}"[:500], {"cmd": cmd, "exit": 0, "tail": text[:2000]}


def _postmatch(ctx: DayContext, espn) -> tuple[str, dict | None]:
    """赛后画像：竞彩日与刚开奖的足彩期逐个跑 `postmatch.run_postmatch`（进程内，只留痕不抛）。
    出错的目标记进运行记录的 commands（exit=1）与摘要；结算前面几步不受影响。"""
    from nutmeg.decision.store import DecisionStore

    if ctx.postmatch is not None:
        run_postmatch = ctx.postmatch
    else:
        from nutmeg.decision.postmatch import run_postmatch

    try:
        targets = postmatch_targets(ctx.data_dir, ctx.date)
    except Exception as exc:  # noqa: BLE001 — 只留痕不抛
        return f"｜赛后画像失败 {exc!r}"[:300], {"cmd": "decision-profile-postmatch",
                                               "exit": 1, "tail": repr(exc)[:600]}
    if not targets:
        return "｜赛后画像：没有已封存的竞彩日或刚开奖的足彩期", None
    store = DecisionStore(ctx.data_dir / "jczq" / "decision")
    today = ctx.now().date()
    ledger = ctx.root / "experiments" / "issue-tallies.jsonl"
    parts, failed, fetched = [], [], False
    for kind, key in targets:
        try:
            report = run_postmatch(ctx.data_dir, store, issue=key if kind == "issue" else None,
                                   day=key if kind == "day" else None, today=today,
                                   fetch=not fetched, ledger=ledger, espn=espn)
            fetched = fetched or bool(report.get("fetch"))
            for season, got in (report.get("fetch") or {}).items():
                if got.get("failed"):
                    parts.append(f"football-data {season} 失败 {'、'.join(got['failed'])}")
            parts.append(f"{report['run']} 笔记 {report['notes_written']}·开 "
                         f"{len(report['opened'])}·结 {len(report['closed'])}·联赛 "
                         f"{report['league_written']}"
                         + (f"·ESPN 对上 {got['matched']}/{report['fixtures']}"
                            if (got := report.get("espn")) else ""))
        except Exception as exc:  # noqa: BLE001 — 一个目标失败不挡其余，也不挡结算
            failed.append(f"{key}: {exc!r}"[:200])
    if espn.stats["failed"]:
        parts.append(f"ESPN 取数失败 {espn.stats['failed']} 次"
                     + (f"（{espn.stats['stopped']}，本轮停用）" if espn.stats["stopped"] else ""))
    summary = "｜赛后画像 " + "；".join(parts) if parts else "｜赛后画像"
    if failed:
        summary += "｜赛后画像失败 " + "；".join(failed)
    row = {"cmd": "decision-profile-postmatch " + " ".join(f"--{k} {v}" for k, v in targets),
           "exit": 1 if failed else 0, "tail": "；".join([*parts, *failed])[:600]}
    return summary, row


def _brief_pipeline(ctx: DayContext, with_logic: bool = False) -> str:
    brief = compile_brief(data_dir=ctx.data_dir, date=ctx.date, root=ctx.root, now=ctx.now())
    if with_logic:
        from nutmeg.decision.brief_writer import _claude_cli, write_logic

        brief = write_logic(brief, claude=ctx.claude or _claude_cli)
    else:
        from nutmeg.decision.brief_writer import carry_logic

        previous = read_json(ctx.out_dir / BRIEF)
        brief = carry_logic(brief, previous if isinstance(previous, dict) else None)
    write_brief(ctx.data_dir, ctx.date, brief)
    timeline = read_timeline(ctx.data_dir, ctx.date)
    decisions = build_decisions(brief, timeline, data_dir=ctx.data_dir, now=ctx.now())
    write_decisions(ctx.data_dir, ctx.date, decisions)
    write_session(ctx.data_dir, ctx.date, render_session_md(brief, decisions, timeline))
    n_open = sum(1 for d in decisions if d["status"] == "open")
    return (f"brief {brief['jczq']['counts']['matches']} 场 · 待人 {n_open} · "
            f"缺席输入 {len(brief['errors'])}")


def _session_only(ctx: DayContext) -> tuple[str, int]:
    brief_path = ctx.out_dir / BRIEF
    if not brief_path.exists():
        return f"缺 {BRIEF}：先跑 --job brief", 1
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    dec_path = ctx.out_dir / DECISIONS
    decisions = json.loads(dec_path.read_text(encoding="utf-8")) if dec_path.exists() else []
    timeline = read_timeline(ctx.data_dir, ctx.date)
    write_session(ctx.data_dir, ctx.date, render_session_md(brief, decisions, timeline))
    return "session.md 重渲染", 0


def _s1_records(ctx: DayContext) -> str:
    """系统一每期对照记录（2026-12-15 Jun「每一期都能正确地工作…持续观察」）：官方彩果出了、
    还没有记录的期落 `s1/issues/<期>.{json,md}`（只增）并重算滚动汇总。影子环节：出错只写进
    摘要，不把结算标红；没有该记的期就什么都不写。"""
    try:
        from nutmeg.decision import s1_check

        targets = s1_check.record_targets(ctx.data_dir)
        if not targets:
            return ""
        exp = ctx.root / "experiments"
        library = s1_check.load_library(ctx.data_dir, exp / "decision-samples-v1.jsonl",
                                        exp / "s1-scores.json")
        done = []
        for issue in targets:
            r = s1_check.write_issue_record(ctx.data_dir, issue, library=library)
            if r["status"] == "written":
                done.append(f"{issue} 开球前有卡 {r['pre_kickoff']}/{r['n']}")
        return ("｜系统一对照 " + "；".join(done)) if done else ""
    except Exception as exc:  # noqa: BLE001 — 只留痕不抛
        return f"｜系统一对照失败 {exc!r}"[:200]


def run_job(ctx: DayContext, job: str, *, force: bool = False,
            with_logic: bool = False) -> JobRecord:
    if job not in JOBS:
        raise ValueError(f"unknown job {job!r}; JOBS={JOBS}")
    planned = ctx.now().isoformat(timespec="seconds")
    started_at = ctx.now().isoformat(timespec="seconds")
    commands: list[dict] = []
    evidence: str | None = None
    exit_code = 0
    if job == "settle":
        retro = ctx.out_dir / RETRO
        results = ctx.out_dir / RESULTS_90
        # 09:45 赛果常未封存：那次写出的底稿没有赛果，15:45 赛果到了必须重跑（2026-10-08）
        stale = (retro.exists() and results.exists()
                 and results.stat().st_mtime > retro.stat().st_mtime)
        if retro.exists() and not force and not stale:
            summary, exit_code = f"skipped: {RETRO} 已存在（--force 重跑）", 0
        else:
            commands, exit_code = _run_commands(ctx, planned_commands(ctx, "settle"))
            failed = [" ".join(c["cmd"].split(" ")[1:3]) for c in commands if c["exit"] != 0]
            summary = "settle 完成" if not failed else "失败: " + ", ".join(failed)
            summary += _encode_retro(ctx, _yesterday(ctx.date))
            evidence = str(retro) if retro.exists() else None
        # 赛后画像放在最后、底稿已在时也跑（15:45 才封存的赛果要等第二次）；失败只把本作业标红
        from nutmeg.data.espn_match import EspnMatches

        espn = EspnMatches(ctx.data_dir)     # 共用一个取数口：同一场只下载一次，断路与时限连着算
        line, row = _postmatch(ctx, espn)
        summary += line
        if row is not None:
            commands = [*commands, row]
            if row["exit"] != 0:
                exit_code = 1
        summary += _s1_records(ctx)          # 系统一每期对照（影子）：只留痕，不改本作业的成败
        line, row = _offboard(ctx, espn)     # 板面外的场：最后跑，失败只留痕，不改本作业的成败
        summary += line
        if row is not None:
            commands = [*commands, row]
    elif job == "brief":
        try:
            summary, exit_code = _brief_pipeline(ctx, with_logic), 0
            evidence = str(ctx.out_dir / BRIEF)
        except Exception as exc:  # noqa: BLE001 — 只留痕不抛
            summary, exit_code = f"brief 异常: {exc!r}"[:300], 1
    elif job == "results":
        from nutmeg.decision.match_results import bridge_results

        parts: list[str] = []
        for back in range(1, RESULTS_LOOKBACK_DAYS + 1):
            target = (_date.fromisoformat(ctx.date) - timedelta(days=back - 1)).isoformat()
            if back > 1 and (day_dir(ctx.data_dir, target) / RESULTS_90).exists():
                continue  # 追补只补缺的
            report = bridge_results(data_dir=ctx.data_dir, date=target)
            if back > 1 and not report["written"] and not report.get("unsealed"):
                continue  # 更早的日子既无板也无赛果：不是问题
            line = (f"源 {report['source_day']} written={report['written']} "
                    f"missing={len(report['missing'])}")
            if report.get("unsealed"):
                # 回填要整板踢完才封存；缺一场这一天就进不了 results-90（2026-09-27 静默 0 场）。
                # 09:45 这步跑在 15:30/15:45 results-backfill 之前，有晚场的日子必然未封存：
                # 这是等待不是故障（2026-10-26：两周 7 次假红把真错淹掉），exit 0、行上带标记。
                line += ("｜waiting_backfill：源日有板但赛果未封存（jc-results 无此日），"
                         "票与改判账待回填后结")
            if report["written"]:
                line += _encode_retro(ctx, report["source_day"])
                if back == 1:
                    evidence = str(ctx.out_dir / RESULTS_90)
            parts.append(line)
        summary = "results " + "；".join(parts)
    elif job == "broadcast":
        from nutmeg.decision.day_broadcast import send_all, telegram_sender
        from nutmeg.decision.day_decisions import broadcast_decisions

        decisions = broadcast_decisions(ctx.data_dir, ctx.date, now=ctx.now())
        try:
            sender = ctx.sender or telegram_sender()
            report = send_all(decisions, data_dir=ctx.data_dir, date=ctx.date, now=ctx.now(),
                              sender=sender)
            summary = f"broadcast sent={len(report['sent'])} failed={len(report['failed'])}"
            exit_code = 1 if report["failed"] else 0
        except RuntimeError as exc:  # telegram 未配置
            summary, exit_code = f"broadcast 未发：{exc}", 1
    else:
        summary, exit_code = _session_only(ctx)
    record = JobRecord(job=job, planned_at=planned, started_at=started_at,
                       finished_at=ctx.now().isoformat(timespec="seconds"), exit=exit_code,
                       summary=summary, evidence_path=evidence, commands=commands)
    append_job(ctx.data_dir, ctx.date, record)
    return record
