# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""相似案例卡的新问法（草稿，2027-01-01）：每场都写倾向和把握，开奖后全部可计。**没登记、没接进任何命令，这里起不了会话。**

登记稿：`docs/superpowers/evidence/2027-01-01-case-card-lean-prereg-draft.md`。粗筛、挑案例、翻结果照旧用 `case_card.py`，只换最后一步的提示。

- 倾向＝三面里「比市场价说的更常开出」的那一面，不是最可能的那一面；没有「不动」。
- 记分＝那一面开没开（1/0）− 那一面的市场去水价；主读数＝全部可计场的平均，每 100 场。把握不加权，只并排。
- 一场比赛只算一次（两期都有的，取先封存的）；作废、未开奖、没写成的不计。
- 满 `n_min` 之前只给场数。
"""
from __future__ import annotations

import hashlib
from datetime import timedelta

from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.s1_situations import FACES
from nutmeg.decision.system_final import window

VERSION = "cc3-draft"
LEAN = {"主胜": "3", "平": "1", "客胜": "0"}
SURE = ("小", "中", "大")
Z = 1.959964
LOOK = timedelta(days=3)        # 同两支队、开球差在三天以内算同一场（改期、两期重复）

LEAN_PROMPT = """一场还没踢的足球赛（target），和几场事先挑好的相似旧比赛（cases）。旧比赛现在带上了赛果、赛后过程（process：进球时刻和方式、红牌、xG、射门，比分类都是主队在前）和当时的判读。挑选在看到赛果之前就定死了，不能换。

target.price 是市场给三面的概率（百分数）。请回答一个问题：主胜、平、客胜里，哪一面真正开出的机会比市场给的更高？

- lean：必须选一面。问的不是哪一面最可能开，是哪一面被市场低估。热门、平、弱方都可以选，没有默认答案。
- 市场价多半已经很准，差别可能很小。这不是不选的理由：差别小，就把 sure 写「小」。
- sure：「小」＝基本在猜；「中」＝旧比赛里有一个说得清的过程，target 具备其中大部分条件；「大」＝不止一场旧比赛是同一个过程，target 条件都具备，而且看得出价格没反映。
- 过程只看 process 里写了的。missing 列的是没有材料的项，不许凭记忆补，也不许当成没发生；goals 是空列表才是没进球。进球方式写「方式没写」就是不知道。
- 三五场的胜负比例本身说明不了多少，要看为什么赢、为什么翻。
- why 两三句：哪几场、什么过程、target 哪里一样、哪里可能不一样。只是在猜就直说在猜。
- wrong_if 一句：出现什么情况说明这个倾向错了。
只按给定格式回 JSON，中文。"""

_TEXT = {"type": "string"}
LEAN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["lean", "sure", "why", "wrong_if"], "properties": {
    "lean": {"type": "string", "enum": list(LEAN)}, "sure": {"type": "string", "enum": list(SURE)}, "why": _TEXT, "wrong_if": _TEXT}}
SHA = hashlib.sha256(LEAN_PROMPT.encode()).hexdigest()[:12]


def priced_in_time(built_at, sealed_at, sale_deadline) -> bool:
    """价是不是停售当天那一档以后的，卡是不是停售前封存的。读不出 → False，整期记缺。"""
    span, built, sealed = window(sale_deadline), parse_bj(built_at), parse_bj(sealed_at)
    return bool(span and built and sealed) and span[0] <= built <= sealed < span[2]


def card(target: dict, reply: dict, cases: list[dict], *, kickoff: str, sealed_at: str) -> dict:
    """一场的卡：倾向、把握、三面去水价（归一）、旧场开了哪几面。取值不对 → ValueError，这场记缺。"""
    if reply.get("lean") not in LEAN or reply.get("sure") not in SURE:
        raise ValueError(f"倾向或把握写坏了：{reply.get('lean')}／{reply.get('sure')}")
    if not cases:
        raise ValueError("没有案例的场不写倾向，记缺")
    price = {f: float(target["price"][zh]) for zh, f in LEAN.items()}
    total = sum(price.values())
    return {"no": str(target["no"]), "version": VERSION, "prompt_sha": SHA, "home": target["home"], "away": target["away"], "kickoff": kickoff,
            "sealed_at": sealed_at, "fair": {f: p / total for f, p in price.items()}, "fav_face": target["fav_face"],
            "lean_face": LEAN[reply["lean"]], "sure": reply["sure"], "why": reply["why"], "wrong_if": reply["wrong_if"],
            "case_faces": [LEAN.get(c.get("opened")) for c in cases]}


def _once(cards: list[dict]) -> list[dict]:
    out: list[dict] = []
    for c in sorted(cards, key=lambda c: parse_bj(c["sealed_at"])):
        if not any((c["home"], c["away"]) == (o["home"], o["away"]) and abs(parse_bj(c["kickoff"]) - parse_bj(o["kickoff"])) <= LOOK for o in out):
            out.append(c)
    return out


def _mean(pairs: list[tuple[bool, float]]) -> dict:
    """[(开没开, 那一面的价)] → 每 100 场多中几场和 95% 区间。"""
    n = len(pairs)
    if not n:
        return {"n": 0}
    mid, half = 100 * sum(hit - p for hit, p in pairs) / n, 100 * Z * sum(p * (1 - p) for _, p in pairs) ** 0.5 / n
    return {"n": n, "per100": mid, "low": mid - half, "high": mid + half}


def kind(c: dict) -> str:
    return "平" if c["lean_face"] == "1" else "热门" if c["lean_face"] == c["fav_face"] else "弱方"


def most_cases(c: dict) -> str | None:
    """旧场里开得最多的那一面；并列、缺赛果 → None。"""
    faces = [f for f in c["case_faces"] if f]
    top = sorted(((faces.count(f), f) for f in FACES), reverse=True)
    return top[0][1] if faces and top[0][0] > top[1][0] else None


def reading(cards: list[dict], opened: dict[tuple[str, str], str], n_min: int) -> dict:
    """`cards` 每张带 `issue`；`opened`：{(期, 场号): 面}。满 `n_min` 之前只给场数和倾向的构成，不给中没中。"""
    got = [(c, opened[c["issue"], c["no"]]) for c in _once(cards) if opened.get((c["issue"], c["no"])) in FACES]
    out = {"n": len(got), "n_min": n_min, "kinds": {k: sum(kind(c) == k for c, _ in got) for k in ("热门", "平", "弱方")},
           "sures": {s: sum(c["sure"] == s for c, _ in got) for s in SURE}}
    if len(got) < n_min:
        return {**out, "state": "没满，只给场数"}

    def of(rows, face=lambda c: c["lean_face"]):
        return _mean([(f == face(c), c["fair"][face(c)]) for c, f in rows])

    main = of(got)
    state = "成立" if main["low"] > 0 else "不成立" if main["high"] < 0 else "看不出"
    return {**out, "state": state, "main": main, "side": {
        **{f"把握{s}": of([x for x in got if x[0]["sure"] == s]) for s in SURE},
        **{f"倾向{k}": of([x for x in got if kind(x[0]) == k]) for k in ("热门", "平", "弱方")},
        "同一批场闭眼押热门": of(got, lambda c: c["fav_face"]),
        "照抄旧场开得最多的面": of([x for x in got if most_cases(x[0])], most_cases)}}
