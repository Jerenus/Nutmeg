"""画像笔记的时效层——每场研究只带**当前有效**的球队状态（Jun 2026-12-14）。

出生事故 26184：勒沃库森的画像到 12-13 还带着 `injuries_2026_11_04`（Kofane、Ben Seghir、
Diaby、Doué、Badé 缺阵）和 `injury_terrier_2026_10_17`（「12 月前回不来」），外加 10-18 到
12-09 七条排名笔记并存；研究已查到 Kofane 在欧联进球、伤缺只剩 Andrich/Terrier，store 没变。
病根三条：笔记按 key 合并、只增不删，带日期的 key 永远不会被新笔记取代；研究提示「有什么发
什么」；研究核实到的当前状态不回写。

本模块四件事，都不产生判断：

1. **分类**（`classify`）：每条笔记归一个族（family）与一类（kind）——
   `standing` 常设（赛季级画像：基线、体系、中轴、攻防、主客场……）照发；
   `timely` 时效（伤停、停赛、排名积分、近况、欧战进度、赛程、首发连续性……）有有效期。
   规则是下面那张表（按 key 匹配，先中先得），**不靠模型猜**；笔记自带 `kind`/`family`
   时以笔记为准。
2. **挑选**（`select_notes`）：退役的不发；时效笔记超过有效期、或被同族更新的笔记取代、或被
   更新的研究状态快照（`state` 族）覆盖的不发；没有日期的时效笔记不发（无法确认仍有效）。
   发出的时效笔记一律标「截至 <日期>，赛前须按本场最新消息重核」。被取代或过期的笔记**留在
   store 作历史**，只是不进提示。
3. **退役 / 恢复**（`retire_note` / `restore_note`）：软退役，留痕（谁、何时、理由）；
   种子回灌不会把退役的笔记复活（合并规则见 `entities.merge_profile_notes`）。
4. **研究后回写**（`research_state_notes` / `writeback_research`）：每场研究里分析员已核实、
   带 URL 的双方当前状态（`strength_balance.<side>_state`、伤停与停赛的 rubric 事实项）
   写回对应球队的时效笔记（`state_<日>`、`availability_<日>`），取代同族旧笔记；没证据的不写。
   研究里的 `premise_corrections` 同一处回写。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

STANDING = "standing"
TIMELY = "timely"

# ── 分类表（按序匹配 key 的小写形式；先中先得）─────────────────────────────────────
# (族, 类, 正则)。族名进笔记的 `family` 字段；时效族的有效期见 TTL_DAYS。
# 依据：2026-12-14 全库 3,088 条笔记的 key 前缀普查（387 个去日期前缀）。
RULES: tuple[tuple[str, str, str], ...] = (
    # 研究回写的状态快照（含旧手工的 state-YYYY-MM-DD）
    ("state", TIMELY, r"^(state|current_state)([_-]|$)"),
    # 赛后表现、观察项、联赛近期读数（2026-12-15，`postmatch.py` 写）：先于 form / schedule 拦下
    ("postmatch", TIMELY, r"^postmatch([_-]|$)"),
    ("observation", TIMELY, r"^obs_"),
    ("league_recent", TIMELY, r"^league_recent"),
    # 联赛/球队的赛季先验底座（result_baseline、goal_baseline……）：常设，各自成族
    ("", STANDING, r"baseline"),
    # 赛季级常设画像：同族只取最新（跨赛季的 _2025_26 / _2026_27 互相取代）
    ("strength_baseline", STANDING, r"^strength_baseline"),
    ("coach_system", STANDING, r"^coach_system"),
    ("squad_spine", STANDING, r"^squad_spine"),
    ("attack_profile", STANDING, r"^attack_profile"),
    ("defence_profile", STANDING, r"^defen[cs]e_profile"),
    ("home_away_profile", STANDING, r"^home_away_profile"),
    ("cohesion", STANDING, r"^cohesion"),
    ("coach", STANDING, r"^(coach|manager|head_coach|new_manager|coaching)(_status)?([_-]\d|$)"),
    # 名单注册类（欧战名单、转会窗）是赛季级的，先于欧战/伤停规则拦下
    ("uefa_registration", STANDING, r"uefa_list|uefa_registration|_uel_squad|^uel_squad"),
    # 长期伤缺（报销、长伤）：有效期长于一般伤停
    ("long_absence", TIMELY,
     r"long[_-]?term|longterm|long_(injur|absen)|injur(y|ies)_long|absences_until"),
    # 欧战停赛归伤停族（先于欧战规则）
    ("availability", TIMELY, r"european_suspended"),
    # 排名 / 积分 / 级别位次
    ("standing", TIMELY,
     r"league_pos|position|standing|^table([_-]|$)|_table$|league_status|^status([_-]\d|$)"
     r"|^league([_-]\d|$)|^nl_.*(status|record)|^nations_league_.*status|fifa_rank"),
    # 近况 / 近期赛果
    ("form", TIMELY, r"(^|_)form($|_)|recent|result_vs|last_match|^results?([_-]\d|$)"),
    # 首发 / 轮换 / 门将
    ("lineup", TIMELY,
     r"starting_xi|lineup|rotation|^goalkeeper([_-]\d|_status|_hierarchy|$)|^gk([_-]\d|$)"
     r"|first_choice"),
    # 伤停 / 停赛 / 缺阵 / 出战状态
    ("availability", TIMELY,
     r"injur|absen|availab|suspen|(^|_)ban($|_)|fitness|(^|_)return|team_news"
     r"|squad_(news|update|injuries)|cb_crisis|[a-z]_status([_-]\d|$)"),
    # 赛程 / 连战 / 赛事安排
    ("schedule", TIMELY,
     r"schedule|fixture|sandwich|congestion|^competition([_-]\d|$)|_venue$|md\d+_venue"),
    # 国内杯赛进度（与欧战分开：德国杯出局不该被欧联积分取代）
    ("cup", TIMELY, r"cup_path|^cup([_-]\d|$)|cup_run|league_cup|pokal|copa|coppa|fa_cup"),
    # 欧战 / 洲际 / 国家队赛事进度
    ("europe", TIMELY,
     r"europ|^ucl|_ucl|^uel|_uel|uecl|conference|champions"
     r"|acle|nations_league|^nl([_-]|$)|^unl_|league_phase|group_standing"),
    ("watchlist", TIMELY, r"watchlist|_watch$|^early_season_watch"),
    ("premise_correction", TIMELY, r"^premise_correction"),
)
_COMPILED = tuple((family, kind, re.compile(pattern)) for family, kind, pattern in RULES)

STANDING_TAGS = frozenset({
    "tag:promoted", "tag:set_piece_strong", "tag:transition_attack", "tag:man_marking_press",
    "tag:low_block_home", "tag:high_line_exposed"})
"""风格/赛季标签（笔记写「风格标签」「赛季内有效」）是常设；其余 tag:* 都带「失效:」条件，
是情境标签（新中卫搭档、临时边后卫、后腰缺位……），按时效处理。"""

TTL_DAYS: dict[str, int] = {
    # 依据：联赛一周一轮、欧战两到三周一轮；伤停一周内常变，排名一轮一变。
    "availability": 10,      # 伤停/停赛：一周一轮，十天≈错过一轮就作废
    "state": 14,             # 研究核实的状态快照（排名+伤停+近况的合写）
    "standing": 14,          # 排名积分：两轮后已不是同一张表
    "form": 14,
    "schedule": 14,
    "lineup": 21,
    "europe": 21,            # 欧战联赛阶段两到三周一轮
    "cup": 21,
    "watchlist": 30,
    "tag": 30,               # tag:* 情境标签（新中卫搭档、临时边后卫……）
    "premise_correction": 30,
    "long_absence": 45,      # 报销/长伤：一个半月后必须重核
    "postmatch": 21,         # 赛后表现（最近一场）：国家队窗口两周多，21 天内仍是「上一场」
    "league_recent": 14,     # 联赛近两周读数
    # observation（观察项）不按族算有效期：笔记自带 valid_until（窗口末日），到期由赛后记录结案
}
"""各时效族的有效期（天）。默认值依据见行内注释；可用环境变量
`NUTMEG_PROFILE_TTL="availability=7,standing=10"` 覆盖，笔记自带 `valid_until` 时以笔记为准。"""

GENERAL_KEYS: dict[str, frozenset[str]] = {
    "availability": frozenset({
        "availability", "injuries", "injury", "absences", "absence", "team_news",
        "squad_news", "squad_injuries", "squad_update", "injury_defence", "injury_return",
        "cb_crisis", "gk_injuries"}),
    # 观察项一条一个 key、互不取代（同一类型同时只开一条，由 `postmatch` 保证）
    "observation": frozenset(),
}
"""全队口径的笔记（去日期后的 key 在这里）：更新的一条取代本族所有更旧的笔记。
不在这里的（`injury_andrich`、`medina_domestic_ban`……）是单人笔记：只被同 key 的更新笔记、
或更新的全队口径笔记取代——单人笔记之间互不取代（Andrich 12-04 不因 Medina 12-05 被挤掉）。
没列的族整族都是全队口径（排名、近况、欧战……一族一个真值）。"""

COVERED_BY_STATE = frozenset({"availability", "standing", "form", "lineup"})
"""研究回写的 `state` 快照同时写了排名、伤停、近况：比它旧的这几族时效笔记一并视为被取代。"""

STALE_MARK_ZH = "截至 {d}，赛前须按本场最新消息重核"
STALE_MARK_EN = "as of {d}; re-verify against the latest news for this match"

_DATE_IN_KEY = re.compile(r"(20\d{2})[_-](\d{2})(?:[_-](\d{2}))?")
_DATE_SUFFIX = re.compile(
    r"[_-]20\d{2}([_-]\d{2}){0,2}([_-]\d{2,4})?([_-](window|longterm|summer))?$")


def ttl_days() -> dict[str, int]:
    table = dict(TTL_DAYS)
    for part in (os.environ.get("NUTMEG_PROFILE_TTL") or "").split(","):
        name, _, value = part.partition("=")
        if name.strip() and value.strip().isdigit():
            table[name.strip()] = int(value.strip())
    return table


def base_key(key: str) -> str:
    """去掉 key 尾部的日期/赛季后缀：`league_position_2026_12_09` → `league_position`。"""
    return _DATE_SUFFIX.sub("", key or "") or (key or "")


def classify(key: str) -> tuple[str, str]:
    """key → (族, 类)。表外的 key 归常设、族＝去日期后的 key（照发，与旧行为一致）。"""
    text = (key or "").strip().lower()
    if text.startswith("tag:"):
        return text, (STANDING if text in STANDING_TAGS else TIMELY)
    for family, kind, pattern in _COMPILED:
        if pattern.search(text):
            return family or base_key(text), kind
    return base_key(text), STANDING


def note_family(note: dict) -> tuple[str, str]:
    family, kind = classify(str(note.get("key") or ""))
    return str(note.get("family") or family), str(note.get("kind") or kind)


def _parse_day(text: str) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def note_date(note: dict) -> date | None:
    """笔记所述事实的日期：`at` 优先，缺了才从 key 里取（`_2026_10` 只到月取当月 1 日）。"""
    found = _parse_day(str(note.get("at") or ""))
    if found is not None:
        return found
    match = _DATE_IN_KEY.search(str(note.get("key") or ""))
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3) or 1))
    except ValueError:
        return None


def is_retired(note: dict) -> bool:
    return bool(note.get("retired"))


@dataclass(frozen=True)
class NoteStatus:
    note: dict
    family: str
    kind: str
    as_of: date | None
    status: str          # current | retired | closed | expired | superseded | undated
    reason: str = ""

    @property
    def current(self) -> bool:
        return self.status == "current"

    @property
    def timely(self) -> bool:
        return self.kind == TIMELY


def assess_notes(notes: list[dict] | None, today: date) -> list[NoteStatus]:
    """逐条判定：这条笔记今天还进不进提示，不进的理由是什么。顺序与输入一致。"""
    ttl = ttl_days()
    rows: list[dict] = []
    for note in notes or []:
        if not isinstance(note, dict):
            continue
        family, kind = note_family(note)
        rows.append({"note": note, "family": family, "kind": kind, "as_of": note_date(note)})
    live = [r for r in rows if not is_retired(r["note"])]
    latest: dict[str, date] = {}          # 族 → 最新一条全队口径笔记的日期
    latest_key: dict[tuple, date] = {}    # (族, 去日期 key) → 最新日期（单人笔记用）
    for row in live:
        row["general"] = _is_general(row["family"], row["note"])
        if row["as_of"] is None or not (
                row["kind"] == TIMELY or row["family"] in _SINGLE_VALUED):
            continue
        slot = (row["family"], base_key(str(row["note"].get("key") or "")))
        latest_key[slot] = max(latest_key.get(slot, row["as_of"]), row["as_of"])
        if row["general"]:
            latest[row["family"]] = max(latest.get(row["family"], row["as_of"]), row["as_of"])
    state_day = latest.get("state")
    out: list[NoteStatus] = []
    for row in rows:
        note, family, kind, as_of = row["note"], row["family"], row["kind"], row["as_of"]

        def make(status: str, reason: str = "", *, _n=note, _f=family, _k=kind,
                 _d=as_of) -> NoteStatus:
            return NoteStatus(_n, _f, _k, _d, status, reason)

        if is_retired(note):
            retired = note.get("retired") or {}
            out.append(make("retired", str(retired.get("reason") or "")))
            continue
        if note.get("closed"):
            # 观察项结案（`postmatch.close_watches`）：留在 store 作历史，不进提示
            closed = note.get("closed") or {}
            out.append(make("closed", f"{closed.get('verdict', '')} · {closed.get('at', '')}"))
            continue
        top = latest.get(family)
        if kind == TIMELY:
            if as_of is None:
                out.append(make("undated", "时效笔记没有日期，无法确认仍有效"))
                continue
            valid_until = _parse_day(str(note.get("valid_until") or ""))
            if valid_until is not None:
                if valid_until < today:
                    out.append(make("expired", f"有效期至 {valid_until}（笔记自带）"))
                    continue
            else:
                days = ttl.get("tag" if family.startswith("tag:") else family)
                if days is not None and (today - as_of).days > days:
                    out.append(make("expired", f"{family} 族有效期 {days} 天，笔记截至 {as_of}"))
                    continue
            same = latest_key.get((family, base_key(str(note.get("key") or ""))))
            if same is not None and as_of < same:
                out.append(make("superseded",
                                f"被同名笔记（{base_key(str(note.get('key') or ''))}）"
                                f"{same} 的版本取代"))
                continue
            if top is not None and as_of < top:
                out.append(make("superseded", f"被同族（{family}）{top} 的全队口径笔记取代"))
                continue
            if family in COVERED_BY_STATE and state_day is not None and as_of < state_day:
                out.append(make("superseded", f"被 {state_day} 的研究状态快照（state）取代"))
                continue
            out.append(make("current"))
            continue
        if family in _SINGLE_VALUED and top is not None and as_of is not None and as_of < top:
            out.append(make("superseded", f"被同族（{family}）{top} 的笔记取代"))
            continue
        out.append(make("current"))
    return out


def _is_general(family: str, note: dict) -> bool:
    keys = GENERAL_KEYS.get(family)
    return keys is None or base_key(str(note.get("key") or "")).lower() in keys


_SINGLE_VALUED = frozenset({
    "strength_baseline", "coach_system", "squad_spine", "attack_profile", "defence_profile",
    "home_away_profile", "cohesion", "coach",
})
"""常设族里「同一时刻只有一个真值」的几族：跨赛季、换帅时新笔记取代旧笔记。
表外的常设笔记各自成族，照发不动。"""


def select_notes(notes: list[dict] | None, today: date) -> list[NoteStatus]:
    """只留今天还能进提示的笔记（常设照发；时效每族只留最新一天的、未过期的）。"""
    return [row for row in assess_notes(notes, today) if row.current]


def render_note(row: NoteStatus, *, lang: str = "zh") -> str:
    text = str(row.note.get("note") or "").strip()
    if not row.timely:
        return text
    mark = (STALE_MARK_EN if lang == "en" else STALE_MARK_ZH).format(d=row.as_of)
    return f"{text}（{mark}）" if lang != "en" else f"{text} ({mark})"


def render_profile(notes: list[dict] | None, today: date, *, lang: str = "zh") -> str:
    """研究 brief 的画像段：挑选后的笔记连成一行。"""
    return "；".join(render_note(row, lang=lang) for row in select_notes(notes, today))


# ── 退役 / 恢复 ────────────────────────────────────────────────────────────────

def now_iso() -> str:
    from nutmeg.decision.bj_time import BJ

    return datetime.now(BJ).isoformat(timespec="seconds")


def _find(notes: list[dict], key: str) -> int:
    for index, note in enumerate(notes):
        if isinstance(note, dict) and str(note.get("key") or "") == key:
            return index
    return -1


def retired_copy(note: dict, *, reason: str, by: str, at: str | None = None) -> dict:
    stamp = at or now_iso()
    out = dict(note)
    out["retired"] = {"at": stamp, "by": by, "reason": reason}
    out["history"] = [*(note.get("history") or []),
                      {"op": "retire", "at": stamp, "by": by, "reason": reason}]
    out["updated_at"] = stamp
    return out


def _entity(store, *, league_id: str | None, team_id: str | None):
    from nutmeg.decision.ontology import League, Team

    if bool(league_id) == bool(team_id):
        raise ValueError("需且仅需一个 --league 或 --team")
    cls = League if league_id else Team
    entity = store.get(cls, league_id or team_id)
    if entity is None:
        raise ValueError(f"{cls.__name__} {league_id or team_id} 不在 store")
    return cls, entity


def retire_note(store, *, key: str, reason: str, by: str,
                league_id: str | None = None, team_id: str | None = None) -> str:
    """软退役一条笔记：留在 store，不进提示；`retired` 记谁、何时、理由，`history` 留痕。"""
    if not reason.strip():
        raise ValueError("--reason 必填（退役要留理由）")
    if not by.strip():
        raise ValueError("--by 必填（谁退役的）")
    cls, entity = _entity(store, league_id=league_id, team_id=team_id)
    notes = list(entity.profile_notes)
    index = _find(notes, key)
    if index < 0:
        raise ValueError(f"{entity.id} 没有 key={key} 的笔记")
    if is_retired(notes[index]):
        return f"{cls.__name__} {entity.id}: {key} 本来就是退役状态，未改"
    notes[index] = retired_copy(notes[index], reason=reason, by=by)
    store.upsert(cls.from_dict({**entity.to_dict(), "profile_notes": notes}))
    return f"{cls.__name__} {entity.id}: {key} 已退役（{reason}）"


def restore_note(store, *, key: str, by: str, reason: str = "",
                 league_id: str | None = None, team_id: str | None = None) -> str:
    cls, entity = _entity(store, league_id=league_id, team_id=team_id)
    notes = list(entity.profile_notes)
    index = _find(notes, key)
    if index < 0:
        raise ValueError(f"{entity.id} 没有 key={key} 的笔记")
    if not is_retired(notes[index]):
        return f"{cls.__name__} {entity.id}: {key} 没有退役，未改"
    stamp = now_iso()
    note = {k: v for k, v in notes[index].items() if k != "retired"}
    note["history"] = [*(note.get("history") or []),
                       {"op": "restore", "at": stamp, "by": by, "reason": reason}]
    note["updated_at"] = stamp
    notes[index] = note
    store.upsert(cls.from_dict({**entity.to_dict(), "profile_notes": notes}))
    return f"{cls.__name__} {entity.id}: {key} 已恢复"


# ── 一次性清理（迁移归类 + 退役已取代/过期的时效笔记）──────────────────────────────

LIFECYCLE_FAMILIES = frozenset({"postmatch", "observation"})
"""赛后表现与观察项由 `postmatch` 管生命周期：被新一场取代的赛后笔记是观察项的历史依据，
结案的观察项是计数依据——清理不退役它们（退役＝人判错了，`postmatch` 读历史时会跳过）。"""

def plan_cleanup(store, today: date) -> list[dict]:
    """全库预演：每条要退役的时效笔记一行 {cls, id, name_zh, key, at, family, status, reason}。"""
    from nutmeg.decision.ontology import League, Team

    plan: list[dict] = []
    for cls in (Team, League):
        for entity in sorted(store.load(cls), key=lambda o: o.id):
            for row in assess_notes(entity.profile_notes, today):
                if (row.kind != TIMELY or row.status in ("current", "retired", "closed")
                        or row.family in LIFECYCLE_FAMILIES):
                    continue
                plan.append({
                    "cls": cls.__name__, "id": entity.id, "name_zh": entity.name_zh,
                    "key": str(row.note.get("key") or ""), "at": str(row.as_of or ""),
                    "family": row.family, "status": row.status, "reason": row.reason,
                    "note": str(row.note.get("note") or ""),
                })
    return plan


def apply_cleanup(store, today: date, *, by: str) -> dict:
    """执行：给全库笔记补 `kind`/`family`（迁移归类），把预演清单里的时效笔记软退役。"""
    from nutmeg.decision.ontology import League, Team

    stats = {"retired": 0, "entities": 0, "classified": 0}
    stamp = now_iso()
    for cls in (Team, League):
        for entity in store.load(cls):
            changed = False
            retire = {
                str(row.note.get("key") or ""): row
                for row in assess_notes(entity.profile_notes, today)
                if row.kind == TIMELY and row.status not in ("current", "retired", "closed")
                and row.family not in LIFECYCLE_FAMILIES
            }
            notes: list[dict] = []
            touched = False
            for note in entity.profile_notes:
                if not isinstance(note, dict):
                    notes.append(note)
                    continue
                family, kind = note_family(note)
                if note.get("family") != family or note.get("kind") != kind:
                    note = {**note, "family": family, "kind": kind}
                    stats["classified"] += 1
                    changed = True
                row = retire.get(str(note.get("key") or ""))
                if row is not None and not is_retired(note):
                    note = retired_copy(note, reason=f"{row.status}：{row.reason}", by=by,
                                        at=stamp)
                    stats["retired"] += 1
                    changed = touched = True
                notes.append(note)
            if changed:
                store.upsert(cls.from_dict({**entity.to_dict(), "profile_notes": notes}))
            if touched:
                stats["entities"] += 1
    return stats


def backup_store(store, backup_root: Path) -> Path:
    """写之前把 teams.jsonl / leagues.jsonl 原样拷一份。"""
    import shutil

    from nutmeg.decision.bj_time import BJ

    stamp = datetime.now(BJ).strftime("%Y%m%d-%H%M%S")
    target = Path(backup_root) / f"decision-profile-{stamp}"
    target.mkdir(parents=True, exist_ok=True)
    for name in ("teams.jsonl", "leagues.jsonl"):
        source = Path(store.base) / name
        if source.exists():
            shutil.copy2(source, target / name)
    return target


# ── 研究后回写 ─────────────────────────────────────────────────────────────────

_URL = re.compile(r"https?://[^\s｜|，,；;）)]+")


def _split_evidence(text: str) -> tuple[str, str]:
    """「事实……。https://… ｜ 原句」→ (事实, 「URL ｜ 原句」)。没有 URL → (原文, "")。"""
    text = (text or "").strip()
    match = _URL.search(text)
    if not match:
        return text, ""
    fact = text[: match.start()].strip().rstrip("。；;，, ｜|").strip()
    return fact, text[match.start():].strip()


def _sources_for(research: dict, field: str) -> list[str]:
    urls = []
    for row in research.get("sources_consulted") or []:
        if isinstance(row, dict) and field in (row.get("used_for") or []) and row.get("url"):
            urls.append(str(row["url"]))
    return urls


def _item(research: dict, item_id: str) -> dict:
    item = ((research.get("rubric") or {}).get("items") or {}).get(item_id)
    return item if isinstance(item, dict) and not item.get("abstain") else {}


def _sourced(item: dict) -> str:
    source = str(item.get("source") or "").strip()
    return source if _URL.search(source) else ""


def research_day(research: dict, fallback: str = "") -> str:
    captured = str(research.get("captured_at") or "")
    if captured[:10] and _parse_day(captured) is not None:
        try:
            from nutmeg.decision.bj_time import BJ

            return datetime.fromisoformat(captured).astimezone(BJ).date().isoformat()
        except ValueError:
            return captured[:10]
    return fallback[:10] if _parse_day(fallback) else ""


def research_state_notes(research: dict, side: str, *, origin: str = "",
                         fallback_day: str = "") -> list[dict]:
    """一场研究 → 一侧球队的时效笔记（`state_<日>`、`availability_<日>`）。
    只收带 URL 的事实；没有日期（研究没盖 captured_at 也没给 fallback）就一条都不写。"""
    day = research_day(research, fallback_day)
    if not day:
        return []
    suffix = day.replace("-", "_")
    out: list[dict] = []
    balance = research.get("strength_balance") or {}
    state_text = str(balance.get(f"{side}_state") or "").strip()
    fact, evidence = _split_evidence(state_text)
    if not evidence:
        urls = _sources_for(research, f"strength_balance.{side}_state")
        evidence = " ; ".join(urls[:3])
    prev = str((research.get("schedule") or {}).get(f"{side}_prev") or "").strip()
    if fact and evidence:
        text = fact + (f"；上一场：{prev}" if prev and prev not in fact else "")
        out.append({"key": f"state_{suffix}", "note": text, "evidence": evidence, "at": day,
                    "kind": TIMELY, "family": "state", "source": origin or "research"})
    parts: list[str] = []
    sources: list[str] = []
    absence = _item(research, f"F_absence_{side}")
    if absence and _sourced(absence):
        answer = str(absence.get("answer") or "")
        note = str(absence.get("note") or "").strip()
        if answer == "yes" and note:
            parts.append(f"关键缺阵：{note}")
            sources.append(_sourced(absence))
        elif answer == "no":
            parts.append("无关键球员官宣缺阵" + (f"（{note}）" if note else ""))
            sources.append(_sourced(absence))
    suspension = _item(research, "F_suspension")
    if suspension and _sourced(suspension):
        answer = str(suspension.get("answer") or "")
        if answer in (side, "both") and str(suspension.get("note") or "").strip():
            parts.append(f"停赛：{str(suspension['note']).strip()}")
            sources.append(_sourced(suspension))
    other = _item(research, "O_other_event")
    if other and _sourced(other) and str(other.get("answer") or "") == side \
            and str(other.get("note") or "").strip():
        parts.append(f"其他：{str(other['note']).strip()}")
        sources.append(_sourced(other))
    if parts:
        out.append({"key": f"availability_{suffix}", "note": "；".join(parts),
                    "evidence": " ; ".join(dict.fromkeys(sources)), "at": day,
                    "kind": TIMELY, "family": "availability", "source": origin or "research"})
    return out


def _same(a: dict, b: dict) -> bool:
    return (str(a.get("note") or "") == str(b.get("note") or "")
            and str(a.get("evidence") or "") == str(b.get("evidence") or "")
            and str(a.get("at") or "") == str(b.get("at") or ""))


def write_notes(store, *, team_id: str, notes: list[dict]) -> int:
    """把回写笔记落到一支队上。同 key、同内容的已在（含已退役）→ 跳过，不刷 updated_at、
    不复活退役；内容不同的同 key 笔记照常覆盖。返回实际写入条数。"""
    from nutmeg.decision.ontology import Team

    return write_entity_notes(store, Team, team_id, notes)


def write_entity_notes(store, cls, entity_id: str, notes: list[dict]) -> int:
    """`write_notes` 的通用版（球队或联赛）。"""
    from nutmeg.decision.entities import merge_profile_notes

    entity = store.get(cls, entity_id)
    if entity is None or not notes:
        return 0
    existing = {str(n.get("key") or ""): n for n in entity.profile_notes if isinstance(n, dict)}
    stamp = now_iso()
    fresh = [{**note, "updated_at": stamp} for note in notes
             if not (note["key"] in existing and _same(existing[note["key"]], note))]
    if not fresh:
        return 0
    merged = merge_profile_notes(entity.profile_notes, fresh)
    store.upsert(cls.from_dict({**entity.to_dict(), "profile_notes": merged}))
    return len(fresh)


def writeback_research(store, research: dict, *, home_id: str | None, away_id: str | None,
                       origin: str = "", fallback_day: str = "", dry_run: bool = False) -> dict:
    """一场研究的回写：双方状态快照 + 伤停，外加该研究的 `premise_corrections`。"""
    from nutmeg.decision.entities import load_team_alias_table, resolve_team
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.premise_card import collect_corrections, resolve_subject

    report = {"written": 0, "planned": [], "skipped": []}
    for side, team_id in (("home", home_id), ("away", away_id)):
        notes = research_state_notes(research, side, origin=origin, fallback_day=fallback_day)
        if not team_id:
            if notes:
                report["skipped"].append(f"{side}: store 无此队，{len(notes)} 条未写")
            continue
        report["planned"] += [(team_id, n["key"]) for n in notes]
        if not dry_run:
            report["written"] += write_notes(store, team_id=team_id, notes=notes)
    corrections = collect_corrections(research)
    if corrections:
        table = load_team_alias_table()
        known = {i for i in (home_id, away_id) if i}
        for correction in corrections:
            if correction.subject_type != "team":
                report["skipped"].append(f"纠正 {correction.subject}: 非球队，留给"
                                         " zucai-premise-corrections --apply")
                continue
            team_id = resolve_subject(correction.subject, lambda n: resolve_team(n, table))
            if team_id not in known and store.get(Team, correction.subject) is None:
                # 自动回写只认本场双方或 store 里确有的 team_id；对不上的留给人工 --apply
                report["skipped"].append(f"纠正 {correction.subject}: 不是 store 里的球队 id")
                continue
            if correction.field.startswith("obs_"):
                # 观察项的确认 / 否定：记进该观察项的 feedback，不覆盖观察项本身（2026-12-15）
                from nutmeg.decision.postmatch import add_watch_feedback

                report["planned"].append((team_id, f"{correction.field}#feedback"))
                if not dry_run:
                    report["written"] += add_watch_feedback(
                        store, team_id=team_id, key=correction.field, text=correction.correct,
                        evidence=correction.evidence,
                        at=correction.as_of or research_day(research, fallback_day),
                        source=origin or "research")
                continue
            day = correction.as_of or research_day(research, fallback_day)
            family, kind = classify(correction.field)
            note = {"key": correction.field, "note": correction.correct,
                    "evidence": correction.evidence, "at": day, "kind": kind,
                    "family": family, "source": f"{origin or 'research'}#premise_corrections"}
            report["planned"].append((team_id, correction.field))
            if not dry_run:
                report["written"] += write_notes(store, team_id=team_id, notes=[note])
    return report


def _team_ids(home: str, away: str) -> tuple[str | None, str | None]:
    from nutmeg.decision.entities import load_team_alias_table, resolve_team

    table = load_team_alias_table()
    return resolve_team(home, table), resolve_team(away, table)


def day_research_targets(day: str, data_dir: Path) -> list[tuple[Path, str, str]]:
    """当天落盘的研究 → (文件, 主队名, 客队名)：竞彩板 + 足彩并集池，与 `research run` 同口径。"""
    from nutmeg.decision.pool import zucai_pool_entries

    data_dir = Path(data_dir)
    out: list[tuple[Path, str, str]] = []
    day_dir = data_dir / "jczq" / "daily" / day
    board = day_dir / "jczq-legs-base.json"
    if board.exists():
        legs = json.loads(board.read_text(encoding="utf-8")).get("legs") or {}
        for code, leg in legs.items():
            out.append((day_dir / f"research-{code}.json", str(leg.get("home_team") or ""),
                        str(leg.get("away_team") or "")))
    try:
        entries = zucai_pool_entries(day=day, data_dir=data_dir)
    except (OSError, ValueError, KeyError):
        entries = []
    for entry in entries:
        leg = entry["leg"]
        out.append((Path(entry["output"]), str(leg.get("home_team") or ""),
                    str(leg.get("away_team") or "")))
    return [row for row in out if row[0].exists()]


def issue_research_targets(issue: str, data_dir: Path) -> list[tuple[Path, str, str]]:
    from nutmeg.decision.fact_check import issue_research_by_no

    zdir = Path(data_dir) / "zucai"
    try:
        doc = json.loads((zdir / f"{issue}-issue.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    by_no = {int(m.get("match_no")): m for m in doc.get("matches") or [] if m.get("match_no")}
    out = []
    for no, path in sorted(issue_research_by_no(Path(data_dir), str(issue), doc).items()):
        match = by_no.get(no) or {}
        out.append((path, str(match.get("home_team") or match.get("home") or ""),
                    str(match.get("away_team") or match.get("away") or "")))
    return out


def writeback_targets(store, targets: list[tuple[Path, str, str]], *,
                      dry_run: bool = False) -> dict:
    """逐份研究回写。store 是整文件重写的 JSONL：两轮刷新（不同日子）同时回写会互相覆盖，
    所以整轮持 `<store>/.profile-writeback.lock` 排他锁。"""
    import fcntl

    if dry_run:
        return _writeback_targets(store, targets, dry_run=True)
    Path(store.base).mkdir(parents=True, exist_ok=True)
    with (Path(store.base) / ".profile-writeback.lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        return _writeback_targets(store, targets, dry_run=False)


def _writeback_targets(store, targets: list[tuple[Path, str, str]], *,
                       dry_run: bool) -> dict:
    total = {"files": 0, "written": 0, "planned": [], "skipped": []}
    seen: set[Path] = set()
    for path, home, away in targets:
        if path in seen or ".rejected" in path.name:
            continue
        seen.add(path)
        try:
            research = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            total["skipped"].append(f"{path.name}: 读不出")
            continue
        if not isinstance(research, dict):
            continue
        home_id, away_id = _team_ids(home, away)
        report = writeback_research(store, research, home_id=home_id, away_id=away_id,
                                    origin=path.name, dry_run=dry_run)
        total["files"] += 1
        total["written"] += report["written"]
        total["planned"] += report["planned"]
        total["skipped"] += [f"{path.name} {s}" for s in report["skipped"]]
    return total
