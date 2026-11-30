# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""总进球线预筛·第一路：队伍特点与比赛重要性，能不能在市场隐含的进球分布之上再加信息（2026-11-20）。

背景：Jun 2026-11-20 问是否新加一条线，分析每场比赛的总进球，「需要更精确的总进球评估模型，
包括分析一支队伍的特点、比赛的重要性」；目标玩法＝足彩进球彩（每队 0/1/2/3+ 四格）或竞彩总进球
复选串（八档 0..7+）。本项目此前的软因子（队伍平局率、赛程损耗、近期状态、研究标签）回测后都是
「已被定价」。这一路只回答：在市场收盘价隐含的进球分布之上，队伍特点与比赛重要性还有没有增量。
只读分析，不登记 RSI，不出任何下注建议。

数据：football-data.co.uk，八个赛季 1920–2627、22 个联赛（`<根>/<赛季>/<联赛>.csv`）。
八个赛季的列名一致，每个赛季都用同一组列：
  赛果 FTHG / FTAG；收盘胜平负 AvgCH / AvgCD / AvgCA；收盘大小球 2.5 AvgC>2.5 / AvgC<2.5（均价）
  与 MaxC>2.5 / MaxC<2.5（最好价）；射门 HS / AS、射正 HST / AST（约 7% 的场次没有，都是低级别联赛）。
  缺赛果、缺收盘胜平负或缺收盘大小球均价的场丢掉（计数进结果）。

基准（市场）：收盘胜平负按比例去水得 (p主, p平, p客)，收盘大小球均价按比例去水得 p大。
  用 Dixon-Coles 比分矩阵（与 `nutmeg/decision/dcfit.py` 同一个 τ 校正，单边截到 10 球后归一）
  对每场精确解两个未知数 (λ主, λ客)，两个方程：矩阵的 P(总进球≥3)＝p大、矩阵的 P(主胜)−P(客胜)＝p主−p客
  （向量化牛顿法；不用 dcfit 的逐场坐标下降，55,000 场太慢）。平局概率不进方程，留作核对。
  ρ：在 1920–2122 三个赛季上按精确比分的对数似然在网格 −0.20…0.05（步长 0.01）里取最大，
  之后冻结，检验赛季不再动；dcfit 的默认值 −0.06 的似然一并报出作对照。
  由矩阵给三类目标的概率：① 大 / 小 2.5（即 p大本身）；② 总进球八档 0,1,…,6,7+；③ 每队进球四格 0/1/2/3+。

特征（全部只用该场之前的比赛，按日历日成组——同一天的比赛互相看不到）：
  att10 / att20     本队近 10 / 20 场「实际进球 − 市场隐含进球」之和 ÷ 10（÷ 20）（场次不够时等于向 0 收缩）
  odef10 / odef20   对手近 10 / 20 场「实际失球 − 市场隐含失球」之和 ÷ 10（÷ 20）
  over20 / oover20  本队 / 对手近 20 场「大 2.5 指示 − 市场 p大」之和 ÷ 20
  lg                本联赛本赛季到当天之前「实际总进球 − 市场隐含总进球」之和 ÷（场数 + 50）
  sh10 / sot10      本队近 10 场场均射门 / 射正（进攻）；osh10 / osot10 对手近 10 场场均被射门 / 被射正（防守）
                    近 10 场里有射门数据的不足 5 场 → 特征记训练段均值，另加缺失指示 sh_miss / osh_miss
模型：泊松回归，每队进球一行，log μ ＝ log λ市场（偏置项，系数固定为 1）＋ 截距 ＋ 主场指示 ＋ 特征
  （特征按训练段均值与标准差标准化；IRLS，岭 1e-6）。事先声明的嵌套候选：
  M0 只有截距与主场指示（纯再校准，用来把「再校准」与「队伍特点」分开）
  MA M0 ＋ att10 att20 odef10 odef20
  MB MA ＋ over20 oover20
  MC MB ＋ lg
  MD MC ＋ 射门八项（**主候选**——任务书列的全部特征；判读只按它）
  走步：检验赛季 s ∈ {2223, 2324, 2425, 2526}，各用 < s 的全部赛季训练；四个检验赛季合并判读。
  2627（未完赛季）用 ≤2526 训练，单列，不进判读。
  模型的各目标概率＝把 (μ主, μ客) 代回同一个比分矩阵（同一个 ρ）。

指标：全部按比赛日（日历日，跨联赛）聚类自助 2,000 次，种子 7，95% 区间。

冻结在跑之前的判读规则（任务书原文）：
- **Q1 形状**：市场基准本身在②③上准不准。出校准表（每档：隐含概率均值、实际频率、差、按比赛日聚类自助 95% 区间，n）。
  判读：某档差的区间不含 0 且 |差| ≥ 1.0pp → 记「形状偏」。
- **Q2 队伍特点**：只用赛前可得的信息造特征（全部滚动、只用该场之前的比赛）：球队近 10 / 20 场「实际进球 − 市场隐含进球」
  的残差均值（进 / 失分开）、近 20 场大 2.5 率 − 市场隐含大率、近 10 场射门与射正（进攻 / 防守）、联赛当季到当时为止的
  场均进球 − 市场隐含。模型＝以市场 log λ 为偏置项的泊松回归（每队进球一行），再加特征；按赛季走步（用 ≤s 赛季训练、
  s+1 检验；检验赛季 2223、2324、2425、2526 合并，2627 单列）。指标：检验段每队四格的多项对数损失之差（市场 − 模型，
  正＝模型更好）与大小 2.5 的对数损失之差，按比赛日聚类自助 95% 区间。判读：区间下界 > 0 → 「有增量信息」；否则「没有」。
  再看能不能付得起水：检验段里按「模型大 2.5 概率 − 市场去水概率」排序取最高十分位押大、最低十分位押小，分别按 `MaxC`
  （最好价）与 `AvgC`（均价）平注结算，回报的自助区间下界 > 0 → 「可交易」；只在 MaxC 成立而 AvgC 不成立要写明。
  （落实细节，跑之前定：十分位在合并的检验段上切；「可交易」按押大与押小合并的回报判，两边另单列；
  「有增量信息」对四格与大小 2.5 两个指标分别判，两个都报。）
- **Q3 比赛重要性**：赛前按当时积分榜算（榜自己用赛果滚出来）。看每类里「总进球 − 市场隐含总进球」的均值与区间，
  以及「有所争一方的进球残差」。判读：区间不含 0 且 |均值| ≥ 0.10 球 → 「市场没定价」；否则「已定价或量不出」。
  同时报每类的 n——n < 300 的类只报不判。
  近似（跑之前写死）：
  · 每队赛季总场次＝文件里该队最终的场数；某联赛赛季里场次最多的队不足 2×(队数−1) 的九成（疫情腰斩、2627 未完）
    → 整个联赛赛季不进 Q3。剩余场次 R＝总场次 − 赛前已赛场数（含本场）。「最后 5 轮」＝该队 R ≤ 5。
  · 排名按 积分 → 净胜球 → 进球 。降级线：队数 ≥ 14 的联赛取倒数 3 个名次为降级区，队数 < 14 取倒数 2 个。
    上线：顶级联赛（E0 SC0 D1 I1 SP1 F1 N1 B1 P1 T1 G1）取第 4 名，其余（E1 E2 E3 EC SC1 SC2 SC3 D2 I2 SP2 F2）取第 6 名。
  · 无欲（a）＝R ≤ 5，且 上线名次那支队的积分 − 本队积分 > 3R（追不上、且本队在线下），且
    本队积分 − 降级区最高那支队的积分 > 3R（降不了）。
  · 保级（b）＝R ≤ 5，且本队在降级线上下 3 分内（在区外：本队积分 − 降级区最高分 ≤ 3；在区内：安全区最低分 − 本队积分 ≤ 3）。
  · 争上（只用于 d）＝R ≤ 5，且本队与上线名次那支队（本队在线上时取线下第一名）积分差 ≤ 3。有所争＝保级 或 争上。
  · 比赛分类：a＝至少一方无欲；b＝至少一方保级；c＝两队都无欲；d＝一方有所争、另一方无欲。
    对照：全部进 Q3 的比赛、全部「双方 R ≤ 5」的比赛（看是不是只是赛季末的一般现象）。
  · 「有所争一方的进球残差」在 d 类里报（另报无欲一方的）；b 类里另报保级一方的进球残差。

事后（看过结果之后加的，单列在结果的 `posthoc`，不进判读）：a 类总进球残差按赛季拆；a 类 / c 类 / 最后 5 轮
无差别押大 2.5 按 AvgC 与 MaxC 的回报。

    uv run python experiments/prescreen/2026-11-20-goals-model-vs-market.py <football-data 根目录>
"""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

import numpy as np

G = 10                      # 单边截断
SEED, B = 7, 2000
RHO_GRID = [round(-0.20 + 0.01 * k, 2) for k in range(26)]
RHO_SEASONS = ("1920", "2021", "2122")
TEST = ("2223", "2324", "2425", "2526")
TOP = {"E0", "SC0", "D1", "I1", "SP1", "F1", "N1", "B1", "P1", "T1", "G1"}
FACT = np.array([math.factorial(k) for k in range(G + 1)], dtype=float)
KK = np.arange(G + 1)
TOT = KK[:, None] + KK[None, :]            # i+j
CELL4 = np.minimum(KK, 3)                  # 0/1/2/3+


# ── 读数 ────────────────────────────────────────────────────────────────────────────
def _f(row, key):
    try:
        v = float((row.get(key) or "").strip())
        return v if v > 0 or key in ("FTHG", "FTAG", "HS", "AS", "HST", "AST") else None
    except ValueError:
        return None


def load(root: Path):
    rows, dropped = [], defaultdict(int)
    for season_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for f in sorted(season_dir.glob("*.csv")):
            with open(f, encoding="latin-1") as fh:
                for r in csv.DictReader(fh):
                    r = {(k or "").lstrip("﻿"): v for k, v in r.items()}
                    hg, ag = _f(r, "FTHG"), _f(r, "FTAG")
                    if hg is None or ag is None:
                        continue
                    need = [_f(r, k) for k in ("AvgCH", "AvgCD", "AvgCA", "AvgC>2.5", "AvgC<2.5")]
                    if any(v is None or v <= 1.0 for v in need):
                        dropped[season_dir.name] += 1
                        continue
                    d = (r.get("Date") or "").strip()
                    try:
                        day = datetime.strptime(d, "%d/%m/%Y" if len(d) == 10 else "%d/%m/%y").date()
                    except ValueError:
                        dropped[season_dir.name] += 1
                        continue
                    rows.append({
                        "season": season_dir.name, "lg": f.stem, "day": day,
                        "home": (r.get("HomeTeam") or "").strip(), "away": (r.get("AwayTeam") or "").strip(),
                        "hg": int(hg), "ag": int(ag), "odds": need,
                        "maxo": _f(r, "MaxC>2.5"), "maxu": _f(r, "MaxC<2.5"),
                        "hs": _f(r, "HS"), "as": _f(r, "AS"), "hst": _f(r, "HST"), "ast": _f(r, "AST"),
                    })
    rows.sort(key=lambda x: (x["day"], x["lg"], x["home"]))
    return rows, dict(dropped)


# ── 比分矩阵（向量化）───────────────────────────────────────────────────────────────
def matrix(lh, la, rho):
    """(N, G+1, G+1)：Dixon-Coles，截到 G 球后归一。"""
    ph = np.exp(-lh)[:, None] * lh[:, None] ** KK[None, :] / FACT[None, :]
    pa = np.exp(-la)[:, None] * la[:, None] ** KK[None, :] / FACT[None, :]
    m = ph[:, :, None] * pa[:, None, :]
    m[:, 0, 0] *= 1 - lh * la * rho
    m[:, 0, 1] *= 1 + lh * rho
    m[:, 1, 0] *= 1 + la * rho
    m[:, 1, 1] *= 1 - rho
    m = np.maximum(m, 1e-12)
    return m / m.sum(axis=(1, 2), keepdims=True)


UP = np.triu(np.ones((G + 1, G + 1)), 1)   # j>i → 客胜
LO = np.tril(np.ones((G + 1, G + 1)), -1)  # i>j → 主胜
OVER = (TOT >= 3).astype(float)


def _targets(lh, la, rho):
    m = matrix(lh, la, rho)
    return (m * OVER).sum(axis=(1, 2)), (m * LO).sum(axis=(1, 2)) - (m * UP).sum(axis=(1, 2))


def solve(p_over, sup, rho, iters=40):
    """解 (λ主, λ客)：P(≥3)＝p_over，P(主胜)−P(客胜)＝sup。log 空间牛顿，数值雅可比，步长截断。"""
    n = len(p_over)
    x = np.log(np.full(n, 1.45) * np.exp(0.9 * sup))      # log λ主
    y = np.log(np.full(n, 1.15) * np.exp(-0.9 * sup))     # log λ客
    eps = 1e-5
    for _ in range(iters):
        f1, f2 = _targets(np.exp(x), np.exp(y), rho)
        r1, r2 = f1 - p_over, f2 - sup
        a1, a2 = _targets(np.exp(x + eps), np.exp(y), rho)
        b1, b2 = _targets(np.exp(x), np.exp(y + eps), rho)
        j11, j21 = (a1 - f1) / eps, (a2 - f2) / eps
        j12, j22 = (b1 - f1) / eps, (b2 - f2) / eps
        det = j11 * j22 - j12 * j21
        det = np.where(np.abs(det) < 1e-12, 1e-12, det)
        dx = (r1 * j22 - r2 * j12) / det
        dy = (j11 * r2 - j21 * r1) / det
        x -= np.clip(dx, -0.5, 0.5)
        y -= np.clip(dy, -0.5, 0.5)
        x, y = np.clip(x, -4, 2), np.clip(y, -4, 2)
    f1, f2 = _targets(np.exp(x), np.exp(y), rho)
    return np.exp(x), np.exp(y), np.maximum(np.abs(f1 - p_over), np.abs(f2 - sup))


def probs(lh, la, rho):
    """→ dict：over (N,)、tot8 (N,8)、h4 / a4 (N,4)、draw (N,)、eh / ea 期望进球。"""
    m = matrix(lh, la, rho)
    tot8 = np.stack([(m * (np.minimum(TOT, 7) == k)).sum(axis=(1, 2)) for k in range(8)], axis=1)
    mh, ma = m.sum(axis=2), m.sum(axis=1)
    h4 = np.stack([mh[:, CELL4 == k].sum(axis=1) for k in range(4)], axis=1)
    a4 = np.stack([ma[:, CELL4 == k].sum(axis=1) for k in range(4)], axis=1)
    return {"over": (m * OVER).sum(axis=(1, 2)), "tot8": tot8, "h4": h4, "a4": a4,
            "draw": np.trace(m, axis1=1, axis2=2), "eh": (mh * KK).sum(axis=1), "ea": (ma * KK).sum(axis=1)}


# ── 聚类自助 ────────────────────────────────────────────────────────────────────────
class Boot:
    def __init__(self, days):
        uniq = sorted(set(days))
        self.idx = np.array([{d: i for i, d in enumerate(uniq)}[d] for d in days])
        self.D = len(uniq)
        rng = np.random.default_rng(SEED)
        self.W = rng.multinomial(self.D, np.full(self.D, 1 / self.D), size=B).astype(float)  # (B, D)

    def ratio(self, num, den=None, mask=None):
        """Σnum / Σden 的点估计与 95% 区间（按日聚类）。num、den 是逐行数组；mask 选行。"""
        num = np.asarray(num, dtype=float)
        den = np.ones_like(num) if den is None else np.asarray(den, dtype=float)
        if mask is not None:
            num, den = num * mask, den * mask
        sn = np.bincount(self.idx, weights=num, minlength=self.D)
        sd = np.bincount(self.idx, weights=den, minlength=self.D)
        if sd.sum() == 0:
            return None
        point = sn.sum() / sd.sum()
        bd = self.W @ sd
        bs = (self.W @ sn)[bd > 0] / bd[bd > 0]
        lo, hi = np.percentile(bs, [2.5, 97.5])
        return {"mean": float(point), "ci": [float(lo), float(hi)], "n": int(round(sd.sum()))}


# ── 滚动特征与积分榜 ────────────────────────────────────────────────────────────────
def rolling_features(rows, eh, ea, p_over):
    """逐日成组：先用状态给当天所有比赛出特征，再把当天的结果并进状态。"""
    n = len(rows)
    names = ["att10", "att20", "odef10", "odef20", "over20", "oover20", "lg",
             "sh10", "sot10", "osh10", "osot10", "sh_miss", "osh_miss"]
    FH = np.zeros((n, len(names)))     # 主队进球那一行
    FA = np.zeros((n, len(names)))     # 客队进球那一行
    hist = defaultdict(lambda: {k: deque(maxlen=20) for k in ("att", "def", "over")}
                       | {k: deque(maxlen=10) for k in ("sh", "sot", "sha", "sota")})
    lg_state = defaultdict(lambda: [0.0, 0])

    def tail(dq, w):
        return sum(list(dq)[-w:]) / w

    def shots(dq_a, dq_b):
        a = [v for v in dq_a if v is not None]
        b = [v for v in dq_b if v is not None]
        if len(a) < 5:
            return np.nan, np.nan, 1.0
        return sum(a) / len(a), sum(b) / len(b), 0.0

    i = 0
    while i < n:
        j = i
        while j < n and rows[j]["day"] == rows[i]["day"]:
            j += 1
        for k in range(i, j):
            r = rows[k]
            H, A = hist[r["home"]], hist[r["away"]]
            s, c = lg_state[(r["season"], r["lg"])]
            lg = s / (c + 50)
            for F, T, O in ((FH, H, A), (FA, A, H)):
                sh, sot, miss = shots(T["sh"], T["sot"])
                osh, osot, omiss = shots(O["sha"], O["sota"])
                F[k] = [tail(T["att"], 10), tail(T["att"], 20), tail(O["def"], 10), tail(O["def"], 20),
                        tail(T["over"], 20), tail(O["over"], 20), lg, sh, sot, osh, osot, miss, omiss]
        for k in range(i, j):
            r = rows[k]
            H, A = hist[r["home"]], hist[r["away"]]
            ov = (1.0 if r["hg"] + r["ag"] >= 3 else 0.0) - p_over[k]
            H["att"].append(r["hg"] - eh[k]); H["def"].append(r["ag"] - ea[k]); H["over"].append(ov)
            A["att"].append(r["ag"] - ea[k]); A["def"].append(r["hg"] - eh[k]); A["over"].append(ov)
            H["sh"].append(r["hs"]); H["sot"].append(r["hst"]); H["sha"].append(r["as"]); H["sota"].append(r["ast"])
            A["sh"].append(r["as"]); A["sot"].append(r["ast"]); A["sha"].append(r["hs"]); A["sota"].append(r["hst"])
            st = lg_state[(r["season"], r["lg"])]
            st[0] += r["hg"] + r["ag"] - eh[k] - ea[k]; st[1] += 1
        i = j
    return names, FH, FA


def standings_flags(rows):
    """每场、每队的赛前状态：dead / releg / top（见脚本头的近似）；不进 Q3 的联赛赛季全部 None。"""
    n = len(rows)
    flags = [None] * n            # (home_state, away_state, both_last5)
    by = defaultdict(list)
    for k, r in enumerate(rows):
        by[(r["season"], r["lg"])].append(k)
    skipped = []
    for key, idxs in by.items():
        games = defaultdict(int)
        for k in idxs:
            games[rows[k]["home"]] += 1; games[rows[k]["away"]] += 1
        nt = len(games)
        if max(games.values()) < 0.9 * 2 * (nt - 1):
            skipped.append(f"{key[0]}/{key[1]}")
            continue
        nrel = 3 if nt >= 14 else 2
        topline = 4 if key[1] in TOP else 6
        tab = {t: [0, 0, 0, 0] for t in games}        # pts, gd, gf, played
        i = 0
        while i < len(idxs):
            j = i
            while j < len(idxs) and rows[idxs[j]]["day"] == rows[idxs[i]]["day"]:
                j += 1
            order = sorted(tab, key=lambda t: (-tab[t][0], -tab[t][1], -tab[t][2], t))
            rank = {t: p + 1 for p, t in enumerate(order)}
            pts_at = lambda p: tab[order[p - 1]][0]
            rel_top = pts_at(nt - nrel + 1)          # 降级区最高分
            safe_low = pts_at(nt - nrel)             # 安全区最低分
            for k in idxs[i:j]:
                r = rows[k]
                st = []
                for t in (r["home"], r["away"]):
                    p, played = tab[t][0], tab[t][3]
                    R = games[t] - played
                    s = {"R": R, "dead": False, "releg": False, "top": False}
                    if R <= 5:
                        in_zone = rank[t] > nt - nrel
                        above = rank[t] <= topline
                        cant_up = (not above) and (pts_at(topline) - p > 3 * R)
                        safe = (not in_zone) and (p - rel_top > 3 * R)
                        s["dead"] = cant_up and safe
                        s["releg"] = (p - rel_top <= 3) if not in_zone else (safe_low - p <= 3)
                        other = pts_at(topline + 1) if above else pts_at(topline)
                        s["top"] = abs(p - other) <= 3
                    st.append(s)
                flags[k] = (st[0], st[1], st[0]["R"] <= 5 and st[1]["R"] <= 5)
            for k in idxs[i:j]:
                r = rows[k]
                h, a = tab[r["home"]], tab[r["away"]]
                h[0] += 3 if r["hg"] > r["ag"] else (1 if r["hg"] == r["ag"] else 0)
                a[0] += 3 if r["ag"] > r["hg"] else (1 if r["hg"] == r["ag"] else 0)
                h[1] += r["hg"] - r["ag"]; a[1] += r["ag"] - r["hg"]
                h[2] += r["hg"]; a[2] += r["ag"]; h[3] += 1; a[3] += 1
            i = j
    return flags, sorted(skipped)


# ── 泊松回归（带偏置项）────────────────────────────────────────────────────────────
def poisson_fit(X, y, offset, iters=50):
    beta = np.zeros(X.shape[1])
    for _ in range(iters):
        mu = np.exp(offset + X @ beta)
        grad = X.T @ (y - mu)
        H = (X * mu[:, None]).T @ X + 1e-6 * np.eye(X.shape[1])
        step = np.linalg.solve(H, grad)
        beta += step
        if np.max(np.abs(step)) < 1e-9:
            break
    mu = np.exp(offset + X @ beta)
    cov = np.linalg.inv((X * mu[:, None]).T @ X + 1e-6 * np.eye(X.shape[1]))
    return beta, np.sqrt(np.diag(cov))


MODELS = {
    "M0": [],
    "MA": ["att10", "att20", "odef10", "odef20"],
    "MB": ["att10", "att20", "odef10", "odef20", "over20", "oover20"],
    "MC": ["att10", "att20", "odef10", "odef20", "over20", "oover20", "lg"],
    "MD": ["att10", "att20", "odef10", "odef20", "over20", "oover20", "lg",
           "sh10", "sot10", "osh10", "osot10", "sh_miss", "osh_miss"],
}
PRIMARY = "MD"


def design(names, FH, FA, cols, train_mask):
    """两行一场（主队进球行、客队进球行）。返回 X_home, X_away 与标准化参数。"""
    ci = [names.index(c) for c in cols]
    Xh, Xa = FH[:, ci].copy(), FA[:, ci].copy()
    stack = np.vstack([Xh[train_mask], Xa[train_mask]]) if cols else np.zeros((1, 0))
    mean = np.nanmean(stack, axis=0) if cols else np.zeros(0)
    for X in (Xh, Xa):
        for c in range(len(cols)):
            X[np.isnan(X[:, c]), c] = mean[c]
    stack = np.vstack([Xh[train_mask], Xa[train_mask]]) if cols else np.zeros((1, 0))
    sd = stack.std(axis=0) if cols else np.zeros(0)
    sd = np.where(sd < 1e-9, 1.0, sd)
    Xh, Xa = (Xh - mean) / sd, (Xa - mean) / sd
    n = len(FH)
    Xh = np.hstack([np.ones((n, 1)), np.ones((n, 1)), Xh])      # 截距、主场
    Xa = np.hstack([np.ones((n, 1)), np.zeros((n, 1)), Xa])
    return Xh, Xa, mean, sd


def main(root: str) -> int:
    rows, dropped = load(Path(root))
    n = len(rows)
    season = np.array([r["season"] for r in rows])
    days = [r["day"] for r in rows]
    hg = np.array([r["hg"] for r in rows]); ag = np.array([r["ag"] for r in rows])
    odds = np.array([r["odds"] for r in rows])
    inv = 1 / odds[:, :3]; fair = inv / inv.sum(axis=1, keepdims=True)
    io, iu = 1 / odds[:, 3], 1 / odds[:, 4]
    p_over = io / (io + iu)
    sup = fair[:, 0] - fair[:, 2]
    out = {"data": {"matches": n, "dropped_no_closing_odds": dropped,
                    "by_season": {s: int((season == s).sum()) for s in sorted(set(season))},
                    "overround_1x2_mean": float(inv.sum(axis=1).mean() - 1),
                    "overround_ou_mean": float((io + iu).mean() - 1)}}

    # ρ：只用 1920–2122
    rho_mask = np.isin(season, RHO_SEASONS)
    ll = {}
    for rho in RHO_GRID + [-0.06]:
        lh, la, err = solve(p_over[rho_mask], sup[rho_mask], rho)
        m = matrix(lh, la, rho)
        ll[rho] = float(np.log(m[np.arange(rho_mask.sum()), np.minimum(hg[rho_mask], G),
                                 np.minimum(ag[rho_mask], G)]).mean())
    rho = max(RHO_GRID, key=lambda r: ll[r])
    out["rho"] = {"chosen": rho, "fit_seasons": list(RHO_SEASONS), "n": int(rho_mask.sum()),
                  "mean_loglik_by_rho": {str(k): round(v, 6) for k, v in sorted(ll.items())},
                  "dcfit_default_-0.06": round(ll[-0.06], 6)}

    lh, la, err = solve(p_over, sup, rho)
    P = probs(lh, la, rho)
    out["solve"] = {"max_abs_error": float(err.max()), "lambda_home_mean": float(lh.mean()),
                    "lambda_away_mean": float(la.mean()),
                    "draw_model_minus_market_pp": float((P["draw"] - fair[:, 1]).mean() * 100),
                    "draw_abs_gap_pp_mean": float(np.abs(P["draw"] - fair[:, 1]).mean() * 100)}
    boot = Boot(days)
    tot = np.minimum(hg + ag, 7)
    h4c, a4c = np.minimum(hg, 3), np.minimum(ag, 3)

    # ── Q1 校准 ──
    def calib(mask, label):
        tab = {"n": int(mask.sum()), "total8": [], "team4_home": [], "team4_away": [], "team4_both": []}
        for k in range(8):
            d = boot.ratio(((tot == k) - P["tot8"][:, k]) * 100, mask=mask)
            tab["total8"].append({"bin": "7+" if k == 7 else str(k),
                                  "implied_pct": float(P["tot8"][mask, k].mean() * 100),
                                  "actual_pct": float((tot[mask] == k).mean() * 100),
                                  "diff_pp": d["mean"], "ci": d["ci"],
                                  "shape_bias": bool((d["ci"][0] > 0 or d["ci"][1] < 0) and abs(d["mean"]) >= 1.0)})
        for name, cells, pm in (("team4_home", h4c, P["h4"]), ("team4_away", a4c, P["a4"])):
            for k in range(4):
                d = boot.ratio(((cells == k) - pm[:, k]) * 100, mask=mask)
                tab[name].append({"cell": "3+" if k == 3 else str(k),
                                  "implied_pct": float(pm[mask, k].mean() * 100),
                                  "actual_pct": float((cells[mask] == k).mean() * 100),
                                  "diff_pp": d["mean"], "ci": d["ci"],
                                  "shape_bias": bool((d["ci"][0] > 0 or d["ci"][1] < 0) and abs(d["mean"]) >= 1.0)})
        for k in range(4):
            num = (((h4c == k) - P["h4"][:, k]) + ((a4c == k) - P["a4"][:, k])) * 100
            d = boot.ratio(num, den=np.full(n, 2.0), mask=mask)
            tab["team4_both"].append({"cell": "3+" if k == 3 else str(k),
                                      "implied_pct": float((P["h4"][mask, k].mean() + P["a4"][mask, k].mean()) * 50),
                                      "actual_pct": float(((h4c[mask] == k).mean() + (a4c[mask] == k).mean()) * 50),
                                      "diff_pp": d["mean"], "ci": d["ci"],
                                      "shape_bias": bool((d["ci"][0] > 0 or d["ci"][1] < 0) and abs(d["mean"]) >= 1.0)})
        d = boot.ratio(((hg + ag >= 3) - p_over) * 100, mask=mask)
        tab["over25"] = {"implied_pct": float(p_over[mask].mean() * 100),
                         "actual_pct": float((hg[mask] + ag[mask] >= 3).mean() * 100), "diff_pp": d["mean"], "ci": d["ci"]}
        d = boot.ratio(hg + ag - P["eh"] - P["ea"], mask=mask)
        tab["total_goals_residual"] = {"mean": d["mean"], "ci": d["ci"]}
        d = boot.ratio(((hg == ag) - P["draw"]) * 100, mask=mask)
        tab["draw_model"] = {"diff_pp": d["mean"], "ci": d["ci"]}
        return tab

    allm = np.ones(n, dtype=bool)
    out["Q1"] = {"all_seasons": calib(allm, "all"),
                 "test_seasons_2223_2526": calib(np.isin(season, TEST), "test"),
                 "rho_fit_seasons_1920_2122": calib(rho_mask, "rho")}

    # ── Q2 ──
    names, FH, FA = rolling_features(rows, P["eh"], P["ea"], p_over)
    y_h, y_a = hg.astype(float), ag.astype(float)
    off_h, off_a = np.log(lh), np.log(la)
    maxo = np.array([r["maxo"] or np.nan for r in rows]); maxu = np.array([r["maxu"] or np.nan for r in rows])
    avgo, avgu = odds[:, 3], odds[:, 4]
    is_over = (hg + ag >= 3)

    def ll4(pm, cells):
        return -np.log(np.clip(pm[np.arange(n), cells], 1e-12, 1))

    base_ll_h, base_ll_a = ll4(P["h4"], h4c), ll4(P["a4"], a4c)
    base_ll_ou = -np.log(np.where(is_over, p_over, 1 - p_over))
    base_ll_t8 = -np.log(np.clip(P["tot8"][np.arange(n), tot], 1e-12, 1))
    order_seasons = sorted(set(season))
    q2 = {}
    preds = {}
    for name, cols in MODELS.items():
        mu_h, mu_a = np.full(n, np.nan), np.full(n, np.nan)
        coefs = {}
        for s in list(TEST) + ["2627"]:
            train = np.isin(season, [x for x in order_seasons if x < s])
            test = season == s
            Xh, Xa, mean, sd = design(names, FH, FA, cols, train)
            beta, se = poisson_fit(np.vstack([Xh[train], Xa[train]]),
                                   np.concatenate([y_h[train], y_a[train]]),
                                   np.concatenate([off_h[train], off_a[train]]))
            mu_h[test] = np.exp(off_h[test] + Xh[test] @ beta)
            mu_a[test] = np.exp(off_a[test] + Xa[test] @ beta)
            coefs[s] = {c: {"beta": round(float(b), 5), "se": round(float(e), 5), "z": round(float(b / e), 2)}
                        for c, b, e in zip(["intercept", "home"] + cols, beta, se)}
            coefs[s]["_train_rows"] = int(2 * train.sum())
            if cols:
                coefs[s]["_feature_sd"] = {c: round(float(v), 5) for c, v in zip(cols, sd)}
        done = ~np.isnan(mu_h)
        PM = {k: np.full_like(v, np.nan) for k, v in P.items()}
        pm = probs(mu_h[done], mu_a[done], rho)
        for k in PM:
            PM[k][done] = pm[k]
        preds[name] = PM
        res = {"coefs_by_test_season": coefs}
        for label, mask in (("test_2223_2526", np.isin(season, TEST)), ("holdout_2627", season == "2627"),
                            *[(f"season_{s}", season == s) for s in TEST]):
            safe = lambda a: np.where(mask, a, 0.0)
            d4 = safe(base_ll_h - ll4(np.nan_to_num(PM["h4"], nan=0.25), h4c)) + \
                 safe(base_ll_a - ll4(np.nan_to_num(PM["a4"], nan=0.25), a4c))
            mo = np.nan_to_num(PM["over"], nan=0.5)
            dou = safe(base_ll_ou + np.log(np.where(is_over, mo, 1 - mo)))
            dt8 = safe(base_ll_t8 + np.log(np.clip(np.nan_to_num(PM["tot8"], nan=0.125)[np.arange(n), tot], 1e-12, 1)))
            r4 = boot.ratio(d4, den=np.full(n, 2.0), mask=mask)
            rou = boot.ratio(dou, mask=mask)
            rt8 = boot.ratio(dt8, mask=mask)
            res[label] = {
                "n_matches": int(mask.sum()),
                "team4_logloss_market": float((base_ll_h[mask].mean() + base_ll_a[mask].mean()) / 2),
                "team4_logloss_gain": r4["mean"], "team4_ci": r4["ci"],
                "team4_incremental": bool(r4["ci"][0] > 0),
                "ou25_logloss_market": float(base_ll_ou[mask].mean()),
                "ou25_logloss_gain": rou["mean"], "ou25_ci": rou["ci"],
                "ou25_incremental": bool(rou["ci"][0] > 0),
                "total8_logloss_gain": rt8["mean"], "total8_ci": rt8["ci"],
            }
        # 付水：合并检验段的十分位
        mask = np.isin(season, TEST) & ~np.isnan(maxo) & ~np.isnan(maxu)
        edge = PM["over"] - p_over
        lo_q, hi_q = np.percentile(edge[mask], [10, 90])
        bet_o = mask & (edge >= hi_q); bet_u = mask & (edge <= lo_q)
        trade = {"edge_p10": float(lo_q), "edge_p90": float(hi_q)}
        for price, po, pu in (("MaxC", maxo, maxu), ("AvgC", avgo, avgu)):
            ro = np.where(is_over, np.nan_to_num(po) - 1, -1.0)
            ru = np.where(~is_over, np.nan_to_num(pu) - 1, -1.0)
            both = np.where(bet_o, ro, 0.0) + np.where(bet_u, ru, 0.0)
            a = boot.ratio(ro, mask=bet_o); b_ = boot.ratio(ru, mask=bet_u)
            c = boot.ratio(both, den=(bet_o | bet_u).astype(float))
            trade[price] = {"over_side": a, "under_side": b_, "combined": c,
                            "tradable": bool(c["ci"][0] > 0)}
        # 对照：全部检验段无差别押大 / 押小的回报（＝水位）
        trade["blanket_AvgC_over"] = boot.ratio(np.where(is_over, avgo - 1, -1.0), mask=mask)
        trade["blanket_AvgC_under"] = boot.ratio(np.where(~is_over, avgu - 1, -1.0), mask=mask)
        trade["blanket_MaxC_over"] = boot.ratio(np.where(is_over, np.nan_to_num(maxo) - 1, -1.0), mask=mask)
        trade["blanket_MaxC_under"] = boot.ratio(np.where(~is_over, np.nan_to_num(maxu) - 1, -1.0), mask=mask)
        res["tradable_test_2223_2526"] = trade
        q2[name] = res
    # 主候选最强特征的效应：+1 个标准差 → 进球强度变化、平均一场的 P(大 2.5) 变化
    last = q2[PRIMARY]["coefs_by_test_season"]["2627"]
    feats = [c for c in MODELS[PRIMARY]]
    strongest = max((c for c in feats if not c.endswith("_miss")), key=lambda c: abs(last[c]["z"]))
    b = last[strongest]["beta"]
    m0 = probs(np.array([lh.mean()]), np.array([la.mean()]), rho)["over"][0]
    m1 = probs(np.array([lh.mean() * math.exp(b)]), np.array([la.mean()]), rho)["over"][0]
    c4a = probs(np.array([lh.mean()]), np.array([la.mean()]), rho)["h4"][0]
    c4b = probs(np.array([lh.mean() * math.exp(b)]), np.array([la.mean()]), rho)["h4"][0]
    q2["strongest_feature_primary"] = {
        "fit": "train ≤2526（给 2627 用的那次拟合）", "feature": strongest, **last[strongest],
        "raw_sd": last["_feature_sd"][strongest],
        "plus_1sd_team_goal_rate_pct": round((math.exp(b) - 1) * 100, 2),
        "plus_1sd_over25_pp_avg_match_one_team": round(float(m1 - m0) * 100, 2),
        "plus_1sd_team_cells_pp": [round(float(x) * 100, 2) for x in (c4b - c4a)],
    }
    q2["primary"] = PRIMARY
    out["Q2"] = q2

    # ── Q3 ──
    flags, skipped = standings_flags(rows)
    res_tot = hg + ag - P["eh"] - P["ea"]
    res_h, res_a = hg - P["eh"], ag - P["ea"]
    inq3 = np.array([f is not None for f in flags])
    def fl(side, key):
        return np.array([bool(f[side][key]) if f is not None else False for f in flags])
    dead_h, dead_a = fl(0, "dead"), fl(1, "dead")
    rel_h, rel_a = fl(0, "releg"), fl(1, "releg")
    top_h, top_a = fl(0, "top"), fl(1, "top")
    last5 = np.array([bool(f[2]) if f is not None else False for f in flags])
    fight_h, fight_a = (rel_h | top_h) & ~dead_h, (rel_a | top_a) & ~dead_a
    cls = {
        "all_q3_matches": inq3,
        "both_last5": last5,
        "a_any_dead": dead_h | dead_a,
        "b_any_releg_fight": rel_h | rel_a,
        "c_both_dead": dead_h & dead_a,
        "d_one_fighting_one_dead": (fight_h & dead_a) | (fight_a & dead_h),
        "last5_neither_dead_nor_fighting_pair": last5 & ~(dead_h | dead_a) & ~(rel_h | rel_a),
    }
    q3 = {"skipped_league_seasons": skipped, "classes": {}}
    def judge(d):
        if d is None:
            return None
        d = dict(d)
        d["judged"] = d["n"] >= 300
        d["unpriced"] = bool(d["judged"] and (d["ci"][0] > 0 or d["ci"][1] < 0) and abs(d["mean"]) >= 0.10)
        return d
    for name, mask in cls.items():
        q3["classes"][name] = {"total_goals_residual": judge(boot.ratio(res_tot, mask=mask)),
                               "implied_total_mean": float((P["eh"] + P["ea"])[mask].mean()) if mask.any() else None,
                               "over25_diff_pp": boot.ratio(((hg + ag >= 3) - p_over) * 100, mask=mask)}
    # 队伍层的进球残差（主客两行合并）
    def team_resid(mh, ma):
        num = np.where(mh, res_h, 0.0) + np.where(ma, res_a, 0.0)
        den = mh.astype(float) + ma.astype(float)
        return judge(boot.ratio(num, den=den))
    dm = cls["d_one_fighting_one_dead"]
    q3["team_level"] = {
        "d_fighting_side_goal_residual": team_resid(dm & fight_h & dead_a, dm & fight_a & dead_h),
        "d_dead_side_goal_residual": team_resid(dm & dead_h & fight_a, dm & dead_a & fight_h),
        "a_dead_team_goal_residual": team_resid(dead_h, dead_a),
        "a_dead_team_conceded_residual": team_resid(dead_a, dead_h),     # 无欲方的失球＝对手的进球
        "b_releg_team_goal_residual": team_resid(rel_h, rel_a),
        "b_releg_team_conceded_residual": team_resid(rel_a, rel_h),
        "top_fight_team_goal_residual": team_resid(top_h & ~dead_h, top_a & ~dead_a),
    }
    out["Q3"] = q3

    # ── 事后（看过 Q3 结果之后加的，不进判读）──────────────────────────────────────────
    # a 类（至少一方无欲）总进球残差 +0.086、区间不含 0 但没到 0.10 的门槛：补看两件事——
    # 按赛季是否稳定；在这些场无差别押大 2.5 付不付得起水。
    post = {"note": "事后：看过 Q3 结果之后加的，不进冻结判读；Q3 一共看了 7 个比赛类 + 7 个队伍层读数"}
    am = cls["a_any_dead"]
    post["a_any_dead_by_season"] = {
        s: boot.ratio(res_tot, mask=am & (season == s)) for s in sorted(set(season)) if (am & (season == s)).any()}
    have = ~np.isnan(maxo)
    for label, mask in (("a_any_dead", am), ("c_both_dead", cls["c_both_dead"]), ("both_last5", last5)):
        post[f"over25_blanket_{label}"] = {
            "AvgC": boot.ratio(np.where(is_over, avgo - 1, -1.0), mask=mask),
            "MaxC": boot.ratio(np.where(is_over, np.nan_to_num(maxo) - 1, -1.0), mask=mask & have)}
    out["posthoc"] = post

    dest = Path(__file__).with_suffix(".json")
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"matches {n}  rho {rho}  solve max err {err.max():.2e}  → {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
