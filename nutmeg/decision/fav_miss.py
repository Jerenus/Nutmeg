# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F38「热门不胜三档：终审分不分得出哪几场热门更可能不胜」（Jun 2026-12-31「登记，只记分」「396 格」）。

登记原文只有一份：`experiments/registry/F38.json`（页面的「登记原文」也从那里读）。`issue_tallies.mechanical` 记 `favmiss.*`，
累计满门槛前只显示场数；逐期表由 `judgment final-retro` 出（`retro_lines`），只写那一期；
`rsi grade --exp F38` → `rsi_grading.grade_f38_prospective` → 本模块 `reading`。

计数口径（登记后、读数前不改），**方向写死：写「更可能不胜」的那组，热门没赢得更多**：
- **哪些场**（`favourite`）：`<期>-system-final.json` 停售前冻住的 `fair` 三面归一后，最大一面是主胜或客胜、且在
  40%（含）到 60%（不含）之间。平局最大、主客并列最大的没有热门，不计；作废场不计。
- **判断**（`tier`）：终审 `final.t1` 同一行的 `fav_miss`（三个值）与 `fav_miss_basis`（一句具体依据）。没写、写坏、写了方向却没有依据的
  记缺，不从文字去猜。停售前存的大奖形对照（`jackpot_watch.py`）里三档和旁车不一样的，算存过之后改了，也记缺。
- **整期不计、只记原因**：包或终审不是停售前落盘；没有 `system-final`；`final.fav_miss_at` 没写、读不出或不早于停售。
- **主读数**：每组（热门没赢的场数 − 按价该有的）÷ 场数，「更可能不胜」组减「比价更可能赢」组，× 100，95% 区间按两组方差相加。
- **门槛**：两档合计 ≥ `READ_AT` 场、且两档各至少占合计三分之一（`_full`），第一次满足的那一期复盘后只判一次。
  没满时 `gate_count` 最多报到 `READ_AT − 1`，所以合计先满、一档还不够时照样遮着。
- **并排，不判**：两组各自；价换 `BETA` 去水（`.beta`）；按价版大奖形至少一张押了热门 / 一张都没押（`.on` / `.off`）；核心警示亮
  0 / 1 / ≥2 条（`.c0` / `.c1` / `.c2`，信号不全的不归组）；判断排序版对按价版逐格差（`favmiss.judged`，hits 是净多盖中，可为负）。
"""
from __future__ import annotations

import json
from html import escape as e
from pathlib import Path

from nutmeg.decision import final_review as fr
from nutmeg.decision.collapse_team import Z975, _sum, probs
from nutmeg.decision.win_path import _t1
from nutmeg.decision.zucai_official import VOID

EXP_ID = "F38"
FROM = 27001
"""计数起点：登记后停售的第一期；登记晚了连同原件往后挪。以前的期不回填。"""
READ_AT = 396
"""第一次读数门槛（两档合计；Jun 2026-12-31「396 格」）。"""
LOW, HIGH = 0.40, 0.60
BETA = 1.0909
"""并排用的去水指数，同 `d0_hits_watch.BETA`。"""
REGISTRY = Path(__file__).resolve().parents[2] / "experiments" / "registry" / "F38.json"
TITLE = "热门不胜三档：终审分不分得出哪几场热门更可能不胜"

FIELD, BASIS, AT = "fav_miss", "fav_miss_basis", "fav_miss_at"
MISS, SAME, WIN = "更可能不胜", "和价一样", "比价更可能赢"
GROUPS = {MISS: "miss", WIN: "win"}
TIERS = (MISS, SAME, WIN)

PREFIX = "favmiss."
MAIN = "favmiss.dir"
SAME_N, GAP, JUDGED = "favmiss.same", "favmiss.gap", "favmiss.judged"
SPLITS = {"beta": f"换 {BETA} 去水", "on": "按价版大奖形至少一张押了热门", "off": "按价版大奖形一张都没押热门",
          "c0": "核心警示 0 条", "c1": "核心警示 1 条", "c2": "核心警示 ≥2 条"}
COUNTERS = (MAIN, *(f"{PREFIX}{g}" for g in GROUPS.values()),
            *(f"{PREFIX}{g}.{s}" for g in GROUPS.values() for s in SPLITS), SAME_N, GAP, JUDGED)
_NOTE = "前瞻实验 F38："
COUNTER_NOTES = {
    MAIN: _NOTE + "写了方向的两档合计：热门没赢 / 场（带市场预期；只用来数门槛，主读数是两组相减）",
    **{f"{PREFIX}{g}": f"{_NOTE}写「{t}」的场：热门没赢 / 场（带市场预期）" for t, g in GROUPS.items()},
    **{f"{PREFIX}{g}.{s}": f"{_NOTE}写「{t}」、{zh}：热门没赢 / 场（带市场预期；只并排）"
       for t, g in GROUPS.items() for s, zh in SPLITS.items()},
    SAME_N: _NOTE + "写「和价一样」的场 / 该写的场（只报场数）",
    GAP: _NOTE + "没写、写坏、有方向没依据、存过之后又改的：缺 / 该写的场；整期不计时只有文字",
    JUDGED: _NOTE + "判断排序版对按价版大奖形：净多盖中的格（可为负、可有小数）/ 盖法不同的场（带市场预期；只并排）",
}


def shows(issue) -> bool:
    return str(issue).isdigit() and int(issue) >= FROM


# —— 价与三档 ————————————————————————————————————————————————————————

def favourite(p: dict[str, float] | None) -> tuple[str, float] | None:
    """{3/1/0: 价} → (热门面, 三面归一后的价)；没价、平局最大、主客并列最大 → None。"""
    whole = sum((p or {}).get(f) or 0 for f in fr.FACES)
    if not whole:
        return None
    q = {f: (p.get(f) or 0) / whole for f in fr.FACES}
    top = [f for f in fr.FACES if q[f] >= max(q.values()) - 1e-12]
    return (top[0], q[top[0]]) if len(top) == 1 and top[0] != "1" else None


def in_range(price: float) -> bool:
    return LOW - 1e-9 <= price < HIGH - 1e-9


def tier(row: dict | None) -> tuple[str | None, str]:
    """终审一行 → (三档之一, 依据)；没写、写坏、写了方向却没有依据 → (None, 原因)。"""
    row = row or {}
    got = row.get(FIELD)
    basis = row.get(BASIS)
    basis = basis.strip() if isinstance(basis, str) else ""
    if got not in TIERS:
        return None, f"{FIELD}「{got or '缺'}」"
    if got != SAME and not basis:
        return None, f"写了「{got}」却没有依据"
    return got, basis


def tiers(packet: dict) -> dict[str, dict]:
    """旁车里写好的三档 → {场: {tier, basis}}；缺的不列。"""
    return {str(no): {"tier": t[0], "basis": t[1]} for no, r in sorted(_t1(packet).items()) if (t := tier(r))[0]}


def written_late(packet: dict, sale_deadline) -> str | None:
    """`fav_miss_at` 没写、读不出或不早于停售 → 原因；没问题 → None。"""
    from nutmeg.decision.bj_time import parse_bj
    from nutmeg.decision.dissent import _stamp

    raw = (packet.get("final") or {}).get(AT)
    at, closes = _stamp(raw), parse_bj(sale_deadline)
    if at is None:
        return f"三档写完的时刻读不出（final.{AT}={raw}），整期不计"
    if closes is None:
        return "停售时刻读不出，整期不计"
    return f"三档在停售后才写完（final.{AT}={raw}），整期不计" if at >= closes else None


# —— packet-check（只报不拦） ————————————————————————————————————————————

def check_lines(packet: dict, legs: dict | None, issue) -> list[str]:
    """`FROM` 起：按现在的价热门在范围内的场，三档缺、写坏、没依据的报一行；时刻没写另报一行。"""
    if not shows(issue) or not isinstance(packet.get("final"), dict):
        return []
    from nutmeg.decision.dissent import _stamp

    t1 = _t1(packet)
    rows = {int(r["no"]): r for r in packet.get("rows") or [] if isinstance(r, dict) and str(r.get("no", "")).isdigit()}
    bad = []
    for no in range(1, 15):
        fav = favourite(probs(rows.get(no), (legs or {}).get(str(no))))
        if fav and in_range(fav[1]) and (got := tier(t1.get(no)))[0] is None:
            bad.append(f"{no}（{got[1]}）")
    out = [f"final.t1 热门不胜三档缺：场 {'、'.join(bad)}（{FIELD}: {' / '.join(TIERS)}，写了方向要带 {BASIS}；{EXP_ID} 计数用）"] if bad else []
    if _stamp(packet["final"].get(AT)) is None:
        out.append(f"final.{AT} 没写三档写完的时刻（要带日期和时刻），{EXP_ID} 整期不计")
    return out


# —— 逐场 ——————————————————————————————————————————————————————————

def skip(packet: dict, frozen, sale_deadline) -> str | None:
    """整期不计的原因；能计 → None。"""
    from nutmeg.decision.dissent import late

    if why := late(packet, sale_deadline):
        return why
    if not isinstance(frozen, dict) or not isinstance(frozen.get("fair"), dict):
        return "没有停售前冻住的价（system-final），整期不计"
    return written_late(packet, sale_deadline)


def matches(packet: dict, frozen: dict, watch: dict | None, results: list[str]) -> tuple[list[dict], list[str]]:
    """→ (范围内写好三档的场, 缺的说明)。场＝{no, fav, p, beta, tier, basis, miss, held, core}；`p` / `beta` 是热门赢的概率，
    `held`＝按价版大奖形有没有哪一张押了热门，`core`＝核心警示亮几条；没存、信号不全 → None。"""
    from nutmeg.data.prices import devig_power

    t1, kept = _t1(packet), (watch or {}).get("tiers")
    tickets = (watch or {}).get("price") or []
    out, gap = [], []
    for no in range(1, 15):
        fair = frozen["fair"].get(str(no)) or {}
        fav = favourite(fair)
        if fav is None or not in_range(fav[1]) or results[no - 1] == VOID:
            continue
        got, basis = tier(t1.get(no))
        if got is None:
            gap.append(f"场 {no} {basis}")
            continue
        if isinstance(kept, dict) and (was := (kept.get(str(no)) or {}).get("tier")) != got:
            gap.append(f"场 {no} 存过之后改了（{was or '缺'}→{got}）")
            continue
        beta = devig_power({f: 1 / fair[f] for f in fr.FACES if fair.get(f)}, BETA)
        core = ((watch or {}).get("core") or {}).get(str(no)) or {}
        out.append({"no": no, "fav": fav[0], "p": fav[1], "beta": beta[fav[0]], "tier": got, "basis": basis,
                    "miss": results[no - 1] != fav[0],
                    "held": any(fav[0] in t["faces"][str(no)] for t in tickets) if tickets else None,
                    "core": core.get("n") if core.get("full") else None})
    return out, gap


def _split(m: dict, s: str) -> bool:
    if s == "beta":
        return True
    if s in ("on", "off"):
        return m["held"] is (s == "on")
    return m["core"] is not None and min(m["core"], 2) == int(s[1])


def tallies(issue, packet: dict, frozen, watch, results: list[str], *, source: str, sale_deadline=None) -> list[dict]:
    """期计数账各项（`issue_tallies.record` 的参数字典）。`FROM` 以前、开奖串不是 14 场、没有终审 → []。"""
    if not shows(issue) or len(results) != 14 or not isinstance(packet.get("final"), dict):
        return []
    if why := skip(packet, frozen, sale_deadline):
        return [{"counter": c, "note": why, "source": source} for c in COUNTERS]
    ms, gap = matches(packet, frozen, watch, results)
    due = len(ms) + len(gap)

    def rec(counter: str, got: list[dict], key: str = "p") -> dict:
        exp = sum(1 - m[key] for m in got)
        return {"counter": counter, "hits": sum(m["miss"] for m in got), "total": len(got), "expected": exp,
                "variance": sum(m[key] * (1 - m[key]) for m in got), "source": source,
                "note": ("、".join(f"{m['no']}{'没赢' if m['miss'] else '赢'}" for m in got) + f"；市场预期没赢 {exp:.2f}") if got else "没有"}

    out = [rec(MAIN, [m for m in ms if m["tier"] in GROUPS])]
    for t, g in GROUPS.items():
        mine = [m for m in ms if m["tier"] == t]
        out.append(rec(f"{PREFIX}{g}", mine))
        out += [rec(f"{PREFIX}{g}.{s}", [m for m in mine if _split(m, s)], "beta" if s == "beta" else "p") for s in SPLITS]
    same = [m for m in ms if m["tier"] == SAME]
    out.append({"counter": SAME_N, "hits": len(same), "total": due, "source": source,
                "note": "、".join(str(m["no"]) for m in same) or "没有"})
    out.append({"counter": GAP, "hits": len(gap), "total": due, "note": "；".join(gap) or "没有缺", "source": source})
    return [*out, _judged(watch, results, source)]


def _judged(watch: dict | None, results: list[str], source: str) -> dict:
    from nutmeg.decision import jackpot_watch

    if not (watch or {}).get("price") or not (watch or {}).get("judged"):
        return {"counter": JUDGED, "note": "停售前没存两版大奖形，不比", "source": source}
    ms = jackpot_watch.cells(watch, results)
    return {"counter": JUDGED, "hits": round(sum(m["x"] for m in ms), 4), "total": len(ms), "expected": sum(m["e"] for m in ms),
            "variance": sum(m["var"] for m in ms), "source": source,
            "note": "、".join(f"{m['no']}（{m['x']:+.3g}，预期 {m['e']:+.2f}）" for m in ms) or "两版没有不同的场"}


# —— 逐期表（`judgment final-retro` 出） ———————————————————————————————————

def retro_lines(issue, packet: dict, frozen, watch, results: list[str], *, sale_deadline=None) -> list[str]:
    """热门不胜三档一段，只出这一期。"""
    if not shows(issue) or len(results) != 14:
        return []
    head = [f"**热门不胜三档**（{EXP_ID}，{FROM} 起；只记分，累计满门槛前不出）", ""]
    if why := skip(packet, frozen, sale_deadline):
        return [*head, f"本期不计：{why}", ""]
    ms, gap = matches(packet, frozen, watch, results)
    out = head
    if ms:
        out += ["| 场 | 热门 | 价 | 三档 | 依据 | 按价版大奖形 | 开 | 热门 |", "|---|---|---|---|---|---|---|---|"]
        out += [f"| {m['no']} | {fr.FACE_CN[m['fav']]} | {m['p']:.1%} | {m['tier']} | {(m['basis'] or '—').replace('|', '／')} "
                f"| {'缺' if m['held'] is None else '押了热门' if m['held'] else '没押热门'} | {fr.FACE_CN[results[m['no'] - 1]]} "
                f"| {'没赢' if m['miss'] else '赢'} |" for m in ms]
        out.append("")
        for t in GROUPS:
            mine = [m for m in ms if m["tier"] == t]
            if mine:
                out.append(f"- 写「{t}」{len(mine)} 场：热门没赢 {sum(m['miss'] for m in mine)} 场，按价该 {sum(1 - m['p'] for m in mine):.2f} 场。")
        out.append("一期的数不说明准不准。")
    else:
        out.append("本期没有可计的场。")
    if gap:
        out.append(f"记缺：{'；'.join(gap)}。")
    return [*out, ""]


# —— 读数 ——————————————————————————————————————————————————————————

def _full(miss: int, win: int, n_min: int) -> bool:
    """两档合计够、且两档各至少占合计三分之一。"""
    return miss + win >= n_min and 3 * min(miss, win) >= miss + win


def _until(rows: list[dict], n_min: int) -> tuple[list[str], int, int, bool]:
    """按期号累计到第一次满门槛的那一期 → (期, 更可能不胜几场, 比价更可能赢几场, 满了没有)。"""
    by: dict[str, dict[str, int]] = {}
    for r in rows:
        if r.get("total") is not None and r["counter"] in (f"{PREFIX}{g}" for g in GROUPS.values()):
            by.setdefault(str(r["issue"]), {})[r["counter"]] = int(r["total"])
    used, miss, win = [], 0, 0
    for issue in sorted(by, key=int):
        used.append(issue)
        miss += by[issue].get(f"{PREFIX}miss", 0)
        win += by[issue].get(f"{PREFIX}win", 0)
        if _full(miss, win, n_min):
            return used, miss, win, True
    return used, miss, win, False


def _usable(rows: list[dict], issue_from: int, keep=None) -> list[dict]:
    return [r for r in rows if str(r.get("counter", "")).startswith(PREFIX) and r.get("total") is not None
            and str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from and (keep is None or keep(str(r["issue"])))]


def gate_count(rows: list[dict]) -> int:
    """`issue_tallies.gate_progress` 用的进度：满了报合计；没满最多报到 `READ_AT − 1`。"""
    _, miss, win, full = _until(_usable(rows, FROM), READ_AT)
    return miss + win if full else min(miss + win, READ_AT - 1)


def _diff(a: dict, b: dict) -> dict:
    """两组相减：每 100 场，95% 区间；有一组没有场 → 全是 None。"""
    if not a["n"] or not b["n"]:
        return {"metric_pp": None, "ci_low_pp": None, "ci_high_pp": None}
    gap = a["metric_pp"] - b["metric_pp"]
    half = Z975 * (a["variance"] / a["n"] ** 2 + b["variance"] / b["n"] ** 2) ** 0.5 * 100
    return {"metric_pp": gap, "ci_low_pp": gap - half, "ci_high_pp": gap + half}


def reading(rows: list[dict], *, n_min: int = READ_AT, issue_from: int = FROM, keep=None) -> dict:
    """登记的读数，只读计数账 `favmiss.*`：累计到第一次满门槛的那一期为止，只判一次；没满时 `verdict` 写 None。
    `n` 是两档合计；`n_gate` 没满时不超过 `n_min − 1`（内核按它判满没满）。`sides` 只并排。"""
    usable = _usable(rows, issue_from, keep)
    issues, miss, win, crossed = _until(usable, n_min)
    chosen = set(issues)

    def of(counter: str) -> dict:
        return _sum([r for r in usable if r["counter"] == counter and str(r["issue"]) in chosen])

    both = {g: of(f"{PREFIX}{g}") for g in GROUPS.values()}
    got = _diff(both["miss"], both["win"])
    verdict = None
    if crossed:
        verdict = "成立" if got["ci_low_pp"] > 0 else "方向反了" if got["ci_high_pp"] < 0 else "看不出"
    sides = {s: {g: of(f"{PREFIX}{g}.{s}") for g in GROUPS.values()} for s in SPLITS}
    judged = [r for r in usable if r["counter"] == JUDGED and str(r["issue"]) in chosen]
    return {"exp": EXP_ID, "issues": issues, "n": miss + win, "n_gate": miss + win if crossed else min(miss + win, n_min - 1),
            **got, "crossed": crossed, "verdict": verdict, "groups": both, "sides": sides, "judged": judged}


def _gap_text(d: dict) -> str:
    return "有一组没有场" if d["metric_pp"] is None else f"相差 {d['metric_pp']:+.1f}（{d['ci_low_pp']:+.1f} 到 {d['ci_high_pp']:+.1f}）"


def verdict_lines(r: dict) -> list[str]:
    """满门槛时的读数文字；没满 → []。"""
    if r["verdict"] is None:
        return []
    from nutmeg.decision.system_final import total_text

    head = {"成立": "成立，终审分得出哪几场热门更可能不胜；票不自动改，要改由 Jun 另签", "方向反了": "方向反了",
            "看不出": "看不出（只差 1–2 个点的话，这个门槛本来就看不出）"}[r["verdict"]]

    def line(g: dict) -> str:
        return (f"{g['n']} 场，热门没赢 {g['hits']}、按价该 {g['expected']:.1f}，每 100 场 {g['metric_pp']:+.1f}"
                f"（{g['ci_low_pp']:+.1f} 到 {g['ci_high_pp']:+.1f}）") if g["n"] else "没有场"

    out = [f"{EXP_ID} 读数：两档合计 {r['n']} 场，每 100 场{_gap_text(r)} → {head}。", "并排，不判："]
    out += [f"- 写「{t}」：{line(r['groups'][g])}" for t, g in GROUPS.items()]
    out += [f"- {zh}：{_gap_text(_diff(r['sides'][s]['miss'], r['sides'][s]['win']))}；"
            f"「{MISS}」{r['sides'][s]['miss']['n']} 场、「{WIN}」{r['sides'][s]['win']['n']} 场" for s, zh in SPLITS.items()]
    return [*out, f"- 判断排序版对按价版：{total_text(r['judged'])}"]


def progress(rows: list[dict], issue=None) -> dict:
    """满门槛前只许看这个：{n, miss, win, gate, full, issues, last, gap}，不碰开出数。给了 `issue` 只数到那一期。"""
    keep = [r for r in _usable(rows, FROM) if issue is None or int(r["issue"]) <= int(issue)]
    used, miss, win, full = _until(keep, READ_AT)
    return {"n": miss + win, "miss": miss, "win": win, "gate": READ_AT, "full": full, "issues": len(used),
            "last": used[-1] if used else None, "gap": sum(int(r["hits"]) for r in keep if r["counter"] == GAP)}


def progress_text(g: dict) -> str:
    return f"{g['n']}/{g['gate']} 场（「{MISS}」{g['miss']}、「{WIN}」{g['win']}，各要占三分之一）"


def page_column(issue, rows: list[dict] | None) -> str:
    """分析包页尾这一条的一栏，只写场数，不写开出数。`FROM` 以前的期 → ""。"""
    if not shows(issue):
        return ""
    if rows is None:
        body = '<p class="sub">计数账读不到，进度这一期写缺。</p>'
    else:
        g = progress(rows, issue)
        left = g["gate"] - g["n"]
        state = "已满门槛，等复盘读数" if g["full"] else f"还差 {left} 场" if left > 0 else "场数够了，有一档不足三分之一"
        since = f"已记 {g['issues']} 期，记到第 {g['last']} 期" if g["last"] else "还没有开奖记数的期"
        body = (f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} 场｜{state}</p>'
                f'<p class="sub">「{MISS}」{g["miss"]} 场、「{WIN}」{g["win"]} 场；{since}；记缺 {g["gap"]} 场（不补）。'
                "逐期表在每期复盘里，满门槛前不出累计，不拿它当改票的理由。</p>")
    try:
        doc = json.loads(REGISTRY.read_text(encoding="utf-8"))
        text = "".join(f"<dt>{k}</dt><dd>{e(str(doc[f]))}</dd>" for k, f in
                       (("假设", "claim"), ("来历与门槛", "mechanism"), ("怎么计、怎么判", "stop_rule")))
    except (OSError, ValueError, KeyError):
        text = "<dt>登记原文</dt><dd>原件读不到</dd>"
    return (f'<div class="lab-col"><h3>{TITLE}</h3>{body}'
            f'<details class="sec"><summary>登记原文</summary><dl>{text}</dl></details></div>')
