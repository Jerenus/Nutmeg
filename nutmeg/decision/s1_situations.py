"""系统一工作版·局面标签。

设计稿 `docs/superpowers/specs/2026-12-01-s1-working-version-design.md` §4。

一场比赛赛前的样子收成一个视图 `MatchView`：训练用样本表的一行（`view_from_sample`），打分用当天的
研究文件（`view_from_live`），两边共用同一套标签规则与同一份研究块口径（`research_view`）。
标签只看赛前信息；字段缺失返回 None——不算命中也不算未命中。
只写侧车（影子）：不进 belief、不改档位、许可与默认动作。改标签表要升 `VIEW_VERSION`。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nutmeg.decision import tier_edge
from nutmeg.decision.bj_time import bj_iso
from nutmeg.decision.research_view import research_block

VIEW_VERSION = "v1"
FACES = ("3", "1", "0")
_NAME = {"3": "home", "1": "draw", "0": "away"}
_SIDE = {"3": ("home", "away"), "0": ("away", "home")}
CLOSE = 0.15          # 两边接近：|p主 − p客| ≤ 15pp（修正去水口径）
SHORT_REST = 3        # 热门短休：≤3 天
LESS_REST = -2        # 热门比弱方少休 ≥2 天
NEXT_SOON = 3         # 热门下一场在 3 天内

# 赛事名分类：国家队 → 洲际 → 杯赛 → 联赛（先命中先算；「亚冠杯」是洲际不是杯赛）
_KINDS = (
    ("national", ("世界杯", "欧国联", "国际赛", "友谊", "预选", "亚运", "亚洲杯", "欧洲杯",
                  "美洲杯",
                  "非洲杯", "World Cup", "Nations League", "Friendl", "Qualif", "International",
                  "Asian Games")),
    ("continental", ("欧冠", "欧罗巴", "欧联", "欧协联", "亚冠", "解放者", "南美杯", "中北美冠军",
                     "Champions League", "Europa", "Conference League", "Libertadores",
                     "Sudamericana", "CONCACAF")),
    ("cup", ("杯", "锦标赛", "Cup", "Pokal", "Coppa", "Copa", "Taça", "Coupe", "Trophy", "Beker")),
)


def competition_kind(name: str | None) -> str | None:
    """赛事名 → league / cup / continental / national；没有赛事名是 None。"""
    if not name:
        return None
    for kind, words in _KINDS:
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
                   load_row: dict | None, match_id: str | None = None) -> MatchView | None:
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
                     match_id=match_id)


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
    Situation("fav_less_rest", "热门少休", lambda v: _le(_rest_gap(v), LESS_REST)),
    Situation("fav_next_soon", "热门马上还有比赛",
              lambda v: _le(_load(v.load_fav, "next_days"), NEXT_SOON)),
    Situation("long_break", "长歇后",
              lambda v: _any_of(_load(v.load_fav, "long_break"), _load(v.load_dog, "long_break"))),
    Situation("anchor_fail", "锚方 fail", lambda v: _eq(_rs(v, "anchor_integrity"), "fail")),
    Situation("hole_fav", "洞在热门", _hole_fav),
    Situation("fav_absence", "热门有缺阵", lambda v: _side_yes(v, "F_absence_", v.fav_side)),
    Situation("dog_absence", "弱方有缺阵", lambda v: _side_yes(v, "F_absence_", v.dog_side)),
    Situation("spine_gap", "中轴不完整",
              lambda v: _any_of(_eq(_ans(v, "S_spine_intact"), "no"),
                                _is(_lq(v, "q1_spine"), False))),
    Situation("fav_overpriced", "研究说热门高估",
              lambda v: _any_of(_eq(_rs(v, "market_read"), "overpriced"),
                                _eq(_ans(v, "M_market_read"), "overpriced_fav"))),
    Situation("turmoil", "更衣室动荡", lambda v: _flag(v, "dressing_room_turmoil")),
    Situation("two_way", "两头不稳", lambda v: _flag(v, "two_way_instability")),
    Situation("dog_route_real", "弱方路线真实", _label_real),
    Situation("crash_candidate", "崩塌候选", lambda v: _eq(_ans(v, "S_crash_candidate"), "yes")),
    Situation("context_flag", "有情境旗", lambda v: _is(_lq(v, "q4_no_context_flag"), False)),
)
NAMES = {s.id: s.name for s in SITUATIONS}


def situations(v: MatchView) -> dict[str, bool | None]:
    """逐条标签：True / False / None（缺字段）。"""
    out = {}
    for s in SITUATIONS:
        got = s.rule(v)
        out[s.id] = None if got is None else bool(got)
    return out


def active(v: MatchView) -> list[str]:
    return [k for k, on in situations(v).items() if on]
