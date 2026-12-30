# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F35「热门没赢时，研究指平还是指负，比价准吗」（Jun 2026-12-30「中间档：396 场、289 场」「照常计」）。

登记原文只有一份：`experiments/registry/F35.json`。`rsi grade --exp F35` → 本模块 `grade_f35`，读样本表；满门槛前只报
场数，不写 grade。不花钱，只用研究已写的字段。

计数口径（登记后、读数前不改）：
- 足彩之外的竞彩场：样本表里上过竞彩板、不是足彩同场（`match_twins.zucai_rows`：对号表、样本表、队名核对任一条中就剔，
  每次计数都按当时的结果重剔）。同一场挂几次按 `s1_monthly.load_views` 只算一次。
- 研究落盘早于开球；热门＝读判时比例去水价三面最大的面，平局最大的不计；研究首选（`stance.face`）就是热门；
  `stance.alt_face` 写了平或弱方胜。
- 只数热门最后没赢的场。开出的正是研究指的那一面记 1，否则 0；市场预期＝只看平和弱方胜两面，研究指的那面占多少。
- 主读数＝（对的场数 − 市场预期之和）÷ 场数 × 100；正数＝比价准。
- 按开球先后首次满门槛就读那一批，只读一次。满之前只给场数（`progress`），拿不到对错。
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from pathlib import Path

from nutmeg.decision.match_prospective import Z95

EXP_ID = "F35"
DATE_FROM = "2027-01-01"
"""北京时间开球日起点；冬歇的场照常计（Jun 2026-12-30「照常计」）。"""
N_MIN = 396
"""第一次读数门槛（热门没赢的场数；Jun 2026-12-30「中间档：396 场、289 场」）。"""
GAPS = ("没有赛前研究", "没有读判时的价", "研究没写指哪面")
OUT = ("平局最大", "研究首选不是热门")


def _where(v) -> tuple[str, dict | None]:
    """这一场落在哪一格：缺什么 / 不在范围的原因 / 等赛果 / 热门赢了 / 数得上（带行）。"""
    if not (v.research or {}).get("prospective"):
        return GAPS[0], None
    if v.price_src != "read_time":
        return GAPS[1], None
    fav = v.fav
    if fav == "1":
        return OUT[0], None
    if v.research.get("stance_face") != fav:
        return OUT[1], None
    dog = "0" if fav == "3" else "3"
    alt = v.research.get("stance_alt")
    if alt not in ("1", dog):
        return GAPS[2], None
    if v.face is None:
        return "等赛果", None
    if v.face == fav:
        return "热门赢了", None
    second = max(("1", dog), key=lambda f: v.fair[f])
    return "计数", {"key": v.key, "day": v.day, "kickoff": v.kickoff or v.day, "alt": alt, "second": second,
                    "p": float(v.fair[alt]) / (float(v.fair["1"]) + float(v.fair[dog])), "hit": int(v.face == alt)}


def collect(views: Sequence, *, date_from: str = DATE_FROM, date_to: str | None = None,
            unpriced: Sequence[str] = ()) -> dict:
    """足彩之外的竞彩视图 → {"rows": 数得上的场（按开球先后）, "cells": 各格场数}。`unpriced`：一种价都没有、
    进不了视图的场的开球日，只记进「没有读判时的价」。"""
    rows = []
    lost = sum(date_from <= d <= (date_to or d) for d in unpriced)
    cells = {GAPS[1]: lost} if lost else {}
    for v in views:
        if not v.day or v.day < date_from or (date_to and v.day > date_to):
            continue
        cell, row = _where(v)
        cells[cell] = cells.get(cell, 0) + 1
        if row:
            rows.append(row)
    return {"rows": sorted(rows, key=lambda r: (r["kickoff"], r["key"])), "cells": cells}


def excess(rows: Sequence[dict]) -> dict:
    """一组场「对的 − 市场预期」，每 100 场，正态近似 95% 区间；没有场 → None。"""
    n = len(rows)
    if not n:
        return {"n": 0, "metric_pp": None, "ci_low_pp": None, "ci_high_pp": None}
    m = sum(r["hit"] - r["p"] for r in rows) / n * 100
    h = Z95 * math.sqrt(sum(r["p"] * (1 - r["p"]) for r in rows)) / n * 100
    return {"n": n, "metric_pp": m, "ci_low_pp": m - h, "ci_high_pp": m + h}


def progress(got: dict, *, n_min: int = N_MIN) -> dict:
    """满门槛前只许看这个：场数，不碰对错。「热门没赢」的场数按登记稿只作进度。"""
    n, c = len(got["rows"]), got["cells"]
    return {"n": n, "gate": n_min, "left": max(0, n_min - n), "waiting": c.get("等赛果", 0),
            "in_scope": n + c.get("热门赢了", 0) + c.get("等赛果", 0),
            "gaps": {k: c[k] for k in GAPS if c.get(k)}, "out": {k: c[k] for k in OUT if c.get(k)}}


def reading(got: dict, *, n_min: int = N_MIN) -> dict:
    """满门槛 → 前 `n_min` 场的读数；没满 → `crossed=False`、只有进度，不给任何对错。"""
    out = {"exp": EXP_ID, **progress(got, n_min=n_min)}
    if len(got["rows"]) < n_min:
        return {**out, "crossed": False}
    take = got["rows"][:n_min]
    main = excess(take)
    verdict = ("看不出" if main["ci_low_pp"] is None else "成立" if main["ci_low_pp"] >= 0
               else "方向反了" if main["ci_high_pp"] < 0 else "看不出")
    return {**out, "crossed": True, "n_read": len(take), "keys": [r["key"] for r in take], "main": main, "verdict": verdict,
            "side": {"指平": excess([r for r in take if r["alt"] == "1"]),
                     "指负": excess([r for r in take if r["alt"] != "1"]),
                     "和价格第二面不同": excess([r for r in take if r["alt"] != r["second"]])}}


def progress_text(p: dict) -> str:
    gaps = "、".join(f"{k} {v}" for k, v in p["gaps"].items()) or "无"
    return (f"满门槛前只看进度：热门没赢 {p['n']}/{p['gate']} 场（范围内 {p['in_scope']} 场，等赛果 {p['waiting']}；"
            f"缺：{gaps}）")


def grade_f35(views: Sequence, *, window: dict, falsifier: dict, today: str, unpriced: Sequence[str] = ()):
    """(GradeResult | None, 进度文字)。没满门槛且没到期 → None（不写 grade、不显示对错）；到期没满 → 用已有的场写一份，
    内核按不满门槛判到期。"""
    from nutmeg.decision.rsi_grading import GradeResult

    n_min, date_to = int(falsifier["n_min"]), str(window["date_to"])
    got = collect(views, date_from=str(window["date_from"]), date_to=date_to, unpriced=unpriced)
    r = reading(got, n_min=n_min)
    if not r["crossed"] and today <= date_to:
        return None, f"{EXP_ID} [prospective] {progress_text(r)}，不写 grade、不显示对错；{date_to} 到期"
    take = got["rows"][:n_min]
    main = excess(take) if take else {"metric_pp": 0.0, "ci_low_pp": -100.0, "ci_high_pp": 100.0}
    raw = json.dumps([[x["key"], x["kickoff"], x["alt"], x["hit"], round(x["p"], 6)] for x in take], ensure_ascii=False)
    note = f"{EXP_ID} 读数（前 {len(take)} 场热门没赢的场）；并排只作参照：" + "；".join(
        f"{k} n={v['n']} {v['metric_pp']:+.1f} [{v['ci_low_pp']:+.1f}, {v['ci_high_pp']:+.1f}]"
        for k, v in (r.get("side") or {}).items() if v["n"])
    return GradeResult(stratum="jczq", n_cum=len(take), metric_value_pp=main["metric_pp"], ci_low_pp=main["ci_low_pp"],
                       ci_high_pp=main["ci_high_pp"], cost_axis_pp=None,
                       as_of_policy="research_before_kickoff+result(decision-samples-v1)",
                       inputs_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                       computed_by="nutmeg.decision.jczq_alt_watch.reading", selected_keys=tuple(x["key"] for x in take)), note


def load(data_dir: Path, samples: Path | None = None, *, date_from: str = DATE_FROM) -> tuple[list, list[str]]:
    """足彩之外的竞彩场 → (样本表视图, 有赛前研究但一种价都没有的场的开球日)。同场几行只留一个；任一行是足彩同场就整场剔掉。"""
    from nutmeg.decision.match_prospective import _load
    from nutmeg.decision.match_twins import zucai_rows
    from nutmeg.decision.s1_monthly import SAMPLES

    path = Path(samples or SAMPLES)
    views, index = _load(path, None)
    with open(path, encoding="utf-8") as fh:
        rows = [r for r in (json.loads(x) for x in fh if x.strip())
                if str(r.get("kickoff") or r.get("date") or "")[:10] >= date_from]
    drop = zucai_rows(rows, data_dir=data_dir)
    keep = {r["key"] for r in rows if r["key"] not in drop and "jczq" in (r.get("src") or [])}
    drop |= {index[r["match_id"]].key for r in rows if r["key"] in drop and r.get("match_id") in index}
    seen = {v.key for v in views}
    unpriced = [str(r.get("kickoff") or r["date"])[:10] for r in rows
                if r["key"] in keep and r["key"] not in seen and r.get("match_id") not in index
                and (r.get("research") or {}).get("prospective")]
    return [v for v in views if v.key in keep and v.key not in drop], unpriced
