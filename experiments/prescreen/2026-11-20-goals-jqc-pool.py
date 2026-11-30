# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""足彩「4 场进球彩」的奖池结构：公众把钱压在哪些格上（2026-11-20，「总进球线」预筛第三路）。

背景：Jun 2026-11-20 提出新开一条总进球线，目标玩法之一是进球彩（4 场 8 队，每队进球选
0/1/2/3+ 一格，8 格全中为一等奖，奖池制，返奖 64%）。奖池制里模型准不准不够，要看公众
压得比真实概率少的组合在哪。此前（2026-11-17）只做过「按结果构成回归 log 奖金 R²=0.06」。

数据：官方历史接口 gameNo=94（与 `nutmeg/decision/zucai_official.py` 同一个历史页接口，只读抓取，
原始响应缓存在仓库与生产数据目录之外，`--cache` 给路径；`--fetch` 才联网）。赛前概率两处来源：
  · 板面：`<data>/jczq/daily/<日>/sporttery_markets.json`（体彩胜平负 / 让球 + 总进球八档，
    按官方 `infohubMatchId`＝板面 `matchId` 对；取含这场的最后一天快照）
  · 外部：`<data>/external/football-data/<赛季>/<联赛>.csv`（收盘均价胜平负 + 大小球 2.5，
    按 联赛 + 日期（北京日或前一日）+ 全场比分 对，同分多场时用别名表认主队）
  每场解成独立泊松 (λ主, λ客)（近似：不带同场相关），每队四格概率＝泊松 0/1/2 与 3+。

四问与**冻结在看结果之前的判读规则**（跑出来之后不许改门槛；事后加的变体单列标「事后」）：
  A 底数（只描述，无门槛）：销量、一等奖注数、单注奖金、空奖 / 滚存、其他奖级；
    格子基础频率（主 / 客 × 0/1/2/3+）；同场两队格的 4×4 联合表对独立的偏离。
  B 公众压在哪：公众对开出组合的投注占比 share＝一等奖注数 ÷（销量 ÷ 2）。
    log(share) 对「开出组合里各类格的个数」（主0/主1/主2/主3+/客0/客1/客2/客3+）做线性回归
    （无截距；exp(系数)＝公众在该类格上的平均占比）。按时间留出：前 70% 期拟合、后 30% 期检验。
    **判读：检验段 R² < 0.15 → 「构成几乎不解释公众占比，光靠格子类型挑不出冷门组合」；
    ≥ 0.15 才往下谈哪类格偏冷（公众占比 < 实际频率）。**
    主口径＝全部可用期（无作废格、有中奖注；销量缺的旧期用 一等奖总额 ÷ 0.64 反推，标出）。
    事前定的两个变体（只报不判）：V1＝2019 年起；V2＝只用官方报了销量的期。
  C 加上场次信息：报能对上赛前概率的期数与对法。**对得上 ≥ 150 期才做回归**：
    log(share) = a + b·log(P_m)，P_m＝市场隐含的开出组合概率（8 格相乘）。
    **判读：b 的 95% 区间上界 < 1 → 「公众过度集中，冷组合有溢价」；区间含 1 → 「公众≈市场」。**
    （区间下界 > 1 → 「公众比市场更分散」。）区间用按期自助 5000 次，种子 7。
    主口径＝两处来源合并（同一期两处都有时用板面）；分来源各报一遍，只报不判。
    对不上 150 期 → 写「这一步做不了，需要先补历史对阵」。
  D 一张票的账（算术，无门槛）：单式与常见复式的命中率量级、成本；返奖 64% 下回本条件。
    附一个事前定的回放（只报不判）：每期买市场概率最高的 K 个组合（K＝1 / 16 / 256）与
    「每格选最可能的两格」（256 注），按官方单注奖金算实现回报（不含派奖活动的加奖，
    未扣单注万元以上的 20% 个税，未计自己这注对奖池的稀释）。

已知的软肋（写在前面）：C 的回归自变量 log(P_m) 带测量误差（独立泊松近似、收盘价≠公众看到的价），
误差会把斜率往 0 拉——也就是往「公众过度集中」的方向偏。脚本另报一个不靠斜率的量：
按 P_m 三分位看 log(share) − log(P_m) 的中位数。空奖期（没人中）进不了对数回归，
它们正是公众占比最低的组合，丢掉它们同样会把斜率拉低——空奖期数单报。

第一轮跑完之后加的（全部标「事后」，不参与上面的判读；第一轮的数原样留在结果的 `first_run` 里）：
  · 事后更正（方向用语）：上面 C 的门槛是「斜率与 1 比」，这个不动；但规则里配的文字说反了。
    share ∝ P_m^b，b < 1 是公众比市场**摊得更平**（冷组合上的钱比它的概率多，冷组合更不值）；
    b > 1 才是公众比市场**更集中在热门组合**（冷组合上的钱比它的概率少）。结果里同时给
    `verdict_as_frozen`（按冻结文字机械套出来的）与 `reading`（按算术的正确读法）。
  · 事后（对法）：第一轮外部表按「同分唯一」对行，同分多场且别名表认不出主队的期被丢掉
    （常见比分更容易同分 → 样本偏向少见比分）。第二轮用第一轮已对上的行学一张
    「联赛 + 中文简称 → football-data 队名」表，再去认同分多场的行。门槛与回归不变。
  · 事后 E1：log(share) − log(P_m) 对各类格个数回归（公众相对市场在哪类格上多压 / 少压），
    同样前 70% 拟合、后 30% 检验，只报不判。
  · 事后 E2：share ÷ P_m 的均值（P_m 若为真，开出组合上的期望应为 1）与「每格前两格」命中率
    的模型值对实现值——都是对 P_m 尺度的健全性检查。
  · 事后 E3：对上的场，主客四格联合表的 实际 ÷ 市场独立泊松预测（独立近似错在哪几格）。
  · 事后 E4（看到 E2 里 P_m 偏平之后加的）：格级锐度 γ——真实格概率 ∝ p^γ 的最大似然
    （γ > 1＝真实分布比本脚本的 P_m 更尖），按期自助 1000 次；再把 P_m 按 γ 调尖后重跑 C 的
    斜率。用同一批期既估 γ 又重跑斜率，是样本内的，只当「C 的结论对 P_m 偏平有多敏感」看。

    uv run python experiments/prescreen/2026-11-20-goals-jqc-pool.py <data_dir> --cache <dir> [--fetch]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import date, timedelta
from itertools import product
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
OUT = HERE.with_suffix(".json")
URL = ("https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry"
       "?gameNo=94&provinceId=0&pageSize=100&isVerify=1&pageNo={n}")
PAYOUT = 0.64
SEED, BOOT = 7, 5000
CELLS = ("0", "1", "2", "3+")
TYPES = [f"{side}{c}" for side in ("主", "客") for c in CELLS]
FD_DIV = {"英超": "E0", "英冠": "E1", "英甲": "E2", "英乙": "E3", "德甲": "D1", "德乙": "D2",
          "意甲": "I1", "意乙": "I2", "西甲": "SP1", "西乙": "SP2", "法甲": "F1", "法乙": "F2",
          "荷甲": "N1", "葡超": "P1", "比甲": "B1", "苏超": "SC0", "土超": "T1", "希腊超": "G1"}


# ── 取数 ────────────────────────────────────────────────────────────────────────
def fetch(cache: Path) -> None:
    from nutmeg.data.http import SPORTTERY_REFERER, get_json

    cache.mkdir(parents=True, exist_ok=True)
    pages, n = None, 1
    while pages is None or n <= pages:
        target = cache / f"page-{n:04d}.json"
        if not target.exists():
            for attempt in range(3):
                try:
                    doc = get_json(URL.format(n=n), referer=SPORTTERY_REFERER, timeout=20)
                    if not (doc.get("value") or {}).get("list"):
                        raise ValueError("空列表")
                    target.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                    break
                except Exception as exc:  # noqa: BLE001
                    print(f"page {n} attempt {attempt}: {exc!r}"[:200], file=sys.stderr)
                    time.sleep(5 * (attempt + 1))
            time.sleep(1.5)
        if target.exists() and pages is None:
            pages = int(json.loads(target.read_text(encoding="utf-8"))["value"]["pages"])
        elif pages is None:
            raise SystemExit("第一页就抓不到")
        n += 1


def _num(raw) -> float | None:
    if raw in (None, "", {}):
        return None
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return None


def _cell(tok: str) -> int | None:
    tok = tok.strip().replace("＋", "+")
    if tok == "*":
        return None
    return 3 if tok.startswith("3") else int(tok)


def _s(raw) -> str:
    return raw if isinstance(raw, str) else ""


def load_issues(cache: Path) -> list[dict]:
    rows = []
    for page in sorted(cache.glob("page-*.json")):
        rows += json.loads(page.read_text(encoding="utf-8"))["value"]["list"]
    out, seen = [], set()
    for r in rows:
        num = str(r["lotteryDrawNum"])
        if num in seen:
            continue
        seen.add(num)
        toks = str(r.get("lotteryDrawResult") or "").split()
        if len(toks) != 8:
            continue
        levels = r.get("prizeLevelList") or []
        first = next((p for p in levels if p.get("prizeLevel") == "一等奖"), None)
        extra = [p for p in levels if p.get("prizeLevel") != "一等奖"]
        matches = []
        for m in r.get("matchList") or []:
            mid = m.get("infohubMatchId")
            matches.append({"league": _s(m.get("matchName")), "start": _s(m.get("startTime")),
                            "home": re.sub(r"\s+", "", _s(m.get("masterTeamName"))),
                            "away": re.sub(r"\s+", "", _s(m.get("guestTeamName"))),
                            "score": _s(m.get("czScore")),
                            "mid": str(mid) if isinstance(mid, (int, str)) and mid else ""})
        out.append({
            "issue": num, "draw_date": _s(r.get("lotteryDrawTime")),
            "cells": [_cell(t) for t in toks],
            "sales": _num(r.get("totalSaleAmount")),
            "count": _num(first.get("stakeCount")) if first else None,
            "amount": _num(first.get("stakeAmount")) if first else None,
            "total": _num(first.get("totalPrizeamount")) if first else None,
            "extra": [(p.get("prizeLevel"), _num(p.get("stakeAmount"))) for p in extra],
            "pool_after": _num(r.get("poolBalanceAfterdraw")) or 0.0,
            "matches": matches})
    out.sort(key=lambda x: (x["draw_date"], x["issue"]))
    return out


# ── 小工具 ──────────────────────────────────────────────────────────────────────
def q(values, ps=(25, 50, 75)):
    a = np.asarray([v for v in values if v is not None], dtype=float)
    return [round(float(x), 6) for x in np.percentile(a, ps)] if len(a) else None


def notes_of(it: dict) -> tuple[float | None, str]:
    """这一期的总注数与来源：官方销量 ÷ 2；没报销量的旧期用 一等奖总额 ÷ 0.64 ÷ 2 反推。"""
    if it["sales"]:
        return it["sales"] / 2, "sales"
    if it["total"]:
        return it["total"] / PAYOUT / 2, "imputed"
    return None, "none"


def usable(it: dict) -> bool:
    n, _ = notes_of(it)
    return (None not in it["cells"]) and bool(it["count"]) and it["count"] > 0 and bool(n)


def share_of(it: dict) -> float:
    return it["count"] / notes_of(it)[0]


def design(it: dict) -> list[float]:
    row = [0.0] * 8
    for i, c in enumerate(it["cells"]):
        row[(i % 2) * 4 + c] += 1
    return row


def ols(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(x, y, rcond=None)[0]


def r2(y: np.ndarray, pred: np.ndarray) -> float:
    return float(1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum())


# ── A 底数 ──────────────────────────────────────────────────────────────────────
def part_a(issues: list[dict]) -> dict:
    by_year = defaultdict(lambda: Counter())
    for it in issues:
        y = it["draw_date"][:4]
        by_year[y]["issues"] += 1
        by_year[y]["sales_reported"] += bool(it["sales"])
        by_year[y]["empty"] += it["count"] == 0
        by_year[y]["rollover_after"] += it["pool_after"] > 0
        by_year[y]["void_cell"] += None in it["cells"]
        by_year[y]["extra_level"] += bool(it["extra"])
    freq = {t: 0 for t in TYPES}
    side_n = {"主": 0, "客": 0}
    joint = np.zeros((4, 4))
    for it in issues:
        for k in range(4):
            h, a = it["cells"][2 * k], it["cells"][2 * k + 1]
            if h is not None:
                freq[f"主{CELLS[h]}"] += 1
                side_n["主"] += 1
            if a is not None:
                freq[f"客{CELLS[a]}"] += 1
                side_n["客"] += 1
            if h is not None and a is not None:
                joint[h, a] += 1
    base = {t: round(freq[t] / side_n[t[0]], 4) for t in TYPES}
    n = joint.sum()
    exp = np.outer(joint.sum(1), joint.sum(0)) / n
    chi2 = float(((joint - exp) ** 2 / exp).sum())
    recent = [it for it in issues if it["draw_date"] >= "2019"]
    rec_freq = Counter()
    rec_n = Counter()
    for it in recent:
        for i, c in enumerate(it["cells"]):
            if c is not None:
                side = "主" if i % 2 == 0 else "客"
                rec_freq[f"{side}{CELLS[c]}"] += 1
                rec_n[side] += 1
    with_sales = [it for it in issues if it["sales"]]
    ratio = [it["total"] / it["sales"] for it in with_sales if it["count"] and it["total"]]
    last = [it for it in issues if it["sales"]][-240:]
    return {
        "issues": len(issues), "span": [issues[0]["draw_date"], issues[-1]["draw_date"]],
        "fields": "期号、开奖日、8 格结果、销量（2016 年中起才有）、一等奖注数 / 单注 / 总额、"
                  "其他奖级、开奖后奖池、4 场对阵（队名 2009 年起、官方场次 id 2020 年起部分）",
        "prize_levels": dict(Counter(lv for it in issues for lv in
                                     ["一等奖"] + [e[0] for e in it["extra"]])),
        "by_year": {y: dict(c) for y, c in sorted(by_year.items())},
        "empty_issues": sum(it["count"] == 0 for it in issues),
        "rollover_issues": sum(it["pool_after"] > 0 for it in issues),
        "void_issues": sum(None in it["cells"] for it in issues),
        "payout_ratio_first_total_over_sales": {"n": len(ratio), "quartiles": q(ratio),
                                                "note": "有中奖注且报了销量的期；滚入的期会大于 0.64"},
        "last240_with_sales": {
            "span": [last[0]["issue"], last[-1]["issue"]],
            "sales_quartiles": q([it["sales"] for it in last]),
            "winners_quartiles": q([it["count"] for it in last]),
            "amount_quartiles": q([it["amount"] for it in last if it["count"]]),
            "amount_le_5000": sum(1 for it in last if it["count"] and it["amount"] <= 5000),
            "empty": sum(it["count"] == 0 for it in last)},
        "cell_base_freq_all": {"n_home": side_n["主"], "n_away": side_n["客"], "freq": base},
        "cell_base_freq_2019on": {"n_home": rec_n["主"], "n_away": rec_n["客"],
                                  "freq": {t: round(rec_freq[t] / rec_n[t[0]], 4) for t in TYPES}},
        "joint_home_x_away": {
            "n_matches": int(n), "observed": joint.astype(int).tolist(),
            "obs_over_independent": np.round(joint / exp, 3).tolist(),
            "chi2": round(chi2, 1), "df": 9, "crit_1pct": 21.67,
            "cramers_v": round(math.sqrt(chi2 / (n * 3)), 4),
            "note": "行＝主队格 0/1/2/3+，列＝客队格；>1 表示比两队独立时更常一起出现"},
    }


# ── B 公众压在哪 ────────────────────────────────────────────────────────────────
def fit_types(pool: list[dict], base_all: dict, label: str) -> dict:
    pool = [it for it in pool if usable(it)]
    cut = int(len(pool) * 0.7)
    train, test = pool[:cut], pool[cut:]
    xt = np.array([design(it) for it in train])
    yt = np.log([share_of(it) for it in train])
    xs = np.array([design(it) for it in test])
    ys = np.log([share_of(it) for it in test])
    beta = ols(xt, yt)
    # 主、客两组各自的常数不可分（两组格数都恒为 4）：平移到两组占比之和相等
    home, away = np.exp(beta[:4]), np.exp(beta[4:])
    shift = 0.5 * math.log(away.sum() / home.sum())
    home, away = home * math.exp(shift), away * math.exp(-shift)
    public = dict(zip(TYPES, [round(float(v), 4) for v in list(home) + list(away)]))
    # 训练段的实际频率
    cnt, sn = Counter(), Counter()
    for it in train:
        for i, c in enumerate(it["cells"]):
            side = "主" if i % 2 == 0 else "客"
            cnt[f"{side}{CELLS[c]}"] += 1
            sn[side] += 1
    actual = {t: round(cnt[t] / sn[t[0]], 4) for t in TYPES}
    pred = xs @ beta
    resid = ys - pred
    return {
        "label": label, "n_train": len(train), "n_test": len(test),
        "train_span": [train[0]["issue"], train[-1]["issue"]],
        "test_span": [test[0]["issue"], test[-1]["issue"]],
        "imputed_notes_in_pool": sum(notes_of(it)[1] == "imputed" for it in pool),
        "train_r2": round(r2(yt, xt @ beta), 4), "test_r2": round(r2(ys, pred), 4),
        "test_resid_sd": round(float(resid.std()), 3),
        "test_resid_mean": round(float(resid.mean()), 3),
        "test_log_share_sd": round(float(ys.std()), 3),
        "public_share_by_type": public,
        "public_share_sum_per_side": round(float(home.sum()), 4),
        "actual_freq_train": actual,
        "public_over_actual": {t: round(public[t] / actual[t], 3) for t in TYPES},
    }


def part_b(issues: list[dict], base_all: dict) -> dict:
    main = fit_types(issues, base_all, "主口径：全部可用期")
    v1 = fit_types([it for it in issues if it["draw_date"] >= "2019"], base_all, "V1：2019 年起（事前定，只报不判）")
    v2 = fit_types([it for it in issues if it["sales"]], base_all, "V2：只用报了销量的期（事前定，只报不判）")
    verdict = ("构成几乎不解释公众占比，光靠格子类型挑不出冷门组合"
               if main["test_r2"] < 0.15 else "检验段 R² ≥ 0.15：可以往下谈哪类格偏冷")
    return {"rule": "检验段 R² < 0.15 → 构成几乎不解释公众占比", "verdict": verdict,
            "main": main, "variants": [v1, v2]}


# ── C 场次信息 ──────────────────────────────────────────────────────────────────
GRID = np.round(np.arange(0.10, 4.51, 0.02), 2)
KMAX = 12


def _grid_tables():
    k = np.arange(KMAX + 1)
    fact = np.array([math.factorial(int(i)) for i in k], dtype=float)
    pm = np.exp(-GRID[:, None]) * GRID[:, None] ** k[None, :] / fact[None, :]   # [g, k]
    pm = pm / pm.sum(1, keepdims=True)
    lh, la = np.meshgrid(np.arange(len(GRID)), np.arange(len(GRID)), indexing="ij")
    lh, la = lh.ravel(), la.ravel()
    joint = pm[lh][:, :, None] * pm[la][:, None, :]                              # [G, i, j]
    diff = k[:, None] - k[None, :]
    tot = k[:, None] + k[None, :]
    margin = {d: joint[:, diff == d].sum(1) for d in range(-KMAX, KMAX + 1)}
    totals = np.stack([joint[:, tot == t].sum(1) for t in range(7)]
                      + [joint[:, tot >= 7].sum(1)], axis=1)                     # [G, 8]
    return lh, la, margin, totals


_LH, _LA, _MARGIN, _TOTALS = _grid_tables()


def _three_way(line: int) -> np.ndarray:
    """主队让 line 球（体彩口径：主队净胜 + line 与 0 比）的三路概率，[G, 3]＝胜 / 平 / 负。"""
    win = sum(v for d, v in _MARGIN.items() if d + line > 0)
    draw = sum(v for d, v in _MARGIN.items() if d + line == 0)
    lose = sum(v for d, v in _MARGIN.items() if d + line < 0)
    return np.stack([win, draw, lose], axis=1)


_TW = {}


def solve(three: tuple[float, float, float], line: int, *, over25: float | None = None,
          ttg: list[float] | None = None) -> tuple[float, float]:
    if line not in _TW:
        _TW[line] = _three_way(line)
    loss = ((_TW[line] - np.array(three)[None, :]) ** 2).sum(1)
    if ttg is not None:
        loss = loss + ((_TOTALS - np.array(ttg)[None, :]) ** 2).sum(1)
    if over25 is not None:
        over = _TOTALS[:, 3:].sum(1)
        loss = loss + 2 * (over - over25) ** 2
    g = int(loss.argmin())
    return float(GRID[_LH[g]]), float(GRID[_LA[g]])


def cell_probs(lam: float) -> np.ndarray:
    p = np.array([math.exp(-lam) * lam ** k / math.factorial(k) for k in range(3)])
    return np.append(p, 1 - p.sum())


def _fair_list(odds: list[float]) -> list[float] | None:
    """按比例去水（唯一实现 `nutmeg.data.prices.devig`）；任何一档缺价或 ≤1 → None。
    2026-11-20 提交前为过单一来源守卫改写，数值与原内联实现相同，结果文件未重跑。"""
    if any(o is None or o <= 1 for o in odds):
        return None
    from nutmeg.data.prices import devig

    fair = devig(dict(enumerate(odds)))
    return [fair[i] for i in range(len(odds))]


def load_boards(data: Path) -> dict[str, dict]:
    """matchId → 最后一天快照里的 {three, line, ttg, day}。"""
    out = {}
    for path in sorted((data / "jczq" / "daily").glob("*/sporttery_markets.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        stack = [doc]
        while stack:
            o = stack.pop()
            if isinstance(o, dict):
                if "matchId" in o and "ttg" in o:
                    out[str(o["matchId"])] = {"raw": o, "day": path.parent.name}
                else:
                    stack.extend(o.values())
            elif isinstance(o, list):
                stack.extend(o)
    return out


def board_lambda(entry: dict) -> tuple[float, float, str] | None:
    raw = entry["raw"]
    ttg = raw.get("ttg") if isinstance(raw.get("ttg"), dict) else {}
    tt = _fair_list([_num(ttg.get(f"s{i}")) for i in range(8)])
    if tt is None:
        return None
    had = raw.get("had") if isinstance(raw.get("had"), dict) else {}
    three = _fair_list([_num(had.get(k)) for k in ("h", "d", "a")])
    line, how = 0, "had+ttg"
    if three is None:
        hh = raw.get("hhad") if isinstance(raw.get("hhad"), dict) else {}
        three = _fair_list([_num(hh.get(k)) for k in ("h", "d", "a")])
        gl = _num(hh.get("goalLine"))
        if three is None or gl is None:
            return None
        line, how = int(gl), "hhad+ttg"
    lh, la = solve(tuple(three), line, ttg=tt)
    return lh, la, how


def _fd_date(text: str) -> str | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", (text or "").strip())
    if not m:
        return None
    d, mo, y = int(m[1]), int(m[2]), int(m[3])
    return f"{y + 2000 if y < 100 else y:04d}-{mo:02d}-{d:02d}"


def load_fd(data: Path) -> dict[tuple[str, str], list[dict]]:
    """(联赛代码, 日期) → 当天的场。"""
    out = defaultdict(list)
    for path in sorted((data / "external" / "football-data").glob("*/*.csv")):
        with open(path, encoding="latin-1", newline="") as fh:
            for row in csv.DictReader(fh):
                day = _fd_date(row.get("Date") or "")
                if not day or not (row.get("FTHG") or "").strip().isdigit():
                    continue
                out[(path.stem, day)].append(row)
    return out


def _first(row: dict, groups) -> list[float] | None:
    for keys in groups:
        vals = [_num(row.get(k)) for k in keys]
        if all(v and v > 1 for v in vals):
            return vals
    return None


def fd_lambda(row: dict) -> tuple[float, float] | None:
    three = _first(row, (("AvgCH", "AvgCD", "AvgCA"), ("AvgH", "AvgD", "AvgA"),
                         ("B365CH", "B365CD", "B365CA"), ("B365H", "B365D", "B365A")))
    ou = _first(row, (("AvgC>2.5", "AvgC<2.5"), ("Avg>2.5", "Avg<2.5"),
                      ("B365C>2.5", "B365C<2.5"), ("B365>2.5", "B365<2.5")))
    if three is None or ou is None:
        return None
    return solve(tuple(_fair_list(three)), 0, over25=_fair_list(ou)[0])


def _norm(name: str) -> set[str]:
    return {w for w in re.sub(r"[^a-z ]", " ", name.lower()).split() if len(w) > 2
            and w not in {"club", "calcio", "real", "sporting", "athletic", "city", "united"}}


def fd_find(m: dict, fd: dict, aliases: dict, learned: dict | None = None) -> tuple[dict | None, str]:
    div = FD_DIV.get(m["league"])
    if not div:
        return None, "league_not_in_fd"
    sc = re.fullmatch(r"(\d+):(\d+)", m["score"])
    try:
        d0 = date.fromisoformat(m["start"])
    except ValueError:
        return None, "no_date"
    if not sc:
        return None, "no_score"
    cands = []
    for off in (0, -1):
        for row in fd.get((div, (d0 + timedelta(days=off)).isoformat()), []):
            if row["FTHG"].strip() == sc[1] and row["FTAG"].strip() == sc[2]:
                cands.append(row)
    if not cands:
        return None, "no_row_same_score"
    if len(cands) == 1:
        return cands[0], "unique_score"
    eng = aliases.get(m["home"])
    if eng:
        toks = _norm(eng)
        hits = [r for r in cands if toks & _norm(r.get("HomeTeam") or "")]
        if len(hits) == 1:
            return hits[0], "alias"
    if learned:
        div = FD_DIV[m["league"]]
        home, away = learned.get((div, m["home"])), learned.get((div, m["away"]))
        hits = [r for r in cands if (home and r.get("HomeTeam") == home)
                or (away and r.get("AwayTeam") == away)]
        if len(hits) == 1 and not (home and away and (hits[0].get("HomeTeam") != home
                                                      or hits[0].get("AwayTeam") != away)):
            return hits[0], "learned"
    return None, "ambiguous"


def part_c(issues: list[dict], data: Path, *, learn: bool = True) -> tuple[dict, list[dict]]:
    from nutmeg.data.team_aliases import load_club_team_aliases

    aliases = {re.sub(r"\s+", "", k): v for k, v in load_club_team_aliases().items()}
    boards = load_boards(data)
    fd = load_fd(data)
    learned = None
    if learn:
        votes = defaultdict(Counter)
        for it in issues:
            for m in it["matches"]:
                if not m["home"]:
                    continue
                row, how = fd_find(m, fd, aliases)
                if row is not None:
                    votes[(FD_DIV[m["league"]], m["home"])][row["HomeTeam"]] += 1
                    votes[(FD_DIV[m["league"]], m["away"])][row["AwayTeam"]] += 1
        learned = {}
        for key, c in votes.items():
            (name, top), total = c.most_common(1)[0], sum(c.values())
            if top >= 2 and top / total >= 0.9:
                learned[key] = name
    joined, why = [], Counter()
    how_count = Counter()
    n_names = n_ids = 0
    for it in issues:
        ms = it["matches"]
        if len(ms) != 4:
            continue
        n_names += all(m["home"] for m in ms)
        n_ids += all(m["mid"] for m in ms)
        lam_b, lam_f, fail = [], [], Counter()
        for m in ms:
            entry = boards.get(m["mid"]) if m["mid"] else None
            got = board_lambda(entry) if entry else None
            lam_b.append(got)
            row, how = fd_find(m, fd, aliases, learned) if m["home"] else (None, "no_names")
            lf = fd_lambda(row) if row is not None else None
            if row is not None and lf is None:
                how = "fd_no_odds"
            lam_f.append((lf, how))
            if lf is None:
                fail[how] += 1
        source = None
        if all(lam_b):
            source, lams = "boards", [(a, b) for a, b, _ in lam_b]
            for _, _, h in lam_b:
                how_count[f"boards:{h}"] += 1
        elif all(lf for lf, _ in lam_f):
            source, lams = "fd", [lf for lf, _ in lam_f]
            for _, h in lam_f:
                how_count[f"fd:{h}"] += 1
        else:
            if all(m["home"] for m in ms):
                why[" / ".join(sorted(fail)) or "boards_partial"] += 1
            continue
        both = all(lam_b) and all(lf for lf, _ in lam_f)
        joined.append({"it": it, "source": source, "lams": lams, "also_fd": both,
                       "lams_fd": [lf for lf, _ in lam_f] if both else None})
    info = {
        "issues_with_team_names": n_names, "issues_with_official_match_ids": n_ids,
        "boards_matches_available": len(boards),
        "joined_total": len(joined),
        "joined_by_source": dict(Counter(j["source"] for j in joined)),
        "joined_by_year": dict(sorted(Counter(j["it"]["draw_date"][:4] for j in joined).items())),
        "match_resolution": dict(how_count),
        "learned_name_map_size": len(learned or {}),
        "fd_span": "football-data 本地表从 2019-07 起；此前的期只有队名没有赔率",
        "unjoined_named_issues_top_reasons": dict(why.most_common(12)),
        "how": "板面：官方 infohubMatchId＝板面 matchId，取含该场的最后一天快照，体彩胜平负"
               "（没开胜平负的用让球三路）+ 总进球八档去水后解独立泊松；外部：联赛 + "
               "北京日或前一日 + 全场比分对 football-data 的行，同分多场用别名表认主队，"
               "收盘均价胜平负 + 大小球 2.5 去水后解独立泊松。四场都对上才算这一期对上。"
               "（事后）同分多场且别名表认不出的，再用已对上的行学出的队名表认。",
    }
    return info, joined


def combo_table(lams: list[tuple[float, float]]) -> np.ndarray:
    """65,536 个组合的概率，形状 [4]*8。"""
    probs = []
    for lh, la in lams:
        probs += [cell_probs(lh), cell_probs(la)]
    table = probs[0]
    for p in probs[1:]:
        table = np.multiply.outer(table, p)
    return table, probs


def boot_slope(x: np.ndarray, y: np.ndarray) -> dict:
    rng = np.random.default_rng(SEED)
    n = len(x)

    def fit(ix):
        xx, yy = x[ix], y[ix]
        b = ((xx - xx.mean()) * (yy - yy.mean())).sum() / ((xx - xx.mean()) ** 2).sum()
        return b, yy.mean() - b * xx.mean()

    b, a = fit(np.arange(n))
    draws = np.array([fit(rng.integers(0, n, n))[0] for _ in range(BOOT)])
    pred = a + b * x
    return {"n": n, "slope": round(float(b), 4), "intercept": round(float(a), 4),
            "ci95": [round(float(v), 4) for v in np.percentile(draws, [2.5, 97.5])],
            "r2": round(r2(y, pred), 4), "resid_sd": round(float((y - pred).std()), 3)}


def part_c_fit(joined: list[dict]) -> dict:
    rows = []
    cell_ll_m = cell_ll_b = 0.0
    n_cells = 0
    cal = defaultdict(lambda: [0.0, 0])
    joint_pred, joint_obs = np.zeros((4, 4)), np.zeros((4, 4))
    for j in joined:
        it = j["it"]
        if None in it["cells"]:
            continue
        table, probs = combo_table(j["lams"])
        pm = float(table[tuple(it["cells"])])
        rank = int((table > pm).sum()) + 1
        top2 = all(c in np.argsort(-p)[:2] for c, p in zip(it["cells"], probs))
        for i, (c, p) in enumerate(zip(it["cells"], probs)):
            cell_ll_m += -math.log(p[c])
            n_cells += 1
            for k in range(4):
                key = ("主" if i % 2 == 0 else "客") + CELLS[k]
                cal[key][0] += p[k]
                cal[key][1] += int(c == k)
        for k in range(4):
            ph, pa = probs[2 * k], probs[2 * k + 1]
            joint_pred += np.outer(ph, pa)
            joint_obs[it["cells"][2 * k], it["cells"][2 * k + 1]] += 1
        rows.append({"issue": it["issue"], "source": j["source"], "pm": pm, "rank": rank,
                     "design": design(it),
                     "logp": [np.log(p) for p in probs], "cells": list(it["cells"]),
                     "goals_pred": float(sum(a + b for a, b in j["lams"])),
                     "pmax": float(table.max()), "top2_hit": top2,
                     "top256_mass": float(np.sort(table.ravel())[-256:].sum()),
                     "top2_prob": float(np.prod([np.sort(p)[-2:].sum() for p in probs])),
                     "count": it["count"], "amount": it["amount"] or 0.0,
                     "share": share_of(it) if usable(it) else None,
                     "empty": it["count"] == 0})
    reg = [r for r in rows if r["share"]]
    out = {"n_joined_no_void": len(rows), "n_in_regression": len(reg),
           "empty_issues_dropped": sum(r["empty"] for r in rows)}
    if len(joined) < 150:
        out["verdict"] = "这一步做不了，需要先补历史对阵"
        return out, rows

    def one(sub, label):
        x = np.log([r["pm"] for r in sub])
        y = np.log([r["share"] for r in sub])
        res = boot_slope(x, y)
        gap = y - x
        order = np.argsort(x)
        thirds = np.array_split(order, 3)
        res.update({"label": label,
                    "log_share_minus_log_pm_median_by_pm_tercile_low_to_high":
                        [round(float(np.median(gap[t])), 3) for t in thirds],
                    "pm_median_by_tercile": [float(f"{np.exp(np.median(x[t])):.3g}") for t in thirds],
                    "share_over_pm_median": round(float(np.exp(np.median(gap))), 3)})
        return res

    main = one(reg, "主口径：两处来源合并")
    lo, hi = main["ci95"]
    out["rule"] = "b 的 95% 区间上界 < 1 → 公众过度集中，冷组合有溢价；区间含 1 → 公众≈市场"
    out["verdict_as_frozen"] = ("公众过度集中，冷组合有溢价" if hi < 1 else
                                "公众比市场更分散" if lo > 1 else "公众≈市场")
    out["reading"] = ("（事后更正用语）斜率区间整体 > 1：公众比市场更集中在热门组合，"
                      "冷组合上的钱比它的市场概率少" if lo > 1 else
                      "（事后更正用语）斜率区间整体 < 1：公众比市场摊得更平，"
                      "冷组合上的钱比它的市场概率多" if hi < 1 else "斜率区间含 1：公众≈市场")
    # 事后 E1：公众相对市场，在哪类格上多压 / 少压
    cut = int(len(reg) * 0.7)
    xg = np.array([r["design"] for r in reg])
    yg = np.log([r["share"] / r["pm"] for r in reg])
    beta = ols(xg[:cut], yg[:cut])
    home, away = np.exp(beta[:4]), np.exp(beta[4:])
    shift = 0.5 * math.log(away.sum() / home.sum())      # 主客两组的常数不可分：摊平
    ratio = list(home * math.exp(shift)) + list(away * math.exp(-shift))
    out["posthoc_E1_public_over_market_by_cell_type"] = {
        "n_train": cut, "n_test": len(reg) - cut,
        "train_r2": round(r2(yg[:cut], xg[:cut] @ beta), 4),
        "test_r2": round(r2(yg[cut:], xg[cut:] @ beta), 4),
        "ratio_by_type": dict(zip(TYPES, [round(float(v), 3) for v in ratio])),
        "note": "每多一个该类格，公众占比 ÷ 市场概率 乘上的倍数（>1＝公众在这类格上比市场压得多）；"
                "只报不判"}
    sp = np.array([r["share"] / r["pm"] for r in reg])
    out["posthoc_E2_scale_checks"] = {
        "mean_share_over_pm": round(float(sp.mean()), 3),
        "mean_share_over_pm_boot_ci95": [round(float(v), 3) for v in np.percentile(
            [sp[np.random.default_rng(SEED + i).integers(0, len(sp), len(sp))].mean()
             for i in range(2000)], [2.5, 97.5])],
        "top2_each_model_hit_mean": round(float(np.mean([r["top2_prob"] for r in rows])), 4),
        "top2_each_realized_hit": round(sum(r["top2_hit"] for r in rows) / len(rows), 4),
        "top256_model_mass_mean": round(float(np.mean([r["top256_mass"] for r in rows])), 4),
        "top256_realized_hit": round(sum(r["rank"] <= 256 for r in rows) / len(rows), 4),
        "note": "P_m 若为真：share÷P_m 在开出组合上的均值应为 1；命中率的模型值应≈实现值"}
    gam_grid = np.round(np.arange(0.6, 2.01, 0.01), 2)

    def issue_ll(r):
        # 每个 γ 下这一期 8 格的对数似然
        ll = np.zeros(len(gam_grid))
        for lp, c in zip(r["logp"], r["cells"]):
            z = np.log(np.exp(gam_grid[:, None] * lp[None, :]).sum(1))
            ll += gam_grid * lp[c] - z
        return ll

    ll_mat = np.array([issue_ll(r) for r in rows])
    g_hat = float(gam_grid[ll_mat.sum(0).argmax()])
    rng = np.random.default_rng(SEED)
    g_boot = [float(gam_grid[ll_mat[rng.integers(0, len(rows), len(rows))].sum(0).argmax()])
              for _ in range(1000)]

    def sharpened(r, g):
        total = 0.0
        for lp, c in zip(r["logp"], r["cells"]):
            total += g * lp[c] - math.log(np.exp(g * lp).sum())
        return total

    xs_ = np.array([sharpened(r, g_hat) for r in reg])
    ys_ = np.log([r["share"] for r in reg])
    adj = boot_slope(xs_, ys_)
    adj["share_over_p_median_by_tercile_low_to_high"] = [
        round(float(np.exp(np.median((ys_ - xs_)[t]))), 3)
        for t in np.array_split(np.argsort(xs_), 3)]
    adj["mean_share_over_p"] = round(float(np.exp(ys_ - xs_).mean()), 3)
    out["posthoc_E4_sharpness"] = {
        "gamma": g_hat, "gamma_ci95": [float(v) for v in np.percentile(g_boot, [2.5, 97.5])],
        "n_issues": len(rows),
        "slope_vs_sharpened_pm": adj,
        "note": "γ > 1：真实格分布比独立泊松 P_m 更尖（P_m 偏平）。调尖后的斜率是样本内的敏感性检查"}
    out["posthoc_E3_joint_obs_over_indep_poisson"] = {
        "n_matches": int(joint_obs.sum()),
        "obs_over_pred": np.round(joint_obs / joint_pred, 3).tolist(),
        "observed": joint_obs.astype(int).tolist(),
        "note": "行＝主队格 0/1/2/3+，列＝客队格；每场用自己的 λ，所以这里的偏离是同场相关 / "
                "泊松形状的问题，不是强弱混合"}
    out["main"] = main
    out["by_source"] = [one([r for r in reg if r["source"] == s], f"只用{s}（只报不判）")
                        for s in ("boards", "fd") if sum(r["source"] == s for r in reg) >= 30]
    out["market_cell_calibration"] = {
        "n_cells": n_cells, "mean_neg_log_lik_market": round(cell_ll_m / n_cells, 4),
        "by_type_pred_vs_obs": {k: [round(v[0] / (len(rows) * 4), 4), round(v[1] / (len(rows) * 4), 4)]
                                for k, v in sorted(cal.items())},
        "note": "每类格：市场隐含的平均概率 vs 实际频率（对上的期，n＝期数×4）"}
    return out, rows


# ── D 一张票的账 ────────────────────────────────────────────────────────────────
def part_d(a: dict, rows: list[dict]) -> dict:
    base = a["cell_base_freq_2019on"]["freq"]
    mh = max(base[f"主{c}"] for c in CELLS)
    ma = max(base[f"客{c}"] for c in CELLS)
    top2h = sum(sorted(base[f"主{c}"] for c in CELLS)[-2:])
    top2a = sum(sorted(base[f"客{c}"] for c in CELLS)[-2:])
    out = {
        "assumptions": "一注 2 元；8 格全中才有奖；返奖 64%；单注奖金超过 1 万元扣 20% 个税；"
                       "基础频率口径按两队独立；市场口径按独立泊松（不带同场相关）",
        "base_rate_2019on": {
            "modal_single_hit": float(f"{(mh * ma) ** 4:.3g}"),
            "modal_single_one_in": round(1 / (mh * ma) ** 4),
            "top2_each_256_notes_hit": round((top2h * top2a) ** 4, 4),
            "uniform_single_hit": float(f"{0.25 ** 8:.3g}")},
        "breakeven": {
            "pretax": "回报倍数＝0.64 × 真实概率 ÷ 公众占比；回本要 公众占比 ≤ 0.64 × 真实概率"
                      "（公众占比比真实概率低 36% 以上）",
            "after_tax_big_prize": "单注奖金过万扣 20%：要 公众占比 ≤ 0.512 × 真实概率（低 49% 以上）"},
    }
    if not rows:
        return out
    n = len(rows)
    out["market_joined_issues"] = {
        "n": n,
        "modal_combo_prob_quartiles": [float(f"{v:.3g}") for v in np.percentile([r["pmax"] for r in rows], [25, 50, 75])],
        "realized_combo_prob_quartiles": [float(f"{v:.3g}") for v in np.percentile([r["pm"] for r in rows], [25, 50, 75])],
        "realized_rank_quartiles": [int(v) for v in np.percentile([r["rank"] for r in rows], [25, 50, 75])],
        "top2_each_256_notes_model_hit_median": round(float(np.median([r["top2_prob"] for r in rows])), 4),
        "top2_each_256_notes_realized_hit": [sum(r["top2_hit"] for r in rows), n],
    }
    rng = np.random.default_rng(SEED)

    def replay(label, hit, k):
        pay = np.array([r["amount"] if hit(r) else 0.0 for r in rows])
        cost = 2.0 * k
        ret = pay.sum() / (cost * n)
        draws = [pay[rng.integers(0, n, n)].sum() / (cost * n) for _ in range(BOOT)]
        return {"strategy": label, "notes_per_issue": k, "issues": n,
                "hits": int(sum(1 for r in rows if hit(r))),
                "hits_paid": int((pay > 0).sum()),
                "return": round(float(ret), 3),
                "ci95": [round(float(v), 3) for v in np.percentile(draws, [2.5, 97.5])]}

    out["replay_prespecified_report_only"] = [
        replay("市场概率最高的 1 个组合", lambda r: r["rank"] <= 1, 1),
        replay("市场概率最高的 16 个组合", lambda r: r["rank"] <= 16, 16),
        replay("市场概率最高的 256 个组合", lambda r: r["rank"] <= 256, 256),
        replay("每格选最可能的两格（256 注）", lambda r: r["top2_hit"], 256),
    ]
    out["replay_note"] = ("按官方一等奖单注奖金（税前、不含派奖活动加奖）；命中而当期无人中奖的期按 0 计"
                          "（实际会独中整池，低估）；未计自己这注对奖池的稀释")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir")
    ap.add_argument("--cache", required=True)
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    cache, data = Path(args.cache), Path(args.data_dir)
    if args.fetch:
        fetch(cache)
    issues = load_issues(cache)
    a = part_a(issues)
    b = part_b(issues, a["cell_base_freq_all"]["freq"])
    c_info0, joined0 = part_c(issues, data, learn=False)
    c_fit0, _ = part_c_fit(joined0)
    c_info, joined = part_c(issues, data)
    c_fit, rows = part_c_fit(joined)
    c_fit["first_run"] = {"note": "第一轮（外部表只按同分唯一 + 别名表对行）的结果，原样留底",
                          "joined_total": c_info0["joined_total"],
                          "joined_by_source": c_info0["joined_by_source"],
                          "main": c_fit0.get("main"), "verdict_as_frozen": c_fit0.get("verdict_as_frozen")}
    d = part_d(a, rows)
    result = {"at": "2026-11-20", "script": HERE.name, "A": a, "B": b,
              "C": {**c_info, **c_fit}, "D": d}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"A": {k: a[k] for k in ("issues", "span", "empty_issues", "rollover_issues",
                                               "void_issues", "prize_levels", "last240_with_sales",
                                               "cell_base_freq_all", "cell_base_freq_2019on",
                                               "joint_home_x_away", "payout_ratio_first_total_over_sales")},
                      "B": b, "C": result["C"], "D": d}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
