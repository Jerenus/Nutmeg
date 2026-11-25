#!/usr/bin/env python
"""系统一探针（2026-11-24）：底座读不读得懂中文深研。

第三轮只读文字的预测不比常数好，这有两种解释：底座（多语言版）读不懂这段中文，或者这段文字里
本来就没有类型标签的信息、样本又少。探针把两者分开：底座、文字（`s1_model.text_of`）、超参数
（`s1_round3.HP`）全部不变，只把任务换成答案确定、且只来自赛前输入的三道题——

  hot        市场上有没有一边倒的热门（最大去水概率 ≥ 57%）
  home_fav   市场热门是不是主队
  has_style  文字是不是以「风格」一节开头（纯字面题，作读取管线的地板）

在一折上训练、另一折上验（只用训练段深研场，测试月一行不读）。底座在这三题上学得会，说明语言
与管线不是瓶颈；学不会，才值得换底座。

用法（要在带 gliner2 的环境里跑）：
  uv run --with "gliner2[train]==2.2.0" python experiments/s1_probe.py run \
    --samples … --work … --mode zeroshot|tuned [--held 0] [--device mps]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
from pathlib import Path

from nutmeg.decision import match_types as mt
from nutmeg.decision import s1_model as s1m

PROBES = {"hot": "one_side_is_a_strong_favourite", "home_fav": "home_team_is_the_favourite",
          "has_style": "text_begins_with_a_style_section"}
STYLE_HEAD = "风格"


def _r3():
    spec = importlib.util.spec_from_file_location("s1_round3",
                                                  Path(__file__).with_name("s1_round3.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def label(row: dict, probe: str) -> bool:
    """探针标签：只读 `input`（市场价与模型读到的那段文字）。"""
    fair = row["input"]["market"]["fair"]
    if probe == "hot":
        return max(fair.values()) >= mt.HOT
    if probe == "home_fav":
        return fair["3"] > fair["0"]
    return s1m.text_of(row["input"].get("research")).startswith(STYLE_HEAD)


def auc(scores: list[float], labels: list) -> float | None:
    """正例分数高于反例的比例，平分算一半；只有一类时没有定义。"""
    pos = [s for s, y in zip(scores, labels, strict=True) if y]
    neg = [s for s, y in zip(scores, labels, strict=True) if not y]
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def auc_diff(a: list[float], b: list[float], labels: list, *, boots: int = 2000,
             seed: int = 7) -> tuple[float, float, float]:
    """同一批场上两套分数的 AUC 之差（a − b）与按场成对重抽的 95% 区间。"""
    point = auc(a, labels) - auc(b, labels)
    rnd, n, draws = random.Random(seed), len(labels), []
    while len(draws) < boots:
        idx = [rnd.randrange(n) for _ in range(n)]
        y = [labels[i] for i in idx]
        ua, ub = auc([a[i] for i in idx], y), auc([b[i] for i in idx], y)
        if ua is not None and ub is not None:
            draws.append(ua - ub)
    draws.sort()
    return point, draws[int(0.025 * boots)], draws[min(int(0.975 * boots), boots - 1)]


def report(rows: list[dict], preds: dict) -> dict:
    out = {}
    for probe in PROBES:
        keep = [r for r in rows if r["id"] in preds]
        y = [label(r, probe) for r in keep]
        s = [preds[r["id"]][probe] for r in keep]
        rate = sum(y) / len(y)
        out[probe] = {"n": len(keep), "rate": rate, "auc": auc(s, y),
                      "acc": sum((p >= 0.5) == t for p, t in zip(s, y, strict=True)) / len(y),
                      "majority": max(rate, 1 - rate)}
    return out


def _examples(rows: list[dict], text) -> list:
    from gliner2.training import Classification, InputExample

    out = []
    for row in rows:
        body = text(row)
        if body:
            out.append(InputExample(text=body, classifications=[
                Classification(task=task, labels=list(s1m.LABELS),
                               true_label="yes" if label(row, probe) else "no")
                for probe, task in PROBES.items()]))
    return out


def _predict(extractor, rows: list[dict], text, *, device: str) -> dict:
    score = s1m.scorer_for(extractor, PROBES, device=device)
    have = [r for r in rows if text(r)]
    out = {}
    for start in range(0, len(have), 64):
        chunk = have[start:start + 64]
        for row, probs in zip(chunk, score([text(r) for r in chunk]), strict=True):
            out[row["id"]] = probs
    return out


def cmd_run(args) -> None:
    r3 = _r3()
    r3.use(args.base, json.loads(args.texts.read_text(encoding="utf-8")) if args.texts else None)
    args.work.mkdir(parents=True, exist_ok=True)
    rows = r3.own_train(args.samples)
    fit = [r for r in rows if r["fold"] != args.held]
    held = [r for r in rows if r["fold"] == args.held]
    if args.mode == "tuned":
        # 训练器、设备、超参数全部沿用第三轮，只换题
        r3.examples = lambda rows: _examples(rows, r3.text)
        extractor, secs = r3.train(fit, args.work / f"probe-fold{args.held}", device=args.device,
                                   batch=args.batch, accum=args.accum)
    else:
        extractor, secs = r3.base_model(), 0.0
    preds = _predict(extractor, held, r3.text, device=args.device)
    out = {"mode": args.mode, "held": args.held, "train_n": len(fit), "seconds": round(secs),
           "base": r3.current_base(), "texts": str(args.texts) if args.texts else None,
           "text_cap": s1m.TEXT_CAP, "report": report(held, preds), "preds": preds}
    path = args.work / f"probe-{args.mode}-fold{args.held}.json"
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"探针（{args.mode}，验第 {args.held} 折，训练 {len(fit)} 场）")
    print("题 | n | 「是」的比例 | AUC | 准确率 | 全猜多数的准确率")
    for probe, r in out["report"].items():
        a = "—" if r["auc"] is None else f"{r['auc']:.3f}"
        print(f"{probe} | {r['n']} | {r['rate']:.3f} | {a} | {r['acc']:.3f} | {r['majority']:.3f}")


def cmd_compare(args) -> None:
    """两个底座在同一批验证场上的探针 AUC：a − b，按场成对重抽。可给多折（逗号分隔），合并算。"""
    r3 = _r3()
    rows = {r["id"]: r for r in r3.own_train(args.samples)}
    pa, pb = {}, {}
    for held in args.folds:
        pa.update(json.loads((args.a / f"probe-tuned-fold{held}.json").read_text())["preds"])
        pb.update(json.loads((args.b / f"probe-tuned-fold{held}.json").read_text())["preds"])
    ids = sorted(set(pa) & set(pb))
    print(f"探针对照：{len(ids)} 场（a 有 {len(pa)}、b 有 {len(pb)}），验证折 {args.folds}")
    print("题 | n | a 的 AUC | b 的 AUC | a − b [95% 区间]")
    for probe in PROBES:
        y = [label(rows[i], probe) for i in ids]
        a, b = [pa[i][probe] for i in ids], [pb[i][probe] for i in ids]
        if auc(a, y) is None:
            continue
        d, lo, hi = auc_diff(a, b, y)
        print(f"{probe} | {len(ids)} | {auc(a, y):.3f} | {auc(b, y):.3f} | "
              f"{d:+.3f} [{lo:+.3f}, {hi:+.3f}]")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--samples", type=Path, required=True)
    run.add_argument("--work", type=Path, required=True)
    run.add_argument("--mode", choices=("zeroshot", "tuned"), required=True)
    run.add_argument("--held", type=int, default=0)
    run.add_argument("--device", default="mps")
    run.add_argument("--base", default="multi")
    run.add_argument("--texts", type=Path, help="「样本 id → 文字」的 JSON（译文）")
    run.add_argument("--batch", type=int)
    run.add_argument("--accum", type=int)
    run.set_defaults(func=cmd_run)
    cmp_ = sub.add_parser("compare")
    cmp_.add_argument("--samples", type=Path, required=True)
    cmp_.add_argument("--a", type=Path, required=True, help="底座 a 的工作目录")
    cmp_.add_argument("--b", type=Path, required=True, help="底座 b 的工作目录")
    cmp_.add_argument("--folds", type=lambda v: [int(x) for x in v.split(",")], default=[0])
    cmp_.set_defaults(func=cmd_compare)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
