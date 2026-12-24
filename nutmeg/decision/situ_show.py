"""局面卡上显示哪几条、叫什么（2026-12-24，Jun 看过名单「照做」）。

标签本身（`s1_situations.SITUATIONS`，v4）的编号与条件不动：训练、样本库、F27 等登记实验数的都是它。
这里只管给人看的一层，从旧条件亮着的里面再挑：

- 洞在热门：研究写了洞在哪个位置才显示；1–3 级只显示最高一级。
- 有别的变数：除「更衣室动荡」「两头不稳」两面旗外，还有别的无方向旗或崩盘标记才显示，并写出是哪条。
- 有一队歇了 12 天以上：只认 12–30 天；超过 30 天写「赛程可能没收全」（国家队除外）。
- 热门少休：热门自己只歇 ≤5 天、对手歇 ≤30 天、少 2 天以上。
- 强队中轴缺人：研究认定了哪边是强队才显示。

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
from nutmeg.decision.situ_basis import FLAG_OF, SIDE_CN, clip, label

LONG, GAP, FAV_SHORT = 12, 30, 5
TITLES = {**NAMES, "hole_fav": "洞在热门", "fav_less_rest": "热门少休",
          "long_break": "有一队歇了 12 天以上", "spine_gap": "强队中轴缺人",
          "context_flag": "有别的变数"}
TIGHT = tuple(k for k in TITLES if TITLES[k] != NAMES[k])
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


def show(v: MatchView | None, research: dict | None, situations: dict | None) -> dict:
    """{on: 要显示的编号, notes: {编号: 补一句}, basis: {编号: 换掉的队与依据}, gaps: [缺数据]}。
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
    return {"on": [k for k in on if k not in drop],
            "notes": {k: x for k, x in notes.items() if k not in drop},
            "basis": basis, "gaps": gaps}


def card_name(tag: str, notes: dict | None = None) -> str:
    """局面卡上的写法：新名，括号里带旧名与该注明的话。"""
    name, former = TITLES.get(tag, tag), _FORMER.get(tag)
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


def line(doc: dict, teams: tuple | None = None) -> str:
    """一行里列出要显示的标记（命令行回执）：新名带队，不带旧名。"""
    got = _dict(doc.get("show")) or show(None, None, doc.get("situations"))
    basis = {**_dict(doc.get("tag_basis")), **_dict(got.get("basis"))}
    out = []
    for tag in got["on"]:
        note = _dict(got.get("notes")).get(tag)
        text = label(tag, basis, teams, name=TITLES.get(tag, tag))
        out.append(text + (f"（{note}）" if note else ""))
    return "、".join(out)
