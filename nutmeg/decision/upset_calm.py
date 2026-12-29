# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F32「翻车面『放心』档：热门真的比别的场少翻车吗」（Jun 2026-12-29「1,442 场，到期 2027-12-31」「照常计」
「读研究原件」）。

登记原文只有一份：`experiments/registry/F32.json`（页面的「登记原文」也从那里读）。`rsi grade --exp F32` → 本模块
`grade_f32`，读样本表视图；满门槛前只报场数，不写 grade。

计数口径（登记后、读数前不改）：
- 样本表视图（`match_prospective.load`，与 F27 同一份）里：研究落盘早于开球、有赛果、热门按比例去水 ≥45%、平局不是最大面。
  足彩与竞彩深研场都算，同一场只算一次。档位＝`upset_tier.tier`（分法版本钉死）。
- 洞在哪一方读研究原件，终审改判不改档位。
- 主读数＝「放心」档的（实际翻车 − 市场预期）减其余有档的场（警报与不亮）的同一读数，每 100 场；负数＝放心的场更少翻车。
  翻车＝热门没赢；市场预期＝1 − 修正去水的热门价。「判不了」两边都不进，只报场数。
- 按开球先后，放心＋警报＋不亮首次满门槛就读那一批，只读一次。满之前只给场数（`progress`）。
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from functools import lru_cache
from html import escape as e
from pathlib import Path

from nutmeg.decision import upset_tier as ut
from nutmeg.decision.match_prospective import Z95, _base

EXP_ID = "F32"
DATE_FROM = "2027-01-01"
"""北京时间开球日起点（Jun 2026-12-29）；冬歇的场照常计（同日「照常计」）。"""
N_MIN = 1442
"""第一次读数门槛（有档可判的场数；Jun 2026-12-29「1,442 场，到期 2027-12-31」）。"""
PAGE_FROM = 26191
"""分析包页尾「前瞻实验」一节从这一期起加这一栏。"""
REGISTRY = Path(__file__).resolve().parents[2] / "experiments" / "registry" / "F32.json"
PIN_TIER = "A6/B2-v1"
PIN_VIEW = "v4"
READABLE = (ut.CALM, ut.ALERT, ut.DARK)


def _pin() -> None:
    from nutmeg.decision.s1_situations import VIEW_VERSION

    if ut.VERSION != PIN_TIER or VIEW_VERSION != PIN_VIEW:
        raise ValueError(f"口径变了（三档 {ut.VERSION} / 标签 {VIEW_VERSION}，登记时 {PIN_TIER} / {PIN_VIEW}）：改认法走 rsi amend")


def rows(views: Sequence, *, date_from: str = DATE_FROM, date_to: str | None = None) -> list[dict]:
    """在范围内的场，带档位（含「判不了」），按开球先后排。"""
    from nutmeg.decision.s1_situations import situations

    _pin()
    out = []
    for v in views:
        b = _base(v)
        if b is None or b["day"] < date_from or (date_to and b["day"] > date_to) or b["p_prop"] < ut.FAV_MIN:
            continue
        rel = ((v.research or {}).get("hole") or {}).get("rel")
        b["tier"] = ut.tier(situations(v), rel if rel in ut.HOLE_CN else None)
        out.append(b)
    return sorted(out, key=lambda r: (r["kickoff"], r["key"]))


def upset(rs: Sequence[dict]) -> dict:
    """一组场的翻车「实际 − 市场预期」，每 100 场，正态近似 95% 区间。"""
    n = len(rs)
    if not n:
        return {"n": 0, "upset": 0, "expected": 0.0, "metric_pp": None, "ci_low_pp": None, "ci_high_pp": None, "se2": None}
    hit, exp = sum(1 - r["won"] for r in rs), sum(1 - r["market"] for r in rs)
    se2 = sum(r["market"] * (1 - r["market"]) for r in rs) / n ** 2 * 1e4
    m, h = (hit - exp) / n * 100, Z95 * math.sqrt(se2)
    return {"n": n, "upset": hit, "expected": exp, "metric_pp": m, "ci_low_pp": m - h, "ci_high_pp": m + h, "se2": se2}


def gap(a: Sequence[dict], b: Sequence[dict]) -> dict | None:
    """a 组减 b 组；任一组没有场 → None。"""
    x, y = upset(a), upset(b)
    if not x["n"] or not y["n"]:
        return None
    m, h = x["metric_pp"] - y["metric_pp"], Z95 * math.sqrt(x["se2"] + y["se2"])
    return {"metric_pp": m, "ci_low_pp": m - h, "ci_high_pp": m + h}


def progress(rs: Sequence[dict], *, n_min: int = N_MIN) -> dict:
    """满门槛前只许看这个：场数，不碰开出数。"""
    n = {t: sum(r["tier"] == t for r in rs) for t in (*READABLE, ut.GAP)}
    done = sum(n[t] for t in READABLE)
    return {"n": done, "gate": n_min, "left": max(0, n_min - done), "tiers": n}


def reading(rs: Sequence[dict], *, n_min: int = N_MIN) -> dict:
    """满门槛 → 前 `n_min` 场的读数；没满 → `crossed=False`、只有进度，不给任何开出数。"""
    out = {"exp": EXP_ID, **progress(rs, n_min=n_min)}
    readable = [r for r in rs if r["tier"] in READABLE]
    if len(readable) < n_min:
        return {**out, "crossed": False}
    take = readable[:n_min]
    by = {t: [r for r in take if r["tier"] == t] for t in READABLE}
    main = gap(by[ut.CALM], by[ut.ALERT] + by[ut.DARK])
    verdict = ("看不出" if main is None else "成立" if main["ci_high_pp"] <= 0
               else "方向反了" if main["ci_low_pp"] > 0 else "看不出")
    return {**out, "crossed": True, "n_read": n_min, "keys": [r["key"] for r in take], "cutoff": take[-1]["kickoff"],
            "main": main, "verdict": verdict, "groups": {t: upset(g) for t, g in by.items()},
            "side": {"警报减其余": gap(by[ut.ALERT], by[ut.CALM] + by[ut.DARK]),
                     "放心减不亮": gap(by[ut.CALM], by[ut.DARK])}}


def grade_f32(views: Sequence, *, window: dict, falsifier: dict, today: str):
    """(GradeResult | None, 进度文字)。没满门槛且没到期 → None（不写 grade、不显示开出数）；到期没满 → 用已有的场写一份，
    内核按不满门槛判到期。"""
    from nutmeg.decision.rsi_grading import GradeResult

    n_min, date_to = int(falsifier["n_min"]), str(window["date_to"])
    rs = rows(views, date_from=str(window["date_from"]), date_to=date_to)
    r = reading(rs, n_min=n_min)
    if not r["crossed"] and today <= date_to:
        return None, f"{EXP_ID} [prospective] {progress_text(r)}，不写 grade、不显示开出数；{date_to} 到期"
    if not r["crossed"]:
        r = {**reading(rs, n_min=max(1, r["n"])), "gate": n_min}
    take = [x for x in rs if x["key"] in set(r.get("keys") or [])]
    main = r.get("main") or {"metric_pp": 0.0, "ci_low_pp": -100.0, "ci_high_pp": 100.0}   # 有一组没场：读不出，不判方向
    raw = json.dumps([[x["key"], x["kickoff"], x["tier"], x["won"], round(x["market"], 6)] for x in take], ensure_ascii=False)
    note = f"{EXP_ID} 读数（前 {len(take)} 场有档可判的场）；并排只作参照：" + "；".join(
        f"{k} {v['metric_pp']:+.1f} [{v['ci_low_pp']:+.1f}, {v['ci_high_pp']:+.1f}]"
        for k, v in [*(r.get("groups") or {}).items(), *(r.get("side") or {}).items()] if v and v["metric_pp"] is not None)
    return GradeResult(stratum="pooled", n_cum=len(take), metric_value_pp=main["metric_pp"], ci_low_pp=main["ci_low_pp"],
                       ci_high_pp=main["ci_high_pp"], cost_axis_pp=None,
                       as_of_policy="research_before_kickoff+result(decision-samples-v1)",
                       inputs_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                       computed_by="nutmeg.decision.upset_calm.reading", selected_keys=tuple(x["key"] for x in take)), note


def progress_text(g: dict) -> str:
    return f"满门槛前只看进度：有档可判 {g['n']}/{g['gate']} 场（判不了 {g['tiers'][ut.GAP]} 场不计）"


# ---------- 页尾「前瞻实验」一栏 ----------

def page_progress(issue, before: str | None) -> dict | None:
    """页面用的进度（只有场数），只数 `before`（停售日）之前开球的场；旧期或样本表读不到 → None。"""
    from nutmeg.decision.s1_monthly import SAMPLES

    if not shows(issue):
        return None
    try:
        got = _table_rows(SAMPLES.stat().st_mtime_ns)
    except (OSError, ValueError):
        return None
    return progress([r for r in got if not before or r["day"] < str(before)[:10]])


@lru_cache(maxsize=1)
def _table_rows(_mtime: int) -> list[dict]:
    """样本表里在范围内的场；同一份表一个进程只读一次。"""
    from nutmeg.decision.match_prospective import load

    return rows(load())


def shows(issue) -> bool:
    return str(issue).isdigit() and int(str(issue)) >= PAGE_FROM


def page_column(issue, g: dict | None) -> str:
    """分析包页尾这一条的一栏，只写场数，不写开出数。`PAGE_FROM` 以前的期 → ""。"""
    if not shows(issue):
        return ""
    if g is None:
        body = '<p class="sub">样本表读不到，进度这一期写缺。</p>'
    else:
        state = "已满门槛，等复盘读数" if g["left"] == 0 else f"还差 {g['left']} 场"
        body = (f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} 场｜{state}</p>'
                f'<p class="sub">{DATE_FROM} 开球起，热门 ≥45%、有档可判的场；足彩与竞彩深研场都算。判不了 {g["tiers"][ut.GAP]} 场（不补）。'
                "三档照旧只排阅读顺序，读数前不拿累计结果当改格理由。</p>")
    try:
        doc = json.loads(REGISTRY.read_text(encoding="utf-8"))
        text = "".join(f"<dt>{k}</dt><dd>{e(str(doc[f]))}</dd>" for k, f in
                       (("假设", "claim"), ("来历与门槛", "mechanism"), ("怎么计、怎么判", "stop_rule")))
    except (OSError, ValueError, KeyError):
        text = "<dt>登记原文</dt><dd>原件读不到</dd>"
    return (f'<div class="lab-col"><h3>「放心」档的热门，真的比别的场少翻车吗</h3>{body}'
            f'<details class="sec"><summary>登记原文</summary><dl>{text}</dl></details></div>')
