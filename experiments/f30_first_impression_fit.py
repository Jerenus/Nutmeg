#!/usr/bin/env python
"""F30 盲看第一印象：训练段重跑与冻结再校准（2026-12-22，证据 §28）。

用生产工具（`nutmeg.decision.first_impression`：中英两套删价词、冻结的提示词与模型全名）在 §27 同一批
训练段场上重跑一遍 Haiku——样本表 `.nutmeg-data/models/s1-t0-r4-en-2026-12/work/samples-2026-12-01.jsonl`
里开球 ≤ 2026-11-30、热门 ≥45% 且高于平局、带深研的 641 场。研究读样本表里的原文块
（`input.research`，与生产的 `s1_model.text_block` 同口径；637 场中文、4 场英文），不读译文。
12 月测试月不碰（脚本见到晚于 11-30 的深研场就拒绝）。

子命令（已有产物自己跳过，被打断后重跑即可续）：
  strip   删价 + 防泄露文字检查 → <work>/blind.json、<out>/leak-text.json
  haiku   逐场调生产的 `call_haiku` → <out>/haiku.jsonl
  fit     两份冻结再校准（Haiku、市场；全部场拟合，L2＝1、截距不罚，§27 同法）+ 只作描述的读数
          → <out>/fit.json
用法：uv run python experiments/f30_first_impression_fit.py strip --work <临时目录> --out <目录>
"""
# ruff: noqa: E501  （说明与报告字段一行一句）
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

from nutmeg.decision import first_impression as fi
from nutmeg.decision.bj_time import BJ

_AB = importlib.util.spec_from_file_location(
    "s1_ab_trial", Path(__file__).with_name("s1_ab_trial.py"))
ab = importlib.util.module_from_spec(_AB)
_AB.loader.exec_module(ab)
r4, r3, r1 = ab.r4, ab.r3, ab.r1

SAMPLES = Path(".nutmeg-data/models/s1-t0-r4-en-2026-12/work/samples-2026-12-01.jsonl")
SEED = 7


def rows_of(samples: Path) -> list[dict]:
    """§27 同一批：范围内、带深研（`research_en` 在＝§27 的 641 场；这里读原文 `research`）。"""
    own, _ = ab.load_rows(samples)
    return [r for r in ab.in_scope(own) if r["input"].get("research_en") and r["input"].get("research")]


def cmd_strip(args) -> None:
    rows = rows_of(args.samples)
    blind, stat = {}, {"rows": len(rows), "sentences": 0, "cut": 0, "chars_before": 0,
                       "chars_after": 0, "empty_after": 0}
    sent_hits = {k: 0 for k in fi.AUDIT}
    row_hits = {k: 0 for k in fi.AUDIT}
    kept = 0
    samples: dict[str, list] = {k: [] for k in fi.AUDIT}
    for r in rows:
        src = r["input"]["research"]
        block, n, cut = fi.strip_block(src)
        body = fi.body_of(block)
        blind[r["id"]] = body
        stat["sentences"] += n
        stat["cut"] += cut
        stat["chars_before"] += len(fi.body_of({k: src.get(k) for _, ks in fi.SECTIONS for k in ks}))
        stat["chars_after"] += len(body)
        stat["empty_after"] += not body.strip()
        seen = set()
        for s in fi.sentences(body):
            kept += 1
            for k, pat in fi.AUDIT.items():
                if pat.search(s):
                    sent_hits[k] += 1
                    seen.add(k)
                    samples[k].append(s[:200])
        for k in seen:
            row_hits[k] += 1
    rng = random.Random(SEED)
    stat["cut_share"] = stat["cut"] / max(stat["sentences"], 1)
    stat["chars_kept_share"] = stat["chars_after"] / max(stat["chars_before"], 1)
    leak = {"kept_sentences": kept,
            "sentences_with": {k: v for k, v in sent_hits.items()},
            "sentences_share": {k: v / max(kept, 1) for k, v in sent_hits.items()},
            "rows_share": {k: v / len(rows) for k, v in row_hits.items()},
            "samples": {k: rng.sample(v, min(25, len(v))) for k, v in samples.items()}}
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.work / "blind.json").write_text(json.dumps(blind, ensure_ascii=False), encoding="utf-8")
    (args.out / "leak-text.json").write_text(json.dumps(
        {"strip_version": fi.STRIP_VERSION, "strip": stat, "residual": leak},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stat, ensure_ascii=False))
    print(json.dumps({k: v for k, v in leak.items() if k != "samples"}, ensure_ascii=False))


def cmd_haiku(args) -> None:
    rows = rows_of(args.samples)[:args.limit or None]
    blind = json.loads((args.work / "blind.json").read_text(encoding="utf-8"))
    path = args.out / "haiku.jsonl"
    done = set()
    if path.exists():
        done = {d["id"] for d in map(json.loads, path.open(encoding="utf-8")) if d.get("ok")}
    todo = [r for r in rows if r["id"] not in done]
    print(f"Haiku（{fi.MODEL}，提示词 {fi.PROMPT_FP}，删价 {fi.STRIP_VERSION}）：已有 {len(done)}，"
          f"待跑 {len(todo)}", flush=True)

    def one(r):
        stdin = fi.stdin_for(r["home"], r["away"], ab.fav_of(r), blind[r["id"]])
        raw, failure, meta = fi.call_haiku(fi.PROMPT, stdin)
        return {"id": r["id"], "ok": raw is not None, **(raw or {}), "failure": failure,
                "meta": meta, "at": datetime.now(BJ).isoformat(timespec="seconds")}

    t0, n, bad, cost = time.time(), 0, 0, 0.0
    with path.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(args.workers) as pool:
        for res in pool.map(one, todo):
            n += 1
            bad += 0 if res["ok"] else 1
            cost += float((res.get("meta") or {}).get("cost_usd") or 0)
            fh.write(json.dumps(res, ensure_ascii=False) + "\n")
            fh.flush()
            if n % 50 == 0:
                print(f"  {n}/{len(todo)}，失败 {bad}，{(time.time() - t0) / 60:.1f} 分钟，"
                      f"${cost:.2f}", flush=True)
    print(f"Haiku 完成：{n} 场，失败 {bad}，{(time.time() - t0) / 60:.1f} 分钟，${cost:.2f}",
          flush=True)


def _haiku(out: Path) -> dict:
    got = {}
    for d in map(json.loads, (out / "haiku.jsonl").open(encoding="utf-8")):
        if d.get("ok"):
            got[d["id"]] = d
    return got


def _spearman(a, b) -> float:
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def _pts(t) -> list[float]:
    return [round(100 * x, 2) for x in t]


def cmd_fit(args) -> None:
    rows = rows_of(args.samples)
    hk = _haiku(args.out)
    keep = [r for r in rows if r["id"] in hk]
    y = np.array([float(ab.targets(r)[0]) for r in keep])
    folds = np.array([r["fold"] for r in keep])
    days = [r["day"] for r in keep]
    pm = np.array([ab.market_cols(r)[0] for r in keep])
    ph = np.array([hk[r["id"]]["favourite_wins"] for r in keep])
    xm = np.array([[r1._logit(p)] for p in pm])
    xh = np.array([[r1._logit(p)] for p in ph])
    ones = np.ones(len(y))
    bh = r1.fit_logistic(xh, y, ones, l2=r3.STACK_L2)
    bm = r1.fit_logistic(xm, y, ones, l2=r3.STACK_L2)
    cal = {"haiku": {"a": round(float(bh[0]), 4), "b": round(float(bh[1]), 4)},
           "market": {"a": round(float(bm[0]), 4), "b": round(float(bm[1]), 4)}}
    # 冻结口径（四位小数）下的全部场读数（样本内：系数就是在这批场上拟合的，只作描述）
    p_h = np.array([fi.recal(p, cal["haiku"]) for p in ph])
    p_m = np.array([fi.recal(p, cal["market"]) for p in pm])

    def disagree(p_first, p_mkt, label):
        gap = p_first - p_mkt
        sel = np.abs(gap) >= fi.D_GAP - fi.TOL
        res = {"label": label, "n": int(sel.sum()), "n_lower": int((gap[sel] < 0).sum()),
               "n_higher": int((gap[sel] > 0).sum())}
        if sel.sum():
            vals = np.sign(gap[sel]) * (y[sel] - p_mkt[sel])
            res["directional_pts"] = _pts(r1.cluster_ci(vals, [d for d, s in zip(days, sel, strict=True) if s]))
            for name, mask in (("lower", gap[sel] < 0), ("higher", gap[sel] > 0)):
                if mask.sum():
                    dd = [d for d, s in zip(days, sel, strict=True) if s]
                    res[f"resid_{name}_pts"] = _pts(r1.cluster_ci(
                        (y[sel] - p_mkt[sel])[mask], [d for d, m in zip(dd, mask, strict=True) if m]))
        return res

    in_sample = disagree(p_h, p_m, "冻结系数（全部场拟合）、样本内")
    oof_h = r4._oof_fit(xh, y, folds)
    oof_m = r4._oof_fit(xm, y, folds)
    oof = disagree(oof_h, oof_m, "§27 同法：按折跨折再校准、折外")
    raw = disagree(ph, pm, "不再校准：Haiku 原始 vs 修正去水原价")
    const = r4._oof_fit(np.zeros((len(y), 0)), y, folds)
    shapes: dict[str, int] = {}
    for r in keep:
        s = hk[r["id"]].get("shape") or "none"
        shapes[s] = shapes.get(s, 0) + 1
    b_rows = [(r, hk[r["id"]]) for r in keep if ab.targets(r)[1] is not None]
    b_y = np.array([float(ab.targets(r)[1]) for r, _ in b_rows])
    b_h = np.array([d["draw_if_not"] for _, d in b_rows])
    b_m = np.array([ab.market_cols(r)[1] for r, _ in b_rows])
    models = sorted({(d.get("meta") or {}).get("model") or "?" for d in hk.values()})
    costs = [float((d.get("meta") or {}).get("cost_usd") or 0) for d in hk.values()]
    failed = sum(1 for d in map(json.loads, (args.out / "haiku.jsonl").open(encoding="utf-8"))
                 if not d.get("ok"))
    report = {
        "fit_at": datetime.now(BJ).isoformat(timespec="seconds"),
        "frozen": {"model": fi.MODEL, "prompt_fp": fi.PROMPT_FP, "strip_version": fi.STRIP_VERSION,
                   "d_gap": fi.D_GAP, "scope_min": fi.SCOPE_MIN, "cal": cal,
                   "cal_method": "sigmoid(a + b·logit(p))；全部场拟合，牛顿法逻辑回归，L2＝1、截距不罚（experiments/s1_round1.fit_logistic，§27 同法）"},
        "samples": str(args.samples), "rows": len(rows), "haiku_ok": len(keep),
        "haiku_failed_lines": failed, "models_reported": models,
        "cost_usd": round(sum(costs), 2),
        "A": {"n": len(keep), "rate": float(y.mean()), "market_c_mean": float(pm.mean()),
              "haiku_raw_mean": float(ph.mean()), "haiku_cal_mean": float(p_h.mean()),
              "spearman_raw_vs_market": _spearman(ph, pm),
              "spread_raw_pts": _pts(np.quantile(ph, [0.05, 0.5, 0.95])),
              "distinct_raw": len({round(v, 4) for v in ph}),
              "logloss": {"market_c": float(r1._row_loss(pm, y).mean()),
                          "market_recal_oof": float(r1._row_loss(oof_m, y).mean()),
                          "haiku_recal_oof": float(r1._row_loss(oof_h, y).mean()),
                          "const_oof": float(r1._row_loss(const, y).mean())},
              "haiku_oof_minus_const": list(r1.cluster_ci(r1._row_loss(oof_h, y) - r1._row_loss(const, y), days)),
              "disagree_in_sample": in_sample, "disagree_oof": oof, "disagree_raw": raw},
        "B": {"n": len(b_rows), "rate": float(b_y.mean()) if len(b_y) else None,
              "market_mean": float(b_m.mean()) if len(b_m) else None,
              "haiku_raw_mean": float(b_h.mean()) if len(b_h) else None,
              "spearman_raw_vs_market": _spearman(b_h, b_m) if len(b_h) > 2 else None},
        "shapes": shapes,
    }
    (args.out / "fit.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("A",)}, ensure_ascii=False, indent=1))
    print(json.dumps(report["A"], ensure_ascii=False, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("strip", "haiku", "fit"))
    ap.add_argument("--samples", type=Path, default=SAMPLES)
    ap.add_argument("--work", type=Path, required=True, help="中间产物（盲看文字），放临时目录")
    ap.add_argument("--out", type=Path, required=True, help="留档：leak-text.json、haiku.jsonl、fit.json")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    {"strip": cmd_strip, "haiku": cmd_haiku, "fit": cmd_fit}[args.cmd](args)


if __name__ == "__main__":
    main()
