"""系统一工作版·局面标签。

设计稿 `docs/superpowers/specs/2026-12-01-s1-working-version-design.md` §4。

一场比赛赛前的样子收成一个视图 `MatchView`：训练用样本表的一行（`view_from_sample`），打分用当天的
研究文件（`view_from_live`），两边共用同一套标签规则与同一份研究块口径（`research_view`）。
标签只看赛前信息；字段缺失返回 None——不算命中也不算未命中。
只写侧车（影子）：不进 belief、不改档位、许可与默认动作。改标签表要升 `VIEW_VERSION`。

v2（2026-12-15，Jun「四块都做」②）：在 v1 的 24 条之后追加 8 条赛前信号——洞在热门的价态与 2/3 级、
否决项的研究预警 ≥2、翻车两步（`fatigue_upset`）的两个读数，以及两条只能从今天起往后攒的
（热门有开着的赛后观察项、热门画像没有当前有效的时效笔记，`MatchView.extra`）。前六条能从样本表的
赛前字段复算；后两条历史上全是缺（按 0 计），收缩会把它们压到 0，直到攒够样本。
v1 的 24 条（`FEATURES_V1`）原样不动，新旧口径可以在同一批数据上并排读。

v3（2026-12-15 晚，Jun「缺上一场信息的要记成『缺』，把这个读法改严」）：标签表的条目不变，改的是
「热门疲劳高」「翻车两步成立」两条的读法——`fatigue_upset` 的每条信号改成三态（有 / 没有 / 缺），缺的
输入补上可能改结论时记缺（None），不再当「没有」。这两条在历史样本上的取值因此变了
（多数是 False → None，少数 True → None），所以升版本。

v4（2026-12-21，Jun「修（交 worker）」）：标签表不变，改赛事类型的认法（`competition_kind`，
影响「国内杯赛」「洲际俱乐部赛」「国家队」三条与样本库的 kind）。旧关键词的漏判 / 错判：
欧预赛、世预赛、欧锦赛、欧锦预当联赛；金杯赛、联合会杯、东亚杯、麒麟杯、中国杯与女足 / 青年
国家队赛事当杯赛或联赛；球会友谊（俱乐部）当国家队；竞彩全称的欧洲冠军联赛 / 欧洲协会联赛 /
亚洲冠军…联赛当联赛；世俱杯、欧超杯、美冠杯当国内杯赛；英足总、英社区盾、美公开赛、澳足总、
英锦赛、加拿冠当联赛。体彩（足彩历史、竞彩简称 / 全称、样本表）与 titan007 两套赛事名逐个核过，
清单与变化场数见 `docs/superpowers/evidence/2026-12-21-competition-kind-v4.md`。
v3 规则原样保留（`KIND_RULES["v3"]`）：`fatigue_upset` 认「上一场是不是欧战 / 杯赛」仍按 v3
（翻车两步属 F27 的核心警示，F27 钉 v3，读数口径不能变）。

2026-12-24（Jun 看过名单「照做」）：**只改名字**，编号、条目、顺序、亮灯条件与
`VIEW_VERSION` 都不动。
旧名 → 编号在 `FORMER`。名字带「（旧条件）」的五条，局面卡上另按收紧后的条件显示（`situ_show`），
训练、样本库、周报数的仍是这里的旧条件；带「（旧记录没分）」的三条等研究加了新字段再拆。
盘点与名单：`docs/superpowers/evidence/2026-12-24-situation-tag-names.md`。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nutmeg.decision import tier_edge
from nutmeg.decision.bj_time import bj_iso
from nutmeg.decision.research_view import research_block

VIEW_VERSION = "v4"
FACES = ("3", "1", "0")
_NAME = {"3": "home", "1": "draw", "0": "away"}
_SIDE = {"3": ("home", "away"), "0": ("away", "home")}
CLOSE = 0.15          # 两边接近：|p主 − p客| ≤ 15pp（修正去水口径）
SHORT_REST = 3        # 热门短休：≤3 天
LESS_REST = -2        # 热门比弱方少休 ≥2 天
NEXT_SOON = 3         # 热门下一场在 3 天内

# 赛事名分类：国家队 → 洲际 → 杯赛 → 联赛（先命中先算；「亚冠杯」是洲际不是杯赛）
_KINDS_V3 = (
    ("national", ("世界杯", "欧国联", "国际赛", "友谊", "预选", "亚运", "亚洲杯", "欧洲杯",
                  "美洲杯",
                  "非洲杯", "World Cup", "Nations League", "Friendl", "Qualif", "International",
                  "Asian Games")),
    ("continental", ("欧冠", "欧罗巴", "欧联", "欧协联", "亚冠", "解放者", "南美杯", "中北美冠军",
                     "Champions League", "Europa", "Conference League", "Libertadores",
                     "Sudamericana", "CONCACAF")),
    ("cup", ("杯", "锦标赛", "Cup", "Pokal", "Coppa", "Copa", "Taça", "Coupe", "Trophy", "Beker")),
)
# v4：先认例外（俱乐部友谊、俱乐部洲际赛里带「杯」「联赛」的名字），再按 v3 的顺序，
# 各类补上漏掉的简称。
_CLUB_INTL_V4 = ("世俱", "欧洲冠军联赛", "欧洲协会联赛", "亚洲冠军", "欧超杯", "欧洲超级杯",
                 "南美超杯", "美冠杯", "解放杯")
_NATIONAL_V4 = ("预赛", "欧锦", "金杯", "联合会杯", "洲际杯", "东亚杯", "麒麟杯", "中国杯",
                "东南锦", "阿夏赛", "FIFA系列赛", "国联", "国家联赛", "女足", "世杯女", "女亚杯",
                "女欧国杯", "世青", "欧青", "奥运", "U23", "U21", "U20")
_KINDS_V4 = (
    ("league", ("球会",)),                       # 球会友谊＝俱乐部友谊赛，不是国家队
    ("continental", _CLUB_INTL_V4),
    ("national", _KINDS_V3[0][1] + _NATIONAL_V4),
    ("continental", _KINDS_V3[1][1]),
    ("cup", _KINDS_V3[2][1] + ("英锦赛", "社区盾", "社盾", "足总", "公开赛", "加拿冠")),
)
KIND_RULES = {"v1": _KINDS_V3, "v2": _KINDS_V3, "v3": _KINDS_V3, "v4": _KINDS_V4}


def competition_kind(name: str | None, *, rules: str = VIEW_VERSION) -> str | None:
    """赛事名 → league / cup / continental / national；没有赛事名是 None。`rules` 选哪一版
    认法（默认现行；v1–v3 同一套，v4 见模块说明）。v4 起先去掉名字里的全角空格（体彩旧名有
    「欧　冠」）。"""
    if not name:
        return None
    if rules not in ("v1", "v2", "v3"):
        name = name.replace("\u3000", "").strip()
    for kind, words in KIND_RULES[rules]:
        if any(w in name for w in words):
            return kind
    return "league"


def _faces(d) -> dict | None:
    """{3,1,0} 或 {home,draw,away} → 3/1/0 浮点；缺面或非正 → None。"""
    if not isinstance(d, dict):
        return None
    out = {}
    for f in FACES:
        v = d.get(f, d.get(_NAME[f]))
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
            return None
        out[f] = float(v)
    return out


def corrected(fair: dict) -> dict:
    """比例去水 → 偏差修正口径（`tier_edge.corrected` 唯一实现；平局不动，主客带指数）。"""
    c = tier_edge.corrected({_NAME[f]: fair[f] for f in FACES})
    return {f: c[_NAME[f]] for f in FACES}


@dataclass(frozen=True)
class MatchView:
    """一场比赛赛前（加上训练时才有的赛果与终盘价）在系统一眼里的样子。"""

    key: str
    day: str | None                  # 开球日（北京时间）
    kickoff: str | None
    fair: dict                       # 读判时的比例去水价 3/1/0
    fair_c: dict                     # 修正去水 3/1/0
    price_src: str                   # read_time / sporttery / given / research / read_prior
    competition: str | None
    load_fav: dict | None
    load_dog: dict | None
    research: dict | None            # research_view.research_block 口径
    face: str | None = None          # 赛果 3/1/0（训练）
    ft: tuple | None = None
    ht: tuple | None = None
    closing: dict | None = None      # 终盘比例去水 3/1/0（只认 closing_odds.*）
    match_id: str | None = None
    extra: dict | None = None        # 只能往后攒的赛前信号（`FORWARD`）；训练时取早于开球的侧车

    @property
    def fav(self) -> str:
        return max(FACES, key=lambda f: self.fair[f])

    @property
    def fav_side(self) -> str | None:
        return _SIDE.get(self.fav, (None, None))[0]

    @property
    def dog_side(self) -> str | None:
        return _SIDE.get(self.fav, (None, None))[1]


def _pair(x) -> tuple | None:
    return (int(x[0]), int(x[1])) if x else None


def view_from_sample(row: dict, scores: dict | None = None) -> MatchView | None:
    """样本表一行 → 视图。读判时价优先、缺则体彩价；比分缺时用 `s1-scores`；没价就是 None。"""
    rt = _faces((row.get("price_read_time") or {}).get("fair"))
    sp = _faces((row.get("price_sporttery") or {}).get("fair"))
    fair, src = (rt, "read_time") if rt else (sp, "sporttery")
    if not fair:
        return None
    res = row.get("result") or {}
    ft, ht = res.get("ft"), res.get("ht")
    sc = (scores or {}).get(row.get("match_id") or "") or {}
    if not ft and sc.get("ft"):
        ft, ht = sc["ft"], sc.get("ht")
    cl = row.get("price_closing") or {}
    closing = _faces(cl.get("fair")) if str(cl.get("src", "")).startswith("closing_odds") else None
    fav = max(FACES, key=lambda f: fair[f])
    fs, ds = _SIDE.get(fav, (None, None))
    load = row.get("load") or {}
    kickoff = row.get("kickoff")
    return MatchView(key=row["key"], day=(kickoff or row.get("date") or "")[:10] or None,
                     kickoff=kickoff, fair=fair, fair_c=corrected(fair), price_src=src,
                     competition=row.get("competition"),
                     load_fav=load.get(fs) if fs else None, load_dog=load.get(ds) if ds else None,
                     research=row.get("research"),
                     face=res.get("face") if res.get("face") in FACES else None,
                     ft=_pair(ft), ht=_pair(ht), closing=closing, match_id=row.get("match_id"))


def view_from_live(*, key: str, kickoff: str | None, fair: dict | None, price_src: str,
                   competition: str | None, research_raw: dict | None,
                   load_row: dict | None, match_id: str | None = None,
                   extra: dict | None = None) -> MatchView | None:
    """当天一份研究 → 视图（打分）。研究原件经 `research_block`，与样本表同一口径。"""
    fair = _faces(fair)
    if not fair:
        return None
    kickoff = bj_iso(kickoff) if kickoff else None
    fav = max(FACES, key=lambda f: fair[f])
    fs, ds = _SIDE.get(fav, (None, None))
    load_row = load_row or {}
    return MatchView(key=key, day=kickoff[:10] if kickoff else None, kickoff=kickoff, fair=fair,
                     fair_c=corrected(fair), price_src=price_src, competition=competition,
                     load_fav=load_row.get(f"{fs}_load") if fs else None,
                     load_dog=load_row.get(f"{ds}_load") if ds else None,
                     research=research_block(research_raw, fav, kickoff) if research_raw else None,
                     match_id=match_id, extra=extra)


# ---------------- 标签规则 ----------------

@dataclass(frozen=True)
class Situation:
    id: str
    name: str
    rule: Callable[[MatchView], "bool | None"]


def _rs(v: MatchView, key: str):
    return None if v.research is None else v.research.get(key)


def _ans(v: MatchView, item: str) -> str | None:
    """rubric 一题的答案；没答、unknown 都算缺。"""
    got = ((_rs(v, "rubric") or {}).get(item) or {}).get("answer")
    return None if got in (None, "unknown") else got


def _lq(v: MatchView, key: str):
    lq = _rs(v, "license_questions")
    return None if not lq else lq.get(key)


def _eq(x, val) -> bool | None:
    return None if x is None else x == val


def _is(x, val) -> bool | None:
    return None if x is None else x is val


def _le(x, k) -> bool | None:
    return None if x is None else x <= k


def _any_of(*vals) -> bool | None:
    got = [x for x in vals if x is not None]
    return None if not got else any(got)


def _load(d: dict | None, key: str):
    return None if not d else d.get(key)


def _rest_gap(v: MatchView):
    a, b = _load(v.load_fav, "rest_days"), _load(v.load_dog, "rest_days")
    return None if a is None or b is None else a - b


def _side_yes(v: MatchView, prefix: str, side: str | None) -> bool | None:
    return None if side is None else _eq(_ans(v, f"{prefix}{side}"), "yes")


def _flag(v: MatchView, name: str) -> bool | None:
    flags = _rs(v, "nondirectional_flags")
    return None if flags is None else name in flags


def _band(v: MatchView, name: str) -> bool:
    return tier_edge.tier_of(v.fair_c[v.fav]) == name


def _kind(v: MatchView, kind: str) -> bool | None:
    got = competition_kind(v.competition)
    return None if got is None else got == kind


def _hole_fav(v: MatchView) -> bool | None:
    hole = _rs(v, "hole")
    return None if not hole else hole.get("rel") == "fav"


def _label_real(v: MatchView) -> bool | None:
    lab = _rs(v, "upset_label")
    return None if lab is None else lab in ("real", "strong")


def _hole_unpriced(v: MatchView) -> bool | None:
    """洞在热门且研究标未价；洞不在热门 → False；洞在热门但价态没写 → None。"""
    hole = _rs(v, "hole")
    if not hole:
        return None
    if hole.get("rel") != "fav":
        return False
    priced = hole.get("priced_in")
    return None if priced is None else priced is False


def _hole_gate(v: MatchView, level: int) -> bool | None:
    """洞在热门的级别（`packet_merged.hole_level` 同读法，只用研究块）：≥2＝且弱方能进球
    （q3a ✓）；3＝且翻车标真实（`underdog_path.strength` real/strong）。洞不在热门 → False。"""
    on_fav = _hole_fav(v)
    if not on_fav:
        return on_fav
    q3a = _lq(v, "q3a_opponent_scores")
    if q3a is None:
        return None
    if q3a is not True:
        return False
    if level < 3:
        return True
    return _label_real(v)


def _warn2(v: MatchView) -> bool | None:
    """否决项的研究预警 ≥2（`packet_doc.licence_warnings` 三项：锚方 fail、崩塌候选、轮换窗口）。
    分析包否决项的第一条「①–⑤ 全不成立（底部格）」只有足彩包行上才有，这里不读。
    研究块既没有锚方完整度也没有许可问题 → None。"""
    if v.research is None or (_rs(v, "anchor_integrity") is None
                              and not _rs(v, "license_questions")):
        return None
    n = sum((_rs(v, "anchor_integrity") == "fail",
             _ans(v, "S_crash_candidate") == "yes",
             _lq(v, "q5_no_rotation_window") is False))
    return n >= 2


def two_step(v: MatchView) -> dict | None:
    """翻车两步（`fatigue_upset.two_step`）套在视图上：研究块 + 损耗台账折成它要的 leg / 台账行。
    包行上的两样（翻车面文字、B/b ② 对手 xG 真低）这里没有：翻车面缺、②不当否定。"""
    if v.research is None or v.fav not in _SIDE:
        return None
    from nutmeg.decision import fatigue_upset as fu  # 延迟导入：fatigue_upset 反过来导入本模块

    rs = v.research
    rub = rs.get("rubric") or {}
    side, strength = rs.get("underdog_path_side"), None
    if rs.get("upset_label_src") == "underdog_path.strength":
        strength = rs.get("upset_label")
    exists = rs.get("underdog_path_exists")
    if exists is None:
        exists = bool(side or strength)
    path = ({"side": side, "exists": exists, "strength": strength,
             "routes": rs.get("underdog_routes") or []}
            if (side or strength or rs.get("underdog_routes")) else None)
    leg = {"rubric": {"items": {k: {"answer": (x or {}).get("answer")} for k, x in rub.items()}},
           "license_questions": rs.get("license_questions") or {},
           "strength_balance": {"underdog_path": path}}
    if rs.get("anchor_integrity") is not None:
        leg["anchor_integrity"] = rs["anchor_integrity"]
    fs, ds = _SIDE[v.fav]
    load_row = {f"{fs}_load": v.load_fav, f"{ds}_load": v.load_dog}
    research = {"schedule": rs.get("schedule"), "anchor_side": rs.get("anchor_side")}
    return fu.two_step({}, leg, load_row=load_row, research=research, fav=v.fav, row_inputs=False)


def _fatigue(v: MatchView, what: str) -> bool | None:
    got = two_step(v)
    if got is None:
        return None
    if what == "fav_high":           # 缺的补上能不能到「高」：能到但还不确定 → None
        lo, hi = got["fav"]["lo"], got["fav"]["hi"]
        return True if lo == "高" else False if hi != "高" else None
    return got["yes"]                # 两步成立的三态：另一步已足以否定时是 False，判不了是 None


FORWARD = ("fav_obs_open", "fav_profile_stale")
"""只能从今天起往后攒的信号（2026-12-15）：打分时从画像读，写进侧车；训练时只从早于开球写下的
侧车取。历史上没有（赛后观察项 12-15 才有；画像笔记会被退役、取代，过去某天的状态复原不了）。"""


def _extra(v: MatchView, key: str) -> bool | None:
    got = (v.extra or {}).get(key)
    return got if isinstance(got, bool) else None


SITUATIONS: tuple[Situation, ...] = (
    Situation("band_A", "热门 A 档", lambda v: _band(v, "A")),
    Situation("band_B", "热门 B 档", lambda v: _band(v, "B")),
    Situation("band_b", "热门 b 档", lambda v: _band(v, "b")),
    Situation("band_C", "热门 C 档", lambda v: _band(v, "C")),
    Situation("fav_away", "客队热门", lambda v: v.fav == "0"),
    Situation("close_match", "两边接近", lambda v: abs(v.fair_c["3"] - v.fair_c["0"]) <= CLOSE),
    Situation("cup", "国内杯赛", lambda v: _kind(v, "cup")),
    Situation("continental", "洲际俱乐部赛", lambda v: _kind(v, "continental")),
    Situation("national", "国家队", lambda v: _kind(v, "national")),
    Situation("fav_short_rest", "热门短休",
              lambda v: _le(_load(v.load_fav, "rest_days"), SHORT_REST)),
    Situation("fav_less_rest", "热门少休（旧条件）", lambda v: _le(_rest_gap(v), LESS_REST)),
    Situation("fav_next_soon", "热门马上还有比赛",
              lambda v: _le(_load(v.load_fav, "next_days"), NEXT_SOON)),
    Situation("long_break", "有一队歇了 12 天以上（旧条件）",
              lambda v: _any_of(_load(v.load_fav, "long_break"), _load(v.load_dog, "long_break"))),
    Situation("anchor_fail", "强队骨架缺人", lambda v: _eq(_rs(v, "anchor_integrity"), "fail")),
    Situation("hole_fav", "洞在热门（旧条件）", _hole_fav),
    Situation("fav_absence", "热门有缺阵", lambda v: _side_yes(v, "F_absence_", v.fav_side)),
    Situation("dog_absence", "弱方有缺阵", lambda v: _side_yes(v, "F_absence_", v.dog_side)),
    Situation("spine_gap", "强队中轴缺人（旧条件）",
              lambda v: _any_of(_eq(_ans(v, "S_spine_intact"), "no"),
                                _is(_lq(v, "q1_spine"), False))),
    Situation("fav_overpriced", "研究觉得热门偏贵",
              lambda v: _any_of(_eq(_rs(v, "market_read"), "overpriced"),
                                _eq(_ans(v, "M_market_read"), "overpriced_fav"))),
    Situation("turmoil", "帅位或队内有事（旧记录没分）",
              lambda v: _flag(v, "dressing_room_turmoil")),
    Situation("two_way", "攻防有缺人（旧记录没分哪头）", lambda v: _flag(v, "two_way_instability")),
    Situation("dog_route_real", "弱方说得出打法（旧记录没分能不能赢球）", _label_real),
    Situation("crash_candidate", "强队隐患占两条",
              lambda v: _eq(_ans(v, "S_crash_candidate"), "yes")),
    Situation("context_flag", "有别的变数（旧条件）",
              lambda v: _is(_lq(v, "q4_no_context_flag"), False)),
    # ---- v2（2026-12-15）----
    Situation("hole_fav_unpriced", "洞在热门，没见盘口反应", _hole_unpriced),
    Situation("hole_gate2", "洞在热门，对手进得了球", lambda v: _hole_gate(v, 2)),
    Situation("hole_gate3", "洞在热门，对手有具体打法", lambda v: _hole_gate(v, 3)),
    Situation("warn2", "否决项预警 ≥2", _warn2),
    Situation("fav_fatigue_high", "热门负担重",
              lambda v: _fatigue(v, "fav_high")),
    Situation("fatigue_two_step", "热门负担重，对手有办法打", lambda v: _fatigue(v, "two_step")),
    Situation("fav_obs_open", "热门有开着的赛后观察项", lambda v: _extra(v, "fav_obs_open")),
    Situation("fav_profile_stale", "热门画像没有当前有效的时效笔记",
              lambda v: _extra(v, "fav_profile_stale")),
)


FORMER = {
    "热门少休": "fav_less_rest",
    "长歇后": "long_break",
    "锚方 fail": "anchor_fail",
    "洞在热门": "hole_fav",
    "中轴不完整": "spine_gap",
    "研究说热门高估": "fav_overpriced",
    "更衣室动荡": "turmoil",
    "两头不稳": "two_way",
    "弱方路线真实": "dog_route_real",
    "崩塌候选": "crash_candidate",
    "有情境旗": "context_flag",
    "洞在热门·未价": "hole_fav_unpriced",
    "洞在热门 ≥2 级（弱方能进球）": "hole_gate2",
    "洞在热门 3 级（且翻车标真实）": "hole_gate3",
    "热门疲劳高（翻车两步第一步）": "fav_fatigue_high",
    "翻车两步成立": "fatigue_two_step",
}
"""2026-12-24 以前的显示名 → 编号。已写出的报告留着旧名，照这张表读；
「洞在热门」「热门少休」两个名字没换，换的是卡上的条件。"""


FINAL_CANDIDATES: tuple[tuple[str, str, Callable[[dict], "bool | None"]], ...] = (
    ("fr_hole_fav", "终审：洞在热门", lambda f: f.get("hole_in_fav")),
    ("fr_catch_no", "终审：对手抓不住",
     lambda f: None if f.get("catch") in (None, "不明") else f["catch"] == "不能"),
    ("fr_quit", "终审：有一方会放弃（≥2 条依据）", lambda f: f.get("quit")),
    ("fr_combo_draw", "终审补面选正平",
     lambda f: None if not f.get("t3_combo") else f["t3_combo"] == "正平"),
    ("fr_combo_dog", "终审补面选正反",
     lambda f: None if not f.get("t3_combo") else f["t3_combo"] == "正反"),
    ("fr_story_unpriced", "终审：故事未进价",
     lambda f: None if not f.get("t4_verdict") else f["t4_verdict"] == "故事未进价"),
)
"""终审标记的**候选**局面标签（Jun 2026-12-19「让每周重训以后能学到」）。
**不在 `SITUATIONS` 里、不进训练、不进局面卡**：样本表只记录（`row["final_review"]`，
来自 `final_review.sample_marks`），等样本够、折外赢过市场（`s1_calib` 的纪律）再由 Jun 定
是否启用。26187 起才有。"""


def final_candidates(sample_row: dict) -> dict[str, bool | None]:
    """样本表一行 → 终审候选标签 {id: True/False/None}；没有终审块 → 全 None。"""
    block = sample_row.get("final_review") if isinstance(sample_row, dict) else None
    if not isinstance(block, dict):
        return {cid: None for cid, _, _ in FINAL_CANDIDATES}
    out = {}
    for cid, _, rule in FINAL_CANDIDATES:
        got = rule(block)
        out[cid] = None if got is None else bool(got)
    return out


NAMES = {s.id: s.name for s in SITUATIONS}
V1_COUNT = 1 + [s.id for s in SITUATIONS].index("context_flag")
FEATURES_V1 = tuple(s.id for s in SITUATIONS[:V1_COUNT])
"""v1 的标签（2026-12-01；设计稿写「23 条」，表里实际 24 条，四个档位各算一条）。
新旧口径并排读时用。"""
NEW_V2 = tuple(s.id for s in SITUATIONS[V1_COUNT:])


def situations(v: MatchView) -> dict[str, bool | None]:
    """逐条标签：True / False / None（缺字段）。"""
    out = {}
    for s in SITUATIONS:
        got = s.rule(v)
        out[s.id] = None if got is None else bool(got)
    return out


def active(v: MatchView) -> list[str]:
    return [k for k, on in situations(v).items() if on]
