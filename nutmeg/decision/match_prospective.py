"""按场计的前瞻实验 F27 / F28（2026-12-21 Jun「登记」）：读样本表视图，口径冻结在这里。

两条都只记数与展示，出口全 none；读数前不许被引用成任何票面（定稿、人裁清单、推荐票、许可、
默认动作）的理由。认法、市场价来源、门槛读数前都不改（改＝`rsi amend` / 新 epoch）。

- **F27 核心警示 ≥3**：热门按比例去水 ≥57%（`s1_hot.is_hot`，档位线 b 及以上，h1 同口径），
  四条核心警示（`s1_hot.CORE`：翻车两步成立、洞在热门 3 级、锚方 fail、否决项预警 ≥2）亮 ≥3 条
  （`s1_hot.buckets` 严格读法：信号缺不当 0 条，已亮 ≥3 照记「≥3」）。主读数＝≥3 组热门胜
  「实际 − 市场」（每 100 场），市场＝修正去水的热门价。按开球先后累计，序贯三看
  （看点 25 / 50 / 75 场，第 k 看只用按开球排序的前 k×25 场），满看点才写 grade。
- **F28 国家队热门被低估**：2027-03 国家队窗口（FIFA 2027-03-22 至 03-30，北京时间开球日
  03-22 至 03-31）里国家队比赛（局面标签 `national`），热门按比例去水 ≥45%（平局最大的不计）。
  窗口结束（北京时间 04-01 起）才读，只读一次。

两条共用：只认研究前瞻（`research.prospective`：研究落盘早于开球）、有赛果的场；同一场在样本表
挂了几次按 `s1_monthly.load_views` 去重。市场价：样本表 `price_read_time.fair`（读判时的比例去水价）
优先，没有再退 `price_sporttery.fair`（体彩 HAD 比例去水），都没有不计；再经 `tier_edge.corrected`
（平局不动、主客带指数 1.09）得修正去水价。热门＝比例去水三面最大的面。
区间：正态近似，读数 ± 1.959964 × √Σp(1−p) ÷ n × 100（p＝各场市场给的热门胜率）。

标签读法钉在 `VIEW_VERSION`（v3）与 `s1_hot.TABLE_VERSION`（h1）：这两处升版本而本文件没跟着改时，
结账直接报错，不静默换认法。v4（2026-12-21）只改赛事类型认法：F27 读的热门判定与四条核心警示不读它
（翻车两步认上一场类型钉 v3，`fatigue_upset.PREV_KIND_RULES`），F28 的国家队按 v3 认法现算，所以 v4
放行（`COMPAT_VIEWS`；`tests/decision/test_competition_kind_v4.py` 逐场核过）。
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence

PIN_VIEW = "v3"
COMPAT_VIEWS = ("v3", "v4")      # 与 v3 在 F27 / F28 读的东西上逐场相同的视图版本
PIN_TABLE = "h1"
Z95 = 1.959964

F27 = {"exp_id": "F27", "date_from": "2026-12-22", "n_min": 75, "looks": 3,
       "date_to": "2027-09-30", "unit": "场（≥3 组）"}
"""F27：只计 2026-12-22（北京时间开球日）起的场——登记在 12-21，12-21 当天的场在登记前后都有，
干脆从次日起算；12-15 至 12-21 已经看过的场只作背景、不计。门槛 75 场（真实差 −15 个点、
双侧 5%、功效 80%）；到期 2027-09-30：按每周约 2.8 场约 27 周满（2027-06 底），按每周 2 场约
38 周（2027-09 中），到期日留到 9 月底。"""

F28 = {"exp_id": "F28", "date_from": "2027-03-22", "window_to": "2027-03-31",
       "read_from": "2027-04-01", "n_min": 25, "date_to": "2027-04-30", "unit": "场"}
"""F28：FIFA 2027-03 窗口（03-22 至 03-30，当地）；北京时间开球日到 03-31（美洲 30 日晚场）。
少于 25 场记「看不出」（到期 expired）；04-30 到期给赛果与样本表重建留一个月。"""


def _pin() -> None:
    from nutmeg.decision.s1_hot import TABLE_VERSION
    from nutmeg.decision.s1_situations import VIEW_VERSION

    if VIEW_VERSION not in COMPAT_VIEWS or TABLE_VERSION != PIN_TABLE:
        raise ValueError(f"标签口径变了（视图 {VIEW_VERSION} / 判单表 {TABLE_VERSION}，登记时 "
                         f"{PIN_VIEW} / {PIN_TABLE}）：F27 / F28 认法冻结，改认法走 rsi amend")


def _base(v) -> dict | None:
    """研究前瞻、有赛果、热门不是平局的视图 → 场的公共字段；否则 None。"""
    if not (v.research or {}).get("prospective") or v.face is None or not v.day:
        return None
    fav = v.fav
    if fav == "1":
        return None
    return {"key": v.key, "day": v.day, "kickoff": v.kickoff or v.day, "fav": fav,
            "p_prop": float(v.fair[fav]), "market": float(v.fair_c[fav]),
            "won": int(v.face == fav), "src": v.price_src}


def f27_rows(views: Sequence, *, date_from: str = F27["date_from"],
             date_to: str | None = None) -> list[dict]:
    """F27 的场（≥57% 热门，带核心警示分组），按开球先后排。"""
    from nutmeg.decision.s1_hot import buckets, is_hot
    from nutmeg.decision.s1_situations import situations

    _pin()
    out = []
    for v in views:
        b = _base(v)
        if b is None or b["day"] < date_from or (date_to and b["day"] > date_to):
            continue
        if not is_hot(v.fair, v.fav):
            continue
        b["group"] = buckets(situations(v))[0]
        out.append(b)
    return sorted(out, key=lambda r: (r["kickoff"], r["key"]))


def f28_rows(views: Sequence, *, date_from: str = F28["date_from"],
             window_to: str = F28["window_to"], pending: list | None = None) -> list[dict]:
    """F28 的场（窗口里国家队比赛、比例去水热门 ≥45%），按开球先后排。`pending` 给了就把
    窗口里同口径、研究前瞻但还没有赛果的场的键放进去（赛果没齐不读）。"""
    from nutmeg.decision.s1_situations import competition_kind

    _pin()
    out = []
    for v in views:
        if not v.day or not (date_from <= v.day <= window_to) or v.fav == "1":
            continue
        if v.fair[v.fav] < 0.45 or competition_kind(v.competition, rules=PIN_VIEW) != "national":
            continue
        b = _base(v)
        if b is None:
            if pending is not None and (v.research or {}).get("prospective") and v.face is None:
                pending.append(v.key)
            continue
        out.append(b)
    return sorted(out, key=lambda r: (r["kickoff"], r["key"]))


def excess(rows: Sequence[dict]) -> dict:
    """热门胜「实际 − 市场」：每 100 场，正态近似区间。"""
    n = len(rows)
    if not n:
        return {"n": 0, "won": 0, "expected": 0.0, "metric_pp": 0.0, "ci_low_pp": 0.0,
                "ci_high_pp": 0.0}
    won = sum(r["won"] for r in rows)
    exp = sum(r["market"] for r in rows)
    var = sum(r["market"] * (1 - r["market"]) for r in rows)
    m = (won - exp) / n * 100
    h = Z95 * math.sqrt(var) / n * 100
    return {"n": n, "won": won, "expected": round(exp, 4), "metric_pp": m,
            "ci_low_pp": m - h, "ci_high_pp": m + h}


def look_points(n_min: int, looks: int) -> list[int]:
    """与内核 `rsi_actions.look_points` 同一算法（25 / 50 / 75）。"""
    return [max(1, round(n_min * k / looks)) for k in range(1, looks)] + [n_min]


def f27_reading(rows: Sequence[dict], *, n_min: int = F27["n_min"],
                looks: int = F27["looks"]) -> dict:
    """到了哪一看就读那一看：主组取按开球排序的前「看点」场；并排 0 / 1 / 2 条组取同一截止
    开球时刻之前的场（只作参照）。没到第一看 → look=0、只给进度。"""
    main = [r for r in rows if r["group"] == "core3"]
    reached = [p for p in look_points(n_min, looks) if len(main) >= p]
    out = {"n_total": len(main), "look": len(reached), "points": look_points(n_min, looks)}
    if not reached:
        return out
    take = main[:reached[-1]]
    cut = take[-1]["kickoff"]
    out.update(excess(take), keys=[r["key"] for r in take], cutoff=cut,
               side={g: excess([r for r in rows if r["group"] == g and r["kickoff"] <= cut])
                     for g in ("core0", "core1", "core2")})
    return out


def f27_progress(views: Sequence) -> str | None:
    """展示层用的 F27 进度一句（只数 ≥3 组场数，不碰开出）；标签版本对不上就 None。"""
    try:
        rows = f27_rows(views, date_to=str(F27["date_to"]))
    except ValueError:
        return None
    r = f27_reading(rows)
    nxt = next((p for p in r["points"] if p > r["n_total"]), None)
    head = f"≥3 组 {r['n_total']}/{nxt or r['points'][-1]} 场"
    return head if r["look"] == 0 else f"{head}，已过第 {r['look']} 看（读数只看 rsi grade）"


def _grade(exp: str, r: dict, keys: list[str], rows: Sequence[dict], stratum: str):
    from nutmeg.decision.rsi_grading import GradeResult

    raw = json.dumps([[x["key"], x["kickoff"], x["won"], round(x["market"], 6)]
                      for x in rows if x["key"] in set(keys)], ensure_ascii=False)
    return GradeResult(stratum=stratum, n_cum=r["n"], metric_value_pp=r["metric_pp"],
                       ci_low_pp=r["ci_low_pp"], ci_high_pp=r["ci_high_pp"], cost_axis_pp=None,
                       as_of_policy="research_before_kickoff+result(decision-samples-v1)",
                       inputs_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                       computed_by=f"nutmeg.decision.match_prospective.{exp.lower()}_reading",
                       selected_keys=tuple(keys))


def grade_f27(views: Sequence, *, window: dict, falsifier: dict, today: str):
    """(GradeResult | None, 进度文字)。没到看点且没到期 → None（不写 grade、不显示开出数）。"""
    rows = f27_rows(views, date_from=str(window["date_from"]), date_to=window.get("date_to"))
    r = f27_reading(rows, n_min=int(falsifier["n_min"]), looks=int(falsifier.get("looks", 3)))
    nxt = next((p for p in r["points"] if p > r["n_total"]), None)
    if r["look"] == 0 and today <= str(window["date_to"]):
        return None, (f"F27 [prospective] 看点前只看进度：≥3 组 {r['n_total']}/{r['points'][0]} 场"
                      f"（看点 {'/'.join(map(str, r['points']))}），不写 grade、不显示开出数；"
                      f"{window['date_to']} 到期")
    if r["look"] == 0:                    # 到期仍没到第一看：写一份 grade，判 expired
        main = [x for x in rows if x["group"] == "core3"]
        r = {**r, **excess(main), "keys": [x["key"] for x in main]}
    note = (f"F27 第 {r['look']} 看（≥3 组前 {r['n']} 场）；下一看点 {nxt or '—'}；并排只作参照："
            + "；".join(f"{g} n={s['n']} {s['metric_pp']:+.1f}pp" for g, s in
                       (r.get("side") or {}).items()))
    return _grade("F27", r, r["keys"], rows, "pooled"), note


def grade_f28(views: Sequence, *, window: dict, falsifier: dict, today: str):
    """窗口结束（北京时间 `read_from` 起）且窗口里的场赛果齐了才读，只读一次；之前只给进度。
    到期（`date_to`）时赛果仍没齐，就用已有赛果的场读。"""
    pending: list[str] = []
    rows = f28_rows(views, date_from=str(window["date_from"]),
                    window_to=str(window.get("window_to") or F28["window_to"]), pending=pending)
    read_from = str(window.get("read_from") or F28["read_from"])
    if today < read_from or (pending and today <= str(window["date_to"])):
        why = "窗口结束前" if today < read_from else f"赛果没齐（缺 {len(pending)} 场）"
        return None, (f"F28 [prospective] {why}只看进度：窗口里已有 {len(rows)} 场有赛果"
                      f"（读数门槛 {falsifier['n_min']} 场），不写 grade、不显示开出数；"
                      f"{read_from} 起读一次、{window['date_to']} 到期")
    r = excess(rows)
    return _grade("F28", r, [x["key"] for x in rows], rows, "pooled"), (
        f"F28 窗口读数（{len(rows)} 场；少于 {falsifier['n_min']} 场记看不出）")


def load(samples=None, scores=None) -> list:
    """样本表视图（`s1_monthly.load_views`，与系统一周报同一份）。"""
    return _load(samples, scores)[0]


def load_index(samples=None, scores=None) -> dict:
    """同一份视图的 match_id 索引：同场几行的 match_id 都指到留下的那个视图（F30 按它查赛果）。"""
    return _load(samples, scores)[1]


def _load(samples, scores):
    from pathlib import Path

    from nutmeg.decision.s1_monthly import SAMPLES, SCORES, load_views

    return load_views(Path(samples or SAMPLES), Path(scores or SCORES))


def today_bj() -> str:
    from datetime import datetime

    from nutmeg.decision.bj_time import BJ

    return datetime.now(BJ).date().isoformat()


