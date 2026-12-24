"""板面外比赛的赛后记录（Jun 2026-12-24「现在每场比赛后都要补纪录更新最新状态」）。

`postmatch.run_postmatch` 只记竞彩 / 足彩板面上的场。这里补另一半：画像库里有完整画像的俱乐部
（有现行 `style_profile` 笔记，按数据判断，不写死名单）最近几天踢完的正式比赛——联赛、国内杯、
欧战——两队里有完整画像的各写一条 `postmatch_<日>`。友谊赛、女足、青年队不写。

- 来源同板面场：football-data 优先，ESPN 补。场次从 ESPN 日板列（一个美东日一次请求，全部联赛都在
  里面），球队按 ESPN 编号认：编号取画像证据里的名单网址，没有的按该队所在联赛的 ESPN 球队表认。
- 每次回看 `LOOKBACK_DAYS` 天，已有的跳过，所以漏跑会自动补，第二次写 0 条。同一场板面路径已经写过
  的，只补 ESPN 才有的空栏，不写成两条；板面路径后到时由 `merge_postmatch` 换成板面口径。
- 笔记的 `facts.offboard=True`：**不开也不结观察项、不进任何计数账**，系统一往后攒的信号也看不见。
  赛前价没有板面价，写 `unknown`。
- 写完核一遍：现行伤停笔记写着缺阵、之后的首发名单里却有的人，列进报告（提示里的标注在
  `profile_alerts`，读取时算）。不改伤停笔记。
"""
from __future__ import annotations

import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from nutmeg.decision.postmatch import (
    Fixture,
    espn_side,
    find_fd_row,
    load_fd,
    merge_postmatch,
    postmatch_note,
    same_match,
    season_of,
)
from nutmeg.decision.store import writes

LOOKBACK_DAYS = 5
ESPN_LEAGUES = {
    "eng-premier": "eng.1", "eng-championship": "eng.2", "ger-bundesliga": "ger.1",
    "ger-bundesliga2": "ger.2", "ita-seriea": "ita.1", "esp-laliga": "esp.1",
    "fra-ligue1": "fra.1", "fra-ligue2": "fra.2", "ned-eredivisie": "ned.1",
    "ned-eerste-divisie": "ned.2", "por-primeira": "por.1"}
"""store 联赛 id → ESPN 联赛代码：只用来取该联赛的球队表认编号。"""
COMPETITION_ZH = {
    "eng.1": "英超", "eng.2": "英冠", "eng.fa": "足总杯", "eng.league_cup": "英联杯",
    "ger.1": "德甲", "ger.2": "德乙", "ger.dfb_pokal": "德国杯", "ita.1": "意甲",
    "ita.coppa_italia": "意大利杯", "ita.super_cup": "意超杯", "esp.1": "西甲",
    "esp.copa_del_rey": "国王杯", "esp.super_cup": "西超杯", "fra.1": "法甲", "fra.2": "法乙",
    "fra.coupe_de_france": "法国杯", "ned.1": "荷甲", "ned.2": "荷乙", "ned.cup": "荷兰杯",
    "por.1": "葡超", "por.taca.portugal": "葡萄牙杯", "uefa.champions": "欧冠",
    "uefa.europa": "欧罗巴", "uefa.europa.conf": "欧协联",
    "fifa.intercontinental_cup": "洲际杯"}


def profiled_teams(teams: list) -> dict:
    """{team_id: Team}：有现行打法笔记（`style_profile`）的队＝有完整画像。"""
    return {t.id: t for t in teams if any(
        isinstance(n, dict) and str(n.get("key") or "").startswith("style_profile")
        and not n.get("retired") for n in t.profile_notes)}


def espn_ids(teams: dict, espn, table: dict, season: int) -> tuple[dict[str, str], list[str]]:
    """({ESPN 球队编号: team_id}, 认不出编号的队)。"""
    from nutmeg.decision.entities import resolve_team
    from nutmeg.decision.jqc_intl import en_hit
    from nutmeg.decision.roster_refresh import ESPN_TEAMS, espn_ref

    out: dict[str, str] = {}
    missing = []
    for team_id, team in teams.items():
        ref = espn_ref(team.profile_notes, season) or ESPN_TEAMS.get(team_id)
        if ref:
            out[ref[1]] = team_id
            continue
        league = next((ESPN_LEAGUES[c] for c in team.competition_ids if c in ESPN_LEAGUES), None)
        rows = (espn.league_teams(league) or []) if league else []
        hits = [r["id"] for r in rows
                if any(resolve_team(n, table) == team_id for n in r["names"])]
        if not hits:
            names = [n for n in (team.name_en, *team.aliases) if n and n.isascii()]
            hits = [r["id"] for r in rows if any(en_hit(n, r["names"]) for n in names)]
        if len(set(hits)) == 1:
            out[hits[0]] = team_id
        else:
            missing.append(team_id)
    return out, missing


def _official(doc: dict) -> bool:
    slug = f".{doc['league']}."
    return bool(doc["league"]) and ".w." not in slug and "friendly" not in slug


def _load(doc: dict, side: str, day: date, ledger: dict) -> dict:
    """赛前休息天数与 14 天场数：损耗台账与 ESPN 近五场各算一次，取更近的一场、更多的场数——两边
    都只会漏场、不会多场（台账对部分球队缺日程，会算出休 38 天）。"""
    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.team_load import WINDOW_DAYS

    gaps = [(day - datetime.fromisoformat(t).astimezone(BJ).date()).days
            for t in doc["recent"][side]]
    if ledger.get("namesake_unsure"):
        ledger = {}
    rests = [r for r in (min(gaps, default=None), ledger.get("rest_days")) if r is not None]
    if not rests:
        return {}
    return {"rest_days": min(rests),
            "matches_14d": max(sum(g <= WINDOW_DAYS for g in gaps), ledger.get("matches_14d") or 0)}


def _fixture(doc: dict, ids: dict[str, str], teams: dict, table: dict, index) -> Fixture:
    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.entities import resolve_team
    from nutmeg.decision.match_results import outcome_90

    kickoff = datetime.fromisoformat(doc["kickoff"]).astimezone(BJ)
    day = kickoff.date()
    team_ids, names, load = {}, {}, {}
    for side in ("home", "away"):
        espn_names = doc["names"][side]
        team_id = ids.get(doc["team_ids"][side]) or next(
            (t for t in (resolve_team(n, table) for n in espn_names) if t), None)
        team = teams.get(team_id or "")
        team_ids[side], names[side] = team_id, (team.name_zh if team else "") or espn_names[0]
        load[side] = _load(doc, side, day, index.features(names[side], day) if team else {})
    return Fixture(
        ref=f"espn/{doc['event_id']}", run="offboard", day=day,
        competition=COMPETITION_ZH.get(doc["league"]) or doc["league"],
        home=names["home"], away=names["away"], home_id=team_ids["home"],
        away_id=team_ids["away"], outcome=outcome_90(*doc["score_90"]), load=load,
        kickoff=kickoff.strftime("%Y-%m-%d %H:%M"))


@writes
def _write(store, updates: dict[str, list[dict]], *, dry_run: bool) -> tuple[int, int]:
    """逐队写回：(新写条数, 补空栏条数)。拿写锁后重读实体，不用取数前读到的那份。"""
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.profile_notes import now_iso

    added = filled = 0
    current = {t.id: t for t in store.load(Team)}
    for team_id, incoming in sorted(updates.items()):
        entity = current.get(team_id)
        if entity is None:
            continue
        notes = list(entity.profile_notes)
        changed = False
        for note in incoming:
            old = same_match(notes, note)
            if old is None:
                notes.append({**note, "updated_at": now_iso()})
                added += 1
            else:
                merged = merge_postmatch(old, note)
                if merged is None:
                    continue
                notes[notes.index(old)] = {**merged, "updated_at": now_iso()}
                filled += 1
            changed = True
        if changed and not dry_run:
            store.upsert(Team.from_dict({**entity.to_dict(), "profile_notes": notes}))
    return added, filled


def run_offboard(data_dir: Path, store, *, today: date, espn=None, days: int = LOOKBACK_DAYS,
                 table: dict | None = None, dry_run: bool = False) -> dict:
    """回看 `days` 天，把有完整画像的俱乐部踢完的正式比赛都写成赛后记录。只联网取 ESPN；
    football-data 用板面路径刚拉过的本地副本。"""
    import fcntl

    from nutmeg.decision.entities import load_team_alias_table
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.profile_alerts import lineup_conflicts
    from nutmeg.decision.team_load import build_index

    started = time.monotonic()
    data_dir = Path(data_dir)
    teams = profiled_teams(store.load(Team))
    report: dict = {"teams": len(teams), "matches": 0, "matched": 0, "written": 0, "filled": 0,
                    "by_league": {}, "why": {}, "unmapped": [], "conflicts": [], "seconds": 0.0}
    if not teams:
        return report
    if espn is None:
        from nutmeg.data.espn_match import EspnMatches

        espn = EspnMatches(data_dir)
    before = dict(espn.stats)
    table = load_team_alias_table() if table is None else table
    season = today.year if today.month >= 7 else today.year - 1
    ids, report["unmapped"] = espn_ids(teams, espn, table, season)
    events: dict[str, dict] = {}
    for back in range(days, -1, -1):
        for event in espn.board(today - timedelta(days=back)) or []:
            if event["completed"] and ({event["home_id"], event["away_id"]} & set(ids)):
                events[event["event_id"]] = event
    espn.prefetch(list(events))
    docs, why = [], Counter()
    for event_id in events:
        doc = espn.summary(event_id)
        if doc is None:
            why["没取到详情"] += 1
        elif not _official(doc):
            why["不是正式比赛"] += 1
        elif doc["score_90"] is None:
            why["没有 90 分钟比分"] += 1
        else:
            docs.append(doc)
    espn.prefetch([p["event_id"] for d in docs for s in ("home", "away")
                   if d["team_ids"][s] in ids and (p := d["prior"][s])])
    report["matches"], report["matched"] = len(events), len(docs)
    index = build_index(data_dir) if docs else None
    fixtures = [(d, _fixture(d, ids, teams, table, index)) for d in docs]
    fd_rows = [r for s in sorted({season_of(f.day) for _, f in fixtures})
               for r in load_fd(data_dir, s, table)]
    updates: dict[str, list[dict]] = {}
    leagues: Counter = Counter()
    for doc, fx in fixtures:
        fd = find_fd_row(fd_rows, fx.day, fx.home_id, fx.away_id)
        for side in ("home", "away"):
            team_id = ids.get(doc["team_ids"][side])
            if team_id is None:
                continue
            extra = espn_side(doc, side, espn, (fx.load.get(side) or {}).get("rest_days"))
            note = postmatch_note(fx, side, fd, extra, offboard=True)
            updates.setdefault(team_id, []).append(note)
            leagues[fx.competition] += 1
    Path(store.base).mkdir(parents=True, exist_ok=True)
    with (Path(store.base) / ".profile-writeback.lock").open("w") as handle:
        if not dry_run:
            fcntl.flock(handle, fcntl.LOCK_EX)
        report["written"], report["filled"] = _write(store, updates, dry_run=dry_run)
    report["by_league"], report["why"] = dict(leagues), dict(why)
    report["conflicts"] = [f"{t.name_zh or t.id} {c}"
                           for t in profiled_teams(store.load(Team)).values()
                           for c in lineup_conflicts(t.profile_notes, today)]
    report |= {k: espn.stats[k] - before[k] for k in ("requests", "failed", "cached")}
    report["stopped"] = espn.stats["stopped"]
    report["seconds"] = round(time.monotonic() - started, 1)
    return report
