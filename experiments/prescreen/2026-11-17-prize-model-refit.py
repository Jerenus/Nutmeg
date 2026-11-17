# ruff: noqa —— 一次性预筛脚本，按当时原样归档，不再维护
"""奖金模型重拟合 + 按时间留出校准（2026-11-17，前沿改造「下一步首选」）。

背景（evidence/2026-11-16-frontier-retrofit.md 8.1/8.6）：现行单斜率模型让任九 V1 恒为 0.82–0.86，
拟合段以外实现值只有它的 0.3–0.4；胜负彩 V1 只算一等奖，漏了二等奖（约销量 19%）。
候选（全部只用训练段拟合，训练＝按期号前 60%，验证＝后 40%）：
  任九  PROD 现行 prize-model.json 系数（对照）
        M0 单斜率重拟合  log 奖金 = a + b·S
        M1 两斜率        log 奖金 = a + b_hot·S_hot + b_cold·S_cold（热＝最大面概率前 7 场）
        M2 二次          log 奖金 = a + b1·S + b2·S²（中时 S 分布逐场卷积）
        M3 热九面        log 奖金 = a + b·S + c·Σ_热九 1{开在前两面} + d·Σ_热九 1{开在最大面}
                         （第一轮 M0–M2 全部高估且随票形变宽而加重之后加的，属事后候选，单列）
        CAL 票形校准     PROD × 训练段该票形的 实现÷预测（检验校准系数在时间上是否稳定）
        新模型的再变换用 Duan 平滑（训练段 mean(e^resid)），PROD 保持 e^{sd²/2}。
  胜负彩 F1 只算一等奖（现行口径，重拟合）；F12 一等＋二等（二等奖 log 奖金 = a2 + b2·S）
票：每期按赛前最大面概率排序，belief＝市场（zgzcw 板面），任九取最热九场；双选＝前两面。
指标：验证段 Σ实现派奖 ÷ Σ模型期望派奖（按期自助 5000 次，种子 7；不含拟合不确定性）。
冻结在跑之前的判读规则：
  · 某候选在验证段对任九三种主形（3单6双/2单7双/九双）的 实现÷预测 区间都含 1，而 PROD 不含，
    才算「可替换」；多个可替换时取 |log 比值| 平均最小的。
  · 胜负彩：F12 三种复式（8单6双/6单8双/4单10双）的区间都含 1 才算「补二等奖成立」。
  · 只出证据与提案，不改 V1 的公式、否决线或 prize-model.json（改规则要 Jun 签）。

    uv run python experiments/prescreen/2026-11-17-prize-model-refit.py .nutmeg-data
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from nutmeg.decision.crowd_source import load_board
from nutmeg.gym.prizes import load_prizes

RNG = np.random.default_rng(7)
BOOTS = 5000
TRAIN_SHARE = 0.6
HOT = 7
RJ_SHAPES = {"九单 ¥2": 9, "3单6双 ¥128": 3, "2单7双 ¥256": 2, "九双 ¥1024": 0}     # 值＝单选场数
SFC_SHAPES = {"14单 ¥2": 14, "8单6双 ¥128": 8, "6单8双 ¥512": 6, "4单10双 ¥2048": 4}
GRID = 100.0                                                                   # S 卷积精度 0.01


def observations(zdir):
    out = []
    for issue, row in sorted(load_prizes(zdir).items()):
        results = str(row.get("results") or "").split()
        loaded = load_board(zdir, issue)
        if len(results) != 14 or "*" in results or loaded is None or len(loaded[1]) != 14:
            continue
        board = sorted(loaded[1], key=lambda m: (-max(m.p.values()), m.no))     # 热→冷
        out.append({"issue": issue, "row": row, "board": board, "results": results})
    return out


def s_parts(o):
    terms = [-math.log(m.p[o["results"][m.no - 1]]) for m in o["board"]]
    return sum(terms), sum(terms[:HOT]), sum(terms[HOT:])


def ols(X, y):
    coef = np.linalg.lstsq(X, y, rcond=None)[0]
    resid = y - X @ coef
    return coef, float(np.mean(np.exp(resid))), float(np.std(resid, ddof=X.shape[1]))


def fit_level(train, level):
    rows = [(o, (o["row"].get(level) or {})) for o in train]
    rows = [(o, p) for o, p in rows if p.get("stake_count") and p.get("stake_amount")]
    S = np.array([s_parts(o) for o, _ in rows])
    y = np.log([p["stake_amount"] for _, p in rows])
    one = np.ones(len(y))
    m0 = ols(np.column_stack([one, S[:, 0]]), y)
    m1 = ols(np.column_stack([one, S[:, 1], S[:, 2]]), y)
    m2 = ols(np.column_stack([one, S[:, 0], S[:, 0] ** 2]), y)
    K = np.array([hot9(o) for o, _ in rows])
    m3 = ols(np.column_stack([one, S[:, 0], K[:, 0], K[:, 1]]), y)
    return {"n": len(y), "M0": m0, "M1": m1, "M2": m2, "M3": m3}


def ranked_faces(m):
    return sorted(m.p, key=m.p.get, reverse=True)


def hot9(o):
    top2 = top1 = 0
    for m in o["board"][:9]:
        order, r = ranked_faces(m), o["results"][m.no - 1]
        top2 += r in order[:2]
        top1 += r == order[0]
    return top2, top1


def m3_expected(o, chosen, coef, smear):
    a, b, c, d = coef
    chosen = dict((m.no, faces) for m, faces in chosen)
    log_e = a + math.log(smear)
    for rank, m in enumerate(o["board"]):
        order = ranked_faces(m)
        bonus = (lambda f: c * (f in order[:2]) + d * (f == order[0])) if rank < 9 else (lambda f: 0.0)
        log_e += math.log(sum(m.p[f] ** (1 - b) * math.exp(bonus(f)) for f in chosen.get(m.no, list(m.p))))
    return math.exp(log_e)


def picks(o, singles, n):
    """最热 n 场：前 singles 场单选最大面，其余双选前两面。"""
    out = []
    for rank, m in enumerate(o["board"][:n]):
        order = sorted(m.p, key=m.p.get, reverse=True)
        out.append((m, order[:1] if rank < singles else order[:2]))
    return out


def analytic(o, chosen, a, b_of, smear):
    """E[奖金·1{中}] = smear·e^a·Π_选 Σ_{A} p^{1−b}·Π_未选 Σ_全 p^{1−b}。"""
    chosen = dict((m.no, faces) for m, faces in chosen)
    log_e = a + math.log(smear)
    for rank, m in enumerate(o["board"]):
        b = b_of(rank)
        faces = chosen.get(m.no, list(m.p))
        log_e += math.log(sum(m.p[f] ** (1 - b) for f in faces))
    return math.exp(log_e)


def convolved(o, chosen, coef, smear):
    chosen = dict((m.no, faces) for m, faces in chosen)
    dist = {0: 1.0}
    for m in o["board"]:
        nxt = {}
        for f in chosen.get(m.no, list(m.p)):
            step, pr = round(-math.log(m.p[f]) * GRID), m.p[f]
            for k, v in dist.items():
                nxt[k + step] = nxt.get(k + step, 0.0) + v * pr
        dist = nxt
    a, b1, b2 = coef
    return smear * sum(v * math.exp(a + b1 * (k / GRID) + b2 * (k / GRID) ** 2) for k, v in dist.items())


def rj_predictors(fit, prod):
    m0, m1, m2 = fit["M0"], fit["M1"], fit["M2"]
    return {
        "PROD": lambda o, c: analytic(o, c, prod["a"], lambda r: prod["b"], math.exp(prod["resid_sd"] ** 2 / 2)),
        "M0": lambda o, c: analytic(o, c, m0[0][0], lambda r: m0[0][1], m0[1]),
        "M1": lambda o, c: analytic(o, c, m1[0][0], lambda r: m1[0][1] if r < HOT else m1[0][2], m1[1]),
        "M2": lambda o, c: convolved(o, c, m2[0], m2[1]),
        "M3": lambda o, c: m3_expected(o, c, fit["M3"][0], fit["M3"][1]),
    }


def summarize(pred, real):
    pred, real = np.array(pred), np.array(real)
    idx = RNG.integers(0, len(pred), (BOOTS, len(pred)))
    ratio = real[idx].sum(axis=1) / pred[idx].sum(axis=1)
    return {"pred_return_mean": round(float(pred.mean()), 3), "real_return_mean": round(float(real.mean()), 3),
            "real_over_pred": round(float(real.sum() / pred.sum()), 3),
            "ci": [round(float(x), 3) for x in np.percentile(ratio, [2.5, 97.5])],
            "hits": int((real > 0).sum())}


def renjiu(train, test, prod):
    fit = fit_level(train, "renjiu")
    preds = rj_predictors(fit, prod)
    out = {"fit": {k: {"coef": [round(float(x), 4) for x in fit[k][0]], "smear": round(fit[k][1], 3),
                       "resid_sd": round(fit[k][2], 3)} for k in ("M0", "M1", "M2", "M3")}, "n_train": fit["n"],
           "shapes": {}}
    for name, singles in RJ_SHAPES.items():
        rows = {}
        for model, f in preds.items():
            pred, real = [], []
            for o in test:
                chosen = picks(o, singles, 9)
                stake = 2 * math.prod(len(fc) for _, fc in chosen)
                hit = all(o["results"][m.no - 1] in fc for m, fc in chosen)
                pred.append(f(o, chosen) / stake)
                real.append(o["row"]["renjiu"]["stake_amount"] / stake if hit else 0.0)
            rows[model] = summarize(pred, real)
        f = preds["PROD"]
        tp = tr = 0.0
        for o in train:
            chosen = picks(o, singles, 9)
            stake = 2 * math.prod(len(fc) for _, fc in chosen)
            tp += f(o, chosen) / stake
            if all(o["results"][m.no - 1] in fc for m, fc in chosen):
                tr += o["row"]["renjiu"]["stake_amount"] / stake
        factor = tr / tp
        pred, real = [], []
        for o in test:
            chosen = picks(o, singles, 9)
            stake = 2 * math.prod(len(fc) for _, fc in chosen)
            hit = all(o["results"][m.no - 1] in fc for m, fc in chosen)
            pred.append(f(o, chosen) / stake * factor)
            real.append(o["row"]["renjiu"]["stake_amount"] / stake if hit else 0.0)
        rows["CAL"] = summarize(pred, real) | {"train_factor": round(factor, 3)}
        out["shapes"][name] = rows
    return out


def sfc_payout(o, chosen, amount1, amount2):
    miss = [(m, fc) for m, fc in chosen if o["results"][m.no - 1] not in fc]
    if not miss:
        return amount1 + amount2 * sum(len(fc) - 1 for _, fc in chosen)
    if len(miss) == 1:
        return amount2 * len(miss[0][1])
    return 0.0


def sfc_expected(o, chosen, c1, c2, second):
    a1, b1, sm1 = c1
    first = analytic(o, chosen, a1, lambda r: b1, sm1)
    if not second:
        return first
    a2, b2, sm2 = c2
    base = analytic(o, chosen, a2, lambda r: b2, sm2)          # 全中时的二等奖金期望（每注）
    total = first + base * sum(len(fc) - 1 for _, fc in chosen)
    for m, fc in chosen:                                        # 恰好错在 j：|A_j| 注中二等
        hit_j = sum(m.p[f] ** (1 - b2) for f in fc)
        miss_j = sum(m.p[f] ** (1 - b2) for f in m.p if f not in fc)
        total += base / hit_j * miss_j * len(fc)
    return total


def shengfucai(train, test):
    f1, f2 = fit_level(train, "sfc_first"), fit_level(train, "sfc_second")
    c1 = (f1["M0"][0][0], f1["M0"][0][1], f1["M0"][1])
    c2 = (f2["M0"][0][0], f2["M0"][0][1], f2["M0"][1])
    out = {"fit": {"first": [round(float(x), 4) for x in c1], "second": [round(float(x), 4) for x in c2],
                   "n_first": f1["n"], "n_second": f2["n"]}, "shapes": {}}
    for name, singles in SFC_SHAPES.items():
        rows = {}
        for label, second in (("F1 一等奖", False), ("F12 一等＋二等", True)):
            pred, real = [], []
            for o in test:
                chosen = picks(o, singles, 14)
                stake = 2 * math.prod(len(fc) for _, fc in chosen)
                a1 = (o["row"].get("sfc_first") or {}).get("stake_amount") or 0.0
                a2 = (o["row"].get("sfc_second") or {}).get("stake_amount") or 0.0
                pred.append(sfc_expected(o, chosen, c1, c2, second) / stake)
                real.append(sfc_payout(o, chosen, a1, a2 if second else 0.0) / stake)
            rows[label] = summarize(pred, real)
        out["shapes"][name] = rows
    return out


def main():
    data_dir = Path(sys.argv[1])
    obs = observations(data_dir / "zucai")
    cut = int(len(obs) * TRAIN_SHARE)
    train, test = obs[:cut], obs[cut:]
    prod = json.loads((data_dir / "zucai" / "prize-model.json").read_text())["channels"]["renjiu"]
    out = {"n": len(obs), "train": [train[0]["issue"], train[-1]["issue"]],
           "test": [test[0]["issue"], test[-1]["issue"]], "renjiu": renjiu(train, test, prod),
           "shengfucai": shengfucai(train, test)}
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("n", "train", "test")}, ensure_ascii=False))
    print("renjiu fit", out["renjiu"]["fit"])
    for name, rows in out["renjiu"]["shapes"].items():
        for model, v in rows.items():
            print(f"RJ {name:10s} {model:4s} {v.get('train_factor','')} pred {v['pred_return_mean']:.3f} real {v['real_return_mean']:.3f} "
                  f"ratio {v['real_over_pred']:.3f} {v['ci']} hits {v['hits']}")
    print("sfc fit", out["shengfucai"]["fit"])
    for name, rows in out["shengfucai"]["shapes"].items():
        for model, v in rows.items():
            print(f"SFC {name:12s} {model:10s} pred {v['pred_return_mean']:.3f} real {v['real_return_mean']:.3f} "
                  f"ratio {v['real_over_pred']:.3f} {v['ci']} hits {v['hits']}")


if __name__ == "__main__":
    main()
