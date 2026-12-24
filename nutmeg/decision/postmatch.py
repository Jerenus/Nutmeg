"""赛后表现记录、持续观察项与联赛近期读数（Jun 2026-12-15）。

Jun 原话要点：「每支球队和联赛的画像，要在每一场新比赛之前更新；或者在复盘阶段，把两支参赛队伍
这场的状态和表现记录下来，作为近期后续比赛持续观察指标的依据。」赛前那一半是 `profile_notes`
的研究后回写（2026-12-14）；本模块是赛后那一半，四件事，都只写事实、不产生判断：

1. **赛后表现**（`postmatch_<日>`，时效族 `postmatch`）：比赛结算后给两队各写一条——比分与半场、
   结果相对赛前市场（热门打出 / 平 / 冷）、xG、射门 / 射正、角球、黄红牌、赛前休息天数与 14 天
   场数、进球时间与写明的方式、吃牌的球员、轮换（与上一场首发比换了几人）；场上伤退没有来源，
   写 `unknown`（不编）。结构化事实放在笔记的 `facts` 里，字段名见 `FACT_FIELDS`（翻车两步以后
   读疲劳类事实用同一组名字）。
2. **观察项**（`obs_<类型>_<日>`，时效族 `observation`）：类型只有 `WATCH_TYPES` 这张小表，开项
   条件、观察窗口、成立判据都写死在代码里；还开着的观察项随画像进研究提示与前提卡，研究可以在
   `premise_corrections` 里以 field=<观察项 key> 写「成立：」/「不成立：」，记进该项的
   `feedback`。窗口走完（或到期）自动结案：成立 / 不成立 / 数据不足，结案留在 store 作历史。
3. **联赛近期读数**（`league_recent_<日>`，时效族 `league_recent`）：近 14 天主胜 / 平 / 客胜率、
   场均进球与本季此前基线的差，带 n。
4. **计数**：结案的观察项按「类型 × 结论」记进期计数账（`watch.<类型>.<结论>`：那一场热门
   打出 / 结案数），从 2026-12-15 起算，不动已有计数项。

数据源（优先本地）：竞彩赛果 `jczq/jc-results.json`（经 `match_results`）、足彩官方彩果
`zucai/official-results.json`、各期 / 各日 legs-base 的去水价、损耗台账（休息天数）、football-data
当季 CSV（xG、射门、角球、牌）。football-data 当季文件拉到 `external/football-data-live/`，
**不动** 预筛冻结用的 `external/football-data/`。拉不到、联赛不在覆盖表里（杯赛、欧战、日职……）
的场由第二来源 ESPN 补（2026-12-24，`data/espn_match.py`）：football-data 有的一律以它为准，缺的
才用 ESPN，两边不同的记进 `source_diff`；两队、开球时刻、90 分钟比分有一样对不上就整场不用。
ESPN 补的字段名记在 `espn_fields`：**观察项开项 / 结案看不见这些字段**（`_history` 遮掉），
`watch.*` 计数与系统一读的「开着的观察项」口径和补数之前一样。都没有的写 `unknown`。

默认值（观察窗口、门槛、近期天数）是 2026-12-15 机器定的，没有回测，等 Jun 定。
"""
from __future__ import annotations

import csv
import io
import json
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from nutmeg.decision.store import writes

UNKNOWN = "unknown"

FD_FROZEN = Path("external") / "football-data"
FD_LIVE = Path("external") / "football-data-live"
FD_URL = "https://football-data.co.uk/mmz4281/{season}/{div}.csv"
FD_MAX_AGE_HOURS = 6
"""当季文件超过这么久才重拉（football-data 一般每周两次更新；6 小时足够避开重复下载）。"""

LEAGUE_DIVS: dict[str, str] = {
    "E0": "eng-premier", "E1": "eng-championship", "D1": "ger-bundesliga",
    "D2": "ger-bundesliga2", "I1": "ita-seriea", "SP1": "esp-laliga", "F1": "fra-ligue1",
    "F2": "fra-ligue2", "N1": "ned-eredivisie", "P1": "por-primeira",
}
"""football-data 主表里 store 有联赛实体的十个级别 → league_id。其余主表联赛（苏超、比甲、
土超、希超、英甲乙、意乙、西乙……）store 没有联赛实体；日职、瑞超、美职等在 football-data 的
「new」表里没有 xG / 射门，暂不接。"""

FD_ALIASES: dict[str, str] = {
    "Man United": "eng-manchester-united", "Tottenham": "eng-tottenham-hotspur",
    "Sheffield United": "eng-sheffield-united",
    "Ein Frankfurt": "ger-eintracht-frankfurt", "Hamburg": "ger-hamburg-sv",
    "M'gladbach": "ger-borussia-monchengladbach",
    "Ath Bilbao": "esp-athletic-club", "Ath Madrid": "esp-atletico-madrid",
    "Betis": "esp-real-betis", "Espanol": "esp-espanyol", "La Coruna": "esp-deportivo-la-coruna",
    "Santander": "esp-racing-santander", "Sociedad": "esp-real-sociedad",
    "Vallecano": "esp-rayo-vallecano",
    "Paris SG": "fra-paris-saint-germain", "St Etienne": "fra-saint-etienne",
    "For Sittard": "ned-fortuna-sittard", "Nijmegen": "ned-nec", "Zwolle": "ned-pec-zwolle",
    "Porto": "por-porto", "Sp Braga": "por-braga", "Sp Lisbon": "por-sporting",
}
"""football-data 的缩写队名 → store team_id（别名表对不上的；2026-12-15 按 2627 赛季十个级别
核对过，只收 store 里有的队）。新赛季升级队对不上时补这里。"""

FACT_FIELDS = (
    "date", "competition", "venue", "opponent", "opponent_id", "ref",
    "result", "goals_for", "goals_against", "ht_for", "ht_against",
    "p_win", "p_draw", "p_loss", "favourite", "market_verdict",
    "xg_for", "xg_against", "shots_for", "shots_against", "sot_for", "sot_against",
    "corners_for", "corners_against", "yellow", "red",
    "rest_days", "matches_14d",
    "goal_methods", "in_match_injuries", "new_suspensions", "rotation", "booked", "xi",
)
"""赛后事实的字段名（球队视角：for＝本队，against＝对手）。缺的一律是字符串 `unknown`。
- `venue` home|away；`result` W|D|L；`favourite` self|opponent|draw（赛前去水价最高的面）；
- `market_verdict` favourite_won（热门打出）| draw（平，且平不是热门）| upset（冷）；
- 疲劳类：`rest_days`（赛前休息天数）、`matches_14d`（赛前 14 天场数），取自损耗台账；
- `goal_methods`（进球时间与 ESPN 写明的方式，没写明的只写时间并注「方式缺」；乌龙记在得分方）、
  `rotation`（与该队上一场首发比换了几人，写明上一场）、`booked`（吃牌球员名，含加时）、
  `xi`（首发 11 人）只有 ESPN 有；
- `in_match_injuries` 两边都没有字段，恒为 unknown（不拿早换人推伤退）；
- `new_suspensions` 只从红牌推「下一场停赛待核」；黄牌累计不推（各赛事规则与逐场累计没有来源）。
对上 ESPN 的场另有 `espn_event`（赛事号）、`espn_fields`（值来自 ESPN 的字段名）、`source_diff`
（{字段: [采用值, ESPN 值]}）；没对上的场没有这三个键。板面外的场（`postmatch_rest.py`，
2026-12-24）另带 `offboard: True`：观察项、计数与系统一往后攒的信号都看不见它。"""

ESPN_FILL = ("goals_for", "goals_against", "ht_for", "ht_against", "shots_for", "shots_against",
             "sot_for", "sot_against", "corners_for", "corners_against", "yellow", "red")
"""football-data / 竞彩赛果缺了才用 ESPN 的字段；两边都有就比对。"""
ESPN_META = ("espn_event", "espn_fields", "source_diff")
KICKOFF_TOLERANCE = timedelta(hours=3)
"""认场时开球时刻最多差这么久（改时间的场）；更远的当另一场。"""


# ── football-data ────────────────────────────────────────────────────────────

def season_of(day: date) -> str:
    """2026-12-13 → "2627"（七月起算新赛季）。"""
    start = day.year if day.month >= 7 else day.year - 1
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def refresh_live(data_dir: Path, season: str, *, divs=tuple(LEAGUE_DIVS),
                 max_age_hours: float = FD_MAX_AGE_HOURS, now: float | None = None,
                 fetch: Callable[[str], str] | None = None, pause: float = 0.5) -> dict:
    """把当季 CSV 拉到 `external/football-data-live/<季>/`；新于 `max_age_hours` 的跳过。
    免费公开文件；顺序下载、每个间隔半秒；单个失败只记下。"""
    if fetch is None:
        from nutmeg.data.http import get_text

        def fetch(url: str) -> str:
            return get_text(url, encodings=("utf-8-sig", "latin-1"), errors="replace",
                            timeout=40.0)
    root = Path(data_dir) / FD_LIVE / season
    stamp = time.time() if now is None else now
    out = {"fetched": [], "fresh": [], "failed": []}
    for div in divs:
        path = root / f"{div}.csv"
        if path.exists() and stamp - path.stat().st_mtime < max_age_hours * 3600:
            out["fresh"].append(div)
            continue
        try:
            text = fetch(FD_URL.format(season=season, div=div))
        except Exception as exc:  # noqa: BLE001 单个文件失败只记下，接着拉
            out["failed"].append(f"{div}:{type(exc).__name__}")
            continue
        if "HomeTeam" not in text[:400]:
            out["failed"].append(f"{div}:不是 CSV")
            continue
        from nutmeg.decision.files import write_text_atomic

        write_text_atomic(path, text)
        out["fetched"].append(div)
        if pause:
            time.sleep(pause)
    return out


def _fd_day(text: str) -> date | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class FdRow:
    div: str
    day: date
    home_id: str | None
    away_id: str | None
    row: dict
    source: str          # "football-data-live/2627/D1.csv" 一类


def _fd_team(name: str, table: dict) -> str | None:
    from nutmeg.decision.entities import resolve_team

    return FD_ALIASES.get(name) or resolve_team(name, table)


def load_fd(data_dir: Path, season: str, table: dict | None = None, *,
            divs=tuple(LEAGUE_DIVS)) -> list[FdRow]:
    """当季各级别的行（缺省十个级别；live 优先，没有才用冻结副本）。"""
    from nutmeg.decision.entities import load_team_alias_table

    table = load_team_alias_table() if table is None else table
    rows: list[FdRow] = []
    for div in divs:
        for sub in (FD_LIVE, FD_FROZEN):
            path = Path(data_dir) / sub / season / f"{div}.csv"
            if path.exists():
                break
        else:
            continue
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for raw in csv.DictReader(io.StringIO(text)):
            day = _fd_day(str(raw.get("Date") or ""))
            if day is None or not raw.get("HomeTeam"):
                continue
            rows.append(FdRow(div, day, _fd_team(raw["HomeTeam"], table),
                              _fd_team(str(raw.get("AwayTeam") or ""), table), raw,
                              f"{sub.name}/{season}/{div}.csv"))
    return rows


def find_fd_row(rows: list[FdRow], day: date, home_id: str | None,
                away_id: str | None) -> FdRow | None:
    """按日期 ±1 天（北京开球日与当地日期差一天）与队对上；两队都认得时两队都要对。"""
    best: tuple[int, FdRow] | None = None
    for row in rows:
        gap = abs((row.day - day).days)
        if gap > 1:
            continue
        hit_home = bool(home_id) and row.home_id == home_id
        hit_away = bool(away_id) and row.away_id == away_id
        if not (hit_home or hit_away):
            continue
        if home_id and away_id and row.home_id and row.away_id and not (hit_home and hit_away):
            continue
        if best is None or gap < best[0]:
            best = (gap, row)
    return best[1] if best else None


def _num(row: dict | None, key: str):
    if not row:
        return UNKNOWN
    text = str(row.get(key) or "").strip()
    if not text:
        return UNKNOWN
    try:
        value = float(text)
    except ValueError:
        return UNKNOWN
    return int(value) if value.is_integer() and "." not in text else round(value, 2)


# ── 场次 ──────────────────────────────────────────────────────────────────────

@dataclass
class Fixture:
    ref: str                     # "26184#7" / "2026-12-13/周日008"
    run: str                     # 计数账的期：足彩期号 / "jczq-<板面日>"
    day: date                    # 北京开球日
    competition: str
    home: str
    away: str
    home_id: str | None
    away_id: str | None
    outcome: str | None          # 3 / 1 / 0；空＝没开奖或取消
    score: tuple[int, int] | None = None
    half: tuple[int, int] | None = None
    fair: dict | None = None
    load: dict = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)
    kickoff: str = ""            # 北京开球时刻（有的话），ESPN 认场用


def _read(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _kick_day(text: str, fallback: str) -> date:
    for candidate in (str(text or "")[:10], fallback[:10]):
        try:
            return date.fromisoformat(candidate)
        except ValueError:
            continue
    raise ValueError(f"没有开球日：{text!r} / {fallback!r}")


def _load_key(load_row: dict, side: str) -> str:
    """损耗表里解析到的 team_id；`name:<中文名>` 是它没解析出来时的占位，不算数。"""
    key = str(load_row.get(f"{side}_key") or "")
    return "" if key.startswith("name:") else key


def _ids(home: str, away: str, load_row: dict | None, table: dict) -> tuple:
    from nutmeg.decision.entities import resolve_team

    load_row = load_row or {}
    return (_load_key(load_row, "home") or resolve_team(home, table),
            _load_key(load_row, "away") or resolve_team(away, table))


def _loads(load_row: dict | None) -> dict:
    """两队赛前负荷；损耗表没解析出这队（`name:` 占位）时，它按名字拼出的赛程不可信，
    记空＝unknown。"""
    load_row = load_row or {}
    return {side: {} if str(load_row.get(f"{side}_key") or "").startswith("name:")
            else (load_row.get(f"{side}_load") or {}) for side in ("home", "away")}


def day_fixtures(data_dir: Path, day: str, table: dict | None = None) -> list[Fixture]:
    """竞彩板面日：legs-base 的场 × 封存的 90' 赛果（`match_results.board_outcomes`）。"""
    from nutmeg.decision.entities import load_team_alias_table
    from nutmeg.decision.match_results import board_outcomes

    table = load_team_alias_table() if table is None else table
    day_dir = Path(data_dir) / "jczq" / "daily" / day
    legs = (_read(day_dir / "jczq-legs-base.json", {}) or {}).get("legs") or {}
    results = board_outcomes(data_dir, day)
    loads = (_read(day_dir / "team-load.json", {}) or {}).get("rows") or {}
    out = []
    for code, leg in sorted(legs.items()):
        result = results.get(code)
        if not result:
            continue
        home, away = str(leg.get("home_team") or ""), str(leg.get("away_team") or "")
        home_id, away_id = _ids(home, away, loads.get(code), table)
        half = ((result["ht_h"], result["ht_a"]) if "ht_h" in result else None)
        out.append(Fixture(
            ref=f"{day}/{code}", run=f"jczq-{day}",
            day=_kick_day(str(leg.get("kickoff_bj") or ""), day),
            competition=str(leg.get("competition") or ""), home=home, away=away,
            home_id=home_id, away_id=away_id, outcome=result["outcome_90"],
            score=(result["goals_h"], result["goals_a"]), half=half,
            fair=leg.get("fair") or None, load=_loads(loads.get(code)),
            kickoff=str(leg.get("kickoff_bj") or ""),
            evidence=[f"竞彩赛果 jc-results {day} {code}", f"去水价 jczq-legs-base {day}"]))
    return out


def _jczq_scores(data_dir: Path, day: date, table: dict) -> list[tuple]:
    """足彩场找竞彩比分用：开球日与前一天两个板面日的 (主 id, 客 id, 板面日, 编号, 赛果行)。"""
    from nutmeg.decision.entities import resolve_team
    from nutmeg.decision.match_results import board_outcomes

    out = []
    for board_day in (day, day - timedelta(days=1)):
        text = board_day.isoformat()
        legs = (_read(Path(data_dir) / "jczq" / "daily" / text / "jczq-legs-base.json", {})
                or {}).get("legs") or {}
        results = board_outcomes(data_dir, text)
        for code, leg in legs.items():
            if code in results:
                out.append((resolve_team(str(leg.get("home_team") or ""), table),
                            resolve_team(str(leg.get("away_team") or ""), table),
                            text, code, results[code]))
    return out


def issue_fixtures(data_dir: Path, issue: str, table: dict | None = None) -> list[Fixture]:
    """足彩期：issue.json 的 14 场 × 官方彩果；比分取竞彩同场（有的话）。"""
    from nutmeg.decision.entities import load_team_alias_table

    table = load_team_alias_table() if table is None else table
    zdir = Path(data_dir) / "zucai"
    doc = _read(zdir / f"{issue}-issue.json", {}) or {}
    draw = str((_read(zdir / "official-results.json", {}) or {}).get(str(issue)) or "").split()
    legs = (_read(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    loads = (_read(zdir / f"{issue}-team-load.json", {}) or {}).get("rows") or {}
    scores: dict[date, list] = {}
    out = []
    for match in doc.get("matches") or []:
        no = int(match.get("match_no") or 0)
        if not no:
            continue
        outcome = draw[no - 1] if len(draw) >= no else ""
        if outcome not in ("3", "1", "0"):
            continue                       # 没开奖或取消（*）：不写
        home = str(match.get("home_team") or match.get("home") or "")
        away = str(match.get("away_team") or match.get("away") or "")
        home_id, away_id = _ids(home, away, loads.get(str(no)), table)
        day = _kick_day(str(match.get("kickoff_bj") or ""), str(match.get("match_date") or ""))
        fixture = Fixture(
            ref=f"{issue}#{no}", run=str(issue), day=day,
            competition=str(match.get("competition") or ""), home=home, away=away,
            home_id=home_id, away_id=away_id, outcome=outcome,
            fair=(legs.get(str(no)) or {}).get("fair") or None, load=_loads(loads.get(str(no))),
            kickoff=str(match.get("kickoff_bj") or ""),
            evidence=[f"官方彩果 {issue} 第{no}场", f"去水价 {issue}-legs-base"])
        if day not in scores:
            scores[day] = _jczq_scores(Path(data_dir), day, table)
        for h_id, a_id, board_day, code, result in scores[day]:
            if h_id and a_id and (h_id, a_id) == (home_id, away_id):
                if result["outcome_90"] == outcome:      # 与官方彩果矛盾就不用这份比分
                    fixture.score = (result["goals_h"], result["goals_a"])
                    if "ht_h" in result:
                        fixture.half = (result["ht_h"], result["ht_a"])
                    fixture.evidence.append(f"竞彩赛果 jc-results {board_day} {code}")
                break
        out.append(fixture)
    return out


# ── ESPN 第二来源 ─────────────────────────────────────────────────────────────

def _team_hit(names: list[str], team_id: str | None, english: set[str], table: dict) -> bool:
    """ESPN 队名是不是这支队：别名表解析到同一个 id 最可信；解析到别的 id 就不是；解析不出来的
    才用英文名比对（`jqc_intl.en_hit`）。"""
    from nutmeg.decision.entities import resolve_team
    from nutmeg.decision.jqc_intl import en_hit

    ids = {t for t in (resolve_team(n, table) for n in names) if t}
    if team_id and ids:
        return team_id in ids
    plain = [n.replace("æ", "ae").replace("Æ", "Ae") for n in names]
    return any(en_hit(name, plain) for name in english)


def espn_event(fx: Fixture, espn, table: dict, english: Callable) -> tuple[str | None, str]:
    """一场 → (ESPN 赛事号, "") 或 (None, 为什么没有)：两队都对、开球时刻对、已完场。"""
    from nutmeg.decision.bj_time import BJ, aware

    try:
        kickoff = aware(fx.kickoff) if len(fx.kickoff) > 10 else None
    except ValueError:
        kickoff = None
    boards = [espn.board(d) for d in (fx.day - timedelta(days=1), fx.day)]
    if all(b is None for b in boards):
        return None, "没取到日板"
    found: dict[str, dict] = {}
    names = {side: english(getattr(fx, f"{side}_id"), getattr(fx, side))
             for side in ("home", "away")}
    for ev in (e for board in boards for e in board or []):
        at = datetime.fromisoformat(ev["kickoff"]).astimezone(BJ)
        if (abs(at - kickoff) > KICKOFF_TOLERANCE if kickoff else at.date() != fx.day):
            continue
        if all(_team_hit(ev[s], getattr(fx, f"{s}_id"), names[s], table)
               for s in ("home", "away")):
            found[ev["event_id"]] = ev
    if not found:
        return None, "没对上两队"
    if len(found) > 1 and kickoff:         # 同日男女足双赛：开球时刻一致的那一场
        exact = {i: e for i, e in found.items()
                 if abs(datetime.fromisoformat(e["kickoff"]) - kickoff) <= timedelta(minutes=10)}
        found = exact or found
    if len(found) > 1:
        return None, "同时对上不止一场"
    event = next(iter(found.values()))
    if not event["completed"]:
        return None, "ESPN 未完场"
    return event["event_id"], ""


def espn_match(fx: Fixture, espn, table: dict, english: Callable) -> tuple[dict | None, str]:
    """一场 → (ESPN 赛事详情, "") 或 (None, 为什么不用)：认出场次，再核 90 分钟比分。"""
    from nutmeg.decision.match_results import outcome_90

    event_id, reason = espn_event(fx, espn, table, english)
    if event_id is None:
        return None, reason
    doc = espn.summary(event_id)
    if doc is None:
        return None, "没取到详情"
    if ".w." in f".{doc['league']}.":
        return None, "对上的是女足"
    score = doc["score_90"]
    if not doc["completed"] or score is None:
        return None, "没有 90 分钟比分"
    if (tuple(score) != tuple(fx.score) if fx.score
            else outcome_90(*score) != fx.outcome):
        return None, "90 分钟比分对不上"
    return doc, ""


def _goal_text(doc: dict, side: str) -> str:
    if doc["goals"] is None:
        return UNKNOWN
    parts = []
    for who, label in ((side, "本队"), ("away" if side == "home" else "home", "对手")):
        mine = [f"{g['minute']}{g['kind'] or ''}" for g in doc["goals"] if g["side"] == who]
        if mine:
            parts.append(label + " " + "、".join(mine))
    bare = "（只写时间的＝方式缺）" if any(not g["kind"] for g in doc["goals"]) else ""
    return "；".join(parts) + bare if parts else "无进球"


def _booked_text(doc: dict, side: str) -> str:
    if doc["cards"] is None:
        return UNKNOWN
    mine = [c for c in doc["cards"] if c["side"] == side]
    if any(not c["player"] for c in mine):
        return UNKNOWN
    red = list(dict.fromkeys(c["player"] for c in mine if c["card"] == "red"))
    yellow = list(dict.fromkeys(c["player"] for c in mine
                                if c["card"] == "yellow" and c["player"] not in red))
    parts = [f"{label} {'、'.join(who)}" for label, who in (("黄", yellow), ("红", red)) if who]
    return "；".join(parts) or "无"


def _rotation_text(doc: dict, side: str, espn, rest_days) -> str:
    """与该队上一场首发比换了几人。上一场取 ESPN 近五场里开球前最近的一场；它的名单拿不到，或
    损耗台账记着更近的一场（ESPN 漏了）→ unknown。"""
    from nutmeg.decision.bj_time import BJ

    prior, mine = doc["prior"][side], doc["xi"][side]
    if prior is None or not mine:
        return UNKNOWN
    then = datetime.fromisoformat(prior["kickoff"]).astimezone(BJ).date()
    now = datetime.fromisoformat(doc["kickoff"]).astimezone(BJ).date()
    if _is_num(rest_days) and (now - then).days - rest_days > 1:
        return UNKNOWN
    before = espn.summary(prior["event_id"])
    if before is None:
        return UNKNOWN
    where = next((s for s in ("home", "away")
                  if before["team_ids"][s] == doc["team_ids"][side]), None)
    if where is None or not before["xi"][where]:
        return UNKNOWN
    changed = len({pid for pid, _ in mine} - {pid for pid, _ in before["xi"][where]})
    label = " ".join(x for x in (prior["competition"], prior["opponent"]) if x)
    return f"较上一场（{then.isoformat()[5:]} {label}）首发换 {changed} 人"


def espn_side(doc: dict, side: str, espn, rest_days) -> dict:
    """一侧球队能从 ESPN 拿到的事实（球队视角，字段名同 `FACT_FIELDS`）。"""
    other = "away" if side == "home" else "home"
    idx = 0 if side == "home" else 1
    out: dict = {"goals_for": doc["score_90"][idx], "goals_against": doc["score_90"][1 - idx]}
    if doc["half"]:
        out |= {"ht_for": doc["half"][idx], "ht_against": doc["half"][1 - idx]}
    for name in ("shots", "sot", "corners"):
        out |= {f"{name}_for": doc["stats"][side][name],
                f"{name}_against": doc["stats"][other][name]}
    out |= {"yellow": doc["stats"][side]["yellow"], "red": doc["stats"][side]["red"]}
    out = {k: UNKNOWN if v is None else v for k, v in out.items()}
    xi = doc["xi"][side]
    out |= {"goal_methods": _goal_text(doc, side), "booked": _booked_text(doc, side),
            "rotation": _rotation_text(doc, side, espn, rest_days),
            "xi": [name for _, name in xi] if xi else UNKNOWN, "espn_event": doc["event_id"],
            "sent_off": len({c["player"] for c in doc["cards"] or []
                             if c["side"] == side and c["card"] == "red"})}
    return out


def _apply_espn(facts: dict, extra: dict) -> None:
    """就地并入：已有的值不动，缺的才补并记下来自 ESPN，不同的记差异。"""
    filled, diff = [], {}
    for key in ESPN_FILL:
        value = extra.get(key, UNKNOWN)
        if value == UNKNOWN:
            continue
        if facts[key] == UNKNOWN:
            facts[key] = value
            filled.append(key)
        elif facts[key] != value:
            diff[key] = [facts[key], value]
    for key in ("goal_methods", "booked", "rotation", "xi"):
        facts[key] = extra[key]
    facts |= {"espn_event": extra["espn_event"], "espn_fields": filled, "source_diff": diff}


def _suspension_text(red, sent_off: int = 0) -> str:
    count = max(red if isinstance(red, int) else 0, sent_off)
    return f"红牌 {count} 张，下一场停赛待核" if count else UNKNOWN


# ── 赛后事实与笔记 ───────────────────────────────────────────────────────────

_FACE = {"3": "home", "1": "draw", "0": "away"}


def team_facts(fx: Fixture, side: str, fd: FdRow | None, extra: dict | None = None) -> dict:
    """一场 → 一侧球队的赛后事实（字段见 `FACT_FIELDS`）；`extra`＝`espn_side`。"""
    other = "away" if side == "home" else "home"
    h, a = ("H", "A")
    mine, theirs = (h, a) if side == "home" else (a, h)
    score = fx.score
    if score is None and fd is not None:
        gh, ga = _num(fd.row, "FTHG"), _num(fd.row, "FTAG")
        if isinstance(gh, int) and isinstance(ga, int):
            # football-data 的 90' 比分与官方彩果一致才用
            from nutmeg.decision.match_results import outcome_90

            if outcome_90(gh, ga) == fx.outcome:
                score = (gh, ga)
    half = fx.half
    if half is None and fd is not None and score is not None:
        hh, ha = _num(fd.row, "HTHG"), _num(fd.row, "HTAG")
        if isinstance(hh, int) and isinstance(ha, int):
            half = (hh, ha)
    idx = 0 if side == "home" else 1
    face = _FACE.get(fx.outcome or "")
    result = UNKNOWN if face is None else ("D" if face == "draw" else
                                           ("W" if face == side else "L"))
    facts: dict = {
        "date": fx.day.isoformat(), "competition": fx.competition, "venue": side,
        "opponent": fx.away if side == "home" else fx.home,
        "opponent_id": (fx.away_id if side == "home" else fx.home_id) or UNKNOWN,
        "ref": fx.ref, "result": result,
        "goals_for": score[idx] if score else UNKNOWN,
        "goals_against": score[1 - idx] if score else UNKNOWN,
        "ht_for": half[idx] if half else UNKNOWN,
        "ht_against": half[1 - idx] if half else UNKNOWN,
    }
    fair = fx.fair or {}
    if all(isinstance(fair.get(k), (int, float)) for k in ("home", "draw", "away")):
        fav = max(("home", "draw", "away"), key=lambda k: fair[k])
        facts.update({
            "p_win": round(float(fair[side]), 4), "p_draw": round(float(fair["draw"]), 4),
            "p_loss": round(float(fair[other]), 4),
            "favourite": "draw" if fav == "draw" else ("self" if fav == side else "opponent"),
            "market_verdict": (UNKNOWN if face is None else "favourite_won" if face == fav
                               else "draw" if face == "draw" else "upset"),
        })
    else:
        facts.update({k: UNKNOWN for k in ("p_win", "p_draw", "p_loss", "favourite",
                                            "market_verdict")})
    row = fd.row if fd is not None else None
    for name, col in (("xg", "xG"), ("shots", "S"), ("sot", "ST"), ("corners", "C")):
        facts[f"{name}_for"] = _num(row, f"{mine}{col}")
        facts[f"{name}_against"] = _num(row, f"{theirs}{col}")
    for key in ("xg_for", "xg_against"):
        if _is_num(facts[key]):
            facts[key] = round(float(facts[key]), 2)
    facts["yellow"] = _num(row, f"{mine}Y")
    facts["red"] = _num(row, f"{mine}R")
    load = fx.load.get(side) or {}
    for key in ("rest_days", "matches_14d"):
        value = load.get(key)
        facts[key] = value if isinstance(value, (int, float)) else UNKNOWN
    for key in ("goal_methods", "in_match_injuries", "rotation", "booked", "xi"):
        facts[key] = UNKNOWN
    if extra:
        _apply_espn(facts, extra)
    facts["new_suspensions"] = _suspension_text(facts["red"], (extra or {}).get("sent_off", 0))
    return facts


def _pct(value) -> str:
    return f"{value * 100:.0f}%" if isinstance(value, (int, float)) else UNKNOWN


def _pair(facts: dict, name: str) -> str:
    a, b = facts.get(f"{name}_for", UNKNOWN), facts.get(f"{name}_against", UNKNOWN)
    if a == UNKNOWN and b == UNKNOWN:
        return UNKNOWN
    return f"{a}–{b}"


_VERDICT_ZH = {"favourite_won": "热门打出", "draw": "平（平局不是热门）", "upset": "爆冷",
               UNKNOWN: UNKNOWN}
_FAV_ZH = {"self": "本队", "opponent": "对手", "draw": "平局", UNKNOWN: UNKNOWN}
_RESULT_ZH = {"W": "胜", "D": "平", "L": "负", UNKNOWN: UNKNOWN}


def render_facts(facts: dict) -> str:
    """赛后笔记正文：只写事实，缺的写 unknown。"""
    venue = "主" if facts["venue"] == "home" else "客"
    if facts["goals_for"] != UNKNOWN:
        score = f"{facts['goals_for']}-{facts['goals_against']}"
        half = (f"（半场 {facts['ht_for']}-{facts['ht_against']}）"
                if facts["ht_for"] != UNKNOWN else "（半场 unknown）")
    else:
        score, half = "比分 unknown ", ""
    head = (f"赛后 {facts['date'][5:]} {facts['competition']} {venue}场 "
            f"{score}{_RESULT_ZH[facts['result']]} {facts['opponent']}{half}")
    market = ("赛前市场 unknown（没有板面价）" if facts.get("offboard") else
              f"赛前市场 本队胜 {_pct(facts['p_win'])}／平 {_pct(facts['p_draw'])}／"
              f"负 {_pct(facts['p_loss'])}，热门＝{_FAV_ZH[facts['favourite']]}，"
              f"结果＝{_VERDICT_ZH[facts['market_verdict']]}")
    stats = (f"xG {_pair(facts, 'xg')}｜射门 {_pair(facts, 'shots')}（射正 {_pair(facts, 'sot')}）"
             f"｜角球 {_pair(facts, 'corners')}｜黄/红 {facts['yellow']}/{facts['red']}")
    load = f"赛前休 {facts['rest_days']} 天、14 天内 {facts['matches_14d']} 场"
    booked = facts.get("booked", UNKNOWN)
    tail = (f"进球方式 {facts['goal_methods']}｜场上伤退 {facts['in_match_injuries']}"
            f"｜停赛新增 {facts['new_suspensions']}"
            + (f"｜吃牌 {booked}" if booked != UNKNOWN else "")
            + f"｜轮换 {facts['rotation']}")
    return "｜".join([head, market, stats, load, tail])


def postmatch_note(fx: Fixture, side: str, fd: FdRow | None, extra: dict | None = None, *,
                   offboard: bool = False) -> dict:
    facts = team_facts(fx, side, fd, extra)
    if offboard:
        facts["offboard"] = True
    evidence = list(fx.evidence)
    if fd is not None:
        evidence.append(f"football-data.co.uk {fd.source} {fd.day.isoformat()} "
                        f"{fd.row.get('HomeTeam')}-{fd.row.get('AwayTeam')}")
    if extra:
        evidence.append(f"ESPN 赛事 {extra['espn_event']}")
    return {"key": f"postmatch_{fx.day.isoformat().replace('-', '_')}",
            "note": render_facts(facts), "evidence": "；".join(evidence),
            "at": fx.day.isoformat(), "kind": "timely", "family": "postmatch",
            "source": f"postmatch:{fx.ref}", "facts": facts}


def _espn_only(facts: dict) -> dict:
    """板面外与板面两份事实互相补时只带 ESPN 的栏：别的字段（football-data、休息天数）观察项
    看得见，带过去就改了板面场的口径。"""
    keys = {*(facts.get("espn_fields") or []), *ESPN_META, "goal_methods", "booked", "rotation",
            "xi"}
    return {k: v for k, v in facts.items() if k in keys}


def same_match(notes: list[dict], note: dict) -> dict | None:
    """这场已有的赛后笔记：同 key，或前后一天且同一赛事号 / 同一对手（跨零点改时间）。"""
    exact = next((n for n in notes if isinstance(n, dict) and n.get("key") == note["key"]), None)
    if exact is not None:
        return exact
    day = date.fromisoformat(note["facts"]["date"])
    for old in notes:
        facts = old.get("facts") if isinstance(old, dict) else None
        if (not isinstance(facts, dict) or old.get("family") != "postmatch"
                or not facts.get("date")
                or abs((date.fromisoformat(facts["date"]) - day).days) > 1):
            continue
        event = note["facts"].get("espn_event")
        if (event and facts.get("espn_event") == event
                or facts.get("opponent_id") == note["facts"]["opponent_id"] != UNKNOWN):
            return old
    return None


def merge_postmatch(existing: dict | None, incoming: dict) -> dict | None:
    """同一场两条渠道（足彩期、竞彩日）都会写：先写的为准，后写的只补 unknown 的字段
    （如 football-data 后来才有 xG）。此前用 ESPN 垫的字段，football-data 后来有了就换成它的，
    不同的记进 `source_diff`。没有可补的 → None（不写）。"""
    if existing is None or existing.get("retired"):
        return None if existing is not None else incoming
    if "goals_for" not in (existing.get("facts") or {}):
        return None                        # 研究占了同名 key 的手写笔记，没有结构化事实：不碰
    old = dict(existing.get("facts") or {})
    new = incoming.get("facts") or {}
    if old.get("offboard") and not new.get("offboard"):
        # 板面外先写、板面后到：以板面这份为准，旧的只补 ESPN 才有的栏
        return (merge_postmatch(incoming, {**existing, "facts": _espn_only(old)})
                or incoming)
    if new.get("offboard") and not old.get("offboard"):
        new = _espn_only(new)
    changed = False
    borrowed, new_borrowed = list(old.get("espn_fields") or []), new.get("espn_fields") or []
    diff = dict(old.get("source_diff") or {})
    for key, value in new.items():
        if key in ESPN_META or value == UNKNOWN:
            continue
        if old.get(key, UNKNOWN) == UNKNOWN:
            old[key] = value
            if key in new_borrowed:
                borrowed.append(key)
            changed = True
        elif key in borrowed and key not in new_borrowed:
            if old[key] != value:
                diff[key] = [value, old[key]]
                if key == "red":
                    old["new_suspensions"] = new.get("new_suspensions", UNKNOWN)
            old[key] = value
            borrowed.remove(key)
            changed = True
    if new.get("espn_event"):
        diff = {**(new.get("source_diff") or {}), **diff}
        diff = {k: v for k, v in diff.items() if old.get(k) == v[0]}
        meta = {"espn_event": new["espn_event"], "espn_fields": borrowed, "source_diff": diff}
        changed = changed or any(old.get(k) != v for k, v in meta.items())
        old |= meta
    elif "espn_event" in old:
        old |= {"espn_fields": borrowed, "source_diff": diff}
    if not changed:
        return None
    if old.get("new_suspensions") == UNKNOWN:
        old["new_suspensions"] = _suspension_text(old.get("red"))
    evidence = str(existing.get("evidence") or "")
    extra = [e for e in str(incoming.get("evidence") or "").split("；") if e not in evidence]
    return {**existing, "facts": old, "note": render_facts(old),
            "evidence": "；".join([evidence, *extra]) if extra else evidence}


# ── 观察项 ────────────────────────────────────────────────────────────────────

def _is_num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _xg_share(f: dict) -> float | None:
    a, b = f.get("xg_for"), f.get("xg_against")
    if not (_is_num(a) and _is_num(b)) or a + b <= 0:
        return None
    return a / (a + b)


def _cond_xg_suppressed(f: dict) -> bool | None:
    share = _xg_share(f)
    return None if share is None else share < XG_SUPPRESSED_SHARE


def _cond_xg_overperform(f: dict) -> bool | None:
    goals, xg = f.get("goals_for"), f.get("xg_for")
    if not (_is_num(goals) and _is_num(xg)):
        return None
    return goals - xg >= XG_OVERPERFORM_GAP


def _cond_short_rest_late(f: dict) -> bool | None:
    rest, ga, ht = f.get("rest_days"), f.get("goals_against"), f.get("ht_against")
    if not _is_num(rest) or rest > SHORT_REST_DAYS:
        return None                        # 不是短休的场不评
    if not (_is_num(ga) and _is_num(ht)):
        return None
    second = ga - ht
    return second >= 1 and second > ht


def _cond_fav_failed(f: dict) -> bool | None:
    if f.get("favourite") != "self" or f.get("result") == UNKNOWN:
        return None                        # 本队不是热门的场不评
    return f["result"] != "W"


def _open_fav_failed(f: dict) -> bool | None:
    """开项只看明显热门（赛前胜率 ≥ FAV_FAILED_MIN_P）没赢；窗口内本队是热门的场都评。"""
    cond = _cond_fav_failed(f)
    if cond is None or not _is_num(f.get("p_win")):
        return None
    return cond and f["p_win"] >= FAV_FAILED_MIN_P


def _cond_scoreless(f: dict) -> bool | None:
    goals = f.get("goals_for")
    return None if not _is_num(goals) else goals == 0


def _cond_red(f: dict) -> bool | None:
    red = f.get("red")
    return None if not _is_num(red) else red >= 1


def _never(_f: dict) -> bool | None:
    return None


XG_SUPPRESSED_SHARE = 0.40
XG_OVERPERFORM_GAP = 1.0
SHORT_REST_DAYS = 3
FAV_FAILED_MIN_P = 0.50


@dataclass(frozen=True)
class WatchType:
    name: str
    label: str
    streak: int                  # 连续几场成立才开项
    window_matches: int          # 观察窗口：开项后接下来几场「可评估」的比赛
    window_days: int             # 窗口最长天数（到了就结案）
    open_cond: Callable[[dict], bool | None]
    eval_cond: Callable[[dict], bool | None]
    ask: str                     # 请研究在下一场核实什么


WATCH_TYPES: tuple[WatchType, ...] = (
    WatchType("xg_suppressed", f"xG 被压制（本队 xG 份额 < {XG_SUPPRESSED_SHARE:.0%}）", 2, 2, 21,
              _cond_xg_suppressed, _cond_xg_suppressed, "本场会不会继续被压制（对手强弱、首发）"),
    WatchType("xg_overperform", f"进球高于 xG（进球 − xG ≥ {XG_OVERPERFORM_GAP:g}）", 2, 2, 21,
              _cond_xg_overperform, _cond_xg_overperform, "终结效率能否持续（主力射手是否在）"),
    WatchType("short_rest_late_concede",
              f"短休（≤{SHORT_REST_DAYS} 天）后下半场失球多于上半场", 1, 2, 30,
              _cond_short_rest_late, _cond_short_rest_late, "本场是否又是短休、轮换与体能"),
    WatchType("fav_failed", f"本队为明显热门（胜率 ≥ {FAV_FAILED_MIN_P:.0%}）却没赢", 1, 2, 21,
              _open_fav_failed, _cond_fav_failed, "上一场失手的原因是否还在"),
    WatchType("scoreless", "连续两场 0 进球", 2, 2, 21,
              _cond_scoreless, _cond_scoreless, "进攻端缺阵与首发"),
    WatchType("red_card", "红牌（下一场停赛待核）", 1, 1, 14,
              _cond_red, _never, "被罚下的球员本场是否停赛"),
)
"""观察项类型表（封闭）。窗口按「可评估」的场数算：评估条件给 None 的场（如本队不是热门、
不是短休、没有 xG）不占窗口。`red_card` 本地数据判不了，只能由研究在 `premise_corrections`
里确认；没人确认就到期记「数据不足」。门槛与窗口是 2026-12-15 机器定的默认，没有回测。"""
WATCH_BY_NAME = {w.name: w for w in WATCH_TYPES}
VERDICTS = ("held", "not_held", "insufficient")
VERDICT_ZH = {"held": "成立", "not_held": "不成立", "insufficient": "数据不足"}


def _history(notes: list[dict], *, upto: date | None = None,
             after: date | None = None) -> list[dict]:
    """一支队存着的赛后事实（含被新一场取代的；人工退役的不算），按日期升序。
    ESPN 补的字段在这里遮成 unknown：观察项与 `watch.*` 计数的口径不因补数改变。"""
    out = []
    for note in notes:
        if not isinstance(note, dict) or note.get("retired") or note.get("family") != "postmatch":
            continue
        facts = note.get("facts")
        if not isinstance(facts, dict) or not facts.get("date") or facts.get("offboard"):
            continue                       # 板面外的场不进观察项
        day = date.fromisoformat(facts["date"])
        if (upto is not None and day > upto) or (after is not None and day <= after):
            continue
        borrowed = facts.get("espn_fields") or ()
        out.append({k: UNKNOWN if k in borrowed else v for k, v in facts.items()}
                   if borrowed else facts)
    return sorted(out, key=lambda f: f["date"])


def _watch_key(kind: str, day: date) -> str:
    return f"obs_{kind}_{day.isoformat().replace('-', '_')}"


def _describe(facts: dict) -> str:
    return (f"{facts['date'][5:]} vs {facts['opponent']} "
            f"{facts['goals_for']}-{facts['goals_against']}"
            + (f"，xG {facts['xg_for']}–{facts['xg_against']}"
               if facts.get("xg_for") != UNKNOWN else "")
            + (f"，赛前休 {facts['rest_days']} 天" if facts.get("rest_days") != UNKNOWN else ""))


def _covers(note: dict, upto: date) -> bool:
    """同类型的观察项在 `upto` 这一场还占着窗口吗（占着就不另开）。与跑的先后无关：
    未结案＝开项日起都占；按场数走完窗口结案＝占到结案那一场之前（结案那一场可以另开）；
    研究给了结论＝占到下一场之前；到期结案＝占到窗口末日。"""
    watch = note.get("watch") or {}
    try:
        opened = date.fromisoformat(str(watch.get("opened")))
        ends = date.fromisoformat(str(watch.get("ends")))
    except ValueError:
        return False
    if upto < opened:
        return False
    closed = note.get("closed")
    if not closed:
        return True
    evaluated = closed.get("evaluated") or []
    first = closed.get("first_match") or {}
    if evaluated and len(evaluated) >= int(watch.get("window_matches") or 0):
        return upto < date.fromisoformat(evaluated[-1]["date"])
    if closed.get("via") == "research" and first.get("date"):
        return upto < date.fromisoformat(first["date"])
    return upto <= ends


def open_watches(notes: list[dict], *, team_id: str, upto: date, run: str) -> list[dict]:
    """按截至 `upto` 的最近几场赛后事实开观察项。同类型已有未结案的不再开；同 key 已在不重开。"""
    history = _history(notes, upto=upto)
    if not history or history[-1]["date"] != upto.isoformat():
        return []
    keys = {str(n.get("key") or "") for n in notes if isinstance(n, dict)}
    busy = {(n.get("watch") or {}).get("type") for n in notes
            if isinstance(n, dict) and n.get("family") == "observation"
            and not n.get("retired") and _covers(n, upto)}
    out = []
    for kind in WATCH_TYPES:
        # 「连续 N 场」只数能评估的场（杯赛没有 xG 不打断连续），但最新一场本身必须能评估
        usable = [f for f in history if kind.open_cond(f) is not None]
        recent = usable[-kind.streak:]
        if (len(recent) < kind.streak or recent[-1] is not history[-1]
                or not all(kind.open_cond(f) is True for f in recent)):
            continue
        key = _watch_key(kind.name, upto)
        if key in keys or kind.name in busy:
            continue
        ends = upto + timedelta(days=kind.window_days)
        basis = "；".join(_describe(f) for f in recent)
        text = (f"观察项·{kind.label}｜{upto.isoformat()[5:]} 起，窗口＝接下来 "
                f"{kind.window_matches} 场可评估的比赛、最长到 {ends.isoformat()[5:]}｜本场请核实"
                f"{kind.ask}，结论写 premise_corrections（field={key}，correct 以「成立：」或"
                f"「不成立：」开头并带证据）｜依据 {basis}")
        out.append({
            "key": key, "note": text,
            "evidence": "；".join(f"postmatch_{f['date'].replace('-', '_')}" for f in recent),
            "at": upto.isoformat(), "kind": "timely", "family": "observation",
            "valid_until": ends.isoformat(), "source": f"postmatch:{run}",
            "watch": {"type": kind.name, "team_id": team_id, "opened": upto.isoformat(),
                      "opened_run": run, "basis": basis, "window_matches": kind.window_matches,
                      "window_days": kind.window_days, "ends": ends.isoformat()},
        })
    return out


def _feedback_verdict(note: dict) -> str | None:
    """研究写的确认 / 否定：取最新一条能读出结论的。"""
    for item in reversed(note.get("feedback") or []):
        verdict = item.get("verdict")
        if verdict in ("held", "not_held"):
            return verdict
    return None


def parse_feedback(text: str) -> str | None:
    text = (text or "").strip()
    if text.startswith(("不成立", "否定", "not_held", "not held")):
        return "not_held"
    if text.startswith(("成立", "确认", "held")):
        return "held"
    return None


def evaluate_watch(note: dict, notes: list[dict], *, today: date) -> dict | None:
    """到窗口末尾（够场数或到期）或研究已给结论 → 结案字典；否则 None。"""
    watch = note.get("watch") or {}
    kind = WATCH_BY_NAME.get(str(watch.get("type") or ""))
    if kind is None or note.get("closed") or note.get("retired"):
        return None
    opened = date.fromisoformat(watch["opened"])
    ends = date.fromisoformat(watch["ends"])
    after = [f for f in _history(notes, after=opened) if f["date"] <= ends.isoformat()]
    evaluated = []
    for facts in after:
        cond = kind.eval_cond(facts)
        if cond is not None:
            evaluated.append({"date": facts["date"], "ref": facts.get("ref"),
                              "opponent": facts.get("opponent"), "holds": cond})
        if len(evaluated) >= kind.window_matches:
            break
    agent = _feedback_verdict(note)
    done = len(evaluated) >= kind.window_matches or today > ends or (agent and not evaluated
                                                                      and after)
    if not done:
        return None
    if evaluated:
        trues = sum(e["holds"] for e in evaluated)
        verdict, via = ("held" if trues * 2 > len(evaluated) else "not_held"), "rule"
    elif agent:
        verdict, via = agent, "research"
    else:
        verdict, via = "insufficient", "rule"
    first = after[0] if after else None
    return {
        "verdict": verdict, "via": via, "evaluated": evaluated,
        "agent_verdict": agent,
        "first_match": None if first is None else {
            "date": first["date"], "ref": first.get("ref"), "opponent": first.get("opponent"),
            "favourite": first.get("favourite"), "market_verdict": first.get("market_verdict"),
            "result": first.get("result")},
    }


@writes
def add_watch_feedback(store, *, team_id: str, key: str, text: str, evidence: str, at: str,
                       source: str) -> int:
    """研究对观察项的确认 / 否定 → 该项的 `feedback`（同文同出处跳过）。返回写入条数。"""
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.profile_notes import now_iso

    entity = store.get(Team, team_id)
    if entity is None:
        return 0
    notes = list(entity.profile_notes)
    for index, note in enumerate(notes):
        if not isinstance(note, dict) or str(note.get("key") or "") != key:
            continue
        feedback = list(note.get("feedback") or [])
        if any(f.get("text") == text and f.get("evidence") == evidence for f in feedback):
            return 0
        feedback.append({"at": at, "verdict": parse_feedback(text), "text": text,
                         "evidence": evidence, "source": source, "recorded_at": now_iso()})
        notes[index] = {**note, "feedback": feedback}
        store.upsert(Team.from_dict({**entity.to_dict(), "profile_notes": notes}))
        return 1
    return 0


# ── 联赛近期读数 ──────────────────────────────────────────────────────────────

LEAGUE_RECENT_DAYS = 14


def _rates(rows: list[FdRow]) -> dict | None:
    games = []
    for r in rows:
        gh, ga = _num(r.row, "FTHG"), _num(r.row, "FTAG")
        if isinstance(gh, int) and isinstance(ga, int):
            games.append((gh, ga))
    if not games:
        return None
    n = len(games)
    return {"n": n, "home": round(sum(h > a for h, a in games) / n, 4),
            "draw": round(sum(h == a for h, a in games) / n, 4),
            "away": round(sum(h < a for h, a in games) / n, 4),
            "goals": round(sum(h + a for h, a in games) / n, 3)}


def _pp(value: float) -> str:
    return f"{round(value * 100):+d}pp"


def league_recent_notes(rows: list[FdRow], ref_day: date, *,
                        days: int = LEAGUE_RECENT_DAYS) -> dict[str, dict]:
    """每个覆盖联赛：截至 `ref_day` 最后一个比赛日往前 `days` 天的读数，对本季此前基线。
    key 用最后比赛日，没有新比赛就是同一条（重复跑不写）。"""
    out: dict[str, dict] = {}
    for div, league_id in LEAGUE_DIVS.items():
        mine = [r for r in rows if r.div == div and r.day <= ref_day]
        if not mine:
            continue
        last = max(r.day for r in mine)
        start = last - timedelta(days=days - 1)
        recent = _rates([r for r in mine if r.day >= start])
        base = _rates([r for r in mine if r.day < start])
        if recent is None:
            continue
        line = (f"联赛近 {days} 天（{start.isoformat()[5:]}–{last.isoformat()[5:]}）"
                f"n={recent['n']}：主胜 {_pct(recent['home'])}｜平 {_pct(recent['draw'])}"
                f"｜客胜 {_pct(recent['away'])}｜场均 {recent['goals']:.2f} 球")
        diff = None
        if base is not None:
            diff = {k: round(recent[k] - base[k], 4) for k in ("home", "draw", "away", "goals")}
            line += (f"；本季此前 n={base['n']}：主胜 {_pct(base['home'])}｜平 {_pct(base['draw'])}"
                     f"｜客胜 {_pct(base['away'])}｜场均 {base['goals']:.2f}；差 主"
                     f"{_pp(diff['home'])} 平{_pp(diff['draw'])} 客{_pp(diff['away'])} "
                     f"球{diff['goals']:+.2f}")
        else:
            line += "；本季此前基线 unknown（窗口前没有比赛）"
        line += "（近期 n 小，只作参考）"
        source = next(r.source for r in mine)
        out[league_id] = {
            "key": f"league_recent_{last.isoformat().replace('-', '_')}", "note": line,
            "evidence": f"football-data.co.uk {source}（{div}）", "at": last.isoformat(),
            "kind": "timely", "family": "league_recent", "source": "postmatch",
            "facts": {"div": div, "window_days": days, "from": start.isoformat(),
                      "to": last.isoformat(), "recent": recent, "baseline": base,
                      "diff": diff},
        }
    return out


# ── 一次跑 ────────────────────────────────────────────────────────────────────

@writes
def _write_postmatch(store, team_id: str, note: dict, *, dry_run: bool,
                     fill_only: bool = False) -> int:
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.profile_notes import write_entity_notes

    entity = store.get(Team, team_id)
    if entity is None:
        return 0
    existing = same_match(entity.profile_notes, note)
    if existing is not None and existing["key"] != note["key"] and not (
            existing.get("facts") or {}).get("offboard"):
        existing = None                    # 前后一天的板面笔记照旧各算各的
    if fill_only and (existing is None or (existing.get("facts") or {}).get("offboard")):
        return 0
    merged = merge_postmatch(existing, note)
    if merged is None:
        return 0
    if dry_run:
        return 1
    if existing is not None:
        # 补字段：保持原 at，直接替换这一条
        from nutmeg.decision.profile_notes import now_iso

        notes = [({**merged, "updated_at": now_iso()}
                  if n is existing else n)
                 for n in entity.profile_notes]
        store.upsert(Team.from_dict({**entity.to_dict(), "profile_notes": notes}))
        return 1
    return write_entity_notes(store, Team, team_id, [merged])


@writes
def close_watches(store, team_id: str, *, today: date, run: str, dry_run: bool) -> list[dict]:
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.profile_notes import now_iso

    entity = store.get(Team, team_id)
    if entity is None:
        return []
    notes = list(entity.profile_notes)
    closed = []
    stamp = now_iso()
    for index, note in enumerate(notes):
        if not isinstance(note, dict) or note.get("family") != "observation":
            continue
        result = evaluate_watch(note, notes, today=today)
        if result is None:
            continue
        info = {"at": stamp, "by": "postmatch", "run": run, **result}
        notes[index] = {**note, "closed": info, "updated_at": stamp,
                        "history": [*(note.get("history") or []),
                                    {"op": "close", "at": stamp, "by": "postmatch",
                                     "verdict": result["verdict"]}]}
        closed.append({"team_id": team_id, "key": note["key"], **info})
    if closed and not dry_run:
        store.upsert(Team.from_dict({**entity.to_dict(), "profile_notes": notes}))
    return closed


def watch_tallies(store, run: str) -> list[dict]:
    """在这一期 / 这一天结案的观察项 → 期计数账 `watch.<类型>.<结论>`：
    hits＝开项后第一场热门打出，total＝那一场有赛前市场的结案数。"""
    from nutmeg.decision.issue_tallies import record
    from nutmeg.decision.ontology import Team

    groups: dict[tuple[str, str], list[tuple[str, dict]]] = {}
    for entity in store.load(Team):
        for note in entity.profile_notes:
            if not isinstance(note, dict) or note.get("family") != "observation":
                continue
            closed = note.get("closed") or {}
            if closed.get("run") != run:
                continue
            kind = (note.get("watch") or {}).get("type")
            groups.setdefault((kind, closed.get("verdict")), []).append(
                (entity.name_zh or entity.id, closed))
    out = []
    for (kind, verdict), rows in sorted(groups.items()):
        counter = f"watch.{kind}.{verdict}"
        scored = [(name, c) for name, c in rows
                  if ((c.get("first_match") or {}).get("market_verdict")
                      in ("favourite_won", "draw", "upset"))]
        hits = sum((c["first_match"]["market_verdict"] == "favourite_won") for _, c in scored)
        parts = []
        for name, c in rows:
            first = c.get("first_match") or {}
            tail = (f"下一场 {first.get('date', '')[5:]} vs {first.get('opponent')} "
                    f"{_VERDICT_ZH.get(first.get('market_verdict') or UNKNOWN, UNKNOWN)}"
                    if first else "窗口内没有比赛")
            parts.append(f"{name}：{tail}")
        out.append(record(run, counter, hits=hits if scored else None,
                          total=len(scored) if scored else None,
                          note="；".join(parts), source=f"auto：postmatch {run}"))
    return out


def run_postmatch(data_dir: Path, store, *, issue: str | None = None, day: str | None = None,
                  today: date, fetch: bool = True, dry_run: bool = False,
                  ledger: Path | None = None, fetcher=None, table: dict | None = None,
                  espn=None, fill_only: bool = False) -> dict:
    """赛后记录一次跑：football-data 刷新 → 场次 → ESPN 对场 → 两队赛后笔记 → 观察项结案 / 开项 →
    联赛近期读数 → 计数账。写库整轮持画像写锁（与研究回写同一把），联网都在拿锁之前。
    `espn`＝`EspnMatches`（多个目标共用一个，缓存与断路连着算）；缺省自建，`fetch=False` 只读缓存。
    `fill_only`＝回填旧期用：只给 store 里已有的赛后笔记补空栏，不新建笔记、不开也不结观察项、
    不写联赛读数、不碰计数账（旧期照常重跑会补开观察项，改掉 `watch.*` 的读数）。"""
    import fcntl

    from nutmeg.decision.entities import load_team_alias_table

    if bool(issue) == bool(day):
        raise ValueError("--issue 与 --day 二选一")
    table = load_team_alias_table() if table is None else table
    data_dir = Path(data_dir)
    fixtures = (issue_fixtures(data_dir, issue, table) if issue
                else day_fixtures(data_dir, day, table))
    run = str(issue) if issue else f"jczq-{day}"
    report: dict = {"run": run, "fixtures": len(fixtures), "with_score": 0, "with_fd": 0,
                    "notes_written": 0, "notes": [], "opened": [], "closed": [],
                    "league_written": 0, "league": [], "tallies": [], "skipped": [],
                    "fetch": None, "fd_latest": {}, "espn": None}
    if not fixtures:
        return report
    seasons = sorted({season_of(fx.day) for fx in fixtures})
    if fetch:
        report["fetch"] = {s: refresh_live(data_dir, s, fetch=fetcher,
                                           pause=0 if fetcher else 0.5) for s in seasons}
    fd_rows = [row for s in seasons for row in load_fd(data_dir, s, table)]
    for div in LEAGUE_DIVS:
        days = [r.day for r in fd_rows if r.div == div]
        if days:
            report["fd_latest"][div] = max(days).isoformat()
    if espn is None:
        from nutmeg.data.espn_match import EspnMatches

        espn = EspnMatches(data_dir, online=fetch and fetcher is None)
    extras, report["espn"] = collect_espn(fixtures, espn, table)
    Path(store.base).mkdir(parents=True, exist_ok=True)
    lock_path = Path(store.base) / ".profile-writeback.lock"
    with lock_path.open("w") as handle:
        if not dry_run:
            fcntl.flock(handle, fcntl.LOCK_EX)
        _run_locked(store, fixtures, fd_rows, extras, report, today=today, run=run,
                    dry_run=dry_run, fill_only=fill_only)
        if not dry_run and not fill_only:
            tallies = watch_tallies(store, run)
            report["tallies"] = tallies
            if ledger is not None:
                from nutmeg.decision.issue_tallies import load, replace_mechanical

                # 没有要写、账上也没有这一期的 watch.* 行：不碰计数账（整文件重写也免了）
                if tallies or any(r["issue"] == run and r["counter"].startswith("watch.")
                                  for r in load(ledger)):
                    replace_mechanical(ledger, run, tallies, prefixes=("watch.",))
    return report


def _english_names() -> Callable[[str | None, str], set[str]]:
    """(team_id, 中文名) → 种子与别名表里的英文名。"""
    from nutmeg.data.team_aliases import load_team_aliases
    from nutmeg.decision.entities import load_seed_entities
    from nutmeg.decision.jqc_intl import english_names

    seeds = {t.id: t for t in load_seed_entities()[0]}
    aliases = load_team_aliases()

    def lookup(team_id: str | None, name: str) -> set[str]:
        team = seeds.get(team_id or "")
        own = [team.name_en, *team.aliases] if team else []
        return ({n for n in [*own, name] if n and n.isascii()}
                | english_names(name, [team.name_zh] if team and team.name_zh else [], aliases))

    return lookup


def collect_espn(fixtures: list[Fixture], espn, table: dict) -> tuple[dict, dict]:
    """每场对 ESPN：({ref: {home, away}}, 报告)。一场出错只记原因，这场照旧写 unknown。"""
    english = _english_names()
    extras: dict[str, dict] = {}
    why: Counter = Counter()
    missed: list[str] = []
    try:                                   # 先并发取进缓存：本场详情，再各队上一场（轮换用）
        events = [e for fx in fixtures if (e := espn_event(fx, espn, table, english)[0])]
        espn.prefetch(events)
        espn.prefetch([p["event_id"] for e in events if (doc := espn.summary(e))
                       for p in doc["prior"].values() if p])
    except Exception:  # noqa: BLE001 —— 预取只为快，错了下面逐场再来
        pass
    for fx in fixtures:
        try:
            doc, reason = espn_match(fx, espn, table, english)
            if doc is not None:
                extras[fx.ref] = {side: espn_side(doc, side, espn,
                                                  (fx.load.get(side) or {}).get("rest_days"))
                                  for side in ("home", "away")}
        except Exception as exc:  # noqa: BLE001 —— 第二来源出什么错都不能挡住赛后记录
            reason = f"出错 {type(exc).__name__}"
        if reason:
            why[reason] += 1
            missed.append(f"{fx.ref} {fx.home}-{fx.away}: {reason}")
    return extras, {"matched": len(extras), "why": dict(why), "missed": missed, "diffs": [],
                    **espn.stats}


def _why_no_team(name: str, team_id: str | None) -> str:
    """写不了赛后笔记的队为什么写不了（2026-12-15 Jun「球队别名表补上…库里真没有这支队就列出来，
    不要造实体」）：种子有、store 没有＝没同步；认得出（俱乐部表接上英文名）但库里没这支队
    ＝不建实体；两张别名表都没有＝认不出，该补别名。"""
    from nutmeg.decision.team_load import default_resolver, is_national

    if team_id and is_national(team_id):
        return f"store 无此队（认得出：国家队 {team_id}；库里没有这支队，不建实体）"
    if team_id:
        return f"store 无此队（种子有 {team_id}，store 没同步）"

    key = default_resolver()(name)
    if key:
        return f"store 无此队（认得出：{key.removeprefix('name:')}；库里没有这支队，不建实体）"
    return "store 无此队（认不出：别名表没有这个名字）"


def _run_locked(store, fixtures, fd_rows, extras, report, *, today, run, dry_run,
                fill_only=False) -> None:
    from nutmeg.decision.ontology import League, Team
    from nutmeg.decision.profile_notes import write_entity_notes

    touched: dict[str, set[date]] = {}
    for fx in fixtures:
        fd = find_fd_row(fd_rows, fx.day, fx.home_id, fx.away_id)
        report["with_fd"] += fd is not None
        report["with_score"] += fx.score is not None or (
            fd is not None and team_facts(fx, "home", fd)["goals_for"] != UNKNOWN)
        for side in ("home", "away"):
            team_id = fx.home_id if side == "home" else fx.away_id
            name = fx.home if side == "home" else fx.away
            if not team_id or store.get(Team, team_id) is None:
                report["skipped"].append(f"{fx.ref} {name}: {_why_no_team(name, team_id)}")
                continue
            note = postmatch_note(fx, side, fd, (extras.get(fx.ref) or {}).get(side))
            for key, (used, other) in (note["facts"].get("source_diff") or {}).items():
                report["espn"]["diffs"].append(f"{fx.ref} {name} {key}: 采用 {used}，ESPN {other}")
            written = _write_postmatch(store, team_id, note, dry_run=dry_run,
                                       fill_only=fill_only)
            report["notes_written"] += written
            report["notes"].append((team_id, note["key"], written, note["note"]))
            touched.setdefault(team_id, set()).add(fx.day)
    if fill_only:
        return
    for team_id, days in sorted(touched.items()):
        # 先结案（这一轮新写的赛后事实可能正好走完某个窗口），再按这一轮的场开新项
        report["closed"] += close_watches(store, team_id, today=today, run=run, dry_run=dry_run)
        for upto in sorted(days):
            current = store.get(Team, team_id).profile_notes
            fresh = open_watches(current, team_id=team_id, upto=upto, run=run)
            if fresh and not dry_run:
                write_entity_notes(store, Team, team_id, fresh)
            report["opened"] += [(team_id, n["key"], n["note"]) for n in fresh]
        if not dry_run:
            # 新开的项若后面已有比赛（回补旧期时），同一轮里就能结案
            report["closed"] += close_watches(store, team_id, today=today, run=run,
                                              dry_run=False)
    # 到期扫尾：窗口已过末日、这一轮没比赛的队（不踢球就永远等不来下一次赛后记录）
    for entity in store.load(Team):
        if entity.id in touched:
            continue
        if any(isinstance(n, dict) and n.get("family") == "observation"
               and not n.get("closed") and not n.get("retired")
               and str((n.get("watch") or {}).get("ends") or "9999") < today.isoformat()
               for n in entity.profile_notes):
            report["closed"] += close_watches(store, entity.id, today=today, run=run,
                                              dry_run=dry_run)
    ref = max(fx.day for fx in fixtures)
    for league_id, note in sorted(league_recent_notes(fd_rows, ref).items()):
        if store.get(League, league_id) is None:
            continue
        written = 1 if dry_run else write_entity_notes(store, League, league_id, [note])
        if dry_run:
            entity = store.get(League, league_id)
            same = next((n for n in entity.profile_notes
                         if n.get("key") == note["key"] and n.get("note") == note["note"]), None)
            written = 0 if same else 1
        report["league_written"] += written
        report["league"].append((league_id, note["key"], written, note["note"]))
