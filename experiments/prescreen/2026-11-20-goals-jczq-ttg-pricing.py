# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""体彩竞彩「总进球」玩法的定价结构与复选串关算术（2026-11-20，「总进球线」预筛第二路）。

背景：Jun 2026-11-20 提出加一条总进球线，目标玩法之一是竞彩总进球的复选串关。动手建模型之前
先看这个玩法本身的水位与结构：八档各自长期回报多少、体彩的八档分布准不准、复选与串关之后还剩多少。
只读分析：不登记 RSI、不调模型、不改任何现有代码、不给「该不该做」的建议。

数据（全部只读，数据根做成参数）：
  HIST   jczq/jc-history.json      2025-08-01 → 2026-09-30，每场只有「开出那一档」的赔率（结算 SP）
  BOARD  jczq/daily/<日>/sporttery_markets.json  2026-05-18 起每天一份体彩完整板面（八档 ttg + had/hhad）
         一天一份快照（文件里的 lastUpdateTime，多数在 17–18 点，少数 11 点 / 21 点）；一份快照里有
         相邻几个业务日的场，同一场会出现在 1–6 天的文件里 → 每场取「lastUpdateTime ≤ 开球时刻」里
         最晚的一份。没有 lastUpdateTime 的 11 个文件（2026-06/07 的降级板，只有 hhad）不用。
  赛果   jczq/jc-results.json（业务日 + 场次码 → 比分），缺的退到 jc-history；两者的 match_id 与体彩
         matchId 不是同一套号，只能按「业务日 + 场次码」对。
  让球   HIST 里 sp.hhad.line＝体彩让球数（整数，从不为 0）；顶层 line＝赛果源第 22 列的亚盘线
         （方向未核实，只用绝对值）。

═══ 冻结在看结果之前的判读规则（跑出来之后不改门槛；事后加的分析单列标「事后」）═══
A 八档的长期回报（HIST 全量）
  回报_k＝Σ(开出 k 的场的赔率) ÷ 总场数，k∈{0,…,6,7+}；按业务日聚类自助 5000 次（种子 7）取 95% 区间。
  分桶：① |亚盘线| ≤0.25 / 0.5–1 / ≥1.25（对应「|让球| 0 / 1 / ≥2」——体彩让球数从不为 0，所以用亚盘线）；
        ② 体彩让球数 |1| / ≥|2|；
        ③ 联赛（HIST 没有联赛字段 → 用 BOARD 对上赛果的场、BOARD 快照赔率，取场数前 10 的联赛）。
  判读：某档或某格回报区间下界 > 1.00 →「候选」；区间上界 < 0.80 →「重水档」。
  报总共看了多少格；按多重比较，真值恰在门槛上的格各有 2.5% 会偶然越线（格数 × 2.5% 是上限）。
B 完整板面的校准（BOARD 对上赛果的场）
  总水位＝Σ(1/赔率) − 1 的分布；按比例去水（主）与幂法去水（对照：求 a 使 Σ(1/赔率)^a＝1）；
  每档「实际频率 − 平均隐含概率」及按业务日聚类自助的 95% 区间；
  体彩八档去水分布 对「体彩胜平负按比例去水 → nutmeg/decision/dcfit.fit_match（ρ 固定 −0.06）推出的八档」
  的平均差（同样聚类自助）。
  判读：某档校准差的区间不含 0 且 |差| ≥ 1.5pp →「定价偏」。
C 复选与串关的算术
  覆盖＝一场里连着选的 1–4 档（1 档 8 种、2 档 7 种、3 档 6 种、4 档 5 种，共 26 种）；
  复选是每档各一注：单场成本＝档数，回报＝命中那档的赔率。
  串关：每场同一种覆盖；注数＝各场档数之积，命中时赔率相乘。同一业务日里随机配对 / 配三——
  不用蒙特卡洛，直接取「该日全部两两（三三）组合」的平均（就是随机配对的期望），每个业务日等权，
  对业务日自助取 95% 区间。主数据＝BOARD（快照赔率）；HIST（结算 SP，场数多三倍）并列，两份都是事前定的。
  判读：任何一种覆盖 × 串法（单场 / 2 串 1 / 3 串 1）的回报区间下界 > 1.00 →「候选」；
        否则报「最不亏的结构」＝回报点估计最高的格（另列区间下界最高的格），带回报与命中率。
  r^n 近似：同一批业务日上，n 串 1 的回报 ÷ (单场回报)^n，看离 1 多远。
D 探索（只描述，不判）：BOARD 上按赛前胜平负热度（最大面去水概率 <45% / 45–60% / ≥60%）分桶的八档回报。
诊断：快照离开球多久；BOARD∩HIST 的场里快照赔率 对 结算 SP（开出那档）差多少；队名对不上的场数；
      国际赔率文件 bold_odds.json 里有没有大小球。

═══ 事后（看过第一轮结果之后加的，全部只描述、不判，结果在 json 的 posthoc / E 下）═══
P1 总水位的两个台阶：第一轮看到 Σ1/赔率−1 只有约 20.4% 与约 25.4% 两个值 → 按日期切开看各在哪段，
   同期胜平负（had）的水位有没有一起变；八档回报按台阶分开。
P2 HIST 按 2026-05-18（BOARD 起点）前后分两段的八档回报——第一轮里 6 / 7+ 两档 HIST 与 BOARD 差得多。
P3 r^n 比值只看 3–4 档的覆盖（命中率高、串关样本不稀），第一轮的全体极值来自几乎不中的格。
E  体彩八档去水 对 国际大小球：任务书事前提到「有就对照」，但脚本头没给它定门槛 → 只描述。
   只取国际盘口线恰为 2.5 的场：体彩 P(≥3 球) 对 国际 fair 的大球概率，两者各对实际频率。

    uv run python experiments/prescreen/2026-11-20-goals-jczq-ttg-pricing.py /Users/jz71/Projects/Nutmeg/.nutmeg-data
"""
from __future__ import annotations

import glob
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from nutmeg.data import prices  # noqa: E402
from nutmeg.decision import dcfit  # noqa: E402

B, SEED = 5000, 7
BINS = ["0", "1", "2", "3", "4", "5", "6", "7+"]
COVERS = [tuple(range(a, a + w)) for w in (1, 2, 3, 4) for a in range(0, 8 - w + 1)]


def cover_name(c):
    return "-".join(BINS[k] for k in c)


def boot(num, den, seed=SEED):
    """聚类自助的比值 Σnum ÷ Σden。num: (C,) 或 (C,K)；den: (C,)。→ (点, 下, 上)。"""
    num, den = np.asarray(num, float), np.asarray(den, float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(den), (B, len(den)))
    d = den[idx].sum(axis=1)
    if num.ndim == 1:
        r = num[idx].sum(axis=1) / d
        return float(num.sum() / den.sum()), float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))
    out = []
    for k in range(num.shape[1]):
        r = num[:, k][idx].sum(axis=1) / d
        out.append((float(num[:, k].sum() / den.sum()), float(np.percentile(r, 2.5)),
                    float(np.percentile(r, 97.5))))
    return out


def by_cluster(rows, key, value, width=None):
    """rows → 按 key 聚的 Σvalue 与场数。"""
    sums, ns = {}, Counter()
    for r in rows:
        k = key(r)
        v = np.asarray(value(r), float)
        sums[k] = sums.get(k, 0) + v
        ns[k] += 1
    ks = sorted(sums)
    return np.array([sums[k] for k in ks]), np.array([ns[k] for k in ks], float)


def r3(x):
    return [round(v, 4) for v in x]


# ── 读数 ────────────────────────────────────────────────────────────────────────────
def load_hist(root):
    doc = json.loads((root / "jczq/jc-history.json").read_text(encoding="utf-8"))
    rows, mismatch = [], 0
    for day, matches in doc.items():
        for code, m in matches.items():
            t = (m.get("sp") or {}).get("ttg") or {}
            if t.get("outcome") not in BINS or not t.get("odds"):
                continue
            k = BINS.index(t["outcome"])
            if min(int(m["ft_home"]) + int(m["ft_away"]), 7) != k:
                mismatch += 1
            try:
                ah = abs(float(m.get("line")))
            except (TypeError, ValueError):
                ah = None
            hl = (m["sp"].get("hhad") or {}).get("line")
            rows.append({"day": day, "code": code, "k": k, "odds": float(t["odds"]), "ah": ah,
                         "hhad": abs(float(hl)) if hl is not None else None,
                         "home": m.get("home"), "away": m.get("away")})
    return rows, mismatch


def _odds3(d, keys):
    try:
        v = [float(d[k]) for k in keys]
    except (KeyError, TypeError, ValueError):
        return None
    return v if all(x > 1.0 for x in v) else None


def load_board(root):
    best, files_used, files_skipped = {}, 0, 0
    appear = Counter()
    for f in sorted(glob.glob(str(root / "jczq/daily/*/sporttery_markets.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        lu = d.get("lastUpdateTime")
        if not lu:
            files_skipped += 1
            continue
        files_used += 1
        snap = datetime.fromisoformat(lu)
        for g in d.get("matchInfoList") or []:
            for m in g.get("subMatchList") or []:
                if "matchId" not in m:
                    continue
                ttg = _odds3(m.get("ttg") or {}, [f"s{i}" for i in range(8)])
                if ttg is None:
                    continue
                try:
                    kick = datetime.fromisoformat(f"{m['matchDate']} {m['matchTime']}")
                except (KeyError, ValueError):
                    continue
                appear[m["matchId"]] += 1
                if snap > kick:
                    continue
                cur = best.get(m["matchId"])
                if cur is None or snap > cur["snap"]:
                    best[m["matchId"]] = {
                        "mid": m["matchId"], "day": m.get("businessDate") or g.get("businessDate"),
                        "code": m["matchNumStr"], "snap": snap, "kick": kick, "ttg": ttg,
                        "had": _odds3(m.get("had") or {}, ["h", "d", "a"]),
                        "league": m.get("leagueAbbName"), "home": m.get("homeTeamAbbName"),
                        "away": m.get("awayTeamAbbName"),
                        "single": next((p.get("single") for p in m.get("poolList") or []
                                        if p.get("poolCode") == "TTG"), None)}
    return list(best.values()), files_used, files_skipped, appear


def attach_results(board, root, hist_rows):
    res = json.loads((root / "jczq/jc-results.json").read_text(encoding="utf-8"))
    hist = json.loads((root / "jczq/jc-history.json").read_text(encoding="utf-8"))
    hidx = {(r["day"], r["code"]): r for r in hist_rows}
    out, missing, src = [], [], Counter()
    for b in board:
        row = (res.get(b["day"]) or {}).get(b["code"])
        tag = "jc-results"
        if row is None:
            row, tag = (hist.get(b["day"]) or {}).get(b["code"]), "jc-history"
        if row is None:
            missing.append(b["day"])
            continue
        src[tag] += 1
        b = dict(b, k=min(int(row["ft_home"]) + int(row["ft_away"]), 7), hist=hidx.get((b["day"], b["code"])))
        b["odds"] = b["ttg"][b["k"]]
        out.append(b)
    return out, missing, src


# ── A ───────────────────────────────────────────────────────────────────────────────
def bin_returns(rows):
    def pay(r):
        v = np.zeros(8)
        v[r["k"]] = r["odds"]
        return v
    num, den = by_cluster(rows, lambda r: r["day"], pay)
    freq, _ = by_cluster(rows, lambda r: r["day"], lambda r: np.eye(8)[r["k"]])
    res = boot(num, den)
    return {"n": len(rows), "clusters": len(den),
            "bins": {BINS[k]: {"return": round(res[k][0], 4), "ci": r3(res[k][1:]),
                               "freq": round(float(freq[:, k].sum() / den.sum()), 4),
                               "verdict": verdict_a(res[k])} for k in range(8)}}


def verdict_a(res):
    if res[1] > 1.00:
        return "候选"
    if res[2] < 0.80:
        return "重水档"
    return "-"


# ── B ───────────────────────────────────────────────────────────────────────────────
def devig_prop(odds):
    q = np.array([1 / o for o in odds])
    return q / q.sum()


def power_fair(odds):
    """幂法去水：解出指数 k 使 Σ(1/赔率)^k＝1，再交给唯一实现 `prices.devig_power`
    （它按 (比例 fair)^beta 归一，与 (1/赔率)^k 归一逐项相同）。2026-11-20 提交前为过
    单一来源守卫改写，数值与原内联实现一致到 1e-12，结果文件未重跑。"""
    q = np.array([1 / o for o in odds])
    lo, hi = 1.0, 5.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if (q ** mid).sum() > 1:
            lo = mid
        else:
            hi = mid
    fair = prices.devig_power(dict(enumerate(odds)), lo)
    return np.array([fair[i] for i in range(len(odds))])


def calibration(rows, probs):
    """实际频率 − 平均隐含概率，按业务日聚类自助。"""
    for r, p in zip(rows, probs):
        r["_p"] = p
    num, den = by_cluster(rows, lambda r: r["day"], lambda r: np.eye(8)[r["k"]] - r["_p"])
    imp, _ = by_cluster(rows, lambda r: r["day"], lambda r: r["_p"])
    res = boot(num, den)
    out = {}
    for k in range(8):
        d, lo, hi = res[k]
        biased = (lo > 0 or hi < 0) and abs(d) >= 0.015
        out[BINS[k]] = {"implied": round(float(imp[:, k].sum() / den.sum()), 4),
                        "actual": round(float(imp[:, k].sum() / den.sum()) + d, 4),
                        "diff_pp": round(d * 100, 2), "ci_pp": [round(lo * 100, 2), round(hi * 100, 2)],
                        "verdict": "定价偏" if biased else "-"}
    return out


# ── C ───────────────────────────────────────────────────────────────────────────────
def cover_table(rows, label):
    days = defaultdict(list)
    for r in rows:
        days[r["day"]].append(r)
    keys = sorted(days)
    out = {}
    for c in COVERS:
        w = len(c)
        # 每个业务日：x_i＝命中时的赔率（否则 0），h_i＝命中与否
        S = {n: [] for n in (1, 2, 3)}       # 回报分子（已除成本）
        H = {n: [] for n in (1, 2, 3)}
        for d in keys:
            x = np.array([r["odds"] if r["k"] in c else 0.0 for r in days[d]])
            h = (x > 0).astype(float)
            m = len(x)
            for arr, store, cost in ((x, S, w), (h, H, 1)):
                s1, s2, s3 = arr.sum(), (arr ** 2).sum(), (arr ** 3).sum()
                store[1].append((s1 / m / cost, m))
                store[2].append(((s1 * s1 - s2) / (m * (m - 1)) / cost ** 2 if m >= 2 else np.nan, m))
                store[3].append(((s1 ** 3 - 3 * s1 * s2 + 2 * s3) / (m * (m - 1) * (m - 2)) / cost ** 3
                                 if m >= 3 else np.nan, m))
        cell = {}
        # 单场：按场等权（Σ回报 ÷ Σ场数），与 A 同口径
        v = np.array([a for a, _ in S[1]])
        mm = np.array([m for _, m in S[1]], float)
        hv = np.array([a for a, _ in H[1]])
        p, lo, hi = boot(v * mm, mm)
        cell["single"] = {"return": round(p, 4), "ci": r3((lo, hi)),
                          "hit": round(float((hv * mm).sum() / mm.sum()), 4), "n_days": len(mm),
                          "n_matches": int(mm.sum())}
        for n in (2, 3):
            v = np.array([a for a, _ in S[n]])
            hv = np.array([a for a, _ in H[n]])
            ok = ~np.isnan(v)
            v, hv = v[ok], hv[ok]
            p, lo, hi = boot(v, np.ones(len(v)))
            # 同一批业务日上的单场回报（业务日等权），核 r^n
            base = np.array([a for a, _ in S[1]])[ok].mean()
            cell[f"{n}x1"] = {"return": round(p, 4), "ci": r3((lo, hi)), "hit": round(float(hv.mean()), 4),
                              "n_days": int(ok.sum()), "notes_per_ticket": w ** n,
                              "single_same_days": round(float(base), 4),
                              "ratio_to_r_pow_n": round(float(p / base ** n), 4) if base > 0 else None}
        for s in cell.values():
            s["verdict"] = "候选" if s["ci"][0] > 1.00 else "-"
        out[cover_name(c)] = cell
    flat = [(name, s, cell[s]) for name, cell in out.items() for s in cell]
    best = max(flat, key=lambda t: t[2]["return"])
    best_lo = max(flat, key=lambda t: t[2]["ci"][0])
    ratios = [cell[s]["ratio_to_r_pow_n"] for cell in out.values() for s in ("2x1", "3x1")
              if cell[s]["ratio_to_r_pow_n"]]
    return {"label": label, "cells": len(flat),
            "candidates": [f"{a} {b}" for a, b, c_ in flat if c_["verdict"] == "候选"],
            "least_bad_by_point": {"cover": best[0], "structure": best[1], **best[2]},
            "least_bad_by_lower_bound": {"cover": best_lo[0], "structure": best_lo[1], **best_lo[2]},
            "r_pow_n_ratio": {"median": round(float(np.median(ratios)), 4),
                              "min": round(float(min(ratios)), 4), "max": round(float(max(ratios)), 4)},
            "table": out}


def main(root: Path):
    out = {"script": Path(__file__).name, "bootstrap": {"B": B, "seed": SEED}}
    hist, mismatch = load_hist(root)
    board_all, used, skipped, appear = load_board(root)
    board, missing, src = attach_results(board_all, root, hist)

    # ── 诊断 ──
    gaps = sorted((b["kick"] - b["snap"]).total_seconds() / 3600 for b in board)
    ov = [b for b in board if b["hist"]]
    ratio = np.array([b["odds"] / b["hist"]["odds"] for b in ov if b["hist"]["k"] == b["k"]])
    name_bad = sum(1 for b in ov if not (b["home"] and b["hist"]["home"]
                                         and (b["home"][:2] in b["hist"]["home"] or b["hist"]["home"][:2] in b["home"])))
    bold_keys = Counter()
    for f in glob.glob(str(root / "jczq/daily/*/bold_odds.json")):
        try:
            for m in json.loads(Path(f).read_text(encoding="utf-8")).values():
                if isinstance(m, dict):
                    bold_keys.update(m.keys())
        except Exception:
            pass
    out["data"] = {
        "hist": {"matches": len(hist), "days": len({r["day"] for r in hist}),
                 "span": [min(r["day"] for r in hist), max(r["day"] for r in hist)],
                 "ttg_outcome_vs_score_mismatch": mismatch},
        "board": {"files_used": used, "files_without_lastUpdateTime": skipped,
                  "matches_with_prekick_ttg": len(board_all), "with_result": len(board),
                  "no_result": len(missing), "no_result_days": dict(Counter(missing)),
                  "result_source": dict(src), "span": [min(b["day"] for b in board), max(b["day"] for b in board)],
                  "appearances_per_match": dict(sorted(Counter(appear.values()).items())),
                  "ttg_single_flag": dict(Counter(str(b["single"]) for b in board)),
                  "snapshot_to_kickoff_hours": {"p10": round(gaps[len(gaps) // 10], 1),
                                                "median": round(gaps[len(gaps) // 2], 1),
                                                "p90": round(gaps[len(gaps) * 9 // 10], 1),
                                                "max": round(gaps[-1], 1)},
                  "overlap_with_hist": len(ov),
                  "overlap_outcome_mismatch": sum(1 for b in ov if b["hist"]["k"] != b["k"]),
                  "overlap_name_mismatch": name_bad,
                  "snapshot_odds_over_final_sp": {
                      "n": int(len(ratio)), "identical_share": round(float((np.abs(ratio - 1) < 1e-9).mean()), 4),
                      "mean": round(float(ratio.mean()), 4), "p10": round(float(np.percentile(ratio, 10)), 4),
                      "median": round(float(np.median(ratio)), 4), "p90": round(float(np.percentile(ratio, 90)), 4)}},
        "bold_odds_markets": dict(bold_keys)}

    # ── A ──
    a = {"all": bin_returns(hist)}
    a["by_abs_ah_line"] = {name: bin_returns([r for r in hist if r["ah"] is not None and lo <= r["ah"] <= hi])
                           for name, lo, hi in (("≤0.25", 0, 0.25), ("0.5–1", 0.5, 1.0), ("≥1.25", 1.25, 99))}
    a["by_abs_hhad_line"] = {name: bin_returns([r for r in hist if r["hhad"] is not None and lo <= r["hhad"] <= hi])
                             for name, lo, hi in (("1", 1, 1), ("≥2", 2, 99))}
    top = [lg for lg, _ in Counter(b["league"] for b in board).most_common(10)]
    a["by_league_board"] = {lg: bin_returns([b for b in board if b["league"] == lg]) for lg in top}
    a["all_board"] = bin_returns(board)
    cells = [(grp, name, k, v) for grp, tab in (("all", {"all": a["all"]}), ("ah", a["by_abs_ah_line"]),
                                               ("hhad", a["by_abs_hhad_line"]), ("league", a["by_league_board"]))
             for name, t in tab.items() for k, v in t["bins"].items()]
    a["summary"] = {"cells": len(cells), "chance_crossings_upper_bound": round(len(cells) * 0.025, 1),
                    "candidates": [f"{g}:{n}:{k}" for g, n, k, v in cells if v["verdict"] == "候选"],
                    "heavy_vig": [f"{g}:{n}:{k}" for g, n, k, v in cells if v["verdict"] == "重水档"]}
    out["A"] = a

    # ── B ──
    over = np.array([sum(1 / o for o in b["ttg"]) - 1 for b in board])
    prop = [devig_prop(b["ttg"]) for b in board]
    powr = [power_fair(b["ttg"]) for b in board]
    bres = {"n": len(board), "clusters": len({b["day"] for b in board}),
            "overround": {"mean": round(float(over.mean()), 4), "p10": round(float(np.percentile(over, 10)), 4),
                          "median": round(float(np.median(over)), 4),
                          "p90": round(float(np.percentile(over, 90)), 4),
                          "implied_return": round(float((1 / (1 + over)).mean()), 4)},
            "calibration_proportional": calibration(board, prop),
            "calibration_power": calibration(board, powr)}
    had_rows, dc_probs, sp_probs = [], [], []
    for b, p in zip(board, prop):
        if not b["had"]:
            continue
        q = devig_prop(b["had"])
        fit = dcfit.fit_match({"home": float(q[0]), "draw": float(q[1]), "away": float(q[2])})
        had_rows.append(b)
        dc_probs.append(np.array([fit["ttg_bands"][f"total_{k}"] for k in range(8)]))
        sp_probs.append(p)
    for r, p, d in zip(had_rows, sp_probs, dc_probs):
        r["_d"] = p - d
    num, den = by_cluster(had_rows, lambda r: r["day"], lambda r: r["_d"])
    res = boot(num, den)
    bres["sporttery_minus_dc_from_had"] = {
        "n": len(had_rows), "no_had": len(board) - len(had_rows),
        "bins": {BINS[k]: {"diff_pp": round(res[k][0] * 100, 2),
                           "ci_pp": [round(res[k][1] * 100, 2), round(res[k][2] * 100, 2)]} for k in range(8)}}
    bres["calibration_dc_from_had"] = calibration(had_rows, dc_probs)
    mean_goals = float(np.mean([b["k"] for b in board]))
    bres["mean_goals_capped7"] = {"actual": round(mean_goals, 3),
                                  "sporttery_implied": round(float(np.mean([p @ np.arange(8) for p in prop])), 3),
                                  "dc_from_had": round(float(np.mean([d @ np.arange(8) for d in dc_probs])), 3)}
    bres["biased_bins"] = {m: [k for k, v in bres[m].items() if v["verdict"] == "定价偏"]
                           for m in ("calibration_proportional", "calibration_power")}
    out["B"] = bres

    # ── C ──
    out["C"] = {"board": cover_table(board, "BOARD 快照赔率"), "hist": cover_table(hist, "HIST 结算 SP")}

    # ── D（探索） ──
    def fav(b):
        return float(devig_prop(b["had"]).max()) if b["had"] else None
    out["D_exploratory"] = {name: bin_returns([b for b in board if fav(b) is not None and lo <= fav(b) < hi])
                            for name, lo, hi in (("<45%", 0, 0.45), ("45–60%", 0.45, 0.60), ("≥60%", 0.60, 1.01))}

    # ── 事后（只描述） ──
    regime = lambda b: "low≈20.4%" if sum(1 / o for o in b["ttg"]) - 1 < 0.22 else "high≈25.4%"
    spans, prev = [], None
    for b in sorted(board_all, key=lambda b: b["day"]):
        g = regime(b)
        if g != prev:
            spans.append({"from": b["day"], "regime": g, "matches": 0})
            prev = g
        spans[-1]["matches"] += 1
        spans[-1]["to"] = b["day"]
    post = {"P1_overround_regimes": {"spans_by_business_day": spans, "by_regime": {}}}
    for g in ("high≈25.4%", "low≈20.4%"):
        rows = [b for b in board if regime(b) == g]
        ov_t = np.array([sum(1 / o for o in b["ttg"]) - 1 for b in rows])
        ov_h = np.array([sum(1 / o for o in b["had"]) - 1 for b in rows if b["had"]])
        post["P1_overround_regimes"]["by_regime"][g] = {
            "n": len(rows), "ttg_overround_median": round(float(np.median(ov_t)), 4),
            "ttg_implied_return": round(float((1 / (1 + ov_t)).mean()), 4),
            "had_overround_median": round(float(np.median(ov_h)), 4) if len(ov_h) else None,
            "returns": bin_returns(rows)}
    post["P2_hist_by_period"] = {
        "before_2026-05-18": bin_returns([r for r in hist if r["day"] < "2026-05-18"]),
        "from_2026-05-18": bin_returns([r for r in hist if r["day"] >= "2026-05-18"])}
    post["P3_r_pow_n_ratio_wide_covers"] = {
        key: {name: {s_: cell[s_]["ratio_to_r_pow_n"] for s_ in ("2x1", "3x1")}
              for name, cell in out["C"][key]["table"].items() if name.count("-") >= 2}
        for key in ("board", "hist")}
    out["posthoc"] = post

    ou_rows, ou_lines, ou_days = [], Counter(), set()
    bidx = {(b["day"], b["code"]): b for b in board}
    for f in sorted(glob.glob(str(root / "jczq/daily/*/bold_odds.json"))):
        day = Path(f).parent.name
        try:
            doc = json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception:
            continue
        for code, m in doc.items():
            ou = m.get("over_under") if isinstance(m, dict) else None
            if not ou:
                continue
            ou_lines[str(ou.get("line"))] += 1
            ou_days.add(day)
            b = bidx.get((day, code))
            fair = (ou.get("fair_probability") or {}).get("over")
            if b is None or str(ou.get("line")) != "2.5" or fair is None:
                continue
            ou_rows.append({"day": day, "k": b["k"], "sp": float(devig_prop(b["ttg"])[3:].sum()),
                            "intl": float(fair), "over": 1.0 if b["k"] >= 3 else 0.0})
    e = {"entries_with_over_under": sum(ou_lines.values()), "days": len(ou_days),
         "span": [min(ou_days), max(ou_days)] if ou_days else None,
         "lines": dict(ou_lines.most_common()), "joined_line_2.5": len(ou_rows)}
    if ou_rows:
        def ci(value):
            num, den = by_cluster(ou_rows, lambda r: r["day"], value)
            p_, lo_, hi_ = boot(num, den)
            return [round(p_ * 100, 2), round(lo_ * 100, 2), round(hi_ * 100, 2)]
        e.update({"actual_over_share": round(float(np.mean([r["over"] for r in ou_rows])), 4),
                  "sporttery_over_mean": round(float(np.mean([r["sp"] for r in ou_rows])), 4),
                  "intl_over_mean": round(float(np.mean([r["intl"] for r in ou_rows])), 4),
                  "sporttery_minus_intl_pp": ci(lambda r: r["sp"] - r["intl"]),
                  "actual_minus_sporttery_pp": ci(lambda r: r["over"] - r["sp"]),
                  "actual_minus_intl_pp": ci(lambda r: r["over"] - r["intl"]),
                  "corr_sporttery_intl": round(float(np.corrcoef([r["sp"] for r in ou_rows],
                                                                 [r["intl"] for r in ou_rows])[0, 1]), 4),
                  "brier": {"sporttery": round(float(np.mean([(r["over"] - r["sp"]) ** 2 for r in ou_rows])), 4),
                            "intl": round(float(np.mean([(r["over"] - r["intl"]) ** 2 for r in ou_rows])), 4)}})
    out["E_intl_over_under"] = e

    target = Path(__file__).with_suffix(".json")
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    # ── 屏幕摘要 ──
    print("数据", json.dumps(out["data"], ensure_ascii=False))
    print("\nA 八档回报（HIST 全量 n=%d，%d 个业务日）" % (a["all"]["n"], a["all"]["clusters"]))
    for k, v in a["all"]["bins"].items():
        print(f"  {k:>2}  回报 {v['return']:.3f}  [{v['ci'][0]:.3f}, {v['ci'][1]:.3f}]  频率 {v['freq']:.3f}  {v['verdict']}")
    print("  格数", a["summary"]["cells"], "候选", a["summary"]["candidates"], "重水", a["summary"]["heavy_vig"])
    for grp in ("by_abs_ah_line", "by_abs_hhad_line"):
        for name, t in a[grp].items():
            print(f"  {grp} {name} n={t['n']}: " + " ".join(f"{k}:{v['return']:.2f}" for k, v in t["bins"].items()))
    for name, t in a["by_league_board"].items():
        print(f"  联赛 {name} n={t['n']}: " + " ".join(f"{k}:{v['return']:.2f}" for k, v in t["bins"].items()))
    print("  BOARD 全量 n=%d: " % a["all_board"]["n"]
          + " ".join(f"{k}:{v['return']:.3f}[{v['ci'][0]:.2f},{v['ci'][1]:.2f}]" for k, v in a["all_board"]["bins"].items()))
    print("\nB n=%d 水位" % bres["n"], bres["overround"], "均进球", bres["mean_goals_capped7"])
    for m in ("calibration_proportional", "calibration_power", "calibration_dc_from_had"):
        print(" ", m)
        for k, v in bres[m].items():
            print(f"    {k:>2} 隐含 {v['implied']:.3f} 实际 {v['actual']:.3f} 差 {v['diff_pp']:+.2f}pp {v['ci_pp']} {v['verdict']}")
    print("  体彩 − DC(had)", {k: (v["diff_pp"], v["ci_pp"]) for k, v in bres["sporttery_minus_dc_from_had"]["bins"].items()})
    for key in ("board", "hist"):
        c = out["C"][key]
        print(f"\nC {c['label']} 格数 {c['cells']} 候选 {c['candidates']}")
        print("  最不亏（点）", c["least_bad_by_point"])
        print("  最不亏（下界）", c["least_bad_by_lower_bound"])
        print("  r^n 比值", c["r_pow_n_ratio"])
        for name, cell in c["table"].items():
            print(f"  {name:>9} " + "  ".join(
                f"{s}: {cell[s]['return']:.3f}[{cell[s]['ci'][0]:.2f},{cell[s]['ci'][1]:.2f}] 中{cell[s]['hit']:.3f}"
                for s in ("single", "2x1", "3x1")))
    print("\nD（探索）")
    for name, t in out["D_exploratory"].items():
        print(f"  热度 {name} n={t['n']}: " + " ".join(f"{k}:{v['return']:.2f}" for k, v in t["bins"].items()))
    print("\n事后 P1", json.dumps(post["P1_overround_regimes"]["spans_by_business_day"], ensure_ascii=False))
    for g, t in post["P1_overround_regimes"]["by_regime"].items():
        print(f"  {g} n={t['n']} ttg水位中位 {t['ttg_overround_median']} 隐含回报 {t['ttg_implied_return']} "
              f"had水位中位 {t['had_overround_median']}: "
              + " ".join(f"{k}:{v['return']:.2f}" for k, v in t["returns"]["bins"].items()))
    for name, t in post["P2_hist_by_period"].items():
        print(f"  P2 {name} n={t['n']}: " + " ".join(
            f"{k}:{v['return']:.3f}[{v['ci'][0]:.2f},{v['ci'][1]:.2f}]" for k, v in t["bins"].items()))
    print("  P3", json.dumps(post["P3_r_pow_n_ratio_wide_covers"], ensure_ascii=False))
    print("E", json.dumps(e, ensure_ascii=False))
    print("\n→", target)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
