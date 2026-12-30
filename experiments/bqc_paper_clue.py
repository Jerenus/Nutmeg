# ruff: noqa: E501
"""6 场半全场纸面跟踪登记稿的历史线索（2026-12-30）：大众占比、逐期离散、门槛怎么分档。

只当线索，不当证据：参数在这批期上拟合又在同一批期上读，样本内。不写账本、不登记、不接生产。

口径
- 赛果、销量、一等奖注数＝官方历史（gameNo=98）；价＝体彩板面快照的半全场九格（`hafu`），
  按 `infohubMatchId`＝板面 `matchId` 对场，只取更新时刻不晚于停售的最后一份。六场都有价才用这一期。
- 不碰段：`holdout.issue_inside`，一期里任何一场 2026-12-23 起开球，整期不读赛果；快照目录同样只读到那天之前。
- 概率＝九格倒数归一；场与场独立相乘。
- 大众占比模型：一场九格 share ∝ P^b · exp(θ平 · 半场平 + θ翻 · 半场领先方没赢)，逐场归一，六场相乘。
- 拟合用中奖注数的泊松准似然：期望注数＝（销量÷2）× 占比。无人中奖的期照样进拟合。
- 两种读数：r＝ln(实际占比 ÷ 预测占比)，无人中奖的期没有（照 JQ1）；Σ中奖注数 ÷ Σ期望注数，空奖期也算。

    .venv/bin/python -m experiments.bqc_paper_clue --data <.nutmeg-data> [--history <官方历史 json>]
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date, timedelta
from itertools import combinations
from pathlib import Path

import numpy as np

from experiments import holdout
from nutmeg.data.prices import devig

CELLS = ("hh", "hd", "ha", "dh", "dd", "da", "ah", "ad", "aa")  # 半场、全场；h＝主胜 3
FACE = {"h": "3", "d": "1", "a": "0"}
HALF_DRAW = np.array([c[0] == "d" for c in CELLS], float)
TURN = np.array([c[0] != "d" and c[0] != c[1] for c in CELLS], float)
SEED, BOOT = 7, 4000
NOTES = 192


def load_prices(data: Path, first_inside: str) -> dict[int, list[tuple[str, np.ndarray]]]:
    out: dict[int, list] = {}
    for path in sorted((data / "jczq" / "daily").glob("*/sporttery_markets.json")):
        if path.parent.name >= first_inside:
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        for group in (doc.get("value") or doc).get("matchInfoList") or []:
            for m in group.get("subMatchList") or []:
                hafu = m.get("hafu") or {}
                fair = devig({c: hafu.get(c) for c in CELLS})
                if len(fair) == 9:
                    stamp = f"{hafu.get('updateDate')} {hafu.get('updateTime')}"
                    out.setdefault(int(m["matchId"]), []).append(
                        (stamp, np.array([fair[c] for c in CELLS])))
    return out


def fetch_history() -> list[dict]:
    from nutmeg.data.http import SPORTTERY_REFERER, get_json
    from nutmeg.decision.zucai_official import API_URL

    out = []
    for page in (1, 2, 3):
        url = API_URL.format(page_size=100).replace("gameNo=90", "gameNo=98") + f"&pageNo={page}"
        out += get_json(url, referer=SPORTTERY_REFERER, timeout=20.0)["value"]["list"]
    return out


def number(raw) -> float:
    return float(str(raw or "0").replace(",", "") or 0)


def build(history: list[dict], prices: dict) -> tuple[list[dict], dict]:
    rows, why = [], {"不碰段": 0, "作废": 0, "缺价": 0}
    for item in history:
        matches = sorted(item["matchList"], key=lambda m: m["matchNum"])
        if holdout.issue_inside(m["startTime"] for m in matches):
            why["不碰段"] += 1
            continue
        sale_end, probs = item["lotterySaleEndtime"], []
        for m in matches:
            seen = [x for x in prices.get(int(m.get("infohubMatchId") or 0), []) if x[0] <= sale_end]
            if seen:
                probs.append(max(seen, key=lambda x: x[0])[1])
        if len(probs) != 6:
            why["缺价"] += 1
            continue
        toks = item["lotteryDrawResult"].split()
        if "*" in toks:
            why["作废"] += 1
            continue
        idx = [next(i for i, c in enumerate(CELLS) if FACE[c[0]] + FACE[c[1]] == toks[2 * k] + toks[2 * k + 1])
               for k in range(6)]
        first = item["prizeLevelList"][0]
        rows.append({"issue": item["lotteryDrawNum"], "sale_end": sale_end, "P": np.array(probs), "idx": idx,
                     "count": number(first["stakeCount"]), "prize": number(first["stakeAmount"]),
                     "notes": number(item["totalSaleAmount"]) / 2})
    return sorted(rows, key=lambda r: r["sale_end"]), why


def log_share(row: dict, w) -> float:
    s = row["P"] ** w[0] * np.exp(w[1] * HALF_DRAW + w[2] * TURN)
    s = s / s.sum(axis=1, keepdims=True)
    return float(np.log(s[range(6), row["idx"]]).sum())


def fit(rows: list[dict]) -> np.ndarray:
    """负二项似然（离散随注数放大，热门开出的期不独占拟合），坐标搜索。"""
    counts = np.array([r["count"] for r in rows])
    notes = np.array([r["notes"] for r in rows])
    lg = np.vectorize(math.lgamma)

    def nll(w):
        mu = notes * np.exp([log_share(r, w) for r in rows])
        k = math.exp(w[3])
        return -float((lg(counts + k) - math.lgamma(k) + k * np.log(k / (k + mu))
                       + counts * np.log(mu / (k + mu))).sum())

    w, step, best = np.array([1.0, 0.0, 0.0, 0.5]), 0.25, None
    best = nll(w)
    while step > 0.004:
        moved = False
        for i in range(4):
            for sign in (1, -1):
                trial = w.copy()
                trial[i] += sign * step
                value = nll(trial)
                if value < best:
                    w, best, moved = trial, value, True
        if not moved:
            step /= 2
    return w


def best_rectangle(probs: np.ndarray, cap: int) -> tuple[float, int]:
    """≤cap 注的单张复式里命中率最高的（12 格各选若干面）。"""
    subsets = [s for n in (1, 2, 3) for s in combinations("hda", n)]
    states = {1: 1.0}
    for p in probs:
        options: dict[int, float] = {}
        for half in subsets:
            for full in subsets:
                n = len(half) * len(full)
                mass = sum(p[i] for i, c in enumerate(CELLS) if c[0] in half and c[1] in full)
                options[n] = max(options.get(n, 0.0), mass)
        step: dict[int, float] = {}
        for used, q in states.items():
            for n, mass in options.items():
                if used * n <= cap:
                    step[used * n] = max(step.get(used * n, 0.0), q * mass)
        states = step
    notes = max(states, key=lambda n: (states[n], -n))
    return states[notes], notes


def boot(values: np.ndarray, stat) -> tuple[float, float]:
    rng = np.random.default_rng(SEED)
    draws = [stat(values[rng.integers(0, len(values), len(values))]) for _ in range(BOOT)]
    return tuple(np.percentile(draws, [2.5, 97.5]))


def waiting(history: list[dict], rows: list[dict]) -> None:
    """每周几期、几成能成有效读数、各档要等多久（期次疏密只数停售日，不读赛果）。"""
    first = rows[0]["sale_end"][:10]
    seen = [x for x in history if x["lotterySaleEndtime"][:10] >= first
            and not holdout.issue_inside(m["startTime"] for m in x["matchList"])]
    priced, valid = len(rows) / len(seen), sum(r["count"] > 0 for r in rows) / len(seen)
    ends = sorted(date.fromisoformat(x["lotterySaleEndtime"][:10]) for x in history)
    weekly = sum(d > ends[-1] - timedelta(weeks=26) for d in ends) / 26
    print(f"{first} 起段外 {len(seen)} 期：六场体彩价齐 {priced:.0%}，再去掉无人中奖与作废＝有效读数 {valid:.0%}；近 26 周每周 {weekly:.2f} 期 → 每周 {weekly * valid:.2f} 个有效读数")
    start = date(2027, 1, 1)
    last_year = [d.replace(year=2027) for d in ends if d.year == 2026]
    for n in (20, 30, 60, 120):
        need = math.ceil(n / valid)
        flat = start + timedelta(weeks=need / weekly)
        same = last_year[need - 1].isoformat() if need <= len(last_year) else "一年内攒不满"
        print(f"  {n} 个：要 {need} 期、约 {need / weekly:.0f} 周；按近 26 周疏密 {flat}，按 2026 年同期疏密 {same}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--history", type=Path)
    args = ap.parse_args()
    history = json.loads(args.history.read_text(encoding="utf-8")) if args.history else fetch_history()
    rows, why = build(history, load_prices(args.data, holdout.load()["start"][:10]))
    print(f"对上 {len(rows)} 期（{rows[0]['issue']}–{rows[-1]['issue']}，停售 {rows[0]['sale_end'][:10]} 至 {rows[-1]['sale_end'][:10]}）；没进：{why}")
    w = fit(rows)
    print(f"大众模型（样本内拟合）：b={w[0]:.3f} 半场平×{math.exp(w[1]):.2f} 翻盘或被追平×{math.exp(w[2]):.2f} 离散 k={math.exp(w[3]):.2f}")
    rng = np.random.default_rng(SEED)
    refit = np.array([fit([rows[i] for i in rng.integers(0, len(rows), len(rows))]) for _ in range(60)])
    for i, name in enumerate(("b", "ln 半场平", "ln 翻盘")):
        lo, hi = np.percentile(refit[:, i], [2.5, 97.5])
        print(f"  {name} 95% 区间（按期重抽 60 次）{lo:+.2f} 到 {hi:+.2f}")
    for label, ww in (("大众＝市场概率", (1.0, 0.0, 0.0)), ("拟合后", w)):
        mu = np.array([r["notes"] * math.exp(log_share(r, ww)) for r in rows])
        cnt = np.array([r["count"] for r in rows])
        won = cnt > 0
        r = np.log(cnt[won] / mu[won])
        lo, hi = boot(r, np.mean)
        pair = np.stack([cnt, mu], 1)
        rl, rh = boot(pair, lambda v: v[:, 0].sum() / v[:, 1].sum())
        print(f"{label}：有人中 {won.sum()}/{len(rows)} 期，r 均值 {r.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]、单期标准差 {r.std(ddof=1):.3f}；"
              f"Σ中奖注 {cnt.sum():.0f} ÷ Σ期望 {mu.sum():.0f}＝{cnt.sum() / mu.sum():.2f} [{rl:.2f}, {rh:.2f}]")
        if label == "拟合后":
            sd = r.std(ddof=1)
            for n in (20, 30, 60, 120):
                half = 1.96 * sd / math.sqrt(n)
                print(f"  {n} 个有效读数：均值区间半宽 ±{half:.3f}（占比 ÷{math.exp(half):.2f}–×{math.exp(half):.2f}）；八成把握看得出的差 {(1.96 + 0.84) * sd / math.sqrt(n):.3f}（×{math.exp((1.96 + 0.84) * sd / math.sqrt(n)):.2f}）")
    hit = [best_rectangle(r["P"], NOTES) for r in rows]
    p = np.array([h[0] for h in hit])
    print(f"{NOTES} 注以内命中率最高的单张复式：每期命中率中位 {np.median(p):.2%}、均值 {p.mean():.2%}；"
          + "；".join(f"{n} 期期望中 {n * p.mean():.2f} 次" for n in (20, 30, 60, 120)))
    waiting(history, rows)


if __name__ == "__main__":
    main()
