"""翻车两步：先疲劳，再看对手能不能抓（2026-12-15 Jun 拍板的读法）。

Jun 的逻辑：**先找疲劳程度高的队，再看对手有没有能力抓住这些弱点；两条都成立，才进入翻车和
反面信号的因子。** 只有疲劳、对手抓不住的不加分，最多在附录写一句。

第一步「疲劳」（每队一个读数，翻车主体是热门，弱方也读）——只用台账与研究里已有的事实，规则写死：

| 信号 | 读法 | 出处 |
|---|---|---|
| 休息 | 休息 ≤3 天，或比对手少休 ≥2 天（两样说的是同一件事，只记一条） | 台账 `rest_days`（与系统一「热门短休」「热门少休」同线）；任一方 >30 天按缺赛程处理（国家队除外：国际比赛日之间隔一个多月是真的）；台账缺时用研究 `<side>_prev.rest_days` 补，读数里写「休息天数取研究」 |
| 密集 | 14 天 4–5 场 | 台账 `matches_14d`（`team_load.CONGESTED`）；>5 场按台账重复计数处理，真实场数不知道＝缺 |
| 周中欧战/杯赛·轮换窗口 | 上一场是洲际或杯赛且休息不超过 4 天；或研究说这一方有轮换窗口 | 2026-12-15 起契约必答 `schedule.<side>_prev`（{date, competition, kind, rest_days, source}，先读 `kind`）与 `schedule.<side>_rotation.window`（yes/no/not_found）；旧研究读 `PREV_KEYS`（`_prev` / `_last` / `_last_match` / `_previous` / `<side>.last` 的字符串，只读第一句，否定说明先剥掉）赛事名 + 台账；`F_rotation` 答这一方，或锚方 `q5_no_rotation_window=false`（q5 的定义就是欧战/杯赛后 ≤4 天，所以并成一条）。研究答了窗口 yes/no，这条就定了：F_rotation（问的是「官方确认轮换」）、q5、上一场只能把它加成「有」，没答的不再算缺 |
| 伤停叠加 | 上面任一条成立、且中轴缺人 | 锚方读 `S_spine_intact=no` 或 `q1_spine=false`；非锚方读 `F_absence_<side>=yes`（只当放大器，不单独算疲劳） |

分级：0 条＝**无**，1 条＝**中**，≥2 条＝**高**。

**缺的读法（2026-12-15 晚 Jun：「缺上一场信息的要记成『缺』，把这个读法改严」）**：每条信号三态——有 / 没有 /
缺。一条信号由几样读数拼成时，任一样「有」就有；每一样都答了「没有」才是没有；其余（有缺、答了的都说没有）
是缺。缺的输入有：台账休息天数（缺或 >30 天）、对手休息天数（自己不短休时才要）、14 天场数（缺或 >5）、
研究上一场（没写、写「没查到」、写在认不出先后的整段赛程里）、上一场是欧战/杯赛但休息天数缺、
`F_rotation` 没答或 unknown、锚方 q5 没答、中轴（只在别的信号成立时才要）。级别按「只数有」(`lo`) 与
「缺全当有」(`hi`) 各算一次，相同才给确定级别，不同写 **unknown**（页面写「缺」，写明缺哪一项、补上
可能到哪一级）。已经 ≥2 条「有」的就是高。长途客场
没有稳定来源，不进规则（研究文字里有也不读）。台账的已知毛病：多源归日不一会把同一场记两次
（14 天记到 6–8 场）、赛程缺时休息天数虚长（35–160 天），所以有上面两道读数闸。2026-12-15 台账修了计数
（`team_load.LoadIndex.appearances` ±1 天归一场、`bridge_names` 对手接名、球队 id 分同名队），闸照留：
旧台账文件不回改，12-15 前的日程行没有球队 id。

第二步「对手能抓」（抓热门疲劳的是弱方）：

| 信号 | 读法 |
|---|---|
| 能进球 | 研究 q3a ✓（`q3a_opponent_scores=true`；没有读旁车 `c1.q3a`） |
| 路线真实 | 研究 `underdog_path` 是这一方、`strength` 为 real/strong；或旁车翻车面标真实/强 |
| 打疲劳的路线 | `underdog_path.routes` 里有压迫/逼抢/反抢/转换/反击/速度/身后/冲击 一类（定位球、低位拖平不算：
  定位球在 462 条路线里出现 197 次，几乎场场有，分不开；拖平不是抓疲劳） |

否定：q3a ✗ 且（B/b ② ✓ 对手 xG 真低，或路线弱/没有）→ **无**。否则 3 条＝**高**、2 条＝**中**、≤1 条＝**无**。
缺的输入（q3a、研究翻车路线及其强度、旁车翻车面、B/b 的 ②）把各种可能都试一遍，级别只有一种才给，
否则 **unknown**（12-15 晚改严；以前只有三样都缺才 unknown）。系统一样本没有旁车行，翻车面与 ② 不是输入。

两步合成（`state`）：**热门疲劳＝高 且 对手能抓 ≥中** → `yes`（两步成立，进翻车读数；Jun 原话「先找
疲劳程度高的队」）；热门疲劳 ≥中、但不到高或对手抓不住 → `partial`（只成立一步，不加分，附录一句）；
热门疲劳＝无 → `no`。任一步缺时，把两步各自可能的级别交叉一遍：状态只有一种就照定（例如疲劳缺但至少中、
对手确定抓不住 → `partial`；疲劳高、能抓缺但至少中 → `yes`），否则 `unknown`——不算成立，也不算只成立一步。
`yes` 字段是「两步成立」本身的三态：True / False（缺的补上也成立不了）/ None（缺）。

**只展示、只记账**：不改许可、否决项、阈值、默认动作，不改 F18/F20 等已登记列的定义；接入点是合并读数
新增的独立一行、14 场一览的标签、推荐票核对的提示、以及期计数账的新列 `fatigue2.*`（26185 起）。
切线（≥2 条＝高、门槛「高 × ≥中」）是 2026-12-15 定的默认值，**没有回测过**（样本内回看见
`experiments/fatigue_upset_lookback.py`，只当分布看）；12-14 的外部预筛里「休息 ≤3 天」
「比对手少休 ≥2 天」单独都没过（RULEBOOK「〇」后段），两步合起来是 Jun 的假说，要靠前瞻账读。
"""
# ruff: noqa: E501  （规则表与读数一行一句，不折行）
from __future__ import annotations

import itertools
import re

from nutmeg.decision.s1_situations import LESS_REST, SHORT_REST, competition_kind
from nutmeg.decision.team_load import CONGESTED, GAP_SUSPECT_DAYS, is_national

FATIGUE_FROM = 26185                 # 期计数账 `fatigue2.*` 从这一期起记（合并日之后第一期）
EURO_REST_MAX = 4                    # 周中欧战/杯赛：上一场到本场不超过 4 天（同许可 ④ 的机械判）
DENSE_MAX = 5                        # 14 天超过 5 场＝台账重复计数（物理上踢不了），真实场数不知道
LEVELS = ("无", "中", "高")
UNKNOWN = "unknown"
_SIDES = {"3": ("home", "away"), "0": ("away", "home")}
_SIDE_CN = {"home": "主", "away": "客"}
EXPLOIT_ROUTE = re.compile(
    r"压迫|逼抢|反抢|高压|高位|转换|反击|速度|身后|冲击|打穿|快攻|"
    r"press|counter|transition|pace|in behind|runs? behind", re.I)
PREV_KEYS = ("{side}_prev", "{side}_last", "{side}_last_match", "{side}_previous")
"""研究 `schedule` 里「上一场」的写法（自由格式，2026-12-15 数过 26152–26186：`_last` 256 份、`_prev` 95、
`_last_match` 10、`_previous` 少量；另有 `<side>: {last: …}`）。`<side>` 直接是一段字符串的（整段赛程
连写，先后不定）、`_recent`（近几场列表）不读——认不出哪一场是上一场，按缺。"""
_NOT_FOUND = re.compile(r"未查到|没查到|未找到|查不到|不详|未知|^unknown|not[ _]found", re.I)
_NEGATED = re.compile(r"(?:不是|并非|没有|未见|无|非(?!洲)|\bnot an?\b|\bno\b)\s*[^，,；;。）)]*?"
                      r"(?:欧战|洲际|杯赛|杯|cup|europe)[^，,；;。）)]*", re.I)
"""「（联赛，不是欧战/杯赛）」「无欧战/杯赛，休 3 天」这类否定说明先剥掉，再认赛事类型。"""


def _level(n: int) -> str:
    return LEVELS[min(n, 2)]


def _rank(level: str | None) -> int:
    return LEVELS.index(level) if level in LEVELS else -1


def _any(*xs: bool | None) -> bool | None:
    """几样读数拼成一条信号：任一样「有」就有；全都答了「没有」才是没有；其余（有缺、其余都没有）＝缺。"""
    if any(x is True for x in xs):
        return True
    return False if all(x is False for x in xs) else None


def _side_load(load_row: dict | None, side: str) -> dict:
    got = (load_row or {}).get(f"{side}_load")
    return got if isinstance(got, dict) else {}


def _rubric(leg: dict | None, item: str):
    got = (((leg or {}).get("rubric") or {}).get("items") or {}).get(item)
    return got.get("answer") if isinstance(got, dict) else None


def _int(x) -> int | None:
    return x if isinstance(x, int) and not isinstance(x, bool) else None


def _rest(load: dict, key: str | None = None) -> int | None:
    """台账休息天数；>30 天按缺赛程处理——国家队除外（国际比赛日之间隔一个多月是真的）；
    台账记了同名队分不开（`namesake_unsure`）的按缺。"""
    if load.get("namesake_unsure"):
        return None
    got = _int(load.get("rest_days"))
    if got is None:
        return None
    return got if got <= GAP_SUSPECT_DAYS or is_national(key) else None


def _schedule(research: dict | None) -> dict:
    sch = (research or {}).get("schedule")
    return sch if isinstance(sch, dict) else {}


def _found(value) -> bool:
    return value not in (None, "", [], {}) and not (isinstance(value, str) and _NOT_FOUND.search(value))


def prev_struct(research: dict | None, side: str) -> dict | None:
    """2026-12-15 起契约的固定写法 `schedule.<side>_prev = {date, competition, kind, rest_days, source}`；
    旧研究里 `_prev` 是一段字符串，这里不认（交给 `prev_text`）。"""
    got = _schedule(research).get(f"{side}_prev")
    return got if isinstance(got, dict) else None


def research_rest(research: dict | None, side: str) -> int | None:
    """研究答的「上一场到本场」休息天数（只当台账缺时的后备）。"""
    got = _int((prev_struct(research, side) or {}).get("rest_days"))
    return got if got is not None and 0 < got <= 400 else None


def rotation_window(research: dict | None, side: str) -> bool | None:
    """研究答的轮换窗口（`schedule.<side>_rotation.window`）：yes/是 → True，no/否 → False，其余 → None。"""
    got = _schedule(research).get(f"{side}_rotation")
    win = got.get("window") if isinstance(got, dict) else None
    if isinstance(win, bool):
        return win
    win = str(win or "").strip().lower()
    return True if win in ("yes", "是", "true") else False if win in ("no", "否", "false") else None


_KINDS = {"league": "league", "cup": "cup", "continental": "continental", "national": "national",
          "联赛": "league", "杯赛": "cup", "国内杯赛": "cup", "欧战": "continental", "洲际": "continental",
          "国家队": "national"}


def schedule_answers(research: dict | None) -> dict[str, str]:
    """赛程必答两项的作答情况（收货检查与 `nutmeg load schedule-check` 用）：
    {home_prev, away_prev, home_rotation, away_rotation} → 答了 / 查不到 / 旧写法 / 没答。
    「查不到」是明说查不到（算作答）；「旧写法」是 2026-12-15 前的一段字符串（翻车两步仍按旧读法读）。"""
    sch = _schedule(research)
    out = {}
    for side in ("home", "away"):
        prev = sch.get(f"{side}_prev")
        if isinstance(prev, dict):
            fields = [prev.get(k) for k in ("date", "competition", "kind", "rest_days")]
            out[f"{side}_prev"] = ("答了" if any(_found(f) for f in fields)
                                   else "查不到" if any(f not in (None, "") for f in fields) else "没答")
        else:
            out[f"{side}_prev"] = "旧写法" if prev_text(research, side) else "没答"
        rot = sch.get(f"{side}_rotation")
        win = rot.get("window") if isinstance(rot, dict) else None
        out[f"{side}_rotation"] = ("答了" if rotation_window(research, side) is not None
                                   else "查不到" if str(win or "").strip() else "没答")
    return out


def prev_text(research: dict | None, side: str) -> str | None:
    """研究写的这一方「上一场」（第一句）；没写、写了「没查到」→ None。固定写法的对象取
    `competition`（赛事名）。"""
    sch = _schedule(research)
    if not sch:
        return None
    got = prev_struct(research, side)
    if got is not None:
        comp = str(got.get("competition") or "").strip()
        return comp if comp and not _NOT_FOUND.search(comp) else None
    cands = [sch.get(k.format(side=side)) for k in PREV_KEYS]
    nest = sch.get(side)
    if isinstance(nest, dict):
        cands += [nest.get("last"), nest.get("prev"), nest.get("previous")]
    for got in cands:
        text = str(got or "").strip() if isinstance(got, str | int | float) else ""
        first = re.split(r"[；;。\n]", text, maxsplit=1)[0].strip()
        if first and not _NOT_FOUND.search(first):
            return first
    return None


def prev_kind(prev: str) -> str | None:
    """上一场的赛事类型（`competition_kind`），否定说明先剥掉。认法钉 v3（2026-12-21）：翻车两步是 F27 的
    核心警示之一，F27 钉 v3，标签 v4 改赛事类型认法时这里不跟（改要另走 F27 的 amend）。"""
    return competition_kind(_NEGATED.sub("", prev), rules=PREV_KIND_RULES)


PREV_KIND_RULES = "v3"


def _prev_kind_of(research: dict | None, side: str) -> tuple[bool, str | None]:
    """(答了没有, 赛事类型)。固定写法先读 `kind`，没写类型再按赛事名认；旧写法按第一句认。"""
    got = prev_struct(research, side)
    if got is not None:
        kind = _KINDS.get(str(got.get("kind") or "").strip().lower())
        if kind is not None:
            return True, kind
    prev = prev_text(research, side)
    return (False, None) if prev is None else (True, prev_kind(prev))


def _spine_gap(side: str, leg: dict | None, anchor: str | None) -> bool | None:
    """伤停叠加只认中轴：锚方读 S_spine_intact / q1_spine（同一个问题问了两遍，答了一个就算答了），
    另一方读 F_absence_<side>。没答 / unknown → None。"""
    if side == anchor:
        q1 = ((leg or {}).get("license_questions") or {}).get("q1_spine")
        sp = _rubric(leg, "S_spine_intact")
        if sp == "no" or q1 is False:
            return True
        return False if sp == "yes" or q1 is True else None
    got = _rubric(leg, f"F_absence_{side}")
    return True if got == "yes" else False if got == "no" else None


def _anchor(leg: dict | None, research: dict | None, fav_side: str | None) -> str | None:
    side = (research or {}).get("anchor_side") or _rubric(leg, "S_anchor_side")
    return side if side in ("home", "away") else fav_side


def _span(lo: str, hi: str) -> str:
    return lo if lo == hi else f"{lo}–{hi}"


def fatigue(side: str, *, load_row: dict | None, leg: dict | None = None,
            research: dict | None = None, anchor: str | None = None) -> dict:
    """一队的疲劳读数 → {level: 无/中/高/unknown, lo, hi, signals, missing, text}。

    每条信号三态（有 / 没有 / 缺）。`lo` 是只数「有」的级别，`hi` 是把「缺」全当「有」的级别；
    两者相同才给确定级别，否则 unknown（缺的补上可能改级别）。已经 ≥2 条「有」的就是高。"""
    opp = "away" if side == "home" else "home"
    mine, theirs = _side_load(load_row, side), _side_load(load_row, opp)
    rest = _rest(mine, (load_row or {}).get(f"{side}_key"))
    opp_rest = _rest(theirs, (load_row or {}).get(f"{opp}_key"))
    # 台账缺时用研究答的休息天数（2026-12-15 起契约必答），读数里写明出处
    rest_src = []
    if rest is None and (got := research_rest(research, side)) is not None:
        rest = got
        rest_src.append("休息天数取研究")
    if opp_rest is None and (got := research_rest(research, opp)) is not None:
        opp_rest = got
    signals: list[str] = []
    missing: list[str] = []
    state: list[bool | None] = []      # 除叠加中轴缺人以外的三条

    # ① 休息：短休 ≤3 天，或比对手少休 ≥2 天（并成一条）
    if rest is None:
        missing.append("台账休息天数")
        state.append(None)
    else:
        bits = [f"短休 {rest} 天"] if rest <= SHORT_REST else []
        if opp_rest is not None and rest - opp_rest <= LESS_REST:
            bits.append(f"比对手少休 {opp_rest - rest} 天")
        if bits:
            signals.append("·".join(bits))
            state.append(True)
        elif opp_rest is None:
            missing.append("台账对手休息天数")
            state.append(None)
        else:
            state.append(False)

    # ② 密集：14 天 4–5 场；>5 是台账重复计数，真实场数不知道 → 缺
    n14 = None if mine.get("namesake_unsure") else mine.get("matches_14d")
    if isinstance(n14, int) and not isinstance(n14, bool) and 0 <= n14 <= DENSE_MAX:
        if n14 >= CONGESTED:
            signals.append(f"14 天 {n14} 场")
        state.append(n14 >= CONGESTED)
    else:
        missing.append(f"台账 14 天场数（记到 {n14} 场，疑重复计数）" if isinstance(n14, int) else "台账 14 天场数")
        state.append(None)

    # ③ 周中欧战/杯赛·轮换窗口（并成一条）：上一场赛事 + 休息、研究轮换窗口、rubric F_rotation、锚方 q5
    answered, kind = _prev_kind_of(research, side)
    if not answered:
        prev_on = None
        missing.append("研究上一场")
    else:
        if kind not in ("continental", "cup"):
            prev_on = False
        elif rest is None:
            prev_on = None        # 上一场是欧战/杯赛，但隔了几天不知道（休息天数已记缺）
        else:
            prev_on = rest <= EURO_REST_MAX
    rot = _rubric(leg, "F_rotation")
    rot_on = True if rot in (side, "both") else False if rot in ("none", opp) else None
    q5_on: bool | None = False
    if side == anchor:
        q5 = ((leg or {}).get("license_questions") or {}).get("q5_no_rotation_window")
        q5_on = (q5 is False) if isinstance(q5, bool) else None
    window = rotation_window(research, side)
    midweek = []
    if prev_on:
        midweek.append("上一场" + ("欧战/洲际" if kind == "continental" else "杯赛"))
    if rot_on or q5_on or window:
        midweek.append("轮换窗口")
    if midweek:
        signals.append("·".join(midweek))
    if window is not None:
        # 研究正面答了轮换窗口（2026-12-15 起必答）：这条就定了——F_rotation（问的是「官方确认轮换」）、
        # q5、上一场只能把它加成「有」，没答的不再算缺
        state.append(bool(window or prev_on or rot_on or q5_on))
    else:
        if rot_on is None:
            missing.append("研究轮换（F_rotation）")
        if q5_on is None:
            missing.append("许可 q5 轮换窗口")
        state.append(_any(prev_on, rot_on, q5_on))

    # ④ 叠加中轴缺人：只在别的信号成立时才算（放大器）
    spine = _spine_gap(side, leg, anchor)
    n_def = sum(x is True for x in state)
    n_pos = sum(x is not False for x in state)
    amp_def = n_def >= 1 and spine is True
    amp_pos = n_pos >= 1 and spine is not False
    if amp_def:
        signals.append("叠加中轴缺人")
    if spine is None and amp_pos and not amp_def:
        missing.append("中轴" if side == anchor else f"研究缺阵（F_absence_{side}）")
    lo, hi = _level(n_def + amp_def), _level(n_pos + amp_pos)
    # 只列真正让某条信号成了「缺」的输入（信号已经「有」了，同一条里别的缺就不影响）
    decided = {0: state[0] is not None, 1: state[1] is not None, 2: state[2] is not None}
    keep = []
    for m in missing:
        slot = (0 if "休息" in m else 1 if "14 天" in m else 3 if ("中轴" in m or "缺阵" in m) else 2)
        if slot == 3 or not decided.get(slot, False):
            keep.append(m)
    level = lo if lo == hi else UNKNOWN
    body = "、".join(signals) if signals else "无信号"
    if rest_src:
        body += f"（{rest_src[0]}）"
    if level == UNKNOWN:
        have = f"已有 {body}" if signals else "没有已成立的信号"
        text = f"缺（{have}；缺{'、'.join(keep)}，补上可能到 {hi}）"
    else:
        text = f"{level}（{body}）"
    return {"level": level, "lo": lo, "hi": hi, "signals": signals, "missing": keep, "text": text}


def _path_states(path: dict | None, flip: str | None, *, flip_known: bool) -> list[tuple[bool, bool, bool]]:
    """路线三样（路线真实、打疲劳的路线、路线弱/没有）可能的取值。研究路线缺时把它的各种可能列全；
    翻车面（旁车标签）是「路线真实」的另一个来源，答了真实/强就算真实。"""
    flip_real = (flip in ("real", "strong")) if flip_known and flip is not None else None
    if path is not None:
        strength = path.get("strength")
        exists = path.get("exists")
        routes = [str(x) for x in path.get("routes") or []]
        hit = any(EXPLOIT_ROUTE.search(x) for x in routes)
        if exists is False or strength == "weak":
            p_real, weak = [False], [True]
        elif exists and strength in ("real", "strong"):
            p_real, weak = [True], [False]
        else:                                    # 有路线但强度没写
            p_real, weak = [False, True], [True, False]
        out = []
        for pr, wk in zip(p_real, weak, strict=True):
            real = _any(pr, flip_real) if flip_known else pr
            for r in ([True, False] if real is None else [real]):
                out.append((r, hit, wk))
        return out
    out = []
    for pr, wk in ((True, False), (False, True)):  # 路线缺：可能真实、也可能弱/没有
        real = _any(pr, flip_real) if flip_known else pr
        for r in ([True, False] if real is None else [real]):
            for hit in (True, False):
                out.append((r, hit and pr, wk))
    return out


def _exploit_level(q3a: bool, real: bool, hit: bool, xg_low: bool, weak: bool) -> str:
    if q3a is False and (xg_low or weak):
        return "无"
    n = (q3a is True) + real + hit
    return "高" if n >= 3 else "中" if n == 2 else "无"


def exploit(dog: str, *, row: dict | None = None, leg: dict | None = None,
            row_inputs: bool = True) -> dict:
    """弱方能不能抓热门的疲劳 → {level, lo, hi, levels, signals, missing, label, text}。

    `row_inputs=False`（系统一样本，没有旁车行）：翻车面标签、B/b ② 不是输入（不当缺，也不当否定）。
    缺的输入把各种可能都试一遍，级别只有一种才给确定级别，否则 unknown。"""
    from nutmeg.decision.packet_merged import _mark, flip_label, q3a_of

    row = row or {}
    q3a = q3a_of(row, leg)
    path = ((leg or {}).get("strength_balance") or {}).get("underdog_path")
    path = path if isinstance(path, dict) and path.get("side") in (dog, None) else None
    flip = flip_label(row.get("flip")) if row_inputs else None
    strength = (path or {}).get("strength")
    routes = [str(x) for x in (path or {}).get("routes") or []]
    hits = [x for x in routes if EXPLOIT_ROUTE.search(x)]
    real_now = (bool((path or {}).get("exists")) and strength in ("real", "strong")) or flip in ("real", "strong")
    if not row_inputs or row.get("tier") not in ("B", "b"):
        xg_opts = [False]
    else:
        m2 = _mark(row, 2)
        xg_opts = [True] if m2 == "✓" else [False] if m2 == "✗" else [True, False]
    q3a_opts = [q3a] if isinstance(q3a, bool) else [True, False]
    levels = {_exploit_level(q, r, h, x, w)
              for q in q3a_opts for (r, h, w) in _path_states(path, flip, flip_known=row_inputs)
              for x in xg_opts}
    missing = []
    if q3a is None:
        missing.append("q3a 弱方能进球")
    if path is None:
        missing.append("研究翻车路线")
    elif strength not in ("real", "strong", "weak") and path.get("exists") is not False:
        missing.append("路线强度")
    path_real = bool((path or {}).get("exists")) and strength in ("real", "strong")
    if row_inputs and flip is None and not path_real:
        missing.append("翻车面（旁车）")
    if len(xg_opts) == 2:
        missing.append("B/b ② 对手 xG")
    signals = []
    if q3a is True:
        signals.append("q3a ✓ 能进球")
    if real_now:
        signals.append("路线真实")
    if hits:
        signals.append("打疲劳的路线：" + "、".join(hits[:2]))
    xg_low = xg_opts == [True]
    weak_path = path is not None and (not path.get("exists") or strength == "weak")
    neg = [x for x, on in (("q3a ✗", q3a is False), ("② 对手 xG 真低", xg_low),
                           ("路线弱或没有", weak_path)) if on]
    body = "、".join(signals + neg) or "无信号"
    ranked = sorted(levels, key=_rank)
    lo, hi = ranked[0], ranked[-1]
    level = lo if lo == hi else UNKNOWN
    label = level if level != UNKNOWN else f"缺（{'或'.join(ranked)}）"
    text = (f"{level}（{body}）" if level != UNKNOWN
            else f"缺（{'已有 ' + body if signals or neg else '没有已成立的信号'}；缺{'、'.join(missing)}，"
                 f"补上可能是 {'或'.join(ranked)}）")
    return {"level": level, "lo": lo, "hi": hi, "levels": ranked, "signals": signals,
            "missing": missing, "label": label, "text": text}


def _state(f: str, e: str) -> str:
    if f == "高" and _rank(e) >= 1:
        return "yes"
    return "partial" if _rank(f) >= 1 else "no"


def two_step(row: dict, leg: dict | None, *, load_row: dict | None, research: dict | None,
             fav: str | None, row_inputs: bool = True) -> dict:
    """一场的翻车两步 → {state, yes, fav, dog, exploit, text, short}。`fav` 是热门面（3/0）；没有热门
    （平最大或没价）→ state None。

    两步合成：把两步各自可能的级别交叉一遍，得到的状态只有一种才定（yes / partial / no），否则
    `unknown`。`yes` 是「两步成立」本身的三态：True / False（另一步已足以否定，例如对手确定抓不住）/
    None（缺）。"""
    if fav not in _SIDES:
        return {"state": None, "yes": None, "fav": None, "dog": None, "exploit": None,
                "text": "缺（没有热门面）", "short": None}
    fav_side, dog_side = _SIDES[fav]
    anchor = _anchor(leg, research, fav_side)
    f_fav = fatigue(fav_side, load_row=load_row, leg=leg, research=research, anchor=anchor)
    f_dog = fatigue(dog_side, load_row=load_row, leg=leg, research=research, anchor=anchor)
    ex = exploit(dog_side, row=row, leg=leg, row_inputs=row_inputs)
    f_opts = LEVELS[_rank(f_fav["lo"]):_rank(f_fav["hi"]) + 1]
    states = {_state(f, e) for f, e in itertools.product(f_opts, ex["levels"])}
    state = states.pop() if len(states) == 1 else UNKNOWN
    could = any(_state(f, e) == "yes" for f in f_opts for e in ex["levels"])
    yes = True if state == "yes" else None if state == UNKNOWN and could else False
    if state == UNKNOWN and yes is False:
        head = "缺：两步成立已不可能（缺的补上也到不了「高 × ≥中」），只成立一步还是不疲劳分不清"
    else:
        head = {"yes": "两步成立", "partial": "只成立一步（不加分）",
                "no": "热门不疲劳", UNKNOWN: "缺（判不了）"}[state]
    text = (f"{head}：热门（{_SIDE_CN[fav_side]}）疲劳 {f_fav['text']} × 对手能抓 {ex['text']}"
            f"；弱方疲劳 {f_dog['text']}")
    short = f"疲劳两步·高×{ex['label'] if ex['level'] != UNKNOWN else '≥中'}" if state == "yes" else None
    return {"state": state, "yes": yes, "fav": f_fav, "dog": f_dog, "exploit": ex, "text": text,
            "short": short}


def research_of(view: dict, no: str) -> dict | None:
    """页面 view 里这一场的研究原件（`packet_page._per_match`）。"""
    study = (view.get("research") or {}).get(str(no)) or {}
    doc = study.get("doc")
    return doc if isinstance(doc, dict) else None


def of_view(view: dict, row: dict, fav: str | None) -> dict:
    """页面 view 里一场的两步读数（台账、研究原件、legs-base 都取 `packet_page.load` 已读的）。"""
    no = str(row["no"])
    return two_step(row, (view.get("legs") or {}).get(no),
                    load_row=(view.get("load_rows") or {}).get(no),
                    research=research_of(view, no), fav=fav)


def load_inputs(data_dir, issue: str, nos: list[str]) -> tuple[dict, dict]:
    """不走页面时（期计数账）取两步要的输入：台账行 {场号: 行}、研究原件 {场号: doc}。"""
    from pathlib import Path

    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_page import _per_match

    zdir = Path(data_dir) / "zucai"
    raw = (read_json(zdir / f"{issue}-team-load.json", {}) or {}).get("rows") or {}
    rows = raw.values() if isinstance(raw, dict) else raw
    load_rows = {str(r.get("key", "")).rpartition("-")[2]: r for r in rows if isinstance(r, dict)}
    issue_doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    _, studies = _per_match(Path(data_dir), str(issue), nos, issue_doc)
    return load_rows, {no: s["doc"] for no, s in studies.items() if isinstance(s.get("doc"), dict)}
