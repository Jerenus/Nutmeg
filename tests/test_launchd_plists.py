import plistlib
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
    assert (f"exec {UV} run nutmeg agent run --data-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data"
            in program)                                   # exec：launchd 的 SIGTERM 直达路由
    assert "--dry-run" not in program and "--once" not in program
    for key in ("StandardOutPath", "StandardErrorPath"):
        assert doc[key].startswith("/Users/jz71/Projects/Nutmeg/.nutmeg-data/logs/agent.")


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

