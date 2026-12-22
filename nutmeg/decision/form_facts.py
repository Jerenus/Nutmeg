"""本季近况数字：每队一条 `form_facts_<日>` 时效笔记（Jun 2026-12-22：每支队更新一轮）。

只写数、不写评语，来源是 football-data 当季 CSV（只含联赛）。口径：

- 截止日＝跑命令那天，有效期按族 7 天（`profile_notes.TTL_DAYS`）：联赛一周一轮，满七天多半又踢过
  一场。从截止日而不是从最近一场起算，冬歇里重跑一次就能确认「仍没有新比赛」。
- 没有新比赛、数没变、上一条也没过期 → 跳过；同一天数变了 → 同 key 覆盖。
- 本季满 `MIN_GAMES` 场的队，顺带取代开季前后写的、现在仍进提示的数字类常设笔记（见
  `replaceable`）。点了球员名或写体系、名单、夏窗、主帅的不动，那些要靠研究。
- 落库走 `entities.add_profile_note`（与 `decision-profile --add-note` 同一入口）：旧条留库、
  标被取代、可恢复。不接定时任务。
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from nutmeg.decision.postmatch import FD_URL, LEAGUE_DIVS, load_fd, season_of

FAMILY = "form_facts"
MISSING = "缺"
FORM_DIVS = (*LEAGUE_DIVS, "B1", "SC0", "T1", "G1")
"""赛后画像用的十个级别，加画像库里有零星球队的比甲、苏超、土超、希超。"""
FORM_ALIASES: dict[str, str] = {
    "Den Haag": "ned-ado-den-haag", "Stoke": "eng-stoke-city",
    "Club Brugge": "bel-club-brugge-kv", "St. Gilloise": "bel-union-st-gilloise",
    "St Truiden": "bel-st-truiden", "Fenerbahce": "tur-fenerbahçe", "Besiktas": "tur-beşiktaş",
    "AEK": "gre-aek-athens-fc", "Olympiakos": "gre-olympiakos-piraeus", "OFI Crete": "gre-ofi",
}
"""football-data 队名 → team_id：别名表和 `postmatch.FD_ALIASES` 都对不上的（2026-12-22）。"""
MIN_GAMES = 10
"""本季联赛满这么多场才取代季前的数字类笔记：场数太少时上季整季的数更稳。机器默认，没回测。"""
REPLACED_FAMILIES = frozenset({"strength_baseline", "home_away_profile"})
NO_PLAYER_NAMES = "无可用跨季球员统计"
"""季前进攻条模板里「没有球员名」的那句；写了主要产出点（球员名）的事实卡替代不了。"""
STATS = (("进球", "gf"), ("失球", "ga"), ("xG", "xgf"), ("被 xG", "xga"), ("射门", "sf"),
         ("被射门", "sa"), ("射正", "sotf"), ("被射正", "sota"))
_COLUMNS = {"gf": ("FTHG", "FTAG"), "ga": ("FTAG", "FTHG"), "xgf": ("HxG", "AxG"),
            "xga": ("AxG", "HxG"), "sf": ("HS", "AS"), "sa": ("AS", "HS"),
            "sotf": ("HST", "AST"), "sota": ("AST", "HST")}
"""字段 → (本队主场时读的列, 本队客场时读的列)。"""


def _num(row: dict, key: str) -> float | None:
    try:
        return float(str(row.get(key) or ""))
    except ValueError:
        return None


def load_games(data_dir: Path, today: date) -> dict[str, list[dict]]:
    """team_id → 本季联赛逐场（本队视角，按日期），只收截止日（含）以前、有比分的。"""
    out: dict[str, list[dict]] = {}
    for fd in load_fd(data_dir, season_of(today), divs=FORM_DIVS):
        if fd.day > today or _num(fd.row, "FTHG") is None or _num(fd.row, "FTAG") is None:
            continue
        for index, (venue, column, found) in enumerate((("主", "HomeTeam", fd.home_id),
                                                        ("客", "AwayTeam", fd.away_id))):
            team_id = found or FORM_ALIASES.get(str(fd.row.get(column) or ""))
            if team_id:
                out.setdefault(team_id, []).append({
                    "day": fd.day, "venue": venue, "div": fd.div,
                    **{k: _num(fd.row, cols[index]) for k, cols in _COLUMNS.items()}})
    for games in out.values():
        games.sort(key=lambda g: g["day"])
    return out


def _mean(games: list[dict], key: str) -> float | None:
    """场均；有一场缺就算缺，不拿剩下的场充数。"""
    values = [g[key] for g in games]
    return sum(values) / len(values) if values and None not in values else None


def _pair(games: list[dict], own: str, against: str, digits: int) -> str:
    return " 对 ".join(MISSING if v is None else f"{v:.{digits}f}"
                      for v in (_mean(games, own), _mean(games, against)))


def _line(label: str, games: list[dict]) -> str:
    if not games:
        return f"{label}：{MISSING}"
    won = sum(g["gf"] > g["ga"] for g in games)
    drawn = sum(g["gf"] == g["ga"] for g in games)
    return (f"{label} {len(games)} 场 {won} 胜 {drawn} 平 {len(games) - won - drawn} 负、"
            f"进 {sum(g['gf'] for g in games):.0f} 失 {sum(g['ga'] for g in games):.0f}，"
            f"xG {_pair(games, 'xgf', 'xga', 2)}，射门 {_pair(games, 'sf', 'sa', 1)}，"
            f"射正 {_pair(games, 'sotf', 'sota', 1)}")


def facts_text(games: list[dict]) -> str:
    """笔记里的数（不含截止日；没有新比赛时逐字不变，靠它判「同内容」）。

    近 6 场放最前：前提卡每条只留前 170 字（`premise_card.MAX_NOTE_CHARS`）。"""
    last6 = games[-6:]
    deltas = []
    for label, key in STATS:
        recent, season = _mean(last6, key), _mean(games, key)
        deltas.append(f"{label} " + (MISSING if recent is None or season is None
                                     else f"{recent - season:+.2f}"))
    return "；".join([
        f"最近一场 {games[-1]['day']}", _line("近", last6),
        _line("近", games[-10:]), _line("全季", games),
        _line("本季主场", [g for g in games if g["venue"] == "主"]),
        _line("本季客场", [g for g in games if g["venue"] == "客"]),
        f"近 {len(last6)} 场场均减全季场均：" + "、".join(deltas)])


def replaceable(row, today: date) -> bool:
    """这条现行笔记算不算「本季事实已经能替代」：开季前后（当季 9-15 以前）写的常设笔记，
    且是上季战绩、上季主客场，或没有球员名的进攻产出。之后写的（研究或人改过的）与没有日期的都不动。"""
    season_start = today.year if today.month >= 7 else today.year - 1
    if row.timely or row.as_of is None or row.as_of >= date(season_start, 9, 15):
        return False
    return row.family in REPLACED_FAMILIES or (
        row.family == "attack_profile" and NO_PLAYER_NAMES in str(row.note.get("note") or ""))


def plan_team(team, games: list[dict], *, today: date) -> dict:
    """一支队的计划（不写库）：{"team_id", "note", "replaces": [(族, key)], "skipped"}。"""
    from nutmeg.decision.profile_notes import assess_notes

    out: dict = {"team_id": team.id, "note": None, "replaces": [], "skipped": ""}
    if not games:
        out["skipped"] = "football-data 没有这支队的本季联赛"
        return out
    current = [r for r in assess_notes(team.profile_notes, today) if r.current]
    facts = facts_text(games)
    if len(games) >= MIN_GAMES:
        out["replaces"] = [(r.family, str(r.note.get("key") or "")) for r in current
                           if replaceable(r, today)]
    same = any(r.family == FAMILY and str(r.note.get("note") or "").endswith(facts)
               for r in current)
    if same and not out["replaces"]:
        out["skipped"] = "没有新比赛，现行那条未过期"
        return out
    season = season_of(today)
    divs = sorted({g["div"] for g in games})
    urls = " ; ".join(FD_URL.format(season=season, div=d) for d in divs)
    out["note"] = {
        "key": f"{FAMILY}_{today:%Y_%m_%d}", "at": str(today),
        "note": f"本季联赛数字（取于 {today}，只含联赛，「对」前是本队、后是对手，"
                f"xG 与射门类是场均）：{facts}",
        "evidence": f"{urls} ｜ football-data 当季 CSV，{today} 取，最近一场 {games[-1]['day']}",
        "supersedes": [key for _, key in out["replaces"]]}
    return out


def apply_plan(store, plan: dict) -> str:
    """按计划落库（`add_profile_note`，与 `decision-profile --add-note` 同一入口）。"""
    from nutmeg.decision.entities import add_profile_note

    return add_profile_note(store, team_id=plan["team_id"], **plan["note"])
