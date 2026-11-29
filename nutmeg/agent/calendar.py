"""业务日历（类 Super-agent S2，2026-11-17）：时刻从数据算，不是固定钟点。

足彩期次：截止前 10 小时该核验（售日上午的研究常在 10:00 前后落盘）、截止前 3 小时进入临近截止。
定时器到点写一条 `agent.timer` 事件（去重键 timer:<kind>:<期>，同一个只响一次），由路由规则接手。
`due` 只读（`agent run --dry-run` 用）：列出到点、还没响过的定时器，不建库、不写事件。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.agent import events
from nutmeg.agent.cards import active_issues
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

FACTCHECK_BEFORE = timedelta(hours=10)
DEADLINE_SOON = timedelta(hours=3)
KINDS = (("factcheck_due", FACTCHECK_BEFORE), ("deadline_soon", DEADLINE_SOON))
PACKET_DRAFT_BEFORE = timedelta(hours=9)


def _kinds() -> tuple:
    """起草员开着才多一个停售前 9 小时的兜底定时器（核验事件丢了也能起草；S5，2026-11-17）。
    每次现读设置：开关 off 时定时器根本不排。"""
    from nutmeg.config.settings import AppSettings

    extra = ((("packet_draft_due", PACKET_DRAFT_BEFORE),)
             if AppSettings().agent_packet_drafter != "off" else ())
    return KINDS + extra


@dataclass(frozen=True)
class Timer:
    kind: str
    thread: str
    at: datetime
    key: str


def zucai_timers(data_dir, *, now: datetime) -> list[Timer]:
    """在跑期次（`cards.active_issues`）里还没停售的，每期一组定时器。"""
    out = []
    for issue in active_issues(data_dir, now=now):
        doc = read_json(Path(data_dir) / "zucai" / f"{issue}-issue.json", {}) or {}
        deadline = parse_bj(doc.get("sale_deadline"))
        if deadline is None or deadline <= now:
            continue
        out += [Timer(kind, f"zucai:{issue}", deadline - before, f"timer:{kind}:{issue}")
                for kind, before in _kinds()]
    return out


NOMINATE_WEEKDAY, NOMINATE_HOUR = 0, 3          # 周一 03:00（北京时间），避开交互时段


def weekly_timers(*, now: datetime) -> list[Timer]:
    """S5.3 批量提名的周定时器：提名开关开着才排（每次现读设置）；去重键带 ISO 周。"""
    from nutmeg.config.settings import AppSettings

    if not AppSettings().agent_nominate:
        return []
    monday = (now - timedelta(days=now.weekday())).replace(hour=NOMINATE_HOUR, minute=0,
                                                            second=0, microsecond=0)
    year, week, _ = monday.isocalendar()
    return [Timer("nominate_due", "ops", monday, f"timer:nominate_due:{year}-W{week:02d}")]


def all_timers(data_dir, *, now: datetime) -> list[Timer]:
    return zucai_timers(data_dir, now=now) + weekly_timers(now=now)


def payload(timer: Timer) -> dict:
    return {"kind": timer.kind, "at": timer.at.isoformat(timespec="minutes")}


def due(data_dir, timers: list[Timer], *, now: datetime) -> list[Timer]:
    """到点、还没响过的定时器。只读：不建库、不写事件。"""
    ripe = [timer for timer in timers if timer.at <= now]
    fired = events.seen_keys(data_dir, [timer.key for timer in ripe])
    return [timer for timer in ripe if timer.key not in fired]


def fire(data_dir, timers: list[Timer], *, now: datetime) -> int:
    """到点的定时器各写一条事件；返回这一轮新响了几个（同一个定时器只响一次）。"""
    fired = 0
    for timer in timers:
        if timer.at > now:
            continue
        if events.append(data_dir, "agent.timer", timer.thread, payload(timer),
                         source="calendar", dedupe_key=timer.key) is not None:
            fired += 1
    return fired
