"""系统一·按实际判单场景读（≥57% 热门）：判单场景读数表 + 只用 ≥57% 热门训练的影子版（2026-12-17 Jun）。

为什么：现役工作版（`s1_calib`）在全部深研场上按逐场误差拟合，我们只在 ≥57% 热门上判单；12-17 核到
警示信号在 ≥57% 热门里和赛果对得上，全体拟合却没学进去。这里两块，都是影子：

- **A 判单场景读数**（`TABLE_VERSION`，口径写死、不设可调阈值）：范围＝热门按比例去水价落在档位线
  b 线及以上（`tier_edge.tier_of` ∈ A/B/b，与分析包档位同一处实现）。分组：四条核心警示
  （`CORE`）亮 0 / 1 / 2 / ≥3 条，另列翻车两步成立 / 不成立。每组：场数、市场给的热门胜率
  （修正去水，与工作版基线同口径）、实际热门胜率、差。信号缺（None）不当 0 条：已亮 ≥3 条时结论不变照记
  「≥3」，否则单列「缺」；翻车两步是 None 也单列「缺」。每期对照记录从 `TABLE_FROM` 起带这张表
  （`s1_check`），周报带上一周的场（`s1_weekly`）。
- **F27 盲读**（2026-12-21 Jun「藏起来，只显示进度」）：F27（核心警示 ≥3，12-22 起开球）计数范围里的 ≥3 组场
  不进这张表的任何一行（翻车两步三行也不含，免得用合计减 0/1/2 组反推），只记场数（`f27` 键）；表下写一句
  F27 进度。到看点后读数只由 `nutmeg rsi grade --exp F27` 出，这里照旧不显示（不在展示层解封）。登记前开球的
  ≥3 组场照旧留在「≥3」行，标「登记前，背景，不计数」。周报与回放的「本周 实际 − 市场」同样不含这些场。
- **B ≥57% 影子版**（`fit_hot` / `walk_forward`）：只用 ≥57% 热门的训练行拟合「热门胜」，方法与工作版
  完全相同（`s1_calib.fit_arrays`：岭回归、按比赛日 5 折、配对一倍标准误选 λ、`GATE` 门）；特征＝工作版同一张
  标签表加一列「核心警示条数」（`COUNT`，12-17 定：不加这一列时 351 行上 λ 选到只拟合常数，局面全部收缩为 0；
  不加这一列的同法拟合并排记在 `without_count` 与回放里）。这四条是 12-17 在同一批比赛上挑出来的，
  截至 12-14 的折外与回放读数都带这个选择偏差，干净的读数只有往后的周报与每期对照。
  报两种读法：「带常数」（拟合的整体常数 + 局面）与「只留局面」（去掉整体常数：局面部分按训练均值中心化，
  训练行上平均修正为 0）；「只留局面」用同一条门单独判（它自己的折外对市场区间）。模型目录
  `models/s1-hot57-<截止日>/`——**不能**用 `s1-situ-` 前缀：`s1_monthly.latest_model` 会把最新的
  `s1-situ-*` 当每日局面卡用的模型。不进 belief、不改档位 / 许可 / 默认动作 / 票，页面不读它。
"""
# ruff: noqa: E501  （读数表与说明一行一句，不折行）
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from nutmeg.decision.bj_time import BJ
from nutmeg.decision.files import read_json, write_text_atomic
from nutmeg.decision.s1_calib import (
    FEATURES,
    FOLDS,
    GATE,
    INTERCEPT_LAM,
    MIN_ROWS,
    TARGET_BY_ID,
    _folds,
    design,
    fit_arrays,
    gate_passes,
    oof,
    rel_delta,
    ridge,
    situations_cached,
    training_rows,
)
from nutmeg.decision.s1_situations import VIEW_VERSION, MatchView
from nutmeg.decision.tier_edge import tier_of

# ---------------- A 判单场景读数 ----------------

HOT_TIERS = ("A", "B", "b")      # 可单选档：比例去水最大面 ≥ 档位线 b（`tier_edge.TIER_LINES`）
CORE = ("fatigue_two_step", "hole_gate3", "anchor_fail", "warn2")
TABLE_VERSION = "h1"             # 2026-12-17 写定；改口径另立版本，旧记录不重算
TABLE_FROM = "26185"             # 每期对照记录从这一期起带这张表（26180–26184 的记录不改写）
GROUPS = (("core0", "核心警示 0 条"), ("core1", "核心警示 1 条"), ("core2", "核心警示 2 条"),
          ("core3", "核心警示 ≥3 条"), ("core_na", "核心警示 缺"),
          ("two_yes", "翻车两步 成立"), ("two_no", "翻车两步 不成立"), ("two_na", "翻车两步 缺"))
TABLE_NOTE = ("范围：热门按比例去水价 ≥57%（档位线 b 及以上）。四条核心警示＝翻车两步成立、洞在热门 3 级、"
              "锚方 fail、否决项预警 ≥2。信号缺（None）不当 0 条：已亮 ≥3 条照记「≥3」，否则记「缺」。"
              "市场＝修正去水的热门价（工作版基线同口径）；差＝实际 − 市场（百分点）。")


def f27_from() -> str:
    """F27 计数起点（开球日，北京时间）；与原件同一处常量。"""
    from nutmeg.decision.match_prospective import F27

    return str(F27["date_from"])


def f27_blind(s: dict | None, day: str | None) -> bool:
    """F27 计数范围里的 ≥3 组场（登记后开球）：展示层不显示它的开出。"""
    return bool(day) and str(day)[:10] >= f27_from() and buckets(s)[0] == "core3"


F27_ROW = "核心警示 ≥3 条（登记前的场，背景，不计数）"


def f27_note(n_here: int, progress: str | None = None) -> str:
    """表下那一句：F27 计数场不进表、只显示进度（与 `rsi grade` 同一说法）。"""
    from nutmeg.decision.match_prospective import F27, look_points

    pts = look_points(int(F27["n_min"]), int(F27["looks"]))
    prog = f"F27 进度 {progress}" if progress else "F27 累计进度"
    return (f"F27 计数场（{f27_from()} 起开球的 ≥3 组）：本表 {n_here} 场，不进上面任何一行（翻车两步三行也不含），"
            f"看点前不显示开出。{prog}（看点 {'/'.join(map(str, pts))}）以 "
            "`nutmeg rsi grade --exp F27 --mode prospective` 为准；到看点后读数也只由 rsi grade 出，这里照旧不显示。")


def is_hot(fair: dict | None, fav: str | None) -> bool:
    """热门比例去水价落在 b 线及以上（与分析包档位同一处实现）。"""
    return bool(fair) and fav in (fair or {}) and tier_of(float(fair[fav])) in HOT_TIERS


def buckets(s: dict | None, *, strict: bool = True) -> tuple[str, str]:
    """(核心警示组, 翻车两步组)。`strict=False` 只给 12-17 核数的旧读法（缺当 0 条）对数用。"""
    s = s or {}
    lit = sum(1 for f in CORE if s.get(f) is True)
    miss = strict and any(s.get(f) is None for f in CORE)
    core = "core3" if lit >= 3 else "core_na" if miss else f"core{lit}"
    two = s.get("fatigue_two_step")
    if two is None and not strict:
        two = False
    return core, ("two_na" if two is None else "two_yes" if two else "two_no")


def tally(items, *, strict: bool = True) -> dict:
    """[(局面, 市场热门胜率, 热门赢了[, 开球日])] → {组: {n, market, won}, f27: {n}}（和，汇总时再除）。
    赛果缺的不进；给了开球日的 F27 计数场（`f27_blind`）只记进 `f27` 的场数。"""
    out = {g: {"n": 0, "market": 0.0, "won": 0} for g, _ in GROUPS}
    out["f27"] = {"n": 0}
    for s, market, won, *day in items:
        if won is None or market is None:
            continue
        if day and f27_blind(s, day[0]):
            out["f27"]["n"] += 1
            continue
        for g in buckets(s, strict=strict):
            out[g]["n"] += 1
            out[g]["market"] = round(out[g]["market"] + float(market), 6)
            out[g]["won"] += int(bool(won))
    return out


def merge(tallies: list[dict]) -> dict:
    out = {g: {"n": 0, "market": 0.0, "won": 0} for g, _ in GROUPS}
    for t in tallies:
        for g, _ in GROUPS:
            x = (t or {}).get(g) or {}
            out[g]["n"] += int(x.get("n", 0))
            out[g]["market"] = round(out[g]["market"] + float(x.get("market", 0.0)), 6)
            out[g]["won"] += int(x.get("won", 0))
    out["f27"] = {"n": sum(int(((t or {}).get("f27") or {}).get("n", 0)) for t in tallies)}
    return out


def _cell(x: dict | None) -> str:
    if not x or not x.get("n"):
        return "0 | — | — | —"
    n, m, w = x["n"], x["market"] / x["n"], x["won"] / x["n"]
    return f"{n} | {m * 100:.1f}% | {w * 100:.1f}% | {(w - m) * 100:+.1f}"


def render_table(t: dict, *, baseline: dict | None = None, ci: dict | None = None,
                 title: str = "", progress: str | None = None) -> list[str]:
    """A 表的 markdown 行。`baseline`＝训练样本内基准（同口径），`ci`＝{组: (lo, hi)}（差的区间，比例）。
    带 `f27` 键的表（F27 盲读后算的）：≥3 行改名「登记前…」，表下加 F27 进度一句（`progress` 给了就用它）。"""
    blind = "f27" in t
    head = "| 组 | 场数 | 市场热门胜率 | 实际热门胜率 | 差（点） |"
    sep = "|---|---|---|---|---|"
    if ci is not None:
        head += " 差的区间 |"
        sep += "---|"
    if baseline is not None:
        head += " 样本内基准 场数 · 市场 · 实际 · 差 |"
        sep += "---|"
    lines = ([title, ""] if title else []) + [head, sep]
    for g, name in GROUPS:
        row = f"| {F27_ROW if blind and g == 'core3' else name} | {_cell(t.get(g))} |"
        if ci is not None:
            c = ci.get(g)
            row += (" — |" if not c else f" [{c[0] * 100:+.1f}, {c[1] * 100:+.1f}] |")
        if baseline is not None:
            row += f" {_cell(baseline.get(g)).replace(' | ', ' · ')} |"
        lines.append(row)
    if blind:
        lines += ["", f27_note(int(t["f27"]["n"]), progress)]
    return lines


def view_items(views: list[MatchView], *, start: str | None = None,
               end: str | None = None) -> list[tuple[dict, float, bool]]:
    """样本表视图里研究前瞻、有赛果的 ≥57% 热门场（`start` ≤ 开球日 < `end`）→ tally 的输入。"""
    t = TARGET_BY_ID["fav_win"]
    out = []
    for v, _ in training_rows(views, t, cutoff=end):
        if start is not None and v.day < start:
            continue
        if not is_hot(v.fair, v.fav):
            continue
        out.append((situations_cached(v), t.base(v), bool(t.y(v)), v.day))
    return out


# ---------------- B ≥57% 影子版 ----------------

MODEL_PREFIX = "s1-hot57-"       # 不能是 `s1-situ-`（见模块说明）
MODEL_VERSION = "hot57-v1"
BASELINE_CUTOFF = "2026-12-14"   # 滚动汇总并排的训练样本内基准＝这一份模型的训练行（与 12-14 周模型同一批）
FAV = TARGET_BY_ID["fav_win"]


COUNT = "core_count"             # 四条核心警示亮了几条（0–4；矩阵里缺按 0，与 `s1_calib.design` 所有标签同一口径）
FEATURES_HOT = (*FEATURES, COUNT)


def hot_rows(views: list[MatchView], *, cutoff: str) -> list[tuple[MatchView, float]]:
    return [(v, r) for v, r in training_rows(views, FAV, cutoff=cutoff) if is_hot(v.fair, v.fav)]


def design_hot(views: list[MatchView], *, count: bool = True) -> np.ndarray:
    """工作版的局面 0/1 矩阵，`count` 时末尾加一列「核心警示条数」。"""
    X = design(views)
    if not count:
        return X
    c = np.array([sum(1 for f in CORE if situations_cached(v).get(f)) for v in views], dtype=float)
    return np.hstack([X, c.reshape(-1, 1)])


def oof_situ(X: np.ndarray, r: np.ndarray, days: list[str], lam: float) -> np.ndarray:
    """「只留局面」的折外预测：每折拟合后去掉整体常数，局面部分按该折训练均值中心化。"""
    fold, pred = _folds(days), np.zeros(len(r))
    for k in range(FOLDS):
        te = fold == k
        if te.sum() == 0 or (~te).sum() == 0:
            continue
        _, beta = ridge(X[~te], r[~te], lam)
        pred[te] = (X[te] - X[~te].mean(axis=0)) @ beta
    return pred


def _arrays(rows, *, count: bool = False):
    V = [v for v, _ in rows]
    return V, design_hot(V, count=count), np.array([x for _, x in rows], dtype=float), [v.day for v in V]


def _fit(X: np.ndarray, r: np.ndarray, days: list[str], feats, *, boot: int) -> dict:
    """工作版同一个 `fit_arrays`（λ、带常数的折外读数与门），再加「只留局面」的折外读数与它自己的门。"""
    res = fit_arrays(X, r, days, feats, boot=boot)
    ps = oof_situ(X, r, days, res["lam"])
    vs = rel_delta((r - ps) ** 2 - r ** 2, r ** 2, days)
    mode = "situations" if res["lam"] < INTERCEPT_LAM and gate_passes(vs) else "market"
    return {**res, "situ_oof": ps, "situ_vs_market": vs, "situ_mode": mode}


def fit_hot(views: list[MatchView], *, cutoff: str, boot: int = 300) -> dict:
    """截止日之前的 ≥57% 热门行 → 影子版（带常数 + 只留局面）；并排给不加条数一列的同法拟合、
    现行全体拟合在同一批热门行上的折外读数。"""
    rows = hot_rows(views, cutoff=cutoff)
    if len(rows) < MIN_ROWS:
        return {"skipped": f"n={len(rows)}"}
    V, X, r, days = _arrays(rows, count=True)
    res = _fit(X, r, days, FEATURES_HOT, boot=boot)
    ps = res.pop("situ_oof")
    beta = np.array([res["beta_fit"][f] for f in FEATURES_HOT])
    situ = {"mode": res.pop("situ_mode"), "gate": GATE, "oof_vs_market": res.pop("situ_vs_market"),
            "center": {f: float(x) for f, x in zip(FEATURES_HOT, X.mean(axis=0), strict=True)},
            "offset": float(-(X.mean(axis=0) @ beta))}
    nc = _fit(design_hot(V, count=False), r, days, FEATURES, boot=0)
    without = {"lam": nc["lam"], "mode": nc["mode"], "oof_vs_market": nc["oof_vs_market"],
               "situ_mode": nc["situ_mode"], "situ_oof_vs_market": nc["situ_vs_market"]}
    # 现行全体拟合（与 s1-situ 同法）在这批热门行上的折外读数：成对比要在同一批场上
    allr = training_rows(views, FAV, cutoff=cutoff)
    _, Xa, ra, da = _arrays(allr)
    full = fit_arrays(Xa, ra, da, FEATURES, boot=0)
    pa = oof(Xa, ra, da, full["lam"])
    order = {v.key: i for i, v in enumerate(V)}           # 两套折外预测按场对齐
    hot = np.array([v.key in order for v, _ in allr])
    idx = [order[v.key] for v, _ in allr if v.key in order]
    rh, ph, dh = ra[hot], pa[hot], [d for d, h in zip(da, hot, strict=True) if h]
    live = ph if full["mode"] != "market" else np.zeros_like(ph)
    p_full = oof(X, r, days, res["lam"])
    current = {"lam": full["lam"], "mode": full["mode"], "n_all": len(allr),
               "oof_vs_market_live": rel_delta((rh - live) ** 2 - rh ** 2, rh ** 2, dh),
               "oof_vs_market_raw": rel_delta((rh - ph) ** 2 - rh ** 2, rh ** 2, dh)}
    paired = {"full_minus_current_raw": rel_delta((rh - p_full[idx]) ** 2 - (rh - ph) ** 2, rh ** 2, dh),
              "situ_minus_current_raw": rel_delta((rh - ps[idx]) ** 2 - (rh - ph) ** 2, rh ** 2, dh)}
    items = [(situations_cached(v), FAV.base(v), bool(FAV.y(v)), v.day) for v in V]
    blind = np.array([f27_blind(situations_cached(v), v.day) for v in V], dtype=bool)
    return {"version": MODEL_VERSION, "view_version": VIEW_VERSION, "cutoff": cutoff, "shadow": True,
            "open_resid": _open_resid(r, blind),
            "scope": "≥57% 热门（比例去水，档位线 b 及以上）", "target": "fav_win",
            "features": list(FEATURES_HOT), "n_train": len(V), "fit": res, "situ_only": situ,
            "without_count": without, "current_on_hot": current, "paired": paired,
            "baseline": {"note": "样本内、规则在同批比赛上定", "table_version": TABLE_VERSION,
                         "strict": tally(items), "none_as_zero": tally(items, strict=False)}}


def model_dir_for(data_dir: Path, cutoff: str) -> Path:
    return Path(data_dir) / "models" / f"{MODEL_PREFIX}{cutoff}"


def fit_and_save(data_dir: Path, *, cutoff: str, views: list[MatchView], samples: str = "",
                 fingerprint: str = "", boot: int = 300) -> Path:
    """写 `models/s1-hot57-<cutoff>/model.json`；目录已存在就拒绝（只新增不改）。"""
    from datetime import date, timedelta

    from nutmeg.decision.s1_monthly import STALE_DAYS

    out = model_dir_for(data_dir, cutoff)
    if out.exists():
        raise FileExistsError(f"{out} 已存在（模型目录只新增不改）")
    last = max((v.day for v in views if v.face is not None and v.day), default="")
    if last < (date.fromisoformat(cutoff) - timedelta(days=STALE_DAYS)).isoformat():
        raise ValueError(f"样本表最晚赛果 {last or '无'}，早于截止日 {cutoff} 超过 {STALE_DAYS} 天：先重建样本表")
    model = fit_hot(views, cutoff=cutoff, boot=boot)
    if "skipped" in model:
        raise ValueError(f"≥57% 热门训练行不足（{model['skipped']}）")
    model.update(samples=samples, fingerprint=fingerprint,
                 built_at=datetime.now(BJ).isoformat(timespec="seconds"))
    out.mkdir(parents=True)
    write_text_atomic(out / "model.json", json.dumps(model, ensure_ascii=False, indent=1))
    return out


def baseline(data_dir: Path) -> dict | None:
    """滚动汇总并排的训练样本内基准（`BASELINE_CUTOFF` 那份模型里记下的）；没有就 None。"""
    doc = read_json(model_dir_for(data_dir, BASELINE_CUTOFF) / "model.json", None)
    return (doc or {}).get("baseline") if isinstance(doc, dict) else None


# ---------------- 按周界往前回放 ----------------

VARIANTS = (("full", "≥57% 版·带常数"), ("situ", "≥57% 版·只留局面"),
            ("full_nc", "≥57% 版不加条数·带常数"), ("situ_nc", "≥57% 版不加条数·只留局面"),
            ("current", "现行全体版"))


def walk_week(views: list[MatchView], week: str, end: str) -> dict:
    """一个周界：用 `week` 之前的行拟合，给 [week, end) 的 ≥57% 热门打分。各版本现役规则（没过门＝0）与拟合值两栏。"""
    train = hot_rows(views, cutoff=week)
    test = [(v, x) for v, x in hot_rows(views, cutoff=end) if v.day >= week]
    allr = training_rows(views, FAV, cutoff=week)
    if len(train) < MIN_ROWS or len(allr) < MIN_ROWS or not test:
        return {"skipped": "样本不足", "n": len(test), "n_train": len(train)}
    Vtr, rt = [v for v, _ in train], np.array([x for _, x in test], dtype=float)
    Vte = [v for v, _ in test]
    r, days = np.array([x for _, x in train], dtype=float), [v.day for v in Vtr]
    pred, modes, lams = {}, {}, {}
    for tag, count, feats in (("", True, FEATURES_HOT), ("_nc", False, FEATURES)):
        X, Xt = design_hot(Vtr, count=count), design_hot(Vte, count=count)
        res = _fit(X, r, days, feats, boot=0)
        b = np.array([res["beta_fit"][f] for f in feats])
        full_raw, situ_raw = res["b0_fit"] + Xt @ b, (Xt - X.mean(axis=0)) @ b
        pred["full" + tag] = (full_raw if res["mode"] != "market" else np.zeros_like(rt), full_raw)
        pred["situ" + tag] = (situ_raw if res["situ_mode"] != "market" else np.zeros_like(rt), situ_raw)
        modes["full" + tag], modes["situ" + tag], lams["hot" + tag] = res["mode"], res["situ_mode"], res["lam"]
    _, Xa, ra, da = _arrays(allr)
    cur = fit_arrays(Xa, ra, da, FEATURES, boot=0)
    cur_raw = cur["b0_fit"] + design_hot(Vte, count=False) @ np.array([cur["beta_fit"][f] for f in FEATURES])
    pred["current"] = (cur_raw if cur["mode"] != "market" else np.zeros_like(rt), cur_raw)
    modes["current"], lams["current"] = cur["mode"], cur["lam"]
    blind = np.array([f27_blind(situations_cached(v), v.day) for v in Vte], dtype=bool)
    return {"n": len(test), "n_train": len(train), "n_train_all": len(allr),
            "days": [v.day for v in Vte], "r": rt, "modes": modes, "lam": lams, "pred": pred,
            "blind": blind, **_open_resid(rt, blind)}


def _open_resid(r: np.ndarray, blind: np.ndarray) -> dict:
    """「本周 实际 − 市场」只算 F27 计数场以外的（不然用它减 0/1/2 组能反推 ≥3 组）。"""
    keep = r[~blind]
    return {"mean_resid": float(keep.mean()) if keep.size else None, "n_blind": int(blind.sum())}


def _pct(r: np.ndarray, p: np.ndarray) -> float | None:
    base = float((r ** 2).sum())
    return float((((r - p) ** 2) - r ** 2).sum() / base * 100) if base else None


def walk_forward(views: list[MatchView], weeks: list[str]) -> dict:
    """逐周界回放 → 逐周读数、各版本的合计（`s1_weekly._pooled`，日簇区间）与成对差。"""
    from nutmeg.decision.s1_weekly import WEEK, _cluster_boot, _pooled, plus

    per_week, rows = [], {k: [] for k, _ in VARIANTS}
    for w in weeks:
        got = walk_week(views, w, plus(w, WEEK))
        if "skipped" in got:
            per_week.append({"week": w, **got})
            continue
        item = {"week": w, "n": got["n"], "n_train": got["n_train"], "modes": got["modes"],
                "lam": got["lam"], "mean_resid": got["mean_resid"], "n_blind": got["n_blind"]}
        for k, _ in VARIANTS:
            live, raw = got["pred"][k]
            item[k] = {"live_pct": _pct(got["r"], live), "raw_pct": _pct(got["r"], raw)}
            rows[k] += [(d, float(a), float(b), float(c), got["n_train"])
                        for d, a, b, c in zip(got["days"], got["r"], live, raw, strict=True)]
        per_week.append(item)
    pooled = {k: (_pooled(rows[k]) if len(rows[k]) >= 2 and sum(x[1] ** 2 for x in rows[k]) else {"n": len(rows[k])})
              for k, _ in VARIANTS}
    paired = {}
    cur = rows["current"]
    for k in ("full", "situ", "full_nc", "situ_nc"):
        a = rows[k]
        if len(a) < 2 or len(a) != len(cur):
            continue
        days = [x[0] for x in a]
        r = np.array([x[1] for x in a])
        base = r ** 2
        d = (r - np.array([x[3] for x in a])) ** 2 - (r - np.array([x[3] for x in cur])) ** 2

        def rel(idx, d=d, base=base):
            return d[idx].sum() / base[idx].sum() * 100 if base[idx].sum() > 0 else None
        paired[f"{k}_minus_current_raw"] = {"pct": float(d.sum() / base.sum() * 100),
                                            "ci": list(_cluster_boot(days, rel))}
    modes = {k: {} for k, _ in VARIANTS}
    for wk in per_week:
        for k, m in (wk.get("modes") or {}).items():
            modes[k][m] = modes[k].get(m, 0) + 1
    return {"weeks": per_week, "pooled": pooled, "paired": paired, "modes": modes}


# ---------------- 读数文本 ----------------

MODE = {"market": "照市场", "intercept": "只校准常数", "situations": "局面修正"}


def _r(d: dict | None) -> str:
    if not d or "rel_pct" not in d:
        return "—"
    return f"{d['rel_pct']:+.2f}% [{d['rel_ci'][0]:+.2f}, {d['rel_ci'][1]:+.2f}]"


def _ci(lo_hi) -> str:
    lo, hi = lo_hi
    return f"[{lo:+.2f}, {hi:+.2f}]"


def _gate(mode: str) -> str:
    return "过" if mode != "market" else "没过"


def render_fit(model: dict) -> list[str]:
    """一份 ≥57% 影子版的折外读数（与不加条数一列的同法拟合、现行全体版在同一批热门行上并排）。"""
    f, s, c, p = model["fit"], model["situ_only"], model["current_on_hot"], model["paired"]
    w = model.get("without_count") or {}
    b = f["beta_fit"].get(COUNT)
    lines = [f"≥57% 热门训练行 {model['n_train']}（截止 {model['cutoff']} 前开球、研究前瞻、有赛果）；λ={f['lam']:g}；"
             f"整体常数（拟合值）{f['b0_fit'] * 100:+.2f} 点、训练行平均残差 {_resid(model.get('open_resid') or f)} 点"
             + ("" if b is None else f"；核心警示每多亮 1 条（拟合值）{b * 100:+.2f} 点") + "。", "",
             "折外（按比赛日 5 折）均方误差相对市场（%，负＝比市场准；区间按比赛日整簇自助；门＝95% 区间上界 < 0）：", "",
             "| 版本 | 折外对市场 | 门 | 模式 |", "|---|---|---|---|",
             f"| ≥57% 版·带常数 | {_r(f['oof_vs_market'])} | {_gate(f['mode'])} | {MODE[f['mode']]} |",
             f"| ≥57% 版·只留局面 | {_r(s['oof_vs_market'])} | {_gate(s['mode'])} | {MODE[s['mode']]} |"]
    if w:
        lines += [f"| ≥57% 版不加条数一列·带常数（λ={w['lam']:g}） | {_r(w['oof_vs_market'])} | {_gate(w['mode'])} | {MODE[w['mode']]} |",
                  f"| ≥57% 版不加条数一列·只留局面 | {_r(w['situ_oof_vs_market'])} | {_gate(w['situ_mode'])} | {MODE[w['situ_mode']]} |"]
    lines += [f"| 现行全体版·拟合值（同一批热门行；全体 {c['n_all']} 行拟合，λ={c['lam']:g}） | {_r(c['oof_vs_market_raw'])} | — | {MODE[c['mode']]}（全体行上判） |",
              f"| 现行全体版·现役规则 | {_r(c['oof_vs_market_live'])} | — | — |", "",
              f"成对差（同一批热门行，拟合值，负＝≥57% 版更准）：带常数 − 现行 {_r(p['full_minus_current_raw'])}；"
              f"只留局面 − 现行 {_r(p['situ_minus_current_raw'])}。"]
    return lines


_PAIRED = {"full": "带常数", "situ": "只留局面", "full_nc": "不加条数·带常数", "situ_nc": "不加条数·只留局面"}


def _resid(d: dict) -> str:
    """「实际 − 市场」一格：不含 F27 计数场（有的话注明几场）。"""
    m = d.get("mean_resid")
    cell = "—" if m is None else f"{m * 100:+.1f}"
    return cell + (f"（不含 F27 计数场 {d['n_blind']}）" if d.get("n_blind") else "")


def render_walk(wf: dict, weeks: list[str]) -> list[str]:
    lines = [f"按周界往前回放：{len(weeks)} 个周界（{weeks[0] if weeks else '—'} 到 {weeks[-1] if weeks else '—'}，与学习曲线同一组），"
             "每个周界只用之前开球的行拟合、给之后一周的 ≥57% 热门打分；差＝均方误差相对市场（%）。"
             "「现役规则」没过门就是 0（照市场），「拟合值」照市场时也用拟合值。", "",
             "| 周一 | 热门训练 n | 本周热门 n | 本周 实际−市场（点） | 带常数 模式·拟合值 | 只留局面 模式·拟合值 | 现行全体版 模式·拟合值 |",
             "|---|---|---|---|---|---|---|"]
    for wk in wf["weeks"]:
        if "skipped" in wk:
            lines.append(f"| {wk['week']} | {wk.get('n_train', 0)} | {wk.get('n', 0)} | — | {wk['skipped']} | — | — |")
            continue

        def cell(k, wk=wk):
            v = wk[k]["raw_pct"]
            return f"{MODE[wk['modes'][k]]} · " + ("—" if v is None else f"{v:+.2f}")
        lines.append(f"| {wk['week']} | {wk['n_train']} | {wk['n']} | {_resid(wk)} | "
                     f"{cell('full')} | {cell('situ')} | {cell('current')} |")
    lines += ["", "| 版本 | n | 现役规则 合计 | 拟合值 合计 | 各模式周数 |", "|---|---|---|---|---|"]
    for k, name in VARIANTS:
        pl = wf["pooled"].get(k) or {}
        modes = "、".join(f"{MODE[m]} {c}" for m, c in (wf["modes"].get(k) or {}).items()) or "—"
        if "live_pct" not in pl:
            lines.append(f"| {name} | {pl.get('n', 0)} | — | — | {modes} |")
            continue
        lines.append(f"| {name} | {pl['n']} | {pl['live_pct']:+.2f} {_ci(pl['live_ci'])} | "
                     f"{pl['raw_pct']:+.2f} {_ci(pl['raw_ci'])} | {modes} |")
    pr = wf.get("paired") or {}
    if pr:
        lines += ["", "成对差（同一批场，拟合值，负＝≥57% 版更准）："
                  + "；".join(f"{_PAIRED[k[:-len('_minus_current_raw')]]} − 现行 {x['pct']:+.2f} {_ci(x['ci'])}"
                             for k, x in pr.items()) + "。"]
    return lines


def week_section(views: list[MatchView], week: str, end: str) -> dict:
    """周报一节：这一周 ≥57% 热门的判单场景表（样本表视图，研究前瞻、有赛果），与 ≥57% 版的样本外读数
    （用 `week` 之前的行拟合，给这一周打分；各版本对市场与对现行全体版的成对差）。"""
    from nutmeg.decision.match_prospective import f27_progress

    sec = {"table_version": TABLE_VERSION, "table": tally(view_items(views, start=week, end=end)),
           "f27_progress": f27_progress(views)}
    got = walk_week(views, week, end)
    if "skipped" in got:
        sec["oos"] = {"skipped": got["skipped"], "n": got["n"], "n_train": got["n_train"]}
        return sec
    r, days = got["r"], got["days"]
    base = r ** 2
    cur_raw = got["pred"]["current"][1]
    oos = {"n": got["n"], "n_train": got["n_train"], "modes": got["modes"], "lam": got["lam"],
           "mean_resid": got["mean_resid"], "n_blind": got["n_blind"], "variants": {}}
    for k, _ in VARIANTS:
        live, raw = got["pred"][k]
        item = {"vs_market": rel_delta((r - live) ** 2 - base, base, days),
                "vs_market_raw": rel_delta((r - raw) ** 2 - base, base, days)}
        if k != "current":
            item["minus_current_raw"] = rel_delta((r - raw) ** 2 - (r - cur_raw) ** 2, base, days)
        oos["variants"][k] = item
    sec["oos"] = oos
    return sec


def render_week_section(sec: dict) -> list[str]:
    lines = ["## 判单场景读数（这一周 ≥57% 热门，样本表口径）", "", TABLE_NOTE, ""]
    lines += render_table(sec["table"], progress=sec.get("f27_progress"))
    o = sec["oos"]
    lines += ["", "## ≥57% 热门影子版（样本外，影子，页面不显示）", ""]
    if "skipped" in o:
        return lines + [f"{o['skipped']}（本周热门 {o['n']}，之前热门训练行 {o['n_train']}）。"]
    lines += [f"用这一周之前的 {o['n_train']} 场 ≥57% 热门拟合，给这一周 {o['n']} 场 ≥57% 热门打分；"
              f"本周 实际 − 市场 {_resid(o)} 点。差＝均方误差相对市场（%，负＝更准），区间按比赛日整簇自助。", "",
              "| 版本 | 模式 | 现役规则对市场 | 拟合值对市场 | 拟合值 − 现行全体版 |", "|---|---|---|---|---|"]
    for k, name in VARIANTS:
        v = o["variants"][k]
        lines.append(f"| {name} | {MODE[o['modes'][k]]} | {_r(v['vs_market'])} | {_r(v['vs_market_raw'])} | "
                     f"{_r(v.get('minus_current_raw'))} |")
    return lines


def write_curve(data_dir: Path, *, name: str, views: list[MatchView], weeks: list[str],
                model: dict | None = None) -> dict:
    """回放读数写 `s1/curve/<name>/curve.{md,json}`（目录已存在就拒绝）。给了 `model` 就把它的折外读数放在前面。"""
    out = Path(data_dir) / "s1" / "curve" / name
    if out.exists():
        raise FileExistsError(f"{out} 已存在（读数只新增不改）")
    wf = walk_forward(views, weeks)
    doc = {"name": name, "built_at": datetime.now(BJ).isoformat(timespec="seconds"), "gate": GATE,
           "weeks": weeks, "per_week": wf["weeks"], "pooled": wf["pooled"], "paired": wf["paired"],
           "modes": wf["modes"], "model": (model or {}).get("cutoff")}
    md = [f"# 系统一 ≥57% 热门影子版 读数（{name}）", "",
          "只用 ≥57% 热门的训练行拟合「热门胜」，方法与工作版相同（岭回归、按比赛日 5 折、配对一倍标准误、"
          "门＝折外对市场 95% 区间上界 < 0）。影子：不进 belief、不改档位 / 许可 / 默认动作 / 票，页面不显示。", ""]
    if model:
        md += ["## 这一份模型的折外读数", ""] + render_fit(model) + [""]
        bl = model.get("baseline") or {}
        if bl:
            md += render_table(bl["strict"], title="## 判单场景读数·训练样本内（样本内、规则在同批比赛上定）") + [""]
            md += render_table(bl["none_as_zero"], title="同一批行、缺当 0 条的旧读法（12-17 核数口径，只对数用）") + [""]
    md += ["## 按周界往前回放", ""] + render_walk(wf, weeks)
    write_text_atomic(out / "curve.json", json.dumps(doc, ensure_ascii=False, indent=1))
    write_text_atomic(out / "curve.md", "\n".join(md) + "\n")
    return {"dir": str(out), **doc}
