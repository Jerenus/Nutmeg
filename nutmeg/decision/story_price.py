# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F37「故事响、价不跟：被看衰的队，赢得比价多吗」（Jun 2026-12-30「登记，294 场」）。

登记原文只有一份：`experiments/registry/F37.json`（页面的「登记原文」也从那里读）。`issue_tallies.mechanical` 记 `story.*`，
累计满门槛前只显示场数；逐期表由 `judgment final-retro` 的 T4 一段出（`retro_lines`），只写那一期；
`rsi grade --exp F37` → `rsi_grading.grade_f37_prospective` → 本模块 `reading`。

计数口径（登记后、读数前不改），**方向写死：信价格，不信故事**：
- **哪些场**：终审 `final.t4` 的 `verdict` 是「故事未进价」或「价格逆着故事走」；**哪一方**：同一行的 `story_against`（主 / 客 / 缺），
  故事看衰的那支队。写「缺」、没写、写坏的记缺，不从 `story` 文字或 `collapse_teams` 去猜。
- **价**：`<期>-system-final.json` 停售前冻住的 `fair`，三面归一。没有那份文件，或包、终审不是停售前落盘 → 整期不计，只记原因。
- **主读数 `story.win`**：（被看衰的队 90 分钟赢的场数 − 价格预期）÷ 场数 × 100。一场只算一次，作废场不计。
- **并排，不判**：①`story.close` 存价到收盘（`<期>-closing-odds.json` sharp 去水），被看衰的队胜率涨了几个点，正数＝价格继续不信故事；
  ②两种判读分开（`.unpriced` / `.against`）；③舆论一边倒和分散分开（`.loud` / `.split`）。
- 「跟没跟」不写死几个点：开盘到存价的位移另存（`story.open`，读 `system-final` 冻住的 `open_move`），读数时并排看。
- 两个位移项的 `hits` 是点数之和（可为负、可有小数），`variance` 是点数的平方和，算均值和区间用。
"""
from __future__ import annotations

import json
from html import escape as e
from pathlib import Path

from nutmeg.decision import final_review as fr
from nutmeg.decision.collapse_team import Z975, _sum, _t4
from nutmeg.decision.zucai_official import VOID

EXP_ID = "F37"
FROM = 27001
"""计数起点：登记后停售的第一期；登记晚了连同原件往后挪。以前的期不回填。"""
READ_AT = 294
"""第一次读数门槛（Jun 2026-12-30「登记，294 场」）。"""
REGISTRY = Path(__file__).resolve().parents[2] / "experiments" / "registry" / "F37.json"
TITLE = "故事响、价不跟：被看衰的队，赢得比价多吗"

FIELD = "story_against"
SIDES = {"主": "3", "客": "0"}
MISSING = "缺"
VERDICTS = {"故事未进价": "unpriced", "价格逆着故事走": "against"}
CROWDS = {"一边倒": "loud", "分散": "split"}
STRATA = {**{v: k for k, v in VERDICTS.items()}, **{v: f"舆论{k}" for k, v in CROWDS.items()}}

PREFIX = "story."
MAIN = "story.win"
CLOSE, OPEN, GAP = "story.close", "story.open", "story.gap"
MOVES = (CLOSE, OPEN)
COUNTERS = (MAIN, *(f"{MAIN}.{s}" for s in STRATA), *MOVES, GAP)
_NOTE = "前瞻实验 F37："
COUNTER_NOTES = {
    MAIN: _NOTE + "故事响、价不跟的场：被看衰的队赢 / 场（带市场预期；主读数）",
    **{f"{MAIN}.{s}": f"{_NOTE}其中{zh}的场：被看衰的队赢 / 场（带市场预期；只并排）" for s, zh in STRATA.items()},
    CLOSE: _NOTE + "存价到收盘，被看衰的队胜率涨的点数之和（可为负）/ 场（只并排）",
    OPEN: _NOTE + "开盘到存价，被看衰的队胜率涨的点数之和（可为负）/ 场（只并排）",
    GAP: _NOTE + "判读该计却没写看衰哪一方的：缺 / 该计的场；整期不计时只有文字",
}


def shows(issue) -> bool:
    return str(issue).isdigit() and int(issue) >= FROM


# —— packet-check（只报不拦） ————————————————————————————————————————————

def check_lines(packet: dict, issue) -> list[str]:
    """`FROM` 起：t4 每行要写 `story_against`（主 / 客 / 缺）；判读该计却写「缺」的另报一行。"""
    if not shows(issue) or not isinstance(packet.get("final"), dict):
        return []
    rows = sorted(_t4(packet).items(), key=lambda kv: int(kv[0]))
    bad = [no for no, r in rows if r.get(FIELD) not in (*SIDES, MISSING)]
    lost = [no for no, r in rows if r.get(FIELD) == MISSING and r.get("verdict") in VERDICTS]
    out = []
    if bad:
        out.append(f"final.t4 场 {'、'.join(bad)} 没写故事看衰哪一方（{FIELD}: 主 / 客 / 缺；{EXP_ID} 计数用）")
    if lost:
        out.append(f"final.t4 场 {'、'.join(lost)} 判「{'」或「'.join(VERDICTS)}」却写看衰方「缺」，{EXP_ID} 不计这几场")
    return out


# —— 逐场 ——————————————————————————————————————————————————————————

def skip(packet: dict, frozen, sale_deadline) -> str | None:
    """整期不计的原因；能计 → None。"""
    from nutmeg.decision.dissent import late

    if why := late(packet, sale_deadline):
        return why
    if not isinstance(frozen, dict) or not isinstance(frozen.get("fair"), dict):
        return "没有停售前冻住的价（system-final），整期不计"
    return None


def closing_p(closing: dict | None, no: str, face: str) -> float | None:
    """收盘这一面的去水概率（sharp）；没有 → None。"""
    p = (((closing or {}).get(no) or {}).get("sharp") or {}).get("fair_probability") or {}
    got = p.get({"3": "home", "1": "draw", "0": "away"}[face])
    return float(got) if isinstance(got, (int, float)) else None


def matches(packet: dict, frozen: dict, closing: dict | None, results: list[str]) -> tuple[list[dict], list[str], int]:
    """→ (计入的场, 缺的说明, 该计的场数)。作废场不算该计。场＝{no, side, face, verdict, crowd, p, won, close, open}；
    `close` / `open` 是涨的点数，没有数 → None。"""
    out, gap, due = [], [], 0
    for no, row in sorted(_t4(packet).items(), key=lambda kv: int(kv[0])):
        if row.get("verdict") not in VERDICTS or not 1 <= int(no) <= len(results) or results[int(no) - 1] == VOID:
            continue
        due += 1
        face = SIDES.get(row.get(FIELD))
        if face is None:
            gap.append(f"场 {no} 没写看衰哪一方")
            continue
        fair = frozen["fair"].get(no) or {}
        whole = sum(fair.get(f) or 0 for f in fr.FACES)
        if not whole or not fair.get(face):
            gap.append(f"场 {no} 没价")
            continue
        p, last = fair[face] / whole, closing_p(closing, no, face)
        moved = ((frozen.get("open_move") or {}).get(no) or {}).get(face)
        out.append({"no": no, "side": row[FIELD], "face": face, "verdict": row["verdict"], "crowd": row.get("crowd"), "p": p,
                    "won": results[int(no) - 1] == face, "last": last, "close": None if last is None else 100 * (last - p),
                    "open": float(moved) if isinstance(moved, (int, float)) else None})
    return out, gap, due


def tallies(issue, packet: dict, frozen, closing, results: list[str], *, source: str, sale_deadline=None) -> list[dict]:
    """期计数账各项（`issue_tallies.record` 的参数字典）。`FROM` 以前、开奖串不是 14 场、没有终审 → []。"""
    if not shows(issue) or len(results) != 14 or not isinstance(packet.get("final"), dict):
        return []
    if why := skip(packet, frozen, sale_deadline):
        return [{"counter": c, "note": why, "source": source} for c in COUNTERS]
    ms, gap, due = matches(packet, frozen, closing, results)

    def wins(counter: str, got: list[dict]) -> dict:
        exp = sum(m["p"] for m in got)
        return {"counter": counter, "hits": sum(m["won"] for m in got), "total": len(got), "expected": exp,
                "variance": sum(m["p"] * (1 - m["p"]) for m in got), "source": source,
                "note": ("、".join(f"{m['no']}{m['side']}{'赢' if m['won'] else '没赢'}" for m in got) + f"；市场预期 {exp:.2f}") if got else "没有"}

    def moves(counter: str, key: str) -> dict:
        got = [m for m in ms if m[key] is not None]
        lack = [m["no"] for m in ms if m[key] is None]
        return {"counter": counter, "hits": round(sum(m[key] for m in got), 4), "total": len(got),
                "variance": sum(m[key] ** 2 for m in got), "source": source,
                "note": ("、".join(f"{m['no']}{m['side']}{m[key]:+.1f}" for m in got) or "没有") + (f"；没数：场 {'、'.join(lack)}" if lack else "")}

    return [wins(MAIN, ms), *(wins(f"{MAIN}.{s}", [m for m in ms if s in (VERDICTS[m["verdict"]], CROWDS.get(m["crowd"]))]) for s in STRATA),
            moves(CLOSE, "close"), moves(OPEN, "open"),
            {"counter": GAP, "hits": len(gap), "total": due, "note": "；".join(gap) or "没有缺", "source": source}]


# —— 逐期表（复盘 T4，`judgment final-retro` 出） ————————————————————————————————

def retro_lines(issue, packet: dict, frozen, closing, results: list[str], *, sale_deadline=None) -> list[str]:
    """T4 一段：被看衰的队从存价到收盘胜率涨了几个点。不打 ✓✗，只出这一期。"""
    head = [f"**T4 叙事判读**（{FROM} 起统一成一个数：被看衰的队，从存价到收盘胜率涨了几个点；只记这一期，累计满门槛前不出）", ""]
    if why := skip(packet, frozen, sale_deadline):
        return [*head, f"本期不计：{why}", ""]
    ms, gap, _ = matches(packet, frozen, closing, results)

    def pp(x: float | None) -> str:
        return "缺" if x is None else f"{x:+.1f}"

    def read(x: float | None) -> str:
        return "缺" if x is None else "没动" if abs(x) < 0.05 else "价格没信故事" if x > 0 else "价格跟了故事"

    out = head + (["| 场 | 判读 | 舆论 | 看衰 | 开盘→存价 | 存价 | 收盘 | 存价→收盘 | 读作 | 被看衰的队 |", "|---|---|---|---|---|---|---|---|---|---|"] if ms else [])
    for m in ms:
        out.append(f"| {m['no']} | {m['verdict']} | {m['crowd'] or '缺'} | {m['side']} | {pp(m['open'])} | {100 * m['p']:.1f} "
                   f"| {'缺' if m['last'] is None else format(100 * m['last'], '.1f')} | {pp(m['close'])} | {read(m['close'])} | {'赢' if m['won'] else '没赢'} |")
    if ms:
        out += ["", f"计 {len(ms)} 场：被看衰的队赢 {sum(m['won'] for m in ms)} 场，价格预期 {sum(m['p'] for m in ms):.2f} 场。"
                    "位移是百分点。一期的数不说明该信哪边。"]
    else:
        out.append("本期没有故事响、价不跟的场可计。")
    if gap:
        out.append(f"记缺：{'；'.join(gap)}。")
    rest: dict[str, list[str]] = {}
    for no, r in sorted(_t4(packet).items(), key=lambda kv: int(kv[0])):
        if r.get("verdict") not in VERDICTS:
            rest.setdefault(str(r.get("verdict") or MISSING), []).append(no)
    if rest:
        out.append("其余只列：" + "；".join(f"{k} 场 {'、'.join(v)}" for k, v in rest.items()) + "。")
    return [*out, ""]


# —— 读数 ——————————————————————————————————————————————————————————

def _mean(rows: list[dict]) -> dict:
    """位移两项：{n, mean, low, high}，单位百分点；不到 2 场不给区间。"""
    n = sum(int(r["total"]) for r in rows)
    if not n:
        return {"n": 0, "mean": None, "low": None, "high": None}
    total, squares = sum(float(r["hits"]) for r in rows), sum(float(r["variance"]) for r in rows)
    mean = total / n
    half = Z975 * (max(0.0, squares - n * mean * mean) / (n - 1) / n) ** 0.5 if n > 1 else None
    return {"n": n, "mean": mean, "low": None if half is None else mean - half, "high": None if half is None else mean + half}


def reading(rows: list[dict], *, n_min: int = READ_AT, issue_from: int = FROM, keep=None) -> dict:
    """登记的读数，只读计数账 `story.*`：按期号累计到主读数首次满 `n_min` 场的那一期为止，只判一次。
    `metric_pp`＝每 100 场被看衰的队比价格预期多赢几场，95% 区间；`verdict` 没满写 None。`strata`、`close`、`open` 只并排。"""
    usable = [r for r in rows if str(r.get("counter", "")).startswith(PREFIX) and r.get("total") is not None
              and str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from and (keep is None or keep(str(r["issue"])))]
    used, n = [], 0
    for r in sorted((r for r in usable if r["counter"] == MAIN), key=lambda r: int(r["issue"])):
        if n >= n_min:
            break
        used.append(r)
        n += int(r["total"])
    chosen = {r["issue"] for r in used}

    def of(counter: str) -> list[dict]:
        return [r for r in usable if r["counter"] == counter and r["issue"] in chosen]

    got, crossed = _sum(used), n >= n_min
    verdict = None if not crossed else "成立" if got["ci_low_pp"] >= 0 else "不成立" if got["ci_high_pp"] < 0 else "看不出"
    return {"exp": EXP_ID, "issues": [r["issue"] for r in used], **got, "crossed": crossed, "verdict": verdict,
            "strata": {s: _sum(of(f"{MAIN}.{s}")) for s in STRATA}, "close": _mean(of(CLOSE)), "open": _mean(of(OPEN))}


def _move_text(m: dict) -> str:
    if not m["n"]:
        return "没有数"
    ci = "" if m["low"] is None else f"（95% 区间 {m['low']:+.2f} 到 {m['high']:+.2f}）"
    return f"{m['n']} 场，平均 {m['mean']:+.2f} 个点{ci}"


def moves_text(rows: list[dict]) -> str:
    """`retro tally show` 满门槛后位移两项的累计。"""
    return _move_text(_mean([r for r in rows if r.get("total")]))


def verdict_lines(r: dict) -> list[str]:
    """满门槛时的读数文字：主读数一行，三条并排各写各的；没满 → []。"""
    if r["verdict"] is None:
        return []
    head = {"成立": "成立，信价格还多赚了一点", "不成立": "不成立，故事是对的，价格没反应过来", "看不出": "看不出，照旧当参考"}[r["verdict"]]

    def line(g: dict) -> str:
        return (f"{g['n']} 场，赢 {g['hits']}、预期 {g['expected']:.1f}，每 100 场 {g['metric_pp']:+.1f}"
                f"（{g['ci_low_pp']:+.1f} 到 {g['ci_high_pp']:+.1f}）") if g["n"] else "没有场"

    return [f"{EXP_ID} 读数：{line(r)} → {head}。", "并排，不判：", *(f"- {zh}：{line(r['strata'][s])}" for s, zh in STRATA.items()),
            f"- 存价到收盘：{_move_text(r['close'])}", f"- 开盘到存价：{_move_text(r['open'])}"]


def progress(rows: list[dict], issue=None) -> dict:
    """满门槛前只许看这个：{n, gate, left, issues, last, gap}，不碰赢的场数。给了 `issue` 只数到那一期。"""
    keep = [r for r in rows if r.get("total") is not None and shows(r.get("issue")) and (issue is None or int(r["issue"]) <= int(issue))]
    main = [r for r in keep if r.get("counter") == MAIN]
    n = sum(int(r["total"]) for r in main)
    return {"n": n, "gate": READ_AT, "left": max(0, READ_AT - n), "issues": len(main),
            "last": max((str(r["issue"]) for r in main), default=None, key=int),
            "gap": sum(int(r["hits"]) for r in keep if r.get("counter") == GAP)}


def page_column(issue, rows: list[dict] | None) -> str:
    """分析包页尾这一条的一栏，只写场数，不写赢的场数。`FROM` 以前的期 → ""。"""
    if not shows(issue):
        return ""
    if rows is None:
        body = '<p class="sub">计数账读不到，进度这一期写缺。</p>'
    else:
        g = progress(rows, issue)
        state = "已满门槛，等复盘读数" if g["left"] == 0 else f"还差 {g['left']} 场"
        since = f"已记 {g['issues']} 期，记到第 {g['last']} 期" if g["last"] else "还没有开奖记数的期"
        body = (f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} 场｜{state}</p>'
                f'<p class="sub">{since}；记缺 {g["gap"]} 场（不补）。逐期表在每期复盘里，满门槛前不出累计，不拿它当改票的理由。</p>')
    try:
        doc = json.loads(REGISTRY.read_text(encoding="utf-8"))
        text = "".join(f"<dt>{k}</dt><dd>{e(str(doc[f]))}</dd>" for k, f in
                       (("假设", "claim"), ("来历与门槛", "mechanism"), ("怎么计、怎么判", "stop_rule")))
    except (OSError, ValueError, KeyError):
        text = "<dt>登记原文</dt><dd>原件读不到</dd>"
    return (f'<div class="lab-col"><h3>{TITLE}</h3>{body}'
            f'<details class="sec"><summary>登记原文</summary><dl>{text}</dl></details></div>')
