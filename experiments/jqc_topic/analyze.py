# ruff: noqa: E501
"""进球彩专题（2026-12-15）· 主分析：奖金历史、大众偏差、滚存、同预算三玩法对比、Jun 的票、选格回测。

只读：官方历史（fetch_official.py 的结构化表）、football-data 外部表（含 12-15 拉新的 2026-27）、
体彩板面快照（jczq/daily/*/sporttery_markets.json）、足彩备料板面（crowd_model.load_observations）、
betslips.jsonl（只读 Jun 的 6 张进球彩票）。不写账本、不接生产流程。

事前写定（跑之前定，不因结果改）：
- 概率口径：calibrate.py 选出的联合口径（M2＝独立泊松 × 训练段经验校正表），场与场独立相乘。
  每场市场价优先用体彩板面（官方 infohubMatchId＝板面 matchId；胜平负 + 总进球八档），
  其次 football-data 非收盘均价（胜平负 + 大小球 2.5）；四场都有才算这一期对上。
- 大众模型：share(c) ∝ P(c)^b · exp(Σ θ_格类型 · 该类格个数)，逐期归一（Z 按场分解精确算）；
  在 2025-01-01 之前开奖的对上期上用「开出组合的 log 占比」最小二乘拟合，2025-01-01 起的期只做检验。
  占比＝一等奖注数 ÷（销量 ÷ 2）。空奖期进不了拟合（单报）。
- 回放：每期同样注数（100 / 192 / 400 注 ≈ ¥200 / ¥384 / ¥800），策略：
  R1 每队按边际概率贪心加格的复式（「每队独立挑格」，Jun 的做法的机械版）；
  R2 按同场联合概率最优的单张复式（同注数上限下命中率最高的矩形）；
  T1 概率最高的 K 个组合（单式，命中率上界）；
  E1 期望回报（0.64·P/share_hat）最高的 K 个组合；E2 概率前 8K 里期望回报最高的 K 个。
  E1/E2 只在检验段（2025 起）读数。奖金＝官方一等奖单注（税前；另报税后：单注 >¥1 万扣 20%）；
  命中而当期无人中奖的期按「0.64×销量 + 上期滚存」估独得（封顶 500 万），标「估」；
  不计派奖加奖，不计自己这注对奖池的稀释。
- 结论只报数与区间（按期自助 2000 次，种子 7），样本小就写样本小。

    uv run python -I experiments/jqc_topic/analyze.py --data <.nutmeg-data>
产物：analytics/jqc-topic-2026-12-15/analysis.json、joined.jsonl（逐期对上的 λ 与概率）。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model as M  # noqa: E402

SEED, BOOT = 7, 2000
PAYOUT = 0.64
NOTE_CAP = 5_000_000
TAX_LINE, TAX = 10_000, 0.20
TEST_FROM = "2025-01-01"
BUDGETS = (100, 192, 400)
TYPES = [f"{s}{c}" for s in ("主", "客") for c in M.CELLS]
JUN_SLIPS = ("26242", "26243", "26244", "26259", "26260", "26261")
JUN_26263 = {"1": "12", "2": "01", "3": "13", "4": "02", "5": "23", "6": "12", "7": "123", "8": "0"}


def q(vals, ps=(10, 25, 50, 75, 90)):
    v = [x for x in vals if x is not None]
    if not v:
        return None
    return {f"p{p}": round(float(np.percentile(v, p)), 6) for p in ps} | {"n": len(v), "mean": round(float(np.mean(v)), 6)}


def after_tax(x):
    return x * (1 - TAX) if x > TAX_LINE else x


def first_level(levels):
    return next((lv for lv in levels if lv["level"] == "一等奖"), None)


def rj_level(levels):
    """任九在官方表里的奖级名是「任选9场」（另有「任选9场派奖」）。"""
    return next((lv for lv in levels if lv["level"] == "任选9场"), None)


def boot_ratio(num, den, rng, n=BOOT):
    num, den = np.asarray(num, float), np.asarray(den, float)
    if len(num) == 0:
        return None
    idx = rng.integers(0, len(num), (n, len(num)))
    r = num[idx].sum(1) / den[idx].sum(1)
    return [round(float(np.percentile(r, 2.5)), 3), round(float(num.sum() / den.sum()), 3), round(float(np.percentile(r, 97.5)), 3)]


# ── 读数据 ─────────────────────────────────────────────────────────────────────
def load_jsonl(path):
    return [json.loads(line) for line in open(path, encoding="utf-8")]


def jqc_frame(rows):
    out = []
    prev_pool = 0.0
    for r in rows:
        f = first_level(r["levels"]) or {}
        it = dict(r)
        it["count"] = f.get("count")
        it["amount"] = f.get("amount")
        it["total"] = f.get("total")
        it["promo"] = [lv for lv in r["levels"] if lv["level"] != "一等奖"]
        it["pool_before"] = prev_pool
        prev_pool = r["pool_after"] or 0.0
        it["void"] = r["cells"] is None or any(c is None for c in r["cells"])
        out.append(it)
    return out


# ── A 规则在数据里的样子 ────────────────────────────────────────────────────────
def part_rules(J):
    with_sales = [i for i in J if i["sales"] and i["count"]]
    ratio = [i["total"] / i["sales"] for i in with_sales if i["total"] and i["pool_before"] == 0]
    by_year = defaultdict(Counter)
    for i in J:
        y = (i["draw_date"] or "")[:4]
        by_year[y]["issues"] += 1
        by_year[y]["empty"] += int(not i["count"])
        by_year[y]["rollover_in"] += int(i["pool_before"] > 0)
        by_year[y]["void_cell"] += int(i["void"])
        by_year[y]["promo"] += int(bool(i["promo"]))
    capped = [i for i in J if i["amount"] and i["amount"] >= NOTE_CAP]
    promo = [{"issue": i["issue"], "promo": i["promo"]} for i in J if i["promo"]]
    hours = []
    for i in J[-300:]:
        if i["sale_end"] and i["sale_begin"]:
            from datetime import datetime
            a = datetime.fromisoformat(i["sale_begin"])
            b = datetime.fromisoformat(i["sale_end"])
            hours.append((b - a).total_seconds() / 3600)
    return {
        "payout_first_total_over_sales_no_pool_in": q(ratio, (1, 50, 99)),
        "by_year": {y: dict(c) for y, c in sorted(by_year.items())},
        "notes_at_cap": len(capped),
        "max_amount": max((i["amount"] or 0) for i in J),
        "promo_issues": len(promo), "promo_examples": promo[:3] + promo[-2:],
        "sale_window_hours_last300": q(hours, (10, 50, 90)),
        "sale_end_clock_last300": Counter((i["sale_end"] or "")[11:16] for i in J[-300:]).most_common(6),
    }


# ── B 奖金与中奖频率：三玩法 ────────────────────────────────────────────────────
def game_stats(items, label):
    """items: [{date, sales, count, amount}]；count=0 视为空奖。"""
    items = [x for x in items if x["sales"]]
    amounts = [x["amount"] for x in items if x["count"]]
    hit_rate = [x["count"] / (x["sales"] / 2) for x in items if x["count"] is not None]
    return {"label": label, "n": len(items), "span": [items[0]["date"], items[-1]["date"]] if items else None,
            "prize_quantiles": q(amounts), "empty_rate": round(sum(1 for x in items if not x["count"]) / len(items), 4) if items else None,
            "sales_median": float(np.median([x["sales"] for x in items])) if items else None,
            "crowd_hit_per_note_median": float(np.median(hit_rate)) if hit_rate else None,
            "crowd_one_in_median": round(1 / float(np.median(hit_rate))) if hit_rate and np.median(hit_rate) > 0 else None,
            "share_prize_ge_100k": round(sum(1 for a in amounts if a >= 100_000) / len(amounts), 4) if amounts else None,
            "share_prize_le_5k": round(sum(1 for a in amounts if a <= 5_000) / len(amounts), 4) if amounts else None}


def part_prizes(J, S):
    out = {}
    for lo, tag in (("2019-01-01", "2019起"), ("2024-01-01", "2024起")):
        jq = [{"date": i["draw_date"], "sales": i["sales"], "count": i["count"] or 0, "amount": i["amount"]} for i in J if i["draw_date"] >= lo]
        rj, s1, s2 = [], [], []
        for s in S:
            if s["draw_date"] < lo:
                continue
            r = rj_level(s["rj_levels"]) or {}
            rj.append({"date": s["draw_date"], "sales": s["sales_rj"], "count": r.get("count") or 0, "amount": r.get("amount")})
            f1 = next((lv for lv in s["sfc_levels"] if lv["level"] == "一等奖"), {})
            f2 = next((lv for lv in s["sfc_levels"] if lv["level"] == "二等奖"), {})
            s1.append({"date": s["draw_date"], "sales": s["sales_sfc"], "count": f1.get("count") or 0, "amount": f1.get("amount")})
            s2.append({"date": s["draw_date"], "sales": s["sales_sfc"], "count": f2.get("count") or 0, "amount": f2.get("amount")})
        out[tag] = [game_stats(jq, "进球彩一等"), game_stats(rj, "任九"), game_stats(s1, "胜负彩一等"), game_stats(s2, "胜负彩二等")]
        # 「比任九和 14 场还高」的频率：同一日开奖的期配对
        rj_by_day = {x["date"]: x for x in rj}
        s1_by_day = {x["date"]: x for x in s1}
        pairs_rj = [(i["amount"], rj_by_day[i["date"]]["amount"]) for i in jq if i["count"] and i["date"] in rj_by_day and rj_by_day[i["date"]]["count"]]
        pairs_s1 = [(i["amount"], s1_by_day[i["date"]]["amount"]) for i in jq if i["count"] and i["date"] in s1_by_day and s1_by_day[i["date"]]["count"]]
        out[tag + "_sameday"] = {
            "jqc_gt_rj": [sum(a > b for a, b in pairs_rj), len(pairs_rj)],
            "jqc_gt_sfc1": [sum(a > b for a, b in pairs_s1), len(pairs_s1)]}
    return out


# ── C 对上赛前概率 ──────────────────────────────────────────────────────────────
def join(J, data: Path, C):
    from nutmeg.data.team_aliases import load_club_team_aliases

    aliases = {k.replace(" ", ""): v for k, v in load_club_team_aliases().items()}
    rows = M.load_fd_rows(data)
    idx = M.fd_index(rows)
    boards = M.load_boards(data)
    votes = defaultdict(Counter)
    for it in J:
        for m in it["matches"]:
            if m["home"] and m["league"] in M.FD_DIV:
                row, _ = M.fd_find(m, idx, aliases)
                if row is not None:
                    votes[(M.FD_DIV[m["league"]], m["home"])][row["home"]] += 1
                    votes[(M.FD_DIV[m["league"]], m["away"])][row["away"]] += 1
    learned = {}
    for key, c in votes.items():
        (name, top), total = c.most_common(1)[0], sum(c.values())
        if top >= 2 and top / total >= 0.9:
            learned[key] = name
    joined, how = [], Counter()
    for it in J:
        if len(it["matches"]) != 4 or it["void"] or (it["draw_date"] or "") < "2019-07-01":
            continue
        lams, srcs = [], []
        for m in it["matches"]:
            got = None
            entry = boards.get(str(m["infohub_id"])) if m.get("infohub_id") else None
            if entry:
                b = M.board_lambda(entry)
                if b:
                    got, src = (b[0], b[1]), "board:" + b[2]
            if got is None:
                row, why = M.fd_find(m, idx, aliases, learned)
                if row is not None and row["three_pre"] and row["over_pre"] is not None:
                    got, src = M.solve(row["three_pre"], 0, over25=row["over_pre"]), "fd_pre:" + why
            if got is None:
                break
            lams.append(got)
            srcs.append(src)
        if len(lams) != 4:
            continue
        for s in srcs:
            how[s.split(":")[0]] += 1
        joined.append({"it": it, "lams": lams, "src": srcs, "tables": [M.joint(lh, la, "M2", C) for lh, la in lams]})
    return joined, dict(how), {"learned_names": len(learned)}


def realized_index(cells):
    return tuple(int(c) for c in cells)


# ── 大众模型 ────────────────────────────────────────────────────────────────────
def type_counts(cells):
    n = np.zeros(8)
    for k, c in enumerate(cells):
        n[(0 if k % 2 == 0 else 4) + c] += 1
    return n


def log_z(tables, b, theta):
    """log Σ_c P(c)^b exp(θ·n(c))，按场分解。"""
    tot = 0.0
    for t in tables:
        w = (t ** b) * np.exp(theta[:4][:, None] + theta[4:][None, :])
        tot += math.log(w.sum())
    return tot


def crowd_fit(rows):
    """rows: [(tables, cells, log_share)] → (b, θ)；最小二乘 on log share。θ 主0、客0 固定为 0（可辨识）。"""
    def unpack(x):
        theta = np.zeros(8)
        theta[[1, 2, 3, 5, 6, 7]] = x[1:]
        return x[0], theta

    def resid(x):
        b, th = unpack(x)
        out = []
        for tables, cells, ls in rows:
            lp = sum(math.log(tables[k][cells[2 * k], cells[2 * k + 1]]) for k in range(4))
            pred = b * lp + float(type_counts(cells) @ th) - log_z(tables, b, th)
            out.append(pred - ls)
        return np.array(out)

    x = lm(resid, np.r_[1.0, np.zeros(6)])
    b, th = unpack(x)
    return b, th, resid


def lm(f, x0, iters=60, eps=1e-6):
    """Levenberg–Marquardt（数值雅可比；仓库没有 scipy，不为一次性分析加依赖）。"""
    x, lam = np.asarray(x0, float), 1e-2
    r = f(x)
    cost = float(r @ r)
    for _ in range(iters):
        Jm = np.empty((len(r), len(x)))
        for k in range(len(x)):
            dx = np.zeros_like(x)
            dx[k] = eps
            Jm[:, k] = (f(x + dx) - r) / eps
        g, H = Jm.T @ r, Jm.T @ Jm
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


def crowd_logshare_table(tables, b, th):
    """65,536 个组合的 log share_hat。"""
    out = None
    for t in tables:
        w = (t ** b) * np.exp(th[:4][:, None] + th[4:][None, :])
        lw = np.log(w / w.sum())
        out = lw if out is None else np.add.outer(out, lw)
    return out


# ── 选格 ────────────────────────────────────────────────────────────────────────
SUBSETS = [tuple(i for i in range(4) if mask >> i & 1) for mask in range(1, 16)]


def match_frontier(t):
    """单场：每个注数（|A|·|B|）下命中概率最高的 (A, B)。"""
    best = {}
    for A in SUBSETS:
        for B in SUBSETS:
            s = len(A) * len(B)
            p = float(t[np.ix_(A, B)].sum())
            if s not in best or p > best[s][0]:
                best[s] = (p, A, B)
    return best


def best_rectangle(tables, K):
    fr = [match_frontier(t) for t in tables]
    keys = [sorted(f) for f in fr]
    best = (0.0, None)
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
    sets = []
    for A, B in best[1]:
        sets += [A, B]
    return sets


def crowd_match_tables(tables, b, th):
    """大众模型按场分解：每场 4×4 的 share 因子（逐场归一，乘起来就是组合的 share_hat）。"""
    out = []
    for t in tables:
        w = (t ** b) * np.exp(th[:4][:, None] + th[4:][None, :])
        out.append(w / w.sum())
    return out


def ev_rectangle(tables, shares, K, floor):
    """（事后）单张复式里「期望回报」最高的那张，约束：命中率 ≥ floor。
    期望回报按场可分：Σ_{矩形} P/share＝Π_场 Σ_{A×B} t/s。拉格朗日：每场打分 log ev + μ·log p，
    μ 从小到大试，取第一个满足命中率下限的。"""
    opts = []
    for t, sh in zip(tables, shares, strict=True):
        per = {}
        for A in SUBSETS:
            for B in SUBSETS:
                n = len(A) * len(B)
                idx = np.ix_(A, B)
                per.setdefault(n, []).append((float(t[idx].sum()), float((t[idx] / sh[idx]).sum()), A, B))
        opts.append(per)
    for mu in (0, 0.25, 0.5, 1, 1.5, 2, 3, 4, 6, 8, 12, 20, 50):
        frs = []
        for per in opts:
            fr = {}
            for n, lst in per.items():
                fr[n] = max(lst, key=lambda o: math.log(o[1]) + mu * math.log(o[0]))
            frs.append(fr)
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
            sets = []
            for o in best[1]:
                sets += [o[2], o[3]]
            return sets, mu
    return None, None


def greedy_marginal_rectangle(tables, K):
    """每队按自己的边际概率挑格（不看同场相关）：从每队最可能一格起，反复给「对数概率增益 ÷ 对数注数增量」最大的队加下一格。"""
    margs = []
    for t in tables:
        margs += [t.sum(1), t.sum(0)]
    order = [list(np.argsort(-m)) for m in margs]
    take = [1] * 8
    while True:
        notes = math.prod(take)
        best, arg = -1, None
        for k in range(8):
            if take[k] == 4 or notes // take[k] * (take[k] + 1) > K:
                continue
            m = margs[k]
            cur = sum(m[order[k][:take[k]]])
            new = cur + m[order[k][take[k]]]
            gain = math.log(new / cur) / math.log((take[k] + 1) / take[k])
            if gain > best:
                best, arg = gain, k
        if arg is None:
            break
        take[arg] += 1
    return [tuple(sorted(order[k][:take[k]])) for k in range(8)]


def rect_prob(tables, sets):
    return math.prod(float(tables[k][np.ix_(sets[2 * k], sets[2 * k + 1])].sum()) for k in range(4))


def rect_notes(sets):
    return math.prod(len(s) for s in sets)


def correct_count_dist(tables, sets):
    """矩形票：8 格里猜中几格的分布（同场用联合表）。"""
    dist = np.array([1.0])
    for k in range(4):
        t = tables[k]
        A, B = set(sets[2 * k]), set(sets[2 * k + 1])
        d = np.zeros(3)
        for i in range(4):
            for j in range(4):
                d[(i in A) + (j in B)] += t[i, j]
        dist = np.convolve(dist, d)
    return dist  # 下标＝猜中格数 0..8


def in_rect(cells, sets):
    return all(cells[k] in sets[k] for k in range(8))


# ── 回放 ────────────────────────────────────────────────────────────────────────
def prize_if_hit(it):
    """命中时一注的奖金（税前）与是否估计。"""
    if it["count"]:
        return it["amount"], False
    est = min(PAYOUT * (it["sales"] or 0) + (it["pool_before"] or 0), NOTE_CAP)
    return est, True


def replay(joined, crowd=None, crowd_rev=None):
    out = {}
    for K in BUDGETS:
        recs = defaultdict(list)
        for j in joined:
            it, tables = j["it"], j["tables"]
            cells = realized_index(it["cells"])
            P = M.combos(tables)
            flat = P.ravel()
            real_flat = np.ravel_multi_index(cells, (4,) * 8)
            prize, est = prize_if_hit(it)
            strategies = {}
            r1 = greedy_marginal_rectangle(tables, K)
            strategies["R1"] = (rect_notes(r1), rect_prob(tables, r1), in_rect(cells, r1))
            r2 = best_rectangle(tables, K)
            strategies["R2"] = (rect_notes(r2), rect_prob(tables, r2), in_rect(cells, r2))
            top = np.argpartition(-flat, K)[:K]
            strategies["T1"] = (K, float(flat[top].sum()), bool(real_flat in set(top.tolist())))
            # （事后，标出）Z2：概率前 8K 里 0 球格最多的 K 个（同数按概率），不用大众模型的透明版
            pool8 = np.argpartition(-flat, 8 * K)[:8 * K]
            zeros = np.zeros((4,) * 8)
            for ax in range(8):
                shape = [1] * 8
                shape[ax] = 4
                zeros = zeros + (np.arange(4) == 0).reshape(shape)
            zf = zeros.ravel()[pool8]
            z2 = pool8[np.lexsort((-flat[pool8], -zf))[:K]]
            strategies["Z2"] = (K, float(flat[z2].sum()), bool(real_flat in set(z2.tolist())))
            # （事后，标出）E2r：大众模型用检验段（2025 起）拟合，在训练段（2025 前）回放＝反向切分
            if crowd_rev is not None and it["draw_date"] < TEST_FROM:
                b, th = crowd_rev
                ls = crowd_logshare_table(tables, b, th).ravel()
                ev = np.log(flat) - ls
                e2 = pool8[np.argsort(-ev[pool8])[:K]]
                strategies["E2r"] = (K, float(flat[e2].sum()), bool(real_flat in set(e2.tolist())))
                ev_pred_e2r = float((flat[e2] * PAYOUT / np.exp(ls[e2])).sum() / K)
            ev_pred = {}
            seg_model = crowd if it["draw_date"] >= TEST_FROM else crowd_rev
            if "E2r" in strategies:
                ev_pred["E2r"] = ev_pred_e2r
            if seg_model is not None:
                bb, tt = seg_model
                ls_seg = crowd_logshare_table(tables, bb, tt).ravel()
                for nm, sel in (("T1", top), ("Z2", z2)):
                    ev_pred[nm] = float((flat[sel] * PAYOUT / np.exp(ls_seg[sel])).sum() / len(sel))
                shares = crowd_match_tables(tables, bb, tt)
                r2e, mu = ev_rectangle(tables, shares, K, 0.5 * strategies["R2"][1])
                if r2e is not None:
                    tag = "R2E" if it["draw_date"] >= TEST_FROM else "R2Er"
                    strategies[tag] = (rect_notes(r2e), rect_prob(tables, r2e), in_rect(cells, r2e))
                    pr = M.combos(tables)
                    lsr = crowd_logshare_table(tables, bb, tt)
                    mask = np.zeros((4,) * 8, bool)
                    mask[np.ix_(*r2e)] = True
                    ev_pred[tag] = float((pr[mask] * PAYOUT / np.exp(lsr[mask])).sum() / rect_notes(r2e))
                r2 = best_rectangle(tables, K)
                mask = np.zeros((4,) * 8, bool)
                mask[np.ix_(*r2)] = True
                lsr = crowd_logshare_table(tables, bb, tt)
                ev_pred["R2"] = float((M.combos(tables)[mask] * PAYOUT / np.exp(lsr[mask])).sum() / rect_notes(r2))
            if crowd is not None and it["draw_date"] >= TEST_FROM:
                b, th = crowd
                ls = crowd_logshare_table(tables, b, th).ravel()
                ev = np.log(flat) - ls
                e1 = np.argpartition(-ev, K)[:K]
                strategies["E1"] = (K, float(flat[e1].sum()), bool(real_flat in set(e1.tolist())))
                pool = np.argpartition(-flat, 8 * K)[:8 * K]
                e2 = pool[np.argsort(-ev[pool])[:K]]
                strategies["E2"] = (K, float(flat[e2].sum()), bool(real_flat in set(e2.tolist())))
                ev_pred["E2"] = float((flat[e2] * PAYOUT / np.exp(ls[e2])).sum() / K)
            for name, (notes, p, hit) in strategies.items():
                recs[name].append({"issue": it["issue"], "date": it["draw_date"], "notes": notes, "p": p, "hit": hit, "amount": it["amount"], "count": it["count"], "ev_pred": ev_pred.get(name),
                                   "prize": prize if hit else 0.0, "prize_tax": after_tax(prize) if hit else 0.0,
                                   "est": est and hit, "test": it["draw_date"] >= TEST_FROM})
        out[K] = recs
    return out


def summarize_replay(recs, rng, which=None):
    res = {}
    for name, rs in recs.items():
        for seg in ("all", "train", "test", "y2026"):
            if seg == "y2026":
                sub = [r for r in rs if r["date"] >= "2026-01-01"]
            else:
                sub = [r for r in rs if seg == "all" or (seg == "test") == r["test"]]
            if name in ("E1", "E2") and seg == "train":
                continue
            if name in ("E2r", "R2Er") and seg in ("test", "y2026"):
                continue
            if name == "R2E" and seg == "train":
                continue
            if not sub:
                continue
            cost = [2 * r["notes"] for r in sub]
            ret = [r["prize"] for r in sub]
            ret_t = [r["prize_tax"] for r in sub]
            res[f"{name}|{seg}"] = {
                "issues": len(sub), "avg_notes": round(float(np.mean([r["notes"] for r in sub])), 1),
                "model_hit_mean": round(float(np.mean([r["p"] for r in sub])), 4),
                "hits": sum(r["hit"] for r in sub), "hits_est": sum(r["est"] for r in sub),
                "return_pretax": boot_ratio(ret, cost, rng), "return_aftertax": boot_ratio(ret_t, cost, rng),
                "return_drop_top1": round((sum(ret) - max(ret)) / sum(cost), 3) if ret else None,
                "median_prize_when_hit": float(np.median([r["prize"] for r in sub if r["hit"]])) if any(r["hit"] for r in sub) else None,
                "ev_pred_mean": round(float(np.mean([r["ev_pred"] for r in sub if r["ev_pred"] is not None])), 3) if any(r["ev_pred"] is not None for r in sub) else None,
                "hit_list": [[r["issue"], r["prize"], r["count"]] for r in sub if r["hit"]] if name in ("E2", "E2r", "Z2", "R2E", "R2Er") else None,
            }
    return res


# ── 胜负彩 / 任九 同预算 ─────────────────────────────────────────────────────────
def sfc_rj_compare(data: Path, S, rng):
    from nutmeg.decision.crowd_model import load_observations

    obs = load_observations(data / "zucai")
    by_issue = {s["issue"]: s for s in S}
    out = {}
    for K in BUDGETS:
        rec_rj, rec_sfc = [], []
        for o in obs:
            s = by_issue.get(o.issue)
            if not s:
                continue
            ms = sorted(o.board, key=lambda m: m.no)
            opts = []
            for m in ms:
                ps = sorted(m.p.items(), key=lambda kv: -kv[1])
                opts.append([(1, ps[0][1], {ps[0][0]}), (2, ps[0][1] + ps[1][1], {ps[0][0], ps[1][0]}), (3, 1.0, {"3", "1", "0"})])
            res = o.results
            # 胜负彩：14 场全选，DP 选单 / 双 / 三
            best = {1: (0.0, [])}
            for _k, op in enumerate(opts):
                nb = {}
                for notes, (lp, picks) in best.items():
                    for n, p, faces in op:
                        nn = notes * n
                        if nn > K:
                            continue
                        val = lp + math.log(p)
                        if nn not in nb or val > nb[nn][0]:
                            nb[nn] = (val, picks + [faces])
                best = nb
            notes, (lp, picks) = max(best.items(), key=lambda kv: kv[1][0])
            hit_m = [res[k] == "*" or res[k] in picks[k] for k in range(14)]
            miss = [k for k in range(14) if not hit_m[k]]
            f1 = next((lv for lv in s["sfc_levels"] if lv["level"] == "一等奖"), {})
            f2 = next((lv for lv in s["sfc_levels"] if lv["level"] == "二等奖"), {})
            a1, a2 = (f1.get("amount") or 0), (f2.get("amount") or 0)
            n1 = n2 = 0
            if not miss:
                n1 = math.prod(len(picks[k]) for k in range(14) if res[k] == "*")
                n2 = sum(len(picks[k]) - 1 for k in range(14) if res[k] != "*")
            elif len(miss) == 1:
                n2 = len(picks[miss[0]])
            won = a1 * n1 + a2 * n2
            won_tax = after_tax(a1) * n1 + after_tax(a2) * n2
            p14 = math.exp(lp)
            rec_sfc.append({"notes": notes, "p": p14, "hit": not miss, "won": won, "won_tax": won_tax,
                            "second_only": bool(n2 and not n1)})
            # 任九：14 选 9 场，DP（场序）选 不选 / 单 / 双 / 三
            best = {(0, 1): (0.0, {})}
            for k, op in enumerate(opts):
                nb = dict(best)
                for (cnt, notes), (lp9, picks) in best.items():
                    if cnt == 9:
                        continue
                    for n, p, faces in op:
                        nn = notes * n
                        if nn > K:
                            continue
                        key = (cnt + 1, nn)
                        val = lp9 + math.log(p)
                        if key not in nb or val > nb[key][0]:
                            nb[key] = (val, {**picks, k: faces})
                best = nb
            cands = [(v, key) for key, v in best.items() if key[0] == 9]
            (lp9, picks), key = max(cands, key=lambda x: x[0][0])
            hit9 = all(res[k] == "*" or res[k] in f for k, f in picks.items())
            r = rj_level(s["rj_levels"]) or {}
            mult = math.prod(len(f) for k, f in picks.items() if res[k] == "*")
            won = (r.get("amount") or 0) * mult if hit9 else 0.0
            rec_rj.append({"notes": key[1], "p": math.exp(lp9), "hit": hit9, "won": won, "won_tax": after_tax(r.get("amount") or 0) * mult if hit9 else 0.0})
        for name, rs in (("任九", rec_rj), ("胜负彩", rec_sfc)):
            cost = [2 * r["notes"] for r in rs]
            out[f"{name}|{K}"] = {"issues": len(rs), "avg_notes": round(float(np.mean([r["notes"] for r in rs])), 1),
                                  "model_hit_mean": round(float(np.mean([r["p"] for r in rs])), 4),
                                  "hits": sum(r["hit"] for r in rs),
                                  "return_pretax": boot_ratio([r["won"] for r in rs], cost, rng),
                                  "return_aftertax": boot_ratio([r["won_tax"] for r in rs], cost, rng),
                                  "median_won_when_hit": float(np.median([r["won"] for r in rs if r["hit"]])) if any(r["hit"] for r in rs) else None,
                                  "span": [obs[0].issue, obs[-1].issue]}
    return out


# ── 滚存 ────────────────────────────────────────────────────────────────────────
def part_rollover(J):
    rows = []
    for i in J:
        if i["pool_before"] > 0 and i["sales"]:
            rows.append({"issue": i["issue"], "date": i["draw_date"], "pool_before": i["pool_before"], "sales": i["sales"],
                         "pool_over_sales": round(i["pool_before"] / i["sales"], 3),
                         "overall_return": round((PAYOUT * i["sales"] + i["pool_before"]) / i["sales"], 3),
                         "winners": i["count"], "amount": i["amount"]})
    return {"issues_with_pool_in_and_sales": len(rows),
            "overall_return_gt_1": [r for r in rows if r["overall_return"] > 1],
            "max_overall_return": max((r["overall_return"] for r in rows), default=None),
            "last_pool_in": rows[-3:] if rows else [],
            "since_2023": sum(1 for r in rows if r["date"] >= "2023-01-01")}


# ── Jun 的票 ────────────────────────────────────────────────────────────────────
def faces_to_sets(faces):
    return [tuple(sorted(int(ch) for ch in faces[str(k)])) for k in range(1, 9)]


def jun_tickets(data: Path, by_issue_joined, J_by_issue, crowd_all=None):
    slips = {}
    for line in open(data / "betslips.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r.get("channel") == "jinqiucai":
            slips[r["issue"].replace("jqc-", "")] = r
    out = []
    for iss in list(JUN_SLIPS) + ["26263"]:
        faces = JUN_26263 if iss == "26263" else slips[iss]["faces"]
        sets = faces_to_sets(faces)
        it = J_by_issue.get(iss)
        row = {"issue": iss, "notes": rect_notes(sets), "stake": 2 * rect_notes(sets),
               "faces": {str(k + 1): "/".join(M.CELLS[c] for c in sets[k]) for k in range(8)}}
        if it:
            cells = it["cells"]
            row["draw"] = [M.CELLS[c] if c is not None else "*" for c in cells]
            row["matches"] = [f"{m['home']}-{m['away']}（{m['league']} {m['score']}）" for m in it["matches"]]
            row["correct_cells"] = sum(1 for k in range(8) if cells[k] is not None and cells[k] in sets[k])
            row["missed"] = [{"slot": k + 1, "team": (it["matches"][k // 2]["home"] if k % 2 == 0 else it["matches"][k // 2]["away"]),
                              "picked": row["faces"][str(k + 1)], "actual": M.CELLS[cells[k]]} for k in range(8) if cells[k] not in sets[k]]
            row["first_prize"] = it["amount"]
            row["winners"] = it["count"]
            row["sales"] = it["sales"]
        j = by_issue_joined.get(iss)
        if j:
            tables = j["tables"]
            dist = correct_count_dist(tables, sets)
            row["model"] = {"p_hit8": round(float(dist[8]), 5), "p7": round(float(dist[7]), 4), "p6": round(float(dist[6]), 4),
                            "p_le5": round(float(dist[:6].sum()), 4), "expected_correct": round(float((np.arange(9) * dist).sum()), 2),
                            "src": j["src"]}
            # 同注数下的联合最优复式与概率前 K
            K = row["notes"]
            r2 = best_rectangle(tables, K)
            P = M.combos(tables).ravel()
            top = np.argpartition(-P, K)[:K]
            row["alt"] = {"R2_sets": {str(k + 1): "/".join(M.CELLS[c] for c in r2[k]) for k in range(8)},
                          "R2_notes": rect_notes(r2), "R2_p": round(rect_prob(tables, r2), 5),
                          "T1_p": round(float(P[top].sum()), 5),
                          "R2_hit": in_rect(it["cells"], r2) if it else None,
                          "T1_hit": bool(np.ravel_multi_index(tuple(it["cells"]), (4,) * 8) in set(top.tolist())) if it else None}
            # 每队格的边际与同场联合（看自相矛盾）
            per_match = []
            for k in range(4):
                t = tables[k]
                A, B = sets[2 * k], sets[2 * k + 1]
                pa, pb = float(t.sum(1)[list(A)].sum()), float(t.sum(0)[list(B)].sum())
                pj = float(t[np.ix_(A, B)].sum())
                per_match.append({"match": k + 1, "lam": j["lams"][k], "home_marg": [round(float(x), 3) for x in t.sum(1)],
                                  "away_marg": [round(float(x), 3) for x in t.sum(0)],
                                  "p_home_sel": round(pa, 3), "p_away_sel": round(pb, 3), "p_joint_sel": round(pj, 3),
                                  "p_indep_product": round(pa * pb, 3)})
            row["per_match"] = per_match
            if crowd_all is not None:
                bb, tt = crowd_all
                LS = crowd_logshare_table(tables, bb, tt)
                Pm = M.combos(tables)

                def _ev(ss, Pm=Pm, LS=LS):
                    mask = np.zeros((4,) * 8, bool)
                    mask[np.ix_(*ss)] = True
                    return round(float((Pm[mask] * PAYOUT / np.exp(LS[mask])).sum() / rect_notes(ss)), 3)
                row["ev_model_jun"] = _ev(sets)
                row["ev_model_R2"] = _ev(r2)
                r2e, _ = ev_rectangle(tables, crowd_match_tables(tables, bb, tt), K, 0.5 * rect_prob(tables, r2))
                if r2e is not None:
                    row["alt"]["R2E_sets"] = {str(k + 1): "/".join(M.CELLS[c] for c in r2e[k]) for k in range(8)}
                    row["alt"]["R2E_p"] = round(rect_prob(tables, r2e), 5)
                    row["alt"]["R2E_ev"] = _ev(r2e)
                    row["alt"]["R2E_hit"] = in_rect(it["cells"], r2e) if it else None
            # 每队选格是不是该队边际最可能的格
            rank_hits = []
            for k in range(8):
                t = tables[k // 2]
                marg = t.sum(1) if k % 2 == 0 else t.sum(0)
                order = list(np.argsort(-marg))
                rank_hits.append([order.index(c) + 1 for c in sets[k]])
            row["picked_ranks"] = rank_hits
        out.append(row)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    a = ap.parse_args()
    out_dir = a.data / "analytics" / "jqc-topic-2026-12-15"
    rng = np.random.default_rng(SEED)
    cal = json.loads((out_dir / "calibration.json").read_text("utf-8"))
    assert cal["choice"] == "M2", cal["choice"]
    C = np.array(cal["pre"]["C_train"])
    J = jqc_frame(load_jsonl(out_dir / "jqc_issues.jsonl"))
    S = load_jsonl(out_dir / "sfc_issues.jsonl")
    res = {"at": "2026-12-15", "jqc_issues": len(J), "jqc_span": [J[0]["issue"], J[-1]["issue"]],
           "sfc_issues": len(S), "sfc_span": [S[0]["issue"], S[-1]["issue"]]}
    res["rules_in_data"] = part_rules(J)
    res["prizes"] = part_prizes(J, S)
    res["rollover"] = part_rollover(J)
    joined, how, info = join(J, a.data, C)
    res["join"] = {"n": len(joined), "by_year": dict(sorted(Counter(j["it"]["draw_date"][:4] for j in joined).items())),
                   "match_sources": how, **info,
                   "test_from": TEST_FROM, "n_test": sum(1 for j in joined if j["it"]["draw_date"] >= TEST_FROM)}
    with open(out_dir / "joined.jsonl", "w", encoding="utf-8") as f:
        for j in joined:
            f.write(json.dumps({"issue": j["it"]["issue"], "date": j["it"]["draw_date"], "lams": j["lams"], "src": j["src"],
                                "cells": j["it"]["cells"], "count": j["it"]["count"], "amount": j["it"]["amount"],
                                "sales": j["it"]["sales"]}, ensure_ascii=False) + "\n")
    # 大众：开出组合的 share vs 模型 P
    crowd_rows = {"train": [], "test": []}
    calib = []
    for j in joined:
        it = j["it"]
        cells = realized_index(it["cells"])
        P = math.prod(float(j["tables"][k][cells[2 * k], cells[2 * k + 1]]) for k in range(4))
        rank = int((M.combos(j["tables"]).ravel() > P).sum()) + 1
        calib.append({"P": P, "rank": rank, "date": it["draw_date"]})
        if it["count"] and it["sales"]:
            share = it["count"] / (it["sales"] / 2)
            seg = "test" if it["draw_date"] >= TEST_FROM else "train"
            crowd_rows[seg].append((j["tables"], cells, math.log(share)))
    res["realized_combo"] = {"P_quantiles": q([c["P"] for c in calib]), "rank_quantiles": q([c["rank"] for c in calib]),
                             "empty_issues_joined": sum(1 for j in joined if not j["it"]["count"])}
    b, th, resid = crowd_fit(crowd_rows["train"])
    x = np.r_[b, th[[1, 2, 3, 5, 6, 7]]]
    r_tr = resid(x)
    # 检验段
    def resid_on(rows):
        out = []
        for tables, cells, ls in rows:
            lp = sum(math.log(tables[k][cells[2 * k], cells[2 * k + 1]]) for k in range(4))
            out.append(b * lp + float(type_counts(cells) @ th) - log_z(tables, b, th) - ls)
        return np.array(out)

    r_te = resid_on(crowd_rows["test"])
    ls_te = np.array([r[2] for r in crowd_rows["test"]])
    # 只用 P（b=1、θ=0，即「大众＝模型」）的检验段残差
    base = []
    for tables, cells, ls in crowd_rows["test"]:
        lp = sum(math.log(tables[k][cells[2 * k], cells[2 * k + 1]]) for k in range(4))
        base.append(lp - ls)
    base = np.array(base)
    # share / P 的分布（开出组合上）：回报倍数＝0.64 × P / share
    ratio_rows = []
    for seg in ("train", "test"):
        for tables, cells, ls in crowd_rows[seg]:
            lp = sum(math.log(tables[k][cells[2 * k], cells[2 * k + 1]]) for k in range(4))
            ratio_rows.append({"seg": seg, "mult": PAYOUT * math.exp(lp - ls), "n0": int(type_counts(cells)[[0, 4]].sum()),
                               "lp": lp})
    by_zero = {}
    for z in range(0, 9):
        sub = [r["mult"] for r in ratio_rows if r["n0"] == z]
        if len(sub) >= 15:
            by_zero[z] = {"n": len(sub), "median_mult": round(float(np.median(sub)), 3), "mean_mult": round(float(np.mean(sub)), 3)}
    terc = np.percentile([r["lp"] for r in ratio_rows], [33.3, 66.7])
    by_p = {}
    for name, lo, hi in (("冷（P 低三分之一）", -1e9, terc[0]), ("中", terc[0], terc[1]), ("热（P 高三分之一）", terc[1], 1e9)):
        sub = [r["mult"] for r in ratio_rows if lo <= r["lp"] < hi]
        by_p[name] = {"n": len(sub), "median_mult": round(float(np.median(sub)), 3), "mean_mult": round(float(np.mean(sub)), 3)}
    res["crowd"] = {
        "n_train": len(crowd_rows["train"]), "n_test": len(crowd_rows["test"]),
        "b": round(float(b), 3), "theta": {TYPES[k]: round(float(th[k]), 3) for k in range(8)},
        "theta_note": "θ 以主0、客0 为 0 基准；exp(θ) > 1＝大众在该类格上比「P^b」多压",
        "train_resid_sd": round(float(r_tr.std()), 3), "test_resid_sd": round(float(r_te.std()), 3),
        "test_resid_mean": round(float(r_te.mean()), 3),
        "test_r2": round(1 - float((r_te ** 2).mean() / ((ls_te - ls_te.mean()) ** 2).mean()), 3),
        "test_r2_crowd_eq_model": round(1 - float((base ** 2).mean() / ((ls_te - ls_te.mean()) ** 2).mean()), 3),
        "realized_return_multiple": {"all": q([r["mult"] for r in ratio_rows]),
                                     "test": q([r["mult"] for r in ratio_rows if r["seg"] == "test"]),
                                     "share_ge_1": round(sum(r["mult"] >= 1 for r in ratio_rows) / len(ratio_rows), 3)},
        "by_zero_cells": by_zero, "by_P_tercile": by_p,
        "note": "realized_return_multiple＝0.64×P/share：开出组合上「一注的期望回报倍数」的事后读数（P 为真时其按 P 加权的均值＝该期按市场买的整体回报）",
    }
    # 期望回报能不能过 1：按检验段模型看全部 65,536 组合里 EV>1 的质量
    ev_mass = []
    for j in joined:
        if j["it"]["draw_date"] < TEST_FROM:
            continue
        P = M.combos(j["tables"]).ravel()
        ls = crowd_logshare_table(j["tables"], b, th).ravel()
        ev = PAYOUT * P / np.exp(ls)
        ev_mass.append({"p_mass_ev_gt1": float(P[ev > 1].sum()), "n_ev_gt1": int((ev > 1).sum()),
                        "max_ev": float(ev.max()), "ev_top192_mean": float(np.sort(ev)[-192:].mean())})
    res["crowd"]["ev_model_test"] = {k: q([e[k] for e in ev_mass], (10, 50, 90)) for k in ev_mass[0]}
    b_rev, th_rev, _ = crowd_fit(crowd_rows["test"])
    b_all, th_all, _ = crowd_fit(crowd_rows["train"] + crowd_rows["test"])
    res["crowd"]["fit_all"] = {"b": float(b_all), "theta": [float(x) for x in th_all],
                               "note": "全部对上期拟合；只给 pick.py 前瞻纸面跟踪用"}
    res["crowd"]["reverse_fit_on_test"] = {"b": round(float(b_rev), 3), "theta": {TYPES[k]: round(float(th_rev[k]), 3) for k in range(8)}}
    # 模型 vs 大众：开出组合上的对数分（> 0＝模型给开出组合的概率比大众的钱占比高）
    lr = np.array([sum(math.log(tables[k][cells[2 * k], cells[2 * k + 1]]) for k in range(4)) - ls
                   for seg in ("train", "test") for tables, cells, ls in crowd_rows[seg]])
    res["crowd"]["log_P_minus_log_share"] = {"mean": round(float(lr.mean()), 3), "sd": round(float(lr.std()), 3), "n": len(lr),
                                             "mean_P_over_share": round(float(np.exp(lr).mean()), 3),
                                             "need_for_proportional_breakeven": round(1 / PAYOUT, 4),
                                             "note": "按模型概率把钱摊到全部 65,536 个组合时，税前回报＝0.64×E[P/share]（开出组合上的均值；空奖期不在内）"}
    rp = replay(joined, crowd=(b, th), crowd_rev=(b_rev, th_rev))
    res["replay"] = {str(K): summarize_replay(rp[K], rng) for K in BUDGETS}
    res["sfc_rj_same_budget"] = sfc_rj_compare(a.data, S, rng)
    J_by_issue = {i["issue"]: i for i in J}
    by_issue_joined = {j["it"]["issue"]: j for j in joined}
    # Jun 的票：没对上的期，这里单独再对一次（只要四场都有价）
    res["jun"] = jun_tickets(a.data, by_issue_joined, J_by_issue, crowd_all=(b_all, th_all))
    ranks = Counter()
    for t in res["jun"]:
        for rk in t.get("picked_ranks") or []:
            ranks.update(rk)
            if len(rk) == 1 and rk[0] >= 3:
                ranks["single_cell_rank3plus"] += 1
    zero_picked = sum(1 for t in res["jun"] for v in t["faces"].values() if "0" in v.split("/"))
    res["jun_summary"] = {"tickets": len(res["jun"]), "stake": sum(t["stake"] for t in res["jun"]),
                          "sum_p_hit8": round(sum(t["model"]["p_hit8"] for t in res["jun"] if "model" in t), 4),
                          "sum_p_6_or_7": round(sum(t["model"]["p6"] + t["model"]["p7"] for t in res["jun"] if "model" in t), 3),
                          "realized_correct": [t.get("correct_cells") for t in res["jun"]],
                          "picked_cell_rank_counts": dict(ranks), "team_slots_including_0": zero_picked,
                          "team_slots": 8 * len(res["jun"]),
                          "ratio_p_vs_R2": [round(t["model"]["p_hit8"] / t["alt"]["R2_p"], 3) for t in res["jun"] if "model" in t]}
    res["jun_unjoined"] = [t["issue"] for t in res["jun"] if "model" not in t]
    (out_dir / "analysis.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float), "utf-8")
    print(json.dumps({k: res[k] for k in ("join", "crowd", "replay")}, ensure_ascii=False, indent=1, default=float)[:20000])


if __name__ == "__main__":
    main()
