"""研究逐场落盘（2026-12-22）：三场做完两场时机器崩溃，等齐再写把两场一起丢了。

断法用真的子进程加 SIGKILL 模拟：没有 finally、没有收尾，和崩溃时一样。"""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from nutmeg.agent import events
from nutmeg.agent.cards import jczq_card
from nutmeg.decision.research_ledger import ResearchRunLedger
from nutmeg.decision.research_runner import run_day
from tests.decision.test_research_runner import BJ, GOOD, _board, _overlap_issue

DAY = "2026-09-19"

# 子进程：假会话按场次给回答；`die` 决定在哪一步把自己杀掉
_CHILD = '''
import json, os, signal, sys, time
from pathlib import Path
from nutmeg.decision import files
from nutmeg.decision.research_runner import run_day

cfg = json.loads(sys.argv[1])
root = Path(cfg["root"])
calls = root / "calls.txt"

def die():
    os.kill(os.getpid(), signal.SIGKILL)
    time.sleep(60)

def claude(system, brief):
    code = next(c for c in cfg["replies"] if c in brief)
    with open(calls, "a") as handle:
        handle.write(code + "\\n")
    if code == cfg["die_in_session"]:
        deadline = time.monotonic() + 20
        while not all((root / p).exists() for p in cfg["wait_for"]):
            if time.monotonic() > deadline:
                sys.exit("别的场没有先落盘")
            time.sleep(0.01)
        die()
    return 0, cfg["replies"][code], {"model": "fake", "cost_usd": 2.0}

fulfills = []
def fulfill(argv):
    if len(fulfills) == cfg["die_after_fulfills"]:
        die()
    fulfills.append(argv)
    with open(root / "fulfills.txt", "a") as handle:
        handle.write(argv[3] + " " + argv[argv.index("--match") + 1] + "\\n")
    return 0, ""

real_replace = os.replace
def replace(src, dst):
    if cfg["die_writing"] and Path(dst).name == cfg["die_writing"]:
        os.truncate(src, os.path.getsize(src) // 2)
        die()
    return real_replace(src, dst)
files.os.replace = replace

run_day(day=cfg["day"], jczq_dir=root, data_dir=root, claude=claude, fulfill=fulfill,
        profile=lambda match_id: {}, budget=10, concurrency=cfg["concurrency"],
        run_id="rr-killed", **cfg["kwargs"])
'''


def _killed_run(root, *, replies, die_in_session=None, wait_for=(), die_after_fulfills=-1,
                die_writing=None, concurrency=1, **kwargs):
    cfg = {"root": str(root), "day": DAY, "replies": replies, "die_in_session": die_in_session,
           "wait_for": list(wait_for), "die_after_fulfills": die_after_fulfills,
           "die_writing": die_writing, "concurrency": concurrency, "kwargs": kwargs}
    done = subprocess.run([sys.executable, "-c", _CHILD, json.dumps(cfg)], timeout=60,
                          capture_output=True, text=True, check=False)
    assert done.returncode == -9, done.stderr


def _rerun(root, calls, fulfills, **kwargs):
    def claude(system, brief):
        calls.append(brief)
        return 0, GOOD, {"model": "fake", "cost_usd": 1.0}

    return run_day(day=DAY, jczq_dir=root, data_dir=root, claude=claude,
                   fulfill=lambda argv: fulfills.append(
                       (argv[3], argv[argv.index("--match") + 1])) or (0, ""),
                   profile=lambda match_id: {}, budget=10, concurrency=1, **kwargs)


def _daily(root) -> Path:
    return root / "daily" / DAY


def _done_events(root):
    return [e.payload["file"] for e in events.after(root, 0) if e.topic == "research.done"]


def _status(report):
    return {row["code"]: row["status"] for row in report["matches"]}


THREE = {f"周五00{i}": GOOD for i in (1, 2, 3)}


@pytest.mark.parametrize("concurrency", [1, 2])
def test_a_run_killed_after_two_of_three_keeps_both_and_the_rerun_only_does_the_third(
        tmp_path, concurrency):
    root = _board(tmp_path)
    day_dir = _daily(root)
    first_two = [day_dir / f"research-周五00{i}.json" for i in (1, 2)]
    _killed_run(root, replies=THREE, die_in_session="周五003", concurrency=concurrency,
                wait_for=[str(p.relative_to(root)) for p in first_two])

    landed = [p.read_bytes() for p in first_two]
    assert all(json.loads(raw)["name"] == "A-B" for raw in landed)
    assert not (day_dir / "research-周五003.json").exists()
    # 后处理没有提前：事件账、RSI 义务都还没记，状态卡也不算「研究齐」
    assert _done_events(root) == [] and not (root / "fulfills.txt").exists()
    # 没收尾也查得到是哪一轮写的
    [partial] = ResearchRunLedger(day_dir).partials()
    assert partial["run_id"] == "rr-killed" and partial["finished_at"] is None
    assert {Path(row["output"]).name for row in partial["landed"]} == {p.name for p in first_two}

    calls, fulfills = [], []
    report = _rerun(root, calls, fulfills)

    assert len(calls) == 1 and "周五003" in calls[0]
    assert _status(report) == {"周五001": "skipped_done", "周五002": "skipped_done",
                               "周五003": "done"}
    assert report["recovered"] == 2 and report["written"] == 1
    assert [p.read_bytes() for p in first_two] == landed      # 原件没有重写（F30 仍是同一份）
    assert sorted(fulfills) == sorted((exp, f"m-{i}") for exp in ("R0", "R1") for i in (1, 2, 3))
    assert sorted(_done_events(root)) == [f"research-周五00{i}.json" for i in (1, 2, 3)]
    legs = json.loads((day_dir / "jczq-legs-base.json").read_text(encoding="utf-8"))["legs"]
    assert {leg["judgment_tier"] for leg in legs.values()} == {"deep_research"}

    daily = json.loads((day_dir / f"research-run-{DAY}.json").read_text(encoding="utf-8"))
    # 两轮在同一秒内起跑，账里先后不定
    killed, second = sorted(daily["runs"], key=lambda run: run["run_id"] != "rr-killed")
    assert killed["interrupted"] is True and killed["recovered_by"] == second["run_id"]
    assert _status(killed) == {"周五001": "done", "周五002": "done", "周五003": "interrupted"}
    assert killed["used_attempts"] == 3 and killed["written"] == 2      # 断掉那次照样占预算
    assert "landed" not in killed and "interrupted" not in second
    assert daily["telemetry"]["total_cost_usd"] == 5.0
    assert ResearchRunLedger(day_dir).partials() == []

    third = _rerun(root, calls, fulfills)                     # 接手只接一次
    assert len(calls) == 1 and len(fulfills) == 6 and "recovered" not in third


def test_attempts_of_the_killed_run_count_against_the_daily_budget(tmp_path):
    root = _board(tmp_path)
    _killed_run(root, replies=THREE, die_in_session="周五003")
    calls = []
    report = run_day(day=DAY, jczq_dir=root, data_dir=root, budget=3,
                     claude=lambda system, brief: calls.append(brief) or (0, GOOD),
                     fulfill=lambda argv: (0, ""), profile=lambda match_id: {})
    assert calls == [] and _status(report)["周五003"] == "skipped_budget"


def test_a_rejected_match_lands_before_the_run_ends_and_keeps_its_backoff(tmp_path):
    root = _board(tmp_path, n=2)
    rejected = _daily(root) / "research-周五001.rejected.json"
    _killed_run(root, replies={"周五001": "不是 JSON", "周五002": GOOD}, die_in_session="周五002",
                wait_for=[str(rejected.relative_to(root))], concurrency=2)
    assert json.loads(rejected.read_text(encoding="utf-8"))["attempts_total"] == 2

    calls, fulfills = [], []
    report = _rerun(root, calls, fulfills)
    assert _status(report) == {"周五001": "skipped_backoff", "周五002": "done"}
    assert len(calls) == 1 and {match for _exp, match in fulfills} == {"m-2"}
    assert "recovered" not in report


def test_a_run_killed_halfway_through_a_write_leaves_nothing_that_looks_like_research(tmp_path):
    root = _board(tmp_path, n=1)
    _killed_run(root, replies={"周五001": GOOD}, die_writing="research-周五001.json")
    day_dir = _daily(root)
    assert list(day_dir.glob(".research-周五001.json.*.tmp"))        # 半截留在临时文件里
    assert list(day_dir.glob("research-周五*")) == []

    calls, fulfills = [], []
    report = _rerun(root, calls, fulfills)
    assert _status(report) == {"周五001": "done"} and len(calls) == 1
    assert _done_events(root) == ["research-周五001.json"]
    [killed] = [run for run in ResearchRunLedger(day_dir).runs() if run["run_id"] == "rr-killed"]
    assert _status(killed) == {"周五001": "interrupted"} and killed["written"] == 0


@pytest.mark.parametrize("half", ["", GOOD[: len(GOOD) // 2]])
def test_a_half_written_research_file_is_not_taken_as_done(tmp_path, half):
    root = _board(tmp_path, n=1)
    path = _daily(root) / "research-周五001.json"
    path.write_text(half, encoding="utf-8")
    calls = []
    assert _status(_rerun(root, calls, [])) == {"周五001": "done"}
    assert len(calls) == 1 and json.loads(path.read_text(encoding="utf-8"))["name"] == "A-B"


def test_a_run_killed_while_settling_is_finished_without_repeating_what_was_done(tmp_path):
    """三场都落了盘、收尾到一半被杀：重跑一场都不用研究，只补没登记的。"""
    root = _board(tmp_path)
    _killed_run(root, replies=THREE, die_after_fulfills=2)
    assert (root / "fulfills.txt").read_text().split("\n")[:2] == ["R0 m-1", "R1 m-1"]

    calls, fulfills = [], []
    report = _rerun(root, calls, fulfills)
    assert calls == [] and report["written"] == 0 and report["recovered"] == 3
    assert fulfills == [("R0", "m-2"), ("R1", "m-2"), ("R0", "m-3"), ("R1", "m-3")]
    assert _done_events(root).count("research-周五001.json") == 1


def test_zucai_only_matches_land_one_by_one_too(tmp_path):
    root = _board(tmp_path, n=1)
    zdir = _overlap_issue(tmp_path, with_research=False)
    (zdir / "26133-channel-map.json").write_text("{}", encoding="utf-8")
    own = zdir / "26133-research-m1.json"
    _killed_run(root, replies={"足彩26133-01": GOOD, "周五001": GOOD}, die_in_session="周五001",
                wait_for=[str(own.relative_to(root))])
    calls, fulfills = [], []
    report = _rerun(root, calls, fulfills)
    assert _status(report) == {"周五001": "done", "足彩26133-01": "skipped_done"}
    assert sorted(fulfills) == [("R0", "m-1"), ("R1", "m-1"), ("R1", "z-1")]
    assert events.after(root, 0)[0].thread == "zucai:26133"


def test_the_trial_lane_recovers_without_touching_live_books(tmp_path):
    root = _board(tmp_path, n=2)
    trial = {"trial": True, "trial_name": "fields-v1"}
    _killed_run(root, replies=THREE, die_in_session="周五002", **trial)
    calls, fulfills = [], []
    report = _rerun(root, calls, fulfills, **trial)
    assert _status(report) == {"周五001": "skipped_done", "周五002": "done"}
    assert fulfills == [] and _done_events(root) == []
    assert list(_daily(root).glob("research*")) == []


def test_products_land_while_other_sessions_run_but_the_followups_wait_for_all(tmp_path):
    root = _board(tmp_path)
    day_dir, fulfills, seen = _daily(root), [], []

    def claude(system, brief):
        card = jczq_card(root, DAY, now=datetime.now(BJ))
        seen.append((len([p for p in day_dir.glob("research-周*.json")]), len(fulfills),
                     len(_done_events(root)),
                     next(ok for name, ok, _ in card.steps if name == "研究")))
        return 0, GOOD

    run_day(day=DAY, jczq_dir=root, data_dir=root, claude=claude, concurrency=1,
            fulfill=lambda argv: fulfills.append(argv) or (0, ""), profile=lambda match_id: {})
    assert seen == [(0, 0, 0, False), (1, 0, 0, False), (2, 0, 0, False)]
    assert len(fulfills) == 6 and len(_done_events(root)) == 3


def test_a_product_quarantined_by_a_refresh_during_the_run_is_not_registered(tmp_path):
    """逐场落盘后，跑到一半的定时刷新可能把已落盘的一场驳回（删原件）：收尾不能再给它
    记落盘事件、登记义务、标 deep_research。"""
    root = _board(tmp_path, n=2)
    first, fulfills = _daily(root) / "research-周五001.json", []

    def claude(system, brief):
        if "周五002" in brief:
            first.unlink()
        return 0, GOOD

    run_day(day=DAY, jczq_dir=root, data_dir=root, claude=claude, concurrency=1,
            fulfill=lambda argv: fulfills.append(argv[argv.index("--match") + 1]) or (0, ""),
            profile=lambda match_id: {})
    assert set(fulfills) == {"m-2"} and _done_events(root) == ["research-周五002.json"]
    legs = json.loads((_daily(root) / "jczq-legs-base.json").read_text(encoding="utf-8"))["legs"]
    assert legs["周五001"]["judgment_tier"] == "price_only"
