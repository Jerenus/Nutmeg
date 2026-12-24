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
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

from nutmeg.decision.store import writes

STANDING = "standing"
TIMELY = "timely"

# ── 分类表（按序匹配 key 的小写形式；先中先得）─────────────────────────────────────
# (族, 类, 正则)。族名进笔记的 `family` 字段；时效族的有效期见 TTL_DAYS。
# 依据：2026-12-14 全库 3,088 条笔记的 key 前缀普查（387 个去日期前缀）。
# 第一版表（2026-12-14/15）。迁移（`plan_reclassify`）用它认出「库里的 family/kind 是按表自动
# 补的」——只有这样的笔记才按新表改族，人手设过的不动。
RULES_V1: tuple[tuple[str, str, str], ...] = (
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

# 第二版补的几条（2026-12-15 Jun「常设笔记被取代的漏洞补上」）：键名带完整日期、按键名就能认出
# 是伤停 / 名单 / 帅位的，从常设挪进时效族。排在第一版前面（先中先得）。拿不准的（键名只是球员名，
# 如 `adingra_2026_10_14`）不进表，列清单由人定（`decision-profile-reclassify --overrides`）。
RULES_V2_PREPEND: tuple[tuple[str, str, str], ...] = (
    # 帅位状态（悬空、下课传闻）：一时的，不是「谁是主帅」的定论；不参与主帅主题的取代
    ("coach_status", TIMELY, r"^(coach|manager|head_coach)_status([_-]\d|$)"),
    # 门将个人出场状态（gk_henderson_2026_10_31「伤愈归队」）；gk_injuries 仍归伤停
    ("lineup", TIMELY, r"^gk_(?!injur)[a-z]"),
    # 某天的名单快照（squad_2026_10_28「本场首发中卫、某某伤缺」）
    ("squad_status", TIMELY, r"^squad[_-]20\d{2}[_-]\d{2}[_-]\d{2}$"),
    # 带日期的欧战名单条（uel_squad_2026_12_10）；不带日期的报名条仍是赛季级常设
    ("uefa_squad", TIMELY,
     r"(uefa_list|uefa_registration|uel_squad|ucl_squad|uecl_squad).*20\d{2}[_-]\d{2}[_-]\d{2}"),
    # 本季近况数字（2026-12-22，`form_facts.py` 写）：先于 form 拦下，不与研究写的近况互相取代
    ("form_facts", TIMELY, r"^form_facts([_-]|$)"),
    # 比赛形状四象限（2026-12-22，`match_shape.py` 写）
    ("match_shape", TIMELY, r"^match_shape([_-]|$)"),
    # 截至某轮的主/客场战绩：积分榜的一部分
    ("standing", TIMELY, r"^(home|away)_record[_-]20\d{2}[_-]\d{2}[_-]\d{2}"),
)
RULES: tuple[tuple[str, str, str], ...] = RULES_V2_PREPEND + RULES_V1
_COMPILED = tuple((family, kind, re.compile(pattern)) for family, kind, pattern in RULES)
_COMPILED_V1 = tuple((family, kind, re.compile(pattern)) for family, kind, pattern in RULES_V1)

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
    "coach_status": 21,      # 帅位悬空 / 下课传闻：三周内要么落定要么另写新笔记
    "squad_status": 21,      # 某天的名单快照，与首发同口径
    "uefa_squad": 30,        # 带日期的欧战名单条（冬窗前后会重报）
    "postmatch": 21,         # 赛后表现（最近一场）：国家队窗口两周多，21 天内仍是「上一场」
    "league_recent": 14,     # 联赛近两周读数
    "match_shape": 45,       # 比赛形状四象限：读图的横轴会旧（Jun 2026-12-22 定 45 天）
    "form_facts": 7,         # 本季近况数字：联赛一周一轮，满七天多半又踢过一场，该重算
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


def classify(key: str, *, version: int = 2) -> tuple[str, str]:
    """key → (族, 类)。表外的 key 归常设、族＝去日期后的 key（照发，与旧行为一致）。
    `version=1` 按第一版表（迁移判「库里的族是不是按表自动补的」用）。"""
    text = (key or "").strip().lower()
    if text.startswith("tag:"):
        return text, (STANDING if text in STANDING_TAGS else TIMELY)
    for family, kind, pattern in (_COMPILED_V1 if version == 1 else _COMPILED):
        if pattern.search(text):
            return family or base_key(text), kind
    return base_key(text), STANDING


MANUAL = "manual"
"""`classified_by` 取这个值＝人定的族/类（`--kind/--family`、迁移的人审清单），永远以笔记为准。"""


def note_family(note: dict) -> tuple[str, str]:
    """笔记的 (族, 类)。笔记自带的 `family`/`kind` 优先；但若它们恰是第一版表按 key 自动补的
    （与 `classify(key, version=1)` 相同、又没标 `classified_by=manual`），按现行表重算——
    分类表修订后不必等迁移改库就生效，人手定过的不受影响。"""
    key = str(note.get("key") or "")
    family, kind = classify(key)
    stored = (str(note.get("family") or ""), str(note.get("kind") or ""))
    if not any(stored):
        return family, kind
    if note.get("classified_by") != MANUAL and stored == classify(key, version=1):
        return family, kind
    return stored[0] or family, stored[1] or kind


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
    caveat: tuple = ()   # 进提示时附的说明：("coach", 本条日期, 主帅记录 key, 主帅记录日期)
    review: tuple = ()   # 点名类常设画像的时效标注：(起算日, 距今天数, 是否已超 REVIEW_DAYS)
    alerts: tuple = ()   # 赛程笔记过期、伤停与首发矛盾的标注（`profile_alerts`）

    @property
    def current(self) -> bool:
        return self.status == "current"

    @property
    def timely(self) -> bool:
        return self.kind == TIMELY


TOPICS: dict[str, str] = {"coach_system": "head_coach", "coach": "head_coach"}
"""跨族的同一主题（2026-12-15）：同主题里更新的笔记取代更旧的。主帅是最明确的一类——带日期的
主帅记录 `coach_<日>`（换帅、确认现任）取代季前 `coach_system_<赛季>` 里的「现任主帅」，反过来
新赛季的 `coach_system` 也取代上季的 `coach_<日>`。帅位悬空（`coach_status_<日>`）是时效族，
不在这个主题里，不会把现任主帅的定论挤掉。"""

COACH_SENSITIVE = frozenset({"cohesion", "attack_profile", "defence_profile", "squad_spine",
                             "system_profile", "style_profile"})
"""体系类季前画像：写在最新主帅记录之前的，**不隐藏**，进提示时标「写于主帅记录之前」——
里面的名单、上季数据仍是事实，只有顺带提到的主帅与体系要以新记录为准。记录类的季前笔记
（strength_baseline、home_away_profile、summer_window）是上季与转会窗的事实，换帅不改它们，
不标。"""

CONFIRMS_COACH = "confirms_coach"
"""主帅记录上的显式标记（2026-12-15）：`{"coach": 主帅名, "basis": 依据, "by", "at"}`——这条只是
确认季前写的主帅仍在任，**不是换帅**：它照常取代更旧的 `coach_<日>`，但不取代 `coach_system`、不让
体系类季前画像加「写于主帅记录之前」。没有这个标记的主帅记录默认按换帅处理。"""

COACH_CAVEAT_ZH = "写于 {d}，早于主帅记录 {k}（{c}）；涉及主帅与体系的说法以该条为准"
COACH_CAVEAT_EN = ("written {d}, before the head-coach record {k} ({c}); "
                   "anything about the coach or system defers to that record")

REVIEW_FAMILIES = frozenset({"squad_spine", "defence_profile", "attack_profile", "cohesion",
                             "system_profile", "style_profile", "strengths", "weaknesses",
                             "squad_changes"})
"""点了人名的常设画像（中轴、防线、进攻、名单连续性）：人员会变，写了很久没有更新或确认的，进提示
时标写入日期和「只当线索」（2026-12-19，季前种子按上季出场写的中轴条四个月没换掉，26187 场 7）。
记录类常设笔记（上季战绩、主客场、夏窗）是写定的历史事实，不标。"""

REVIEW_DAYS = 45
"""点名类常设画像多久没更新或确认就标「只当线索」。机器默认（约一个半月、六到七轮联赛），没回测；
环境变量 `NUTMEG_PROFILE_REVIEW_DAYS` 覆盖。"""

CONFIRMED_AT = "confirmed_at"
"""笔记上的确认日期（YYYY-MM-DD）：有人核过这条仍然成立、内容不用改时写它，按它重新起算。"""

REVIEW_MARK_ZH = "写于 {d}"
REVIEW_STALE_ZH = "写于 {d}，{n} 天没有更新或确认：只当线索，人员以本季事实为准"
REVIEW_MARK_EN = "written {d}"
REVIEW_STALE_EN = ("written {d}, not updated or confirmed for {n} days: a lead only; "
                   "go by this season's facts for who plays")


def review_days() -> int:
    raw = (os.environ.get("NUTMEG_PROFILE_REVIEW_DAYS") or "").strip()
    return int(raw) if raw.isdigit() else REVIEW_DAYS


def _key_day(note: dict) -> str:
    match = _DATE_IN_KEY.search(str(note.get("key") or ""))
    if not match or not match.group(3):
        return ""
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def _rank(row: dict) -> tuple:
    """同一槽位里谁新：先比事实日期 as_of；相同再比写入时刻（`updated_at`，没有就用键名里的
    日期，再没有就用 `at`）。两项全同（同一次回写落的两条）视为同一批，一起留。"""
    note = row["note"]
    written = str(note.get("updated_at") or "") or _key_day(note) or str(note.get("at") or "")
    return (row["as_of"], written)


def _topic(family: str) -> str:
    return TOPICS.get(family, family)


def _superseder(note: dict, live_by_key: dict[str, dict],
                claims: dict[str, dict]) -> dict | None:
    """显式取代标记：本条带 `superseded_by`、或别的在世笔记的 `supersedes` 点了本条。
    取代者须仍在 store 且没退役（被判错退役了，原笔记自动回来）；取代者过期不影响。"""
    stamp = note.get("superseded_by")
    if isinstance(stamp, dict) and str(stamp.get("key") or "") in live_by_key:
        return stamp
    return claims.get(str(note.get("key") or ""))


def assess_notes(notes: list[dict] | None, today: date) -> list[NoteStatus]:
    """逐条判定：这条笔记今天还进不进提示，不进的理由是什么。顺序与输入一致。

    取代按确定的规则，不看正文：
    - 显式标记：`superseded_by` / 新笔记的 `supersedes`；
    - 时效族：全队口径的更新笔记取代本族更旧的；单人笔记只被同 key 族（去日期 key 相同）的更新
      版本或更新的全队口径笔记取代；比它新的研究状态快照覆盖排名、伤停、近况、首发四族；
    - 常设族：同 key 族的更新版本取代旧的；「一时一个真值」的几族（含主帅主题）更新的取代旧的。
    「更新」先比事实日期，同日再比写入时刻（`_rank`）；两项全同的同批笔记一起留。"""
    ttl = ttl_days()
    rows: list[dict] = []
    for note in notes or []:
        if not isinstance(note, dict):
            continue
        family, kind = note_family(note)
        rows.append({"note": note, "family": family, "kind": kind, "as_of": note_date(note)})
    live = [r for r in rows if not is_retired(r["note"])]
    live_by_key = {str(r["note"].get("key") or ""): r["note"] for r in live}
    claims: dict[str, dict] = {}
    for row in live:
        for target in row["note"].get("supersedes") or []:
            claims.setdefault(str(target), {"key": str(row["note"].get("key") or ""),
                                            "reason": "新笔记标明取代本条"})
    top: dict[str, tuple] = {}            # 族 / 主题 → 最新一条全队口径笔记的 (rank, row)
    top_key: dict[tuple, tuple] = {}      # (族, 去日期 key) → 最新的 (rank, row)
    for row in live:
        row["general"] = _is_general(row["family"], row["note"])
        if row["as_of"] is None or row["note"].get("closed"):
            continue
        rank = _rank(row)
        slot = (row["family"], base_key(str(row["note"].get("key") or "")))
        if slot not in top_key or rank > top_key[slot][0]:
            top_key[slot] = (rank, row)
        if row["kind"] == TIMELY and row["general"]:
            group = row["family"]
        elif row["kind"] == STANDING and row["family"] in _SINGLE_VALUED:
            group = _topic(row["family"])
        else:
            continue
        if group not in top or rank > top[group][0]:
            top[group] = (rank, row)
        if group == "head_coach" and not row["note"].get(CONFIRMS_COACH):
            # 只算「换帅」的主帅记录：确认同一主帅的不取代 coach_system、不触发标注
            if "head_coach_change" not in top or rank > top["head_coach_change"][0]:
                top["head_coach_change"] = (rank, row)
    state_day = top["state"][1]["as_of"] if "state" in top else None
    coach_top = top.get("head_coach", (None, None))[1]
    change_top = top.get("head_coach_change", (None, None))[1]
    out: list[NoteStatus] = []
    for row in rows:
        note, family, kind, as_of = row["note"], row["family"], row["kind"], row["as_of"]

        def make(status: str, reason: str = "", caveat: tuple = (), *, _n=note, _f=family,
                 _k=kind, _d=as_of) -> NoteStatus:
            return NoteStatus(_n, _f, _k, _d, status, reason, caveat)

        if is_retired(note):
            retired = note.get("retired") or {}
            out.append(make("retired", str(retired.get("reason") or "")))
            continue
        if note.get("closed"):
            # 观察项结案（`postmatch.close_watches`）：留在 store 作历史，不进提示
            closed = note.get("closed") or {}
            out.append(make("closed", f"{closed.get('verdict', '')} · {closed.get('at', '')}"))
            continue
        stamp = _superseder(note, live_by_key, claims)
        if stamp is not None:
            reason = str(stamp.get("reason") or "").strip()
            out.append(make("superseded", f"被 {stamp.get('key')} 取代"
                                          + (f"：{reason}" if reason else "")))
            continue
        key_slot = top_key.get((family, base_key(str(note.get("key") or ""))))
        newer_same_key = (as_of is not None and key_slot is not None
                          and key_slot[0] > _rank(row))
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
            if newer_same_key:
                out.append(make("superseded", _by(key_slot[1], "同名笔记")))
                continue
            head = top.get(family)
            if head is not None and (
                    head[0] > _rank(row) if row["general"] else head[1]["as_of"] > as_of):
                out.append(make("superseded", _by(head[1], f"同族（{family}）全队口径笔记")))
                continue
            if family in COVERED_BY_STATE and state_day is not None and as_of < state_day:
                out.append(make("superseded", f"被 {state_day} 的研究状态快照（state）取代"))
                continue
            out.append(make("current"))
            continue
        if newer_same_key:
            out.append(make("superseded", _by(key_slot[1], "同名笔记")))
            continue
        head = top.get(_topic(family)) if family in _SINGLE_VALUED else None
        if family == "coach_system":
            head = top.get("head_coach_change")
        if head is not None and as_of is not None and head[0] > _rank(row):
            label = "主帅记录" if _topic(family) == "head_coach" else f"同族（{family}）笔记"
            out.append(make("superseded", _by(head[1], label)))
            continue
        caveat: tuple = ()
        if (family in COACH_SENSITIVE and change_top is not None and as_of is not None
                and change_top["family"] == "coach" and change_top["as_of"] > as_of):
            # 写在换帅记录之前；指向现行的那条主帅记录（可能是换帅后的确认）
            ref = coach_top if coach_top["family"] == "coach" else change_top
            caveat = ("coach", as_of, str(ref["note"].get("key") or ""), ref["as_of"])
        out.append(NoteStatus(note, family, kind, as_of, "current", "", caveat,
                              _review(note, family, as_of, today)))
    return out


def _review(note: dict, family: str, as_of: date | None, today: date) -> tuple:
    """点名类常设画像的时效标注：起算日＝确认日（`confirmed_at`）与事实日期取晚的。"""
    if family not in REVIEW_FAMILIES or as_of is None:
        return ()
    confirmed = _parse_day(str(note.get(CONFIRMED_AT) or ""))
    start = max(as_of, confirmed) if confirmed else as_of
    age = (today - start).days
    return (start, age, age > review_days())


def _by(row: dict, label: str) -> str:
    return f"被{label} {row['note'].get('key')}（{row['as_of']}）取代"


def _is_general(family: str, note: dict) -> bool:
    keys = GENERAL_KEYS.get(family)
    return keys is None or base_key(str(note.get("key") or "")).lower() in keys


_SINGLE_VALUED = frozenset({
    "strength_baseline", "coach_system", "squad_spine", "attack_profile", "defence_profile",
    "home_away_profile", "cohesion", "coach",
})
"""常设族里「同一时刻只有一个真值」的几族：跨赛季、换帅时新笔记取代旧笔记（coach 与
coach_system 同属主帅主题，见 `TOPICS`）。表外的常设笔记各自成族，只被同 key 族的更新版本取代。"""


def select_notes(notes: list[dict] | None, today: date) -> list[NoteStatus]:
    """只留今天还能进提示的笔记（常设照发；时效每族只留最新一天的、未过期的）。"""
    from nutmeg.decision.profile_alerts import alerts

    return [replace(row, alerts=found)
            if (found := alerts(row.note, row.family, row.as_of, notes or [])) else row
            for row in assess_notes(notes, today) if row.current]


def caveat_text(row: NoteStatus, *, lang: str = "zh") -> str:
    """常设笔记进提示时附的说明（目前只有「写于主帅记录之前」一种）；没有返回空串。"""
    if not row.caveat or row.caveat[0] != "coach":
        return ""
    _, day, key, coach_day = row.caveat
    return (COACH_CAVEAT_EN if lang == "en" else COACH_CAVEAT_ZH).format(
        d=day, k=key, c=coach_day)


def review_text(row: NoteStatus, *, lang: str = "zh") -> str:
    """点名类常设画像的日期标注：没超期只写「写于 <日>」；超期写「…只当线索」；别的族返回空串。"""
    if not row.review:
        return ""
    start, age, stale = row.review
    if lang == "en":
        return (REVIEW_STALE_EN if stale else REVIEW_MARK_EN).format(d=start, n=age)
    return (REVIEW_STALE_ZH if stale else REVIEW_MARK_ZH).format(d=start, n=age)


def render_note(row: NoteStatus, *, lang: str = "zh") -> str:
    text = str(row.note.get("note") or "").strip()
    if not row.timely:
        marks = [m for m in (review_text(row, lang=lang), caveat_text(row, lang=lang)) if m]
        if marks:
            mark = "; ".join(marks) if lang == "en" else "；".join(marks)
            return f"{text} ({mark})" if lang == "en" else f"{text}（{mark}）"
        return text
    mark = (STALE_MARK_EN if lang == "en" else STALE_MARK_ZH).format(d=row.as_of)
    if row.alerts:
        from nutmeg.decision.profile_alerts import alert_text

        mark += ("; " if lang == "en" else "；") + alert_text(row.alerts, lang=lang)
    return f"{text}（{mark}）" if lang != "en" else f"{text} ({mark})"


def render_profile(notes: list[dict] | None, today: date, *, lang: str = "zh",
                   keys: bool = False) -> str:
    """研究 brief 的画像段：挑选后的笔记连成一行。`keys=True` 每条前面带 `[key]`——研究声明
    「推翻了哪条旧笔记」（`premise_corrections[].supersedes`）只能从这里给它看的键里选。"""
    return "；".join((f"[{row.note.get('key')}] " if keys else "") + render_note(row, lang=lang)
                    for row in select_notes(notes, today))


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


@writes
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


@writes
def restore_note(store, *, key: str, by: str, reason: str = "",
                 league_id: str | None = None, team_id: str | None = None) -> str:
    cls, entity = _entity(store, league_id=league_id, team_id=team_id)
    notes = list(entity.profile_notes)
    index = _find(notes, key)
    if index < 0:
        raise ValueError(f"{entity.id} 没有 key={key} 的笔记")
    if not is_retired(notes[index]) and not notes[index].get("superseded_by"):
        return f"{cls.__name__} {entity.id}: {key} 没有退役也没被标取代，未改"
    stamp = now_iso()
    # 恢复同时撤掉显式取代标记（规则判定的取代不在笔记上，恢复不了——要改就退役取代者）
    note = {k: v for k, v in notes[index].items() if k not in ("retired", "superseded_by")}
    note["history"] = [*(note.get("history") or []),
                       {"op": "restore", "at": stamp, "by": by, "reason": reason}]
    note["updated_at"] = stamp
    notes[index] = note
    store.upsert(cls.from_dict({**entity.to_dict(), "profile_notes": notes}))
    return f"{cls.__name__} {entity.id}: {key} 已恢复"


# ── 一次性清理（迁移归类 + 退役已取代/过期的时效笔记）──────────────────────────────

LIFECYCLE_FAMILIES = frozenset({"postmatch", "observation", "form_facts"})
"""`form_facts` 也不退役：它取代了季前的数字类笔记，退役取代者会让季前那条重新进提示。
赛后表现与观察项由 `postmatch` 管生命周期：被新一场取代的赛后笔记是观察项的历史依据，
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


@writes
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


# ── 迁移：分类表第二版 + 人审清单（2026-12-15）──────────────────────────────────────

SEASON_FAMILIES = frozenset({
    "strength_baseline", "coach_system", "squad_spine", "attack_profile", "defence_profile",
    "home_away_profile", "cohesion", "coach", "summer_window", "style", "squad_core"})
"""季前 / 主帅这几族本来就是常设，键名带日期（cohesion_2026_08_20、coach_2026_11_16）是写入日，
不算「疑似错标」。"""

_FULL_DATE = re.compile(r"20\d{2}[_-]\d{2}[_-]\d{2}")


def load_overrides(path: Path | None) -> dict[tuple[str, str], dict]:
    """人审清单（JSON 数组），每行一件事，按 (实体 id, 笔记 key) 认：

    - 改族：`{"id", "key", "family", "kind": standing|timely, "reason"}`
      → 标 `classified_by=manual`；
    - 确认同一主帅：`{"id", "key", "confirms_coach": 主帅名, "basis": 依据}` → 主帅记录盖
      `confirms_coach`，不取代 coach_system、不触发标注（见 `CONFIRMS_COACH`）；
    - 显式取代：`{"id", "key", "superseded_by": 取代者 key, "reason"}` → 盖 `superseded_by`；
    - 撤销取代（2026-12-15）：`{"id", "key", "restore": true, "reason"}` → 撤掉这条上的
      `superseded_by`、把它从同实体别的笔记的 `supersedes` 里删掉，`history` 记 `unsupersede`；
      之后研究声明不能再取代它（`_protected`）。规则判定的取代（主帅话题、同名笔记）撤不了，
      主帅那类用确认主帅行，其余退役取代者。"""
    if path is None:
        return {}
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    out: dict[tuple[str, str], dict] = {}
    for row in rows:
        ops = [op for op in ("family", CONFIRMS_COACH, "superseded_by", "restore")
               if row.get(op)]
        if len(ops) != 1:
            raise ValueError("人审清单每行只做一件事（family / confirms_coach / superseded_by"
                             f" / restore）：{row}")
        if ops[0] == "family" and row.get("kind") not in (STANDING, TIMELY):
            raise ValueError(f"人审清单改族行 kind 不合法：{row}")
        if ops[0] == CONFIRMS_COACH and not str(row.get("basis") or "").strip():
            raise ValueError(f"确认主帅要写依据（basis）：{row}")
        key = (str(row["id"]), str(row["key"]))
        if key in out:
            raise ValueError(f"人审清单同一条笔记出现两次：{key}")
        out[key] = {**row, "op": ops[0]}
    return out


def plan_reclassify(store, *, overrides: dict | None = None) -> dict:
    """全库预演：哪些笔记会改族（按第二版表 / 按人审清单），哪些主帅记录标「确认同一主帅」、
    哪些标显式取代，哪些疑似错标但拿不准、原样列出。

    返回 {"reclassify", "override", "confirm", "supersede", "uncertain", "missing"}，每行
    {cls, id, name_zh, key, at, from, to, note, ...}。不写库。"""
    from nutmeg.decision.ontology import League, Team

    overrides = overrides or {}
    plan: dict[str, list[dict]] = {name: [] for name in (
        "reclassify", "override", "confirm", "supersede", "restore", "uncertain", "missing")}
    seen: set[tuple[str, str]] = set()
    for cls in (Team, League):
        for entity in sorted(store.load(cls), key=lambda o: o.id):
            keys = {str(n.get("key") or "") for n in entity.profile_notes if isinstance(n, dict)}
            claimed: dict[str, list[str]] = {}
            for other in entity.profile_notes:
                if isinstance(other, dict) and not is_retired(other):
                    for target in supersede_targets(other):
                        claimed.setdefault(target, []).append(str(other.get("key") or ""))
            for note in entity.profile_notes:
                if not isinstance(note, dict):
                    continue
                key = str(note.get("key") or "")
                stored = (str(note.get("family") or ""), str(note.get("kind") or ""))
                row = {"cls": cls.__name__, "id": entity.id, "name_zh": entity.name_zh,
                       "key": key, "at": str(note.get("at") or ""), "from": list(stored),
                       "retired": is_retired(note), "note": str(note.get("note") or "")}
                manual = overrides.get((entity.id, key))
                if manual is not None:
                    seen.add((entity.id, key))
                    reason = str(manual.get("reason") or "")
                    if manual["op"] == "family":
                        target = (str(manual["family"]), str(manual["kind"]))
                        if target != stored or note.get("classified_by") != MANUAL:
                            plan["override"].append({**row, "to": list(target),
                                                     "reason": reason})
                        continue
                    if manual["op"] == "restore":
                        stamp = (note.get("superseded_by") or {}).get("key")
                        claims = claimed.get(key, [])
                        locked = any(isinstance(h, dict) and h.get("op") == "unsupersede"
                                     for h in note.get("history") or [])
                        if stamp or claims or not locked:
                            plan["restore"].append({**row, "superseded_by": stamp or "",
                                                    "claimed_by": claims, "reason": reason})
                    elif manual["op"] == CONFIRMS_COACH:
                        if note_family(note)[0] != "coach":
                            raise ValueError(f"{entity.id} {key} 不是主帅记录，不能标确认主帅")
                        mark = (note.get(CONFIRMS_COACH) or {})
                        if (mark.get("coach"), mark.get("basis")) != (
                                manual[CONFIRMS_COACH], manual["basis"]):
                            plan["confirm"].append({**row, "coach": manual[CONFIRMS_COACH],
                                                    "basis": manual["basis"]})
                    else:
                        target_key = str(manual["superseded_by"])
                        if target_key not in keys or target_key == key:
                            raise ValueError(f"{entity.id} 没有可作取代者的 {target_key}")
                        if (note.get("superseded_by") or {}).get("key") != target_key:
                            plan["supersede"].append({**row, "superseded_by": target_key,
                                                      "reason": reason})
                effective = note_family(note)
                if effective != stored:
                    plan["reclassify"].append({**row, "to": list(effective)})
                    continue
                if manual is not None:
                    continue
                # 键名带完整日期的常设笔记疑似「某天的情况」：季前族里只有 cohesion / coach 的
                # 惯例是键名带写入日，其余季前族（squad_spine_2026_11_29）带日期也算疑似
                if (effective[1] == STANDING and not is_retired(note)
                        and (effective[0] not in SEASON_FAMILIES
                             or effective[0] not in ("cohesion", "coach"))
                        and _FULL_DATE.search(key) and note.get("classified_by") != MANUAL):
                    plan["uncertain"].append({**row, "to": list(effective)})
    plan["missing"] = [{"id": i, "key": k} for (i, k) in overrides if (i, k) not in seen]
    return plan


@writes
def apply_reclassify(store, *, by: str, overrides: dict | None = None) -> dict:
    """执行 `plan_reclassify`：改 `family`/`kind`（人审的另标 `classified_by=manual`）、盖
    `confirms_coach`、盖 `superseded_by`，每样都在 `history` 记一笔。笔记内容、日期、退役状态
    一概不动；拿不准的不动。人审清单里有库中找不到的笔记就整批不写。"""
    from nutmeg.decision.ontology import League, Team

    plan = plan_reclassify(store, overrides=overrides)
    if plan["missing"]:
        raise ValueError(f"人审清单里有库中没有的笔记：{plan['missing']}")
    todo: dict[tuple[str, str], list[tuple[str, dict]]] = {}
    for name in ("reclassify", "override", "confirm", "supersede", "restore"):
        for row in plan[name]:
            todo.setdefault((row["id"], row["key"]), []).append((name, row))
    restoring: dict[str, set[str]] = {}
    for row in plan["restore"]:
        restoring.setdefault(row["id"], set()).add(row["key"])
    stamp = now_iso()
    stats = {name: len(plan[name]) for name in ("reclassify", "override", "confirm",
                                                "supersede", "restore")}
    stats["entities"] = 0
    for cls in (Team, League):
        for entity in store.load(cls):
            notes, changed = [], False
            for note in entity.profile_notes:
                dropped = (set(supersede_targets(note)) & restoring.get(entity.id, set())
                           if isinstance(note, dict) else set())
                if dropped:
                    # 撤销取代：取代者身上的声明也撤掉，否则它仍会把那几条判成「被取代」
                    note = {**note, "supersedes": [k for k in supersede_targets(note)
                                                   if k not in dropped],
                            "history": [*(note.get("history") or []),
                                        {"op": "drop_supersedes", "keys": sorted(dropped),
                                         "at": stamp, "by": by}]}
                    changed = True
                hits = isinstance(note, dict) and todo.get((entity.id, str(note.get("key"))))
                for name, row in hits or []:
                    history = list(note.get("history") or [])
                    if name in ("reclassify", "override"):
                        family, kind = row["to"]
                        history.append({"op": "reclassify", "at": stamp, "by": by,
                                        "from": row["from"], "to": [family, kind],
                                        "reason": row.get("reason") or "分类表第二版"})
                        note = {**note, "family": family, "kind": kind, "history": history}
                        if name == "override":
                            note["classified_by"] = MANUAL
                    elif name == "restore":
                        history.append({"op": "unsupersede", "at": stamp, "by": by,
                                        "previous": note.get("superseded_by"),
                                        "reason": row.get("reason") or "人审撤销取代"})
                        note = {k: v for k, v in note.items() if k != "superseded_by"}
                        note["history"] = history
                    elif name == "confirm":
                        mark = {"coach": row["coach"], "basis": row["basis"], "by": by,
                                "at": stamp}
                        history.append({"op": "confirm_coach", **mark})
                        note = {**note, CONFIRMS_COACH: mark, "history": history}
                    else:
                        mark = {"key": row["superseded_by"], "at": stamp, "by": by,
                                "reason": row.get("reason") or "人审清单标明取代"}
                        history.append({"op": "supersede", **mark})
                        note = {**note, "superseded_by": mark, "history": history}
                    changed = True
                notes.append(note)
            if changed:
                store.upsert(cls.from_dict({**entity.to_dict(), "profile_notes": notes}))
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


# ── 研究回写不盖库里更新的同名笔记（2026-12-19 26187 场 7）─────────────────────────
# 事故：12:30 的 `research refresh --day` 用 10:37 落盘的研究把 11:48 / 12:11 终审手改的
# 勒沃库森、法兰克福 state / availability 同 key 覆盖回旧文字（「缺泰里耶」复活）。规则：
# 同 key、内容不同时，库里那条**没有研究来源**（人工、终审、赛后写的），或它的写入时刻
# （`updated_at`）**晚于**这份研究的落盘时刻 → 不覆盖，回写结果逐条报「跳过：库里更新」；
# 研究比库里那条新 → 照旧覆盖。内容相同的照旧静默跳过（重复 refresh 结果不变）。
SKIP_NEWER = "跳过：库里更新"


def _research_source(note: dict) -> bool:
    """库里这条是不是研究回写的。研究回写盖 `source`＝研究文件名（或 `research`，可带
    `#premise_corrections`）；人工 `--add-note`、终审、种子不带 `source`；赛后的是 `postmatch…`。
    """
    source = str(note.get("source") or "").strip()
    return bool(source) and not source.startswith("postmatch")


def _instant(text: str) -> datetime | None:
    from nutmeg.decision.bj_time import BJ

    try:
        value = datetime.fromisoformat(str(text or "").strip())
    except ValueError:
        return None
    return value.replace(tzinfo=BJ) if value.tzinfo is None else value


def research_landed_at(research: dict, *, path: Path | None = None) -> datetime | None:
    """这份研究的落盘时刻：`captured_at`（`research run` 落盘时盖）与文件修改时刻取晚的；
    两样都没有 → None（无从比较，研究写的旧条照旧可覆盖，人工条仍不盖）。"""
    from nutmeg.decision.bj_time import BJ

    stamps = [t for t in (_instant(str(research.get("captured_at") or "")),) if t]
    if path is not None:
        try:
            stamps.append(datetime.fromtimestamp(Path(path).stat().st_mtime, BJ))
        except OSError:
            pass
    return max(stamps) if stamps else None


def keep_newer(prior: dict | None, note: dict, landed: datetime | None) -> str:
    """研究要写 `note`、库里同 key 是 `prior`：该跳过就返回原因（`SKIP_NEWER` 开头），否则空串。"""
    if prior is None or _same(prior, note):
        return ""
    if not _research_source(prior):
        return f"{SKIP_NEWER}（库里那条不是研究写的：人工或终审）"
    written = _instant(str(prior.get("updated_at") or ""))
    if written is not None and landed is not None and written > landed:
        return (f"{SKIP_NEWER}（库里 {written.isoformat(timespec='seconds')} 写入，"
                f"晚于研究落盘 {landed.isoformat(timespec='seconds')}）")
    return ""


def _guard_newer(store, cls, entity_id: str, notes: list[dict], landed: datetime | None,
                 report: dict) -> list[dict]:
    """滤掉会盖掉库里更新笔记的那几条，逐条记进 `report["skipped"]`；返回仍要写的。"""
    entity = store.get(cls, entity_id)
    if entity is None or not notes:
        return notes
    existing = {str(n.get("key") or ""): n for n in entity.profile_notes if isinstance(n, dict)}
    keep = []
    for note in notes:
        why = keep_newer(existing.get(note["key"]), note, landed)
        if why:
            report["skipped"].append(f"{entity_id} {note['key']}: {why}")
        else:
            keep.append(note)
    return keep


def write_notes(store, *, team_id: str, notes: list[dict]) -> int:
    """把回写笔记落到一支队上。同 key、同内容的已在（含已退役）→ 跳过，不刷 updated_at、
    不复活退役；内容不同的同 key 笔记照常覆盖。返回实际写入条数。"""
    from nutmeg.decision.ontology import Team

    return write_entity_notes(store, Team, team_id, notes)


@writes
def write_entity_notes(store, cls, entity_id: str, notes: list[dict]) -> int:
    """`write_notes` 的通用版（球队或联赛）。

    2026-12-15 起两件事随写入一起做：
    - 新笔记带 `supersedes: [key, ...]`（显式取代标记）→ 那几条盖 `superseded_by`（谁、何时、
      依据），不删、不进提示，`decision-profile` 列表里照列并标明被谁取代；
    - 同 key 覆盖一条**常设**笔记且内容不同 → 旧版本记进新笔记的 `history`（op=replace），
      原文可查。"""
    from nutmeg.decision.entities import merge_profile_notes

    entity = store.get(cls, entity_id)
    if entity is None or not notes:
        return 0
    existing = {str(n.get("key") or ""): n for n in entity.profile_notes if isinstance(n, dict)}
    stamp = now_iso()
    fresh = []
    for note in notes:
        prior = existing.get(note["key"])
        if prior is not None and _same(prior, note):
            continue
        row = {**note, "updated_at": stamp}
        if (prior is not None and note_family(prior)[1] == STANDING
                and not is_retired(prior)):
            row["history"] = [*(prior.get("history") or []), *(note.get("history") or []),
                              {"op": "replace", "at": stamp,
                               "by": str(note.get("source") or "writeback"),
                               "previous": {k: prior.get(k) for k in ("note", "evidence", "at")}}]
        fresh.append(row)
    if not fresh:
        return 0
    merged = merge_profile_notes(entity.profile_notes, fresh)
    for row in fresh:
        merged = stamp_superseded(merged, row, at=stamp)
    store.upsert(cls.from_dict({**entity.to_dict(), "profile_notes": merged}))
    return len(fresh)


def supersede_targets(note: dict) -> list[str]:
    raw = note.get("supersedes") or []
    if isinstance(raw, str):
        raw = [part for part in re.split(r"[,，\s]+", raw) if part]
    return [str(k).strip() for k in raw if str(k).strip()]


def stamp_superseded(notes: list[dict], by_note: dict, *, at: str | None = None,
                     by: str = "", reason: str = "") -> list[dict]:
    """把 `by_note.supersedes` 点名的笔记盖上 `superseded_by`（不删）。点名的 key 不在、已退役、
    或就是它自己的，跳过。返回新的笔记列表。"""
    targets = set(supersede_targets(by_note)) - {str(by_note.get("key") or "")}
    if not targets:
        return notes
    stamp = at or now_iso()
    who = by or str(by_note.get("source") or "writeback")
    source = str(by_note.get("source") or "")
    why = reason or (f"{by_note.get('key')}（{by_note.get('at') or ''}）标明取代本条"
                     + (f"，出自 {source}" if source else ""))
    out = []
    for note in notes:
        if (isinstance(note, dict) and str(note.get("key") or "") in targets
                and not is_retired(note)):
            mark = {"key": str(by_note.get("key") or ""), "at": stamp, "by": who,
                    "reason": why}
            note = {**note, "superseded_by": mark, "updated_at": stamp,
                    "history": [*(note.get("history") or []), {"op": "supersede", **mark}]}
        out.append(note)
    return out


@writes
def supersede_note(store, *, key: str, superseded_by: str, by: str, reason: str = "",
                   league_id: str | None = None, team_id: str | None = None) -> str:
    """手工标「被取代」：`key` 那条被同一实体的 `superseded_by` 那条取代（两条都得在）。"""
    if not by.strip():
        raise ValueError("--by 必填（谁标的）")
    cls, entity = _entity(store, league_id=league_id, team_id=team_id)
    notes = list(entity.profile_notes)
    if _find(notes, key) < 0:
        raise ValueError(f"{entity.id} 没有 key={key} 的笔记")
    newer = _find(notes, superseded_by)
    if newer < 0 or superseded_by == key:
        raise ValueError(f"{entity.id} 没有可作取代者的 key={superseded_by}")
    if is_retired(notes[_find(notes, key)]):
        return f"{cls.__name__} {entity.id}: {key} 已退役，未改"
    updated = stamp_superseded(notes, {**notes[newer], "supersedes": [key]}, by=by,
                               reason=reason)
    store.upsert(cls.from_dict({**entity.to_dict(), "profile_notes": updated}))
    return f"{cls.__name__} {entity.id}: {key} 已标为被 {superseded_by} 取代"


# ── 研究声明的取代（2026-12-15，Jun「研究纠正画像时写明推翻了哪条旧笔记」）────────────────

SUPERSEDE_LOG = "research-supersede-log.jsonl"
"""研究声明取代的留痕（store 目录下）：每条写进 store 的研究纠正若带 `supersedes`、或是主帅
记录，记一行——收下哪几条、丢弃哪几条（为什么）、和人审冲突的、需人看的。只追加。"""

RESEARCH_SUPERSEDE_REVIEW_OVER = 3
"""同一份研究对同一实体一次取代超过这么多条：照常执行，但列进「需人看」。"""


def _protected(note: dict) -> str:
    """人审定过、研究声明不能推翻的笔记：人审保持常设、人定的「确认同一主帅」、人审撤销过取代
    的。返回理由（空串＝不受保护）。"""
    if note.get("classified_by") == MANUAL and note_family(note)[1] == STANDING:
        return "人审定为常设"
    mark = note.get(CONFIRMS_COACH)
    if isinstance(mark, dict) and mark.get("source") != "research":
        return "人审确认同一主帅"
    if any(isinstance(h, dict) and h.get("op") == "unsupersede"
           for h in note.get("history") or []):
        return "人审撤销过对它的取代"
    return ""


def vet_research_supersedes(notes: list[dict] | None, new_note: dict,
                            requested) -> dict:
    """研究声明的 `supersedes` 写库前校验——宁可不取代，也不错取代。

    只收：同一实体里有这个 key、不是本条自己、没退役、今天（本条日期）仍是现行笔记、事实日期
    不晚于本条、没被人审保护。其余丢弃并写明理由，不报错。返回
    {"accepted": [key], "dropped": [{key, reason}], "conflicts": [{key, reason}]}。"""
    own = str(new_note.get("key") or "")
    day = _parse_day(str(new_note.get("at") or ""))
    if day is None:
        from nutmeg.decision.bj_time import today_bj

        day = date.fromisoformat(str(today_bj())[:10])
    by_key = {str(n.get("key") or ""): n for n in notes or [] if isinstance(n, dict)}
    status = {str(r.note.get("key") or ""): r for r in assess_notes(list(by_key.values()), day)}
    out: dict = {"accepted": [], "dropped": [], "conflicts": []}
    for key in dict.fromkeys(supersede_targets({"supersedes": requested})):
        target = by_key.get(key)
        if key == own:
            out["dropped"].append({"key": key, "reason": "就是本条自己"})
        elif target is None:
            out["dropped"].append({"key": key, "reason": "本实体没有这个 key"})
        elif is_retired(target):
            out["dropped"].append({"key": key, "reason": "已退役"})
        elif _protected(target):
            out["conflicts"].append({"key": key, "reason": _protected(target)})
        elif (note_date(target) or day) > day:
            out["dropped"].append({"key": key, "reason": f"比本条新（{note_date(target)}）"})
        elif key in status and not status[key].current:
            out["dropped"].append({"key": key, "reason": f"已不在现行画像（{status[key].reason
                                                                    or status[key].status}）"})
        else:
            out["accepted"].append(key)
    return out


def research_coach_mark(value, *, evidence: str, origin: str) -> dict | None:
    """研究写的 `confirms_coach`（主帅名＝同一主帅仍在任）→ 笔记上的确认标记；`false` 或不写
    → None（按换帅处理）。标记带 `source: research`，人审可以覆盖它，它不能覆盖人审。"""
    if not isinstance(value, str) or not value.strip():
        return None
    return {"coach": value.strip(), "basis": f"研究 {origin}：{evidence}".strip(),
            "by": origin or "research", "at": now_iso(), "source": "research"}


def supersede_log_entry(*, entity_id: str, cls: str, key: str, at: str, origin: str,
                        day: str, requested, vetted: dict, family: str,
                        confirms_coach) -> dict | None:
    """一条研究纠正的留痕；既没声明取代、又不是主帅记录的不记。"""
    requested = list(dict.fromkeys(supersede_targets({"supersedes": requested})))
    if not requested and family != "coach":
        return None
    review = []
    if family == "coach" and confirms_coach is None:
        review.append("主帅记录没写是否同一主帅（按换帅处理：季前体系笔记被取代、体系类画像加标注）")
    if vetted["conflicts"]:
        review.append("研究声明与人审冲突（未执行）")
    return {"logged_at": now_iso(), "day": day, "file": origin, "cls": cls,
            "entity": entity_id, "key": key, "at": at, "requested": requested,
            "accepted": list(vetted["accepted"]), "dropped": list(vetted["dropped"]),
            "conflicts": list(vetted["conflicts"]),
            "confirms_coach": (confirms_coach if family == "coach" else None),
            "needs_review": review}


def log_research_supersedes(store, entries: list[dict]) -> int:
    """追加留痕。同一份研究对同一实体合计收下超过 `RESEARCH_SUPERSEDE_REVIEW_OVER` 条的，
    每行补一条「需人看」。"""
    entries = [e for e in entries if e]
    if not entries:
        return 0
    totals: dict[tuple, int] = {}
    for entry in entries:
        slot = (entry["file"], entry["entity"])
        totals[slot] = totals.get(slot, 0) + len(entry["accepted"])
    for entry in entries:
        count = totals[(entry["file"], entry["entity"])]
        if count > RESEARCH_SUPERSEDE_REVIEW_OVER:
            entry["needs_review"].append(f"一份研究对本队一次取代 {count} 条")
    path = Path(store.base) / SUPERSEDE_LOG
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return len(entries)


def read_supersede_log(store, *, entity: str = "", files=None, day: str = "") -> list[dict]:
    """读留痕（只读）。`files`＝研究文件（`<目录名>/<文件名>`）集合，按期筛用。"""
    path = Path(store.base) / SUPERSEDE_LOG
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if ((entity and row.get("entity") != entity) or (day and row.get("day") != day)
                or (files is not None and row.get("file") not in files)):
            continue
        out.append(row)
    return out


def render_supersede_entry(row: dict) -> str:
    """一行留痕的人话：哪天、哪份研究、哪个队、新笔记推翻了哪条，丢弃 / 冲突 / 需人看。"""
    head = (f"{row.get('day') or '?'} {row.get('file')} {row.get('entity')} "
            f"[{row.get('key')}]")
    parts = []
    if row.get("accepted"):
        parts.append("推翻 " + "、".join(row["accepted"]))
    if row.get("dropped"):
        parts.append("丢弃 " + "、".join(f"{d['key']}（{d['reason']}）" for d in row["dropped"]))
    if row.get("conflicts"):
        parts.append("与人审冲突未执行 " + "、".join(
            f"{d['key']}（{d['reason']}）" for d in row["conflicts"]))
    coach = row.get("confirms_coach")
    if coach is not None or row.get("needs_review"):
        if isinstance(coach, str):
            parts.append(f"确认同一主帅 {coach}")
        elif coach is False:
            parts.append("研究判定已换帅")
    if row.get("needs_review"):
        parts.append("⚠️需人看：" + "；".join(row["needs_review"]))
    return head + "：" + ("；".join(parts) or "无声明")


@writes
def writeback_research(store, research: dict, *, home_id: str | None, away_id: str | None,
                       origin: str = "", fallback_day: str = "", dry_run: bool = False,
                       log_file: str = "", path: Path | None = None) -> dict:
    """一场研究的回写：双方状态快照 + 伤停，外加该研究的 `premise_corrections`。

    纠正里的 `supersedes` 先过 `vet_research_supersedes`，只把收下的 key 写进笔记；主帅记录
    按 `confirms_coach` 盖确认标记。实际写进 store 的，留痕进 `SUPERSEDE_LOG`。
    同 key 库里那条更新（人工 / 终审写的，或写入晚于本研究落盘）→ 不盖，逐条报
    「跳过：库里更新」（`keep_newer`；`path` 给了就把文件修改时刻算进落盘时刻）。"""
    from nutmeg.decision.entities import load_team_alias_table, resolve_team
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.premise_card import collect_corrections, resolve_subject

    report = {"written": 0, "planned": [], "skipped": [], "supersede_log": []}
    landed = research_landed_at(research, path=path)
    for side, team_id in (("home", home_id), ("away", away_id)):
        notes = research_state_notes(research, side, origin=origin, fallback_day=fallback_day)
        if not team_id:
            if notes:
                report["skipped"].append(f"{side}: store 无此队，{len(notes)} 条未写")
            continue
        notes = _guard_newer(store, Team, team_id, notes, landed, report)
        report["planned"] += [(team_id, n["key"]) for n in notes]
        if not dry_run:
            report["written"] += write_notes(store, team_id=team_id, notes=notes)
    corrections = collect_corrections(research)
    to_log: list[dict] = []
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
            entity = store.get(Team, team_id)
            vetted = vet_research_supersedes(entity.profile_notes if entity else [], note,
                                             correction.supersedes)
            if vetted["accepted"]:
                # 纠正点名推翻的旧笔记（校验后收下的）：盖「被取代」，不删（`write_entity_notes`）
                note["supersedes"] = list(vetted["accepted"])
            mark = (research_coach_mark(correction.confirms_coach, evidence=correction.evidence,
                                        origin=origin) if family == "coach" else None)
            if mark:
                note[CONFIRMS_COACH] = mark
            if not _guard_newer(store, Team, team_id, [note], landed, report):
                continue
            entry = supersede_log_entry(
                entity_id=team_id, cls="Team", key=correction.field, at=day,
                origin=log_file or origin, day=research_day(research, fallback_day),
                requested=correction.supersedes, vetted=vetted, family=family,
                confirms_coach=correction.confirms_coach)
            report["planned"].append((team_id, correction.field))
            if entry:
                report["supersede_log"].append(entry)
            if not dry_run:
                wrote = write_notes(store, team_id=team_id, notes=[note])
                report["written"] += wrote
                if wrote and entry:
                    to_log.append(entry)
    if to_log:
        log_research_supersedes(store, to_log)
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


def research_file_tag(path) -> str:
    """留痕里认研究文件的写法：`<所在目录名>/<文件名>`（`zucai/26185-research-m3.json`、
    `2026-12-16/research-周三001.json`）——竞彩研究文件名不带日子，单用文件名会跨天撞名。"""
    path = Path(path)
    return f"{path.parent.name}/{path.name}"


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
    total = {"files": 0, "written": 0, "planned": [], "skipped": [], "supersede_log": []}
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
                                    origin=path.name, dry_run=dry_run,
                                    log_file=research_file_tag(path), path=path)
        total["files"] += 1
        total["supersede_log"] += report["supersede_log"]
        total["written"] += report["written"]
        total["planned"] += report["planned"]
        total["skipped"] += [f"{path.name} {s}" for s in report["skipped"]]
    return total
