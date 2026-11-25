"""系统一用的市场价查找（训练样本与每日打分共用一处，两边的市场行才是同一种东西）。

总进球价来自体彩板面快照 `jczq/daily/<日>/sporttery_markets.json`：只有竞彩在售的场有；报价时刻
必须能证明早于开球。足彩独有的场没有这个价，市场行里就不带大 2.5 球概率。
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import aware


def before(captured: str | None, kickoff: str | None) -> bool:
    """采集时刻严格早于开球；任何一头读不出来都算「不能证明」。没写时区的按北京时间。"""
    try:
        return aware(captured) < aware(kickoff)
    except ValueError:
        return False


TTG_LOOKBACK = 3


def _board_ttg(path: Path, day: str, code: str, kickoff: str | None, *, same_day: bool):
    """一份板面快照里这一场的总进球分布；找不到返回 None，找到但不合格返回 False。"""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for group in doc.get("matchInfoList") or []:
        for match in group.get("subMatchList") or []:
            if match.get("matchNumStr") != code:
                continue
            business = match.get("businessDate")
            if business != day and not (same_day and business is None):
                continue                      # 同一个编号、别的比赛日（上周的周六001）
            ttg = match.get("ttg") or {}
            try:
                inv = [1 / float(ttg[f"s{i}"]) for i in range(8)]
            except (KeyError, TypeError, ValueError, ZeroDivisionError):
                return False
            if not before(f"{ttg.get('updateDate')}T{ttg.get('updateTime')}", kickoff):
                return False
            return {f"total_{i}": v / sum(inv) for i, v in enumerate(inv)}
    return None


def lottery_ttg(data_dir: Path, day: str | None, code: str | None,
                kickoff: str | None) -> dict | None:
    """体彩板面上这一场的总进球去水分布（total_0..total_7）。先看比赛日当天的快照，没有就往前
    找至多 3 天（当天快照常在开球后被刷新、这一场已下架；前一天的快照里还挂着）。往前找时比赛日
    必须对得上。八档赔率不全、或报价时刻不能证明早于开球，都算没有。"""
    if not (day and code):
        return None
    for back in range(TTG_LOOKBACK + 1):
        folder = (date.fromisoformat(day) - timedelta(days=back)).isoformat()
        path = Path(data_dir) / "jczq" / "daily" / folder / "sporttery_markets.json"
        got = _board_ttg(path, day, code, kickoff, same_day=back == 0)
        if got is not None:
            return got or None
    return None

_RESEARCH = re.compile(r"research-(?P<code>.+)\.json$")


def _kickoff(path: Path, day: str, code: str) -> str | None:
    """板面自己记的开球时刻（`matchDate` + `matchTime`，北京时间）。"""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for group in doc.get("matchInfoList") or []:
        for match in group.get("subMatchList") or []:
            if match.get("matchNumStr") == code and match.get("businessDate") in (day, None):
                if match.get("matchDate") and match.get("matchTime"):
                    return f"{match['matchDate']}T{match['matchTime']}"
    return None


def card_over25(research_path: Path) -> float | None:
    """一份竞彩研究对应的大 2.5 球去水概率——与训练样本同一条取法；足彩独有场、板面上找不到、
    八档不全或报价不早于开球，都是 None。"""
    path = Path(research_path)
    hit = _RESEARCH.search(path.name)
    daily = path.parent.parent
    if not hit or daily.name != "daily" or daily.parent.name != "jczq":
        return None
    day, code, data_dir = path.parent.name, hit.group("code"), daily.parent.parent
    kickoff = _kickoff(path.parent / "sporttery_markets.json", day, code)
    ttg = lottery_ttg(data_dir, day, code, kickoff)
    return sum(v for k, v in ttg.items() if int(k[-1]) >= 3) if ttg else None
