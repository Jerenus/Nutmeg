"""ESPN 公开赛事接口的赛后事实（2026-12-24 Jun 同意）：给赛后记录补 football-data 不覆盖的场。

匿名、免费、不带凭据与个人信息；`scoreboard` 只认单日（日期区间返回 400）。两步：按美东日期列当天
的场 → 认出是哪一场 → 取这一场的 `summary`。只把用得到的字段裁出来存在
`external/espn-match/`：同一场只下载一次（统计没出齐的，开球四天内隔几小时再取）。

网络失败、改版、限流一律返回 None 并计数，从不抛：单次超时短、只重试一次，连续失败
`BREAK_AFTER` 次或用满 `budget_seconds` 后这一轮不再联网。

90 分钟口径：比分只取前两节之和；踢了加时的场，射门、射正、角球含加时，不用；牌与进球按事件的
节次只数前两节。没有 xG、没有伤退字段，这里不推断。
"""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from nutmeg.data.lineup_sources import PUBLIC_BASE

CACHE = Path("external") / "espn-match"
TIMEOUT = 8.0
TRIES = 2
BREAK_AFTER = 3
BUDGET_SECONDS = 180.0
STALE_HOURS = 5
"""没踢完的日板、没出齐统计的场，隔这么久才再取（每日结算 09:45 与 15:45 各一次）。"""
SETTLED_DAYS = 4
"""开球过了这么多天还没有统计的，当它就是没有，不再取。"""
TEAMS_DAYS = 30
"""联赛球队表（认球队编号用）隔这么多天重取一次。"""
WORKERS = 4
"""预取详情的并发数。"""
SIDES = ("home", "away")

_STATS = {"shots": "totalShots", "sot": "shotsOnTarget", "corners": "wonCorners",
          "yellow": "yellowCards", "red": "redCards"}
_KIND_BY_TYPE = {"Penalty - Scored": "点球", "Own Goal": "乌龙", "Goal - Header": "头球",
                 "Goal - Volley": "凌空", "Goal - Free-kick": "直接任意球"}
_KIND_BY_TEXT = (("converts the penalty", "点球"), (" header ", "头球"),
                 ("from a free kick", "直接任意球"), ("following a corner", "角球后"),
                 ("following a set piece", "定位球后"), ("following a fast break", "快速反击"))


def _utc(text) -> datetime:
    return datetime.fromisoformat(str(text).replace("Z", "+00:00")).astimezone(timezone.utc)


def _int(value) -> int | None:
    try:
        return int(float(str(value)))
    except ValueError:
        return None


def _names(team: dict) -> list[str]:
    return list(dict.fromkeys(str(team[k]) for k in
                              ("displayName", "shortDisplayName", "name", "location")
                              if team.get(k)))


def parse_board(doc: dict) -> list[dict]:
    """日板 → [{event_id, kickoff(UTC), completed, home[队名…], away[队名…],
    home_id, away_id}]。"""
    out = []
    for ev in doc["events"]:
        comp = (ev.get("competitions") or [{}])[0]
        sides = {c.get("homeAway"): _names(c.get("team") or {})
                 for c in comp.get("competitors") or []}
        ids = {c.get("homeAway"): str((c.get("team") or {}).get("id") or "")
               for c in comp.get("competitors") or []}
        if not sides.get("home") or not sides.get("away"):
            continue
        out.append({"event_id": str(ev["id"]), "kickoff": _utc(ev["date"]).isoformat(),
                    "completed": bool(((comp.get("status") or {}).get("type") or {})
                                      .get("completed")),
                    "home": sides["home"], "away": sides["away"],
                    "home_id": ids["home"], "away_id": ids["away"]})
    return out


def parse_ahead(doc: dict) -> list[dict]:
    """日板 → 还没开踢的场（同 `parse_board` 的行）；延期、取消、已开踢的不要，赛果也不留。"""
    return parse_board({"events": [
        ev for ev in doc["events"]
        if ((ev.get("status") or {}).get("type") or {}).get("state") == "pre"]})


def parse_teams(doc: dict) -> list[dict]:
    """联赛球队表 → [{id, names}]。"""
    rows = doc["sports"][0]["leagues"][0]["teams"]
    return [{"id": str(r["team"]["id"]), "names": _names(r["team"])} for r in rows]


def goal_kind(event: dict) -> str | None:
    """进球方式：只取 ESPN 写明的（类型或文字），没写明 → None。"""
    kinds = [_KIND_BY_TYPE.get(str((event.get("type") or {}).get("text") or ""))]
    text = str(event.get("text") or "")
    if kinds[0] != "乌龙":
        kinds += [zh for needle, zh in _KIND_BY_TEXT if needle in text]
    found = list(dict.fromkeys(k for k in kinds if k))
    return "·".join(found) or None


def _score90(comp_sides: dict, status: str) -> list[int] | None:
    """90 分钟比分＝前两节之和；没有分节比分时只有正常完场的能用全场比分。"""
    out = []
    for side in SIDES:
        lines = [_int((x or {}).get("displayValue"))
                 for x in comp_sides[side].get("linescores") or []]
        if len(lines) >= 2 and None not in lines[:2]:
            out.append(lines[0] + lines[1])
        elif status == "STATUS_FULL_TIME":
            out.append(_int(comp_sides[side].get("score")))
        else:
            out.append(None)
    return None if None in out else out


def parse_summary(doc: dict) -> dict:
    """赛事详情 → 裁剪后的一场（字段见函数尾）；缺的写 None，结构对不上抛错由取数层计失败。"""
    header = doc["header"]
    comp = header["competitions"][0]
    sides = {c["homeAway"]: c for c in comp["competitors"]}
    team_ids = {side: str((sides[side].get("team") or {}).get("id") or "") for side in SIDES}
    side_of = {tid: side for side, tid in team_ids.items() if tid}
    status = str(((comp.get("status") or {}).get("type") or {}).get("name") or "")
    score = _score90(sides, status)
    halves = [_int(((sides[s].get("linescores") or [{}])[0] or {}).get("displayValue"))
              for s in SIDES]
    events = doc.get("keyEvents") or []
    extra = (status != "STATUS_FULL_TIME"
             or any(int((e.get("period") or {}).get("number") or 0) > 2 for e in events))

    cards: list[dict] = []
    goals: list[dict] = []
    for ev in events:
        kind = str((ev.get("type") or {}).get("text") or "")
        side = side_of.get(str((ev.get("team") or {}).get("id") or ""))
        period = int((ev.get("period") or {}).get("number") or 0)
        if side is None or ev.get("shootout"):
            continue
        minute = str((ev.get("clock") or {}).get("displayValue") or "")
        people = [str((p.get("athlete") or {}).get("displayName") or "")
                  for p in ev.get("participants") or []]
        if kind in ("Yellow Card", "Red Card"):
            cards.append({"side": side, "period": period, "minute": minute,
                          "card": "red" if kind == "Red Card" else "yellow",
                          "second": "econd yellow" in str(ev.get("text") or ""),
                          "player": people[0] if people else ""})
        elif ev.get("scoringPlay") and period in (1, 2):
            goals.append({"side": side, "minute": minute, "kind": goal_kind(ev)})
    # 逐球计数对不上 90 分钟比分（漏报、被取消、乌龙归属不一致）就整场不写进球
    if score is None or [sum(g["side"] == s for g in goals) for s in SIDES] != score:
        goals = None

    raw = {str(t.get("homeAway")): {x.get("name"): x.get("displayValue")
                                    for x in t.get("statistics") or []}
           for t in (doc.get("boxscore") or {}).get("teams") or []}
    stats = {side: {k: _int((raw.get(side) or {}).get(col)) for k, col in _STATS.items()}
             for side in SIDES}
    if not any(stats[s]["shots"] for s in SIDES):      # 两队射门都是 0 / 空＝这场没有统计
        for side in SIDES:
            stats[side].update({"shots": None, "sot": None, "corners": None})
            if not events:
                stats[side].update({"yellow": None, "red": None})
    if extra:
        for side in SIDES:
            mine = [c for c in cards if c["side"] == side and c["period"] in (1, 2)]
            sent = {c["player"] for c in mine if c["card"] == "red" and c["second"]}
            stats[side].update({"shots": None, "sot": None, "corners": None,
                                "yellow": None if not events else
                                sum(c["card"] == "yellow" and c["player"] not in sent
                                    for c in mine),
                                "red": None if not events else
                                sum(c["card"] == "red" for c in mine)})

    xi: dict[str, list | None] = {side: None for side in SIDES}
    for roster in doc.get("rosters") or []:
        side = roster.get("homeAway")
        players = [[str((p.get("athlete") or {}).get("id") or ""),
                    str((p.get("athlete") or {}).get("displayName") or "")]
                   for p in roster.get("roster") or [] if p.get("starter")]
        if side in xi and len(players) == 11 and all(pid for pid, _ in players):
            xi[side] = players

    kickoff = _utc(comp["date"])
    prior: dict[str, dict | None] = {side: None for side in SIDES}
    recent: dict[str, list[str]] = {side: [] for side in SIDES}
    for block in doc.get("lastFiveGames") or []:
        side = side_of.get(str((block.get("team") or {}).get("id") or ""))
        past = [g for g in block.get("events") or []
                if g.get("gameDate") and _utc(g["gameDate"]) < kickoff
                and "friendl" not in str(g.get("leagueName") or g.get("competitionName")).lower()]
        if side is None or not past:
            continue
        recent[side] = sorted(_utc(g["gameDate"]).isoformat() for g in past)
        last = max(past, key=lambda g: _utc(g["gameDate"]))
        prior[side] = {"event_id": str(last["id"]), "kickoff": _utc(last["gameDate"]).isoformat(),
                       "competition": str(last.get("leagueName") or last.get("competitionName")
                                          or ""),
                       "opponent": str((last.get("opponent") or {}).get("displayName") or "")}
    return {
        "event_id": str(header["id"]), "kickoff": kickoff.isoformat(), "status": status,
        "completed": bool(((comp.get("status") or {}).get("type") or {}).get("completed")),
        "league": str((header.get("league") or {}).get("slug") or ""), "extra_time": extra,
        "team_ids": team_ids, "names": {s: _names(sides[s].get("team") or {}) for s in SIDES},
        "score_90": score, "half": None if None in halves else halves,
        "stats": stats, "goals": goals, "cards": cards if events else None, "xi": xi,
        "prior": prior, "recent": recent}


class EspnMatches:
    """带本地缓存与断路的取数口。`online=False` 只读缓存。"""

    def __init__(self, data_dir: Path, *, get: Callable[[str], object] | None = None,
                 online: bool = True, budget_seconds: float = BUDGET_SECONDS,
                 now: Callable[[], datetime] | None = None, pause: float = 0.2):
        self.root = Path(data_dir) / CACHE
        self.online = online
        self.pause = pause
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.stats = {"requests": 0, "failed": 0, "cached": 0, "stopped": ""}
        self._get = get or self._http
        self._row = 0
        self._deadline = time.monotonic() + budget_seconds
        self._tried: set[str] = set()
        self._lock = threading.Lock()       # 只护计数：同一场不会同时取两次（预取先去重）

    @staticmethod
    def _http(url: str):
        from nutmeg.data.http import get_json

        return get_json(url, timeout=TIMEOUT)

    def _load(self, path: Path) -> dict | None:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return doc if isinstance(doc, dict) and {"data", "fetched_at"} <= set(doc) else None

    def _age_ok(self, cached: dict) -> bool:
        try:
            age = self.now() - datetime.fromisoformat(cached["fetched_at"])
        except (KeyError, ValueError):
            return False
        return age < timedelta(hours=STALE_HOURS)

    def _fetch(self, url: str, parse: Callable[[dict], object], path: Path | None):
        """联网取一次并落缓存（`path` 为 None 不落）；失败返回 None。
        同一轮同一网址失败过就不再试。"""
        if not self.online or url in self._tried:
            return None
        if self._row >= BREAK_AFTER or time.monotonic() > self._deadline:
            self.stats["stopped"] = ("连续失败" if self._row >= BREAK_AFTER else "用满时限")
            return None
        self._tried.add(url)
        for attempt in range(TRIES):
            with self._lock:
                self.stats["requests"] += 1
            try:
                data = parse(self._get(url))
            except Exception as exc:  # noqa: BLE001 —— 断网、限流、改版都只算这次没取到
                code = getattr(getattr(exc, "response", None), "status_code", None)
                if attempt + 1 < TRIES and code != 429 and not isinstance(
                        exc, (KeyError, TypeError, IndexError)):
                    time.sleep(self.pause)
                    continue
                with self._lock:
                    self.stats["failed"] += 1
                    self._row += 1
                return None
            break
        self._row = 0
        from nutmeg.decision.files import write_text_atomic

        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(path, json.dumps(
                {"fetched_at": self.now().isoformat(), "data": data}, ensure_ascii=False))
        if self.pause:
            time.sleep(self.pause)
        return data

    def board(self, us_day: date) -> list[dict] | None:
        path = self.root / "boards" / f"{us_day.isoformat()}.json"
        cached = self._load(path)
        if cached is not None:
            settled = datetime.combine(us_day + timedelta(days=2), datetime.min.time(),
                                       timezone.utc)
            if (datetime.fromisoformat(cached["fetched_at"]) >= settled
                    or self._age_ok(cached)):
                self.stats["cached"] += 1
                return cached["data"]
        got = self._fetch(f"{PUBLIC_BASE}/scoreboard?dates={us_day:%Y%m%d}&limit=1000",
                          parse_board, path)
        return got if got is not None else (cached or {}).get("data")

    def ahead(self, us_day: date) -> list[dict] | None:
        """未来某天还没开踢的场；不读也不写 `boards/` 缓存（赛后核对用的那份不混进赛前的板）。"""
        return self._fetch(f"{PUBLIC_BASE}/scoreboard?dates={us_day:%Y%m%d}&limit=1000",
                           parse_ahead, None)

    def summary(self, event_id: str) -> dict | None:
        path = self.root / "events" / f"{event_id}.json"
        cached = self._load(path)
        if cached is not None:
            data = cached["data"]
            full = (data["completed"] and data["xi"]["home"] and data["xi"]["away"]
                    and (data["extra_time"] or data["stats"]["home"]["shots"] is not None))
            old = (datetime.fromisoformat(cached["fetched_at"])
                   - datetime.fromisoformat(data["kickoff"])) > timedelta(days=SETTLED_DAYS)
            if full or old or self._age_ok(cached):
                self.stats["cached"] += 1
                return data
        got = self._fetch(f"{PUBLIC_BASE}/summary?event={event_id}", parse_summary, path)
        return got if got is not None else (cached or {}).get("data")

    def prefetch(self, event_ids: list[str]) -> None:
        """并发把这些场的详情取进缓存（之后 `summary` 读缓存）；失败的照常计数。"""
        todo = [i for i in dict.fromkeys(event_ids)
                if not (self.root / "events" / f"{i}.json").exists()]
        if self.online and todo:
            with ThreadPoolExecutor(WORKERS) as pool:
                list(pool.map(self.summary, todo))

    def league_teams(self, league: str) -> list[dict] | None:
        """某联赛本季的球队表 [{id, names}]；缓存 `TEAMS_DAYS` 天。"""
        path = self.root / "teams" / f"{league}.json"
        cached = self._load(path)
        if cached is not None and (self.now() - datetime.fromisoformat(cached["fetched_at"])
                                   < timedelta(days=TEAMS_DAYS)):
            return cached["data"]
        got = self._fetch(f"{PUBLIC_BASE.removesuffix('all')}{league}/teams", parse_teams, path)
        return got if got is not None else (cached or {}).get("data")
