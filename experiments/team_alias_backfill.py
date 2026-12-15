# ruff: noqa: E501  —— 报告行是长字符串
"""球队别名补表（2026-12-15，Jun「球队别名表补上」；确定性、零 LLM、不联网）。

只改两张认队用的别名表——种子 `nutmeg/data/decision_entities_seed.json` 的 `teams[].aliases`（只给库里
已有的队加别名，不建实体）与俱乐部表 `nutmeg/data/jczq_club_team_aliases.json`（体彩中文名 → API-Football
英文名，库里没有的队也能让损耗台账把中英两边接上）。不跑 `decision-entities-sync`：认队读的是种子文件本身。

提案来源（全部有比赛作证，不按名字猜）：
1. 中文名在俱乐部表里、英文名在种子里、中文名本身不在种子里 → 种子别名（表里已写明的对应关系）。
2. `team_load.bridge_names` 的两张表（同一场比赛、对手两边都认得、那天只对上一行、一名不指两键、
   有反证就丢）：`name:` 中文简称 → 种子键 → 种子别名；英文名 → 种子键 → 种子别名；英文名 → 只有中文
   简称的队 → 俱乐部表新键。
3. 写法变体（`_variants`）：和已有别名互相包含（格罗宁 / 格罗宁根），且至少一场作证——日程上候选英文名
   那天对上同一个对手，或同一场被另一个中文来源用已有写法记过。
4. 对手作锚（`_anchored`）：对手认得出、那天日程上对手只对上一个英文名，至少两场不同的比赛指向同一个；
   国家队（日程里对手全是国家队）一场就写。
5. 联立（`_paired`）：两边都认不出的联赛（澳超），候选反复收紧，最后至少两场比赛两边英文名同时对上。
防线：日程里同名两支队的英文名不写（`team_load.namesakes`）；中文来源里同一个简称指过不同的队不写
（`cn_twins`，「红星」＝法乙圣旺红星 / 贝尔格莱德红星）；女足、青年队、二队的英文名不当候选；只有一场
作证的俱乐部列「拿不准」由人定。每轮写入后再跑，直到没有新提案（上一轮接上的队给下一轮当锚）。

    uv run python experiments/team_alias_backfill.py --data /Users/jz71/Projects/Nutmeg/.nutmeg-data [--since 2026-10-15] [--apply]
"""
from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from nutmeg.data.team_aliases import load_club_team_aliases
from nutmeg.decision import team_load as tl
from nutmeg.decision.entities import load_team_alias_table, resolve_team, seed_path, slugify
from nutmeg.decision.identity import norm_team

NATIONAL_FILE = Path(__file__).resolve().parents[1] / "nutmeg" / "data" / "jczq_national_team_aliases.json"
# 女足、青年队、二队：板面上的女足队名带「女」，男足的中文简称不配这些英文名（澳超女足与男足同日同对手）
RESERVE = re.compile(r"(\s(W|U\d{2}|II|III|B)|\sWomen|\sReserves|\sYouth|\sJuniors)$")
CLUB_FILE = Path(__file__).resolve().parents[1] / "nutmeg" / "data" / "jczq_club_team_aliases.json"


def proposals(data: Path, since: str) -> dict:
    table = load_team_alias_table()
    club = load_club_team_aliases()
    club_norm = {norm_team(k): v for k, v in club.items()}
    resolve = tl.default_resolver()
    idx = tl.LoadIndex(resolve)
    raw = tl._cn_fixtures(data)
    sched = tl._schedule_rows(data)
    shared = tl.namesakes(sched)
    cn = [(idx.key(h, ha), idx.key(a, aa), w) for h, a, w, ha, aa in raw if h and a]
    en_map, cn_map = tl.bridge_names(cn, sched, resolve)
    # `name:` 键 → 中文原名（同一个键只收一种写法）
    original: dict[str, set] = defaultdict(set)
    recent: set[str] = set()
    for h, a, w, ha, aa in raw:
        for name, alias in ((h, ha), (a, aa)):
            if not name:
                continue
            original[idx.key(name, alias)].add(name)
            # 板面全称认得出的（阿贾克 / 阿贾克斯）台账本来就接得上，不算认不出（与 `idx.key` 同口径）
            if str(w) >= since and not (alias and resolve(alias)):
                recent.add(name)
    seed_ids = {row.get("team_id") for row in json.loads(seed_path().read_text(encoding="utf-8")).get("teams") or []}
    national = set(json.loads(NATIONAL_FILE.read_text(encoding="utf-8")))
    seed_add: dict[str, set] = defaultdict(set)      # team_id → 新别名
    club_add: dict[str, str] = {}
    why: dict[str, str] = {}
    skipped: list[str] = []
    for name in sorted(recent):
        if resolve_team(name, table):
            continue
        english = club_norm.get(norm_team(name))
        team_id = resolve_team(english, table) if english else None
        if team_id:
            seed_add[team_id].add(name)
    english_of = {f"name:{norm_team(v)}": v for v in club.values()}
    for key, target in cn_map.items():
        for name in original.get(key, ()):
            if not target.startswith("name:"):
                seed_add[target].add(name)
            elif target in english_of and name not in club:
                club_add[name] = english_of[target]     # 俱乐部表里已有的英文名，换个中文写法
                why[name] = "桥：中文简称与已有英文名同场"
    for english, key in en_map.items():
        if key == f"name:{norm_team(english)}":
            continue                                    # 早已是同一个键
        if english in shared:
            skipped.append(f"{english} → {key}：日程里同名两支队，不写")
            continue
        if not key.startswith("name:"):
            seed_add[key].add(english)
            continue
        names = original.get(key, set())
        if len(names) != 1:
            skipped.append(f"{english} → {key}：中文原名不唯一 {sorted(names)}")
            continue
        name = next(iter(names))
        if name in club:
            if club[name] != english:
                skipped.append(f"{name}：俱乐部表写 {club[name]}，日程对上的是 {english}，不覆盖")
            continue
        club_add[name] = english
        why[name] = "桥：英文名与中文简称同场"
    _variants(recent, club, table, resolve, raw, sched, shared, seed_add, club_add, skipped, why)
    unsure = _anchored(recent, table, resolve, raw, sched, shared, seed_add, club_add, skipped, why)
    _paired(recent, club, resolve, raw, sched, shared, club_add, unsure, why)
    for team_id in [k for k in seed_add if k not in seed_ids]:
        skipped.append(f"{'、'.join(sorted(seed_add.pop(team_id)))} → {team_id}：种子里没有这个队（国家队表或台账临时键），不写")
    nat = national_ids()
    national_add: dict[str, str] = {}
    for name in [n for n in club_add if n in national or slugify(club_add[n]) in nat
                 or _only_meets_nations(club_add[n], sched, resolve)]:
        english = club_add.pop(name)
        if name not in national:
            national_add[name] = english                 # 日程里只和国家队交手：进国家队表，不进俱乐部表
            why[name] = "国家队：日程里对手全是国家队"
    seed_add = {k: v for k, v in seed_add.items() if v}
    still = sorted(n for n in recent if not resolve(n) and n not in club_add and n not in national_add
                   and n not in unsure
                   and not any(n in v for v in seed_add.values()))
    return {"seed": seed_add, "club": club_add, "national": national_add, "why": why, "unsure": unsure, "skipped": skipped, "still": still,
            "recent": len(recent)}


def _only_meets_nations(english: str, sched: list, resolve) -> bool:
    rows = [fx for fx in sched if english in (fx.get("home"), fx.get("away"))]
    opps = [fx["away"] if fx["home"] == english else fx["home"] for fx in rows]
    keys = [resolve(o) for o in opps]
    clubs = [k for k in keys if k and not k.startswith("name:") and not tl.is_national(k)]
    return any(tl.is_national(k) for k in keys) and not clubs   # 对手有国家队、没有一支是库里的俱乐部


def national_ids() -> set[str]:
    data = json.loads(NATIONAL_FILE.read_text(encoding="utf-8"))
    return {slugify(en) for k, en in data.items() if not k.startswith("_")}


def _variants(recent, club, table, resolve, raw, sched, shared, seed_add, club_add, skipped, why) -> None:
    """中文写法不同的同一支队（格罗宁 / 格罗宁根、海港 / 上海海港）：候选只取「一个包含另一个」
    的已有别名，而且要有一场比赛作证——这个中文名在中文来源的某一场（±1 天）在日程里正好是候选英文名对上
    对手（对手的键对得上，或对手自己的候选英文名对得上），或者同一场被另一个中文来源用那个已有写法记过
    （同日 ±1、同一个对手）。只有一个候选作证才写；同名两支队的英文名不写。"""
    from datetime import timedelta

    done = set(club_add) | {n for v in seed_add.values() for n in v}

    def candidates(name: str) -> dict[str, str | None]:
        out: dict[str, str | None] = {}
        n = norm_team(name)
        if len(n) < 2:
            return out
        for key, english in club.items():
            k = norm_team(key)
            if k != n and (k in n or n in k) and min(len(k), len(n)) >= 2:
                out[english] = resolve_team(english, table)
        return out

    by_day: dict = defaultdict(list)
    for fx in sched:
        by_day[tl._date_of(fx["date"])].append(fx)
    # 同一场在两个中文来源各写一次（jc-history 写「阿贾克」、板面写「阿贾克斯」）：(日, 对手键) → 名字
    cn_seen: dict = defaultdict(set)
    for h, a, when, ha, aa in raw:
        if h and a:
            cn_seen[(when, resolve(a) or resolve(aa or "") or f"name:{norm_team(a)}")].add(h)
            cn_seen[(when, resolve(h) or resolve(ha or "") or f"name:{norm_team(h)}")].add(a)
    for name in sorted(recent):
        if resolve(name) or name in done:
            continue
        twins = cn_twins(name, raw, resolve)
        if len(twins) > 1:
            skipped.append(f"{name}：中文来源里同一个简称指不同的队（{'、'.join(sorted(twins))}），不写")
            continue
        cands = {e: t for e, t in candidates(name).items() if e not in shared}
        if not cands:
            continue
        proved: dict[str, int] = defaultdict(int)
        for h, a, when, _ha, _aa in raw:
            if name not in (h, a):
                continue
            other = a if h == name else h
            other_key = resolve(other)
            other_eng = set(candidates(other)) | ({club.get(other)} if club.get(other) else set())
            other_any = other_key or f"name:{norm_team(other)}"
            for delta in (-1, 0, 1):
                for twin in cn_seen.get((when + timedelta(days=delta), other_any), ()):
                    if twin != name and club.get(twin) in cands:
                        proved[club[twin]] += 1
                for fx in by_day.get(when + timedelta(days=delta), ()):
                    for english in cands:
                        if english not in (fx.get("home"), fx.get("away")):
                            continue
                        opp = fx["away"] if fx["home"] == english else fx["home"]
                        if (other_key and _key(resolve, opp) == other_key) or opp in other_eng:
                            proved[english] += 1
        if len(proved) == 1:
            english = next(iter(proved))
            team_id = cands[english]
            if team_id:
                seed_add[team_id].add(name)
            else:
                club_add[name] = english
                why[name] = f"写法变体：{sum(proved.values())} 场作证"
        elif len(proved) > 1:
            skipped.append(f"{name}：候选不止一个都有比赛作证 {sorted(proved)}，不写")


def _anchored(recent, table, resolve, raw, sched, shared, seed_add, club_add, skipped, why) -> dict[str, str]:
    """对手作锚（2026-12-15）：中文名 X 认不出、对手 O 认得出时，日程里 O 在 ±1 天那一场的对手就是 X 的
    候选英文名。至少两场**不同的比赛**（相隔超过 2 天）都只指向同一个英文名才写；同名两支队的英文名不写；
    只有一场作证的、或几场指向不同英文名的，列进「拿不准」由人看，不硬配。"""
    from datetime import timedelta

    done = set(club_add) | {n for v in seed_add.values() for n in v}
    by_day: dict = defaultdict(list)
    for fx in sched:
        by_day[tl._date_of(fx["date"])].append(fx)
    unsure: dict[str, str] = {}
    for name in sorted(recent):
        if resolve(name) or name in done:
            continue
        votes: dict[str, set] = defaultdict(set)
        for h, a, when, _ha, _aa in raw:
            if name not in (h, a) or not h or not a:
                continue
            other_key = resolve(a if h == name else h)
            if not other_key:                       # 俱乐部表接上的 `name:` 键也能当锚
                continue
            cands = set()
            for delta in (-1, 0, 1):
                for fx in by_day.get(when + timedelta(days=delta), ()):
                    rh, ra = _key(resolve, fx["home"]), _key(resolve, fx["away"])
                    if rh == other_key and ra != other_key:
                        cands.add(fx["away"])
                    elif ra == other_key and rh != other_key:
                        cands.add(fx["home"])
            if len(cands) == 1:
                votes[next(iter(cands))].add(when)
        votes = {e: ds for e, ds in votes.items() if e not in shared}
        if not votes:
            continue
        distinct = {e: _spread(ds) for e, ds in votes.items()}
        best = [e for e, k in distinct.items() if k >= 2]
        # 国家队：国名没有同名不同队的问题，一场作证就写（进国家队表，见 `proposals` 末尾的分流）
        if not best and len(votes) == 1 and _only_meets_nations(next(iter(votes)), sched, resolve):
            best = list(votes)
        if len(best) == 1 and len(votes) == 1:
            english = best[0]
            team_id = resolve(english)
            if team_id and not team_id.startswith("name:"):
                seed_add[team_id].add(name)
            else:
                club_add[name] = english
            why[name] = f"对手作锚：{distinct[english]} 场不同比赛"
        else:
            unsure[name] = "、".join(f"{e}（{distinct[e]} 场）" for e in sorted(votes))
    return unsure


def cn_twins(name: str, raw: list, resolve) -> dict[str, str]:
    """同一场被另一个中文来源换个写法记过的名字（日 ±1、对手同键、写法互相包含）→ 队键（认不出的用
    `name:` 写法）。键不止一个＝这个简称在中文来源里指过不同的队（「红星」：法乙圣旺红星、贝尔格莱德红星）。"""
    from datetime import timedelta

    def opp_key(n, full):
        return resolve(n) or resolve(full or "") or f"name:{norm_team(n)}"

    seen: dict = defaultdict(set)
    for h, a, when, ha, aa in raw:
        if h and a:
            seen[(when, opp_key(a, aa))].add(h)
            seen[(when, opp_key(h, ha))].add(a)
    n = norm_team(name)
    out: dict[str, set] = defaultdict(set)
    for h, a, when, ha, aa in raw:
        if name not in (h, a):
            continue
        other, full = (a, aa) if h == name else (h, ha)
        for delta in (-1, 0, 1):
            for twin in seen.get((when + timedelta(days=delta), opp_key(other, full)), ()):
                t = norm_team(twin)
                if twin != name and (n in t or t in n):
                    out[resolve(twin) or f"name:{t}"].add(twin)
    return {k: "/".join(sorted(v)) for k, v in out.items()}


def _paired(recent, club, resolve, raw, sched, shared, club_add, unsure, why) -> None:
    """两边都认不出（澳超一整个联赛都没别名，谁也当不了谁的锚）：联立着接。X 对 Y 在 d 天，日程 ±1 天
    里主客都认不出的行是候选。X 的候选英文名 E 要在 X 的场次里有「那天 E 在同一边、对手在 Y 的候选里」
    的行，允许缺一场（日程偶有漏场），反复收紧到不动。最后逐场核实：至少两场不同的比赛里，
    (E, Y 的答案) 正好是日程上的一行，英文名不撞名、一一对应，才写；其余列进「拿不准」。"""
    from datetime import timedelta

    taken = set(club.values()) | set(club_add.values())
    by_day: dict = defaultdict(set)
    for fx in sched:
        h, a = fx.get("home"), fx.get("away")
        if (h and a and not resolve(h) and not resolve(a) and h not in taken and a not in taken
                and not RESERVE.search(h) and not RESERVE.search(a)):
            by_day[tl._date_of(fx["date"])].add((h, a))
    todo = {n for n in recent if not resolve(n) and n not in club_add and "女" not in n}
    first, last = min(by_day), max(by_day)               # 日程按日累计的范围外没法作证，不算
    games = sorted({(h, a, w) for h, a, w, _ha, _aa in raw if h in todo and a in todo
                    and first + timedelta(days=1) <= w <= last - timedelta(days=1)})

    def rows(when):
        return {r for d in (-1, 0, 1) for r in by_day.get(when + timedelta(days=d), ())}

    mine: dict[str, list] = defaultdict(list)          # 名字 → [(对手, 日, 我是主=0/客=1)]
    for h, a, w in games:
        mine[h].append((a, w, 0))
        mine[a].append((h, w, 1))
    every = None
    cand: dict[str, set | None] = {n: every for n in mine}   # None = 还没收紧（全部）
    for _ in range(20):
        changed = False
        for name, plays in mine.items():
            support: dict[str, set] = defaultdict(set)
            for opp, w, side in plays:
                for r in rows(w):
                    other = r[1 - side]
                    if cand[opp] is None or other in cand[opp]:
                        support[r[side]].add(w)
            need = max(2, _spread({w for _o, w, _s in plays}) - 1)
            keep = {e for e, ds in support.items() if _spread(ds) >= need}
            if cand[name] is None or keep != cand[name]:
                cand[name], changed = keep, True
        if not changed:
            break
    answer = {n: next(iter(c)) for n, c in cand.items() if c is not None and len(c) == 1}
    owners: dict[str, list] = defaultdict(list)
    for name, english in answer.items():
        owners[english].append(name)
    for name, c in sorted(cand.items()):
        if c is not None and 1 < len(c) <= 3:
            unsure.setdefault(name, "联立后仍有几个候选：" + "、".join(sorted(c)))
    for name, english in sorted(answer.items()):
        proved = {w for opp, w, side in mine[name] if opp in answer
                  and ((english, answer[opp]) if side == 0 else (answer[opp], english)) in rows(w)}
        n_games = _spread(proved)
        if english in shared or len(owners[english]) > 1 or n_games < 2:
            unsure.setdefault(name, f"{english}（联立核实 {n_games} 场）")
            continue
        club_add[name] = english
        unsure.pop(name, None)
        why[name] = f"联立：{n_games} 场不同比赛两边同时对上"


def _key(resolve, english: str) -> str:
    """日程英文名的队键：认不出的落 `name:` + 归一名（台账同一口径；俱乐部表的中文名也解析到这个键）。"""
    return resolve(english) or f"name:{norm_team(english)}"


def _spread(days: set) -> int:
    """相隔超过 2 天才算不同的比赛（同一场在中文来源里常有前后一天的两行）。"""
    out, last = 0, None
    for d in sorted(days):
        if last is None or (d - last).days > 2:
            out += 1
            last = d
    return out


def apply(got: dict) -> list[str]:
    lines = []
    path = seed_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    by_id = {row.get("team_id"): row for row in data.get("teams") or []}
    for team_id, names in sorted(got["seed"].items()):
        row = by_id.get(team_id)
        if row is None:
            lines.append(f"跳过 {team_id}（种子无此队）")
            continue
        have = {norm_team(x) for x in [row.get("name_zh"), row.get("name_en"), *(row.get("aliases") or [])] if x}
        for name in sorted(names):
            if norm_team(name) not in have:
                row.setdefault("aliases", []).append(name)
                have.add(norm_team(name))
                lines.append(f"种子 + {name} → {team_id}")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    table = json.loads(CLUB_FILE.read_text(encoding="utf-8"))
    for name, english in sorted(got["club"].items()):
        if name not in table:
            table[name] = english
            lines.append(f"俱乐部表 + {name} → {english}")
    CLUB_FILE.write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
    if got["national"]:
        table = json.loads(NATIONAL_FILE.read_text(encoding="utf-8"))
        for name, english in sorted(got["national"].items()):
            if name not in table:
                table[name] = english
                lines.append(f"国家队表 + {name} → {english}")
        NATIONAL_FILE.write_text(json.dumps(table, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/Users/jz71/Projects/Nutmeg/.nutmeg-data")
    ap.add_argument("--since", default="2026-10-15")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    got = proposals(Path(args.data), args.since)
    print(f"{args.since} 起中文来源队名 {got['recent']} 个")
    print(f"种子别名提案 {sum(len(v) for v in got['seed'].values())} 条（{len(got['seed'])} 队）：")
    for team_id, names in sorted(got["seed"].items()):
        print(f"  {team_id}: {'、'.join(sorted(names))}")
    print(f"俱乐部表提案 {len(got['club'])} 条：")
    for name, english in sorted(got["club"].items()):
        print(f"  {name} → {english}（{got['why'].get(name, '')}）")
    print(f"国家队表提案 {len(got['national'])} 条：{'、'.join(f'{k} → {v}' for k, v in sorted(got['national'].items()))}")
    print(f"拿不准（只有一场作证或几场指向不同英文名，不写）{len(got['unsure'])} 个：")
    for name, text in sorted(got["unsure"].items()):
        print(f"  {name}：{text}")
    print(f"没写的 {len(got['skipped'])} 条：")
    for line in got["skipped"]:
        print(f"  {line}")
    print(f"仍认不出（中英两边都没有、也没有一场比赛能作证）{len(got['still'])} 个：{'、'.join(got['still'])}")
    if args.apply:
        for line in apply(got):
            print(line)


if __name__ == "__main__":
    main()
