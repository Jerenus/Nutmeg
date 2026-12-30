# ruff: noqa: E501  （说明与 HTML 模板一行一句，不折行）
"""两条路并排：「分析链·主形」与「按价对照形」（Jun 2026-12-30；`FROM`＝26191 起 `packet-check` 查）。

来由：26190 最后几小时用临时脚本按市场价搜出一套「全对概率最高」的票，和终审定稿并在一起看，把终审排在最后才收的
平写成了单。Jun 2026-12-30：「以后这两种路径都需要在 SOP 的过程中就做掉，这样可以比较好的让我去对比」「原本框架比较
明显的形状需要很明确的标明放在第一个环节进行讨论」。所以两条路每期第一版终审定稿就一起出，之后每次定稿按新价重算。

**按价形只作对照，不是推荐**：选票看逻辑上和分析上最成立的组合，不拿全对概率挑票（Jun 2026-11-24、12-19）。这里不判断、不拦票、
不改主形，也不进计数。

- 概率口径同 `betslip preview-set`：`<期>-legs-base.json` 的 `fair` 连乘（`double_basis.fair_of` / `ticket_p`），
  任九多张「至少中一张」用 `slip_group.p_any` 的容斥。搜索里为了快另有整数掩码的算法，只用来比大小；报出的数都由那几个函数算。
- 胜负彩、任九一张：动态规划穷举，和逐一列完等价（全对只跟每场留几面有关，留几面就留价最高的几面；注数只跟双、包各几场有关）。
- 任九两张以上：退火搜索加局部改格，固定随机种子、可重复，**不保证是最高的那一组**；输出写明几个起点里几个到了同一个最好值。
- 预算默认取主形实际用的：胜负彩金额、任九张数与合计、任九单张里最贵的一张。参数覆盖时照参数，`budget.source` 写明。

旁车顶层 `two_paths`（`judgment price-shape --write` 写，不手填）：
{`at`, `price_built_at`（用的是哪一刻的价）, `fair`（那一刻 14 场三面的价，复盘按它算预期）, `budget` {`sfc_yuan`, `renjiu_tickets`, `renjiu_yuan`, `renjiu_slip_yuan`, `source`},
`main` / `price` 各 {`sfc` {`faces`, `notes`, `price`, `p`}, `renjiu` {`tickets`: [同上], `price`, `any`}}（`price` 另写 `method`，
两边都按同一份价现算）, `free`（不限九场的参考：`any`, `price`, `tickets`, `method`）,
`cells`（两条路写得不同的格，见 `cells`）}。
"""
from __future__ import annotations

import html
import math
import random
import re
from itertools import permutations

from nutmeg.decision import double_basis as db
from nutmeg.decision import final_review as fr
from nutmeg.decision import slip_group

e = html.escape

FROM = 26191
FIELD = "two_paths"
SEED = 20261230
STARTS = 12
STEPS = 100_000
HEAT = 0.006
MAX_TICKETS = 4
EXACT = "穷举"
SEARCH = "搜索"
_BIT = {"3": 1, "1": 2, "0": 4}
_FULL = 7


class TwoPathsError(ValueError):
    pass


def required(issue) -> bool:
    s = str(issue or "").strip()
    return s.isdigit() and int(s) >= FROM


# —— 票面 ————————————————————————————————————————————————————————

def _face(mask: int) -> str:
    return "".join(f for f in fr.FACES if mask & _BIT[f])


def _sorted(faces: dict[str, str]) -> dict[str, str]:
    return {n: faces[n] for n in sorted(faces, key=db._int)}


def ticket(faces: dict[str, str], fair: dict, *, sfc: bool) -> dict:
    """一张票的票面、注数、金额、全对；注数与概率都走现成的函数。"""
    faces = _sorted(faces)
    cost = fr.sfc_cost(faces) if sfc else fr.renjiu_cost(faces)
    if cost is None:
        raise TwoPathsError(f"票面写坏了，算不出注数：{faces}")
    return {"faces": faces, **cost, "p": db.ticket_p(faces, fair, sfc=sfc)}


def group(tickets: list[dict], fair: dict) -> dict:
    """任九一组：合计与至少中一张。有选场多于 9 场的复式时整组算术不成立，`any` 写 None。"""
    faces = [t["faces"] for t in tickets]
    ready = all(len(f) == db.RENJIU_PICK for f in faces)
    return {"tickets": tickets, "price": sum(t["price"] for t in tickets),
            "any": slip_group.p_any(faces, fair) if ready else None}


# —— 一张票：穷举 ——————————————————————————————————————————————————

def best_single(fair: dict, nos: list[str], max_notes: int, *, pick: int | None = None) -> dict[str, str]:
    """注数帽内全对概率最高的一张（穷举）。`pick`：从 `nos` 里自由选几场；不给＝全选。
    状态＝(选了几场, 双几场, 包几场)，每个状态只留概率最高的一条；同概率留注数少的。"""
    pick = len(nos) if pick is None else pick
    best: dict[tuple[int, int, int], tuple[float, tuple]] = {(0, 0, 0): (1.0, ())}
    for i, no in enumerate(nos):
        order = sorted(fr.FACES, key=lambda f: -db._mass(fair, no, f))      # 平价时照 310 顺序
        left = len(nos) - i - 1
        nxt: dict[tuple[int, int, int], tuple[float, tuple]] = {}
        for (n, a, b), (p, path) in best.items():
            options = [(n + 1, a, b, 1), (n + 1, a + 1, b, 2), (n + 1, a, b + 1, 3), (n, a, b, 0)]
            for n2, a2, b2, size in options:
                if n2 > pick or n2 + left < pick or 2 ** a2 * 3 ** b2 > max_notes:
                    continue
                face = "".join(sorted(order[:size], key=fr.FACES.index))
                got = (p * (db._mass(fair, no, face) if size else 1.0), (*path, (no, face)) if size else path)
                if (n2, a2, b2) not in nxt or got[0] > nxt[(n2, a2, b2)][0]:
                    nxt[(n2, a2, b2)] = got
        best = nxt
    if not best:
        raise TwoPathsError(f"{len(nos)} 场里选不出 {pick} 场")
    _, (_, path) = max(best.items(), key=lambda kv: (kv[1][0], -(2 ** kv[0][1] * 3 ** kv[0][2])))
    return dict(path)


# —— 几张票：搜索 ——————————————————————————————————————————————————

def best_group(fair: dict, nines: list[list[str]], *, slip_notes: int, total_notes: int,
               pool: list[str] | None = None, seed: int = SEED, starts: int = STARTS,
               steps: int = STEPS) -> tuple[list[dict[str, str]], int]:
    """几张票合起来「至少中一张」最高（退火＋局部改格，固定种子，不保证最高）→ (票面列表, 几个起点到了同一个最好值)。

    `nines`：每张票的场（固定不换）；给了 `pool` 就从 `pool` 里自由选场，每张票的场数同 `nines`。"""
    nos = pool or sorted({n for x in nines for n in x}, key=db._int)
    at = {n: i for i, n in enumerate(nos)}
    k, size = len(nines), len(nos)
    cov = [[sum(db._mass(fair, n, f) for f in fr.FACES if m & _BIT[f]) for m in range(8)] for n in nos]
    pop = [bin(m).count("1") for m in range(8)]
    signs = [(s, 1 if bin(s).count("1") % 2 else -1) for s in range(1, 2 ** k)]
    members = {s: [t for t in range(k) if s >> t & 1] for s, _ in signs}
    if slip_notes < 1 or total_notes < k:
        raise TwoPathsError(f"帽太小，{k} 张票每张至少要 1 注")

    def score(ts: list[list[int]]) -> float:
        total = 0.0
        for s, sign in signs:
            p = 1.0
            for i in range(size):
                m = _FULL
                chosen = False
                for t in members[s]:
                    if x := ts[t][i]:
                        m &= x
                        chosen = True
                if chosen:
                    p *= cov[i][m]
                    if not p:
                        break
            total += sign * p
        return total

    def legal(ts: list[list[int]]) -> bool:
        notes = [math.prod(pop[m] for m in t if m) for t in ts]
        return max(notes) <= slip_notes and sum(notes) <= total_notes

    def tweak(ts: list[list[int]], t: int, changes: dict[int, int]) -> list[list[int]]:
        row = list(ts[t])
        for i, m in changes.items():
            row[i] = m
        return [*ts[:t], row, *ts[t + 1:]]

    def polish(ts: list[list[int]], now: float) -> tuple[list[list[int]], float]:
        """一张票里改一格、改两格、（自由选场时）换一场，直到没有更好的。"""
        while True:
            top, top_p = None, now + 1e-12
            for t in range(k):
                on = [i for i in range(size) if ts[t][i]]
                off = [i for i in range(size) if not ts[t][i]] if pool else []
                moves = [{i: m} for i in on for m in range(1, 8) if m != ts[t][i]]
                moves += [{i: m, j: n} for x, i in enumerate(on) for j in on[x + 1:]
                          for m in range(1, 8) if m != ts[t][i] for n in range(1, 8) if n != ts[t][j]]
                moves += [{i: 0, j: m} for i in on for j in off for m in range(1, 8)]
                for move in moves:
                    new = tweak(ts, t, move)
                    if legal(new) and (p := score(new)) > top_p:
                        top, top_p = new, p
            if top is None:
                return ts, now
            ts, now = top, top_p

    rnd = random.Random(seed)
    top_face = [max(range(3), key=lambda j, i=i: cov[i][1 << j]) for i in range(size)]
    found = []
    for _ in range(starts):
        cur = []
        for nine in nines:
            on = set(rnd.sample(range(size), len(nine))) if pool else {at[n] for n in nine}
            cur.append([1 << top_face[i] if i in on else 0 for i in range(size)])
        now = score(cur)
        best, best_p = cur, now
        for step in range(steps):
            heat = HEAT * (1 - step / steps) + 1e-6
            t = rnd.randrange(k)
            on = [i for i in range(size) if cur[t][i]]
            i, roll = rnd.choice(on), rnd.random()
            if pool and len(on) < size and roll < 0.3:
                j = rnd.choice([x for x in range(size) if not cur[t][x]])
                new = tweak(cur, t, {i: 0, j: rnd.randrange(1, 8)})
            elif k > 1 and roll > 0.8:           # 两张票对调一两格（分工反过来）
                u = rnd.choice([x for x in range(k) if x != t])
                spots = {i, rnd.choice(on)} if roll > 0.9 else {i}
                spots = {x for x in spots if cur[u][x]}
                new = tweak(tweak(cur, t, {x: cur[u][x] for x in spots}), u, {x: cur[t][x] for x in spots})
            elif roll < 0.6:                    # 帽内腾挪要一收一放，一次改两格才走得动
                new = tweak(cur, t, {i: rnd.randrange(1, 8), rnd.choice(on): rnd.randrange(1, 8)})
            else:
                new = tweak(cur, t, {i: rnd.randrange(1, 8)})
            if not legal(new):
                continue
            p = score(new)
            if p >= now or rnd.random() < math.exp((p - now) / heat):
                cur, now = new, p
                if now > best_p:
                    best, best_p = cur, now
        found.append(polish(best, best_p))
    top_p = max(p for _, p in found)
    same = [ts for ts, p in found if top_p - p < 1e-9]
    return [{nos[i]: _face(m) for i, m in enumerate(t) if m} for t in same[0]], len(same)


def _pair(main: list[dict[str, str]], price: list[dict[str, str]]) -> list[dict[str, str]]:
    """按价的几张票没有先后，排成和主形逐张比时不同的格最少的次序。"""
    def diff(order) -> int:
        return sum(a.get(n) != b.get(n) for a, b in zip(main, order, strict=False) for n in {*a, *b})

    return list(min(permutations(price), key=diff))


# —— 组装 ————————————————————————————————————————————————————————

def _caps(main: dict, sfc_cap, tickets, renjiu_cap, slip_cap) -> dict:
    rj = main["renjiu"]
    given = [name for name, v in (("胜负彩帽", sfc_cap), ("任九张数", tickets), ("任九合计帽", renjiu_cap),
                                  ("任九单张帽", slip_cap)) if v is not None]
    n = tickets if tickets is not None else len(rj["tickets"]) if rj else 0
    if not 0 <= n <= MAX_TICKETS:
        raise TwoPathsError(f"任九张数只算 1–{MAX_TICKETS} 张")
    total = renjiu_cap if renjiu_cap is not None else rj["price"] if rj else None
    if slip_cap is None and n:
        # 张数或合计改了，主形单张用了多少就不再是口径：单张只受合计管
        slip_cap = total if tickets is not None or renjiu_cap is not None else max(t["price"] for t in rj["tickets"])
    return {"sfc_yuan": sfc_cap if sfc_cap is not None else main["sfc"]["price"] if main["sfc"] else None,
            "renjiu_tickets": n, "renjiu_yuan": total if n else None, "renjiu_slip_yuan": slip_cap if n else None,
            "source": f"参数给的：{'、'.join(given)}；其余照主形实际用的" if given else "主形实际用的"}


def build(packet: dict, legs_doc: dict, *, sfc_cap: int | None = None, renjiu_tickets: int | None = None,
          renjiu_cap: int | None = None, renjiu_slip_cap: int | None = None, seed: int = SEED,
          starts: int = STARTS, steps: int = STEPS, at: str = "") -> dict:
    """旁车 `two_paths` 的内容。没有终审定稿、缺价、票面写坏 → `TwoPathsError`。"""
    final = packet.get("final") if isinstance(packet.get("final"), dict) else {}
    faces = db.tickets(final)
    if not faces:
        raise TwoPathsError("旁车还没有终审定稿（final.sfc / final.renjiu），没有主形可对；先写定稿再算")
    fair = db.fair_of(legs_doc.get("legs"))
    nos = [str(i) for i in range(1, 15)]
    if miss := [n for n in nos if n not in fair]:
        raise TwoPathsError(f"legs-base 缺价：场 {'、'.join(miss)}")
    rj_faces = [f for tid, f in faces.items() if tid != db.SFC]
    main = {"sfc": ticket(faces[db.SFC], fair, sfc=True) if db.SFC in faces else None,
            "renjiu": group([ticket(f, fair, sfc=False) for f in rj_faces], fair) if rj_faces else None}
    budget = _caps(main, sfc_cap, renjiu_tickets, renjiu_cap, renjiu_slip_cap)
    price: dict = {"sfc": None, "renjiu": None}
    free = None
    if budget["sfc_yuan"] is not None:
        price["sfc"] = {**ticket(best_single(fair, nos, budget["sfc_yuan"] // fr.NOTE_YUAN), fair, sfc=True),
                        "method": EXACT}
    n = budget["renjiu_tickets"]
    if n:
        if not rj_faces:
            raise TwoPathsError("主形没有任九，不知道用哪九场")
        if budget["renjiu_yuan"] is None:
            raise TwoPathsError("任九合计帽缺")
        # 主形是选场多于 9 场的复式时，整组算术不成立，不硬凑
        if bad := [i for i, f in enumerate(rj_faces, 1) if len(f) != db.RENJIU_PICK]:
            raise TwoPathsError(f"主形任九第 {'、'.join(map(str, bad))} 张不是恰好 9 场，按价对照不算复式")
        nines = [list(rj_faces[i] if i < len(rj_faces) else rj_faces[0]) for i in range(n)]
        slip, total = budget["renjiu_slip_yuan"] // fr.NOTE_YUAN, budget["renjiu_yuan"] // fr.NOTE_YUAN

        def solve(pool: list[str] | None) -> dict:
            if n == 1:
                got = best_single(fair, pool or sorted(nines[0], key=db._int), min(slip, total), pick=db.RENJIU_PICK)
                return {**group([ticket(got, fair, sfc=False)], fair), "method": EXACT}
            got, same = best_group(fair, nines, slip_notes=slip, total_notes=total, pool=pool,
                                   seed=seed, starts=starts, steps=steps)
            return {**group([ticket(f, fair, sfc=False) for f in _pair(rj_faces, got)], fair),
                    "method": SEARCH, "seed": seed, "starts": starts, "same": same}

        price["renjiu"], free = solve(None), solve(nos)
        if free["any"] < price["renjiu"]["any"]:     # 同一批九场也是自由选场的一种，搜索没碰到就拿它顶上
            free = price["renjiu"]
    out = {"at": at, "price_built_at": legs_doc.get("built_at"), "budget": budget,
           "fair": {n: {f: round(db._mass(fair, n, f), 4) for f in fr.FACES} for n in nos}, "main": main, "price": price,
           "free": free}
    return {**out, "cells": cells(packet, out, fair)}


# —— 交叉格 ——————————————————————————————————————————————————————

_CN_BY = {"jun": "Jun 裁", fr.RULING_BY_DELEGATED: "代裁"}
_MENTION = re.compile(r"场\s*(\d{1,2})(?!\d)([^场，；。、：:（()）]{0,10}?)(?<![\d/])(310|31|30|10|3|1|0)(?![\d/])")


def _scope(text: str) -> str | None:
    """条目与裁决只提到一种玩法 → 只管那种票；都提到或都没提 → 都管。"""
    sfc, rj = "胜负彩" in text, "任九" in text
    return None if sfc == rj else db.SFC if sfc else "rj"


def rulings_of(final: dict, tid: str, no: str) -> dict:
    """这张票这一格裁过什么 → {`by`, `key`, `face`, `other`}。`by` 是 jun / nutmeg-delegated / None（没裁过）。

    面先取条目的 `a_face` / `b_face`，再认裁中那种读法的文字里点名的「场 N … 面」（一条裁决常管两场）。
    Jun 亲裁的优先于代裁，同一类取时刻最晚的。`other`：管到这场、但条目没写面的裁决（翻没翻要人看）。"""
    from nutmeg.decision.bj_time import parse_bj
    from nutmeg.decision.dissent import face_set, match_no

    faced, other = [], []
    for i, c in enumerate(fr.rulings_applied(final)):
        key = str(c.get("key"))
        if not c["ruled"] or key.startswith(f"{db.KEY_PREFIX}:") and key.split(":")[1] != tid:
            continue
        text = str(c.get(c["pick"]) or "")
        scope = _scope("".join(str(c.get(k) or "") for k in ("a", "b", "ruling_note")))
        if scope and not tid.startswith(scope):
            continue
        by = fr.RULING_BY_DELEGATED if c["delegated"] else fr.RULING_BY_JUN[0]
        own = match_no(c) == no
        face = face_set(c.get(f"{c['pick']}_face")) if own else None
        if face is None:
            face = next((f for n, _, f in _MENTION.findall(text) if db._no(n) == no), None)
        when = parse_bj(c.get("ruling_at"))
        if face:
            faced.append((by == "jun", when.timestamp() if when else 0.0, i, by, key, face))
        elif own:
            other.append({"by": by, "key": key})
    if faced:
        *_, by, key, face = max(faced)
        return {"by": by, "key": key, "face": face, "other": other}
    by = None if not other else "jun" if any(x["by"] == "jun" for x in other) else other[0]["by"]
    return {"by": by, "key": None, "face": None, "other": other}


def _kind(packet: dict, final: dict, tid: str, no: str, face: str, drow: dict | None, row: dict) -> str:
    if len(face) == 3:
        return "包"
    if len(face) == 2:
        return "双"
    if not face:
        return "不选"
    if (drow or {}).get("cut") is True:
        return "帽逼单（五条全不成立）" if fr.passed(row) == 0 else "帽逼单"
    if db.judged_double(final, row, tid, no):
        return "帽逼单（没写收单行）"
    return "判断单"


def cells(packet: dict, paths: dict, fair: dict) -> list[dict]:
    """两条路写得不同的格，一格一行。主形的依据全从旁车已有字段取，缺的写 None；按价形的依据就是这一格的价。

    `flipped`：这一格裁过、写了面，而按价形的面不是裁中的面（主形是帽逼单时，按价形写回裁中的双不算翻）。"""
    final = packet["final"]
    by_no = {db._no(r.get("no")): r for r in packet.get("rows") or [] if isinstance(r, dict)}
    t1 = fr._by_no(final.get("t1"))
    drows = {(str(r.get("ticket")), r["no"]): r for r in db.rows(final)}

    def pairs():
        a, b = paths["main"]["sfc"], paths["price"]["sfc"]
        if a and b:
            yield db.SFC, a["faces"], b["faces"]
        a, b = paths["main"]["renjiu"], paths["price"]["renjiu"]
        for i, (x, y) in enumerate(zip((a or {}).get("tickets") or [], (b or {}).get("tickets") or [], strict=False), 1):
            yield f"rj{i}", x["faces"], y["faces"]

    out = []
    for tid, mine, other in pairs():
        order = db.order_of(final, tid)
        for no in sorted({*mine, *other}, key=db._int):
            a, b = mine.get(no, ""), other.get(no, "")
            if a == b:
                continue
            row, mark, drow = by_no.get(no) or {}, t1.get(no) or {}, drows.get((tid, no))
            k = fr.passed(row)
            ruling = rulings_of(final, tid, no)
            out.append({
                "ticket": tid, "no": no, "match": row.get("match"), "main": a, "price": b,
                "fair": {f: round(db._mass(fair, no, f), 4) for f in fr.FACES},
                "kind": _kind(packet, final, tid, no, a, drow, row),
                "hole_side": mark.get("hole_side"), "hole_type": mark.get("hole_type"), "anchor": row.get("anchor"),
                "licence": f"{k}/5" if k is not None else None,
                "cut_rank": [order.index(no) + 1, len(order)] if no in order else None,
                "drop_basis": (drow or {}).get("drop_basis"), "second_live": (drow or {}).get("second_live"),
                "second_why": (drow or {}).get("second_why"),
                "ruling": ruling, "flipped": bool(ruling["face"]) and b != ruling["face"]})
    return out


# —— 文字输出 ——————————————————————————————————————————————————————

def _pct(x) -> str:
    return f"{x * 100:.2f}%" if isinstance(x, int | float) else "缺"


def method_text(x: dict | None) -> str:
    if not x:
        return "缺"
    if x.get("method") == EXACT:
        return "穷举"
    return f"搜索，不保证最高；种子 {x.get('seed')}，{x.get('starts')} 个起点里 {x.get('same')} 个到了这个值"


def budget_text(b: dict) -> str:
    bits = [f"胜负彩 ≤¥{b['sfc_yuan']:,}"] if b.get("sfc_yuan") is not None else []
    if b.get("renjiu_tickets"):
        bits.append(f"任九 {b['renjiu_tickets']} 张合计 ≤¥{b['renjiu_yuan']:,}、单张 ≤¥{b['renjiu_slip_yuan']:,}")
    return f"{'；'.join(bits)}（{b.get('source') or '缺'}）"


def ruling_text(x: dict) -> str:
    r = x.get("ruling") or {}
    who = _CN_BY.get(r.get("by"), "没裁过")
    if r.get("face"):
        return f"{who} {r['face']}（{r['key']}）"
    if r.get("other"):
        return f"{who}过，条目没写面（{'、'.join(o['key'] for o in r['other'])}），翻没翻要人看"
    return who


def _faces_text(faces: dict) -> str:
    return " ".join(f"{n}:{f}" for n, f in faces.items())


def lines(doc: dict) -> list[str]:
    """命令行输出。"""
    out = [f"价：{doc['price_built_at'] or '缺'}（legs-base 的 built_at；口径同 betslip preview-set）",
           f"预算：{budget_text(doc['budget'])}"]
    for name, path in (("分析链·主形", doc["main"]), ("按价对照形（只对照，不是推荐）", doc["price"])):
        out.append(f"【{name}】")
        if t := path["sfc"]:
            out.append(f"  胜负彩 {t['notes']} 注 ¥{t['price']:,} 全对 {_pct(t['p'])}"
                       + (f"（{method_text(t)}）" if t.get("method") else "") + f"  {_faces_text(t['faces'])}")
        if g := path["renjiu"]:
            out += [f"  任九{i} {t['notes']} 注 ¥{t['price']:,} 全对 {_pct(t['p'])}  {_faces_text(t['faces'])}"
                    for i, t in enumerate(g["tickets"], 1)]
            out.append(f"  任九合计 ¥{g['price']:,}，至少中一张 {_pct(g['any'])}"
                       + (f"（{method_text(g)}）" if g.get("method") else ""))
    if f := doc["free"]:
        out.append(f"参考：任九不限九场、自由选场，按价至少中一张 {_pct(f['any'])}，合计 ¥{f['price']:,}（{method_text(f)}）")
    flips = [x for x in doc["cells"] if x["flipped"]]
    n_jun = sum(1 for x in flips if x["ruling"]["by"] == "jun")
    out.append(f"交叉格 {len(doc['cells'])} 格，其中翻了裁决 {len(flips)} 格（Jun 亲裁 {n_jun}、代裁 {len(flips) - n_jun}）")
    for x in doc["cells"]:
        out.append(f"  {'⚠ 翻裁决 ' if x['flipped'] else ''}{db.ticket_label(x['ticket'])} 场 {x['no']}：主形 {x['main'] or '不选'}"
                   f"（{x['kind']}）｜按价 {x['price'] or '不选'}｜价 {_fair_text(x)}｜{ruling_text(x)}")
    return out


def _fair_text(x: dict) -> str:
    return " ".join(f"{fr.FACE_CN[f]}{x['fair'][f] * 100:.1f}" for f in fr.FACES)


# —— packet-check（只报不拦） ————————————————————————————————————————————

def check_lines(packet: dict, doc, issue, *, price_built_at=None) -> list[str]:
    """`FROM` 起：缺这一块、张数或帽和主形不一致、主形或价改过没重算，各一行。没有终审定稿的另有检查报。"""
    final = packet.get("final") if isinstance(packet, dict) else None
    if not required(issue) or not isinstance(final, dict) or not (now := db.tickets(final)):
        return []
    rerun = "跑 judgment price-shape --write"
    if not isinstance(doc, dict) or not all(isinstance(doc.get(k), dict) for k in ("budget", "main", "price")):
        return [f"两条路并排：旁车没有 {FIELD}（按价对照形与交叉格），{rerun}"]
    out = []
    costs = {tid: (fr.sfc_cost(f) if tid == db.SFC else fr.renjiu_cost(f)) for tid, f in now.items()}
    if None in costs.values():
        return ["两条路并排：主形票面写坏了，没核"]
    rj = [c["price"] for tid, c in costs.items() if tid != db.SFC]
    b = doc["budget"]
    diff = []
    if (want := costs[db.SFC]["price"] if db.SFC in costs else None) != b.get("sfc_yuan"):
        diff.append(f"胜负彩帽 ¥{b.get('sfc_yuan')}，主形 ¥{want}")
    if len(rj) != b.get("renjiu_tickets"):
        diff.append(f"任九 {b.get('renjiu_tickets')} 张，主形 {len(rj)} 张")
    if rj and sum(rj) != b.get("renjiu_yuan"):
        diff.append(f"任九合计帽 ¥{b.get('renjiu_yuan')}，主形 ¥{sum(rj)}")
    if diff:
        out.append(f"两条路并排：按价形和主形不是同一预算（{'；'.join(diff)}），{rerun}")
    was = {db.SFC: doc["main"].get("sfc")} if doc["main"].get("sfc") else {}
    was |= {f"rj{i}": t for i, t in enumerate((doc["main"].get("renjiu") or {}).get("tickets") or [], 1)}
    if {tid: t.get("faces") for tid, t in was.items()} != now:
        out.append(f"两条路并排：主形改过，按价形和交叉格还是照旧主形出的，{rerun}")
    if price_built_at and doc.get("price_built_at") != price_built_at:
        out.append(f"两条路并排：用的是 {doc.get('price_built_at') or '缺'} 的价，legs-base 已是 {price_built_at}，{rerun}")
    return out


# —— 页面 ————————————————————————————————————————————————————————

CSS = """
.tp-tag{display:inline-block;font-size:13px;font-weight:700;padding:1px 9px;margin-left:8px;vertical-align:middle;box-shadow:inset 0 0 0 1px var(--line);color:var(--muted)}
.tp-price .fn-tk{border:1px dashed var(--muted)}
.tp-flip{display:inline-block;font-size:12.5px;font-weight:700;color:var(--bg);background:var(--hit);padding:1px 7px;margin-bottom:3px}
.tp-flip.del{color:var(--hit);background:none;box-shadow:inset 0 0 0 1px var(--hit)}
table.tp tr.flip td{background:var(--hit-soft)}
table.tp td{overflow-wrap:anywhere}
@media (max-width:640px){
  table.tp thead{display:none}
  table.tp tr{display:block;padding:8px 0;border-bottom:1px solid var(--line)}
  table.tp td{display:block;position:relative;border:0;padding:4px 8px 4px 6.5em}
  table.tp td::before{content:attr(data-l);position:absolute;left:8px;width:5.5em;color:var(--muted);font-size:12.5px}
}
"""


def shown(view: dict) -> bool:
    """旁车写了这一块，或 `FROM` 起的期（没写就写缺）。旧期没有这个字段 → 页面不变。"""
    return view["packet"].get("final") is not None and (isinstance(view.get(FIELD), dict) or required(view.get("issue")))


def _sum_row(name: str, a: dict | None, b: dict | None, *, p: str = "p") -> str:
    def cell(x: dict | None) -> str:
        if not x:
            return "缺"
        notes = f"{x['notes']} 注 · " if "notes" in x else "合计 "
        return f"{notes}¥{x['price']:,}<br><b>{_pct(x.get(p))}</b>"

    return (f'<tr><td data-l="票">{e(name)}</td><td data-l="主形">{cell(a)}</td><td data-l="按价形">{cell(b)}</td></tr>')


def _main_basis(x: dict) -> str:
    side = f"洞在{x['hole_side']}" if x.get("hole_side") else "洞在哪一方缺"
    hole = f"{side}：{x['hole_type']}" if x.get("hole_type") else side
    rank = f"收单顺序第 {x['cut_rank'][0]}/{x['cut_rank'][1]}" if x.get("cut_rank") else "不在收单顺序里"
    out = [f"许可 {x.get('licence') or '不数'} · {rank}", hole, f"锚方：{x.get('anchor') or '缺'}"]
    if x.get("drop_basis"):
        out.append(f"排掉那一面：{x['drop_basis']}")
    if x.get("second_why"):
        out.append(f"第二面{x.get('second_live') or '缺'}：{x['second_why']}")
    return "".join(f'<div class="sub">{e(str(s))}</div>' for s in out)


def _price_basis(x: dict) -> str:
    def mass(face: str) -> str:
        return f"{sum(x['fair'][f] for f in face) * 100:.1f}%" if face else "—"

    add, cut = ([f for f in fr.FACES if f in one and f not in two] for one, two in ((x["price"], x["main"]), (x["main"], x["price"])))
    moves = [f"{word}{'、'.join(f'{fr.FACE_CN[f]} {x["fair"][f] * 100:.1f}%' for f in got)}"
             for word, got in (("加回 ", add), ("去掉 ", cut)) if got]
    return (f'<div class="sub">这一格盖住 {mass(x["price"])}，主形 {mass(x["main"])}</div>'
            f'<div class="sub">{e("；".join(moves))}</div><div class="sub">价 {e(_fair_text(x))}</div>')


def _flip_tag(x: dict) -> str:
    """翻了 Jun 亲裁的整行上底色、实心标；翻了代裁的描边标。"""
    if not x["flipped"]:
        return ""
    jun = x["ruling"]["by"] == "jun"
    return f'<span class="tp-flip{"" if jun else " del"}">按价形翻了{" Jun 的裁决" if jun else "代裁"}</span><br>'


def _cells_html(rows: list[dict]) -> str:
    if not rows:
        return "<p>两条路每一格都一样。</p>"
    flips = [x for x in rows if x["flipped"]]
    n_jun = sum(1 for x in flips if x["ruling"]["by"] == "jun")
    trs = "".join(
        f'<tr{" class=flip" if x["flipped"] and x["ruling"]["by"] == "jun" else ""}><td data-l="票·场">{e(db.ticket_label(x["ticket"]))} '
        f'<a href="#m{e(x["no"])}">场 {e(x["no"])}</a><div class="sub">{e(str(x.get("match") or ""))}</div></td>'
        f'<td data-l="主形"><b>{e(x["main"] or "不选")}</b> {e(x["kind"])}{_main_basis(x)}</td>'
        f'<td data-l="按价形"><b>{e(x["price"] or "不选")}</b>{_price_basis(x)}</td>'
        f'<td data-l="谁裁过">{_flip_tag(x)}{e(ruling_text(x))}</td></tr>'
        for x in rows)
    return (f'<p class="sub">两条路写得不同的 {len(rows)} 格；按价形翻了裁决的 {len(flips)} 格（Jun 亲裁 {n_jun}、代裁 {len(flips) - n_jun}）。'
            '每格各看各的依据，不拿一份总的回测整批否掉哪一边。</p>'
            '<div class="fn-wrap"><table class="fn tp"><thead><tr><th>票·场</th><th>主形·依据</th><th>按价形·价</th><th>谁裁过</th></tr></thead>'
            f'<tbody>{trs}</tbody></table></div>')


def render_html(view: dict) -> str:
    """紧跟「分析链·主形」的一块。只照旁车排版，不现算。"""
    from nutmeg.decision.packet_final import _strip  # packet_final 在模块级引本模块，只能晚引

    if not shown(view):
        return ""
    head = '<h2>按价最优<span class="tp-tag">只对照，不是推荐</span></h2>'
    doc = view.get(FIELD)
    if not isinstance(doc, dict):
        return (f'<section id="twopaths" class="front tp-price">{head}<div class="pk-missing">缺：旁车没有 {FIELD}'
                f'（{FROM} 起每次定稿跑 judgment price-shape --write）。</div></section>')
    main, price, rows = doc["main"], doc["price"], view["packet"]["rows"]
    stale = ""
    if doc.get("price_built_at") != view.get("price_built_at"):
        stale = f'<p class="fn-unruled">legs-base 的价已是 {e(str(view.get("price_built_at") or "缺"))}，这一块用的还是上一份价。</p>'
    out = (f'<p class="sub">同一份价（{e(str(doc.get("price_built_at") or "缺"))}）、{e(budget_text(doc["budget"]))}，把全对概率推到最高的写法。'
           '选票看分析上最成立的组合，不拿全对概率挑票；这一块给 Jun 对比用。</p>' + stale)
    trs = _sum_row("胜负彩全对", main.get("sfc"), price.get("sfc"))
    mine, other = main.get("renjiu") or {}, price.get("renjiu") or {}
    a, b = mine.get("tickets") or [], other.get("tickets") or []
    for i in range(max(len(a), len(b))):
        trs += _sum_row(f"任九{i + 1}全对", a[i] if i < len(a) else None, b[i] if i < len(b) else None)
    if a or b:
        trs += _sum_row("任九至少中一张", mine or None, other or None, p="any")
    out += ('<div class="fn-wrap"><table class="fn tp"><thead><tr><th>票</th><th>分析链·主形</th><th>按价形</th></tr></thead>'
            f'<tbody>{trs}</tbody></table></div>')
    for name, t in [("胜负彩", price.get("sfc")), *((f"任九 {i}", t) for i, t in enumerate(b, 1))]:
        if t:
            out += (f'<div class="fn-tk"><div><b>按价形 · {e(name)}</b></div>{_strip(t["faces"], rows)}'
                    f'<div class="tkn"><span><small>注数·金额</small>{t["notes"]} 注 · ¥{t["price"]:,}</span>'
                    f'<span><small>全对概率（只展示）</small>{_pct(t["p"])}</span></div></div>')
    how = [f"{name}：{method_text(x)}" for name, x in (("胜负彩", price.get("sfc")), ("任九", price.get("renjiu"))) if x]
    out += f'<p class="fn-line">怎么算的——{e("；".join(how))}。</p>'
    if free := doc.get("free"):
        out += (f'<p class="fn-line">参考：任九不限九场、自由选场，按价至少中一张 <b>{_pct(free["any"])}</b>，合计 ¥{free["price"]:,}'
                f'（{e(method_text(free))}）。不进下面的交叉格。</p>')
    return f'<section id="twopaths" class="front tp-price">{head}{out}<h3>交叉格</h3>{_cells_html(doc.get("cells") or [])}</section>'
