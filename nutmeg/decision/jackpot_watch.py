# ruff: noqa: E501  （说明与输出一行一句，不折行）
"""大奖形的并排对照（Jun 2026-12-31「都加」；27001 起）：**只是纸面，推荐位仍是按价版，不进票、不拦票。**

- **代价怎么量**（`cost`）：约束只加在第一张上（`jackpot_ticket.around`），所以代价只看第一张：同样注数以内，第一张的全对机会掉几成。
  不拿两张合计当代价：第二张不受约束，常常就换成原来的第一张，合计几乎不掉，看不出这一格贵不贵；合计另列一个数。
- **换格清单**（`swaps`）：每一场「必须押热门」「必须不押热门」各掉多少；凑不出过门槛的票写「做不到」，掉 ≤`CHEAP` 的标出来。
- **判断排序版**（`judged`）：读终审的热门不胜三档（`fav_miss.py`，只认写好依据、价在范围内的），写「更可能不胜」的必须不押、
  「比价更可能赢」的必须押，逐条加约束。先后次序写死：热门价离 50% 近的先加，一样近的按场号小的先加。加上这一条以后累计代价
  超过 `MAX_COST`，或凑不出过门槛的票 → 跳过这一条、写明原因，接着试下一条。
- **单选否决**（`veto`）：按价版里写成热门单的场，点出核心警示（`s1_hot.CORE` 四条）亮得最多的一场，一样多取热门价低的，再取场号小的。
  只显示，次日记倒没倒；**没有登记**，不累计。
- **存一份**（`save` / `auto`）：`<期>-jackpot-watch.json` 只写一次。价用 `<期>-system-final.json` 冻住的那份，两版票、三档、代价、警示同一刻算、
  同一刻存；所以先要有 system-final，停售后不补存。没人存由巡检（`zucai-lineup-watch`）代存。合计帽和推荐位一样：月池用完时 ≤¥512。
  单独一个文件，不进旁车，也不碰旁车里的推荐位（`recommended`）；两边的价刻不同时，按价版的票面可以和推荐位不一样。
- **次日**（`retro_lines`）：两版盖法不同的场逐格记分（算法同「系统对 Jun」），累计进 F38 的并排项 `favmiss.judged`，满门槛前不出。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from nutmeg.decision import double_basis as db
from nutmeg.decision import fav_miss as fm
from nutmeg.decision import final_review as fr
from nutmeg.decision import jackpot_ticket as jt
from nutmeg.decision import system_final, two_paths
from nutmeg.decision.draft_d0 import _link_exclusive
from nutmeg.decision.files import read_json
from nutmeg.decision.zucai_official import VOID

CHEAP, MAX_COST = 0.05, 0.10
WARNINGS = {"fatigue_two_step": "热门负担重、对手有办法打", "hole_gate3": "洞在热门、对手有具体打法",
            "anchor_fail": "强队骨架缺人", "warn2": "否决项预警 ≥2"}


class WatchError(ValueError):
    pass


def path_of(zucai_dir: Path, issue) -> Path:
    return Path(zucai_dir) / f"{issue}-jackpot-watch.json"


def load(zucai_dir: Path, issue) -> dict | None:
    return read_json(path_of(zucai_dir, issue), None) or None


def favourites(fair: dict) -> dict[str, tuple[str, float]]:
    """{场: (热门面, 归一后的价)}；`fair` 是 {场: {home, draw, away}}。没有热门的场不列。"""
    got = {n: fm.favourite({f: db._mass(fair, n, f) for f in fr.FACES}) for n in jt.NOS}
    return {n: x for n, x in got.items() if x}


def chance(tickets: list[dict[str, str]], fair: dict) -> float:
    """几张不重复的票，中一张的机会。"""
    return sum(db.ticket_p(t, fair, sfc=True) for t in tickets)


def cost(tickets: list[dict] | None, base: list[dict], fair: dict, *, both: bool = False) -> float | None:
    """第一张（`both`：全部合计）的全对机会比 `base` 掉几成；凑不出票 → None。"""
    if tickets is None:
        return None
    a, b = (tickets, base) if both else (tickets[:1], base[:1])
    return max(0.0, 1 - chance(a, fair) / chance(b, fair))


# —— 换格清单 ————————————————————————————————————————————————————————

def swaps(fair: dict, pool: dict, base: list[dict[str, str]], **caps) -> list[dict]:
    """→ [{no, fav, price, held, must, must_not}]；`held`＝第一张现在押没押热门，后两项是 {first: 第一张掉几成, both: 合计掉几成}，
    做不到 → None。和现在一样的那个方向是 0。"""
    favs = favourites(fair)
    hot = {n: f for n, (f, _) in favs.items()}
    out = []
    for no, (face, price) in favs.items():
        def drop(kind: str, no: str = no) -> dict | None:
            got = jt.around(fair, pool, base, jt.forced(hot, **{kind: [no]}), **caps)
            return None if got is None else {"first": cost(got, base, fair), "both": cost(got, base, fair, both=True)}

        out.append({"no": no, "fav": face, "price": price, "held": face in base[0][no], "must": drop("must"), "must_not": drop("must_not")})
    return out


def swap_lines(rows: list[dict], tickets: int = 2) -> list[str]:
    def text(x: dict | None) -> str:
        if x is None:
            return "做不到"
        return (f"掉 {x['first']:.1%}" + (f"（两张合计掉 {x['both']:.1%}）" if tickets == 2 else "")
                + ("　← 便宜" if x["first"] <= CHEAP else ""))

    out = [f"【换格清单】第一张只指定一场、其余重排，它的全对机会掉多少；≤{CHEAP:.0%} 标「便宜」"
           + ("。第二张不受约束，所以合计掉得少" if tickets == 2 else "")]
    for r in rows:
        now, other = ("押着", f"必须不押 {text(r['must_not'])}") if r["held"] else ("没押", f"必须押 {text(r['must'])}")
        out.append(f"  场 {r['no']}：热门 {fr.FACE_CN[r['fav']]} {r['price']:.1%}，现在{now}｜{other}")
    return out


# —— 判断排序版 ————————————————————————————————————————————————————————

def judged(fair: dict, pool: dict, base: list[dict[str, str]], tiers: dict[str, dict], **caps) -> tuple[list[dict[str, str]], list[dict]]:
    """→ (票面, 逐条 [{no, tier, price, want, done, cost, why}])；`cost` 是加上这一条以后第一张的累计代价。"""
    favs = favourites(fair)
    hot = {n: f for n, (f, _) in favs.items()}
    asked = [n for n, x in favs.items() if fm.in_range(x[1]) and (tiers.get(n) or {}).get("tier") in fm.GROUPS]
    now, must, must_not, steps = list(base), [], [], []
    for no in sorted(asked, key=lambda n: (round(abs(favs[n][1] - 0.5), 9), int(n))):
        out = tiers[no]["tier"] == fm.MISS
        a, b = (must, [*must_not, no]) if out else ([*must, no], must_not)
        # 从按价版重新排，不接着上一步的票排：同一组约束只有一个结果
        got = jt.around(fair, pool, base, jt.forced(hot, a, b), **caps)
        lost = cost(got, base, fair)
        why = "凑不出过门槛的票" if lost is None else f"累计会掉 {lost:.1%}，超过 {MAX_COST:.0%}" if lost > MAX_COST + 1e-12 else None
        if why is None:
            now, must, must_not = got, a, b
        steps.append({"no": no, "tier": tiers[no]["tier"], "price": favs[no][1], "want": "不押" if out else "押",
                      "done": why is None, "cost": lost, "why": why})
    return now, steps


def step_lines(steps: list[dict]) -> list[str]:
    return [f"  场 {s['no']}（{s['price']:.1%}）{s['tier']} → 热门必须{s['want']}："
            + (f"加上，累计掉 {s['cost']:.1%}" if s["done"] else f"跳过，{s['why']}") for s in steps] or ["  没有写了方向又在范围内的场，和按价版一样"]


# —— 单选否决 ————————————————————————————————————————————————————————

def core_counts(zucai_dir: Path, issue) -> dict[str, dict]:
    """{场: {n 亮几条, full 四条都有信号, on: [亮的]}}；没有局面卡的场不列。"""
    out = {}
    for no in jt.NOS:
        s = (fr.situ_card(zucai_dir, str(issue), no) or {}).get("situations")
        if isinstance(s, dict):
            on = [k for k in WARNINGS if s.get(k) is True]
            out[no] = {"n": len(on), "full": all(isinstance(s.get(k), bool) for k in WARNINGS), "on": on}
    return out


def veto(tickets: list[dict[str, str]], fair: dict, core: dict[str, dict]) -> dict | None:
    """→ {no, fav, price, n, full, on}；没有热门单 → None。"""
    favs = favourites(fair)
    singles = sorted({n for t in tickets for n, f in t.items() if n in favs and f == favs[n][0]}, key=int)
    if not singles:
        return None
    blank = {"n": 0, "full": False, "on": []}
    no = min(singles, key=lambda n: (-(core.get(n) or blank)["n"], favs[n][1], int(n)))
    return {"no": no, "fav": favs[no][0], "price": favs[no][1], **(core.get(no) or blank)}


def veto_line(v: dict | None) -> str:
    if v is None:
        return "【单选否决】没有热门单"
    why = "；".join(WARNINGS[k] for k in v["on"]) or "没有一条亮警示，取热门价最低的"
    return (f"【单选否决】场 {v['no']} 单{fr.FACE_CN[v['fav']]}（{v['price']:.1%}）：押它的理由最弱——{why}"
            + ("" if v["full"] else "（警示信号不全）") + "。只提醒，不改票")


# —— 存一份 ——————————————————————————————————————————————————————————

def build(issue, packet: dict, frozen: dict | None, prizes: dict, core: dict, sale_deadline, *, now: datetime, by: str, **caps) -> dict:
    """要存的内容。停售了、没有 system-final、估不出奖金 → `WatchError`。"""
    if not system_final.required(issue):
        raise WatchError(f"{system_final.FROM} 起才存")
    w = system_final.window(sale_deadline)
    if w is None:
        raise WatchError("停售时刻读不出")
    if now >= w[2]:
        raise WatchError(f"已停售（{w[2]:%m-%d %H:%M}），不补存")
    if not isinstance(frozen, dict) or not isinstance(frozen.get("fair"), dict):
        raise WatchError("还没有停售前冻住的价（先存 system-final）")
    fair = {n: {db._FAIR_KEY[f]: float(v[f]) for f in fr.FACES} for n, v in frozen["fair"].items()}
    try:
        pool = jt.pool_estimate(prizes, str(issue))
    except jt.JackpotError as exc:
        raise WatchError(str(exc)) from exc
    base = jt.jackpot(fair, pool, **caps) or []
    tiers = fm.tiers(packet)
    late = fm.written_late(packet, sale_deadline)
    move = {k: caps[k] for k in ("total_yuan", "slip_yuan") if k in caps}
    mine, steps = judged(fair, pool, base, {} if late else tiers, **move) if base else ([], [])

    def full(ts: list[dict]) -> list[dict]:
        return [{**two_paths.ticket(t, fair, sfc=True), "prize_min": jt.lowest_prize(t, fair, pool)} for t in ts]

    flags = ([f"没用三档：{late}"] if late else []) + ([] if base else [f"找不到每个组合估计都 ≥¥{jt.FLOOR_YUAN:,} 的票"])
    return {"issue": str(issue), "at": now.isoformat(timespec="seconds"), "by": by, "price_at": frozen.get("price_at"),
            "total_yuan": caps.get("total_yuan", jt.SFC_TOTAL_YUAN),
            "fair": frozen["fair"], "pool": pool, "coef": jt.coefficients()["version"], "tiers": tiers,
            "tiers_at": (packet.get("final") or {}).get(fm.AT), "price": full(base), "judged": full(mine), "steps": steps,
            "cost": cost(mine, base, fair) if base else None, "cost_both": cost(mine, base, fair, both=True) if base else None,
            "swaps": swaps(fair, pool, base, **move) if base else [],
            "core": core, "veto": veto(base, fair, core), "flags": flags}


def save(data_dir: Path, issue, *, now: datetime, by: str, **caps) -> dict:
    """存一份；已经在 → `WatchError`，一个字不动。"""
    from nutmeg.decision import recommended
    from nutmeg.decision.packet_doc import load_packet
    from nutmeg.gym.prizes import load_prizes

    zdir = Path(data_dir) / "zucai"
    path = path_of(zdir, issue)
    if path.exists():
        raise WatchError(f"{path.name} 已经存过，只写一次、不覆盖")
    if not (zdir / f"{issue}-packet.json").exists():
        raise WatchError("还没有旁车")
    if recommended.pool_spent(data_dir, now.date().isoformat()):         # 和推荐位同一个合计帽
        caps = {"total_yuan": recommended.SPENT_SFC_YUAN, **caps}
    doc = build(issue, load_packet(Path(data_dir), str(issue)), system_final.load(zdir, issue), load_prizes(zdir), core_counts(zdir, issue),
                (read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline"), now=now, by=by, **caps)
    if not _link_exclusive(path, json.dumps(doc, ensure_ascii=False, indent=1)):
        raise WatchError(f"{path.name} 刚被别的会话存了，不覆盖")
    return doc


def auto(data_dir: Path, issue, *, now: datetime, **caps) -> str | None:
    """巡检用：有了 system-final、还没停售、没人存过就存 → 提示行；否则 None；存不了 → 原因（下一次再试）。"""
    zdir = Path(data_dir) / "zucai"
    if not system_final.required(issue) or path_of(zdir, issue).exists() or system_final.load(zdir, issue) is None:
        return None
    w = system_final.window((read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline"))
    if w is None or now >= w[2]:
        return None
    try:
        doc = save(data_dir, issue, now=now, by="auto", **caps)
    except WatchError as exc:
        return f"{issue} 大奖形对照还没存成：{exc}"
    return f"{issue} {summary(doc)} → {path_of(zdir, issue).name}"


def summary(doc: dict) -> str:
    done = sum(s["done"] for s in doc["steps"])
    lost = "" if doc["cost"] is None else f"，第一张全对机会比按价版掉 {doc['cost']:.1%}、合计掉 {doc['cost_both']:.1%}"
    return "；".join([f"大奖形对照：按价版 {len(doc['price'])} 张，判断排序版加上 {done} 条、跳过 {len(doc['steps']) - done} 条{lost}",
                     *(f"⚠ {f}" for f in doc["flags"])])


# —— 次日 ——————————————————————————————————————————————————————————

def cells(doc: dict, results: list[str]) -> list[dict]:
    """判断排序版对按价版，盖法不同的场 → [{no, x, e, var}]（一方几张取平均，作废场不计）。"""
    a, b = ([t["faces"] for t in doc[k]] for k in ("judged", "price"))
    return system_final.matches(a, b, doc["fair"], results)[0]


def retro_lines(issue, doc: dict | None, results: list[str]) -> list[str]:
    """大奖形两版一段，只出这一期。"""
    if not system_final.required(issue) or len(results) != 14:
        return []
    out = [f"**大奖形：判断排序版对按价版**（{system_final.FROM} 起；纸面，只记分，推荐位是按价版）", ""]
    if not isinstance(doc, dict):
        return [*out, "缺：停售前没存下大奖形对照，不比。", ""]
    out += [f"{doc['at'][:16].replace('T', ' ')} 存的{summary(doc)}。", *(f"-{x[1:]}" for x in step_lines(doc["steps"])), ""]
    if not doc["price"]:
        return out

    def hits(t: dict) -> str:
        dead = [n for n, f in t["faces"].items() if results[int(n) - 1] != VOID and results[int(n) - 1] not in f]
        return f"{14 - len(dead)}/14" + (f"，死 {'、'.join(dead)}" if dead else "")

    for name, key in (("按价版", "price"), ("判断排序版", "judged")):
        out += [f"- {name}第 {i} 张（¥{t['price']:,}，全对 1/{1 / t['p']:,.0f}）：{hits(t)}" for i, t in enumerate(doc[key], 1)]
    ms = cells(doc, results)
    if ms:
        def text(key: str, no: str) -> str:
            return " / ".join(t["faces"][no] for t in doc[key])

        out += ["", "| 场 | 判断排序版 | 按价版 | 开 | 多盖中 | 市场预期 | 差 |", "|---|---|---|---|---|---|---|"]
        out += [f"| {m['no']} | {text('judged', m['no'])} | {text('price', m['no'])} | {fr.FACE_CN.get(results[int(m['no']) - 1], '缺')} "
                f"| {m['x']:+.2g} | {m['e']:+.2f} | {m['x'] - m['e']:+.2f} |" for m in ms]
        out += ["", "几张票取平均；差＝多盖中 − 市场预期，正数＝判断排序版好。一期的数不说明谁更准。"]
    else:
        out.append("- 两版没有盖法不同的场。")
    return [*out, "", _veto_result(doc.get("veto"), results), ""]


def _veto_result(v: dict | None, results: list[str]) -> str:
    if v is None:
        return "单选否决：没有热门单。"
    opened = results[int(v["no"]) - 1]
    end = "作废" if opened == VOID else "没倒" if opened == v["fav"] else f"倒了，开{fr.FACE_CN[opened]}"
    return f"单选否决：点的是场 {v['no']} 单{fr.FACE_CN[v['fav']]}（{v['price']:.1%}，警示 {v['n']} 条）→ {end}。"
