"""实体解析(策展式)+ 实体种子——队名/联赛名 → 稳定 *_id(实体层提案 §P2/§P3)。

别名来源(政策即数据,DRY 不新建第三个文件):
- jczq_national_team_aliases.json(复用): 中文名 → API-Football 英文名;id=slugify(英文)。
- decision_entities_seed.json: 策展 Team/League;aliases+name_zh+name_en 自动进表。
未命中 → None(调用方记 log,*_id=null 照常入库)。绝不模糊匹配、绝不自动造对象
——防几百支无知识球队污染 store;Team/League 只为"我们对它有知识"的实体而生。
"""
from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path

from nutmeg.decision.identity import norm_team
from nutmeg.decision.ontology import League, Team
from nutmeg.decision.store import writes

_ENTITIES_RESOURCE = "decision_entities_seed.json"
_NATIONAL_RESOURCE = "jczq_national_team_aliases.json"


def slugify(name: str) -> str:
    """稳定 id 片段:casefold + 非词字符折叠成 '-'。重音保留(对齐 API-Football 拼写)。"""
    return re.sub(r"[\W_]+", "-", (name or "").casefold(), flags=re.UNICODE).strip("-")


def _load_resource(resource: str) -> dict:
    return json.loads(
        resources.files("nutmeg.data").joinpath(resource).read_text(encoding="utf-8")
    )


def load_seed_entities() -> tuple[list[Team], list[League]]:
    data = _load_resource(_ENTITIES_RESOURCE)
    teams = [Team.from_dict(t) for t in data.get("teams") or []]
    leagues = [League.from_dict(lg) for lg in data.get("leagues") or []]
    return teams, leagues


def load_team_alias_table() -> dict[str, str]:
    """{norm_team(alias): team_id}。国家队表 ⊕ 种子实体,种子优先(setdefault 序)。"""
    table: dict[str, str] = {}
    teams, _ = load_seed_entities()
    for t in teams:
        for alias in [t.name_zh, t.name_en, *t.aliases]:
            if alias:
                table.setdefault(norm_team(alias), t.team_id)
    for zh, en in _load_resource(_NATIONAL_RESOURCE).items():
        if zh.startswith("_"):
            continue                                 # "_comment" 注释键
        table.setdefault(norm_team(zh), slugify(en))
        table.setdefault(norm_team(en), slugify(en))
    return table


def load_league_alias_table() -> dict[str, str]:
    table: dict[str, str] = {}
    _, leagues = load_seed_entities()
    for lg in leagues:
        for alias in [lg.name_zh, lg.name_en, *lg.aliases]:
            if alias:
                table.setdefault(norm_team(alias), lg.league_id)
    return table


def resolve_team(name: str, table: dict[str, str]) -> str | None:
    return table.get(norm_team(name)) if name else None


def resolve_league(name: str, table: dict[str, str]) -> str | None:
    return table.get(norm_team(name)) if name else None


PAIR_BY_TEAM_FROM = "2026-12-28"
"""这一天（北京开球日）起，样本表把同一场的两种译名算成一场（Jun 2026-12-24 同意）。
更早的场仍按写的队名去重：历史上的译名重复挂牌并掉的话，已写好的模型、最像 k 场与
旧期页面会跟着变。"""


def pair_key(home: str, away: str, day: str | None, table: dict[str, str]) -> tuple:
    """同一场的去重键 (主, 客, 开球日)：`PAIR_BY_TEAM_FROM` 起队名换成球队 id，认不出的留原名。"""
    if not day or day < PAIR_BY_TEAM_FROM:
        return home, away, day
    return resolve_team(home, table) or home, resolve_team(away, table) or away, day


def seed_path() -> Path:
    """种子文件的可写真身路径(回灌 store 漂移用)。"""
    return Path(str(resources.files("nutmeg.data").joinpath(_ENTITIES_RESOURCE)))


def _newer(incoming: dict, current: dict) -> bool:
    """同 key 两条笔记谁赢：事实日期 ``at`` 新的赢；``at`` 相同比 ``updated_at``
    （最后一次写入 / 退役 / 恢复的时刻）——退役、恢复都盖这个戳，所以种子里没退役的旧副本
    （没有 ``updated_at``）回灌时赢不了 store 里已退役的那条，退役不会被复活。全平时取后来者。"""
    a_at, c_at = str(incoming.get("at") or ""), str(current.get("at") or "")
    if a_at != c_at:
        return a_at > c_at
    return str(incoming.get("updated_at") or "") >= str(current.get("updated_at") or "")


def merge_profile_notes(existing: list[dict], incoming: list[dict]) -> list[dict]:
    """画像笔记按 key 合并:同 key 取更新的一条(见 ``_newer``),新 key 追加在后。
    两侧都不丢——store 里现场追加的笔记与种子里策展的笔记同为一等公民。
    退役（``retired``）是笔记的一个状态而不是删除：同一条事实的退役版本比未退役副本新，
    种子回灌不会把它复活；同 key 的**新事实**（``at`` 更新）照常覆盖。"""
    by_key: dict[str, dict] = {}
    order: list[str] = []
    for note in [*(existing or []), *(incoming or [])]:
        if not isinstance(note, dict):
            continue
        key = str(note.get("key") or note.get("note") or "")
        if key not in by_key:
            by_key[key] = note
            order.append(key)
        elif _newer(note, by_key[key]):
            by_key[key] = note
    return [by_key[k] for k in order]


UNION_FIELDS = ("aliases", "competition_ids")   # 两边取并集，不丢任何一边已有的


def _stamp(note: dict) -> tuple[str, str]:
    return (str(note.get("at") or ""), str(note.get("updated_at") or ""))


def plan_entity(target: dict, incoming: dict, *, notes_authority: str) -> dict:
    """一个实体两侧合并的计划（2026-12-15 Jun「先修同步」）：不静默覆盖任何一边已有的东西。

    - 别名、`competition_ids`：并集，incoming 多出来的追加在后（「新增」）；
    - 标量（中英文名、国家、赛季）：target 空、incoming 有 → 补空（「新增」）；两边都有又不同 →
      「冲突」，target 不动，由人定；
    - 画像笔记：新 key 追加（「新增」）。同 key 不同时看 `notes_authority`：
      `"target"`（种子 → 库）——库里已有的笔记连同 kind/family/有效期/退役标记一个字不改；
      incoming 的 (at, updated_at) 更新的记「冲突」。
      `"incoming"`（库 → 种子）——笔记以库为准，同 key 换成库的那条（「会改」）；种子那条更新的
      记「冲突」。
    返回 {"payload", "added": [...], "changed": [...], "conflicts": [...], "kept": int}。"""
    payload = dict(target)
    added: list[str] = []
    changed: list[str] = []
    conflicts: list[str] = []
    for key, value in incoming.items():
        if key == "profile_notes" or (key.endswith("_id") and key in target):
            continue
        mine = target.get(key)
        if key in UNION_FIELDS:
            have = list(mine or [])
            extra = [x for x in (value or []) if x not in have]
            if extra:
                payload[key] = have + extra
                added += [f"{key} +{x}" for x in extra]
        elif value and not mine:
            payload[key] = value
            added.append(f"{key} 补空：{value}")
        elif value and mine != value:
            conflicts.append(f"{key}：现有「{mine}」 / 来源「{value}」")
    notes = [n for n in (target.get("profile_notes") or []) if isinstance(n, dict)]
    index = {str(n.get("key") or n.get("note") or ""): i for i, n in enumerate(notes)}
    notes = list(notes)
    kept = 0
    for note in incoming.get("profile_notes") or []:
        if not isinstance(note, dict):
            continue
        key = str(note.get("key") or note.get("note") or "")
        if key not in index:
            index[key] = len(notes)
            notes.append(note)
            added.append(f"笔记 +{key}")
            continue
        mine = notes[index[key]]
        if mine == note:
            continue
        newer, older = _stamp(note) > _stamp(mine), _stamp(note) < _stamp(mine)
        if notes_authority == "target":
            if newer:
                conflicts.append(
                    f"笔记 {key}：来源 at/updated_at 更新 {_stamp(note)} > 现有 {_stamp(mine)}")
            else:
                kept += 1
        elif older:
            conflicts.append(
                f"笔记 {key}：现有 at/updated_at 更新 {_stamp(mine)} > 来源 {_stamp(note)}")
        else:
            notes[index[key]] = note
            changed.append(f"笔记 {key}")
    payload["profile_notes"] = notes
    return {"payload": payload, "added": added, "changed": changed, "conflicts": conflicts,
            "kept": kept}


def _summary(plans: dict) -> dict:
    out = {"added": 0, "updated": 0, "unchanged": 0, "conflicts": 0, "plans": plans}
    for rows in plans.values():
        for row in rows:
            if row["action"] == "new":
                out["added"] += 1
                continue
            if row["added"] or row["changed"]:
                out["updated"] += 1
            else:
                out["unchanged"] += 1
            out["conflicts"] += len(row["conflicts"])
    return out


def plan_sync(store) -> dict:
    """种子 → 库的计划（不写）：每类实体一行一个 {id, action: new/merge, added, changed,
    conflicts, kept, payload}。库里有、种子没有的实体不动。"""
    teams, leagues = load_seed_entities()
    plans: dict[str, list] = {}
    for cls, seeds in ((Team, teams), (League, leagues)):
        by_id = {o.id: o for o in store.load(cls)}
        rows = []
        for seed in seeds:
            current = by_id.get(seed.id)
            if current is None:
                rows.append({"id": seed.id, "action": "new", "added": ["实体"], "changed": [],
                             "conflicts": [], "kept": 0, "payload": seed.to_dict()})
                continue
            got = plan_entity(current.to_dict(), seed.to_dict(), notes_authority="target")
            rows.append({"id": seed.id, "action": "merge", **got})
        plans[cls.__name__] = rows
    return _summary(plans)


@writes
def sync_entities(store, *, dry_run: bool = False) -> dict:
    """种子 → 库，幂等（2026-12-15 改安全）：只新增——新实体、新别名、新笔记、补空字段；库里已有的
    笔记（含 kind/family/有效期/退役）一个字不改，实体字段两边不同的列冲突不覆盖。
    `dry_run` 只出计划。返回 added/updated/unchanged/conflicts 计数与 plans 明细。

    （旧版：种子的非空标量整列覆盖库、同 key 笔记 at 相同时种子副本赢——12-14 库里给 1,571 条
    笔记打的 kind/family 会被没打标记的种子副本冲掉，别名也按种子整列替换。）"""
    out = plan_sync(store)
    if dry_run:
        return out
    for cls in (Team, League):
        for row in out["plans"][cls.__name__]:
            if row["action"] == "new" or row["added"] or row["changed"]:
                store.upsert(cls.from_dict(row["payload"]))
    return out


def plan_export(store, path: Path | None = None) -> dict:
    """库 → 种子的计划（不写）：笔记以库为准；别名等列表并集；标量两边不同列冲突；种子里有、
    库里没有的实体保留。"""
    target = path or seed_path()
    data = json.loads(target.read_text(encoding="utf-8"))
    plans: dict[str, list] = {}
    for cls, field in ((Team, "teams"), (League, "leagues")):
        id_key = f"{cls.__name__.lower()}_id"
        seeded = {row.get(id_key): row for row in data.get(field) or []}
        rows = []
        for obj in sorted(store.load(cls), key=lambda o: o.id):
            prior = seeded.get(obj.id)
            if prior is None:
                rows.append({"id": obj.id, "action": "new", "added": ["实体"], "changed": [],
                             "conflicts": [], "kept": 0, "payload": obj.to_dict()})
                continue
            got = plan_entity(prior, obj.to_dict(), notes_authority="incoming")
            rows.append({"id": obj.id, "action": "merge", **got})
        plans[cls.__name__] = rows
    out = _summary(plans)
    out["data"], out["path"] = data, target
    return out


def export_entities_to_seed(store, path: Path | None = None, *, dry_run: bool = False) -> dict:
    """把库里领先的实体/笔记回灌种子文件（2026-12-15 改安全：别名并集、种子独有的实体保留、
    冲突不覆盖）。返回 teams/leagues（写后种子行数）与计划计数；`dry_run` 不写。"""
    out = plan_export(store, path)
    data = out.pop("data")
    target = out.pop("path")
    for cls, field in ((Team, "teams"), (League, "leagues")):
        id_key = f"{cls.__name__.lower()}_id"
        rows = list(data.get(field) or [])
        where = {row.get(id_key): i for i, row in enumerate(rows)}
        for row in out["plans"][cls.__name__]:
            if row["id"] in where:
                rows[where[row["id"]]] = row["payload"]
            else:
                rows.append(row["payload"])
        data[field] = rows
        out[field] = len(rows)
    if not dry_run:
        target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def format_plan(out: dict, *, detail: int = 20) -> list[str]:
    """预演打印：每类实体「新增 / 会改 / 冲突 / 不动」的条数，再列明细（每类最多 `detail` 行）。"""
    lines = []
    for cls_name, rows in out["plans"].items():
        new = [r for r in rows if r["action"] == "new"]
        add = sum(len(r["added"]) for r in rows if r["action"] == "merge")
        chg = sum(len(r["changed"]) for r in rows)
        con = sum(len(r["conflicts"]) for r in rows)
        kept = sum(r["kept"] for r in rows)
        notes_new = sum(1 for r in rows if r["action"] == "merge"
                        for a in r["added"] if a.startswith("笔记"))
        lines.append(f"{cls_name}：新增实体 {len(new)}；已有实体上新增 {add} 项（其中笔记 "
                     f"{notes_new}）；会改 {chg} 项；冲突 {con} 项；"
                     f"同 key 笔记两边不同、以现有为准不动 {kept} 条")
        shown = 0
        for r in rows:
            for label, items in (("新增", r["added"]), ("会改", r["changed"]),
                                 ("冲突", r["conflicts"])):
                for item in items:
                    if shown < detail:
                        lines.append(f"  {label} {r['id']} {item}")
                    shown += 1
        if shown > detail:
            lines.append(f"  …… 另有 {shown - detail} 项")
    return lines


@writes
def add_profile_note(store, *, league_id: str | None = None, team_id: str | None = None,
                     key: str, note: str, evidence: str, at: str,
                     valid_until: str = "", kind: str = "", family: str = "",
                     supersedes: list[str] | tuple[str, ...] = (),
                     confirms_coach: dict | None = None) -> str:
    """给已有 League/Team 追加一条画像笔记。同 key 覆盖(新的 at 更新)。

    落库时按 ``profile_notes.classify`` 补 ``kind``/``family``（显式给了以显式为准）；
    ``valid_until`` 选填，给了就按它判过期，不给按族的有效期。
    ``supersedes`` 选填：这条推翻了哪几条旧笔记（key），那几条盖「被取代」，不删。
    ``confirms_coach`` 选填（主帅记录）：``{"coach", "basis"}``——只是确认季前主帅仍在任，
    不取代 coach_system（见 ``profile_notes.CONFIRMS_COACH``）。

    ``evidence`` 必填且拒绝空值——画像是**证据式笔记**不是规则;没有证据的断言
    应该走 Read 的 factor 走双轴检验,而不是沉淀成永久画像。
    """
    if bool(league_id) == bool(team_id):
        raise ValueError("需且仅需一个 --league 或 --team")
    if not (key and note):
        raise ValueError("--key 与 --note 必填")
    if not evidence.strip():
        raise ValueError("--evidence 必填(画像是证据式笔记,无证据不落库)")
    cls = League if league_id else Team
    entity_id = league_id or team_id
    current = store.get(cls, entity_id)
    if current is None:
        raise ValueError(
            f"{cls.__name__} {entity_id} 不在 store——先在 decision_entities_seed.json "
            f"建实体(League 的 name_zh 必须精确等于体彩 leagueAbbName),"
            f"再跑 nutmeg decision-entities-sync"
        )
    from nutmeg.decision.profile_notes import (
        STANDING,
        TIMELY,
        classify,
        now_iso,
        stamp_superseded,
    )

    if kind and kind not in (STANDING, TIMELY):
        raise ValueError(f"--kind 须为 {STANDING} 或 {TIMELY}")
    for prior in current.profile_notes:
        if (isinstance(prior, dict) and str(prior.get("key") or "") == key
                and (prior.get("note"), prior.get("evidence"), str(prior.get("at") or ""))
                == (note, evidence, at)):
            # 同一条事实重放（复盘重跑 --apply）不刷戳：已退役的不会因此复活
            state = "已退役，未复活" if prior.get("retired") else "已在"
            return f"{cls.__name__} {entity_id}: 笔记 {key} {state}（内容相同，未改）"
    auto_family, auto_kind = classify(key)
    row = {"key": key, "note": note, "evidence": evidence, "at": at,
           "kind": kind or auto_kind, "family": family or auto_family,
           "updated_at": now_iso()}
    if kind or family:
        row["classified_by"] = "manual"     # 人定的族/类：分类表以后改了也不重算
    if valid_until:
        row["valid_until"] = valid_until
    if supersedes:
        row["supersedes"] = [str(k) for k in supersedes]
    if confirms_coach:
        if row["family"] != "coach":
            raise ValueError("--confirms-coach 只用于主帅记录（coach 族的 key）")
        if not str(confirms_coach.get("basis") or "").strip():
            raise ValueError("--confirms-coach 要写依据（--reason）")
        row["confirms_coach"] = {**confirms_coach, "by": "decision-profile",
                                 "at": row["updated_at"]}
    payload = current.to_dict()
    payload["profile_notes"] = stamp_superseded(
        merge_profile_notes(current.profile_notes, [row]), row, at=row["updated_at"],
        by="decision-profile")
    store.upsert(cls.from_dict(payload))
    return f"{cls.__name__} {entity_id}: 笔记 {key} 已落库({len(payload['profile_notes'])} 条)"


def profiles_for_board(store, competitions, team_names) -> dict:
    """当日板面涉及的 League/Team 画像——判读前注入用(不注入 = 建了也读不到)。

    未解析的联赛/球队不报错(策展式:只为"我们有知识"的实体而生),
    但联赛未解析会出现在 ``unresolved_leagues``——那意味着 scope_key 无处可挂。
    """
    league_table = load_league_alias_table()
    team_table = load_team_alias_table()
    leagues_by_id = {lg.id: lg for lg in store.load(League)}
    teams_by_id = {t.id: t for t in store.load(Team)}

    out_leagues: dict[str, dict] = {}
    unresolved_leagues: list[str] = []
    for name in dict.fromkeys(competitions):
        league_id = resolve_league(name, league_table)
        if league_id is None:
            unresolved_leagues.append(name)
            continue
        entity = leagues_by_id.get(league_id)
        if entity is not None and league_id not in out_leagues:
            out_leagues[league_id] = {
                "league_id": league_id, "board_name": name,
                "name_zh": entity.name_zh, "season": entity.season,
                "profile_notes": entity.profile_notes,
            }
    out_teams: dict[str, dict] = {}
    for name in dict.fromkeys(team_names):
        team_id = resolve_team(name, team_table)
        entity = teams_by_id.get(team_id) if team_id else None
        if entity is not None and entity.profile_notes and team_id not in out_teams:
            out_teams[team_id] = {
                "team_id": team_id, "board_name": name,
                "name_zh": entity.name_zh,
                "profile_notes": entity.profile_notes,
            }
    return {
        "leagues": list(out_leagues.values()),
        "teams": list(out_teams.values()),
        "unresolved_leagues": unresolved_leagues,
    }
