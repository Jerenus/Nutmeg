"""系统一工作版·每周重训、每周样本外读数、学习曲线、新旧口径并排（2026-12-15，Jun「四块都做」①②）。

- **周界**＝北京时间周一 00:00。每周一的定时作业用「本周一之前」的样本拟合 `models/s1-situ-<周一>/`
  （与月度同一个 `fit_and_save`，目录已存在就拒绝），再给上一周（上周一到本周日）出样本外读数：
  用上周一之前的样本拟合、给上一周打分，口径与月报（`s1_monthly.oos_month`）逐字相同。
- **学习曲线**（walk-forward）：每个历史周界只用它之前的样本拟合、给之后一周打分；逐周记训练场数
  与对市场的均方误差差，再按时间先后分三段汇总，并对「训练场数 → 误差差」做日簇自助斜率。
  两种读法都报：**现役规则**（折外没过 `s1_calib.GATE` 就照市场，此时修正为 0）与**拟合值**（照市场时
  也用拟合出来的常数与局面效应——回答「如果不退回市场，样本多了是否更准」）。
- **新旧口径**：同一批周界、同一批样本外场，v1 的 24 条标签 vs v2 全部标签，逐场配对差。
- **判单场景**（2026-12-17，`s1_hot`）：周报多两节——上一周 ≥57% 热门按核心警示条数 / 翻车两步分组的
  热门胜率对市场，与 ≥57% 热门影子版的样本外读数（并排现行全体版）。

只出读数，不进 belief、不改档位、许可与默认动作。读数文件只新增：`s1/weekly/<周一>/`（已存在就跳过）、
`s1/curve/<截至日>/`（已存在就拒绝）。
"""
# ruff: noqa: E501  （读数表与说明一行一句，不折行）
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from nutmeg.decision.bj_time import BJ
from nutmeg.decision.files import write_text_atomic
from nutmeg.decision.s1_calib import (
    FEATURES,
    GATE,
    MIN_ROWS,
    TARGETS,
    design,
    fit_arrays,
    rel_delta,
    training_rows,
)
from nutmeg.decision.s1_situations import FEATURES_V1, NAMES, MatchView

WEEK = 7
CURVE_SEGMENTS = 3        # 学习曲线按周界先后分几段汇总（没回测过的默认值）
CURVE_BOOT = 1000


def monday(day: str | date) -> str:
    """这一天所在周的周一（ISO 周，北京时间日期）。"""
    d = date.fromisoformat(str(day)[:10]) if not isinstance(day, date) else day
    return (d - timedelta(days=d.weekday())).isoformat()


def plus(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


@dataclass
class Scored:
    """一个目标在一个样本外窗口里的逐场读数。"""

    days: list[str]
    r: np.ndarray            # 残差（实际 − 基线）
    p: np.ndarray            # 现役规则的预测修正（照市场时为 0）
    p_raw: np.ndarray        # 拟合值（照市场时也用拟合常数与局面效应）
    mode: str
    lam: float
    n_train: int


def score_window(views: list[MatchView], start: str, end: str, *,
                 feats: tuple[str, ...] = FEATURES) -> dict[str, Scored | dict]:
    """用 `start` 之前开球的行拟合（与 `s1_calib.fit` 同一个 `fit_arrays`），给 [start, end) 打分。
    训练行不足 MIN_ROWS 或窗口里没有行 → {"skipped", n, n_train}。"""
    out: dict[str, Scored | dict] = {}
    for t in TARGETS:
        train = training_rows(views, t, cutoff=start)
        test = [(v, x) for v, x in training_rows(views, t, cutoff=end) if v.day >= start]
        if len(train) < MIN_ROWS or not test:
            out[t.id] = {"skipped": "样本不足", "n": len(test), "n_train": len(train)}
            continue
        res = fit_arrays(design([v for v, _ in train], feats), [x for _, x in train],
                         [v.day for v, _ in train], feats, boot=0)
        X = design([v for v, _ in test], feats)
        beta = np.array([res["beta"][f] for f in feats])
        beta_fit = np.array([res["beta_fit"][f] for f in feats])
        out[t.id] = Scored(days=[v.day for v, _ in test], r=np.array([x for _, x in test]),
                           p=res["b0"] + X @ beta, p_raw=res["b0_fit"] + X @ beta_fit,
                           mode=res["mode"], lam=res["lam"], n_train=len(train))
    return out


def _reading(sc: Scored) -> dict:
    d_mkt = (sc.r - sc.p) ** 2 - sc.r ** 2
    d_raw = (sc.r - sc.p_raw) ** 2 - sc.r ** 2
    return {"n": len(sc.r), "n_train": sc.n_train, "mode": sc.mode, "lam": sc.lam,
            "mean_resid": float(sc.r.mean()), "pred_mean": float(sc.p.mean()),
            "vs_market": rel_delta(d_mkt, sc.r ** 2, sc.days),
            "vs_market_raw": rel_delta(d_raw, sc.r ** 2, sc.days)}


def oos_week(views: list[MatchView], week: str) -> dict:
    """一周的样本外读数（`week`＝周一）：与月报同一口径，多报一栏「拟合值对市场」。"""
    got = score_window(views, week, plus(week, WEEK))
    names = {t.id: t.name for t in TARGETS}
    return {tid: ({"name": names[tid], **sc} if isinstance(sc, dict)
                  else {"name": names[tid], "kind": next(t.kind for t in TARGETS if t.id == tid),
                        **_reading(sc)})
            for tid, sc in got.items()}


def _rel(d: dict) -> str:
    return f"{d['rel_pct']:+.2f}% [{d['rel_ci'][0]:+.2f}, {d['rel_ci'][1]:+.2f}]"


MODE = {"market": "照市场", "intercept": "只校准常数", "situations": "局面修正"}


def render_week(week: str, oos: dict, model_note: str) -> str:
    lines = [f"# 系统一工作版 每周读数 {week} 起一周", "",
             f"样本外：用 {week} 之前开球的深研场拟合，给 {week} 到 {plus(week, WEEK - 1)} 打分；"
             "口径与月报相同。差＝修正后的均方误差相对市场的变化（%，负＝更准），区间按比赛日整簇自助。"
             "「拟合值」一栏是照市场时也启用拟合值的读法，只用来看样本涨了有没有更准，不是现役规则。", "",
             model_note, "",
             "| 目标 | n | 训练 n | 模式 | λ | 现役规则对市场 | 拟合值对市场 |",
             "|---|---|---|---|---|---|---|"]
    for t in TARGETS:
        r = oos.get(t.id) or {}
        if "vs_market" not in r:
            lines.append(f"| {t.name} | {r.get('n', 0)} | {r.get('n_train', 0)} | — | — | "
                         f"{r.get('skipped', '—')} | — |")
            continue
        lines.append(f"| {t.name} | {r['n']} | {r['n_train']} | {MODE[r['mode']]} | {r['lam']:g} | "
                     f"{_rel(r['vs_market'])} | {_rel(r['vs_market_raw'])} |")
    lines += ["", "一周几十场，单周读数的区间很宽；看样本多了是否更准读学习曲线（`s1/curve/`）。"]
    return "\n".join(lines) + "\n"


def weekly(data_dir: Path, *, week: str, views: list[MatchView], model_note: str = "",
           samples: str = "", fingerprint: str = "") -> dict:
    """写 `s1/weekly/<周一>/report.{md,json}`；目录已存在就跳过（不覆盖已有读数）。"""
    if monday(week) != week:
        raise ValueError(f"{week} 不是周一")
    out = Path(data_dir) / "s1" / "weekly" / week
    if out.exists():
        return {"dir": str(out), "skipped": "已存在"}
    from nutmeg.decision import s1_hot

    oos = oos_week(views, week)
    hot = s1_hot.week_section(views, week, plus(week, WEEK))     # 2026-12-17：判单场景表 + ≥57% 影子版
    report = {"week": week, "end": plus(week, WEEK - 1),
              "built_at": datetime.now(BJ).isoformat(timespec="seconds"),
              "samples": samples, "fingerprint": fingerprint, "oos": oos, "hot57": hot,
              "situation_names": NAMES}
    md = render_week(week, oos, model_note) + "\n" + "\n".join(s1_hot.render_week_section(hot)) + "\n"
    write_text_atomic(out / "report.json", json.dumps(report, ensure_ascii=False, indent=1))
    write_text_atomic(out / "report.md", md)
    return {"dir": str(out), "oos": oos}


# ---------------- 学习曲线 ----------------

def curve_weeks(views: list[MatchView], *, first: str | None = None,
                last_day: str | None = None) -> list[str]:
    """可回放的周界：从训练行（热门胜）第一次够 MIN_ROWS 的那个周一起，到最后一个整周结束
    不晚于最晚赛果日为止。"""
    t = TARGETS[0]
    rows = sorted(v.day for v, _ in training_rows(views, t))
    if len(rows) <= MIN_ROWS:
        return []
    start = plus(monday(rows[MIN_ROWS - 1]), WEEK)     # 第 MIN_ROWS 场所在周的下一个周一
    if first:
        start = max(start, monday(first))
    end = last_day or rows[-1]
    out = []
    w = start
    while plus(w, WEEK - 1) <= end:
        out.append(w)
        w = plus(w, WEEK)
    return out


def _cluster_boot(days: list[str], fn, B: int = CURVE_BOOT, seed: int = 11) -> tuple[float, float]:
    by: dict[str, list[int]] = {}
    for i, d in enumerate(days):
        by.setdefault(d, []).append(i)
    keys = sorted(by)
    rng = random.Random(seed)
    got = []
    for _ in range(B):
        idx = [i for d in (rng.choice(keys) for _ in keys) for i in by[d]]
        val = fn(np.array(idx))
        if val is not None and np.isfinite(val):
            got.append(float(val))
    if not got:
        return float("nan"), float("nan")
    got.sort()
    return got[int(0.025 * len(got))], got[max(0, int(0.975 * len(got)) - 1)]


def _pooled(rows: list[tuple]) -> dict:
    """[(day, r, p, p_raw, n_train)] → 现役规则与拟合值对市场的合计相对差（%）与日簇区间。"""
    days = [x[0] for x in rows]
    r = np.array([x[1] for x in rows])
    p = np.array([x[2] for x in rows])
    q = np.array([x[3] for x in rows])
    base = r ** 2
    d_live = (r - p) ** 2 - base
    d_raw = (r - q) ** 2 - base

    def rel(d):
        return lambda idx: d[idx].sum() / base[idx].sum() * 100 if base[idx].sum() > 0 else None
    return {"n": len(rows), "days": len(set(days)),
            "live_pct": float(d_live.sum() / base.sum() * 100),
            "live_ci": list(_cluster_boot(days, rel(d_live))),
            "raw_pct": float(d_raw.sum() / base.sum() * 100),
            "raw_ci": list(_cluster_boot(days, rel(d_raw)))}


def _slope(rows: list[tuple]) -> dict:
    """逐场「拟合值对市场的误差差」对训练场数（每百场）做最小二乘斜率，日簇自助区间。
    斜率 < 0＝训练样本越多、拟合值相对市场越准。"""
    days = [x[0] for x in rows]
    d = np.array([(x[1] - x[3]) ** 2 - x[1] ** 2 for x in rows])
    n = np.array([x[4] / 100 for x in rows], dtype=float)
    scale = float(np.mean([x[1] ** 2 for x in rows])) or 1.0

    def fit(idx):
        xs, ys = n[idx], d[idx]
        if xs.std() == 0:
            return None
        xc = xs - xs.mean()
        return float((xc * (ys - ys.mean())).sum() / (xc ** 2).sum()) / scale * 100
    point = fit(np.arange(len(rows)))
    return {"pct_per_100": point, "ci": list(_cluster_boot(days, fit))}


def learning_curve(views: list[MatchView], weeks: list[str], *,
                   feats: tuple[str, ...] = FEATURES) -> dict:
    """逐周界回放 → {weeks: [...逐周读数], rows: {目标: [(day, r, p, p_raw, n_train)]}}。"""
    per_week, rows = [], {t.id: [] for t in TARGETS}
    for w in weeks:
        got = score_window(views, w, plus(w, WEEK), feats=feats)
        item = {"week": w, "targets": {}}
        for tid, sc in got.items():
            if isinstance(sc, dict):
                item["targets"][tid] = sc
                continue
            base = float((sc.r ** 2).sum())
            item["targets"][tid] = {
                "n": len(sc.r), "n_train": sc.n_train, "mode": sc.mode, "lam": sc.lam,
                "live_pct": float((((sc.r - sc.p) ** 2) - sc.r ** 2).sum() / base * 100)
                if base else None,
                "raw_pct": float((((sc.r - sc.p_raw) ** 2) - sc.r ** 2).sum() / base * 100)
                if base else None}
            rows[tid] += [(d, float(a), float(b), float(c), sc.n_train)
                          for d, a, b, c in zip(sc.days, sc.r, sc.p, sc.p_raw, strict=True)]
        per_week.append(item)
    return {"weeks": per_week, "rows": rows}


def summarize_curve(curve: dict, weeks: list[str]) -> dict:
    """每个目标：全期合计、按周界先后分 CURVE_SEGMENTS 段的合计、训练场数斜率、各模式出现几周。"""
    out = {}
    k = max(1, CURVE_SEGMENTS)
    cuts = [weeks[i * len(weeks) // k] for i in range(k)] + ["9999"]
    for t in TARGETS:
        rows = curve["rows"][t.id]
        if len(rows) < 2 or not sum(x[1] ** 2 for x in rows):
            out[t.id] = {"name": t.name, "n": len(rows)}
            continue
        segs = []
        for a, b in zip(cuts, cuts[1:], strict=False):
            part = [x for x in rows if a <= x[0] < b]
            if len(part) >= 2 and sum(x[1] ** 2 for x in part):
                ntr = sorted({x[4] for x in part})
                segs.append({"from": a, "n_train": [ntr[0], ntr[-1]], **_pooled(part)})
        modes: dict[str, int] = {}
        for wk in curve["weeks"]:
            m = (wk["targets"].get(t.id) or {}).get("mode")
            if m:
                modes[m] = modes.get(m, 0) + 1
        out[t.id] = {"name": t.name, "all": _pooled(rows), "segments": segs,
                     "slope": _slope(rows), "modes": modes}
    return out


def paired_features(old: dict, new: dict) -> dict:
    """新旧口径同一批样本外场的逐场配对差（新 − 旧，均方误差，相对市场 %）：现役规则与拟合值两栏。"""
    out = {}
    for t in TARGETS:
        a, b = old["rows"][t.id], new["rows"][t.id]
        if len(a) != len(b) or len(a) < 2 or not sum(x[1] ** 2 for x in a):
            out[t.id] = {"name": t.name, "n": min(len(a), len(b))}
            continue
        days = [x[0] for x in a]
        r = np.array([x[1] for x in a])
        base = r ** 2
        res = {"name": t.name, "n": len(a)}
        for col, i in (("live", 2), ("raw", 3)):
            po = np.array([x[i] for x in a])
            pn = np.array([x[i] for x in b])
            d = (r - pn) ** 2 - (r - po) ** 2

            def rel(idx, d=d, base=base):
                return d[idx].sum() / base[idx].sum() * 100 if base[idx].sum() > 0 else None
            res[f"{col}_pct"] = float(d.sum() / base.sum() * 100)
            res[f"{col}_ci"] = list(_cluster_boot(days, rel))
        out[t.id] = res
    return out


def _ci(lo_hi) -> str:
    lo, hi = lo_hi
    return f"[{lo:+.2f}, {hi:+.2f}]"


def render_curve(asof: str, weeks: list[str], summary: dict, curve: dict, paired: dict | None,
                 note: str = "") -> str:
    lines = [f"# 系统一工作版 学习曲线（截至 {asof}）", "",
             f"步进式回放：{len(weeks)} 个周界（{weeks[0] if weeks else '—'} 到 "
             f"{weeks[-1] if weeks else '—'}），每个周界只用它之前开球的深研场拟合，给之后一周打分。"
             "差＝样本外均方误差相对市场的变化（%，负＝比市场准）；区间按比赛日整簇自助。"
             "「现役规则」折外没过现行门（95% 区间整体好于市场，Jun 2026-12-15）就照市场（修正为 0）；"
             "「拟合值」照市场时也用拟合值。",
             "", note, "", "## 逐周（热门胜 / 平局 / 盘口走向·热门；拟合值对市场 %）", "",
             "| 周一 | 训练 n | 本周 n | 热门胜 模式 · 拟合值 | 平局 模式 · 拟合值 | 走向·热门 模式 · 拟合值 |",
             "|---|---|---|---|---|---|"]

    def cell(wk, tid):
        g = wk["targets"].get(tid) or {}
        if "raw_pct" not in g or g["raw_pct"] is None:
            return "—"
        return f"{MODE[g['mode']]} · {g['raw_pct']:+.2f}"
    for wk in curve["weeks"]:
        fw = wk["targets"].get("fav_win") or {}
        lines.append(f"| {wk['week']} | {fw.get('n_train', '—')} | {fw.get('n', '—')} | "
                     f"{cell(wk, 'fav_win')} | {cell(wk, 'draw')} | {cell(wk, 'clv_fav')} |")
    lines += ["", "## 分段汇总与斜率", "",
              "| 目标 | 全期 n | 全期 现役规则 | 全期 拟合值 | 分段（训练 n → 拟合值） | 斜率（每多 100 场训练，拟合值误差差 %） | 各模式周数 |",
              "|---|---|---|---|---|---|---|"]
    for t in TARGETS:
        s = summary.get(t.id) or {}
        if "all" not in s:
            lines.append(f"| {t.name} | {s.get('n', 0)} | — | — | — | — | — |")
            continue
        a = s["all"]
        segs = "；".join(f"{g['n_train'][0]}–{g['n_train'][1]}：{g['raw_pct']:+.2f} {_ci(g['raw_ci'])}"
                        for g in s["segments"])
        sl = s["slope"]
        slope = "—" if sl["pct_per_100"] is None else f"{sl['pct_per_100']:+.2f} {_ci(sl['ci'])}"
        modes = "、".join(f"{MODE[m]} {c}" for m, c in s["modes"].items())
        lines.append(f"| {t.name} | {a['n']} | {a['live_pct']:+.2f} {_ci(a['live_ci'])} | "
                     f"{a['raw_pct']:+.2f} {_ci(a['raw_ci'])} | {segs} | {slope} | {modes} |")
    if paired:
        lines += ["", "## 新旧口径并排（同一批周界与样本外场；新＝v2 全部标签，旧＝v1 的 24 条）", "",
                  "差＝新 − 旧 的均方误差，相对市场（%，负＝加了新信号更准）。", "",
                  "| 目标 | n | 现役规则 新 − 旧 | 拟合值 新 − 旧 |", "|---|---|---|---|"]
        for t in TARGETS:
            p = paired.get(t.id) or {}
            if "live_pct" not in p:
                lines.append(f"| {t.name} | {p.get('n', 0)} | — | — |")
                continue
            lines.append(f"| {t.name} | {p['n']} | {p['live_pct']:+.3f} {_ci(p['live_ci'])} | "
                         f"{p['raw_pct']:+.3f} {_ci(p['raw_ci'])} |")
    return "\n".join(lines) + "\n"


def write_curve(data_dir: Path, *, asof: str, views: list[MatchView], weeks: list[str],
                compare: bool = True, note: str = "", name: str | None = None) -> dict:
    """学习曲线（+ 新旧口径并排）写 `s1/curve/<name 或 asof>/curve.{md,json}`；目录已存在就拒绝。
    `name` 只给同一截止日的补跑用（如 12-15 收紧门槛后的 `2026-12-14-ci95`），不覆盖原来那份。"""
    out = Path(data_dir) / "s1" / "curve" / (name or asof)
    if out.exists():
        raise FileExistsError(f"{out} 已存在（读数只新增不改）")
    new = learning_curve(views, weeks, feats=FEATURES)
    summary = summarize_curve(new, weeks)
    paired = None
    old_summary = None
    if compare:
        old = learning_curve(views, weeks, feats=FEATURES_V1)
        paired = paired_features(old, new)
        old_summary = summarize_curve(old, weeks)
    doc = {"asof": asof, "built_at": datetime.now(BJ).isoformat(timespec="seconds"),
           "weeks": weeks, "features": list(FEATURES), "features_v1": list(FEATURES_V1),
           "per_week": new["weeks"], "summary": summary, "summary_v1": old_summary,
           "paired_v2_minus_v1": paired, "segments": CURVE_SEGMENTS, "gate": GATE}
    write_text_atomic(out / "curve.json", json.dumps(doc, ensure_ascii=False, indent=1))
    write_text_atomic(out / "curve.md", render_curve(asof, weeks, summary, new, paired, note))
    return {"dir": str(out), **doc}
