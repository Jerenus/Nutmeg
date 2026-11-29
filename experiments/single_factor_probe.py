# ruff: noqa: E501
"""单胆因子回溯预筛（2026-11-29，Jun 要求）。只读样本表，不改任何默认动作。

口径沿用 RULEBOOK「〇」回溯预筛：决策样本表 `research.prospective=True` 且有赛果的行；
指标面＝热门；残差＝热门实开 − 市场热门 P（按日整簇 bootstrap），地板＝同池随机抽同 n 行 200 次。
池子：可单选档（市场热门 ≥57%，A/B/b）；副池 C 档（45–56%）。

候选在跑之前写定（下面 CANDIDATES，共 30 条），不在看完结果后增删。
两段：开发段 09-16..10-31、确认段 11-01..11-28；只有两段同向且全段过地板才算「值得登记」。
另做一条多因子检查：logit(热门开) ~ logit(市场 P) + 因子，开发段拟合、确认段对数损失比市场。
"""
import json
import math
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path("experiments").resolve()))
from structure_align import prescreen_indicator  # noqa: E402

SPLIT = "2026-10-31"
rows = [json.loads(line) for line in open("experiments/decision-samples-v1.jsonl")]
rows = [r for r in rows if (r.get("research") or {}).get("prospective")
        and (r.get("result") or {}).get("face") in ("3", "1", "0")
        and (r.get("belief") or {}).get("market")]


def side_of(fav):
    return {"3": "home", "0": "away"}.get(fav)


def x_fields(r):
    R, d = r["research"], r["derived"]
    fav = d["fav"]
    lq = R.get("license_questions") or {}
    k5 = (bool(lq.get("q1_spine")) + bool(lq.get("q2_route")) + (lq.get("q3a_opponent_scores") is False)
          + (lq.get("q3b_opponent_takes_points") is False) + bool(lq.get("q4_no_context_flag")))
    rub = R.get("rubric") or {}

    def ans(item):
        return (rub.get(item) or {}).get("answer")

    favside = side_of(fav)
    absent_fav = ans(f"F_absence_{favside}") if favside else None
    absent_dog = ans(f"F_absence_{ {'home': 'away', 'away': 'home'}.get(favside)}") if favside else None
    dp = R.get("death_proofs") or {}
    draw_dead = sum(1 for v in ((dp.get("1") or {}) .values() if isinstance(dp.get("1"), dict) else []) if v)
    pm = ((r.get("polymarket") or {}).get("vs_market_pp") or {})
    pm_fav = pm.get(favside) if isinstance(pm, dict) and favside else None
    load = r.get("load") or {}
    rest_fav = None
    if load and favside:
        rd = load.get("rest_diff")
        rest_fav = rd if (rd is None or favside == "home") else -rd
    verdict = str(R.get("verdict") or "")
    return {
        "L1_spine": bool(lq.get("q1_spine")),
        "L2_route": bool(lq.get("q2_route")),
        "L3_opp_no_score": lq.get("q3a_opponent_scores") is False,
        "L4_opp_no_points": lq.get("q3b_opponent_takes_points") is False,
        "L5_no_context": bool(lq.get("q4_no_context_flag")),
        "L6_k_ge4": k5 >= 4,
        "L7_k_eq0": k5 == 0,
        "L8_k_le1": k5 <= 1,
        "R1_anchor_fail": R.get("anchor_integrity") == "fail",
        "R2_conf_ge4": (R.get("confidence") or 0) >= 4,
        "R3_conf_le2": (R.get("confidence") or 9) <= 2,
        "R4_analyst_single": R.get("stance_structure") == "single" and R.get("stance_face") == fav,
        "R5_analyst_not_fav": R.get("stance_face") not in (fav, None),
        "R6_overpriced": R.get("market_read") == "overpriced",
        "R7_upset_real": R.get("upset_label") in ("real", "strong"),
        "R8_routes_ge4": len(R.get("underdog_routes") or []) >= 4,
        "R9_crash": bool(R.get("crash_markers")),
        "R10_dirflag": bool(R.get("directional_flags")),
        "R11_turmoil": any("turmoil" in str(f) or "instability" in str(f) for f in (R.get("nondirectional_flags") or [])),
        "R12_hole_fav": d.get("hole_rel") == "fav",
        "R13_hole_fav_unpriced": d.get("hole_rel") == "fav" and d.get("hole_priced") is False,
        "R14_clear_verdict": verdict.endswith("_clear") and verdict.startswith(favside or "?"),
        "R15_draw_mode": ans("S_draw_mode") == "yes",
        "R16_crash_cand": ans("S_crash_candidate") == "yes",
        "R17_spine_broken": ans("S_spine_intact") == "no",
        "R18_fav_absence": absent_fav == "yes",
        "R19_dog_absence": absent_dog == "yes",
        "R20_rotation": ans("F_rotation") == "yes",
        "M1_drift_out": (d.get("drift_fav_pp") is not None and d["drift_fav_pp"] <= -2),
        "M2_steam_in": (d.get("drift_fav_pp") is not None and d["drift_fav_pp"] >= 2),
        "M3_fav_away": fav == "0",
        "M4_pm_fav_up": pm_fav is not None and pm_fav >= 2,
        "M5_pm_fav_down": pm_fav is not None and pm_fav <= -2,
        "M6_less_rest": rest_fav is not None and rest_fav <= -2,
        "_k5": k5,
        "_draw_dead": draw_dead,
    }


for r in rows:
    r["x"] = x_fields(r)

CANDIDATES = [k for k in rows[0]["x"] if not k.startswith("_")]


def pool(lo, hi, part="all"):
    out = [r for r in rows if lo <= r["derived"]["p_fav"] < hi]
    if part == "dev":
        out = [r for r in out if r["date"] <= SPLIT]
    elif part == "conf":
        out = [r for r in out if r["date"] > SPLIT]
    return out


def run(lo, hi, title):
    print(f"\n## {title}")
    base = pool(lo, hi)
    hit = statistics.fmean(r["result"]["face"] == r["derived"]["fav"] for r in base)
    p = statistics.fmean(r["derived"]["p_fav"] for r in base)
    print(f"池 {len(base)} 行（开发 {len(pool(lo, hi, 'dev'))} / 确认 {len(pool(lo, hi, 'conf'))}），"
          f"热门开 {hit:.1%}，市场 P {p:.1%}，池残差 {100 * (hit - p):+.1f}pp")
    print("| 因子 | n | 全段残差 CI | 地板 | 过 | 开发段 | 确认段 | 两段同向 |")
    print("|---|---|---|---|---|---|---|---|")
    flagged = []
    for c in CANDIDATES:
        spec = {"id": c, "select": {"field": f"x.{c}", "equals": True}, "face": "fav"}
        a = prescreen_indicator(base, spec)
        if a["n"] < 8:
            print(f"| {c} | {a['n']} | — | — | — | — | — | — |")
            continue
        dv = prescreen_indicator(pool(lo, hi, "dev"), spec)
        cf = prescreen_indicator(pool(lo, hi, "conf"), spec)
        # 相对池子：残差减去「随机同 n」的中位（≈池残差）
        rel = a["residual_pp"] - 100 * (hit - p)
        same = (dv["n"] >= 4 and cf["n"] >= 4
                and (dv["residual_pp"] - (dv["floor_pp"] + dv["floor_low_pp"]) / 2)
                * (cf["residual_pp"] - (cf["floor_pp"] + cf["floor_low_pp"]) / 2) > 0)
        ok = "✓" if a["passes_floor"] else ""
        print(f"| {c} | {a['n']} | {a['residual_pp']:+.1f} [{a['ci'][0]:+.1f},{a['ci'][1]:+.1f}]（比池 {rel:+.1f}） "
              f"| [{a['floor_low_pp']:+.1f},{a['floor_pp']:+.1f}] | {ok} | {dv['residual_pp']:+.1f}（{dv['n']}） "
              f"| {cf['residual_pp']:+.1f}（{cf['n']}） | {'同' if same else '反'} |")
        if a["passes_floor"] and same:
            flagged.append(c)
    print(f"\n全段过地板且两段同向：{flagged or '无'}（{len(CANDIDATES)} 条候选，按 5% 地板随机会过约 {0.05 * len(CANDIDATES):.1f} 条）")
    # 现役 k/5 分格
    print("\nk/5 分格（现役许可条数）：")
    for k in range(6):
        sub = [r for r in base if r["x"]["_k5"] == k]
        if sub:
            h = statistics.fmean(r["result"]["face"] == r["derived"]["fav"] for r in sub)
            q = statistics.fmean(r["derived"]["p_fav"] for r in sub)
            print(f"  k={k}: n={len(sub)} 开 {h:.0%} 市场 {q:.0%} 差 {100 * (h - q):+.0f}pp")


def logit(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def fit(X, y, iters=50, l2=1.0):
    """带轻 L2 的逻辑回归（牛顿法）；截距、市场 logit 系数不罚。"""
    import numpy as np
    X = np.asarray(X, float)
    y = np.asarray(y, float)
    w = np.zeros(X.shape[1])
    pen = np.full(X.shape[1], l2)
    pen[:2] = 0
    for _ in range(iters):
        z = X @ w
        mu = 1 / (1 + np.exp(-z))
        g = X.T @ (mu - y) + pen * w
        H = (X * (mu * (1 - mu))[:, None]).T @ X + np.diag(pen + 1e-9)
        w -= np.linalg.solve(H, g)
    return w


def multi(lo, hi, title):
    import numpy as np
    feats = CANDIDATES
    dev, conf = pool(lo, hi, "dev"), pool(lo, hi, "conf")

    def mat(rs, use):
        return [[1.0, logit(r["derived"]["p_fav"])] + [float(r["x"][f]) for f in use] for r in rs]

    def ll(rs, w, use):
        X = np.asarray(mat(rs, use))
        y = np.asarray([r["result"]["face"] == r["derived"]["fav"] for r in rs], float)
        mu = np.clip(1 / (1 + np.exp(-(X @ w))), 1e-6, 1 - 1e-6)
        return -(y * np.log(mu) + (1 - y) * np.log(1 - mu))

    y = [r["result"]["face"] == r["derived"]["fav"] for r in dev]
    w0 = fit(mat(dev, []), y)
    w1 = fit(mat(dev, feats), y, l2=4.0)
    l0, l1 = ll(conf, w0, []), ll(conf, w1, feats)
    raw = np.asarray([-(math.log(r["derived"]["p_fav"]) if r["result"]["face"] == r["derived"]["fav"]
                        else math.log(1 - r["derived"]["p_fav"])) for r in conf])
    diff = l1 - l0
    days = sorted({r["date"] for r in conf})
    by = {d: [i for i, r in enumerate(conf) if r["date"] == d] for d in days}
    rng = random.Random(7)
    boots = []
    for _ in range(2000):
        idx = [i for d in rng.choices(days, k=len(days)) for i in by[d]]
        boots.append(float(np.mean(diff[idx])))
    boots.sort()
    print(f"\n### 多因子（{title}）：开发 {len(dev)} 行拟合，确认 {len(conf)} 行打分")
    print(f"确认段对数损失：市场原价 {raw.mean():.4f}，市场再校准 {l0.mean():.4f}，市场+全部因子 {l1.mean():.4f}；"
          f"差（因子−再校准）{diff.mean():+.4f} CI[{boots[50]:+.4f},{boots[1949]:+.4f}]（负＝因子更准）")
    top = sorted(zip(feats, w1[2:], strict=True), key=lambda t: -abs(t[1]))[:8]
    print("开发段系数最大的 8 个：" + "，".join(f"{f} {c:+.2f}" for f, c in top))


if __name__ == "__main__":
    run(0.57, 1.01, "可单选档：市场热门 ≥57%（A/B/b）")
    multi(0.57, 1.01, "≥57%")
    run(0.45, 0.57, "副池：C 档 45–56%")
    multi(0.45, 0.57, "C 档")
