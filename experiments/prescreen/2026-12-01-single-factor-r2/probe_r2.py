# ruff: noqa: E501
"""单胆因子第二轮回溯预筛（2026-12-01）。按同目录 PREREG.md 执行，只读样本快照，不改任何规则。

用法：python probe_r2.py <decision-samples 快照.jsonl> [结果.json]
"""
import json
import math
import sys

import numpy as np

SPLIT = "2026-10-31"
SEED = 20261201
B = 1000
MIN_BIN, MIN_CONT = 30, 200
LAMBDAS = (0.3, 1, 3, 10, 30, 100)

# ---------- 第一轮的 34 个二元因子（与 experiments/single_factor_probe.py 的 x_fields 逐字一致） ----------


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
    }


# ---------- 第二轮新加的 B / C / D ----------


def _frac(v):
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and "/" in v:
        a, b = v.split("/", 1)
        try:
            return float(a) / float(b) if float(b) else None
        except ValueError:
            return None
    return None


def _len(v):
    return len(v) if isinstance(v, list) else None


def cont_fields(r, x):
    R, d = r["research"], r["derived"]
    fav = d["fav"]
    conf = R.get("confidence")
    sf = R.get("stance_face")
    sign = 0 if sf is None else (1 if sf == fav else -1)
    dp = R.get("death_proofs") or {}
    opening = ((r.get("price_closing") or {}).get("opening") or {}).get(fav)
    W = sum(x[k] for k in ("R12_hole_fav", "R17_spine_broken", "R18_fav_absence", "R16_crash_cand", "R11_turmoil", "M1_drift_out"))
    S = sum(x[k] for k in ("L3_opp_no_score", "L4_opp_no_points", "R19_dog_absence", "M2_steam_in"))
    return {
        "B1_conf_signed": (conf * sign) if conf is not None else None,
        "B2_death_fav": _frac(dp.get(fav)) if isinstance(dp, dict) else None,
        "B3_death_draw": _frac(dp.get("1")) if isinstance(dp, dict) else None,
        "B4_routes_n": _len(R.get("underdog_routes")),
        "B5_dirflags_n": _len(R.get("directional_flags")),
        "B6_nondir_n": _len(R.get("nondirectional_flags")),
        "B7_abstain_n": R.get("rubric_abstain_n"),
        "B8_premise_n": R.get("premise_corrections_n"),
        "B9_k5": x["_k5"],
        "C1_dispersion": (r.get("intl_drift") or {}).get("dispersion_pp"),
        "C2_drift_fav": d.get("drift_fav_pp"),
        "C3_open_to_now": (d["p_fav"] - opening) * 100 if opening is not None else None,
        "C4_p_draw": (r["belief"]["market"] or {}).get("1"),
        "C5_sys_delta": d.get("sys_delta_fav_pp"),
        "D1_W": W,
        "D2_S": S,
        "D3_S_minus_W": S - W,
    }


# ---------- 统计工具 ----------


def logit(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sig(z):
    return 1 / (1 + np.exp(-z))


def fit(X, y, pen=None, iters=30):
    w = np.zeros(X.shape[1])
    pen = np.full(X.shape[1], 1e-3) if pen is None else pen
    for _ in range(iters):
        mu = sig(X @ w)
        g = X.T @ (mu - y) + pen * w
        H = (X * (mu * (1 - mu))[:, None]).T @ X + np.diag(pen + 1e-9)
        step = np.linalg.solve(H, g)
        w -= step
        if np.max(np.abs(step)) < 1e-8:
            break
    return w


def logloss(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(np.mean(-(y * np.log(p) + (1 - y) * np.log(1 - p))))


def bh(ps, q=0.10):
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    passed = [False] * m
    kmax = 0
    for rank, i in enumerate(order, 1):
        if ps[i] <= q * rank / m:
            kmax = rank
    for rank, i in enumerate(order, 1):
        if rank <= kmax:
            passed[i] = True
    return passed


def main():
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else None
    rows = [json.loads(line) for line in open(src)]
    rows = [r for r in rows if (r.get("research") or {}).get("prospective")
            and (r.get("result") or {}).get("face") in ("3", "1", "0")
            and (r.get("belief") or {}).get("market")]
    rows.sort(key=lambda r: r["date"])
    for r in rows:
        r["x"] = x_fields(r)
        r["c"] = cont_fields(r, r["x"])
    y_all = np.array([r["result"]["face"] == r["derived"]["fav"] for r in rows], float)
    lp_all = np.array([logit(r["derived"]["p_fav"]) for r in rows])
    p_all = np.array([r["derived"]["p_fav"] for r in rows])
    dates = np.array([r["date"] for r in rows])
    dev_mask = dates <= SPLIT
    hi_mask = p_all >= 0.57
    uniq_days = sorted(set(dates))
    day_idx = {d: np.where(dates == d)[0] for d in uniq_days}
    rng = np.random.default_rng(SEED)
    boot_days = [rng.choice(len(uniq_days), len(uniq_days), replace=True) for _ in range(B)]
    print(f"行 {len(rows)}（开发 {int(dev_mask.sum())} / 确认 {int((~dev_mask).sum())}；≥57% {int(hi_mask.sum())}），"
          f"热门开 {y_all.mean():.1%}，市场 P {p_all.mean():.1%}")

    bin_names = [k for k in rows[0]["x"] if not k.startswith("_")]
    cont_names = list(rows[0]["c"].keys())

    def column(name):
        if name in bin_names:
            return np.array([float(r["x"][name]) for r in rows]), np.ones(len(rows), bool), True
        vals = [r["c"][name] for r in rows]
        ok = np.array([v is not None for v in vals])
        v = np.array([float(v) if v is not None else np.nan for v in vals])
        mu, sd = np.nanmean(v[ok]), np.nanstd(v[ok])
        z = np.where(ok, (v - mu) / (sd if sd > 0 else 1), 0.0)
        return z, ok, False

    def coef(mask, x):
        X = np.column_stack([np.ones(mask.sum()), lp_all[mask], x[mask]])
        return fit(X, y_all[mask])

    results = []
    for name in bin_names + cont_names:
        x, ok, is_bin = column(name)
        if is_bin:
            n1, n0 = int(x.sum()), int(len(x) - x.sum())
            enough = n1 >= MIN_BIN and n0 >= MIN_BIN
            nrep = n1
        else:
            enough = int(ok.sum()) >= MIN_CONT
            nrep = int(ok.sum())
        rec = {"name": name, "binary": is_bin, "n": nrep, "in_family": enough}
        if not enough:
            results.append(rec)
            continue
        w = coef(ok, x)
        c = float(w[2])
        a, b = w[0], w[1]
        base = sig(a + b * lp_all[ok])
        if is_bin:
            me = float(np.mean(sig(a + b * lp_all[ok] + c) - base)) * 100
        else:
            me = float(np.mean(base * (1 - base))) * c * 100
        boots = []
        for sel in boot_days:
            idx = np.concatenate([day_idx[uniq_days[j]] for j in sel])
            idx = idx[ok[idx]]
            if is_bin and (x[idx].sum() < 3 or (1 - x[idx]).sum() < 3):
                continue
            X = np.column_stack([np.ones(len(idx)), lp_all[idx], x[idx]])
            boots.append(fit(X, y_all[idx])[2])
        boots = np.array(boots)
        pval = max(2 * min((boots <= 0).mean(), (boots >= 0).mean()), 1 / B)
        cd = float(coef(ok & dev_mask, x)[2])
        cc = float(coef(ok & ~dev_mask, x)[2])
        hi = ok & hi_mask
        c_hi = float(coef(hi, x)[2]) if (not is_bin or (x[hi].sum() >= 8 and (1 - x[hi]).sum() >= 8)) else None
        rec.update({"c": c, "se": float(boots.std(ddof=1)), "ci": [float(np.quantile(boots, .025)), float(np.quantile(boots, .975))],
                    "p": float(pval), "me_pp": me, "c_dev": cd, "c_conf": cc, "same_sign": cd * cc > 0, "c_hi57": c_hi})
        results.append(rec)

    fam = [r for r in results if r["in_family"]]
    for r, ok in zip(fam, bh([r["p"] for r in fam]), strict=True):
        r["bh"] = ok
        r["pass"] = ok and r["same_sign"]
    print(f"\n族内 {len(fam)} 条（n 不够剔掉 {len(results) - len(fam)} 条：{[r['name'] for r in results if not r['in_family']]}）")
    print("\n| 因子 | n | c（logit） | 95% CI | 边际效应 pp | p | BH | 开发 c | 确认 c | 同号 | ≥57% 池 c | 过 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(fam, key=lambda r: r["p"]):
        chi = "—" if r["c_hi57"] is None else f"{r['c_hi57']:+.2f}"
        print(f"| {r['name']} | {r['n']} | {r['c']:+.2f} | [{r['ci'][0]:+.2f},{r['ci'][1]:+.2f}] | {r['me_pp']:+.1f} | {r['p']:.3f} | "
              f"{'✓' if r['bh'] else ''} | {r['c_dev']:+.2f} | {r['c_conf']:+.2f} | {'同' if r['same_sign'] else '反'} | {chi} | {'✓' if r['pass'] else ''} |")
    passed = [r["name"] for r in fam if r["pass"]]
    raw05 = sum(r["p"] < 0.05 for r in fam)
    print(f"\n过（BH q=0.10 且两段同号）：{passed or '无'}；未校正 p<0.05 的 {raw05} 条（全是噪声时期望约 {0.05 * len(fam):.1f} 条）")

    # ---------- 族内收缩（A 组） ----------
    A = [r for r in fam if r["binary"]]
    cs, ses = np.array([r["c"] for r in A]), np.array([r["se"] for r in A])
    wts = 1 / ses ** 2
    mu = float((wts * cs).sum() / wts.sum())
    Q = float((wts * (cs - mu) ** 2).sum())
    tau2 = max(0.0, (Q - (len(A) - 1)) / (wts.sum() - (wts ** 2).sum() / wts.sum()))
    print(f"\n族内收缩（A 组 {len(A)} 条）：Q={Q:.1f}（自由度 {len(A) - 1}），τ={math.sqrt(tau2):.3f}（logit），整体均值 {mu:+.3f}")
    shrink = {}
    for r in A:
        k = tau2 / (tau2 + r["se"] ** 2) if tau2 > 0 else 0.0
        post = k * r["c"] + (1 - k) * mu
        shrink[r["name"]] = post
    for name in ("R12_hole_fav", "L3_opp_no_score", "R13_hole_fav_unpriced", "R17_spine_broken"):
        r = next((r for r in results if r["name"] == name), None)
        if r and r.get("c") is not None:
            print(f"  {name}: 原估计 {r['c']:+.2f}（{r['me_pp']:+.1f}pp）→ 收缩后 {shrink[name]:+.2f}")
        else:
            print(f"  {name}: n 不够，不在族内（n={r['n'] if r else '?'}）")

    # ---------- 正则化多因子 ----------
    feats = []
    for name in [r["name"] for r in fam]:
        x, ok, is_bin = column(name)
        feats.append(x)
        if not is_bin and not ok.all():
            feats.append((~ok).astype(float))
    F = np.column_stack(feats)

    def design(mask):
        return np.column_stack([np.ones(mask.sum()), lp_all[mask], F[mask]])

    def pen_vec(lam, k):
        p = np.full(k, float(lam))
        p[:2] = 1e-6
        return p

    dev_idx = np.where(dev_mask)[0]
    dev_days = sorted(set(dates[dev_idx]))
    cuts = [dev_days[int(len(dev_days) * q)] for q in (0.25, 0.5, 0.75)]
    cv = {}
    for lam in LAMBDAS:
        lls = []
        for i, cut in enumerate(cuts):
            nxt = cuts[i + 1] if i + 1 < len(cuts) else SPLIT
            tr = dev_mask & (dates < cut)
            va = dev_mask & (dates >= cut) & (dates <= nxt) if nxt == SPLIT else dev_mask & (dates >= cut) & (dates < nxt)
            Xt = design(tr)
            w = fit(Xt, y_all[tr], pen=pen_vec(lam, Xt.shape[1]))
            lls.append(logloss(sig(design(va) @ w), y_all[va]))
        cv[lam] = float(np.mean(lls))
    lam = min(cv, key=cv.get)
    Xd = design(dev_mask)
    w = fit(Xd, y_all[dev_mask], pen=pen_vec(lam, Xd.shape[1]))
    conf_mask = ~dev_mask
    p_model = sig(design(conf_mask) @ w)
    wb = fit(np.column_stack([np.ones(dev_mask.sum()), lp_all[dev_mask]]), y_all[dev_mask])
    p_base = sig(wb[0] + wb[1] * lp_all[conf_mask])
    p_raw = p_all[conf_mask]
    yc = y_all[conf_mask]
    d_conf = dates[conf_mask]
    diff = logloss(p_model, yc) - logloss(p_base, yc)
    cdays = sorted(set(d_conf))
    cidx = {d: np.where(d_conf == d)[0] for d in cdays}
    rng2 = np.random.default_rng(SEED + 1)
    bd = []
    for _ in range(B):
        sel = rng2.choice(len(cdays), len(cdays), replace=True)
        idx = np.concatenate([cidx[cdays[j]] for j in sel])
        bd.append(logloss(p_model[idx], yc[idx]) - logloss(p_base[idx], yc[idx]))
    lo, hi = np.quantile(bd, [.025, .975])
    print(f"\n正则化多因子：{F.shape[1]} 列，前推 CV 选 λ={lam}（各 λ 验证对数损失 {', '.join(f'{k}:{v:.4f}' for k, v in cv.items())}）")
    print(f"确认段 {int(conf_mask.sum())} 行对数损失：市场原价 {logloss(p_raw, yc):.4f}，再校准 {logloss(p_base, yc):.4f}，"
          f"多因子 {logloss(p_model, yc):.4f}；差 {diff:+.4f} CI[{lo:+.4f},{hi:+.4f}]（负＝多因子更准）→ {'过' if hi < 0 else '不过'}")

    if out:
        json.dump({"prereg_sha256": "f2a1c63d92466c8a8514179269617b9726027b2fef123588d1ac3ab1aa07ecd6",
                   "rows": len(rows), "results": results, "tau": math.sqrt(tau2), "shrink": shrink,
                   "multi": {"lambda": lam, "cv": cv, "diff": diff, "ci": [float(lo), float(hi)]}},
                  open(out, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
