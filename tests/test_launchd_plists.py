import os
import plistlib
import subprocess
from pathlib import Path

PLISTS = Path("ops/launchd")
EXPECTED = {
    # 15:45 第二趟：美洲晚场 09:45 常未封存（2026-09-30 执行链追补）
    "com.nutmeg.day.settle": ("09:45,15:45", "day run --job results", "day run --job settle"),
    # 2026-10-08：末两步（intake + jczq-build-reads）合成 research refresh，intake 不再一轮跑 3 次
    "com.nutmeg.jczq.research": ("10:00", "research run --day", "research refresh --day"),
    "com.nutmeg.day.brief": (
        "12:00,14:20,18:35", "day run --job brief", "--with-logic", "day publish",
    ),
    "com.nutmeg.day.broadcast": ("every 600s", "day run --job broadcast"),
    "com.nutmeg.rsi.loop": ("10:45", "rsi loop"),
    "com.nutmeg.arena.freeze": ("18:40", "arena freeze"),
    "com.nutmeg.arena.settle": ("09:50,15:50", "arena settle", "arena board"),
    # 2026-12-04：OpenClaw 最后两条确定性任务迁入 launchd（命令照搬，只换宿主）
    "com.nutmeg.decision.settle": (
        "08:10",
        "nutmeg ops-run decision.settle ",
        "nutmeg decision-settle --run-date $(date -v-1d +%Y-%m-%d) ",
        "--no-dry-run --format json",
        "scripts/openclaw/nutmeg_scheduler_ops.py build-context'",
    ),
    # 2026-12-30：竞彩终审（纸面，F36）；模板先入库，装载要 Jun 当次同意
    "com.nutmeg.jczq.final": (
        "11:15,17:45", "nutmeg ops-run jczq.final ",
        "nutmeg research jczq-final --day $(date +%F) ", "--data-dir __REPO_ROOT__/.nutmeg-data",
    ),
    # 2026-12-15：系统一每周重训（周一 11:30，在赛果回填、日结算、官方开奖与 RSI 闭环之后）
    "com.nutmeg.s1.weekly": (
        "11:30", "nutmeg ops-run s1.weekly ", "experiments/s1_scores.py",
        "experiments/decision_samples_build.py", "nutmeg research s1-weekly --data-dir ",
    ),
    "com.nutmeg.decision.pm": (
        "17:15",
        "/usr/bin/perl scripts/with_timeout.pl 900 ",
        "scripts/openclaw/nutmeg_scheduler_ops.py run-strict --stage am",
    ),
}


def _schedule(doc: dict) -> str:
    if "StartInterval" in doc:
        return f"every {doc['StartInterval']}s"
    cal = doc["StartCalendarInterval"]
    cal = cal if isinstance(cal, list) else [cal]
    return ",".join(f"{c['Hour']:02d}:{c.get('Minute', 0):02d}" for c in cal)


def test_every_plist_is_wellformed_and_self_consistent():
    for path in sorted(PLISTS.glob("com.nutmeg.*.plist")):
        doc = plistlib.loads(path.read_bytes())
        assert doc["Label"] == path.stem, path
        assert doc["ProgramArguments"], path
        # 常驻服务（decision.web，2026-10-13）没有排程，靠 KeepAlive 保活
        assert "StartCalendarInterval" in doc or "StartInterval" in doc \
            or doc.get("KeepAlive") is True, path


def test_daily_surface_plists_call_expected_commands():
    for label, (schedule, *fragments) in EXPECTED.items():
        doc = plistlib.loads((PLISTS / f"{label}.plist").read_bytes())
        assert _schedule(doc) == schedule, label
        program = " ".join(doc["ProgramArguments"])
        for fragment in fragments:
            assert fragment in program, (label, fragment)


def test_agent_router_is_resident_throttled_and_never_a_dry_run():
    """com.nutmeg.agent（2026-11-17）：常驻路由；装载要 Jun 当次同意（阶段门 A），这里只守定义。"""
    from nutmeg.agent.jobs import UV

    doc = plistlib.loads((PLISTS / "com.nutmeg.agent.plist").read_bytes())
    assert doc["KeepAlive"] is True and doc["RunAtLoad"] is True and doc["ThrottleInterval"] == 60
    assert "StartCalendarInterval" not in doc and "StartInterval" not in doc
    program = " ".join(doc["ProgramArguments"])
    root = doc["WorkingDirectory"]
    assert root == "__REPO_ROOT__"                          # 模板：安装脚本填成主工作区
    assert (f"exec {UV} run nutmeg agent run --data-dir {root}/.nutmeg-data"
            in program)                                   # exec：launchd 的 SIGTERM 直达路由
    assert "--dry-run" not in program and "--once" not in program
    for key in ("StandardOutPath", "StandardErrorPath"):
        assert doc[key].startswith(f"{root}/.nutmeg-data/logs/agent.")


def test_agent_watchdog_runs_every_half_hour_through_ops_run():
    """com.nutmeg.agent.watchdog（2026-11-17）：每 30 分钟经 ops-run 进运行账；装载同属阶段门 A。"""
    doc = plistlib.loads((PLISTS / "com.nutmeg.agent.watchdog.plist").read_bytes())
    assert doc["StartInterval"] == 1800 and "KeepAlive" not in doc
    program = " ".join(doc["ProgramArguments"])
    assert ("nutmeg ops-run agent.watchdog '/opt/homebrew/bin/uv run nutmeg agent watchdog'"
            in program)
    assert "--dry-run" not in program


def test_kernel_snapshot_runs_weekly_through_ops_run():
    """com.nutmeg.ontology.snapshot（2026-11-19）：内核库每周快照，经 ops-run 进运行账；
    定义入库，装载要 Jun 当次同意。"""
    doc = plistlib.loads((PLISTS / "com.nutmeg.ontology.snapshot.plist").read_bytes())
    assert doc["StartCalendarInterval"] == {"Weekday": 1, "Hour": 4, "Minute": 30}
    assert ("nutmeg ops-run ontology.snapshot '/opt/homebrew/bin/uv run nutmeg ontology snapshot'"
            in doc["ProgramArguments"][-1])



def test_migrated_settle_runs_yesterday_for_real_and_pm_never_retries():
    """decision.settle 结算的是昨天（`date -v-1d` 在 ops-run 的段里求值）、真写（--no-dry-run）；
    decision.pm 与 decision.am 一样不走 ops-run（run-strict 自判失败），命令照 OpenClaw 原样：
    没有 08:00 那种 30 分钟重试，超时 900 秒由 with_timeout.pl 守。"""
    settle = " ".join(plistlib.loads(
        (PLISTS / "com.nutmeg.decision.settle.plist").read_bytes())["ProgramArguments"])
    segment = settle.split("ops-run decision.settle ", 1)[1]
    assert segment.startswith("'") and "$(date -v-1d" in segment.split("'")[1]
    assert "--dry-run " not in settle.replace("--no-dry-run", "")
    pm = " ".join(plistlib.loads(
        (PLISTS / "com.nutmeg.decision.pm.plist").read_bytes())["ProgramArguments"])
    assert "ops-run" not in pm and "sleep" not in pm


def _install(home: Path, *args: str) -> subprocess.CompletedProcess:
    """跑安装脚本：假主目录 + 假 launchctl（装载状态记在文件里），绝不碰本机的 LaunchAgents。"""
    fake = home / "bin"
    fake.mkdir(parents=True, exist_ok=True)
    (fake / "launchctl").write_text(
        '#!/bin/sh\n'
        'echo "$@" >> "$HOME/calls"\n'
        'touch "$HOME/loaded"\n'
        'case "$1" in\n'
        '  list) grep -qx "$2" "$HOME/loaded" ;;\n'
        '  load) basename "$2" .plist >> "$HOME/loaded" ;;\n'
        '  unload) grep -vx "$(basename "$2" .plist)" "$HOME/loaded" > "$HOME/l2"; '
        'mv "$HOME/l2" "$HOME/loaded" ;;\n'
        'esac\n', "utf-8")
    (fake / "launchctl").chmod(0o755)
    env = {**os.environ, "HOME": str(home), "PATH": f"{fake}:{os.environ['PATH']}"}
    return subprocess.run(["bash", "scripts/install_launchd.sh", *args], env=env,
                          capture_output=True, text=True)


def test_templates_carry_no_machine_paths():
    """公开仓库（2026-12-22）：plist 是模板，不写死主目录与仓库位置。"""
    for path in PLISTS.glob("*.plist"):
        text = path.read_text("utf-8")
        assert "/Users/" not in text and "/home/" not in text, path
        assert plistlib.loads(path.read_bytes())["StandardOutPath"].startswith("__REPO_ROOT__/")


def test_install_script_previews_by_default_and_fills_every_placeholder(tmp_path):
    home, out = tmp_path / "home", tmp_path / "out"
    home.mkdir()
    result = _install(home, "--out", str(out))
    assert result.returncode == 1 and "未安装" in result.stdout, result.stderr
    assert {p.name for p in out.iterdir()} == {p.name for p in PLISTS.glob("*.plist")}
    for path in out.iterdir():
        doc = plistlib.loads(path.read_bytes())
        assert "__" not in path.read_text("utf-8")
        assert Path(doc["StandardOutPath"]).is_absolute()
    brief = plistlib.loads((out / "com.nutmeg.day.brief.plist").read_bytes())
    assert brief["EnvironmentVariables"]["PATH"].startswith(f"{home}/.local/bin:")
    assert not (home / "Library").exists() and not (home / "calls").exists()   # 预览什么都不碰
    assert _install(home, "--install").returncode == 2                         # 要点名或 --all


def test_install_script_writes_and_reloads_only_what_changed(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    agents = home / "Library" / "LaunchAgents"
    assert _install(home, "--install", "rsi.loop").returncode == 0
    assert [p.name for p in agents.iterdir()] == ["com.nutmeg.rsi.loop.plist"]
    assert _install(home, "rsi.loop").returncode == 0                          # 装完即一致
    (home / "calls").unlink()
    assert _install(home, "--install", "rsi.loop").returncode == 0
    assert "load" not in (home / "calls").read_text("utf-8")                   # 一致且已装载：不动
    target = agents / "com.nutmeg.rsi.loop.plist"
    target.write_text(target.read_text("utf-8").replace("45", "46"), "utf-8")
    assert _install(home, "--install", "rsi.loop").returncode == 0
    calls = (home / "calls").read_text("utf-8")
    assert calls.index("unload ") < calls.index("\nload ") and "46" not in target.read_text("utf-8")
