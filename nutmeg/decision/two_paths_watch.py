# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F33「分析链·主形和按价对照形写得不同的场，哪条路盖中得多」（Jun 2026-12-30「登记，先出登记稿给我看门槛」
「940 场，约 82 期，到期 2027-12-31」「遮住累计，逐期表照常给」「照常计」）。

登记原文只有一份：`experiments/registry/F33.json`（页面的「登记原文」也从那里读）。`issue_tallies.mechanical` 记
`paths.*`，累计满门槛前只显示进度；逐期表由 `judgment final-retro` 出（`retro_lines`），只写那一期；
`rsi grade --exp F33` → `rsi_grading.grade_f33_prospective` → 本模块 `reading`。

计数口径（登记后、读数前不改），只读旁车 `two_paths`（停售前命令写的），不重算票面，价用它冻住的 `fair`：
- **整期不计**（只记原因）：旁车、终审或 `two_paths` 不是停售前落盘；缺 `two_paths`；主形改过没重算；张数或帽和主形不一致。
- **主读数 `paths.net`**：一场一场算。X＝主形几张票盖中这场赛果 − 按价形几张票盖中这场赛果（胜负彩、任九都算）。
  两条路盖的面完全一样的场不算。市场预期 E＝Σ p·X，方差＝Σ p·X² − E²（同一场在几张票上的格互相牵连，合在一场里算才对）。
  盖得多的一边预期也高，减掉预期以后才看哪条路选面选得好：读数＝(ΣX − ΣE) ÷ 场数 × 100，正数＝主形比价格给的多盖中。
- **并排，不单独判**：交叉格两边各活几格（同一场同一对面在几张票上只算一格）、翻了 Jun 裁决的格、胜负彩对几场、
  任九至少中一张、死格按 判断单 / 帽逼单 / 按价单 分。都带市场预期。
- 作废场不计；任九选到作废场的期，「至少中一张」不计。
"""
from __future__ import annotations

import json
from html import escape as e
from pathlib import Path

from nutmeg.decision import double_basis as db
from nutmeg.decision import final_review as fr
from nutmeg.decision import two_paths as tp
from nutmeg.decision.collapse_team import _sum
from nutmeg.decision.zucai_official import VOID

EXP_ID = "F33"
FROM = tp.FROM
"""计数起点：不早于登记日之后出包的第一期；登记晚了连同原件往后挪。冬歇的场照常计（Jun 2026-12-30）。"""
READ_AT = 940
"""第一次读数门槛（写法不同的场；Jun 2026-12-30「940 场，约 82 期，到期 2027-12-31」）。"""
REGISTRY = Path(__file__).resolve().parents[2] / "experiments" / "registry" / "F33.json"

PREFIX = "paths."
MAIN = "paths.net"
PATHS = ("main", "price")
PATH_CN = {"main": "主形", "price": "按价形"}
COUNTERS = (MAIN, "paths.cell_main", "paths.cell_price", "paths.flip_jun_ruled", "paths.flip_jun_price",
            "paths.main_sfc", "paths.price_sfc", "paths.main_rj_any", "paths.price_rj_any",
            "paths.dead_judged", "paths.dead_forced", "paths.dead_price", "paths.gap")
JUDGED, FORCED, PRICED = "判断单", "帽逼单", "按价单"
_NOTE = "前瞻实验 F33："
COUNTER_NOTES = {
    MAIN: _NOTE + "两条路写法不同的场：主形比按价形净多盖中的格（可为负）/ 场（带市场预期；主读数）",
    **{f"paths.cell_{k}": f"{_NOTE}交叉格里{zh}那一面：活 / 格（同一场同一对面只算一格，带市场预期）" for k, zh in PATH_CN.items()},
    "paths.flip_jun_ruled": _NOTE + "按价形翻了 Jun 亲裁的格，裁中的面：活 / 格（带市场预期）",
    "paths.flip_jun_price": _NOTE + "同一批格，按价形的面：活 / 格（带市场预期）",
    **{f"paths.{k}_sfc": f"{_NOTE}{zh}胜负彩：盖中 / 场（带市场预期）" for k, zh in PATH_CN.items()},
    **{f"paths.{k}_rj_any": f"{_NOTE}{zh}任九至少中一张：中的期 / 期（带市场预期）" for k, zh in PATH_CN.items()},
    "paths.dead_judged": _NOTE + "判断单：死 / 格（带市场预期）",
    "paths.dead_forced": _NOTE + "帽逼单：死 / 格（带市场预期）",
    "paths.dead_price": _NOTE + "按价单：死 / 格（带市场预期）",
    "paths.gap": _NOTE + "整期不计：不计的期 / 期",
}


def skip(packet: dict, doc, sale_deadline) -> str | None:
    """整期不计的原因；能计 → None。`legs-base` 停售后还会刷新，所以不拿它的时刻核「按新价重算」。"""
    from nutmeg.decision.bj_time import parse_bj
    from nutmeg.decision.dissent import late

    if why := late(packet, sale_deadline):
        return why
    if bad := tp.check_lines(packet, doc, FROM):
        return "；".join(bad)
    if not isinstance(doc, dict):
        return "旁车没有 two_paths（终审也没写票面），整期不计"
    if not isinstance(doc.get("fair"), dict) or not isinstance(doc.get("cells"), list):
        return "two_paths 缺 fair 或 cells，整期不计"
    at = parse_bj(doc.get("at"))
    if at is None or at >= parse_bj(sale_deadline):
        return f"two_paths 不是停售前写的（at={doc.get('at')}），整期不计"
    return None


def tickets(doc: dict, path: str) -> dict[str, dict[str, str]]:
    """{sfc / rj1 / rj2: {场: 面}}。"""
    got = doc[path]
    out = {db.SFC: got["sfc"]["faces"]} if got.get("sfc") else {}
    return out | {f"rj{i}": t["faces"] for i, t in enumerate((got.get("renjiu") or {}).get("tickets") or [], 1)}


def matches(doc: dict, results: list[str]) -> list[dict]:
    """两条路盖的面不完全一样的场 → [{no, x, e, var}]。作废场不进。"""
    count = {n: dict.fromkeys(fr.FACES, 0) for n in doc["fair"]}
    for path, sign in (("main", 1), ("price", -1)):
        for faces in tickets(doc, path).values():
            for no, face in faces.items():
                for f in face:
                    count[no][f] += sign
    out = []
    for no in sorted(count, key=int):
        x, opened = count[no], results[int(no) - 1]
        if opened == VOID or not any(x.values()):
            continue
        whole = sum(doc["fair"][no].values())
        p = {f: doc["fair"][no][f] / whole for f in fr.FACES}
        e = sum(p[f] * x[f] for f in fr.FACES)
        out.append({"no": no, "x": x[opened], "e": e, "var": sum(p[f] * x[f] ** 2 for f in fr.FACES) - e * e})
    return out


def _cell(no: str, face: str, doc: dict, results: list[str]) -> dict:
    p = min(1.0, sum(doc["fair"][no][f] for f in face))
    return {"no": no, "face": face, "p": p, "hit": results[int(no) - 1] in face if face else False}


def cross(doc: dict, results: list[str]) -> list[dict]:
    """交叉格，同一场同一对面只留一格 → [{no, main, price, ruling}]；`main` / `price` 是格。"""
    seen, out = set(), []
    for c in doc["cells"]:
        key = (c["no"], c["main"], c["price"])
        if key in seen or results[int(c["no"]) - 1] == VOID:
            continue
        seen.add(key)
        out.append({"no": c["no"], **{k: _cell(c["no"], c[k], doc, results) for k in PATHS}})
    return out


def flips(doc: dict, results: list[str]) -> list[dict]:
    """按价形翻了 Jun 亲裁的格：裁中的面对按价的面，同一场同一对只留一格 → [{ruled, price}]。"""
    seen, out = set(), []
    for c in doc["cells"]:
        r = c.get("ruling") or {}
        key = (c["no"], r.get("face"), c["price"])
        if not c.get("flipped") or r.get("by") != "jun" or key in seen or results[int(c["no"]) - 1] == VOID:
            continue
        seen.add(key)
        out.append({"ruled": _cell(c["no"], r["face"], doc, results), "price": _cell(c["no"], c["price"], doc, results)})
    return out


def kind(packet: dict, path: str, tid: str, no: str, face: str) -> str:
    """死格归哪一类：单分 判断单 / 帽逼单 / 按价单；双写「双的排面」；不选写「不选」。"""
    if len(face) != 1:
        return "双的排面" if face else "不选"
    if path == "price":
        return PRICED
    final = packet["final"]
    row = next((r for r in packet.get("rows") or [] if db._no(r.get("no")) == no), {})
    drow = next((r for r in db.rows(final) if r["no"] == no and str(r.get("ticket")) == tid), None)
    return tp._kind(packet, final, tid, no, face, drow, row)


def singles(packet: dict, doc: dict, results: list[str]) -> dict[str, list[dict]]:
    """{判断单 / 帽逼单 / 按价单: [格]}；同一类里同一场同一面只算一格。"""
    out: dict[str, dict] = {JUDGED: {}, FORCED: {}, PRICED: {}}
    for path in PATHS:
        for tid, faces in tickets(doc, path).items():
            for no, face in faces.items():
                if len(face) == 1 and results[int(no) - 1] != VOID:
                    name = kind(packet, path, tid, no, face)
                    out[FORCED if name.startswith(FORCED) else name][no, face] = _cell(no, face, doc, results)
    return {k: list(v.values()) for k, v in out.items()}


def tallies(issue, packet: dict, doc, results: list[str], *, source: str, sale_deadline=None) -> list[dict]:
    """期计数账各项（`issue_tallies.record` 的参数字典）。`FROM` 以前、开奖串不是 14 场、没有终审 → []。"""
    if not (str(issue).isdigit() and int(issue) >= FROM and len(results) == 14 and isinstance(packet.get("final"), dict)):
        return []
    if why := skip(packet, doc, sale_deadline):
        return [{"counter": c, "hits": 1 if c == "paths.gap" else None, "total": 1 if c == "paths.gap" else None,
                 "note": why, "source": source} for c in COUNTERS]
    out = []

    def rec(counter: str, hits: int, total: int, expected: float, variance: float, note: str) -> None:
        out.append({"counter": counter, "hits": hits, "total": total, "expected": expected, "variance": variance,
                    "note": note, "source": source})

    def cells(counter: str, got: list[dict], *, dead: bool = False) -> None:
        rec(counter, sum(c["hit"] != dead for c in got), len(got), sum(1 - c["p"] if dead else c["p"] for c in got),
            sum(c["p"] * (1 - c["p"]) for c in got),
            "、".join(f"{c['no']}·{c['face'] or '不选'}{'活' if c['hit'] else '死'}" for c in got) or "没有")

    ms = matches(doc, results)
    rec(MAIN, sum(m["x"] for m in ms), len(ms), sum(m["e"] for m in ms), sum(m["var"] for m in ms),
        "主形比按价形净多盖中的格（可为负）/ 写法不同的场：" + ("、".join(f"{m['no']}（{m['x']:+d}）" for m in ms) or "没有"))
    pairs, turned = cross(doc, results), flips(doc, results)
    for k in PATHS:
        cells(f"paths.cell_{k}", [c[k] for c in pairs])
    cells("paths.flip_jun_ruled", [c["ruled"] for c in turned])
    cells("paths.flip_jun_price", [c["price"] for c in turned])
    for k in PATHS:
        mine = tickets(doc, k)
        if db.SFC in mine:
            cells(f"paths.{k}_sfc", [_cell(n, f, doc, results) for n, f in mine[db.SFC].items() if results[int(n) - 1] != VOID])
        rj = [f for tid, f in mine.items() if tid != db.SFC]
        p = (doc[k].get("renjiu") or {}).get("any")
        if rj and p is not None and not any(results[int(n) - 1] == VOID for f in rj for n in f):
            won = any(all(results[int(n) - 1] in f for n, f in t.items()) for t in rj)
            rec(f"paths.{k}_rj_any", int(won), 1, p, p * (1 - p), "中" if won else "没中")
    by = singles(packet, doc, results)
    for counter, name in (("paths.dead_judged", JUDGED), ("paths.dead_forced", FORCED), ("paths.dead_price", PRICED)):
        cells(counter, by[name], dead=True)
    out.append({"counter": "paths.gap", "hits": 0, "total": 1, "note": "能计", "source": source})
    return out


# —— 逐期表（复盘 §5，`judgment final-retro` 出） ————————————————————————————————

def _order(issue_doc: dict | None) -> tuple[list[str], bool]:
    """按开球时间排的场号；开球时间不全就按场号，第二个值写 False。"""
    ks = {str(m.get("match_no")): str(m.get("kickoff_bj") or "") for m in (issue_doc or {}).get("matches") or []}
    nos = [str(i) for i in range(1, 15)]
    ok = all(ks.get(n) for n in nos)
    return (sorted(nos, key=lambda n: (ks[n], int(n))) if ok else nos), ok


def survival(packet: dict, doc: dict, results: list[str], issue_doc: dict | None) -> list[dict]:
    """每张票按开球先后活到第几场 → [{path, ticket, alive（第一次死之前盖中几场）, n, hits, dead: [(场, 面, 开, 类)]}]。
    作废场不算场数。"""
    order, _ = _order(issue_doc)
    out = []
    for path in PATHS:
        for tid, faces in tickets(doc, path).items():
            seq = [n for n in order if n in faces and results[int(n) - 1] != VOID]
            dead = [n for n in seq if results[int(n) - 1] not in faces[n]]
            out.append({"path": path, "ticket": tid, "n": len(seq), "hits": len(seq) - len(dead),
                        "alive": seq.index(dead[0]) if dead else len(seq),
                        "dead": [(n, faces[n], results[int(n) - 1], kind(packet, path, tid, n, faces[n])) for n in dead]})
    return out


def retro_lines(issue, packet: dict, doc, results: list[str], *, issue_doc: dict | None = None) -> list[str]:
    """一期的「两条路并排」。只出这一期的数，不出累计。"""
    if not (str(issue).isdigit() and int(issue) >= FROM and len(results) == 14 and isinstance(packet.get("final"), dict)):
        return []
    head = [f"**两条路并排**（{FROM} 起；只记这一期，累计满门槛前不出）", ""]
    if why := skip(packet, doc, (issue_doc or {}).get("sale_deadline")):
        return [*head, f"本期不计：{why}", ""]
    rows = survival(packet, doc, results, issue_doc)
    by = {(r["path"], r["ticket"]): r for r in rows}
    out = [*head, "| 票 | 路 | 盖中 | 活到 | 死在哪几格（按开球先后） |", "|---|---|---|---|---|"]
    for tid in dict.fromkeys(r["ticket"] for r in rows):
        for path in PATHS:
            if r := by.get((path, tid)):
                dead = "；".join(f"场 {n} 写 {f} 开 {o}（{k}）" for n, f, o, k in r["dead"]) or "全中"
                alive = "走完" if not r["dead"] else f"第 {r['alive'] + 1} 场死"
                out.append(f"| {db.ticket_label(tid)} | {PATH_CN[path]} | {r['hits']}/{r['n']} | {alive} | {dead} |")
    if not _order(issue_doc)[1]:
        out += ["", "开球时间不全，先后按场号排。"]
    pairs = cross(doc, results)
    both = sum(c["main"]["hit"] and c["price"]["hit"] for c in pairs)
    only = {k: sum(c[k]["hit"] and not c[o]["hit"] for c in pairs) for k, o in (PATHS, PATHS[::-1])}
    ms = matches(doc, results)
    x, e = sum(m["x"] for m in ms), sum(m["e"] for m in ms)
    return [*out, "",
            f"交叉格 {len(pairs)} 格：只有主形活 {only['main']}，只有按价形活 {only['price']}，两边都活 {both}，"
            f"两边都死 {len(pairs) - both - only['main'] - only['price']}。",
            f"写法不同的 {len(ms)} 场：主形比按价形净多盖中 {x:+d} 格，按价预期 {e:+.2f} 格，差 {x - e:+.2f}。"
            "盖得多的一边预期也高，只看减掉预期以后的差；一期的数不说明哪条路好。", ""]


# —— 主读数 ——————————————————————————————————————————————————————————

def reading(rows: list[dict], *, n_min: int = READ_AT, issue_from: int = FROM, keep=None) -> dict:
    """登记的主读数，只读计数账 `paths.net`：按期号累计到首次满 `n_min` 场的那一期为止，只判一次。
    `metric_pp`＝每 100 场主形比价格预期多盖中几格（正＝主形好，负＝按价形好），95% 区间。`verdict` 没满写 None。"""
    usable = sorted((r for r in rows if r.get("counter") == MAIN and r.get("total") is not None
                     and str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from
                     and (keep is None or keep(str(r["issue"])))), key=lambda r: int(r["issue"]))
    used, n = [], 0
    for r in usable:
        if n >= n_min:
            break
        used.append(r)
        n += int(r["total"])
    got, crossed = _sum(used), n >= n_min
    verdict = None if not crossed else ("主形" if got["ci_low_pp"] >= 0 else "按价形" if got["ci_high_pp"] < 0 else "看不出")
    return {"exp": EXP_ID, "issues": [r["issue"] for r in used], **got, "crossed": crossed, "verdict": verdict}


def progress(rows: list[dict], issue=None) -> dict:
    """满门槛前只许看这个：{n, gate, left, issues, last, gap}，不碰盖中数。给了 `issue` 只数到那一期。"""
    keep = [r for r in rows if r.get("total") is not None and str(r.get("issue", "")).isdigit()
            and int(r["issue"]) >= FROM and (issue is None or int(r["issue"]) <= int(issue))]
    main = [r for r in keep if r.get("counter") == MAIN]
    n = sum(int(r["total"]) for r in main)
    return {"n": n, "gate": READ_AT, "left": max(0, READ_AT - n), "issues": len(main),
            "last": max((str(r["issue"]) for r in main), default=None, key=int),
            "gap": sum(int(r["hits"]) for r in keep if r.get("counter") == "paths.gap")}


def shows(issue) -> bool:
    """页尾「前瞻实验」一节：`FROM` 起加这一栏。"""
    return str(issue).isdigit() and int(issue) >= FROM


def page_column(issue, rows: list[dict] | None) -> str:
    """分析包页尾这一条的一栏，只写场数，不写盖中数。`FROM` 以前的期 → ""。"""
    if not shows(issue):
        return ""
    if rows is None:
        body = '<p class="sub">计数账读不到，进度这一期写缺。</p>'
    else:
        g = progress(rows, issue)
        state = "已满门槛，等复盘读数" if g["left"] == 0 else f"还差 {g['left']} 场"
        since = f"已记 {g['issues']} 期，记到第 {g['last']} 期" if g["last"] else "还没有开奖记数的期"
        body = (f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} 场｜{state}</p>'
                f'<p class="sub">{since}；整期不计 {g["gap"]} 期（不补）。只数两条路写法不同的场；'
                "逐期表在每期复盘里，满门槛前不出累计，不拿它当选哪条路的理由。</p>")
    try:
        doc = json.loads(REGISTRY.read_text(encoding="utf-8"))
        text = "".join(f"<dt>{k}</dt><dd>{e(str(doc[f]))}</dd>" for k, f in
                       (("假设", "claim"), ("来历与门槛", "mechanism"), ("怎么计、怎么判", "stop_rule")))
    except (OSError, ValueError, KeyError):
        text = "<dt>登记原文</dt><dd>原件读不到</dd>"
    return (f'<div class="lab-col"><h3>两条路写得不同的场，主形盖中得比按价形多吗</h3>{body}'
            f'<details class="sec"><summary>登记原文</summary><dl>{text}</dl></details></div>')
