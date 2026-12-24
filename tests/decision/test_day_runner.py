import json
import subprocess
from datetime import datetime, timedelta, timezone
from datetime import datetime as _dt
from pathlib import Path

from nutmeg.decision.day_paths import RESULTS_90, day_dir
from nutmeg.decision.day_runner import JOBS, DayContext, planned_commands, run_job
from nutmeg.decision.day_timeline import read_timeline

BJ = timezone(timedelta(hours=8))
NOW = datetime(2026, 9, 23, 12, 0, tzinfo=BJ)


def _runner(log: list[list[str]]):
    def run(cmd):
        log.append(list(cmd))
        if "workbench-export" in cmd:
            out = Path(cmd[cmd.index("--out") + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("# 复盘底稿\n", encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "ok", "")
        if "crowd" in cmd and "settle" in cmd:
            return subprocess.CompletedProcess(cmd, 1, "", "crowd error: 赛果未出")
        return subprocess.CompletedProcess(cmd, 0, "ok", "")
    return run


def _ctx(tmp_path: Path, log) -> DayContext:
    data = tmp_path / "data"
    (data / "jczq" / "daily" / "2026-09-23").mkdir(parents=True)
    (data / "jczq" / "daily" / "2026-09-23" / "jczq-legs-base.json").write_text(
        json.dumps({"day": "2026-09-23", "legs": {}}), encoding="utf-8")
    return DayContext(root=tmp_path, data_dir=data, date="2026-09-23",
                      runner=_runner(log), now=lambda: NOW)


def test_jobs_and_planned_settle_commands(tmp_path: Path):
    ctx = _ctx(tmp_path, [])
    assert JOBS == ("settle", "brief", "session", "results", "broadcast")
    cmds = planned_commands(ctx, "settle")
    assert cmds[0][:4] == ["uv", "run", "nutmeg", "workbench-export"] and "2026-09-22" in cmds[0]
    assert not any("betslip" in c for c in cmds)  # no results-90.json yet
    (day_dir(ctx.data_dir, "2026-09-23") / RESULTS_90).parent.mkdir(parents=True, exist_ok=True)
    (day_dir(ctx.data_dir, "2026-09-23") / RESULTS_90).write_text("{}", encoding="utf-8")
    assert any("betslip" in c and "settle" in c for c in planned_commands(ctx, "settle"))
    assert planned_commands(ctx, "brief") == [] and planned_commands(ctx, "session") == []


def test_settle_runs_subprocesses_records_timeline_and_is_idempotent(tmp_path: Path):
    log: list[list[str]] = []
    ctx = _ctx(tmp_path, log)
    rec = run_job(ctx, "settle")
    assert not any("grade-rx" in " ".join(c) for c in log)   # rx 处方链 2026-10-13 删除
    # one sub-command failed → job exit 1, but retro exists
    assert rec.exit == 1 and "crowd" in rec.summary
    assert (day_dir(ctx.data_dir, "2026-09-23") / "retro.md").exists()
    assert rec.evidence_path.endswith("retro.md")
    rows = read_timeline(ctx.data_dir, "2026-09-23")
    assert rows[-1]["job"] == "settle" and rows[-1]["commands"][0]["exit"] == 0
    calls = len(log)
    assert run_job(ctx, "settle").summary.startswith("skipped") and len(log) == calls
    assert run_job(ctx, "settle", force=True).job == "settle" and len(log) > calls


def test_brief_job_writes_brief_decisions_and_session(tmp_path: Path):
    ctx = _ctx(tmp_path, [])
    rec = run_job(ctx, "brief")
    out = day_dir(ctx.data_dir, "2026-09-23")
    assert rec.exit == 0 and (out / "brief.json").exists() and (out / "brief.md").exists()
    assert (out / "decisions.json").exists() and (out / "session.md").exists()
    assert json.loads((out / "brief.json").read_text(encoding="utf-8"))["date"] == "2026-09-23"


def test_session_job_requires_brief_first(tmp_path: Path):
    ctx = _ctx(tmp_path, [])
    rec = run_job(ctx, "session")
    assert rec.exit == 1 and "brief.json" in rec.summary
    run_job(ctx, "brief")
    assert run_job(ctx, "session").exit == 0


def test_results_job_writes_results_90_and_settle_then_picks_it_up(tmp_path: Path):
    log: list[list[str]] = []
    ctx = _ctx(tmp_path, log)
    (ctx.data_dir / "jczq" / "jc-results.json").write_text(
        json.dumps({"2026-09-22": {"周二001": {"match_id": "1", "ft_home": 1, "ft_away": 0}}}),
        encoding="utf-8")
    rec = run_job(ctx, "results")
    assert rec.exit == 0 and "written=1" in rec.summary
    assert any("betslip" in c for c in planned_commands(ctx, "settle"))


def test_broadcast_job_uses_injected_sender(tmp_path: Path):
    sent: list[str] = []
    ctx = _ctx(tmp_path, [])
    ctx.sender = sent.append
    ctx.now = lambda: _dt(2026, 9, 23, 19, 5, tzinfo=BJ)
    zdir = ctx.data_dir / "zucai"
    zdir.mkdir(parents=True, exist_ok=True)
    (zdir / "26132-issue.json").write_text(json.dumps(
        {"issue_id": "26132", "sale_deadline": "2026-09-23T19:30:00+08:00"}), encoding="utf-8")
    rec = run_job(ctx, "broadcast")
    assert rec.exit == 0 and sent and "剩 25 分" in sent[0] and "sent=1" in rec.summary
    assert "足彩 26132 停售前仍无已登记实票" in sent[0]
    assert run_job(ctx, "broadcast").summary.endswith("sent=0 failed=0")  # deduplicated


def test_brief_job_with_logic_uses_injected_claude(tmp_path: Path):
    ctx = _ctx(tmp_path, [])
    day = ctx.data_dir / "jczq" / "daily" / "2026-09-23"
    (day / "jczq-legs-base.json").write_text(json.dumps({"day": "2026-09-23", "legs": {
        "周三001": {"match_id": "m", "name": "A vs B", "kickoff_bj": "2026-09-23T19:30:00+08:00",
                   "fair": {"home": 0.5, "draw": 0.3, "away": 0.2}}}}), encoding="utf-8")
    ctx.claude = lambda p, s: (0, json.dumps({"code": "周三001", "logic": "fair 定面。",
                                              "cites": ["market.fair", "labels.judgment_tier"]}))
    rec = run_job(ctx, "brief", with_logic=True)
    out = day_dir(ctx.data_dir, "2026-09-23")
    brief = json.loads((out / "brief.json").read_text(encoding="utf-8"))
    assert rec.exit == 0 and brief["jczq"]["matches"][0]["logic"]["status"] == "ok"
    assert "fair 定面。" in (out / "brief.md").read_text(encoding="utf-8")


def test_brief_refresh_without_logic_carries_the_previous_explanation(tmp_path: Path):
    ctx = _ctx(tmp_path, [])
    day = ctx.data_dir / "jczq" / "daily" / "2026-09-23"
    (day / "jczq-legs-base.json").write_text(json.dumps({"day": "2026-09-23", "legs": {
        "周三001": {"match_id": "m", "name": "A vs B", "kickoff_bj": "2026-09-23T19:30:00+08:00",
                   "fair": {"home": 0.5, "draw": 0.3, "away": 0.2}}}}), encoding="utf-8")
    ctx.claude = lambda p, s: (0, json.dumps({"code": "周三001", "logic": "fair 定面。",
                                              "cites": ["market.fair", "labels.judgment_tier"]}))
    assert run_job(ctx, "brief", with_logic=True).exit == 0
    out = day_dir(ctx.data_dir, "2026-09-23")
    assert run_job(ctx, "brief").exit == 0                      # 14:20-style refresh
    brief = json.loads((out / "brief.json").read_text(encoding="utf-8"))
    logic = brief["jczq"]["matches"][0]["logic"]
    assert logic["status"] == "ok" and logic["carried"] is True
    assert "fair 定面。" in (out / "brief.md").read_text(encoding="utf-8")


def test_results_job_marks_waiting_backfill_when_yesterdays_board_is_unsealed(tmp_path: Path):
    """2026-09-27 出生事故：9/26 板 25 场缺 1 场，回填不封存 → results 报 written=0 missing=0
    且状态页一片绿，而 9/26 三张竞彩票和改判账全都没结——所以行上必须带标记。
    2026-10-26：但 09:45 这步天然跑在 15:30 回填之前，有晚场的日子必然未封存，exit 1 是
    结构性假红（两周 7 次）→ 退出 0，`waiting_backfill` 标记留在行上。"""
    ctx = _ctx(tmp_path, [])
    (ctx.data_dir / "jczq" / "jc-results.json").write_text("{}", encoding="utf-8")
    board = ctx.data_dir / "jczq" / "daily" / "2026-09-22"
    board.mkdir(parents=True)
    (board / "sporttery_markets.json").write_text("{}", encoding="utf-8")
    rec = run_job(ctx, "results")
    assert rec.exit == 0 and "waiting_backfill" in rec.summary and "未封存" in rec.summary


def test_settle_job_encodes_yesterdays_board_into_the_scoreboard(tmp_path: Path):
    ctx = _ctx(tmp_path, [])
    (ctx.out_dir / RESULTS_90).parent.mkdir(parents=True, exist_ok=True)
    (ctx.out_dir / RESULTS_90).write_text(
        json.dumps({"周一004": {"outcome_90": "0", "goals_h": 1, "goals_a": 4}}), encoding="utf-8")
    (ctx.data_dir / "jczq").mkdir(parents=True, exist_ok=True)
    (ctx.data_dir / "jczq" / "jc-results.json").write_text(
        json.dumps({"2026-09-22": {"周一004": {"ft_home": 1, "ft_away": 4}}}), encoding="utf-8")
    reads = ctx.data_dir / "jczq" / "daily" / "2026-09-22" / "reads.json"
    reads.parent.mkdir(parents=True, exist_ok=True)
    reads.write_text(json.dumps([{
        "note": "[周一004|土耳其-意大利|deep_research] …", "judgment_tier": "deep_research",
        "prior": {"home": 0.357, "draw": 0.270, "away": 0.373},
        "belief": {"home": 0.377, "draw": 0.280, "away": 0.343}}]), encoding="utf-8")
    rec = run_job(ctx, "settle")
    assert "复盘编码 jczq-2026-09-22：0 票" in rec.summary and "1 场" in rec.summary
    sb = json.loads((ctx.data_dir / "scoreboard.json").read_text(encoding="utf-8"))
    assert sb["balance_ledger"]["jczq-20260922"]["n_matches"] == 1


def test_results_job_catches_up_unbridged_days_and_skips_done_ones(tmp_path: Path):
    """09-30 出生事故：09-29 板 15/15 到下午才封存，09:45 那次只桥『昨天』，之后再没人补。"""
    ctx = _ctx(tmp_path, [])
    (ctx.data_dir / "jczq" / "jc-results.json").write_text(json.dumps({
        "2026-09-22": {"周二001": {"ft_home": 1, "ft_away": 0}},
        "2026-09-21": {"周一001": {"ft_home": 0, "ft_away": 2}},
    }), encoding="utf-8")
    rec = run_job(ctx, "results")
    assert rec.exit == 0
    assert "源 2026-09-22 written=1" in rec.summary and "源 2026-09-21 written=1" in rec.summary
    assert (day_dir(ctx.data_dir, "2026-09-23") / RESULTS_90).exists()
    assert (day_dir(ctx.data_dir, "2026-09-22") / RESULTS_90).exists()
    assert "复盘编码 jczq-2026-09-21" in rec.summary
    again = run_job(ctx, "results")
    assert "源 2026-09-22" in again.summary and "源 2026-09-21" not in again.summary


def test_settle_plans_crowd_settle_pending(tmp_path):
    ctx = _ctx(tmp_path, [])
    cmds = planned_commands(ctx, "settle")
    assert any(c[3:6] == ["crowd", "settle", "--pending"] for c in cmds)


def test_settle_reruns_when_results_arrive_after_the_morning_retro(tmp_path: Path):
    """09:45 赛果未封存 → 复盘底稿写成「无赛果」；15:45 赛果到了，结算必须重跑而不是跳过
    （2026-10-07/08 两天的 retro.md 停在早上那份，定时任务复查发现）。"""
    import os

    log: list[list[str]] = []
    ctx = _ctx(tmp_path, log)
    run_job(ctx, "settle")                                    # 早上：没有 results-90
    retro = day_dir(ctx.data_dir, "2026-09-23") / "retro.md"
    assert retro.exists() and not any("betslip" in c for c in log)
    results = day_dir(ctx.data_dir, "2026-09-23") / RESULTS_90
    results.write_text("{}", encoding="utf-8")
    later = retro.stat().st_mtime + 60
    os.utime(results, (later, later))                         # 下午：赛果比底稿新
    rec = run_job(ctx, "settle")
    assert not rec.summary.startswith("skipped")
    assert any("betslip" in c and "settle" in c for c in log)
    os.utime(retro, (later + 1, later + 1))                   # 重写的底稿晚于赛果
    calls = len(log)
    assert run_job(ctx, "settle").summary.startswith("skipped") and len(log) == calls


def test_consecutive_idle_broadcasts_collapse_into_one_timeline_row(tmp_path: Path):
    """2026-10-13 降噪：一天 140 行时间线里 133 行是 `sent=0`；连续空播报只留最新一行。"""
    from nutmeg.decision.day_timeline import JobRecord, append_job, read_timeline

    def rec(summary: str, exit_code: int = 0, job: str = "broadcast") -> JobRecord:
        return JobRecord(job=job, planned_at="x", started_at="x", finished_at="x",
                         exit=exit_code, summary=summary)

    append_job(tmp_path, "2026-10-12", rec("broadcast sent=0 failed=0"))
    append_job(tmp_path, "2026-10-12", rec("broadcast sent=0 failed=0"))
    append_job(tmp_path, "2026-10-12", rec("broadcast sent=1 failed=0"))
    append_job(tmp_path, "2026-10-12", rec("broadcast sent=0 failed=0"))
    append_job(tmp_path, "2026-10-12", rec("settle 完成", job="settle"))
    append_job(tmp_path, "2026-10-12", rec("broadcast sent=0 failed=0"))
    assert [r["summary"] for r in read_timeline(tmp_path, "2026-10-12")] == [
        "broadcast sent=0 failed=0", "broadcast sent=1 failed=0",
        "broadcast sent=0 failed=0", "settle 完成", "broadcast sent=0 failed=0",
    ]


def _postmatch_sources(ctx: DayContext) -> None:
    (ctx.data_dir / "jczq" / "jc-results.json").write_text(json.dumps({
        "2026-09-22": {"周二001": {"ft_home": 1, "ft_away": 0}},
        "2026-09-18": {"周五001": {"ft_home": 2, "ft_away": 2}},   # 超出回看三天
    }), encoding="utf-8")
    zc = ctx.data_dir / "zucai"
    zc.mkdir(parents=True, exist_ok=True)
    (zc / "official-results.json").write_text(json.dumps(
        {"26140": "3 1 0", "26141": "", "26120": "0 0 0"}), encoding="utf-8")
    for issue, kick in (("26140", "2026-09-21 03:00"), ("26141", "2026-09-22 03:00"),
                        ("26120", "2026-09-01 03:00")):
        (zc / f"{issue}-issue.json").write_text(json.dumps(
            {"matches": [{"kickoff_bj": kick[:10] + " 00:30"}, {"kickoff_bj": kick}]}),
            encoding="utf-8")


def test_postmatch_targets_pick_sealed_days_and_freshly_drawn_issues(tmp_path: Path):
    from nutmeg.decision.day_runner import postmatch_targets

    ctx = _ctx(tmp_path, [])
    _postmatch_sources(ctx)
    # 26141 未开奖、26120 太旧、09-18 超出回看
    assert postmatch_targets(ctx.data_dir, "2026-09-23") == [
        ("issue", "26140"), ("day", "2026-09-22")]


def test_settle_runs_postmatch_last_and_a_failure_only_marks_the_job(tmp_path: Path):
    log: list[list[str]] = []
    ctx = _ctx(tmp_path, log)
    _postmatch_sources(ctx)
    calls: list[tuple] = []

    def fake(data_dir, store, *, issue=None, day=None, today, fetch, ledger, espn):
        calls.append((issue, day, fetch, ledger))
        if issue:
            raise RuntimeError("store 写锁超时")
        return {"run": f"jczq-{day}", "notes_written": 4, "opened": ["a"], "closed": [],
                "league_written": 1, "fetch": {"2026-27": {"failed": []}}}

    ctx.postmatch = fake
    rec = run_job(ctx, "settle")
    assert (day_dir(ctx.data_dir, "2026-09-23") / "retro.md").exists()   # 结算照常
    assert [c[:3] for c in calls] == [("26140", None, True), (None, "2026-09-22", True)]
    assert calls[0][3] == tmp_path / "experiments" / "issue-tallies.jsonl"
    assert rec.exit == 1
    assert "赛后画像 jczq-2026-09-22 笔记 4·开 1·结 0·联赛 1" in rec.summary
    assert "赛后画像失败 26140" in rec.summary
    row = read_timeline(ctx.data_dir, "2026-09-23")[-1]["commands"][-1]
    assert row["cmd"].startswith("decision-profile-postmatch --issue 26140 --day 2026-09-22")
    assert row["exit"] == 1 and "写锁超时" in row["tail"]
    # 底稿已在时结算跳过，赛后画像仍跑
    calls.clear()
    ctx.postmatch = lambda *a, **k: {"run": "x", "notes_written": 0, "opened": [],
                                     "closed": [], "league_written": 0, "fetch": None}
    again = run_job(ctx, "settle")
    assert again.summary.startswith("skipped") and "赛后画像 x 笔记 0" in again.summary


def test_settle_without_postmatch_targets_adds_no_command_row(tmp_path: Path):
    ctx = _ctx(tmp_path, [])
    ctx.postmatch = lambda *a, **k: (_ for _ in ()).throw(AssertionError("不该跑"))
    rec = run_job(ctx, "settle")
    assert "赛后画像：没有" in rec.summary
    cmds = read_timeline(ctx.data_dir, "2026-09-23")[-1]["commands"]
    assert not any(str(c["cmd"]).startswith("decision-profile-postmatch") for c in cmds), cmds


def test_settle_offboard_runs_after_board_and_never_fails_the_job(tmp_path: Path):
    base = run_job(_ctx(tmp_path / "base", []), "settle").exit      # 没有板面外记录时的成败
    ctx = _ctx(tmp_path, [])
    seen = []

    def offboard(data_dir, store, *, today, espn):
        seen.append(espn)
        return {"teams": 210, "matches": 30, "matched": 29, "written": 40, "filled": 1,
                "requests": 60, "failed": 0, "seconds": 21.4, "conflicts": ["国米 X 写着缺阵"]}

    ctx.offboard = offboard
    rec = run_job(ctx, "settle")
    assert seen and rec.exit == base
    assert "板面外 29/30 场·新写 40·补 1·请求 60·21 秒" in rec.summary
    assert "伤停与首发矛盾 1 处待核：国米 X 写着缺阵" in rec.summary
    ctx.offboard = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("断网"))
    rec = run_job(ctx, "settle")
    assert rec.exit == 0 and "板面外赛后记录失败" in rec.summary
