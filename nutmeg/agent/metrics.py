"""门 B 周度量（类 Super-agent 总规划「阶段门 B」，2026-11-17）。

按周（周一到周日，北京时间）从事件账与作业表算：路由心跳缺口、时限失守、重复副作用、
日均推送、看门狗提醒数、路由作业结局。只读：没有账 → []，不建库、不建表。
「可避免」「误报」机器判不了——时限失守与重复副作用列出明细，由人看。
"""
from __future__ import annotations

from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta

from nutmeg.agent import events, jobs

SLA_KINDS = frozenset({"research_late", "factcheck_late", "packet_late"})
NOT_ALERTS = frozenset({"digest"})                 # 周清单是例行推送，不算提醒
MAX_GAPS, MAX_PUSHES = 1, 5.0


def _unit(key: str) -> str:
    """「同一件事」＝作业键去掉事件序号。作业键本身唯一，同键跑不了两次；键里带事件号的
    （晚到研究的单独核验 `factcheck:<线程>:<文件>#<序号>`）才可能对同一份文件跑两次。

    不按（规则, 线程）数：一期里每小时一次的刷新、定时核验加晚到研究的核验都是设计内的多次，
    那样数装载后每周都亮红（2026-11-17 沙盒演练发现）。"""
    return key.split("#", 1)[0]


def _between(data_dir, topic: str, start: str, end: str) -> list[events.Event]:
    with closing(events.connect(data_dir)) as conn:
        return events._events(conn.execute(
            f"SELECT {events._COLUMNS} FROM events WHERE topic = ? AND occurred_at >= ? "
            "AND occurred_at < ? ORDER BY sequence", (topic, start, end)))


def _week(data_dir, monday: datetime) -> dict:
    start, end = monday.isoformat(timespec="seconds"), (monday + timedelta(days=7)).isoformat(
        timespec="seconds")
    alerts = [e.payload for e in _between(data_dir, "watchdog.alert", start, end)]
    gaps = sum(1 for a in alerts if a.get("kind") == "router_down")
    misses = sorted(str(a.get("key")) for a in alerts if a.get("kind") in SLA_KINDS)
    pushes = round(len(_between(data_dir, "notify.sent", start, end)) / 7, 1)
    rows = jobs._select(data_dir, "WHERE started_at >= ? AND started_at < ?", (start, end))
    done = Counter(_unit(j.key) for j in rows if j.status == "ok")
    repeats = [{"unit": unit, "n": n} for unit, n in sorted(done.items()) if n > 1]
    return {
        "week": monday.date().isoformat(), "heartbeat_gaps": gaps, "sla_misses": misses,
        "pushes_per_day": pushes,
        "alerts": sum(1 for a in alerts if a.get("kind") not in NOT_ALERTS),
        "jobs": dict(Counter(j.status for j in rows)), "repeats": repeats,
        "gate": [{"name": f"心跳缺口 ≤{MAX_GAPS}", "ok": gaps <= MAX_GAPS},
                 {"name": "时限失守 0（要人看是否可避免）", "ok": not misses},
                 {"name": "重复副作用 0（要人看）", "ok": not repeats},
                 {"name": f"日均推送 ≤{MAX_PUSHES:g}", "ok": pushes <= MAX_PUSHES}],
    }


def weekly(data_dir, *, now: datetime, weeks: int = 2) -> list[dict]:
    """最近 `weeks` 周，新的在前（含本周，本周未满七天时日均推送仍除以 7）。"""
    if not events.db_path(data_dir).exists():
        return []
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0,
                                                           microsecond=0)
    return [_week(data_dir, monday - timedelta(weeks=i)) for i in range(weeks)]


def render(rows: list[dict]) -> str:
    if not rows:
        return "还没有事件账"
    out = []
    for r in rows:
        states = "、".join(f"{k} {v}" for k, v in sorted(r["jobs"].items())) or "无"
        out.append(f"{r['week']} 起一周｜提醒 {r['alerts']} 条｜路由作业：{states}")
        out += [f"  {'✓' if g['ok'] else '✗'} {g['name']}" for g in r["gate"]]
        out += [f"    时限：{key}" for key in r["sla_misses"]]
        out += [f"    重复：{x['unit']} ×{x['n']}" for x in r["repeats"]]
        out.append(f"    心跳缺口 {r['heartbeat_gaps']} 次 · 日均推送 {r['pushes_per_day']} 条")
    out.append("门 B 另两条机器读不出：看门狗误报 ≤1 次/周（对着提醒逐条看）、"
               "登录失效降级演练过一次")
    return "\n".join(out)
