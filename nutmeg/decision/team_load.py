"""球队损耗台账（2026-10-09，设计稿 docs/superpowers/specs/2026-10-09-team-load-ledger-design.md）。

**测量仪，不是判断参数**：只做取数与确定性算术——出场索引 → 每队特征 → 每场派生 → 落盘冻结。
台账只展示、只记账；任何数字进 belief 之前必须先过 F16 前瞻实证。

事前证据（同一设计稿 §2）：休息天数差被市场完全定价（三档残差≈0，n≈550/档），只有「单边赛程
密集」方向像样但样本太小——所以这里不给任何权重。
"""
from __future__ import annotations

import glob
import json
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from nutmeg.data.sporttery_board import flatten
from nutmeg.decision.bj_time import bj_iso, parse_bj
from nutmeg.decision.files import read_json
from nutmeg.decision.identity import norm_team
from nutmeg.decision.research_ledger import _atomic_json_write

COVERAGE = ("竞彩/足彩开售场次（jc-history + 体彩板面 + 足彩期次）+ API-Football 全联赛日程"
            "（`schedule/apifootball/<日>.json`，2026-10-24 起按日累计；免费档只到 today±1，"
            "累计满 14 天前低级别联赛的休息天数仍可能偏长）；国家队出场分钟数没有；"
            "各源深夜场归日不一，±1 天归成一场（2026-12-15 起）；两边都没别名的队接不上，"
            "2026-12-15 前的日程行没有球队 id，同名队（白俄罗斯 Arsenal）分不开")
SCHEDULE_DIR = Path("schedule") / "apifootball"
WINDOW_DAYS = 14
LOOKAHEAD_DAYS = 10
LONG_BREAK_DAYS = 12
CONGESTED, SPARSE = 4, 2          # 单边密集：一方 14 天 ≥4 场、另一方 ≤2
TRIGGER_DIFF = 2                  # F16 触发：14 天场数差 ≥2
SOON_DAYS = 3                     # 下一场 ≤3 天（轮换风险）
GAP_SUSPECT_DAYS = 30             # 赛季中休 >30 天多半是没上板的场次缺失（26136 德乙/法乙/北欧）

Resolve = Callable[[str], str | None]


def default_resolver() -> Resolve:
    """队名 → 队键：种子实体 team_id（别名表与前提卡、深研 brief 同一张）；种子没有的队，再查俱乐部
    别名表（体彩中文名 → API-Football 英文名，`jczq_club_team_aliases.json`）——英文名在种子里
    就是那个 team_id，不在就是 `name:<英文名>`，与日程行认不出时的占位同一个键，两边就接上了
    （2026-12-15 Jun「球队别名表补上」：格罗宁、汉坎这类没有实体的队，以前中文、英文各占
    一个键）。"""
    from nutmeg.data.team_aliases import load_club_team_aliases
    from nutmeg.decision.entities import load_team_alias_table, resolve_team

    table = load_team_alias_table()
    club = {norm_team(k): v for k, v in load_club_team_aliases().items()}

    def resolve(name: str) -> str | None:
        got = resolve_team(name, table)
        if got:
            return got
        english = club.get(norm_team(name))
        if not english:
            return None
        return resolve_team(english, table) or f"name:{norm_team(english)}"

    return resolve


_NATIONAL: set[str] | None = None


def is_national(key: str | None) -> bool:
    """队键是不是国家队（国家队别名表 `jczq_national_team_aliases.json` 的 id）。国家队两个国际
    比赛日之间隔 30–50 天是真的，不是缺赛程（2026-12-15）；球员在俱乐部的负荷台账看不到。"""
    global _NATIONAL
    if not key:
        return False
    if _NATIONAL is None:
        from nutmeg.decision.entities import _NATIONAL_RESOURCE, _load_resource, slugify

        _NATIONAL = {slugify(en) for zh, en in _load_resource(_NATIONAL_RESOURCE).items()
                     if not zh.startswith("_")}
    return key in _NATIONAL


class LoadIndex:
    """每队出场日期索引。同一队相邻 ≤1 天的出场按同一场处理（各源归日不一；`appearances`）。"""

    def __init__(self, resolve: Resolve):
        self._resolve = resolve
        self._days: dict[str, set[date]] = {}
        self.alias: dict[str, str] = {}      # `name:` 键 → 种子键（`bridge_names` 从对手接上的）
        self.unsure: dict[str, set[date]] = {}  # 同名队分不开、没算进出场的日子（`_namesake_row`）
        self.ahead = None                    # 未来赛程（`team_next.Ahead`），只喂 `next_days`

    def key(self, name: str, *aliases: str) -> str:
        """队名 → 队键；`aliases`（如体彩全称）用于简称解析不了时再试一次。"""
        key = next((k for k in (self._resolve(str(n).strip()) for n in (name, *aliases) if n)
                    if k), None) or f"name:{norm_team(str(name or '').strip())}"
        return self.alias.get(key, key)

    def add(self, name: str, day: date, *aliases: str) -> None:
        """记一次出场。"""
        self._days.setdefault(self.key(name, *aliases), set()).add(day)

    def appearances(self, name: str) -> list[list[date]]:
        """出场日期按场归并：从最早一天起，与这一场第一天相差 ≤1 天的日期都算同一场
        （2026-12-15 修：以前只是日期集合，API-Football 记当地日、体彩/足彩记北京日，晚场
        同一场被记成相邻两天，14 天场数记到 6–8 场）。以「第一天」为锚，相隔 2 天的两场不会
        被串成一场。"""
        out: list[list[date]] = []
        for d in sorted(self._days.get(self.key(name), ())):
            if out and (d - out[-1][0]).days <= 1:
                out[-1].append(d)
            else:
                out.append([d])
        return out

    def features(self, name: str, on: date) -> dict:
        edge = on - timedelta(days=2)
        ahead = on + timedelta(days=LOOKAHEAD_DAYS)
        games = self.appearances(name)
        # 前面的场：这一场最早的日期不晚于开球前 2 天；休息天数按它不晚于开球前 2 天的最后一天算
        before = [max(d for d in g if d <= edge) for g in games if g[0] <= edge]
        after = [g[0] for g in games if on + timedelta(days=2) <= g[0] <= ahead]
        if self.ahead is not None:      # 只并进「下一场」，不算出场：休息天数、14 天场数不受影响
            nxt = self.ahead.next_after(self.key(name), on, ahead)
            after = sorted([*after, *([nxt] if nxt else [])])
        rest = (on - before[-1]).days if before else None
        out = {
            "rest_days": rest,
            "matches_14d": sum(1 for d in before if d >= on - timedelta(days=WINDOW_DAYS)),
            "next_days": (after[0] - on).days if after else None,
            "long_break": rest is not None and rest >= LONG_BREAK_DAYS,
        }
        unsure = [d for d in self.unsure.get(self.key(name), ())
                  if on - timedelta(days=WINDOW_DAYS) <= d <= edge]
        if unsure:
            # 14 天窗口里有分不开的同名队出场：休息天数与场数都可能少算，读数端按缺处理
            out["namesake_unsure"] = len(unsure)
        return out


def _date_of(value) -> date | None:
    dt = parse_bj(value)
    if dt is not None:
        return dt.date()
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _cn_fixtures(data_dir: Path) -> list[tuple]:
    """中文来源的对阵：(主, 客, 日, 主全称, 客全称)。jc-history（业务日）+ 体彩每日板面（matchDate）
    + 足彩期次（kickoff_bj）。"""
    out = []
    history = read_json(data_dir / "jczq" / "jc-history.json", {}) or {}
    for day, board in history.items():
        when = _date_of(day)
        if when is None or not isinstance(board, dict):
            continue
        for match in board.values():
            if isinstance(match, dict):
                out.append((match.get("home"), match.get("away"), when, "", ""))
    boards = data_dir / "jczq" / "daily" / "*" / "sporttery_markets.json"
    for path in sorted(glob.glob(str(boards))):
        doc = read_json(path, {}) or {}
        for raw in flatten(doc.get("value", doc) if isinstance(doc, dict) else {}):
            when = _date_of(raw.get("matchDate"))
            if when is not None:
                out.append((raw.get("homeTeamAbbName"), raw.get("awayTeamAbbName"), when,
                            raw.get("homeTeamAllName") or "", raw.get("awayTeamAllName") or ""))
    for path in sorted(glob.glob(str(data_dir / "zucai" / "*-issue.json"))):
        for match in (read_json(path, {}) or {}).get("matches") or []:
            when = _date_of(match.get("kickoff_bj") or match.get("match_date"))
            if when is not None:
                out.append((match.get("home_team"), match.get("away_team"), when, "", ""))
    return out


def _schedule_rows(data_dir: Path) -> list[dict]:
    rows = []
    for path in sorted(glob.glob(str(data_dir / SCHEDULE_DIR / "*.json"))):
        for fx in (read_json(path, []) or []):
            if isinstance(fx, dict) and _date_of(fx.get("date")) is not None:
                rows.append(fx)
    return rows


def bridge_names(cn: list[tuple[str, str, date]], sched: list[dict],
                 resolve: Resolve) -> tuple[dict[str, str], dict[str, str]]:
    """两边各缺一半别名时，用同一场的对手互相接上（2026-12-15，Jun「修台账计数」）。

    `cn` 是中文来源已解析的对阵 (主键, 客键, 日)；`sched` 是 API-Football 日程行。同一场在两边各有
    一行：一方两边是同一个键（±1 天），另一方就是同一支队。返回两张表：
    - 英文名 → 队键：日程里这支队的英文名解析不了（Hammarby FF、Casa Pia 以外的大量低级别队）；
    - `name:` 键 → 种子键：中文简称解析不了、英文名解析得了（卡萨 → por-casa-pia）。
    只收没有歧义的：那一天日程里只有一行对得上（同名队撞车的不算）；一个名字指向两个键的整条丢掉；
    目标队在日程里本来就认得出英文名的不再接第二个英文名（2026-10-23 巴西乙级 Operario-PR 对
    Athletic Club，巴西那支也解析成毕尔巴鄂，Operario-PR 差点被接成莱万特）；英文名的其他行落在
    目标队中文来源某场 ±1 天内、对手又认得出来的，对手必须对得上。走两遍，第一遍接上的名字第二遍
    可以当锚。"""
    by_day: dict[date, list[dict]] = {}
    for fx in sched:
        by_day.setdefault(_date_of(fx["date"]), []).append(fx)
    direct = {resolve(fx.get(side) or "") for fx in sched for side in ("home", "away")}
    en_map: dict[str, str] = {}
    cn_map: dict[str, str] = {}
    for _ in range(2):
        def api_key(name, _en=en_map):
            return resolve(name or "") or _en.get(name)

        en_votes: dict[str, set[str]] = {}
        cn_votes: dict[str, set[str]] = {}
        for kh, ka, when in cn:
            kh, ka = cn_map.get(kh, kh), cn_map.get(ka, ka)
            hits = []
            for delta in (-1, 0, 1):
                for fx in by_day.get(when + timedelta(days=delta), ()):
                    rh, ra = api_key(fx.get("home")), api_key(fx.get("away"))
                    if {rh, ra} & {kh, ka}:
                        hits.append((fx, rh, ra))
            if len(hits) != 1 or kh == ka:
                continue
            fx, rh, ra = hits[0]
            if rh in (kh, ka):
                cn_other, api_name, api_other = (ka if rh == kh else kh), fx.get("away"), ra
            else:
                cn_other, api_name, api_other = (kh if ra == ka else ka), fx.get("home"), rh
            if api_other is None and api_name:
                en_votes.setdefault(api_name, set()).add(cn_other)
            elif api_other != cn_other and cn_other.startswith("name:"):
                cn_votes.setdefault(cn_other, set()).add(api_other)
        for en, keys in en_votes.items():
            if len(keys) == 1 and next(iter(keys)) not in direct:
                en_map[en] = next(iter(keys))
        for name_key, keys in cn_votes.items():
            if len(keys) == 1:
                cn_map[name_key] = next(iter(keys))
    opp_by_key: dict[str, list[tuple[date, str]]] = {}
    for kh, ka, when in cn:
        kh, ka = cn_map.get(kh, kh), cn_map.get(ka, ka)
        opp_by_key.setdefault(kh, []).append((when, ka))
        opp_by_key.setdefault(ka, []).append((when, kh))
    for en, target in list(en_map.items()):
        for fx in sched:
            if en not in (fx.get("home"), fx.get("away")):
                continue
            other = fx.get("away") if fx.get("home") == en else fx.get("home")
            opp = resolve(other or "") or en_map.get(other)
            when = _date_of(fx["date"])
            near = [o for d, o in opp_by_key.get(target, ()) if abs((d - when).days) <= 1]
            if opp is not None and near and opp not in near:
                en_map.pop(en)
                break
    return en_map, cn_map


def build_index(data_dir: Path, resolve: Resolve | None = None) -> LoadIndex:
    """jc-history（业务日）+ 体彩每日板面（matchDate）+ 足彩期次（kickoff_bj）+ API-Football 全联赛
    日程 → 出场索引。

    2026-12-15（Jun「修台账计数」）：①同一场被两个来源记成相邻两天的，`LoadIndex.appearances`
    归成一场；②中文简称或英文名有一边解析不了的，用同一场的对手互相接上（`bridge_names`）；
    ③日程行带 API-Football 球队 id 的（2026-12-15 起落盘），每个队键从「两队都对得上中文来源同一场」
    的行学到自己的 id，之后 id 对不上的同名队（白俄罗斯的 Arsenal 对英格兰的阿森纳）不算出场。
    旧日程行没有 id，同名撞车修不了。"""
    data_dir = Path(data_dir)
    idx = LoadIndex(resolve or default_resolver())
    resolve_fn = idx._resolve
    cn = [(idx.key(home, home_all), idx.key(away, away_all), when)
          for home, away, when, home_all, away_all in _cn_fixtures(data_dir) if home and away]
    # 2026-10-24（26148 复盘结论 2）：全联赛日程补覆盖——没上板的场次也算出场。
    sched = _schedule_rows(data_dir)
    en_map, cn_map = bridge_names(cn, sched, resolve_fn)
    idx.alias.update(cn_map)
    cn = [(idx.alias.get(kh, kh), idx.alias.get(ka, ka), when) for kh, ka, when in cn]
    pairs: set[tuple[date, frozenset]] = set()
    for kh, ka, when in cn:
        idx._days.setdefault(kh, set()).add(when)
        idx._days.setdefault(ka, set()).add(when)
        pairs.add((when, frozenset((kh, ka))))
    keyed, names = [], []
    for fx in sched:
        when = _date_of(fx.get("date"))
        keys = {side: resolve_fn(fx.get(side) or "") or en_map.get(fx.get(side))
                or idx.key(fx.get(side)) for side in ("home", "away") if fx.get(side)}
        known = {side: bool(resolve_fn(fx.get(side) or "") or en_map.get(fx.get(side)))
                 for side in keys}
        same = len(keys) == 2 and any((when + timedelta(days=d), frozenset(keys.values()))
                                      in pairs for d in (-1, 0, 1))
        for side, key in keys.items():
            other = "away" if side == "home" else "home"
            keyed.append((key, when, fx.get(f"{side}_id"), same, known.get(other, False),
                          str(fx.get("league") or "")))
            names.append((fx[side], side))
    # 只从「两队都对得上中文来源同一场」的行学 id——同名队那天碰巧也踢球学不进来
    learned: dict[str, set] = {}
    leagues: dict[str, set] = {}
    for key, _when, api_id, same, _known, league in keyed:
        if same:
            leagues.setdefault(key, set()).add(league)
            if api_id is not None:
                learned.setdefault(key, set()).add(api_id)
    shared = namesakes(sched)
    for row, (name, _side) in zip(keyed, names, strict=True):
        key, when, api_id, _same, opp_known, league = row
        if api_id is not None and key in learned:
            if api_id not in learned[key]:
                continue                              # 同名的另一支队（id 对不上）
        elif name in shared:
            verdict = _namesake_row(shared[name], league, leagues.get(key, set()), opp_known)
            if verdict == "drop":
                continue
            if verdict == "unsure":
                idx.unsure.setdefault(key, set()).add(when)
                continue
        idx._days.setdefault(key, set()).add(when)
    from nutmeg.decision.team_next import load_ahead

    idx.ahead = load_ahead(data_dir, resolve_fn, cn, idx.alias)
    return idx


def _namesake_row(pairs: set, league: str, mine: set, opp_known: bool) -> str:
    """同一个英文名有两支队、这一行又没有学到的 id：keep / drop / unsure。不靠名字猜：

    `mine` 是这支队对上过中文来源的赛事；和 `mine` 撞过车的另一头赛事（`theirs`）是同名队的。
    - 这一行的赛事从没撞过车 → keep；
    - 赛事在 `mine` 里 → keep；两支队就在同一个赛事里撞车（英格兰与白俄罗斯都叫 Premier League）时，
      对手认不出的 → drop（这支队在这个赛事的对手中文来源都认得）；
    - 赛事在 `theirs` 里 → drop（萨尔瓦多 Inter 的联赛、希腊的 Levante、巴西乙级 Athletic Club）；
    - 撞车的另一头全在 `theirs` 里 → keep（莱万特国王杯对 Tarancón：和它撞车的是希腊丙级）；
    - 其余（两头都不是这支队对上过的赛事：阿塞拜疆与马来西亚两个 Sabah FA 的联赛）→ unsure：
      不算出场，台账这一队记「同名队分不开」。"""
    hit = [pair for pair in pairs if league in pair]
    if not hit:
        return "keep"
    if league in mine:
        same_league = any(a == b == league for a, b in hit)
        return "keep" if opp_known or not same_league else "drop"
    theirs = {x for pair in pairs if set(pair) & mine for x in pair if x not in mine}
    if league in theirs:
        return "drop"
    partners = {x for pair in hit for x in pair if x != league}
    return "keep" if partners and partners <= theirs else "unsure"


def unrecognised(data_dir: Path, *, day: str | None = None, issue: str | None = None,
                 resolve: Resolve | None = None) -> list[str]:
    """这一天体彩板面 / 这一期足彩里台账认不出的中文队名（2026-12-15 Jun「球队别名表补上」）：
    简称、全称都解析不了（种子、国家队表、俱乐部表都没有），台账只能用中文名占位、接不上英文日程。
    只读。"""
    resolve = resolve or default_resolver()
    pairs: list[tuple[str, str]] = []
    if issue:
        for match in (read_json(data_dir / "zucai" / f"{issue}-issue.json", {}) or {}).get(
                "matches") or []:
            pairs += [(match.get("home_team") or "", ""), (match.get("away_team") or "", "")]
    if day:
        doc = read_json(data_dir / "jczq" / "daily" / day / "sporttery_markets.json", {}) or {}
        for raw in flatten(doc.get("value", doc) if isinstance(doc, dict) else {}):
            pairs += [(raw.get("homeTeamAbbName") or "", raw.get("homeTeamAllName") or ""),
                      (raw.get("awayTeamAbbName") or "", raw.get("awayTeamAllName") or "")]
    out = []
    for name, full in pairs:
        if name and not resolve(name) and not (full and resolve(full)) and name not in out:
            out.append(name)
    return out


def namesakes(sched: list[dict]) -> dict[str, set]:
    """日程里有两支队的英文名 → 撞车的赛事对 {(赛事甲, 赛事乙)}：同一个名字前后不到 2 天对上两个
    不同的对手（一支队踢不了）。2026-12-15 数过：8,730 个名字里 202 个，种子里的有 Arsenal、
    Aston Villa、Athletic Club、FC Porto、Inter、Levante、Vitesse。"""
    seen: dict[str, list[tuple[date, str, str]]] = {}
    for fx in sched:
        when = _date_of(fx.get("date"))
        for side, other in (("home", "away"), ("away", "home")):
            if fx.get(side):
                seen.setdefault(fx[side], []).append(
                    (when, str(fx.get(other) or ""), str(fx.get("league") or "")))
    out: dict[str, set] = {}
    for name, rows in seen.items():
        rows.sort()
        for a, b in zip(rows, rows[1:], strict=False):
            if (b[0] - a[0]).days <= 1 and a[1] != b[1]:
                out.setdefault(name, set()).add((a[2], b[2]))
    return out


def store_fixtures(data_dir: Path, day: date, fixtures: list, *,
                   source: str = "api-football") -> Path:
    """把一天的全联赛日程落成 `schedule/apifootball/<日>.json`（存 日期/主/客/联赛与球队、联赛
    id；已完赛与未赛都算出场，取消/延期不算）。幂等：同日重跑整文件覆盖。"""
    rows = []
    for fx in fixtures:
        status = str(getattr(fx, "status", "") or "")
        if any(x in status.lower() for x in ("cancel", "postpone", "abandon")):
            continue
        rows.append({"date": day.isoformat(), "home": fx.home_team, "away": fx.away_team,
                     "league": getattr(fx, "league_code", None),
                     # 2026-12-15：球队 id 一起落盘，台账靠它分开同名队（`build_index` ③）
                     "home_id": getattr(fx, "home_team_id", None),
                     "away_id": getattr(fx, "away_team_id", None),
                     "league_id": getattr(fx, "provider_league_id", None),
                     "source": source})
    path = Path(data_dir) / SCHEDULE_DIR / f"{day.isoformat()}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    return path


def fetch_schedule(data_dir: Path, days: list[date]) -> dict:
    """API-Football `fixtures?date=` 逐日拉取并落盘；无 key 优雅降级（与 alias_propose 同契约）。"""
    from nutmeg.config.settings import get_settings
    from nutmeg.data.api_football import ApiFootballClient

    settings = get_settings()
    key = (settings.api_football_key or "").strip()
    if not key:
        return {"written": {}, "skipped": "no api_football_key"}
    client = ApiFootballClient(base_url=settings.api_football_base_url, api_key=key)
    written: dict = {}
    errors: dict = {}
    try:
        for day in days:
            try:
                batch = client.fetch_fixtures_by_date(day)
            except Exception as exc:          # 免费档窗口外（today±1）等：记错继续，不整轮失败
                errors[day.isoformat()] = str(exc).splitlines()[0][:160]
                continue
            written[day.isoformat()] = (str(store_fixtures(data_dir, day, batch.fixtures)),
                                        len(batch.fixtures))
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()
    return {"written": written, "errors": errors}


def absences(rubric: dict | None) -> dict:
    """伤停摘要，只取该场研究 rubric 已答的事实项（不新采集、不推断）。

    rubric 的 p ＝命题为真的概率，answer 由它派生（p≥0.5 → yes）。"""
    items = (rubric or {}).get("items") or {}
    out: dict[str, list[str]] = {"home": [], "away": []}

    def answered(item_id: str) -> dict | None:
        item = items.get(item_id) or {}
        return None if item.get("abstain") else item

    for side in ("home", "away"):
        item = answered(f"F_absence_{side}")
        if item and item.get("answer") == "yes":
            out[side].append("缺阵")
    for item_id, label in (("F_suspension", "停赛"), ("F_rotation", "轮换")):
        item = answered(item_id) or {}
        answer = item.get("answer")
        for side in ("home", "away"):
            if answer in (side, "both"):
                out[side].append(label)
    spine = answered("S_spine_intact") or {}
    anchor = (answered("S_anchor_side") or {}).get("answer")
    if spine.get("answer") == "no" and anchor in out:
        out[anchor].append("中轴缺")
    return out


def _flags(home: dict, away: dict) -> list[str]:
    flags = []
    m14 = {"home": home["matches_14d"], "away": away["matches_14d"]}
    for side, other in (("home", "away"), ("away", "home")):
        if m14[side] >= CONGESTED and m14[other] <= SPARSE:
            flags.append(f"单边密集:{side}")
        if m14[side] - m14[other] >= TRIGGER_DIFF:
            flags.append(f"负荷差≥2:{side}")
    for side, f in (("home", home), ("away", away)):
        if f["next_days"] is not None and f["next_days"] <= SOON_DAYS:
            flags.append(f"下场≤3天:{side}")
    broke = [side for side, f in (("home", home), ("away", away)) if f["long_break"]]
    if broke:
        flags.append("长歇:" + ("both" if len(broke) == 2 else broke[0]))
    return flags


def match_row(index: LoadIndex, *, key: str, home: str, away: str, kickoff: str,
              captured_at: str, rubric: dict | None = None, match_id: str | None = None) -> dict:
    on = _date_of(kickoff)
    home_f, away_f = index.features(home, on), index.features(away, on)
    rest_diff = (None if home_f["rest_days"] is None or away_f["rest_days"] is None
                 else home_f["rest_days"] - away_f["rest_days"])
    return {
        "key": key, "match_id": match_id, "home": home, "away": away,
        "home_key": index.key(home), "away_key": index.key(away),
        "kickoff": bj_iso(kickoff), "captured_at": captured_at,
        "home_load": home_f, "away_load": away_f,
        "rest_diff": rest_diff,
        "load_diff_14": home_f["matches_14d"] - away_f["matches_14d"],
        "flags": _flags(home_f, away_f),
        "absences": absences(rubric),
    }


def merge_rows(old: dict, new: dict, *, now: str) -> dict:
    """已开球的行原样保留（前瞻样本不许事后改），其余换成新算的。"""
    now_dt = parse_bj(now)
    merged = dict(old or {})
    for k, row in new.items():
        prior = merged.get(k)
        kicked = parse_bj((prior or {}).get("kickoff"))
        if prior is not None and kicked is not None and now_dt is not None and kicked <= now_dt:
            continue
        merged[k] = row
    return merged


def _write(path: Path, header: dict, rows: dict, now: str) -> Path:
    old = (read_json(path, {}) or {}).get("rows") or {}
    doc = {**header, "updated_at": now, "coverage": COVERAGE,
           "rows": merge_rows(old, rows, now=now)}
    _atomic_json_write(path, doc)
    return path


def jczq_ledger_rows(data_dir: Path, day: str, *, now: str,
                     index: LoadIndex | None = None) -> dict:
    """竞彩当日板逐场台账行（行键＝编号，key＝`<日>-<编号>`）；没有 legs-base → 空。"""
    data_dir = Path(data_dir)
    day_dir = data_dir / "jczq" / "daily" / day
    legs = (read_json(day_dir / "jczq-legs-base.json", {}) or {}).get("legs") or {}
    if not legs:
        return {}
    index = index or build_index(data_dir)
    rows = {}
    for code, leg in legs.items():
        if not (leg.get("home_team") and leg.get("away_team") and leg.get("kickoff_bj")):
            continue
        research = read_json(day_dir / f"research-{code}.json", {}) or {}
        rows[code] = match_row(index, key=f"{day}-{code}", home=leg["home_team"],
                               away=leg["away_team"], kickoff=leg["kickoff_bj"], captured_at=now,
                               rubric=research.get("rubric") or leg.get("rubric"),
                               match_id=leg.get("match_id"))
    return rows


def zucai_ledger_rows(data_dir: Path, issue: str, *, now: str,
                      index: LoadIndex | None = None) -> dict:
    """足彩期次逐场台账行（行键＝场号，key＝`<期>-<场号>`）；没有期次文件 → 空。"""
    zdir = Path(data_dir) / "zucai"
    matches = (read_json(zdir / f"{issue}-issue.json", {}) or {}).get("matches") or []
    if not matches:
        return {}
    index = index or build_index(Path(data_dir))
    store = read_json(zdir / f"{issue}-store-ids.json", {}) or {}
    rows = {}
    for match in matches:
        no = int(match["match_no"])
        if not (match.get("home_team") and match.get("away_team") and match.get("kickoff_bj")):
            continue
        research = read_json(zdir / f"{issue}-research-m{no}.json", {}) or {}
        rows[str(no)] = match_row(index, key=f"{issue}-{no}", home=match["home_team"],
                                  away=match["away_team"], kickoff=match["kickoff_bj"],
                                  captured_at=now, rubric=research.get("rubric"),
                                  match_id=(store.get(str(no)) or {}).get("match_id"))
    return rows


def write_jczq_ledger(data_dir: Path, day: str, *, now: str,
                      index: LoadIndex | None = None) -> Path | None:
    """→ `jczq/daily/<日>/team-load.json`；已开球的行保留原样。"""
    rows = jczq_ledger_rows(data_dir, day, now=now, index=index)
    if not rows:
        return None
    path = Path(data_dir) / "jczq" / "daily" / day / "team-load.json"
    return _write(path, {"day": day}, rows, now)


def write_zucai_ledger(data_dir: Path, issue: str, *, now: str,
                       index: LoadIndex | None = None) -> Path | None:
    """→ `zucai/<期>-team-load.json`；已开球的行保留原样。"""
    rows = zucai_ledger_rows(data_dir, issue, now=now, index=index)
    if not rows:
        return None
    return _write(Path(data_dir) / "zucai" / f"{issue}-team-load.json", {"issue": issue}, rows, now)


def write_day_ledgers(data_dir: Path, day: str, *, now: str,
                      index: LoadIndex | None = None) -> dict:
    """并集池的一天：竞彩当日板 + 当天截止的足彩期次（与 `research refresh` 同一口径）。"""
    from nutmeg.decision.zucai_identity import closing_issues

    data_dir = Path(data_dir)
    index = index or build_index(data_dir)
    jczq = write_jczq_ledger(data_dir, day, now=now, index=index)
    zucai = {}
    for issue, _doc in closing_issues(data_dir / "zucai", day):
        path = write_zucai_ledger(data_dir, issue, now=now, index=index)
        if path is not None:
            zucai[issue] = str(path)
    return {"jczq": str(jczq) if jczq else None, "zucai": zucai}


def brief_cell(row: dict | None) -> str:
    """初判包「损耗」一格：休 主/客 · 14天 主/客 + 伤停缩写。只列事实。

    机器旗标（单边密集 / 下场≤3天 / 长歇）2026-11-13 起不再显示（Jun 签 P-574c4d0b ③）：
    F16 已退役，样本外 4,685 场与外部 79,595 场回测效应≈0，旗标假阳性多。
    台账行里的 `flags` 字段照写，只是不进阅读层。"""
    if not row:
        return "—"

    def num(v) -> str:
        if v is None:
            return "?"
        return f"{v}?" if v > GAP_SUSPECT_DAYS else str(v)

    h, a = row["home_load"], row["away_load"]
    text = (f"休{num(h['rest_days'])}/{num(a['rest_days'])} "
            f"14天{h['matches_14d']}/{a['matches_14d']}")
    side_mark = {"home": "主", "away": "客", "both": "双"}
    marks = []
    hurt = row.get("absences") or {}
    for side in ("home", "away"):
        if hurt.get(side):
            marks.append(side_mark[side] + "".join(x[0] for x in hurt[side]))
    return text + (" " + " ".join(marks) if marks else "")


def attach_ledgers(rows: list[dict], data_dir: Path) -> int:
    """语料 v2：把开球前冻结的台账行挂到行顶层 `team_load`（不进 `labels`，免得虚增
    「带判读标签」计数）。键与台账同形：竞彩 `<日>-<编号>`、足彩 `<期>-<场号>`。返回挂上的行数。"""
    data_dir = Path(data_dir)
    cache: dict[Path, dict] = {}

    def ledger(path: Path) -> dict:
        if path not in cache:
            cache[path] = (read_json(path, {}) or {}).get("rows") or {}
        return cache[path]

    attached = 0
    for row in rows:
        key = str(row.get("key") or "")
        if row.get("src") == "jczq" and len(key) > 11:
            found = ledger(data_dir / "jczq" / "daily" / key[:10] / "team-load.json").get(key[11:])
        elif row.get("src") == "zucai" and "-" in key:
            issue, no = key.split("-", 1)
            found = ledger(data_dir / "zucai" / f"{issue}-team-load.json").get(no)
        else:
            continue
        captured = parse_bj((found or {}).get("captured_at"))
        kickoff = parse_bj((found or {}).get("kickoff"))
        if captured is None or kickoff is None or captured >= kickoff:
            continue
        row["team_load"] = found
        attached += 1
    return attached


def now_bj() -> str:
    from nutmeg.decision.bj_time import BJ

    return datetime.now(BJ).isoformat(timespec="seconds")
