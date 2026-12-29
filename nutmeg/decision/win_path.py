# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F31「弱方赢球路径写薄或无的场，弱方赢得比价格少吗」（Jun 2026-12-29「登记，照例走内核正式登记」
「380 场，约 66 期」「照常计」）。

登记原文只有一份：`experiments/registry/F31.json`（页面的「登记原文」也从那里读）。`issue_tallies.mechanical` 记
`winpath.*`，满门槛前只显示进度；`rsi grade --exp F31` → `rsi_grading.grade_f31_prospective` → 本模块 `reading`。

计数口径（登记后、读数前不改）：
- 只读终审 `final.t1` 每行的 `win_path`，取值只认 `有` / `薄` / `无`；没写或写了别的记缺，不从 `win_path_why` 猜。
- 弱方＝市场价三面里最大面的对面；平局最大的场没有弱方，不计也不记缺。市场价：分析包行 `market` 优先，没有再用
  `legs-base` 的 `fair`（`final_review.price`），三面归一；没价记缺。作废场不计。
- 只认停售前落盘的分析包、终审与终审修订（`dissent.late`），否则整期不计。
- 主组 `winpath.low`＝薄与无合在一起：弱方赢了 / 场，带市场预期 Σp 与方差 Σp(1−p)。并排：`winpath.has|thin|none`
  三档各自，`winpath.low.p1|p2|p3` 主组按弱方价分三段（<18%、18–26%、≥26%），`winpath.gap` 缺。
"""
from __future__ import annotations

import json
from html import escape as e
from pathlib import Path

from nutmeg.decision.collapse_team import _sum, probs
from nutmeg.decision.zucai_official import VOID

EXP_ID = "F31"
FROM = 26191
"""计数起点：不早于登记日之后出包的第一期；登记晚了连同原件往后挪。冬歇的场照常计（Jun 2026-12-29）。"""
READ_AT = 380
"""第一次读数门槛（主组场数；Jun 2026-12-29「380 场，约 66 期」）。"""
REGISTRY = Path(__file__).resolve().parents[2] / "experiments" / "registry" / "F31.json"

FIELD = "win_path"
PREFIX = "winpath."
MAIN = "winpath.low"
VALUES = {"有": "winpath.has", "薄": "winpath.thin", "无": "winpath.none"}
BANDS = ((0.18, "winpath.low.p1"), (0.26, "winpath.low.p2"), (1.01, "winpath.low.p3"))
COUNTERS = (MAIN, *VALUES.values(), *(c for _, c in BANDS), "winpath.gap")
COUNTER_NOTES = {
    MAIN: "前瞻实验 F31：弱方赢球路径写薄或无的场：弱方赢 / 场（带市场预期；主组）",
    **{c: f"前瞻实验 F31：弱方赢球路径写「{v}」的场：弱方赢 / 场（带市场预期）" for v, c in VALUES.items()},
    **{c: f"前瞻实验 F31 分层（主组里弱方价 {zh}）：弱方赢 / 场（带市场预期）"
       for (_, c), zh in zip(BANDS, ("<18%", "18–26%", "≥26%"), strict=True)},
    "winpath.gap": "前瞻实验 F31：win_path 没写、取值不规整或没价的：缺 / 场",
}
_DOG = {"3": "0", "0": "3"}


def _t1(packet: dict) -> dict[int, dict]:
    final = packet.get("final") if isinstance(packet.get("final"), dict) else {}
    return {int(r["no"]): r for r in final.get("t1") or []
            if isinstance(r, dict) and str(r.get("no", "")).isdigit()}


def check_lines(packet: dict, issue) -> list[str]:
    """`win_path` 没写或取值不规整的场各一行（`packet-check` 只报不拦）。"""
    if not str(issue).isdigit() or int(issue) < FROM or not isinstance(packet.get("final"), dict):
        return []
    return [f"final.t1 场 {no} {FIELD} 要写 有/薄/无 之一（现在是「{r.get(FIELD) or '缺'}」；有条件的话写进 win_path_why；F31 计数用）"
            for no, r in sorted(_t1(packet).items()) if r.get(FIELD) not in VALUES]


def cells(packet: dict, legs: dict | None, results: list[str]) -> dict:
    """→ {"cells": [{no, path, dog, p, won}], "gap": [说明]}。"""
    rows = {int(r["no"]): r for r in packet.get("rows") or []
            if isinstance(r, dict) and str(r.get("no", "")).isdigit()}
    out, gap = [], []
    for no, r in sorted(_t1(packet).items()):
        if not 1 <= no <= len(results) or results[no - 1] == VOID:
            continue
        p = probs(rows.get(no), (legs or {}).get(str(no)))
        if p is None:
            gap.append(f"场 {no} 没价")
            continue
        fav = max(p, key=p.get)
        if fav not in _DOG:
            continue
        if r.get(FIELD) not in VALUES:
            gap.append(f"场 {no} {FIELD}「{r.get(FIELD) or '缺'}」")
            continue
        dog = _DOG[fav]
        out.append({"no": no, "path": r[FIELD], "dog": dog, "p": p[dog], "won": results[no - 1] == dog})
    return {"cells": out, "gap": gap}


def tallies(issue, packet: dict, legs: dict | None, results: list[str], *, source: str,
            sale_deadline: str | None = None) -> list[dict]:
    """期计数账各项（`issue_tallies.record` 的参数字典）。`FROM` 以前的期 / 开奖串不是 14 场 / 没有终审 → []；
    包或终审不是停售前落盘 → 全部只记原因，整期不计。"""
    from nutmeg.decision import dissent

    if (not str(issue).isdigit() or int(issue) < FROM or len(results) != 14
            or not isinstance(packet.get("final"), dict)):
        return []
    if why := dissent.late(packet, sale_deadline):
        return [{"counter": c, "hits": None, "total": None, "note": why, "source": source} for c in COUNTERS]
    got = cells(packet, legs, results)
    groups: dict[str, list[dict]] = {c: [] for c in COUNTERS[:-1]}
    for m in got["cells"]:
        groups[VALUES[m["path"]]].append(m)
        if m["path"] != "有":
            groups[MAIN].append(m)
            groups[next(c for top, c in BANDS if m["p"] < top)].append(m)
    out = [{"counter": c, "hits": sum(m["won"] for m in ms), "total": len(ms),
            "expected": sum(m["p"] for m in ms), "variance": sum(m["p"] * (1 - m["p"]) for m in ms),
            "note": "、".join(f"{m['no']}（{m['path']}）" for m in ms) or "没有", "source": source}
           for c, ms in groups.items()]
    n_gap = len(got["gap"])
    return [*out, {"counter": "winpath.gap", "hits": n_gap, "total": n_gap + len(got["cells"]),
                   "note": "；".join(got["gap"]) or "没有缺", "source": source}]


def reading(rows: list[dict], *, n_min: int, issue_from: int = FROM, keep=None) -> dict:
    """登记的主要读数，只读计数账。按期号累计主组，算到首次满 `n_min` 的那一期为止，只判一次。
    `metric_pp`＝每 100 场弱方多赢几场（负数＝比价格少赢）。`diff`＝「有」减「薄＋无」的残差差（只作参照）。"""
    usable = [r for r in rows if str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from
              and str(r.get("counter", "")).startswith(PREFIX) and r.get("total") is not None
              and (keep is None or keep(str(r["issue"])))]
    issues, n = [], 0
    for r in sorted((r for r in usable if r["counter"] == MAIN), key=lambda r: int(r["issue"])):
        if n >= n_min:
            break
        issues.append(r["issue"])
        n += int(r["total"])
    side = {c: _sum([r for r in usable if r["counter"] == c and r["issue"] in issues]) for c in COUNTERS[:-1]}
    low, has = side[MAIN], side["winpath.has"]
    diff = None
    if low["n"] and has["n"]:
        mid = has["metric_pp"] - low["metric_pp"]
        half = 1.959964 * (has["variance"] / has["n"] ** 2 + low["variance"] / low["n"] ** 2) ** 0.5 * 100
        diff = {"metric_pp": mid, "ci_low_pp": mid - half, "ci_high_pp": mid + half}
    return {"exp": EXP_ID, "issues": issues, **low, "crossed": n >= n_min, "groups": side, "diff": diff}


def progress(rows: list[dict], issue=None) -> dict:
    """满门槛前只许看这个：{n, gate, left, issues, last, gap}，不碰开出数。给了 `issue` 只数到那一期。"""
    keep = [r for r in rows if r.get("total") is not None and str(r.get("issue", "")).isdigit()
            and int(r["issue"]) >= FROM and (issue is None or int(r["issue"]) <= int(issue))]
    main = [r for r in keep if r.get("counter") == MAIN]
    n = sum(int(r["total"]) for r in main)
    return {"n": n, "gate": READ_AT, "left": max(0, READ_AT - n), "issues": len(main),
            "last": max((str(r["issue"]) for r in main), default=None, key=int),
            "gap": sum(int(r["hits"]) for r in keep if r.get("counter") == "winpath.gap")}


def shows(issue) -> bool:
    """页尾「前瞻实验」一节：`FROM` 起加这一栏。"""
    return str(issue).isdigit() and int(issue) >= FROM


def page_column(issue, rows: list[dict] | None) -> str:
    """分析包页尾这一条的一栏，只写场数，不写开出数。`FROM` 以前的期 → ""。"""
    if not shows(issue):
        return ""
    if rows is None:
        body = '<p class="sub">计数账读不到，进度这一期写缺。</p>'
    else:
        g = progress(rows, issue)
        state = "已满门槛，等复盘读数" if g["left"] == 0 else f"还差 {g['left']} 场"
        since = f"已记 {g['issues']} 期，记到第 {g['last']} 期" if g["last"] else "还没有开奖记数的期"
        body = (f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} 场｜{state}</p>'
                f'<p class="sub">{since}；缺 {g["gap"]} 场（不补）。只数路径写薄或无的场；'
                "现行「路径薄第二面落平」照旧，读数前不拿累计结果加强或撤掉它。</p>")
    try:
        doc = json.loads(REGISTRY.read_text(encoding="utf-8"))
        text = "".join(f"<dt>{k}</dt><dd>{e(str(doc[f]))}</dd>" for k, f in
                       (("假设", "claim"), ("来历与门槛", "mechanism"), ("怎么计、怎么判", "stop_rule")))
    except (OSError, ValueError, KeyError):
        text = "<dt>登记原文</dt><dd>原件读不到</dd>"
    return (f'<div class="lab-col"><h3>弱方赢球路径写薄或无，弱方赢得比价格少吗</h3>{body}'
            f'<details class="sec"><summary>登记原文</summary><dl>{text}</dl></details></div>')
