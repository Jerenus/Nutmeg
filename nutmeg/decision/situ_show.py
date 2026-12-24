"""局面卡上显示哪几条、叫什么（2026-12-24，Jun 看过名单「照做」）。

标签本身（`s1_situations.SITUATIONS`，v4）的编号与条件不动：训练、样本库、F27 等登记实验数的都是它。
这里只管给人看的一层，从旧条件亮着的里面再挑：

- 洞在热门：研究写了洞在哪个位置才显示；1–3 级只显示最高一级。
- 有别的变数：除「更衣室动荡」「两头不稳」两面旗外，还有别的无方向旗或崩盘标记才显示，并写出是哪条。
- 有一队歇了 12 天以上：只认 12–30 天；超过 30 天写「赛程可能没收全」（国家队除外）。
- 热门少休：热门自己只歇 ≤5 天、对手歇 ≤30 天、少 2 天以上。
- 强队中轴缺人：研究认定了哪边是强队才显示。

研究填了三样新提问（`situ_fields`，26189 停售后上线）的场，三条过渡名换成分开的标记：更衣室动荡 →
帅位不稳 / 刚换帅或临时带队 / 队内闹矛盾；弱方路线真实 → 弱方有具体打法（不当信号）与
弱方有赢球的路；两头不稳 → 同一队攻防都缺人。旧研究、或两队没答全又一条都没亮的，留过渡名。

研究或台账在写卡之后变过、新条件核不了的，照旧条件显示并注明「旧条件」，不猜。
"""
from __future__ import annotations

from nutmeg.decision.s1_situations import (
    FORMER,
    NAMES,
    SITUATIONS,
    MatchView,
    competition_kind,
)
from nutmeg.decision.situ_basis import FLAG_OF, SIDE_CN, clip, label, team
from nutmeg.decision.situ_fields import KEY, MISSING, SIDES
from nutmeg.decision.situ_fields import read as read_notes

LONG, GAP, FAV_SHORT = 12, 30, 5
TITLES = {**NAMES, "hole_fav": "洞在热门", "fav_less_rest": "热门少休",
          "long_break": "有一队歇了 12 天以上", "spine_gap": "强队中轴缺人",
          "context_flag": "有别的变数"}
TIGHT = tuple(k for k in TITLES if TITLES[k] != NAMES[k])
NEW = {"bench_pressure": "帅位不稳", "bench_new": "刚换帅或临时带队", "team_conflict": "队内闹矛盾",
       "dog_can_win": "弱方有赢球的路", "both_ends": "同一队攻防都缺人"}
"""只在显示层有的标记：不是标签表里的编号，不进训练、样本库与任何登记实验。"""
NEW_SIGNAL = ("bench_pressure", "bench_new", "team_conflict", "both_ends")
_SPLIT_FROM = {"bench_pressure": "更衣室动荡", "bench_new": "更衣室动荡",
               "team_conflict": "更衣室动荡", "both_ends": "两头不稳"}
_ROUTE = "弱方有具体打法"
_HINT = {"crash_candidate": "缺人、赛程密、没动力里占两条",
         "fav_fatigue_high": "赛程、缺人占两条"}
_LEVELS = ("hole_gate3", "hole_gate2", "hole_fav")
_FLAG_CN = {"undecided_second_leg": "次回合胜负未定", "source_disagreement": "国际盘和体彩反向",
            "venue_anomaly": "场地特殊", "information_asymmetry": "一方资料很少",
            "opening_promoted_vs_paper": "开季升班马对强队",
            "opening_new_coach_debut": "开季新帅首秀"}
_FORMER = {k: name for name, k in FORMER.items()}
_RULE = {s.id: s.rule for s in SITUATIONS}
NO_NEXT = "热门马上还有比赛（台账没有下一场的日期，这条判不了）"


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _others(research: dict) -> list[str]:
    """两面分队旗以外的无方向旗与崩盘标记。旗名后面带说明的按旗名认。"""
    out = []
    for key in ("nondirectional_flags", "crash_markers"):
        got = research.get(key)
        for flag in got if isinstance(got, list) else []:
            text = str(flag).strip()
            base = text.split("（")[0].split("：")[0].split("(")[0].split(":")[0].strip()
            if text and base not in FLAG_OF.values():
                out.append(_FLAG_CN.get(base) or clip(text, 40))
    return list(dict.fromkeys(out))


def _long(v: MatchView) -> tuple[list, list]:
    """(算数的, 多半没收全的)：[(哪一方, 天数)]。"""
    national = competition_kind(v.competition) == "national"
    ok, gap = [], []
    for side, load in ((v.fav_side, v.load_fav), (v.dog_side, v.load_dog)):
        days = _dict(load).get("rest_days")
        if side and days is not None and days >= LONG:
            (ok if days <= GAP or national else gap).append((side, days))
    return sorted(ok, reverse=True), sorted(gap, reverse=True)      # 主在前


def _rests(got: list) -> str:
    return "；".join(f"{SIDE_CN[s]}：休 {d} 天" for s, d in got)


def _sided(got: dict[str, str]) -> dict:
    """{哪一方: 依据} → 一条 {side, basis, src}。"""
    text = ("；".join(f"{SIDE_CN[s]}：{x or '缺'}" for s, x in got.items()) if len(got) == 2
            else next(iter(got.values())))
    return {"side": "both" if len(got) == 2 else next(iter(got)), "basis": text or None,
            "src": "研究写明" if text else None}


def _split(v: MatchView, research: dict, situations: dict) -> dict[str, dict | None]:
    """三样新提问 → {过渡标记: 换成的 {新标记: 依据}}；没答、答不全又没亮的不列（留过渡名）。"""
    notes, out = read_notes(research), {}
    bench: dict[str, dict] = {}
    ends: dict[str, str] = {}
    for side in SIDES:
        x = notes[side]
        for tag, lit in (("bench_pressure", x["bench"] == "pressure"),
                         ("bench_new", x["bench"] in ("new", "caretaker")),
                         ("team_conflict", x["conflict"] == "yes")):
            if lit:
                bench.setdefault(tag, {})[side] = x["basis"]
        attack, defence = x["missing_attack"], x["missing_defence"]
        if MISSING not in (attack, defence) and attack and defence:
            ends[side] = f"进攻端缺 {'、'.join(attack)}；防守端缺 {'、'.join(defence)}"
    if bench or all(MISSING not in (notes[s]["bench"], notes[s]["conflict"]) for s in SIDES):
        out["turmoil"] = {k: _sided(bench[k]) for k in NEW if k in bench}
    if ends or all(MISSING not in (notes[s]["missing_attack"], notes[s]["missing_defence"])
                   for s in SIDES):
        out["two_way"] = {"both_ends": _sided(ends)} if ends else {}
    if notes["leads_to"] != MISSING:
        path = _dict(_dict(research.get("strength_balance")).get("underdog_path"))
        can = (notes["leads_to"] == "win" and path.get("exists") is not False
               and not situations.get("close_match"))
        routes = path.get("routes") if isinstance(path.get("routes"), list) else []
        text = "；".join(str(r) for r in routes[:2])
        side = path.get("side") if path.get("side") in SIDES else v.dog_side
        out["dog_route_real"] = ({"dog_can_win": {"side": side, "basis": text or None,
                                                  "src": "研究弱方路线" if text else None}}
                                 if can else {})
    return out


def show(v: MatchView | None, research: dict | None, situations: dict | None) -> dict:
    """{on: 要显示的编号, notes: {编号: 补一句}, basis: {编号: 换掉的队与依据}, gaps: [缺数据],
    titles: {编号: 换掉的名字}}。
    `v` 为 None＝核不了新条件（研究改过版等），按旧条件显示。"""
    situations, research = situations or {}, _dict(research)
    on = [s.id for s in SITUATIONS if situations.get(s.id)]
    notes: dict[str, str] = {}
    basis: dict[str, dict] = {}
    gaps = [NO_NEXT] if situations.get("fav_next_soon") is None else []
    drop: set[str] = set()
    unit = _dict(research.get("hole_location")).get("unit")
    placed = str(unit or "none").strip().lower() != "none"
    for tag in on:
        if tag not in TIGHT and tag not in (*_LEVELS, "hole_fav_unpriced"):
            continue
        if v is None or _RULE[tag](v) is not True:
            if tag in TIGHT:
                notes[tag] = "旧条件"
            continue
        keep = True
        if tag in _LEVELS:
            keep = placed
        elif tag == "hole_fav_unpriced":
            if not placed:
                notes[tag] = "研究没写洞在哪个位置"
        elif tag == "context_flag":
            others = _others(research)
            keep = bool(others)
            notes[tag] = "、".join(others)
        elif tag == "long_break":
            ok, gap = _long(v)
            keep = bool(ok)
            if ok:
                basis[tag] = {"side": "both" if len(ok) == 2 else ok[0][0],
                              "basis": _rests(ok), "src": "赛程台账"}
            if gap:
                gaps.append(f"休息天数（{_rests(gap)}，赛程可能没收全）")
        elif tag == "fav_less_rest":
            keep = v.load_fav["rest_days"] <= FAV_SHORT and v.load_dog["rest_days"] <= GAP
        elif tag == "spine_gap":
            keep = (research.get("anchor_side") or research.get("anchor")) in ("home", "away")
        if not keep:
            drop.add(tag)
            notes.pop(tag, None)
    top = next((k for k in _LEVELS if k in on and k not in drop), None)
    drop |= {k for k in _LEVELS if k != top}
    titles: dict[str, str] = {}
    split = _split(v, research, situations) if v is not None and KEY in research else {}
    shown: list[str] = []
    for tag in (s.id for s in SITUATIONS):
        lit = tag in on and tag not in drop
        if tag == "dog_route_real" and tag in split and lit:      # 旧条件留作小字，不当信号
            titles[tag] = _ROUTE
            if read_notes(research)["leads_to"] == "draw":
                notes[tag] = "研究说主要通向平局"
            shown.append(tag)
        elif lit and tag not in split:
            shown.append(tag)
        shown += split.get(tag) or {}
        basis.update(split.get(tag) or {})
    return {"on": shown, "notes": {k: x for k, x in notes.items() if k in shown},
            "basis": basis, "gaps": gaps, "titles": titles}


def title(tag: str, shown: dict | None = None) -> str:
    return _dict(_dict(shown).get("titles")).get(tag) or NEW.get(tag) or TITLES.get(tag, tag)


def card_name(tag: str, notes: dict | None = None, titles: dict | None = None) -> str:
    """局面卡上的写法：新名，括号里带旧名与该注明的话。"""
    name, former = title(tag, {"titles": titles}), _FORMER.get(tag) or _SPLIT_FROM.get(tag)
    said = []
    if former and former != name:
        said.append(f"旧名：{former}")
    if name.endswith("）") and former:                    # 「（旧记录没分…）」并进同一个括号
        name, _, tail = name[:-1].partition("（")
        said.append(tail)
    if tag in _HINT:
        said.append(_HINT[tag])
    extra = (notes or {}).get(tag)
    which = tag == "context_flag" and extra and extra != "旧条件"     # 写出是哪条变数
    if extra and not which:
        said.append(extra)
    return name + (f"（{'；'.join(said)}）" if said else "") + (f"：{extra}" if which else "")


def with_team(tag: str, shown: dict, basis: dict | None, teams: tuple | None = None) -> str:
    """一个标记带队（一行里用），不带旧名。"""
    basis = {**_dict(basis), **_dict(shown.get("basis"))}
    if tag in NEW:
        return f"{NEW[tag]}〔{team(_dict(basis.get(tag)).get('side'), teams)}〕"
    return label(tag, basis, teams, name=title(tag, shown))


def line(doc: dict, teams: tuple | None = None) -> str:
    """一行里列出要显示的标记（命令行回执）：新名带队，不带旧名。"""
    got = _dict(doc.get("show")) or show(None, None, doc.get("situations"))
    out = []
    for tag in got["on"]:
        note = _dict(got.get("notes")).get(tag)
        text = with_team(tag, got, doc.get("tag_basis"), teams)
        out.append(text + (f"（{note}）" if note else ""))
    return "、".join(out)
