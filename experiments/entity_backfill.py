# ruff: noqa: E501  —— 报告行是长字符串
"""建库里没有的队：清单与种子行（2026-12-15，Jun「先修同步再建那些队」；确定性、零 LLM、不联网）。

范围：`--since` 起足彩期次、体彩板面、jc-history 上出现过、台账认得出（俱乐部表接上 API-Football 英文名，
`team_load.default_resolver` 给 `name:<英文名>`）、但种子 / 画像库里没有实体的俱乐部。国家队单独列（认得出、
库里没有的国家队 id），不在这次建的范围。

每支队给：中文名（板面全称优先）、英文名（日程写法）、建议 team_id（`<国别前缀>-<英文名 slug>`，与种子现有
写法同）、所属联赛、作证的比赛（中文来源一场 ↔ 日程同一场，±1 天、对手对得上）。所属联赛先看中文来源的赛事名
（体彩 leagueAbbName、足彩 competition，跳过洲际与杯赛）；只见过洲际赛的队退到日程联赛名（名字唯一的直接对，
重名的按队写明依据）。种子里没有的联赛列进「联赛缺」，`--write-seed` 时一并只写身份字段。新实体只写身份字段——
id、中英文名、别名、competition_ids——画像留空。

不建：日程里同名两支队的英文名（`team_load.namesakes`）；国内联赛定不下来的；中文来源里同一个简称指过不同的队
（`team_alias_backfill.cn_twins`）；找不到同场作证的。任何名字已能解析到种子实体的，列进「补别名」，不建新实体。

    uv run python experiments/entity_backfill.py --data /Users/jz71/Projects/Nutmeg/.nutmeg-data [--since 2026-10-15] [--out rows.json] [--write-seed]

`--write-seed` 把新行追加进种子文件（只追加，不动现有行）；之后用 `decision-entities-sync` 进库（先 `--dry-run`）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import team_alias_backfill as tab  # noqa: E402

from nutmeg.data.sporttery_board import flatten  # noqa: E402
from nutmeg.data.team_aliases import load_club_team_aliases  # noqa: E402
from nutmeg.decision import team_load as tl  # noqa: E402
from nutmeg.decision.entities import (  # noqa: E402
    load_league_alias_table,
    load_team_alias_table,
    resolve_league,
    seed_path,
    slugify,
)
from nutmeg.decision.files import read_json  # noqa: E402
from nutmeg.decision.identity import norm_team  # noqa: E402

# 中文来源只见过洲际赛的队（欧冠、亚冠……），国内联赛退到 API-Football 日程的联赛名：名字全球唯一的直接对，
# 重名的（Bundesliga 德 / 奥、Premier League 亚美尼亚 / 哈萨克、Super League 中 / 马来……）按队给国别，
# 依据写在后面（城市名或队名自带国别）。值同 CN_LEAGUES。
SCHED_LEAGUES = {
    "Super League 1": ("gre-super-league", "希腊超", "Greek Super League 1", "Greece"),
    "Jupiler Pro League": ("bel-pro-league", "比甲", "Jupiler Pro League", "Belgium"),
    "Süper Lig": ("tur-super-lig", "土超", "Süper Lig", "Turkey"),
    "HNL": ("cro-hnl", "克亚甲", "HNL", "Croatia"),
    "Czech Liga": ("cze-first-league", "捷甲", "Czech Liga", "Czech Republic"),
    "Ekstraklasa": ("pol-ekstraklasa", "波兰超", "Ekstraklasa", "Poland"),
    "NB I": ("hun-nb-i", "匈甲", "NB I", "Hungary"),
    "Liga I": ("rou-liga-i", "罗甲", "Liga I", "Romania"),
    "Thai League 1": ("tha-thai-league-1", "泰超", "Thai League 1", "Thailand"),
    "K League 1": ("kor-kleague1", "韩职K1", "K League 1", "South Korea"),
    "Liga MX": ("mex-liga-mx", "墨超", "Liga MX", "Mexico"),
    "Liga Profesional Argentina": ("arg-liga-profesional", "阿甲", "Liga Profesional Argentina", "Argentina"),
    "Segunda Liga": ("por-segunda", "葡甲", "Liga Portugal 2", "Portugal"),
}
TEAM_LEAGUE = {   # 英文名 → (日程联赛名, league 元组, 依据)
    "Lask Linz": ("Bundesliga", ("aut-bundesliga", "奥甲", "Austrian Bundesliga", "Austria"), "林茨在奥地利"),
    "Red Bull Salzburg": ("Bundesliga", ("aut-bundesliga", "奥甲", "Austrian Bundesliga", "Austria"), "萨尔茨堡在奥地利"),
    "Sturm Graz": ("Bundesliga", ("aut-bundesliga", "奥甲", "Austrian Bundesliga", "Austria"), "格拉茨在奥地利"),
    "Celtic": ("Premiership", ("sco-premiership", "苏超", "Scottish Premiership", "Scotland"), "格拉斯哥凯尔特人"),
    "Omonia Nicosia": ("1. Division", ("cyp-first-division", "塞浦路斯甲", "Cypriot First Division", "Cyprus"), "尼科西亚在塞浦路斯"),
    "Pafos": ("1. Division", ("cyp-first-division", "塞浦路斯甲", "Cypriot First Division", "Cyprus"), "帕福斯在塞浦路斯"),
    "Levski Sofia": ("First League", ("bul-first-league", "保超", "Bulgarian First League", "Bulgaria"), "索非亚在保加利亚"),
    "Slovan Bratislava": ("Super Liga", ("svk-super-liga", "斯洛伐克超", "Slovak Super Liga", "Slovakia"), "布拉迪斯拉发在斯洛伐克（日程 Super Liga 塞尔维亚也用）"),
    "Ararat-Armenia": ("Premier League", ("arm-premier-league", "亚美尼亚超", "Armenian Premier League", "Armenia"), "队名带 Armenia"),
    "Kairat Almaty": ("Premier League", ("kaz-premier-league", "哈萨克超", "Kazakhstan Premier League", "Kazakhstan"), "阿拉木图在哈萨克斯坦"),
    "Beijing Guoan": ("Super League", ("chn-super-league", "中超", "Chinese Super League", "China"), "北京"),
    "SHANGHAI SIPG": ("Super League", ("chn-super-league", "中超", "Chinese Super League", "China"), "上海"),
    "Shanghai Shenhua": ("Super League", ("chn-super-league", "中超", "Chinese Super League", "China"), "上海"),
    "Johor Darul Takzim FC": ("Super League", ("mys-super-league", "马来超", "Malaysia Super League", "Malaysia"), "柔佛在马来西亚"),
}

# 中文来源的赛事名里不算国内联赛的（洲际、杯赛）——挑「所属联赛」时跳过
CN_NOT_LEAGUE = re.compile(r"欧冠|欧罗巴|欧联|欧协联|欧会|亚冠|解放者|南球|杯|国际|友谊|世俱|洲际")

# 种子里没有的联赛：中文赛事名 → (建议 league_id, 中文名, 英文名, 国别)；国别前缀取 league_id 的前三个字母。
# 只收这次清单里出现的；种子里有的联赛走 `resolve_league`。
CN_LEAGUES = {
    "澳超": ("aus-a-league", "澳超", "A-League", "Australia"),
    "希腊超": ("gre-super-league", "希腊超", "Greek Super League 1", "Greece"),
    "希超": ("gre-super-league", "希腊超", "Greek Super League 1", "Greece"),
    "泰超": ("tha-thai-league-1", "泰超", "Thai League 1", "Thailand"),
    "马来超": ("mys-super-league", "马来超", "Malaysia Super League", "Malaysia"),
    "墨超": ("mex-liga-mx", "墨超", "Liga MX", "Mexico"),
    "捷甲": ("cze-first-league", "捷甲", "Czech Liga", "Czech Republic"),
    "土超": ("tur-super-lig", "土超", "Süper Lig", "Turkey"),
    "奥甲": ("aut-bundesliga", "奥甲", "Austrian Bundesliga", "Austria"),
    "比甲": ("bel-pro-league", "比甲", "Jupiler Pro League", "Belgium"),
    "苏超": ("sco-premiership", "苏超", "Scottish Premiership", "Scotland"),
    "丹超": ("den-superliga", "丹超", "Danish Superliga", "Denmark"),
    "中超": ("chn-super-league", "中超", "Chinese Super League", "China"),
    "英甲": ("eng-league-one", "英甲", "EFL League One", "England"),
    "韩职": ("kor-kleague1", "韩职K1", "K League 1", "South Korea"),
    "瑞典超": ("swe-allsvenskan", "瑞超", "Allsvenskan", "Sweden"),
    "美职联": ("usa-mls", "美职", "Major League Soccer", "USA"),
}

def recent_names(data: Path, since: str) -> dict[str, set[str]]:
    """中文简称 → 见过的全称（板面 homeTeamAllName），只收 `since` 起的足彩期次、体彩板面、jc-history。"""
    out: dict[str, set[str]] = defaultdict(set)
    for h, a, w, ha, aa in tl._cn_fixtures(data):
        if str(w) < since:
            continue
        for name, full in ((h, ha), (a, aa)):
            if name:
                out[name].add(full or "")
    return out


def cn_leagues(data: Path, since: str) -> dict[str, Counter]:
    """中文简称 → 中文赛事名计数（体彩板面 leagueAbbName、足彩期次 competition；jc-history 没有赛事名）。"""
    got: dict[str, Counter] = defaultdict(Counter)
    for path in sorted((data / "jczq" / "daily").glob("*/sporttery_markets.json")):
        doc = read_json(path, {}) or {}
        for raw in flatten(doc.get("value", doc) if isinstance(doc, dict) else {}):
            if str(raw.get("matchDate") or "") < since or not raw.get("leagueAbbName"):
                continue
            for side in ("homeTeamAbbName", "awayTeamAbbName"):
                if raw.get(side):
                    got[raw[side]][raw["leagueAbbName"]] += 1
    for path in sorted((data / "zucai").glob("*-issue.json")):
        for m in (read_json(path, {}) or {}).get("matches") or []:
            if str(m.get("kickoff_bj") or m.get("match_date") or "")[:10] < since or not m.get("competition"):
                continue
            for side in ("home_team", "away_team"):
                if m.get(side):
                    got[m[side]][m["competition"]] += 1
    return got


def board_full_names(data: Path) -> dict[str, Counter]:
    got: dict[str, Counter] = defaultdict(Counter)
    for path in sorted((data / "jczq" / "daily").glob("*/sporttery_markets.json")):
        doc = read_json(path, {}) or {}
        for raw in flatten(doc.get("value", doc) if isinstance(doc, dict) else {}):
            for abbr, full in (("homeTeamAbbName", "homeTeamAllName"), ("awayTeamAbbName", "awayTeamAllName")):
                if raw.get(abbr) and raw.get(full):
                    got[raw[abbr]][raw[full]] += 1
    return got


def build(data: Path, since: str) -> dict:
    leagues_table = load_league_alias_table()
    club = load_club_team_aliases()
    resolve = tl.default_resolver()
    raw = tl._cn_fixtures(data)
    sched = tl._schedule_rows(data)
    shared = tl.namesakes(sched)
    seed = json.loads(seed_path().read_text(encoding="utf-8"))
    seed_ids = {t["team_id"] for t in seed["teams"]}
    seed_league_ids = {lg["league_id"] for lg in seed["leagues"]}
    alias_table = load_team_alias_table()
    cn_by_name = cn_leagues(data, since)
    full_names = board_full_names(data)
    by_day: dict = defaultdict(list)
    for fx in sched:
        by_day[tl._date_of(fx["date"])].append(fx)

    groups: dict[str, set[str]] = defaultdict(set)      # 英文名 → 中文名
    nationals: dict[str, set[str]] = defaultdict(set)
    unresolved = []
    for name, fulls in sorted(recent_names(data, since).items()):
        key = resolve(name) or next((resolve(f) for f in fulls if f and resolve(f)), None)
        if not key:
            unresolved.append(name)
            continue
        if not key.startswith("name:"):
            if key not in seed_ids and tl.is_national(key):
                nationals[key].add(name)
            continue
        english = club.get(name) or next((club.get(f) for f in fulls if club.get(f)), None)
        if english is None:
            continue
        groups[english].add(name)

    rows, skipped, missing_leagues, alias_only = [], [], {}, []
    for english, names in sorted(groups.items()):
        if english in shared:
            skipped.append((english, sorted(names), "日程里同名两支队，按名字分不开"))
            continue
        twins = {k for n in names for k in tab.cn_twins(n, raw, resolve)}
        twins.discard(f"name:{norm_team(english)}")
        if any(not k.startswith("name:") for k in twins):
            skipped.append((english, sorted(names), f"中文来源里这个简称也指过 {sorted(twins)}"))
            continue
        seen = Counter()
        for n in names:
            seen.update(cn_by_name.get(n, {}))
        domestic = Counter({k: v for k, v in seen.items() if not CN_NOT_LEAGUE.search(k)})
        league_name = domestic.most_common(1)[0][0] if domestic else ""
        league_id = resolve_league(league_name, leagues_table) if league_name else None
        guess = CN_LEAGUES.get(league_name)
        if league_id is None and guess:
            league_id = guess[0]
        basis = f"中文来源「{league_name}」" if league_id else ""
        if not league_id:
            sched_league = Counter(fx.get("league") for fx in sched if english in (fx.get("home"), fx.get("away")))
            top = next((name for name, _ in sched_league.most_common() if name in SCHED_LEAGUES), None)
            fixed = TEAM_LEAGUE.get(english)
            if fixed and sched_league.get(fixed[0]):
                guess, basis = fixed[1], f"日程「{fixed[0]}」×{sched_league[fixed[0]]}，重名联赛按队定国别：{fixed[2]}"
            elif top:
                guess, basis = SCHED_LEAGUES[top], f"日程「{top}」×{sched_league[top]}（联赛名唯一）"
            else:
                guess = None
            if guess:
                league_id = resolve_league(guess[1], leagues_table) or guess[0]
                league_name = guess[1]
        if not league_id or league_id.split("-")[0] in {"uefa", "conmebol", "intl"}:
            skipped.append((english, sorted(names), f"国内联赛定不下来（中文来源赛事 {dict(seen)}）"))
            continue
        prefix = league_id.split("-")[0]
        team_id = f"{prefix}-{slugify(english)}"
        fulls_all = {f for n in names for f in full_names.get(n, {})}
        known = {alias_table[norm_team(x)] for x in {*names, *fulls_all, english} if norm_team(x) in alias_table}
        if known:
            alias_only.append((english, sorted(names | fulls_all), sorted(known)))
            continue
        if team_id in seed_ids:
            skipped.append((english, sorted(names), f"{team_id} 种子里已有（别名没接上？）"))
            continue
        fulls = Counter()
        for n in names:
            fulls.update(full_names.get(n, {}))
        name_zh = fulls.most_common(1)[0][0] if fulls else max(names, key=len)
        proof = _proof(names, english, raw, by_day, resolve)
        if proof is None:
            skipped.append((english, sorted(names), f"没找到同场作证（建议 {team_id}，{league_id}）——先不建"))
            continue
        aliases = sorted({*names, *fulls} - {name_zh}, key=lambda x: (len(x), x)) + [english]
        rows.append({"team_id": team_id, "name_zh": name_zh, "name_en": english,
                     "aliases": aliases, "competition_ids": [league_id], "profile_notes": [],
                     "_league_name": league_name, "_basis": basis, "_proof": proof})
        if league_id not in seed_league_ids:
            missing_leagues.setdefault(league_id, {"name_zh": guess[1], "name_en": guess[2],
                                                   "country": guess[3], "teams": []})["teams"].append(english)
    return {"rows": rows, "skipped": skipped, "missing_leagues": missing_leagues,
            "alias_only": alias_only, "nationals": {k: sorted(v) for k, v in sorted(nationals.items())}, "unresolved": unresolved}


def _proof(names, english, raw, by_day, resolve) -> str | None:
    """一场中文来源的比赛 ↔ 日程同一场（±1 天、对手对得上）；找不到返回 None（不建）。"""
    for h, a, when, _ha, _aa in sorted(raw, key=lambda r: r[2], reverse=True):
        if h not in names and a not in names:
            continue
        other = a if h in names else h
        okey = resolve(other)
        for delta in (0, -1, 1):
            for fx in by_day.get(when + timedelta(days=delta), ()):
                if english in (fx["home"], fx["away"]):
                    opp = fx["away"] if fx["home"] == english else fx["home"]
                    if okey and (resolve(opp) or f"name:{norm_team(opp)}") == okey:
                        return f"{when} {h} 对 {a} ↔ {fx['date']} {fx['home']} 对 {fx['away']}（{fx.get('league')}）"
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/Users/jz71/Projects/Nutmeg/.nutmeg-data")
    ap.add_argument("--since", default="2026-10-15")
    ap.add_argument("--out")
    ap.add_argument("--write-seed", action="store_true")
    args = ap.parse_args()
    got = build(Path(args.data), args.since)
    print(f"要建的队 {len(got['rows'])} 支：")
    for r in got["rows"]:
        print(f"  {r['team_id']} | {r['name_zh']} | {r['name_en']} | {r['competition_ids'][0]}（{r['_basis']}）| 别名 {'、'.join(r['aliases'])} | {r['_proof']}")
    print(f"联赛实体也缺的 {len(got['missing_leagues'])} 个：")
    for lid, lg in sorted(got["missing_leagues"].items()):
        print(f"  {lid}（{lg['name_zh']} / {lg['name_en']} / {lg['country']}）：{'、'.join(lg['teams'])}")
    print(f"不建 {len(got['skipped'])} 支：")
    for english, names, why in got["skipped"]:
        print(f"  {english}（{'、'.join(names)}）：{why}")
    print(f"种子里其实有、只是别名没接上的 {len(got['alias_only'])} 支（补别名，不建）：")
    for english, names, ids in got["alias_only"]:
        print(f"  {english}（{'、'.join(names)}）→ {'、'.join(ids)}")
    print(f"认得出、库里没有的国家队 {len(got['nationals'])} 个（不在这次范围）：" + "、".join(f"{k}（{'/'.join(v)}）" for k, v in got["nationals"].items()))
    if args.out:
        Path(args.out).write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.write_seed:
        path = seed_path()
        data = json.loads(path.read_text(encoding="utf-8"))
        have = {t["team_id"] for t in data["teams"]}
        new = [{k: v for k, v in r.items() if not k.startswith("_")} for r in got["rows"] if r["team_id"] not in have]
        data["teams"] += new
        have_lg = {lg["league_id"] for lg in data["leagues"]}
        new_lg = [{"league_id": lid, "name_zh": lg["name_zh"], "name_en": lg["name_en"], "country": lg["country"],
                   "season": "", "aliases": [], "profile_notes": []}
                  for lid, lg in sorted(got["missing_leagues"].items()) if lid not in have_lg]
        data["leagues"] += new_lg
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"种子追加 {len(new)} 队、{len(new_lg)} 个联赛（只写身份字段，画像留空）")


if __name__ == "__main__":
    main()
