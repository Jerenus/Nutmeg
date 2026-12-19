"""系统一工作版·收缩校准。

设计稿：`docs/superpowers/specs/2026-12-01-s1-working-version-design.md` §5–§6。

每个目标（热门胜、平局、四类比分形态、盘口走向）：残差＝实际 − 基线（已知偏差先修：修正去水、
同一类型规则套在修正去水的比分矩阵上；盘口走向基线是 0），对局面 0/1 列做线性岭回归。
常数项不罚，λ 按比赛日分组 5 折交叉验证从网格里选，取「一倍标准误」规则：折外误差与最优差在一倍
标准误（按比赛日聚合）以内的 λ 里取最大的（网格两端：λ 很小≈各自单拟合，λ=1e9＝只拟合常数）。
收缩就是机制：样本少 → 交叉验证选大 λ → 局面效应接近 0；折外没有明确胜过市场，就照市场
（mode＝market，拟合值照记不启用）。样本多了 λ 变小、效应放大。
「明确胜过市场」的门（`GATE` / `select_mode`）：Jun 2026-12-15「收紧门槛」——折外对市场的均方误差差，
比赛日整簇自助 95% 区间整体好于市场（上界 < 0）才启用「局面修正」或「只校准常数」；
之前（12-01 至 12-15）是「均值低于一倍标准误」。门在这里定义一次：
拟合（s1-fit / s1-weekly / 月报 / 学习曲线）用它选模式；`predict` 与分析包局面卡读旧门拟合的模型时
用 `regate` 按现行门重判（不改盘上的模型文件）。
只出影子读数：不进 belief、不改档位、许可与默认动作。
"""
from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from nutmeg.decision import match_types as mt
from nutmeg.decision.s1_situations import SITUATIONS, VIEW_VERSION, MatchView, situations

MODEL_VERSION = "situ-v1"
GRID = (0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0, 3000.0, 10000.0, 1e9)
FOLDS = 5
BOOT = 300
MIN_ROWS = 50
FEATURES = tuple(s.id for s in SITUATIONS)
# 选模式的门（Jun 2026-12-15「收紧：区间整体好于市场才显示修正，否则照市场」）。改门要 Jun 签。
GATE = "ci95"            # 折外对市场的差，95% 日簇自助区间上界 < 0
GATE_BEFORE = "se1"      # 2026-12-01 至 2026-12-15：均值 < −一倍标准误（按比赛日聚合）
INTERCEPT_LAM = 1e8      # λ 不小于它＝只拟合常数
SHAPES = ("stalemate", "cagey", "shootout", "rout")
_SHAPE_TYPES = tuple(t for t in mt.TYPES if t.id in SHAPES)
_IMPLIED: dict = {}


def implied_types(fair: dict, ids: tuple[str, ...] = SHAPES) -> dict:
    """类型的市场隐含概率（`match_types.implied`，按价缓存；同一场多个目标只拟一次矩阵）。"""
    key = (tuple(round(fair[f], 6) for f in ("3", "1", "0")), ids)
    if key not in _IMPLIED:
        _IMPLIED[key] = mt.implied(fair, types=tuple(t for t in mt.TYPES if t.id in ids))
    return _IMPLIED[key]


@dataclass(frozen=True)
class Target:
    id: str
    name: str
    kind: str                                        # prob：概率；pp：盘口走向
    base: Callable[[MatchView], "float | None"]
    y: Callable[[MatchView], "float | None"]


def _shape_y(tid: str):
    def y(v: MatchView):
        if v.ft is None:
            return None
        got = mt.label_post(v.ht, v.ft, v.fair_c, types=_SHAPE_TYPES)[tid]
        return None if got is None else float(got)
    return y


def _shape_base(tid: str):
    return lambda v: implied_types(v.fair_c)[tid]


def _upset_draw_base(v: MatchView) -> float | None:
    """市场的条件概率：热门不胜时开平＝平 /（1 − 热门）。热门是平或没价 → None。"""
    if v.fav not in ("3", "0") or not v.fair_c:
        return None
    rest = 1.0 - float(v.fair_c[v.fav])
    return float(v.fair_c["1"]) / rest if rest > 1e-9 else None


def _clv_y(face_of: Callable[[MatchView], str]):
    """终盘 − 读判时（同为比例去水）；只认样本表的读判时价与 closing_odds 终盘。"""
    def y(v: MatchView):
        if v.closing is None or v.price_src != "read_time":
            return None
        f = face_of(v)
        return v.closing[f] - v.fair[f]
    return y


TARGETS: tuple[Target, ...] = (
    Target("fav_win", "热门胜", "prob", lambda v: v.fair_c[v.fav],
           lambda v: None if v.face is None else float(v.face == v.fav)),
    Target("draw", "平局", "prob", lambda v: v.fair_c["1"],
           lambda v: None if v.face is None else float(v.face == "1")),
    *(Target(t.id, t.name, "prob", _shape_base(t.id), _shape_y(t.id)) for t in _SHAPE_TYPES),
    Target("clv_fav", "盘口走向·热门", "pp", lambda v: 0.0, _clv_y(lambda v: v.fav)),
    Target("clv_draw", "盘口走向·平局", "pp", lambda v: 0.0, _clv_y(lambda v: "1")),
    # 2026-12-19 Jun「双选引导用本地决策模型的方式」：热门没赢时开平还是开负——
    # 只在热门没赢的样本上学
    # （y：平＝1、负＝0；热门赢了的行不进），基线＝市场的条件概率 平 /（平＋负）。
    # 纪律同其余目标：折外不明确胜过市场就照市场、拟合值照记、影子。
    # 旧模型文件没有这个目标，`predict` 跳过（页面写缺）。
    Target("upset_draw", "热门不胜时开平", "prob", lambda v: _upset_draw_base(v),
           lambda v: None if v.face is None or v.face == v.fav else float(v.face == "1")),
)
TARGET_BY_ID = {t.id: t for t in TARGETS}


_SITU: dict[int, tuple] = {}


def situations_cached(v: MatchView) -> dict:
    """`situations` 按视图对象记一次（同一批视图在 8 个目标、多个周界上反复建矩阵）。
    缓存里同时存视图本身，id 不会被回收复用；超过 20 万条整表清空。"""
    hit = _SITU.get(id(v))
    if hit is not None and hit[0] is v:
        return hit[1]
    if len(_SITU) > 200_000:
        _SITU.clear()
    got = situations(v)
    _SITU[id(v)] = (v, got)
    return got


def design(views: list[MatchView], feats: tuple[str, ...] = FEATURES) -> np.ndarray:
    """局面 0/1 矩阵；缺字段（None）按 0。"""
    X = np.zeros((len(views), len(feats)))
    for i, v in enumerate(views):
        s = situations_cached(v)
        for j, f in enumerate(feats):
            X[i, j] = 1.0 if s.get(f) else 0.0
    return X


def ridge(X: np.ndarray, y: np.ndarray, lam: float) -> tuple[float, np.ndarray]:
    """中心化后的闭式岭回归；常数项不罚。λ ≥ 1e8 时只拟合常数。"""
    xm, ym = X.mean(axis=0), float(y.mean())
    if lam >= 1e8:
        return ym, np.zeros(X.shape[1])
    Xc = X - xm
    beta = np.linalg.solve(Xc.T @ Xc + lam * np.eye(X.shape[1]), Xc.T @ (y - ym))
    return float(ym - xm @ beta), beta


def _folds(days: list[str]) -> np.ndarray:
    order = {d: i % FOLDS for i, d in enumerate(sorted(set(days)))}
    return np.array([order[d] for d in days])


def oof(X: np.ndarray, y: np.ndarray, days: list[str], lam: float) -> np.ndarray:
    """按比赛日分组的 5 折折外预测（同一天的场只在同一折）。"""
    fold, pred = _folds(days), np.zeros(len(y))
    for k in range(FOLDS):
        te = fold == k
        if te.sum() == 0 or (~te).sum() == 0:
            continue
        b0, beta = ridge(X[~te], y[~te], lam)
        pred[te] = b0 + X[te] @ beta
    return pred


def _by_day(days: list[str]) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for i, d in enumerate(days):
        out.setdefault(d, []).append(i)
    return out


def mean_ci(vals, days: list[str], B: int = 1000, seed: int = 3) -> tuple[float, float]:
    """均值的比赛日整簇自助 95% 区间。"""
    vals = np.asarray(vals, dtype=float)
    by = _by_day(days)
    keys = sorted(by)
    rng = random.Random(seed)
    got = []
    for _ in range(B):
        idx = [i for d in (rng.choice(keys) for _ in keys) for i in by[d]]
        got.append(float(vals[idx].mean()))
    got.sort()
    return got[int(0.025 * B)], got[int(0.975 * B) - 1]


def rel_delta(d: np.ndarray, ref: np.ndarray, days: list[str]) -> dict:
    """均方误差差 d（修正后 − 对照）：绝对值、日簇区间，以及相对对照均方误差的百分比。"""
    lo, hi = mean_ci(d, days)
    base = float(ref.mean()) or 1.0
    return {"delta": float(d.mean()), "ci": [lo, hi], "rel_pct": float(d.mean()) / base * 100,
            "rel_ci": [lo / base * 100, hi / base * 100]}


def _se_by_day(vals: np.ndarray, days: list[str]) -> float:
    """逐行量的均值的标准误，按比赛日聚合（同一天的场不当独立样本）。"""
    by = _by_day(days)
    if len(by) < 2:
        return 0.0
    sums = np.array([vals[idx].sum() for idx in by.values()])
    counts = np.array([len(idx) for idx in by.values()])
    mean = sums.sum() / counts.sum()
    resid = sums - mean * counts
    return float(np.sqrt(len(by) / (len(by) - 1) * (resid ** 2).sum()) / counts.sum())


def gate_passes(oof_vs_market: dict | None) -> bool:
    """现行门：折外对市场的均方误差差（修正后 − 市场），95% 比赛日整簇自助区间上界 < 0。"""
    ci = (oof_vs_market or {}).get("ci")
    return bool(ci) and len(ci) == 2 and ci[1] is not None and float(ci[1]) < 0


def select_mode(lam: float, oof_vs_market: dict | None) -> str:
    """过门才启用：λ 小＝局面修正，λ 到顶＝只校准常数；没过门＝照市场。"""
    if not gate_passes(oof_vs_market):
        return "market"
    return "situations" if lam < INTERCEPT_LAM else "intercept"


def regate(m: dict) -> dict:
    """按现行门重判一个目标的模式（读旧门拟合的模型用；不写盘）。λ、拟合值、折外读数都在模型里，
    重判与用现行门重新拟合同一份样本的结果一致。模式变了时 `mode_fit` 记下模型文件里原来的模式。"""
    if not m or "beta_fit" not in m or "lam" not in m:
        return m
    mode = select_mode(m["lam"], m.get("oof_vs_market"))
    if mode == m.get("mode") and m.get("gate") == GATE:
        return m
    on = mode != "market"
    out = {**m, "mode": mode, "gate": GATE,
           "b0": float(m["b0_fit"]) if on else 0.0,
           "beta": {f: (float(b) if on else 0.0) for f, b in m["beta_fit"].items()}}
    if mode != m.get("mode"):
        out["mode_fit"] = m.get("mode")
    return out


def fit_arrays(X: np.ndarray, r, days: list[str], feats, *, boot: int = BOOT,
               seed: int = 7) -> dict:
    """一个目标的拟合：选 λ、折外读数（对市场＝预测 0、对只拟合常数）、β 与日簇自助区间。"""
    r = np.asarray(r, dtype=float)
    days = list(days)
    feats = list(feats)
    errs = {lam: (r - oof(X, r, days, lam)) ** 2 for lam in GRID}
    cv = [(lam, float(e.mean())) for lam, e in errs.items()]
    best_lam = min(cv, key=lambda t: t[1])[0]
    # 配对的一倍标准误：这个 λ 比最优多出的折外误差不超过多出量自己的标准误，
    # 就算打平，取更大的 λ
    lam = max(la for la in GRID
              if (d := errs[la] - errs[best_lam]).mean() <= _se_by_day(d, days))
    p = oof(X, r, days, lam)
    p0 = oof(X, r, days, GRID[-1])
    d_mkt = (r - p) ** 2 - r ** 2
    d_int = (r - p) ** 2 - (r - p0) ** 2
    b0, beta = ridge(X, r, lam)
    vs_market = rel_delta(d_mkt, r ** 2, days)
    # 第三个端点「什么都不学＝市场」：折外没有明确胜过市场（现行门 `GATE`）就照市场，
    # 拟合值照记（b0_fit / beta_fit），只是不启用
    mode = select_mode(lam, vs_market)
    by = _by_day(days)
    keys = sorted(by)
    rng = random.Random(seed)
    draws = []
    for _ in range(boot):
        idx = [i for d in (rng.choice(keys) for _ in keys) for i in by[d]]
        draws.append(ridge(X[idx], r[idx], lam)[1])
    lo = np.percentile(draws, 2.5, axis=0) if draws else beta
    hi = np.percentile(draws, 97.5, axis=0) if draws else beta
    return {
        "lam": float(lam), "n": int(len(r)), "days": len(keys),
        "mean_resid": float(r.mean()), "mode": mode,
        "b0": 0.0 if mode == "market" else float(b0),
        "beta": {f: (0.0 if mode == "market" else float(b))
                 for f, b in zip(feats, beta, strict=True)},
        "b0_fit": float(b0), "beta_fit": {f: float(b) for f, b in zip(feats, beta, strict=True)},
        "beta_ci": {f: [float(a), float(c)] for f, a, c in zip(feats, lo, hi, strict=True)},
        "n_on": {f: int(X[:, j].sum()) for j, f in enumerate(feats)},
        "cv": [{"lam": la, "mse": m} for la, m in cv],
        "oof_vs_market": vs_market, "gate": GATE,
        "oof_vs_intercept": rel_delta(d_int, (r - p0) ** 2, days),
        "best_lam": float(best_lam),
    }


def training_rows(views: list[MatchView], t: Target, *, cutoff: str | None = None,
                  month: str | None = None) -> list[tuple[MatchView, float]]:
    """(视图, 残差)：只用研究前瞻的行；cutoff 之前开球，或落在 month 里。"""
    rows = []
    for v in views:
        if not (v.research or {}).get("prospective") or not v.day:
            continue
        if cutoff is not None and not v.day < cutoff:
            continue
        if month is not None and not v.day.startswith(month):
            continue
        y, b = t.y(v), t.base(v)
        if y is None or b is None:
            continue
        rows.append((v, y - b))
    return rows


def fit(views: list[MatchView], *, cutoff: str, fingerprint: str = "",
        boot: int = BOOT, feats: tuple[str, ...] = FEATURES) -> dict:
    """截止日之前的样本 → 模型（每个目标一组 λ、常数、β）。行数不足 MIN_ROWS 的目标跳过。
    `feats` 缺省是当前标签表的全部；新旧口径并排时传 `FEATURES_V1`。"""
    feats = tuple(feats)
    model = {"version": MODEL_VERSION, "view_version": VIEW_VERSION, "cutoff": cutoff,
             "fingerprint": fingerprint, "features": list(feats), "targets": {}}
    n_train = 0
    for t in TARGETS:
        rows = training_rows(views, t, cutoff=cutoff)
        if len(rows) < MIN_ROWS:
            model["targets"][t.id] = {"name": t.name, "kind": t.kind, "skipped": f"n={len(rows)}"}
            continue
        X = design([v for v, _ in rows], feats)
        res = fit_arrays(X, [x for _, x in rows], [v.day for v, _ in rows], feats, boot=boot)
        model["targets"][t.id] = {"name": t.name, "kind": t.kind, **res}
        n_train = max(n_train, len(rows))
    model["n_train"] = n_train
    return model


def predict(model: dict, v: MatchView) -> dict:
    """一场的局面与各目标修正：基线、整体校准（常数）、局面合计、逐局面贡献、修正后概率。"""
    s = situations(v)
    on = [f for f in model["features"] if s.get(f)]
    preds = {}
    for t in TARGETS:
        m = regate(model["targets"].get(t.id) or {})
        if "beta" not in m:
            continue
        base = t.base(v)
        if base is None:
            continue
        situ = sum(m["beta"][f] for f in on)
        fit_situ = sum(m["beta_fit"][f] for f in on)
        item = {"mode": m["mode"], "gate": GATE, "base": round(base, 4), "calib": round(m["b0"], 4),
                "situ": round(situ, 4), "adj": round(m["b0"] + situ, 4),
                "contrib": {f: round(m["beta"][f], 4) for f in on if abs(m["beta"][f]) >= 1e-4},
                "fit_adj": round(m["b0_fit"] + fit_situ, 4),      # 拟合值（未启用时也记）
                "fit_contrib": {f: round(m["beta_fit"][f], 4) for f in on
                                if abs(m["beta_fit"][f]) >= 1e-4}}
        if "mode_fit" in m:
            item["mode_fit"] = m["mode_fit"]     # 模型文件里原来的模式（旧门拟合、按现行门改判）
        if t.kind == "prob":
            item["p"] = round(min(0.99, max(0.01, base + m["b0"] + situ)), 4)
        preds[t.id] = item
    return {"situations": s, "on": on, "predictions": preds}
