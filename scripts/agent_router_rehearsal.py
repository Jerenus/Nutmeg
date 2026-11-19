#!/usr/bin/env python3
"""门 A 前的路由沙盒演练（2026-11-17）：生产事件账副本重放 + 26165 全期时间机器；
2026-11-19 起加竞彩泳道（板面入库 → 研究 → 判决页）与足彩结账（官方奖金 → 复盘编码）；
2026-11-20 起加结账迟到（看门狗记账 → 路由重试一次 → 次日仍没结才推）。

只在沙盒副本上跑（建法见 `.claude/skills/verify/SKILL.md` 第 2 节），作业启动器与推送器都是假的：
绝不真起作业、绝不真推。用法：

    NUTMEG_DATA_DIR="$SB" uv run python scripts/agent_router_rehearsal.py "$SB"

它会把沙盒里 26165 的研究 / 核验 / 分析包文件、11-16 与 11-18 两天竞彩目录的研究与判决页
先挪进 `$SB/_hold/` 再按时间线挪回来，还会把沙盒里 26165 分析包的 §5 复盘清成占位、
把沙盒官方奖金缓存的刷新时刻改到 11-18 09:45（记分牌里 26165 那一行先拿掉、最后放回），
所以每次都要用新建的沙盒。结果记在 `docs/superpowers/evidence/2026-11-17-router-rehearsal.md`。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

ISSUE, THREAD = "26165", "zucai:26165"          # 截止 2026-11-16 22:00
JDAY, JTHREAD = "2026-11-18", "jczq:2026-11-18"  # 板面 17:15 才入库的一天（四场，次日清晨开球）
PDAY, PTHREAD = "2026-11-16", "jczq:2026-11-16"  # 26165 截止的那天：并集池的刷新归足彩规则
# 重放只许起这些幂等作业、只许推这些提醒；别的前缀出现就是规则越界
IDEMPOTENT = ("settle:", "refresh:", "factcheck:", "research:", "verdict:", "retry:")
REMINDERS = ("retro:", "alert:")


class Proc:
    """假进程：`code` 置数之前一直算在跑。"""
    count = 0

    def __init__(self) -> None:
        Proc.count += 1
        self.pid = 4_000_000 + Proc.count
        self.code = None

    def poll(self):
        return self.code


def main(sandbox: str) -> int:
    sb = Path(sandbox).absolute()
    production = Path(__file__).resolve().parents[1] / ".nutmeg-data"
    env = os.environ.get("NUTMEG_DATA_DIR")
    if sb.name != ".nutmeg-data" or sb == production or env != str(sb):
        print("只在沙盒副本上跑：参数与 NUTMEG_DATA_DIR 都要指向沙盒的 .nutmeg-data")
        return 2

    from nutmeg.agent import events, jobs, metrics, router, rules, watchdog
    from nutmeg.agent.cards import card_for
    from nutmeg.decision.bj_time import BJ

    zdir, hold = sb / "zucai", sb / "_hold"
    hold.mkdir(exist_ok=True)
    checks: list[tuple[str, bool]] = []
    spawned: list[tuple[list[str], Proc]] = []
    pushed: list[tuple[str, str]] = []
    fail_next = {"n": 0}

    def at(stamp: str) -> datetime:
        return datetime.fromisoformat(stamp).replace(tzinfo=BJ)

    def spawner(argv, data_dir):
        proc = Proc()
        spawned.append((argv, proc))
        return proc

    def notifier(action, root):
        if fail_next["n"]:
            fail_next["n"] -= 1
            return "failed"
        if any(key == action.key for key, _ in pushed):
            return "deduplicated"
        pushed.append((action.key, action.text))
        return "sent"

    def tick(stamp: str, label: str):
        r = router.tick(sb, now=at(stamp), spawner=spawner, notifier=notifier)
        print(f"\n[{stamp}] {label}\n   事件 {r.events} 定时器 {r.timers} 起 {r.started} "
              f"推 {r.notified} 完 {r.finished} 错 {r.errors}")
        return r

    def expect(name: str, cond, detail: str = "") -> None:
        checks.append((name, bool(cond)))
        print(f"   {'✓' if cond else '✗'} {name} {detail}")

    def move(src: Path, dst: Path, pattern: str) -> None:
        for path in src.glob(pattern):
            shutil.move(str(path), dst / path.name)

    def finish_all(code: int = 0) -> None:
        for _, proc in spawned:
            if proc.code is None:
                proc.code = code

    def emit(topic: str, payload: dict, thread: str = THREAD, **kw) -> None:
        events.emit(sb, topic, thread, payload, source="rehearsal", **kw)

    def segments(index: int = -1) -> list[str]:
        """第 index 个假作业的各段命令（argv＝ops-run <标签> <段>… --data-dir <根>）。"""
        return list(spawned[index][0][5:-2])

    def blank_retro(packet: Path) -> None:
        """把沙盒里分析包的 §5 复盘清成一行占位（状态卡回到「复盘未写」）。"""
        keep, skipping = [], False
        for line in packet.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                skipping = "复盘" in line
                keep.append(line)
                if skipping:
                    keep.append("（演练：占位）")
            elif not skipping:
                keep.append(line)
        packet.write_text("\n".join(keep) + "\n", encoding="utf-8")

    ledger_size = (sb / "notifications" / "ledger.jsonl").stat().st_size

    # ── 一、生产事件从头重放 ──────────────────────────────────────────
    n_prod = events.latest(sb)
    events.advance(sb, router.CONSUMER, 0)
    replay_started, replay_pushed, replay_errors = [], [], []
    for _ in range(40):                         # 一轮最多读 500 条：读到头为止
        r = tick("2026-11-17T15:00:00", f"生产事件账从头重放（共 {n_prod} 条）")
        replay_started += r.started
        replay_pushed += r.notified
        replay_errors += r.errors
        if events.cursor(sb, router.CONSUMER) >= n_prod:
            break
    expect("生产事件全部读完", events.cursor(sb, router.CONSUMER) >= n_prod)
    # 账里已经有 26165 的官方奖金事件、26166 的研究落盘事件：重放会起结账与刷新。
    # 真实装载时路由第一次从最新序号起，不重放；停过一阵再起来才会补这些，补的都幂等。
    expect("重放只起白名单里的幂等作业、只推提醒",
           all(k.startswith(IDEMPOTENT) for k in replay_started)
           and all(k.startswith(REMINDERS) for k in replay_pushed),
           f"起 {replay_started} 推 {replay_pushed}")
    expect("无错误", not replay_errors, str(replay_errors))
    beat = json.loads((sb / "agent" / "heartbeat.json").read_text(encoding="utf-8"))
    expect("心跳已写", str(beat.get("at", "")).startswith("2026-11-17T15:00"))
    finish_all()
    tick("2026-11-17T15:01:00", "重放起的作业收尾")
    base_push = len(pushed)

    # ── 二、26165 时间机器 ────────────────────────────────────────────
    for pattern in (f"{ISSUE}-research-m*.json", f"{ISSUE}-factcheck-m*.json", f"{ISSUE}-packet.*"):
        move(zdir, hold, pattern)
    steps = {n: (ok, note) for n, ok, note in
             card_for(sb, THREAD, now=at("2026-11-15T09:00:00")).steps}
    expect("沙盒里研究已回到未齐", not steps["研究"][0], str(steps["研究"]))

    emit("zucai.prep", {"slot": "morning"})
    r = tick("2026-11-15T09:00:00", "离停售 37 小时来备料")
    expect("超过 36 小时不起研究", not r.started)

    emit("zucai.prep", {"slot": "afternoon"})
    r = tick("2026-11-15T11:00:00", "离停售 35 小时来备料")
    expect("起研究一次", len(r.started) == 1 and r.started[0].startswith("research:"),
           str(r.started))
    argv = spawned[-1][0]
    expect("命令是 ops-run 包装、数据目录是沙盒",
           argv[3] == "ops-run" and str(sb) in " ".join(argv))

    emit("zucai.prep", {"slot": "revision"})
    emit("zucai.prep", {"slot": "afternoon"})
    r = tick("2026-11-15T11:05:00", "研究在跑时又来两次备料")
    expect("同类在跑不再起", not r.started)

    finish_all()
    r = tick("2026-11-15T12:30:00", "研究作业跑完")
    expect("作业结局记 ok", len(r.finished) == 1)

    emit("zucai.prep", {"slot": "afternoon"})
    r = tick("2026-11-15T12:35:00", "同一档备料当天重复（研究仍未齐）")
    expect("同键不重复起（作业表唯一键）", not r.started and not r.errors)

    move(hold, zdir, f"{ISSUE}-research-m*.json")
    emit("research.done", {"file": f"{ISSUE}-research-m14.json"})
    emit("research.done", {"file": f"{ISSUE}-research-m13.json"})
    r = tick("2026-11-15T13:00:00", "研究 14/14 落盘（两条 research.done）")
    expect("刷新只起一次", len(r.started) == 1 and r.started[0].startswith("refresh:"),
           str(r.started))
    finish_all()
    tick("2026-11-15T13:10:00", "刷新跑完")

    r = tick("2026-11-16T11:59:00", "离停售 10 小时 01 分")
    expect("定时器未到不响", r.timers == 0 and not r.started)
    r = tick("2026-11-16T12:00:00", "离停售 10 小时整")
    expect("核验定时器响、起核验",
           r.timers == 1 and len(r.started) == 1 and r.started[0].startswith("factcheck:"),
           str(r.started))
    r = tick("2026-11-16T12:00:30", "下一轮")
    expect("定时器只响一次", r.timers == 0 and not r.started)
    finish_all()
    move(hold, zdir, f"{ISSUE}-factcheck-m*.json")
    tick("2026-11-16T12:20:00", "核验跑完")

    hit = {"file": f"{ISSUE}-research-m6.json", "anchor": "home",
           "contradicted": [{"side": "home", "claim": "演练用：主队主力已复出", "published": ""}]}
    emit("factcheck.done", hit)
    r = tick("2026-11-16T14:00:00", "离停售 8 小时出锚方反证")
    expect("6 小时外不推", not r.notified)
    emit("factcheck.done", hit)
    fail_next["n"] = 1
    r = tick("2026-11-16T17:00:00", "离停售 5 小时出锚方反证，推送器第一次失败")
    expect("推送失败记错并留待推",
           r.errors and (sb / "agent" / "pending-pushes.json").exists(), str(r.errors))
    r = tick("2026-11-16T17:00:30", "下一轮补推")
    expect("补推成功且只推一条", r.notified and len(pushed) == base_push + 1)
    emit("factcheck.done", hit)
    tick("2026-11-16T17:30:00", "同一场反证再来一次")
    expect("同键不重复推", len(pushed) == base_push + 1)

    emit("research.done", {"file": f"{ISSUE}-research-m3.json"})
    r = tick("2026-11-16T18:00:00", "离停售 4 小时晚到一份研究")
    expect("晚到研究起刷新 + 单独核验",
           any(k.startswith("refresh:") for k in r.started)
           and any(k.startswith("factcheck:") for k in r.started), str(r.started))
    finish_all()
    tick("2026-11-16T18:20:00", "跑完")

    r = tick("2026-11-16T19:00:00", "离停售 3 小时")
    expect("临近截止定时器响、只进状态卡不起作业",
           r.timers == 1 and not r.started and not r.notified)

    emit("research.done", {"file": f"{ISSUE}-research-m2.json"})
    tick("2026-11-16T20:00:00", "再来一份研究（起作业后模拟路由重启）")
    jobs._PROCS.clear()                         # 重启：手里没有进程句柄，进程号也查不到
    r = tick("2026-11-16T20:01:00", "重启后的第一轮")
    lost = [j.key for j in jobs.recent(sb) if j.status == "lost"]
    expect("重启后孤儿作业记 lost", lost and r.finished, str(lost))

    emit("zucai.prep", {"slot": "revision"})
    emit("research.done", {"file": f"{ISSUE}-research-m1.json"})
    emit("factcheck.done", hit)
    n_jobs, n_push = len(spawned), len(pushed)
    tick("2026-11-16T22:30:00", "停售后来备料 / 研究 / 反证")
    expect("停售后不起作业不推", len(spawned) == n_jobs and len(pushed) == n_push)

    emit("agent.dispatch.requested", {"verb": "research"})
    emit("human.message", {"text": "演练：把 26165 重研一下"}, thread="inbox")
    r = tick("2026-11-16T22:31:00", "派发请求与自由文本（慢路径关着）")
    expect("慢路径关着：派发与分诊都不起，派发被拒留痕",
           len(spawned) == n_jobs and len(r.errors) == 1 and "派发被拒" in r.errors[0],
           str(r.errors))

    # ── 二之二、足彩结账（2026-11-19）：官方奖金入库 → 官方赛果 + 复盘编码，每期一次 ──
    move(hold, zdir, f"{ISSUE}-packet.*")
    blank_retro(zdir / f"{ISSUE}-packet.md")
    prize = json.loads((zdir / "official-prizes.json").read_text(encoding="utf-8"))[
        "issues"][ISSUE]["renjiu"]["stake_amount"]
    # 载荷里故意放一个错的单注：结账的钱数只认官方奖金缓存
    emit("zucai.prizes.official", {"renjiu": {"stake_count": 1, "stake_amount": 1}},
         dedupe_key=f"prizes:{ISSUE}:rehearsal")
    tick("2026-11-18T10:00:00", "官方奖金出了、复盘未写")
    expect("推一条复盘提醒", len(pushed) == n_push + 1 and "复盘" in pushed[-1][1])
    settle = [(argv, proc) for argv, proc in spawned if argv[4] == "agent.settle_when_prized"]
    expect("结账作业整期只起一次（重放那次或这次）",
           len(settle) == 1 and [j.key for j in jobs.recent(sb, limit=200)].count(
               f"settle:{THREAD}") == 1, str([argv[4:] for argv, _ in settle]))
    segs = list(settle[0][0][5:-2]) if settle else []
    expect("结账两段：官方赛果入库 → 复盘编码，单注取缓存、目录是沙盒",
           len(segs) == 2
           and segs[0].endswith(f"zucai-official --issue {ISSUE} --zucai-dir {sb}/zucai")
           and segs[1].endswith(f"retro encode --issue {ISSUE} --prize-per-note {prize!r} "
                                f"--data-dir {sb}"), str(segs))
    finish_all()
    tick("2026-11-18T10:05:00", "结账跑完")

    # ── 二之三、竞彩泳道（2026-11-19）：板面入库 → 研究 → 刷新 + 判决页 ────────────
    jdir = sb / "jczq" / "daily" / JDAY
    jhold = hold / "jczq-late"
    jhold.mkdir(exist_ok=True)
    legs = json.loads((jdir / "jczq-legs-base.json").read_text(encoding="utf-8"))["legs"]
    move(jdir, jhold, "research-周*.json")
    move(jdir, jhold, "verdict.html")
    for leg in legs.values():                   # 板面入库：内核桥每场转一条判读草稿
        emit("read.drafted", {"match_id": leg["match_id"]}, thread=JTHREAD)
    r = tick("2026-11-18T17:15:30", f"竞彩板 17:15 才入库（{len(legs)} 条判读草稿）")
    expect("入板即起研究、只起一次",
           r.started == [f"research:{JTHREAD}:2026-11-18T17"], str(r.started))
    expect("研究命令带齐两个沙盒目录",
           segments() and segments()[0].endswith(
               f"research run --day {JDAY} --data-dir {sb} --jczq-dir {sb}/jczq")
           and spawned[-1][0][4] == "agent.jczq_research_when_board", str(segments()))
    emit("read.drafted", {"match_id": "rehearsal-again"}, thread=JTHREAD)
    r = tick("2026-11-18T17:16:00", "研究在跑时板面又刷了一次")
    expect("研究在跑不再起", not r.started)
    move(jhold, jdir, "research-周*.json")
    for code in sorted(legs):
        emit("research.done", {"file": f"research-{code}.json"}, thread=JTHREAD)
    r = tick("2026-11-18T17:39:30", f"研究 {len(legs)}/{len(legs)} 落盘，研究作业还没退出")
    expect("研究落盘事件本身不起刷新", not r.started, str(r.started))
    finish_all()
    r = tick("2026-11-18T17:40:00", "研究作业退出")
    expect("收到研究作业结局",
           r.finished == [f"research:{JTHREAD}:2026-11-18T17"] and not r.started,
           f"完 {r.finished} 起 {r.started}")
    r = tick("2026-11-18T17:40:30", "下一轮接研究作业的结局事件")
    expect("研究作业跑完：刷新 + 判决页，只起一次",
           r.started == [f"verdict:{JTHREAD}:2026-11-18T17"], str(r.started))
    expect("先刷新再出页", len(segments()) == 2 and "research refresh --day" in segments()[0]
           and "research verdict --day" in segments()[1], str(segments()))
    finish_all()
    move(jhold, jdir, "verdict.html")
    emit("read.drafted", {"match_id": "rehearsal-refresh"}, thread=JTHREAD)
    r = tick("2026-11-18T18:05:00", "刷新带出的判读草稿事件（判决页已有）")
    expect("已有判决页不再出页", not r.started, str(r.started))
    emit("read.drafted", {"match_id": "rehearsal-next-day"}, thread=JTHREAD)
    r = tick("2026-11-19T10:00:00", "隔天又来一条这块板的事件")
    expect("过了业务日的板不动", not r.started, str(r.started))

    # 有足彩期同日截止（26165，11-16 22:00）：足彩那条刷新在跑时竞彩侧让开，之后只出页
    pdir, phold = sb / "jczq" / "daily" / PDAY, hold / "jczq-pool"
    phold.mkdir(exist_ok=True)
    move(pdir, phold, "verdict.html")
    emit("research.done", {"file": f"{ISSUE}-research-m9.json"})
    emit("agent.job.ok", {"rule": "jczq_research_when_board", "key": "rehearsal", "exit": 0},
         thread=PTHREAD)
    r = tick("2026-11-16T13:00:00", f"{ISSUE} 截止日：足彩刷新与竞彩研究结局落在同一轮")
    expect("足彩刷新在跑：竞彩侧不再起一份刷新",       # 窗口内晚到研究的单独核验照起
           f"refresh:{THREAD}:2026-11-16T13" in r.started
           and not any(k.startswith("verdict:") for k in r.started), str(r.started))
    finish_all()
    emit("read.drafted", {"match_id": "rehearsal-pool"}, thread=PTHREAD)
    r = tick("2026-11-16T13:05:00", "足彩刷新带出的判读草稿事件")
    expect("只出判决页、不带刷新",
           r.started == [f"verdict:{PTHREAD}:2026-11-16T13"] and len(segments()) == 1
           and "research verdict --day" in segments()[0], f"{r.started} {segments()}")
    finish_all()
    move(phold, pdir, "verdict.html")
    tick("2026-11-16T13:10:00", "判决页跑完")

    # ── 三、看门狗（门 A 一起装载；只观察、记账、推送，重试交给路由）────
    alerts: list[tuple[str, str]] = []

    def wd_notifier(finding, root):
        if any(key == finding.key for key, _ in alerts):
            return "deduplicated"
        alerts.append((finding.key, finding.text))
        return "sent"

    def dog(stamp: str, label: str, launchctl_text: str = ""):
        rows = watchdog.run(sb, now=at(stamp), launchctl_text=launchctl_text, notifier=wd_notifier)
        shown = [(row["key"], "新" if row["new"] else "旧", row["pushed"]) for row in rows
                 if row["kind"] != "digest"]
        print(f"\n[{stamp}] 看门狗：{label}\n   {shown}")
        return {row["key"]: row for row in rows}

    for pattern in (f"{ISSUE}-research-m*.json", f"{ISSUE}-factcheck-m*.json", f"{ISSUE}-packet.*"):
        move(zdir, hold, pattern)
    found = dog("2026-11-16T11:00:00", "离停售 11 小时，研究未齐")
    expect("10 小时外不报时限", not any(k.startswith("research_late") for k in found))
    found = dog("2026-11-16T12:30:00", "离停售 9.5 小时，研究未齐")
    row = found.get(f"research_late:{ISSUE}:10h")
    expect("研究迟到只记账不推", row and row["new"] and row["pushed"] is None, str(row))
    n_jobs = len(spawned)
    r = tick("2026-11-16T12:30:30", "路由接看门狗的可重试提醒")
    expect("路由起一次重试研究", len(spawned) == n_jobs + 1
           and r.started == [f"retry:research_late:{ISSUE}:10h"], str(r.started))
    found = dog("2026-11-16T13:00:00", "半小时后研究仍未齐")
    expect("同一条发现不重复记", not found[f"research_late:{ISSUE}:10h"]["new"])
    r = tick("2026-11-16T13:00:30", "路由下一轮")
    expect("不重复起重试", len(spawned) == n_jobs + 1)
    finish_all()
    tick("2026-11-16T13:30:00", "重试研究跑完（研究仍未落盘）")
    found = dog("2026-11-16T16:30:00", "离停售 5.5 小时，研究 / 核验 / 分析包都没就位")
    pushed_keys = sorted(k for k, row in found.items() if row["pushed"] == "sent")
    expect("6 小时线：研究与分析包各推一条，核验只记账",
           pushed_keys == [f"packet_late:{ISSUE}:6h", f"research_late:{ISSUE}:6h"]
           and found[f"factcheck_late:{ISSUE}:6h"]["pushed"] is None, str(pushed_keys))
    for pattern in (f"{ISSUE}-research-m*.json", f"{ISSUE}-factcheck-m*.json", f"{ISSUE}-packet.*"):
        move(hold, zdir, pattern)
    found = dog("2026-11-16T19:30:00", "离停售 2.5 小时，三样都已就位")
    expect("就位后不再报时限", not any("_late:" in k for k in found), str(list(found)))

    loaded = "123\t0\tcom.nutmeg.agent\n-\t0\tcom.nutmeg.agent.watchdog\n"
    r = tick("2026-11-16T19:31:00", "路由这时才读到三小时前的核验提醒（顺带写心跳）")
    expect("已就位的步骤不因旧提醒重试", not r.started, str(r.started))
    found = dog("2026-11-16T19:36:00", "路由装载着、心跳 5 分钟前", loaded)
    expect("心跳 10 分钟内不报", not any(k.startswith("router_down") for k in found))
    found = dog("2026-11-16T19:45:00", "路由装载着、心跳 14 分钟前", loaded)
    expect("心跳断了推一条", any(k.startswith("router_down") and row["pushed"] == "sent"
                               for k, row in found.items()), str(list(found)))
    found = dog("2026-11-16T19:45:00", "路由没装载（现在的生产状态）")
    expect("没装载不报心跳", not any(k.startswith("router_down") for k in found))

    emit("research.done", {"file": f"{ISSUE}-research-m5.json"})
    tick("2026-11-16T19:50:00", "起一个作业，之后一直不结束")
    found = dog("2026-11-16T21:55:00", "作业跑了 2 小时 05 分")
    stuck = [k for k, row in found.items() if k.startswith("job_stuck") and row["pushed"] == "sent"]
    expect("同时卡住的两个作业只推一条", len(stuck) == 1, str(stuck))
    finish_all()
    tick("2026-11-16T21:56:00", "作业结束")

    # 结账迟到（2026-11-20）：官方奖金在、记分牌没结 → 1 小时后记账并交路由重试一次；
    # 开奖日次日 09:00 仍没结才推。沙盒里先把 26165 从记分牌拿掉，最后放回。
    board, cache = sb / "scoreboard.json", zdir / "official-prizes.json"
    scoreboard = json.loads(board.read_text(encoding="utf-8"))
    settled_row = scoreboard["tickets"].pop(ISSUE)
    board.write_text(json.dumps(scoreboard, ensure_ascii=False, indent=1), encoding="utf-8")
    cached = json.loads(cache.read_text(encoding="utf-8"))
    cache.write_text(json.dumps({**cached, "fetched_at": "2026-11-18T09:45:00+08:00"},
                                ensure_ascii=False, indent=1), encoding="utf-8")
    steps = {n: (ok, note) for n, ok, note in
             card_for(sb, THREAD, now=at("2026-11-18T10:30:00")).steps}
    expect("沙盒里 26165 回到官方奖金 ✓、结账 ✗",
           steps["官方奖金"][0] and not steps["结账"][0], str(steps["结账"]))
    late, next_day = f"settle_late:{ISSUE}:1h", f"settle_late:{ISSUE}:next-day"
    found = dog("2026-11-18T10:30:00", "官方奖金缓存刷新后 45 分钟，记分牌没结")
    expect("一小时内不报结账迟到", not any(k.startswith("settle_late") for k in found))
    found = dog("2026-11-18T11:00:00", "刷新后 1 小时 15 分")
    row = found.get(late)
    expect("结账迟到只记账不推、当天没有推送档",
           row and row["new"] and row["pushed"] is None and next_day not in found, str(row))
    n_jobs = len(spawned)
    r = tick("2026-11-18T11:00:30", "路由接结账迟到的提醒")
    expect("路由重试结账一次，两段命令与头一次逐字相同",
           r.started == [f"retry:{late}"] and len(spawned) == n_jobs + 1
           and segments() == segs and spawned[-1][0][4] == "agent.retry_after_watchdog",
           f"{r.started} {segments()}")
    found = dog("2026-11-18T11:30:00", "半小时后仍没结")
    r = tick("2026-11-18T11:30:30", "路由下一轮")
    expect("同一条提醒不重复记、不重复起",
           not found[late]["new"] and not r.started and len(spawned) == n_jobs + 1)
    finish_all(1)
    tick("2026-11-18T11:35:00", "重试也没成（退出码 1）")
    found = dog("2026-11-19T09:00:00", "开奖日次日 09:00 仍没结")
    expect("次日仍没结才推一条",
           found[next_day]["pushed"] == "sent" and found[late]["pushed"] is None,
           str(found.get(next_day)))
    r = tick("2026-11-19T09:00:30", "路由读到只推不重试的那一档")
    expect("推送档不起作业", not r.started and len(spawned) == n_jobs + 1, str(r.started))
    scoreboard["tickets"][ISSUE] = settled_row
    board.write_text(json.dumps(scoreboard, ensure_ascii=False, indent=1), encoding="utf-8")
    found = dog("2026-11-19T09:30:00", "会话手工补结之后")
    expect("结了不再报", not any(k.startswith("settle_late") for k in found), str(list(found)))

    digests = [key for key, _ in alerts if key.startswith("digest:")]
    expect("周清单一周只推一次", len(digests) == 1, str(digests))
    print(f"\n看门狗在这条故意出事的时间线上共推 {len(alerts)} 条："
          f"{[key for key, _ in alerts]}")

    # ── 四、收尾核对 ──────────────────────────────────────────────────
    rows = jobs.recent(sb, limit=100)
    print("\n作业表：")
    for job in reversed(rows):
        print(f"   #{job.job_id} {job.status:7s} {job.started_at[5:16]} {job.key}")
    outside = [argv for job in rows for argv in job.commands
               if tuple(argv[:2]) not in rules.BASE_ALLOWED]
    expect("没有真实推送进通知账",
           (sb / "notifications" / "ledger.jsonl").stat().st_size == ledger_size)
    expect("作业表里每条命令都在白名单", not outside, str(outside))
    expect("作业键无重复", len({job.key for job in rows}) == len(rows))
    week = metrics.weekly(sb, now=at("2026-11-18T10:00:00"), weeks=1)
    expect("门 B 度量不把设计内的多次运行算成重复", not week[0]["repeats"],
           str(week[0]["repeats"]))
    print("\n" + metrics.render(week))
    passed = sum(1 for _, ok in checks if ok)
    print(f"\n演练结果：{passed}/{len(checks)} 项符合预期；起作业 {len(spawned)} 个（全是假进程）、"
          f"路由推 {len(pushed)} 条、看门狗推 {len(alerts)} 条（全是假推送）")
    for name, ok in checks:
        if not ok:
            print("   ✗", name)
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
