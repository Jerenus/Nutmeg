# ruff: noqa: E501  （说明与输出一行一句，不折行）
"""按价算的两种票：胜负彩大奖形、任九高命中形。

27001 起是推荐位（宪法 §2 第 3 条，Jun 2026-12-31 签）；接进出包、检查、登记、复盘的部分在 `recommended.py`。
这里只算票：不改机器初稿、两条路和系统定稿，不写任何文件。

- 大奖形：票里每一个组合估计的税后一等奖都 ≥ `FLOOR_YUAN`，在这些票里取全对概率最高的一张；没有这样的票就回 None，不凑。
  一张的解是精确的（不分格的帕累托前沿）。两张的组合不重复：第一张取它那个注数帽下最好的，第二张在「和第一张不重复」
  的条件下也精确；但第一张是逐个注数帽试的，**两张合起来不保证是全局最高**。
- 奖金是停售前的估计：销量＝近 10 期中位＋滚入额（同 `pool_ev.pool_line`），滚入取上一期开奖后公布的余额，中奖注数用
  `nutmeg/data/jackpot_prize_coef.json` 的系数。估的是同样热度下的平均情形，
  同热度的期之间中奖注数差得很开，¥10 万是估计线，不是保证。
- 任九高命中形：帽内九场全中概率最高的一张，准带包，自由选场（`two_paths.best_single` 穷举）。
- 概率口径同 `betslip preview-set`：legs-base 的 `fair` 连乘。
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from functools import cache
from pathlib import Path

import numpy as np

from nutmeg.decision import double_basis as db
from nutmeg.decision import final_review as fr
from nutmeg.decision import pool_ev, two_paths
from nutmeg.decision.bj_time import parse_bj

FLOOR_YUAN = 100_000            # 每个组合估计税后一等奖的下限
PRIZE_CAP_YUAN = 5_000_000.0    # 单注一等奖封顶（税前）
SFC_TOTAL_YUAN, SFC_SLIP_YUAN, SFC_TICKETS = 768, 512, 2     # 宪法 §4 的配额（Jun 2026-12-31 签）
RENJIU_YUAN = 256
COEF_PATH = Path(__file__).resolve().parents[1] / "data" / "jackpot_prize_coef.json"
NOS = [str(i) for i in range(1, 15)]
_FACE_SETS = ("3", "1", "0", "31", "30", "10", "310")
_EPS = 1e-12


class JackpotError(ValueError):
    pass


# —— 奖金估计 ——————————————————————————————————————————————————————

@cache
def coefficients() -> dict:
    return json.loads(COEF_PATH.read_text(encoding="utf-8"))


def pool_estimate(prizes: dict[str, dict], issue: str) -> dict:
    """停售前能知道的销量与滚入 → {`sales`, `rollover`, `rollover_known`}。滚入没公布按 0 算（门槛更严）。"""
    base = pool_ev.sales_forecast(prizes, issue)
    if not base:
        raise JackpotError("没有往期销量，估不出奖金（先跑 `nutmeg gym prizes-cache`）")
    carried = pool_ev.carried_in(prizes, issue)
    rollover = max(carried or 0.0, 0.0)
    return {"sales": base + pool_ev.SALES_PER_ROLLOVER * rollover, "rollover": rollover,
            "rollover_known": carried is not None}


def first_prize(log_p: float, pool: dict) -> float:
    """Σlog p 为 `log_p` 的那个组合全对时，每注一等奖税后估多少。"""
    c = coefficients()
    winners = pool["sales"] / 2 * math.exp(c["b0"] + c["b1"] * (log_p + 20))
    gross = min(PRIZE_CAP_YUAN, (pool_ev.FIRST_SHARE * pool["sales"] + pool["rollover"]) / (winners + 1))
    return gross * (1 - pool_ev.TAX) if gross > pool_ev.TAX_FLOOR_YUAN else gross


def hottest_allowed(pool: dict) -> float | None:
    """Σlog p 最高到多少，估计税后一等奖仍 ≥ `FLOOR_YUAN`；奖池本身不够 → None。"""
    gross = FLOOR_YUAN / (1 - pool_ev.TAX)
    winners = (pool_ev.FIRST_SHARE * pool["sales"] + pool["rollover"]) / gross - 1
    if winners <= 0:
        return None
    c = coefficients()
    return (math.log(winners / (pool["sales"] / 2)) - c["b0"]) / c["b1"] - 20


def lowest_prize(faces: dict[str, str], fair: dict, pool: dict) -> float:
    """票里最热的那个组合全对时，估计的税后一等奖——整张票最低的一个。"""
    return first_prize(sum(math.log(max(db._mass(fair, n, f) for f in fs)) for n, fs in faces.items()), pool)


# —— 大奖形 ————————————————————————————————————————————————————————

def _solve(fair: dict, hottest: float, max_notes: int, allow: dict[str, str | tuple[str, ...]] | None = None
           ) -> dict[int, tuple[float, dict[str, str]]]:
    """{注数: (全对概率, 票面)}：最热组合的 Σlog p ≤ `hottest`，每种注数各取全对最高的一张。

    状态＝(双几场, 包几场)，每个状态留「冷度、概率」互不压过的全部走法，所以不丢解。`allow`：某些场只准用这些面（字符串），
    或只准用这几种写法（元组，见 `forced`）。"""
    need = -hottest
    options = []
    for no in NOS:
        ok = (allow or {}).get(no, fr.FACES)
        options.append([(f, len(f), -math.log(max(db._mass(fair, no, x) for x in f)), math.log(db._mass(fair, no, f)))
                        for f in _FACE_SETS if (f in ok if isinstance(ok, tuple) else set(f) <= set(ok))])
    colder = [0.0] * 15             # 剩下的场最多还能再冷多少
    for i in reversed(range(14)):
        colder[i] = colder[i + 1] + max(o[2] for o in options[i])
    states = {(0, 0): (np.zeros(1), np.zeros(1))}
    back = []
    for i in range(14):
        reach: dict[tuple[int, int], list] = {}
        for (a, b), (cold, logp) in states.items():
            for face, size, c, m in options[i]:
                key = (a + (size == 2), b + (size == 3))
                if 2 ** key[0] * 3 ** key[1] <= max_notes:
                    reach.setdefault(key, []).append((cold + c, logp + m, face, (a, b)))
        states, trail = {}, {}
        for key, parts in reach.items():
            cold, logp = (np.concatenate([x[j] for x in parts]) for j in (0, 1))
            part = np.repeat(np.arange(len(parts)), [len(x[0]) for x in parts])
            at = np.concatenate([np.arange(len(x[0])) for x in parts])
            alive = np.flatnonzero(cold + colder[i + 1] >= need - _EPS)
            if not len(alive):
                continue
            cold = np.minimum(cold, need)              # 够冷以后再冷没有用
            alive = alive[np.lexsort((-logp[alive], -cold[alive]))]
            best = np.maximum.accumulate(logp[alive])
            alive = alive[np.r_[True, logp[alive][1:] > best[:-1]]]
            states[key] = (cold[alive], logp[alive])
            trail[key] = (part[alive], at[alive], [(x[2], x[3]) for x in parts])
        back.append(trail)
    found: dict[int, tuple[float, dict[str, str]]] = {}
    for key, (_, logp) in states.items():
        j, state, faces = int(np.argmax(logp)), key, {}
        p = math.exp(logp[j])
        for i in reversed(range(14)):
            part, at, parts = back[i][state]
            faces[NOS[i]], state = parts[part[j]]
            j = int(at[j])
        found[2 ** key[0] * 3 ** key[1]] = (p, {n: faces[n] for n in NOS})
    return found


def _best(found: dict[int, tuple[float, dict]], max_notes: int) -> tuple[float, dict] | None:
    fits = [n for n in found if n <= max_notes]
    return found[max(fits, key=lambda n: (found[n][0], -n))] if fits else None


def overlap(a: dict[str, str], b: dict[str, str]) -> bool:
    """两张票有没有买到同一个组合。"""
    return all(set(a[n]) & set(b[n]) for n in NOS)


def _second(fair: dict, hottest: float, first: dict[str, str], max_notes: int) -> tuple[float, dict] | None:
    """和 `first` 没有相同组合的票里全对最高的一张。不重复＝至少有一场的面完全错开，逐场试一遍就全了。"""
    tries = []
    for no in NOS:
        rest = "".join(f for f in fr.FACES if f not in first[no])
        if rest and (got := _best(_solve(fair, hottest, max_notes, {no: rest}), max_notes)):
            tries.append(got)
    return max(tries, key=lambda x: x[0]) if tries else None


def jackpot(fair: dict, pool: dict, *, tickets: int = SFC_TICKETS, total_yuan: int = SFC_TOTAL_YUAN,
            slip_yuan: int = SFC_SLIP_YUAN) -> list[dict[str, str]] | None:
    """大奖形一张或两张的票面；找不到合格的 → None。要两张而第二张凑不出时只回一张。"""
    if tickets not in (1, 2):
        raise JackpotError("大奖形只算一张或两张")
    slip, total = min(slip_yuan, total_yuan) // fr.NOTE_YUAN, total_yuan // fr.NOTE_YUAN
    hottest = hottest_allowed(pool)
    if hottest is None or slip < 1:
        return None
    found = _solve(fair, hottest, slip)
    single = _best(found, slip)
    if single is None or tickets == 1:
        return [single[1]] if single else None
    best_p, best = single[0], [single[1]]
    seen: list[dict] = []
    for cap in sorted(found, reverse=True):
        p, first = _best(found, cap)
        if first in seen:
            continue
        seen.append(first)
        room = min(slip, total - fr.sfc_cost(first)["notes"])
        if room < 1 or 2 * p <= best_p:           # 从大到小试，第二张不会比第一张更好
            continue
        second = _second(fair, hottest, first, room)
        if second and p + second[0] > best_p:
            best_p, best = p + second[0], [first, second[1]]
    return best


# —— 指定某几场（Jun 2026-12-31「都加」；推荐位不用，只给换格清单和并排的纸面票） ————————————————————

def forced(hot: dict[str, str], must: list[str] | tuple = (), must_not: list[str] | tuple = ()) -> dict[str, tuple[str, ...]]:
    """「必须押热门」「必须不押热门」→ `_solve` 的 `allow`。`hot`：{场: 热门面}，没有热门的场不在里面。"""
    if both := sorted(set(must) & set(must_not), key=int):
        raise JackpotError(f"场 {'、'.join(both)} 同时写了必须押和必须不押")
    if none := sorted({*must, *must_not} - set(hot), key=lambda n: int(n) if n.isdigit() else 0):
        raise JackpotError(f"场 {'、'.join(none)} 没有热门（场号写错、平局最大或主客一样），不能指定")
    return ({n: tuple(f for f in _FACE_SETS if hot[n] in f) for n in must}
            | {n: tuple(f for f in _FACE_SETS if hot[n] not in f) for n in must_not})


def around(fair: dict, pool: dict, base: list[dict[str, str]], allow: dict[str, tuple[str, ...]], *,
           total_yuan: int = SFC_TOTAL_YUAN, slip_yuan: int = SFC_SLIP_YUAN) -> list[dict[str, str]] | None:
    """照 `allow` 重排的大奖形；`base` 是不加约束的那一份（`jackpot` 的结果）。第一张凑不出过门槛的 → None。

    **只约束第一张**：注数不超过 `base` 第一张；`base` 有两张的，第二张不受约束，在剩下的钱里取和新的第一张不重复的最好一张。
    `base` 第一张本来就合要求 → 原样还回去。"""
    if all(base[0][n] in ok for n, ok in allow.items()):
        return list(base)
    hottest = hottest_allowed(pool)
    cap = fr.sfc_cost(base[0])["notes"]
    got = _best(_solve(fair, hottest, cap, allow), cap)
    if got is None:
        return None
    first = got[1]
    room = min(slip_yuan // fr.NOTE_YUAN, total_yuan // fr.NOTE_YUAN - fr.sfc_cost(first)["notes"])
    if len(base) == 1 or room < 1:
        return [first]
    free = _best(_solve(fair, hottest, room), room)          # 不设条件最好的一张要是不重复，就不用逐场试
    second = free if free and not overlap(first, free[1]) else _second(fair, hottest, first, room)
    return [first, second[1]] if second else [first]


# —— 任九 ————————————————————————————————————————————————————————

def renjiu(fair: dict, *, yuan: int = RENJIU_YUAN) -> dict[str, str]:
    """九场全中概率最高的一张。包哪几场对概率没有影响（盖满＝1），平手时包最大一面价最低的场，免得价差一个舍入位就换场。"""
    faces = two_paths.best_single(fair, NOS, yuan // fr.NOTE_YUAN, pick=db.RENJIU_PICK)
    kept = {n: f for n, f in faces.items() if len(f) < 3}
    even = sorted((n for n in NOS if n not in kept), key=lambda n: max(db._mass(fair, n, f) for f in fr.FACES))
    full = even[:len(faces) - len(kept)]
    return {n: kept.get(n, fr.FACES) for n in NOS if n in kept or n in full}


# —— 一期 ————————————————————————————————————————————————————————

def build(legs_doc: dict, issue_doc: dict, packet: dict, prizes: dict[str, dict], issue: str, *,
          sfc_tickets: int = SFC_TICKETS, sfc_total: int = SFC_TOTAL_YUAN, sfc_slip: int = SFC_SLIP_YUAN,
          renjiu_yuan: int = RENJIU_YUAN) -> dict:
    """一期的两种票和对照。没有停售前的价、缺价 → `JackpotError`。"""
    fair = db.fair_of(legs_doc.get("legs"))
    if miss := [n for n in NOS if n not in fair]:
        raise JackpotError(f"legs-base 缺价：场 {'、'.join(miss)}")
    if bad := [n for n in NOS if min(db._mass(fair, n, f) for f in fr.FACES) <= 0]:
        raise JackpotError(f"legs-base 有面的价不是正数：场 {'、'.join(bad)}")
    at: datetime | None = parse_bj(legs_doc.get("built_at"))
    deadline = parse_bj(issue_doc.get("sale_deadline"))
    if at is None or deadline is None:
        raise JackpotError("缺价的时刻或停售时间，分不清这份价是不是停售前的")
    if at >= deadline:
        raise JackpotError(f"legs-base 是停售后的价（{legs_doc['built_at']}），不用")
    pool = pool_estimate(prizes, issue)
    got = jackpot(fair, pool, tickets=sfc_tickets, total_yuan=sfc_total, slip_yuan=sfc_slip) or []
    sfc = [{**two_paths.ticket(f, fair, sfc=True), "prize_min": lowest_prize(f, fair, pool)} for f in got]
    rj = two_paths.ticket(renjiu(fair, yuan=renjiu_yuan), fair, sfc=False)
    slip = min(sfc_slip, sfc_total)
    price = two_paths.ticket(two_paths.best_single(fair, NOS, slip // fr.NOTE_YUAN), fair, sfc=True)
    main = db.tickets(packet.get("final"))
    columns = {f"大奖形{i}": t["faces"] for i, t in enumerate(sfc, 1)}
    mine = main.get(db.SFC)
    against = {"按价形": price["faces"], **({"主形": mine} if mine else {})}
    rj_main = {db.ticket_label(k): f for k, f in main.items() if k != db.SFC}
    return {"issue": str(issue), "price_built_at": legs_doc["built_at"], "coef": coefficients()["version"], "pool": pool,
            "floor": FLOOR_YUAN, "sfc": sfc, "sfc_asked": sfc_tickets, "price_shape": {**price, "cap": slip}, "renjiu": rj,
            "sfc_diff": _diff(columns, against) if sfc else [], "has_main": {"sfc": bool(mine), "renjiu": bool(rj_main)},
            "renjiu_diff": _diff({"高命中形": rj["faces"]}, rj_main)}


def _diff(tickets: dict[str, dict], against: dict[str, dict]) -> list[dict]:
    """任何一张和任何一个对照写得不同的场，各列一行；没选的场写「不选」。"""
    out = []
    for n in NOS:
        row = {k: f.get(n) or "不选" for k, f in {**tickets, **against}.items()}
        if any(row[t] != row[a] for t in tickets for a in against):
            out.append({"no": n, **row})
    return out


def lines(doc: dict) -> list[str]:
    """命令行输出。"""
    pool = doc["pool"]
    known = f"滚入 ¥{pool['rollover']:,.0f}" if pool["rollover_known"] else "滚入还没公布，按 0 算（门槛更严）"
    out = [f"{doc['issue']} 按价两种票（推荐位；不登记）",
           f"价：{doc['price_built_at']}；预计销量 ¥{pool['sales']:,.0f}，{known}；奖金系数 {doc['coef']}（奖金是估计，不是保证）",
           "【胜负彩大奖形】"]
    for i, t in enumerate(doc["sfc"], 1):
        out += [f"  第 {i} 张 {t['notes']} 注 ¥{t['price']:,}　全对 1/{1 / t['p']:,.0f}（{t['p']:.3%}）　估计税后一等奖"
                f"最低 ¥{t['prize_min']:,.0f}",
                f"    {two_paths._faces_text(t['faces'])}"]
    if len(doc["sfc"]) == 2:
        p = sum(t["p"] for t in doc["sfc"])
        out.append(f"  两张组合不重复，合计 ¥{sum(t['price'] for t in doc['sfc']):,}，中一张 1/{1 / p:,.0f}（{p:.3%}）")
    elif not doc["sfc"]:
        out.append(f"  找不到每个组合估计都 ≥¥{doc['floor']:,} 的票，不出")
    elif doc["sfc_asked"] == 2:
        out.append("  第二张凑不出更好的，只出一张")
    rj = doc["renjiu"]
    out += ["【任九高命中形】", f"  {rj['notes']} 注 ¥{rj['price']:,}　九场全中 1/{1 / rj['p']:,.1f}（{rj['p']:.2%}）",
            f"    {two_paths._faces_text(rj['faces'])}"]
    ps = doc["price_shape"]
    if doc["sfc"]:
        out.append(f"【胜负彩不同的格】按价形＝¥{ps['cap']:,} 内全对最高的一张（¥{ps['price']:,}，1/{1 / ps['p']:,.0f}）"
                   + ("" if doc["has_main"]["sfc"] else "；旁车没有胜负彩定稿，不比主形"))
        out += [_row(x) for x in doc["sfc_diff"]] or ["  没有"]
    out.append("【任九不同的格】高命中形本身就是自由选场的按价形，只和主形比")
    out += ([_row(x) for x in doc["renjiu_diff"]] or ["  没有"]) if doc["has_main"]["renjiu"] else ["  旁车没有任九定稿，不比"]
    return out


def _row(x: dict) -> str:
    return f"  场 {x['no']}：" + "｜".join(f"{k} {v}" for k, v in x.items() if k != "no")
