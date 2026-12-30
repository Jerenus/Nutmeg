# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F36「弱方赢球路径写薄或无的场，弱方赢得比价少吗」（竞彩；Jun 2026-12-30「中间档：396 场、289 场」「照常计」）。

登记原文只有一份：`experiments/registry/F36.json`。`rsi grade --exp F36` → 本模块 `grade_f36`。问法照 F31，数的是足彩之外的
竞彩场，尺子固定一版（`jczq_final.RULER_VERSION`），两条分开读、不合并。

计数口径（登记后、读数前不改）：
- 范围同 F35：样本表里上过竞彩板、不是足彩同场的场（每次计数按当时的结果重剔），研究落盘早于开球。
- 终审文件 `jfinal-<场次>.json` 早于开球 5 分钟写完、合契约、是这一版尺子；`win_path` 写「薄」或「无」。平局最大的不计。
- 弱方 90 分钟赢了记 1，否则 0；市场预期＝终审文件里冻结的弱方胜去水概率，不重取。
- 主读数＝（弱方赢的场数 − 市场预期之和）÷ 场数 × 100；负数＝比价少赢。
- 按开球先后首次满门槛就读那一批，只读一次。满之前只给场数（`progress`），拿不到对错。
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from pathlib import Path

from nutmeg.decision import jczq_final as jf
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.jczq_alt_watch import excess
from nutmeg.decision.match_prospective import Z95

EXP_ID = "F36"
DATE_FROM = "2027-01-04"
"""北京时间开球日起点；冬歇的场照常计（Jun 2026-12-30「照常计」）。"""
N_MIN = 289
"""第一次读数门槛（路径写薄或无、已有赛果的场数；Jun 2026-12-30「中间档：396 场、289 场」）。"""
THIN = ("薄", "无")
GAPS = ("没研究", "写晚了", "字段缺", "没价", "超上限", "额度闸", "会话失败", "没起会话", "尺子不同")


def _where(v, doc: dict | None, why: str | None) -> tuple[str, dict | None]:
    """这一场落在哪一格：缺因 / 平局最大 / 数得上（带行；赛果没出的 `hit` 是 None）。"""
    if not (v.research or {}).get("prospective"):
        return "没研究", None
    if doc is None:
        return why if why in GAPS else "没起会话", None
    if bad := jf.frozen_error(doc):
        return bad, None
    kickoff = parse_bj(v.kickoff)
    if kickoff is not None and parse_bj(doc["written_at"]) > kickoff - jf.FREEZE:
        return "写晚了", None                       # 开球改早了：按最后的开球时刻再核一次
    price, read = doc["price"], doc["read"]
    if price["draw_top"]:
        return "平局最大", None
    dog, fav = price["dog"], price["fav"]
    side = {"主": "3", "客": "0"}.get(read["hole_side"])
    ours, theirs = read["face"], doc["machine"]["price_face"]
    return "写成", {
        "key": v.key, "kickoff": v.kickoff or v.day, "path": read["win_path"], "p": float(price["dog_p"]),
        "hit": None if v.face is None else int(v.face == dog), "model": doc["model"], "consistency": read["consistency"],
        "hole_fav": side == fav or read["hole_side"] == "两边",
        "face_diff": None if v.face is None or ours == theirs else int(v.face in ours) - int(v.face in theirs)}


def collect(views: Sequence, finals: dict[str, dict], why: dict[str, str], *, date_from: str = DATE_FROM,
            date_to: str | None = None, unpriced: Sequence[str] = ()) -> dict:
    """足彩之外的竞彩视图 + 终审文件 → {"rows": 写成的场（按开球先后）, "cells": 各格场数}。

    `finals`、`why` 的键是视图的 `key`：终审文件；没有文件时记过的缺因。`unpriced`：进不了视图的场的开球日，记「没价」。"""
    rows = []
    lost = sum(date_from <= d <= (date_to or d) for d in unpriced)
    cells = {"没价": lost} if lost else {}
    for v in views:
        if not v.day or v.day < date_from or (date_to and v.day > date_to):
            continue
        cell, row = _where(v, finals.get(v.key), why.get(v.key))
        cells[cell] = cells.get(cell, 0) + 1
        if row:
            rows.append(row)
    return {"rows": sorted(rows, key=lambda r: (r["kickoff"], r["key"])), "cells": cells}


def _main(got: dict) -> list[dict]:
    return [r for r in got["rows"] if r["path"] in THIN and r["hit"] is not None]


def progress(got: dict, *, n_min: int = N_MIN) -> dict:
    """满门槛前只许看这个：场数，不碰开出数。"""
    n, c = len(_main(got)), got["cells"]
    return {"n": n, "gate": n_min, "left": max(0, n_min - n), "written": len(got["rows"]),
            "waiting": sum(r["path"] in THIN and r["hit"] is None for r in got["rows"]),
            "draw_top": c.get("平局最大", 0), "gaps": {k: c[k] for k in GAPS if c.get(k)}}


def _gap(a: dict, b: dict) -> dict | None:
    """两组读数之差（a − b），两组互不重叠。"""
    if not a["n"] or not b["n"]:
        return None
    m = a["metric_pp"] - b["metric_pp"]
    h = math.hypot(a["ci_high_pp"] - a["metric_pp"], b["ci_high_pp"] - b["metric_pp"])
    return {"n": a["n"] + b["n"], "metric_pp": m, "ci_low_pp": m - h, "ci_high_pp": m + h}


def _faces(rows: list[dict]) -> dict:
    """终审定稿面比「按价取同样多的面」多中几场，每 100 场；只算两边不同的场，按逐场差的样本方差取区间。"""
    d = [r["face_diff"] for r in rows if r["face_diff"] is not None]
    n = len(d)
    if n < 2:
        return {"n": n, "metric_pp": None, "ci_low_pp": None, "ci_high_pp": None}
    m = sum(d) / n
    h = Z95 * math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n)
    return {"n": n, "metric_pp": m * 100, "ci_low_pp": (m - h) * 100, "ci_high_pp": (m + h) * 100}


def reading(got: dict, *, n_min: int = N_MIN) -> dict:
    """满门槛 → 前 `n_min` 场的读数；没满 → `crossed=False`、只有进度，不给任何开出数。"""
    out = {"exp": EXP_ID, **progress(got, n_min=n_min)}
    take = _main(got)[:n_min]
    if len(take) < n_min:
        return {**out, "crossed": False}
    main = excess(take)
    verdict = "成立" if main["ci_high_pp"] <= 0 else "方向反了" if main["ci_low_pp"] > 0 else "看不出"
    last = (take[-1]["kickoff"], take[-1]["key"])                     # 并排的场只到主读数最后一场为止
    seen = [r for r in got["rows"] if r["hit"] is not None and (r["kickoff"], r["key"]) <= last]
    tiers = {t: excess([r for r in seen if r["path"] == t]) for t in jf.PATHS}
    side = {**{f"路径{t}": x for t, x in tiers.items()}, "「有」减「薄与无」": _gap(tiers["有"], main),
            **{f"模型 {m}": excess([r for r in take if r["model"] == m]) for m in sorted({r["model"] for r in take})},
            "洞在热门": excess([r for r in take if r["hole_fav"]]), "洞不在热门": excess([r for r in take if not r["hole_fav"]]),
            **{f"条件五{c}": excess([r for r in take if r["consistency"] == c]) for c in jf.CONSISTENCY},
            "定稿面减按价面（只算不同的场）": _faces(seen)}
    return {**out, "crossed": True, "n_read": len(take), "keys": [r["key"] for r in take], "main": main, "verdict": verdict, "side": side}


def progress_text(p: dict) -> str:
    gaps = "、".join(f"{k} {v}" for k, v in p["gaps"].items()) or "无"
    return (f"满门槛前只看进度：路径薄或无、已有赛果 {p['n']}/{p['gate']} 场（终审写成 {p['written']} 场，等赛果 {p['waiting']}；"
            f"平局最大不计 {p['draw_top']}；缺：{gaps}）")


def grade_f36(views: Sequence, *, finals: dict[str, dict], why: dict[str, str], window: dict, falsifier: dict, today: str,
              unpriced: Sequence[str] = ()):
    """(GradeResult | None, 进度文字)。没满门槛且没到期 → None（不写 grade、不显示开出数）；到期没满 → 用已有的场写一份，
    内核按不满门槛判到期。"""
    from nutmeg.decision.rsi_grading import GradeResult

    n_min, date_to = int(falsifier["n_min"]), str(window["date_to"])
    got = collect(views, finals, why, date_from=str(window["date_from"]), date_to=date_to, unpriced=unpriced)
    r = reading(got, n_min=n_min)
    if not r["crossed"] and today <= date_to:
        return None, f"{EXP_ID} [prospective] {progress_text(r)}，不写 grade、不显示开出数；{date_to} 到期"
    take = _main(got)[:n_min]
    main = excess(take) if take else {"metric_pp": 0.0, "ci_low_pp": -100.0, "ci_high_pp": 100.0}
    raw = json.dumps([[x["key"], x["kickoff"], x["path"], x["hit"], round(x["p"], 6)] for x in take], ensure_ascii=False)
    note = f"{EXP_ID} 读数（前 {len(take)} 场路径薄或无的场）；并排只作参照：" + "；".join(
        f"{k} n={v['n']} {v['metric_pp']:+.1f} [{v['ci_low_pp']:+.1f}, {v['ci_high_pp']:+.1f}]"
        for k, v in (r.get("side") or {}).items() if v and v["metric_pp"] is not None)
    return GradeResult(stratum="jczq", n_cum=len(take), metric_value_pp=main["metric_pp"], ci_low_pp=main["ci_low_pp"],
                       ci_high_pp=main["ci_high_pp"], cost_axis_pp=None,
                       as_of_policy="jfinal_before_kickoff+result(decision-samples-v1)",
                       inputs_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                       computed_by="nutmeg.decision.jczq_path_watch.reading", selected_keys=tuple(x["key"] for x in take)), note


def load(data_dir: Path, samples: Path | None = None, *, date_from: str = DATE_FROM) -> dict:
    """{views, unpriced, finals, why}：范围同 F35（`jczq_alt_watch.load`）；终审文件和记过的缺因按 match_id 接到视图上。
    同一场挂了两天、写了两份的，取先写的那份。"""
    from nutmeg.decision import jczq_alt_watch, jczq_final_pack
    from nutmeg.decision.files import read_json
    from nutmeg.decision.match_prospective import _load
    from nutmeg.decision.s1_monthly import SAMPLES

    path = Path(samples or SAMPLES)
    views, unpriced = jczq_alt_watch.load(data_dir, path, date_from=date_from)
    _, index = _load(path, None)
    finals, why = {}, {}
    for folder in sorted((Path(data_dir) / "jczq" / "daily").glob("????-??-??")):
        if folder.name < _back(date_from):
            continue
        for file in sorted(folder.glob("jfinal-[!r]*.json")):
            doc = read_json(file, {}) or {}
            view = index.get(doc.get("match_id"))
            if view and (view.key not in finals or str(doc.get("written_at")) < str(finals[view.key].get("written_at"))):
                finals[view.key] = doc
        lost = jczq_final_pack.missed(folder)
        legs = (read_json(folder / "jczq-legs-base.json", {}) or {}).get("legs") or {} if lost else {}
        for code, reason in lost.items():
            view = index.get((legs.get(code) or {}).get("match_id"))
            if view:
                why[view.key] = reason
    return {"views": views, "unpriced": unpriced, "finals": finals, "why": why}


def _back(date_from: str) -> str:
    """起算日前三天的目录也看：同一场可能提前几天上板。"""
    from datetime import date, timedelta

    return (date.fromisoformat(date_from) - timedelta(days=3)).isoformat()
