"""局面标记说的是哪一队、依据是什么（2026-12-22，Jun 12-19 问 26187 场 9「更衣室动荡是哪一边」）。

标签规则（`s1_situations.SITUATIONS`）只给亮 / 不亮。本模块给亮着的**分队**标记补两样：
队（home / away / both）与一句依据。只读、只展示：不改哪条标记亮、不进打分、不进训练、不进样本表。

- 依据只摘研究或台账里已有的文字，不新编；摘不到就是 None，页面写「缺」。
- 大多数标记的队由定义决定（热门方 / 弱方 / 锚方）；没有锚方的均势场，锚方类标记的队是缺。
- 「更衣室动荡」「两头不稳」两条来自研究的无方向旗，旗本身没有队：先读研究的 `flag_sides`
  （2026-12-22 起契约要写）；旧研究只认两种写死的对法——更衣室动荡＝`strength_balance.events`
  里字面写着「帅位」或「更衣室」的条目（条目自带 side），两头不稳＝`hole_location.unit=both`
  （契约定义就是攻防两端同时缺）的那一方；都对不上就是缺，不猜。
"""
from __future__ import annotations

import re

from nutmeg.decision.s1_situations import NAMES, SITUATIONS, MatchView, two_step

WHOLE = frozenset({"band_A", "band_B", "band_b", "band_C", "fav_away", "close_match", "cup",
                   "continental", "national", "context_flag"})
"""整场的标记：价格结构、赛事类型，以及「有情境旗」（只说这场挂了旗，不说哪一队）。其余都是分队的。"""

FLAG_OF = {"turmoil": "dressing_room_turmoil", "two_way": "two_way_instability"}
SIDED_FLAGS = frozenset(FLAG_OF.values())
SIDE_CN = {"home": "主", "away": "客", "both": "两队"}
CLIP = 90
_SIDES = ("home", "away")
_TURMOIL = re.compile("帅位|更衣室")
_RULE = {s.id: s.rule for s in SITUATIONS}
_HOLE = ("hole_fav", "hole_fav_unpriced", "hole_gate2", "hole_gate3")


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _text(x) -> str | None:
    got = " ".join(x.split()) if isinstance(x, str) else ""
    return got or None


def _mark(side, basis=None, src: str | None = None) -> dict:
    basis = _text(basis)
    return {"side": side if side in SIDE_CN else None, "basis": basis,
            "src": src if basis else None}


def flag_mark(flag: str, *, flag_sides, strength_balance, hole) -> dict:
    """一面分队的无方向旗 → {side, basis, src}；研究没写明、旧字段也对不上 → 全 None。"""
    said = _dict(_dict(flag_sides).get(flag))
    if said.get("side") in SIDE_CN:
        return _mark(said["side"], said.get("basis"), "研究写明")
    if flag == "dressing_room_turmoil":
        hits: dict[str, str] = {}
        events = _dict(strength_balance).get("events")
        for ev in events if isinstance(events, list) else []:
            text = _text(_dict(ev).get("event"))
            if text and ev.get("side") in _SIDES and _TURMOIL.search(text):
                hits.setdefault(ev["side"], text)
        if len(hits) == 2:
            return _mark("both", f"主：{hits['home']}；客：{hits['away']}", "研究事件清单")
        for side, text in hits.items():
            return _mark(side, text, "研究事件清单")
    if flag == "two_way_instability" and _dict(hole).get("unit") == "both":
        return _mark(hole.get("side"), hole.get("detail"), "研究洞位说明")
    return _mark(None)


def _rubric(research: dict, item: str, answer: str) -> str | None:
    got = _dict(_dict(_dict(research.get("rubric")).get("items")).get(item))
    return _text(got.get("note")) if got.get("answer") == answer else None


def _rest(load: dict | None) -> str | None:
    days = _dict(load).get("rest_days")
    return None if days is None else f"休 {days} 天"


def _one(tag: str, v: MatchView, research: dict) -> dict:
    fav, dog = v.fav_side, v.dog_side
    anchor = research.get("anchor_side") or research.get("anchor")
    anchor = anchor if anchor in _SIDES else None
    hole = _dict(research.get("hole_location"))
    detail, on_anchor = hole.get("detail"), hole.get("side") in (anchor, "both")
    if tag in FLAG_OF:
        return flag_mark(FLAG_OF[tag], flag_sides=research.get("flag_sides"),
                         strength_balance=research.get("strength_balance"), hole=hole)
    if tag in _HOLE:
        return _mark(fav, detail, "研究洞位说明")
    if tag in ("fav_absence", "dog_absence"):
        side = fav if tag == "fav_absence" else dog
        return _mark(side, _rubric(research, f"F_absence_{side}", "yes"), "研究问题表")
    if tag in ("spine_gap", "anchor_fail"):
        note = _rubric(research, "S_spine_intact", "no")
        if note:
            return _mark(anchor, note, "研究问题表")
        return _mark(anchor, detail if anchor and on_anchor else None, "研究洞位说明")
    if tag == "crash_candidate":
        return _mark(anchor, _rubric(research, "S_crash_candidate", "yes"), "研究问题表")
    if tag == "fav_overpriced":
        return _mark(fav, _rubric(research, "M_market_read", "overpriced_fav"), "研究问题表")
    if tag == "dog_route_real":
        path = _dict(_dict(research.get("strength_balance")).get("underdog_path"))
        side = path.get("side") if path.get("side") in _SIDES else dog
        routes = path.get("routes") if isinstance(path.get("routes"), list) else []
        return _mark(side, "；".join(str(x) for x in routes[:2]), "研究弱方路线")
    if tag == "warn2":       # 三项照许可栏（`packet_doc.licence_warnings`）的叫法写
        lit = ["锚方 fail"] if research.get("anchor_integrity") == "fail" else []
        if _dict(_dict(_dict(research.get("rubric")).get("items")).get("S_crash_candidate")).get(
                "answer") == "yes":
            lit.append("崩塌候选")
        if _dict(research.get("license_questions")).get("q5_no_rotation_window") is False:
            lit.append("轮换窗口")
        return _mark(anchor, "、".join(lit), "研究预警项")
    if tag in ("fav_short_rest", "fav_less_rest"):
        mine, other = _rest(v.load_fav), _rest(v.load_dog)
        return _mark(fav, mine and mine + (f"，对手{other}" if other else ""), "赛程台账")
    if tag == "fav_next_soon":
        days = _dict(v.load_fav).get("next_days")
        return _mark(fav, None if days is None else f"{days} 天后还有比赛", "赛程台账")
    if tag == "long_break":
        on = [(s, x) for s, x in ((fav, v.load_fav), (dog, v.load_dog))
              if _dict(x).get("long_break")]
        text = "；".join(f"{SIDE_CN[s]}：{_rest(x)}" for s, x in sorted(on, reverse=True)
                        if s and _rest(x))
        return _mark("both" if len(on) == 2 else on[0][0] if on else None, text, "赛程台账")
    if tag in ("fav_fatigue_high", "fatigue_two_step"):
        got = two_step(v) or {}
        text = (_dict(got.get("fav")).get("text") if tag == "fav_fatigue_high"
                else str(got.get("text") or "").split("；弱方疲劳")[0])
        return _mark(fav, text, "翻车两步机读")
    return _mark(fav)      # 画像两条（fav_obs_open / fav_profile_stale）：队有定义，依据没有留


def basis_of(v: MatchView, research: dict | None, situations: dict | None) -> dict[str, dict]:
    """亮着的分队标记 → {标记: {side, basis, src}}。按现在的输入这条已经不亮（卡写下以后台账变了）
    时只留队、依据记缺，免得把后来的数当成当时的依据。"""
    out = {}
    for tag, on in (situations or {}).items():
        if not on or tag in WHOLE or tag not in _RULE:
            continue
        got = _one(tag, v, _dict(research))
        out[tag] = got if _RULE[tag](v) is True else _mark(got["side"])
    return out


def clip(text: str | None, n: int = CLIP) -> str:
    text = _text(text) or ""
    return text if len(text) <= n else text[: n - 1] + "…"


def team(side: str | None, teams: tuple | None = None) -> str:
    """队的写法：有队名「莱比锡红牛（主）」，没有就「主队」；取不到写「哪队缺」。"""
    if side is None:
        return "哪队缺"
    names = dict(zip(_SIDES, teams or (), strict=False))
    if side == "both":
        both = "、".join(names[s] for s in _SIDES if names.get(s))
        return f"两队（{both}）" if both else "两队"
    return f"{names[side]}（{SIDE_CN[side]}）" if names.get(side) else f"{SIDE_CN[side]}队"


def label(tag: str, basis: dict | None, teams: tuple | None = None,
          name: str | None = None) -> str:
    """标记名带队（一行里用）：整场的只写名字。`name` 不给就用标签表里的名字。"""
    name = name or NAMES.get(tag, tag)
    if tag in WHOLE or tag not in _RULE:
        return name
    return f"{name}〔{team(_dict(_dict(basis).get(tag)).get('side'), teams)}〕"
