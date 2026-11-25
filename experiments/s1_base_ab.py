#!/usr/bin/env python
"""系统一底座对照（2026-11-24）：英文原版（读译文）对多语言版（读中文原文）。

两个底座在同一批训练段深研场、同一套折上各自给出文字概率（`s1_round3.py cv`，英文版加
`--base en --texts <译文>`）。这里只做读数，只要 numpy：

  只读文字 − 常数   文字概率单独再校准后，比「只报训练折的出现率」好多少（负＝文字里读出了东西）
  加文字 − 再校准   与市场隐含概率合成后，比只用市场隐含概率再校准好多少（负＝文字有增量）
  a − b            两个底座在同一批场上成对相减（负＝a 更好）

区间按比赛日整簇重抽。只用训练段，测试月一行不读。

用法：uv run python experiments/s1_base_ab.py --samples … --cache … \
        --a <英文版目录> --b <多语言版目录>
"""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

import numpy as np

from nutmeg.decision import match_types as mt
from nutmeg.decision import s1_model as s1m

_R3 = importlib.util.spec_from_file_location("s1_round3", Path(__file__).with_name("s1_round3.py"))
r3 = importlib.util.module_from_spec(_R3)
_R3.loader.exec_module(r3)
r1 = r3.r1


def _fit_oof(x: np.ndarray, y: np.ndarray, folds: np.ndarray) -> np.ndarray:
    """按折拟合的单变量（或零变量＝常数）再校准，返回折外预测。"""
    out, ones = np.zeros(len(y)), np.ones(len(y))
    for k in sorted(set(folds.tolist())):
        held = folds == k
        if x.shape[1]:
            beta = r1.fit_logistic(x[~held], y[~held], ones[~held], l2=r3.STACK_L2)
            out[held] = r1.predict(beta, x[held])
        else:
            out[held] = y[~held].mean()
    return out


def _keep(rows: list[dict], preds: dict, type_id: str) -> list[dict]:
    return [r for r in rows if r3.label(r, type_id) is not None and r["id"] in preds]


def _text_loss(keep: list[dict], preds: dict, type_id: str):
    y = np.array([float(r3.label(r, type_id)) for r in keep])
    folds = np.array([r["fold"] for r in keep])
    logit = np.array([[r1._logit(preds[r["id"]][type_id])] for r in keep])
    const = r1._row_loss(_fit_oof(np.zeros((len(y), 0)), y, folds), y)
    text = r1._row_loss(_fit_oof(logit, y, folds), y)
    return y, const, text


def text_only(rows: list[dict], preds: dict, type_id: str) -> dict:
    keep = _keep(rows, preds, type_id)
    y, const, text = _text_loss(keep, preds, type_id)
    return {"n": len(keep), "rate": float(y.mean()), "const": float(const.mean()),
            "text": float(text.mean()),
            "diff": r1.cluster_ci(text - const, [r["day"] for r in keep])}


def _full_loss(keep: list[dict], base_cache: dict, preds: dict, type_id: str) -> np.ndarray:
    base = [base_cache[r["id"]][type_id] for r in keep]
    y, full, _, _ = r3.stacked_oof(keep, base, [preds[r["id"]][type_id] for r in keep], type_id)
    return r1._row_loss(full, y)


def paired(rows: list[dict], base_cache: dict, a: dict, b: dict, type_id: str) -> dict:
    """同一批场上 a − b：合成后的损失（`full`）与只读文字的损失（`text`）。"""
    keep = [r for r in _keep(rows, a, type_id)
            if r["id"] in b and base_cache[r["id"]][type_id] is not None]
    days = [r["day"] for r in keep]
    full = _full_loss(keep, base_cache, a, type_id) - _full_loss(keep, base_cache, b, type_id)
    text = _text_loss(keep, a, type_id)[2] - _text_loss(keep, b, type_id)[2]
    return {"n": len(keep), "full": r1.cluster_ci(full, days), "text": r1.cluster_ci(text, days)}


def _ci(v) -> str:
    return f"{v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--a", type=Path, required=True, help="底座 a 的工作目录（英文原版）")
    ap.add_argument("--b", type=Path, required=True, help="底座 b 的工作目录（多语言版）")
    args = ap.parse_args()
    rows = r3.own_train(args.samples)
    base_cache = r1.baselines(rows, args.cache)
    pa, pb = r3._oof(args.a), r3._oof(args.b)
    names = {t.id: t.name for t in mt.TYPES}
    print(f"a＝{args.a.name}（{len(pa)} 场），b＝{args.b.name}（{len(pb)} 场）；"
          "对数损失，负数＝更好")
    for tag, preds in (("a", pa), ("b", pb)):
        print(f"\n【{tag}】类型 | n | 只读文字 − 常数 | 加文字 − 再校准 | 文字系数")
        report = r3.evaluate([r for r in rows if r["id"] in preds], base_cache, preds)
        for t in s1m.TASKS:
            alone = text_only(rows, preds, t)
            print(f"{names[t]} | {alone['n']} | {_ci(alone['diff'])} | "
                  f"{_ci(report[t]['full_vs_recal'])} | {report[t]['coef']['c']:+.3f}")
    print("\n【a − b，同一批场】类型 | n | 合成后的损失 | 只读文字的损失")
    for t in s1m.TASKS:
        out = paired(rows, base_cache, pa, pb, t)
        print(f"{names[t]} | {out['n']} | {_ci(out['full'])} | {_ci(out['text'])}")


if __name__ == "__main__":
    main()
