"""球队的「下一场」：每天取未来 10 天的 ESPN 赛程（Jun 2026-12-28）。

损耗台账的 `next_days` 从建起就没有过值：API-Football 免费档只给前后一天。这里用现有的 ESPN 日板
客户端每天往后取，落一份当天的快照 `schedule/espn-ahead/<取数日>.json`
（只有还没开踢的场，没有赛果）。

- **只喂 `next_days`，不算出场**：快照不进 `LoadIndex._days`。混进去的话，日子一过这些行就成了出场，
  会改掉休息天数与 14 天场数——F16 的触发、F27 核心警示里的「翻车两步」都读它们。
- **只从取数日往后**：开球日早于快照取数日的场一律不给，不回填。
- **认队只认 ESPN 球队编号**：和中文来源的同一场对上过（快照与赛后核对存下的日板）的编号才收，队名
  认不出的从同一场里编号已确定的对手接上。只有队名对得上的不收——ESPN 的女足、预备队常与一队同名
  （诺维奇、惠灵顿凤凰），接错比缺更坏。对不上的记缺。
- **缺就是缺**：查不到、或中间有哪天没取到，都是 None，不当成「没有比赛」。
"""
from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.files import read_json, write_text_atomic
from nutmeg.decision.identity import norm_team

AHEAD_DIR = Path("schedule") / "espn-ahead"
BOARDS = Path("external") / "espn-match" / "boards"
SIDES = ("home", "away")
MIN_VOTES = 2
CLEAR = 3
"""第一名的票要多过第二名的几倍。澳超男女足同名、同周末、对手也常一样，分不清就记缺。"""


@dataclass
class Ahead:
    """一份快照：`since` 取数日，`days` 取到了的美东日期，`games` 队键 → 未来开球日（北京）。"""

    since: date
    days: set[date]
    games: dict[str, set[date]] = field(default_factory=dict)

    def next_after(self, key: str, on: date, until: date) -> date | None:
        """`on` 之后最近的一场（至少隔 2 天，与台账同一口径）。"""
        if on < self.since:
            return None
        got = min((d for d in self.games.get(key, ()) if on + timedelta(days=2) <= d <= until),
                  default=None)
        if got is None:
            return None
        # 北京 d 日的场在美东 d−1 或 d 日的板上：中间缺一天，就不能说这是「下一场」
        gap = on + timedelta(days=1)
        while gap < got:
            if gap not in self.days:
                return None
            gap += timedelta(days=1)
        return got


def fetch_ahead(data_dir: Path, today: date, days: int, *, client=None,
                now: datetime | None = None) -> dict:
    """取明天起 `days` 天的日板 → 落快照。一天都没取到就不写（留着上一份）。"""
    from nutmeg.data.espn_match import EspnMatches

    client = client or EspnMatches(data_dir)
    rows, got, failed = [], [], []
    for i in range(1, days + 1):
        day = today + timedelta(days=i)
        board = client.ahead(day)
        (failed if board is None else got).append(day.isoformat())
        rows += board or []
    if not got:
        return {"path": None, "rows": 0, "failed": failed,
                "line": f"下一场赛程（ESPN）：{days} 天都没取到，沿用上一份"}
    path = Path(data_dir) / AHEAD_DIR / f"{today.isoformat()}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(
        {"captured_at": (now or datetime.now(BJ)).isoformat(timespec="seconds"),
         "days": got, "failed": failed, "rows": rows}, ensure_ascii=False))
    return {"path": path, "rows": len(rows), "failed": failed,
            "line": f"下一场赛程（ESPN）：{len(got)}/{days} 天、{len(rows)} 场 → {path}"
                    + (f"；没取到 {'、'.join(failed)}" if failed else "")}


def _day(row: dict) -> date | None:
    at = parse_bj(row.get("kickoff"))
    return at.astimezone(BJ).date() if at else None


def _decide(votes: dict[str, Counter]) -> dict[str, str]:
    """{队键: 编号票数} → {编号: 队键}：票数明显最多、至少 2 票的编号；
    两个编号票数相近、或一个编号指到两支队的不收。"""
    best: dict[str, list[str]] = {}
    for key, count in votes.items():
        top = count.most_common(2)
        if top[0][1] >= MIN_VOTES and (
                len(top) == 1 or top[0][1] > CLEAR * top[1][1]):
            best.setdefault(top[0][0], []).append(key)
    return {tid: keys[0] for tid, keys in best.items() if len(keys) == 1}


def load_ahead(data_dir: Path, resolve: Callable[[str], str | None],
               cn: list[tuple[str, str, date]], alias: dict[str, str]) -> Ahead | None:
    """最新一份快照 → `Ahead`；还没有快照 → None。`cn`＝中文来源的（主键, 客键, 日）。"""
    data_dir = Path(data_dir)
    files = sorted((data_dir / AHEAD_DIR).glob("????-??-??.json"))
    doc = read_json(files[-1], None) if files else None
    if not isinstance(doc, dict):
        return None
    rows = [r for r in doc.get("rows") or [] if _day(r)]
    seen = [r for p in sorted((data_dir / BOARDS).glob("*.json"))
            for r in (read_json(p, {}) or {}).get("data") or [] if _day(r)]

    known = {k for h, a, _ in cn for k in (h, a)}

    def key_of(names) -> str | None:
        """队名 → 中文来源里出现过的队键；种子没有的按 `name:<英文名>` 接。带不带 FC 都试：澳超
        男足写「Melbourne City FC」、女足写「Melbourne City」，只认一种写法会只剩女足那个编号。"""
        full = [str(n).strip() for n in names or []]
        for n in [*full, *(n.removesuffix(" FC").removeprefix("FC ") for n in full)]:
            key = resolve(n) or f"name:{norm_team(n)}"
            key = alias.get(key, key)
            if key in known:
                return key
        return None

    opponents: dict[tuple[date, str], set[str]] = {}
    for h, a, d in cn:
        opponents.setdefault((d, h), set()).add(a)
        opponents.setdefault((d, a), set()).add(h)
    # 每行只留（编号, 队名认出的队键）×2 与这一天前后各一天
    games = []
    for row in [*seen, *rows]:
        ids = [str(row.get(f"{s}_id") or "") for s in SIDES]
        if all(ids):
            games.append((ids, [key_of(row.get(s)) for s in SIDES],
                          [_day(row) + timedelta(days=i) for i in (-1, 0, 1)]))
    # 队键 → 编号的票：队名认得出、那天中文来源里它确实有比赛、对手不矛盾。对手也对上记 2 票，
    # 对手认不出记 1 票；对手认得出却不是那一队的不记（女足同名队多半落在这里）。
    votes: dict[str, Counter] = {}
    for ids, ks, near in games:
        for i in (0, 1):
            rivals = set().union(*(opponents.get((d, ks[i]), set()) for d in near))
            if ks[i] and rivals and (ks[1 - i] is None or ks[1 - i] in rivals):
                votes.setdefault(ks[i], Counter())[ids[i]] += 2 if ks[1 - i] else 1
    final = _decide(votes)
    for _ in range(2):          # 队名认不出的，由编号已确定的对手投票；第二遍用第一遍接上的当对手
        more = {k: Counter(c) for k, c in votes.items()}
        for ids, ks, near in games:
            for i in (0, 1):
                mine = final.get(ids[i])
                rivals = set().union(*(opponents.get((d, mine), set()) for d in near))
                if mine and ks[1 - i] is None and len(rivals) == 1:
                    more.setdefault(next(iter(rivals)), Counter())[ids[1 - i]] += 2
        final = _decide(more)
    out = Ahead(since=date.fromisoformat(files[-1].stem),
                days={date.fromisoformat(d) for d in doc.get("days") or []})
    for row in rows:
        for side in SIDES:
            key = final.get(str(row.get(f"{side}_id") or ""))
            if key:
                out.games.setdefault(key, set()).add(_day(row))
    return out
