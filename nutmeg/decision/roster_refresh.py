"""按 ESPN 本季联赛名单给球队写带日期的中轴、防线笔记（2026-12-19）。

出生事故：季前种子（2026-08-20）按**上季**出场数写的 `squad_spine_2026_27` /
`defence_profile_2026_27` 四个月不带日期进研究提示与前提卡；勒沃库森的中轴条一直列着本季只首发
1 次的安德里希，法兰克福的列着已离队的采特雷尔、特阿特，26187 场 7 因此把轮换后腰当成中轴洞。
当天手工按同一口径给 26187、26188 的 54 支队写了取代笔记；本模块把那一步变成命令。

只写事实、不下判断：
- 数据＝ESPN 本季**联赛**名单统计（不含杯赛、欧战）；首发＝出场−替补登场；「轮数」取队内最多
  出场数（近似已赛轮数）。
- 新笔记 `squad_spine_<日>`（全部位置）、`defence_profile_<日>`（门将与后卫）：先写上一条同族
  笔记里点名、但本季首发不到四成或没出场的人，再写本季名单里已经没有的人，最后写本季首发七成
  以上的人（前提卡截到 170 字，最要紧的放前面）；`supersedes` 点名上一条。同族更新的常设笔记
  本来就会取代旧的（`profile_notes._SINGLE_VALUED`），显式标记是留痕。
- 上一条同族笔记写于 `MIN_AGE_DAYS` 天之内的不动（研究或人刚核过的，不拿统计覆盖）。
- 落库走 `entities.add_profile_note`（与 `decision-profile --add-note` 同一入口）：旧条留库、
  标被取代、可恢复。不接定时任务；回灌种子文件要另给 `--export-seed`。
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from datetime import date

ROSTER_URL = ("https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team}"
              "/roster?season={season}")
REGULAR_SHARE = 0.7
"""本季首发占轮数的比例 ≥ 这个数＝常首发。"""
FEW_SHARE = 0.4
"""上一条笔记点名的人，本季首发占轮数的比例 < 这个数＝首发少。"""
MIN_AGE_DAYS = 14
"""上一条同族笔记写于这么多天之内的不覆盖。"""
FAMILIES: dict[str, tuple[str, tuple[str, ...] | None]] = {
    "squad_spine": ("中轴", None),
    "defence_profile": ("防线", ("G", "D")),
}
LEAGUE_ZH = {"eng.1": "英超", "eng.2": "英冠", "ger.1": "德甲", "ger.2": "德乙", "ita.1": "意甲",
             "ita.2": "意乙", "esp.1": "西甲", "esp.2": "西乙", "fra.1": "法甲", "fra.2": "法乙",
             "ned.1": "荷甲", "por.1": "葡超"}
ESPN_TEAMS: dict[str, tuple[str, str, str]] = {
    "eng-aston-villa": ("eng.1", "362", "eng.1"),
    "eng-brentford": ("eng.1", "337", "eng.1"),
    "eng-brighton": ("eng.1", "331", "eng.1"),
    "eng-chelsea": ("eng.1", "363", "eng.1"),
    "eng-ipswich-town": ("eng.1", "373", "eng.2"),
    "eng-newcastle-united": ("eng.1", "361", "eng.1"),
}
"""季前笔记的证据不是 ESPN 名单网址、认不出球队 id 的队（2026-12-22，按 ESPN 英超 / 英冠名单核过）：
team_id → (2026-27 联赛, ESPN 球队 id, 2025-26 联赛)。笔记里有网址时以笔记为准；换季要改联赛。"""
_REF = re.compile(r"sports/soccer/([a-z]{3}\.\d)/teams/(\d+)/roster\?season=(\d{4})")


def espn_ref(notes: list[dict] | None, season: int) -> tuple[str, str] | None:
    """从笔记证据里的 ESPN 名单网址认出 (联赛, 球队 id)：优先本季的，没有就用任一季的。"""
    found: dict[int, tuple[str, str]] = {}
    for note in notes or []:
        for league, team, year in _REF.findall(str(note.get("evidence") or "")):
            found.setdefault(int(year), (league, team))
    return found.get(season) or (found[max(found)] if found else None)


def previous_ref(notes: list[dict] | None, season: int) -> tuple[str, str] | None:
    """上季名单的 (联赛, 球队 id)（升班马在下级联赛）；没有返回 None。"""
    for note in notes or []:
        for league, team, year in _REF.findall(str(note.get("evidence") or "")):
            if int(year) == season - 1:
                return league, team
    return None


def fetch_roster(league: str, team: str, season: int, *, timeout: float = 25.0) -> dict:
    request = urllib.request.Request(ROSTER_URL.format(league=league, team=team, season=season),
                                     headers={"User-Agent": "nutmeg-roster-refresh"})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 固定域名
        return json.loads(response.read().decode("utf-8"))


def _stats(athlete: dict) -> dict:
    out: dict = {}
    for category in (athlete.get("statistics") or {}).get("splits", {}).get("categories", []):
        for stat in category.get("stats") or []:
            out[stat.get("name")] = stat.get("value")
    return out


def roster_rows(doc: dict) -> list[dict]:
    rows = []
    for athlete in doc.get("athletes") or []:
        stats = _stats(athlete)
        apps = int(stats.get("appearances") or 0)
        subs = int(stats.get("subIns") or 0)
        rows.append({"name": athlete.get("fullName") or athlete.get("displayName") or "",
                     "last": athlete.get("lastName") or "",
                     "pos": (athlete.get("position") or {}).get("abbreviation", ""),
                     "apps": apps, "starts": apps - subs})
    return rows


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def mentioned(text: str, row: dict) -> bool:
    """笔记正文里点没点这个人：全名，或至少 4 个字母的姓（去重音、不分大小写、整词）。"""
    folded = _fold(text)
    full, last = _fold(row["name"]), _fold(row["last"])
    if full and full in folded:
        return True
    pattern = rf"(?<![a-z]){re.escape(last)}(?![a-z])"
    return len(last) >= 4 and re.search(pattern, folded) is not None


def _fmt(row: dict) -> str:
    return f"{row['name']}（{row['pos']}，首发 {row['starts']}/出场 {row['apps']}）"


def build_note(family: str, prior: dict | None, rows: list[dict], previous: list[dict], *,
               league: str, today: date, url: str) -> dict:
    """一族一条新笔记（不写库）。`prior`＝本族当前生效的笔记（可为 None）。"""
    label, positions = FAMILIES[family]
    games = max([r["apps"] for r in rows] or [0])
    regulars = [r for r in sorted(rows, key=lambda r: (-r["starts"], r["name"]))
                if games and r["starts"] >= REGULAR_SHARE * games
                and (positions is None or r["pos"] in positions)]
    prior_text = str((prior or {}).get("note") or "")
    few = [r for r in rows if prior_text and mentioned(prior_text, r)
           and (r["apps"] == 0 or r["starts"] < FEW_SHARE * games)]
    current = {_fold(r["name"]) for r in rows}
    gone = [r for r in previous if prior_text and _fold(r["name"]) not in current
            and mentioned(prior_text, r)]
    scope = "门将与后卫" if positions else "全部位置"
    head = (f"本季联赛实际{label}（ESPN {LEAGUE_ZH.get(league, league)}本季联赛名单，截至 {today}；"
            "线索不是结论）：")
    if prior:
        head += (f"上一条 {prior.get('key')}（写于 {prior.get('at')}）列了但首发不到四成或没出场："
                 + ("、".join(_fmt(r) for r in few) or "无")
                 + "；上一条提到、本季名单里没有（离队或外租）："
                 + ("、".join(r["name"] for r in gone) or "无") + "；")
    text = (head + f"本季首发七成以上（{scope}）：" + ("、".join(_fmt(r) for r in regulars) or "无")
            + f"。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 {games} 轮；"
            "伤停、轮换、冬窗变化以本场最新消息为准")
    note = {"key": f"{family}_{today:%Y_%m_%d}", "note": text,
            "evidence": f"{url} ｜ appearances、subIns 逐人（{today} 取）", "at": str(today)}
    if prior:
        note["supersedes"] = [str(prior.get("key"))]
    return note


def plan_team(team, *, today: date, season: int, fetch=fetch_roster) -> dict:
    """一支队的刷新计划（不写库）：{"team_id", "notes": [...], "skipped": [理由...]}。"""
    from nutmeg.decision.profile_notes import assess_notes

    notes = list(getattr(team, "profile_notes", None) or [])
    out: dict = {"team_id": team.id, "notes": [], "skipped": []}
    listed = ESPN_TEAMS.get(team.id)
    ref = espn_ref(notes, season) or (listed[:2] if listed else None)
    if ref is None:
        out["skipped"].append("笔记证据里没有 ESPN 名单网址，对照表里也没有，认不出 ESPN 球队 id")
        return out
    try:
        rows = roster_rows(fetch(ref[0], ref[1], season))
        prev_ref = previous_ref(notes, season) or ((listed[2], listed[1]) if listed else ref)
        previous = roster_rows(fetch(prev_ref[0], prev_ref[1], season - 1))
    except Exception as exc:  # noqa: BLE001  取数失败只跳过这队
        out["skipped"].append(f"ESPN 取数失败：{exc}")
        return out
    if not rows:
        out["skipped"].append("ESPN 本季名单为空")
        return out
    current = {r.family: r for r in assess_notes(notes, today) if r.current}
    url = ROSTER_URL.format(league=ref[0], team=ref[1], season=season)
    for family in FAMILIES:
        prior = current.get(family)
        if prior is not None and prior.as_of is not None \
                and (today - prior.as_of).days < MIN_AGE_DAYS:
            out["skipped"].append(f"{family}：现行笔记 {prior.note.get('key')} 写于 "
                                  f"{prior.as_of}，不到 {MIN_AGE_DAYS} 天，不覆盖")
            continue
        out["notes"].append(build_note(family, prior.note if prior else None, rows, previous,
                                       league=ref[0], today=today, url=url))
    return out


def apply_plan(store, plan: dict) -> list[str]:
    """按计划落库（`add_profile_note`，与 `decision-profile --add-note` 同一入口）。"""
    from nutmeg.decision.entities import add_profile_note

    return [add_profile_note(store, team_id=plan["team_id"], key=n["key"], note=n["note"],
                             evidence=n["evidence"], at=n["at"],
                             supersedes=n.get("supersedes") or ())
            for n in plan["notes"]]
