"""进球彩（4 场进球，gameNo=94）纸面跟踪用的冻结模型：概率表、大众占比、三种纸面票。

来历：2026-12-15 专题（`.nutmeg-data/reports/2026-12-15-jqc-topic.md`，脚本在
`experiments/jqc_topic/`）。Jun 同日「开，并登记成正式的前瞻实验」→ JQ1。这里只搬专题里
纸面跟踪要用的部分，参数照专题冻结，**不在这里重新拟合**：

- 每场：体彩胜平负（缺就用让球胜平负 + 让球线）+ 总进球八档，去水（`prices.devig`）后在 λ 网格
  （0.10–4.50，步长 0.02）上找最接近的独立泊松 (λ主, λ客)，乘经验校正表 `C_TRAIN`（4×4，
  football-data 2024-07-01 之前拟合）再归一 → 同场 4×4 联合表；
- 组合概率＝4 张表外积（65,536 个组合）；
- 大众占比 share ∝ P^b · exp(θ·格类型个数)，逐期归一（按场可分解）；θ 主0、客0 固定为 0；
  b、θ 是专题用全部 714 期拟合的 fit_all；
- 纸面票（¥384 档＝192 注）：R2 同注数下命中率最高的单张复式；R2E 命中率不低于 R2 一半、
  模型期望回报最高的单张复式（事后定义）；E2 概率前 8K 注里按 P/share 取前 K 注单式（事前写定）。

只出纸面数字，不下注、不登记、不进 `betslips.jsonl`、不进净值。
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence

import numpy as np

CELLS = ("0", "1", "2", "3+")
PAYOUT = 0.64
NOTES_384 = 192
GRID = np.round(np.arange(0.10, 4.51, 0.02), 2)
KMAX = 12

# ── 冻结参数（与 experiments/registry/JQ1.json 的 falsifier.model 逐字一致；测试守卫）──────
C_TRAIN = (
    (1.028, 0.932, 0.932, 0.971),
    (0.983, 1.076, 1.02, 0.963),
    (0.967, 1.057, 1.12, 0.996),
    (0.997, 0.918, 0.99, 0.996),
)
CROWD_B = 1.2001991719736416
# 顺序：主0 主1 主2 主3+ 客0 客1 客2 客3+
CROWD_THETA = (0.0, 0.1739811919979727, 0.43883084881462375, 0.1244700297205137,
               0.0, 0.21753227861505228, 0.4473042101543894, 0.23139753388793044)


def frozen_model() -> dict:
    return {"C_train": [list(r) for r in C_TRAIN], "crowd_b": CROWD_B,
            "crowd_theta": list(CROWD_THETA), "lambda_grid": [0.10, 4.50, 0.02],
            "payout": PAYOUT}


def model_hash(model: dict | None = None) -> str:
    raw = json.dumps(model or frozen_model(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ── λ 网格 ────────────────────────────────────────────────────────────────────
def _grid_tables():
    k = np.arange(KMAX + 1)
    fact = np.array([math.factorial(int(i)) for i in k], dtype=float)
    pm = np.exp(-GRID[:, None]) * GRID[:, None] ** k[None, :] / fact[None, :]
    pm = pm / pm.sum(1, keepdims=True)
    lh, la = np.meshgrid(np.arange(len(GRID)), np.arange(len(GRID)), indexing="ij")
    lh, la = lh.ravel(), la.ravel()
    joint = pm[lh][:, :, None] * pm[la][:, None, :]
    diff = k[:, None] - k[None, :]
    tot = k[:, None] + k[None, :]
    margin = {d: joint[:, diff == d].sum(1) for d in range(-KMAX, KMAX + 1)}
    totals = np.stack([joint[:, tot == t].sum(1) for t in range(7)]
                      + [joint[:, tot >= 7].sum(1)], axis=1)
    return lh, la, margin, totals


_GRID_CACHE: dict = {}


def _grid():
    if not _GRID_CACHE:
        _GRID_CACHE["v"] = _grid_tables()
    return _GRID_CACHE["v"]


def _three_way(line: int) -> np.ndarray:
    key = ("tw", line)
    if key not in _GRID_CACHE:
        _lh, _la, margin, _totals = _grid()
        win = sum(v for d, v in margin.items() if d + line > 0)
        draw = sum(v for d, v in margin.items() if d + line == 0)
        lose = sum(v for d, v in margin.items() if d + line < 0)
        _GRID_CACHE[key] = np.stack([win, draw, lose], axis=1)
    return _GRID_CACHE[key]


def fair_list(odds: Sequence[float | None]) -> list[float] | None:
    """十进制赔率 → 去水概率（只走 `prices.devig`）；有一项缺或 ≤1 → None。"""
    if any(o is None or o <= 1 for o in odds):
        return None
    from nutmeg.data.prices import devig

    fair = devig(dict(enumerate(odds)))
    return [fair[i] for i in range(len(odds))]


def solve(three: Sequence[float], line: int, ttg: Sequence[float]) -> tuple[float, float]:
    """去水三路（主胜/平/客胜，让球线 line）+ 去水总进球八档 → 网格上的 (λ主, λ客)。"""
    lh, la, _margin, totals = _grid()
    loss = ((_three_way(line) - np.asarray(three)[None, :]) ** 2).sum(1)
    loss = loss + ((totals - np.asarray(ttg)[None, :]) ** 2).sum(1)
    g = int(loss.argmin())
    return float(GRID[lh[g]]), float(GRID[la[g]])


OVER_WEIGHT = 2.0   # 同专题 `experiments/jqc_topic/model.solve(over25=…)`：一条大小球线的权重 ×2


def solve_over(three: Sequence[float], goal_line: float, over_p: float) -> tuple[float, float]:
    """去水三路（主胜/平/客胜，平手）+ 一条半球大小线的去水大球概率 → 网格上的 (λ主, λ客)。

    JQ1 修订（2026-12-16）的国际盘补价用：体彩没开这场时只有国际胜平负与一条大小球线，
    做法同专题历史回放（football-data 胜平负 + 大 2.5，权重 2），只是线可以不是 2.5。
    只收 x.5 线（整数线 / 四分之一线有走水，概率口径不同）。"""
    if goal_line % 1 != 0.5 or not 0 < goal_line < 7:
        raise ValueError(f"大小球线 {goal_line} 不是 0.5–6.5 的半球线")
    lh, la, _margin, totals = _grid()
    over = totals[:, int(goal_line) + 1:].sum(1)
    loss = ((_three_way(0) - np.asarray(three)[None, :]) ** 2).sum(1)
    loss = loss + OVER_WEIGHT * (over - float(over_p)) ** 2
    g = int(loss.argmin())
    return float(GRID[lh[g]]), float(GRID[la[g]])


def _cells1(lam: float) -> np.ndarray:
    p = np.array([math.exp(-lam) * lam ** k / math.factorial(k) for k in range(3)])
    return np.append(p, 1 - p.sum())


def joint(lh: float, la: float) -> np.ndarray:
    """同场 4×4 联合表：独立泊松 × 校正表 C，再归一（专题的 M2）。"""
    t = np.outer(_cells1(lh), _cells1(la)) * np.asarray(C_TRAIN)
    return t / t.sum()


def combos(tables: Sequence[np.ndarray]) -> np.ndarray:
    """4 张 4×4 表 → [4]*8 的组合概率（轴顺序＝主1 客1 主2 客2 …）。"""
    out = tables[0]
    for t in tables[1:]:
        out = np.multiply.outer(out, t)
    return out


# ── 大众模型 ──────────────────────────────────────────────────────────────────
def _theta(theta: Sequence[float] | None) -> np.ndarray:
    return np.asarray(CROWD_THETA if theta is None else theta, dtype=float)


def crowd_match_tables(tables, b: float = CROWD_B, theta=None) -> list[np.ndarray]:
    """按场分解的大众占比因子（逐场归一，乘起来就是组合的 share_hat）。"""
    th = _theta(theta)
    out = []
    for t in tables:
        w = (t ** b) * np.exp(th[:4][:, None] + th[4:][None, :])
        out.append(w / w.sum())
    return out


def crowd_logshare(tables, b: float = CROWD_B, theta=None) -> np.ndarray:
    """65,536 个组合的 log share_hat。"""
    out = None
    for lw in (np.log(s) for s in crowd_match_tables(tables, b, theta)):
        out = lw if out is None else np.add.outer(out, lw)
    return out


def type_counts(cells: Sequence[int]) -> np.ndarray:
    n = np.zeros(8)
    for k, c in enumerate(cells):
        n[(0 if k % 2 == 0 else 4) + int(c)] += 1
    return n


def log_share_of(tables, cells: Sequence[int], b: float = CROWD_B, theta=None) -> float:
    """一个组合（8 格下标）的 log share_hat。"""
    shares = crowd_match_tables(tables, b, theta)
    return float(sum(math.log(shares[k][cells[2 * k], cells[2 * k + 1]]) for k in range(4)))


def log_p_of(tables, cells: Sequence[int]) -> float:
    return float(sum(math.log(tables[k][cells[2 * k], cells[2 * k + 1]]) for k in range(4)))


# ── 纸面票 ────────────────────────────────────────────────────────────────────
SUBSETS = [tuple(i for i in range(4) if mask >> i & 1) for mask in range(1, 16)]


def _match_frontier(t: np.ndarray) -> dict:
    best: dict = {}
    for A in SUBSETS:
        for B in SUBSETS:
            s = len(A) * len(B)
            p = float(t[np.ix_(A, B)].sum())
            if s not in best or p > best[s][0]:
                best[s] = (p, A, B)
    return best


def best_rectangle(tables, K: int) -> list[tuple[int, ...]]:
    """R2：注数 ≤K 的单张复式里命中率最高的（按同场联合概率；每场 Pareto 前沿穷举）。"""
    fr = [_match_frontier(t) for t in tables]
    keys = [sorted(f) for f in fr]
    best: tuple = (0.0, None)
    for s0 in keys[0]:
        for s1 in keys[1]:
            if s0 * s1 > K:
                break
            for s2 in keys[2]:
                if s0 * s1 * s2 > K:
                    break
                for s3 in keys[3]:
                    if s0 * s1 * s2 * s3 > K:
                        break
                    p = fr[0][s0][0] * fr[1][s1][0] * fr[2][s2][0] * fr[3][s3][0]
                    if p > best[0]:
                        best = (p, [fr[0][s0][1:], fr[1][s1][1:], fr[2][s2][1:], fr[3][s3][1:]])
    sets: list[tuple[int, ...]] = []
    for A, B in best[1]:
        sets += [A, B]
    return sets


MU_GRID = (0, 0.25, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 20, 50)


def ev_rectangle(tables, shares, K: int, floor: float):
    """R2E：命中率 ≥ floor 的单张复式里模型期望回报最高的（拉格朗日 μ 从小到大试）。"""
    opts = []
    for t, sh in zip(tables, shares, strict=True):
        per: dict = {}
        for A in SUBSETS:
            for B in SUBSETS:
                n = len(A) * len(B)
                idx = np.ix_(A, B)
                per.setdefault(n, []).append(
                    (float(t[idx].sum()), float((t[idx] / sh[idx]).sum()), A, B))
        opts.append(per)
    for mu in MU_GRID:
        frs = []
        for per in opts:
            frs.append({n: max(lst, key=lambda o, mu=mu: math.log(o[1]) + mu * math.log(o[0]))
                        for n, lst in per.items()})
        best = None
        for s0 in sorted(frs[0]):
            for s1 in sorted(frs[1]):
                if s0 * s1 > K:
                    break
                for s2 in sorted(frs[2]):
                    if s0 * s1 * s2 > K:
                        break
                    for s3 in sorted(frs[3]):
                        if s0 * s1 * s2 * s3 > K:
                            break
                        ch = (frs[0][s0], frs[1][s1], frs[2][s2], frs[3][s3])
                        sc = sum(math.log(o[1]) + mu * math.log(o[0]) for o in ch)
                        if best is None or sc > best[0]:
                            best = (sc, ch)
        p = math.prod(o[0] for o in best[1])
        if p >= floor:
            sets: list[tuple[int, ...]] = []
            for o in best[1]:
                sets += [o[2], o[3]]
            return sets, mu
    return None, None


def rect_prob(tables, sets) -> float:
    return math.prod(float(tables[k][np.ix_(sets[2 * k], sets[2 * k + 1])].sum())
                     for k in range(4))


def rect_notes(sets) -> int:
    return math.prod(len(s) for s in sets)


def correct_count_dist(tables, sets) -> np.ndarray:
    """复式票：8 格里猜中几格的分布（同场用联合表）。下标＝猜中格数 0..8。"""
    dist = np.array([1.0])
    for k in range(4):
        t = tables[k]
        A, B = set(sets[2 * k]), set(sets[2 * k + 1])
        d = np.zeros(3)
        for i in range(4):
            for j in range(4):
                d[(i in A) + (j in B)] += t[i, j]
        dist = np.convolve(dist, d)
    return dist


def fmt_sets(sets) -> str:
    return "；".join(
        f"{'/'.join(CELLS[c] for c in sets[2 * k])}·{'/'.join(CELLS[c] for c in sets[2 * k + 1])}"
        for k in range(4))


def fmt_combo(cells: Sequence[int]) -> str:
    return " ".join(CELLS[c] for c in cells)


def build_tickets(tables, K: int = NOTES_384) -> dict:
    """三张纸面票：R2 / R2E（复式，存每队选格）与 E2（单式 K 注，存组合下标）。"""
    P = combos(tables)
    flat = P.ravel()
    LS = crowd_logshare(tables).ravel()
    shares = crowd_match_tables(tables)

    def rect_ev(sets) -> float:
        mask = np.zeros((4,) * 8, bool)
        mask[np.ix_(*sets)] = True
        m = mask.ravel()
        return float((flat[m] * PAYOUT / np.exp(LS[m])).sum() / rect_notes(sets))

    out: dict = {}
    r2 = best_rectangle(tables, K)
    r2e, mu = ev_rectangle(tables, shares, K, 0.5 * rect_prob(tables, r2))
    for name, sets in (("R2", r2), ("R2E", r2e)):
        if sets is None:
            out[name] = None
            continue
        dist = correct_count_dist(tables, sets)
        out[name] = {"kind": "rect", "sets": [list(map(int, s)) for s in sets],
                     "text": fmt_sets(sets), "notes": rect_notes(sets),
                     "p_hit": float(rect_prob(tables, sets)), "p_7": float(dist[7]),
                     "p_6": float(dist[6]), "ev_model": rect_ev(sets),
                     **({"mu": mu} if name == "R2E" else {})}
    pool = np.argpartition(-flat, 8 * K)[:8 * K]
    e2 = pool[np.argsort(-(np.log(flat[pool]) - LS[pool]), kind="stable")[:K]]
    e2 = e2[np.argsort(-flat[e2], kind="stable")]
    combos_e2 = [tuple(int(x) for x in np.unravel_index(int(i), (4,) * 8)) for i in e2]
    out["E2"] = {"kind": "singles", "combos": [list(c) for c in combos_e2], "notes": int(len(e2)),
                 "p_hit": float(flat[e2].sum()),
                 "ev_model": float((flat[e2] * PAYOUT / np.exp(LS[e2])).sum() / len(e2)),
                 "avg_zero_cells": float(np.mean([sum(1 for c in cmb if c == 0)
                                                  for cmb in combos_e2])),
                 "first10": [fmt_combo(c) for c in combos_e2[:10]]}
    return out


def ticket_hits(ticket: dict, cells: Sequence[int]) -> tuple[int, bool]:
    """(中了几格, 是否命中)。复式＝每队选格里含开出格的个数；
    单式＝K 注里与开出组合同格数最多的那注。"""
    if ticket["kind"] == "rect":
        right = sum(1 for k in range(8) if cells[k] in ticket["sets"][k])
        return right, right == 8
    best = max(sum(1 for a, b in zip(c, cells, strict=True) if a == b)
               for c in ticket["combos"])
    return best, best == 8


# ── ③：0 球格方向（前瞻期上重拟一个共同的「非 0 格」系数）────────────────────────
def lm(f, x0, iters: int = 60, eps: float = 1e-6) -> np.ndarray:
    """Levenberg–Marquardt（数值雅可比；仓库没有 scipy）。同专题 `analyze.lm`。"""
    x, lam = np.asarray(x0, float), 1e-2
    r = f(x)
    cost = float(r @ r)
    for _ in range(iters):
        jm = np.empty((len(r), len(x)))
        for k in range(len(x)):
            dx = np.zeros_like(x)
            dx[k] = eps
            jm[:, k] = (f(x + dx) - r) / eps
        g, H = jm.T @ r, jm.T @ jm
        while True:
            step = np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-12), -g)
            xn = x + step
            rn = f(xn)
            cn = float(rn @ rn)
            if cn < cost:
                x, r, cost, lam = xn, rn, cn, lam / 3
                break
            lam *= 4
            if lam > 1e8:
                return x
        if np.abs(step).max() < 1e-7:
            break
    return x


def fit_nonzero_kappa(rows: Sequence[tuple[list, Sequence[int], float]]) -> tuple[float, float]:
    """rows: [(4 张表, 开出 8 格, log 实际占比)] → (b, κ)。

    share ∝ P^b · exp(κ·非 0 格个数)，逐期归一；κ > 0＝大众在非 0 格上多押、0 球格少押
    （专题的「大众少买 0 球格」方向）。两参数最小二乘 on log share，同专题 `crowd_fit` 的写法。"""
    def resid(x):
        b, kappa = float(x[0]), float(x[1])
        th = np.full(8, kappa)
        th[0] = th[4] = 0.0
        out = []
        for tables, cells, ls in rows:
            zs = 0.0
            for t in tables:
                w = (t ** b) * np.exp(th[:4][:, None] + th[4:][None, :])
                zs += math.log(w.sum())
            pred = b * log_p_of(tables, cells) + float(type_counts(cells) @ th) - zs
            out.append(pred - ls)
        return np.array(out)

    x = lm(resid, np.r_[1.0, 0.0])
    return float(x[0]), float(x[1])
