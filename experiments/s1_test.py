#!/usr/bin/env python
"""系统一测试月读数（2026-11-24；Jun「直到一次完整的训练和验证以及测试全部完成」）。

两步，顺序不能反：
  freeze  在训练段上把三轮模型全部定死并落盘：第一轮价格小模型的系数、第二轮深研指标模型的
          收缩强度（按训练段 5 折轮换验证从网格里选损失最低的，同分取更强的收缩）与系数、第三轮
          文字模型的清单与适配器指纹、第三轮对照用的「市场隐含再校准」系数；同时写死测试集名单
          （样本表里已出赛果的 11 月场次）与主读数的定义。
  run     核对指纹后读测试集，只读一次：结果写 `RECORD`，文件已在就拒绝再读。

主读数（冻结时写进文件）：测试月深研场上，第三轮合成概率对「只用市场隐含概率再校准」的对数损失差；
五类的「场 × 类型」逐行合并，按比赛日整簇重抽 95% 区间。次读数：第二轮带深研对遮掉深研、第一轮
价格小模型对市场隐含基线，各类单列；外部场只报第一轮（旁证）。

用法：uv run --with "gliner2[train]==2.2.0" python experiments/s1_test.py freeze|run --samples …
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from nutmeg.decision import match_types as mt
from nutmeg.decision import s1_model as s1m
from nutmeg.decision.bj_time import BJ


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r1, r2 = _load("s1_round1"), _load("s1_round2")
FREEZE = Path("experiments/s1-freeze-2026-11.json")
RECORD = Path("experiments/s1-test-2026-11.json")
L2_GRID = (3.0, 10.0, 30.0, 100.0, 300.0, 1000.0, 3000.0, 10000.0)
MODEL_DIR = Path(".nutmeg-data/models/s1-t0-r3")
PRIMARY = ("测试月深研场上，第三轮合成概率（市场隐含 + 深研文字）对「只用市场隐含概率再校准」的"
           "对数损失差；五类的「场 × 类型」逐行合并，按比赛日整簇重抽 95% 区间。区间整体在 0 以下"
           "＝深研文字有增量，整体在 0 以上＝有害，跨 0＝看不出。")


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pick_l2(losses: dict) -> float:
    """验证损失最低的收缩强度；同分取更强的收缩。"""
    best = min(losses.values())
    return max(l2 for l2, loss in losses.items() if loss == best)


def pooled_diff(rows: list[dict], new: str, old: str, *, boots: int = 2000, seed: int = 7):
    diffs = [r["loss"][new] - r["loss"][old] for r in rows]
    return r1.cluster_ci(diffs, [r["day"] for r in rows], boots=boots, seed=seed)


def guard(freeze_path: Path, record_path: Path) -> dict:
    """读测试集之前的两道闸：没读过、模型与冻结时一致。"""
    if Path(record_path).exists():
        raise SystemExit(f"测试月已经读过（{record_path}）；再读一次要另立测试月。")
    doc = json.loads(Path(freeze_path).read_text(encoding="utf-8"))
    model_dir = Path(doc["model_dir"])
    if sha(model_dir / s1m.MANIFEST) != doc["model_manifest_sha"]:
        raise SystemExit("模型清单在冻结后改过，拒绝读测试集。")
    for name, want in (doc.get("adapter_sha") or {}).items():
        hits = list((model_dir / s1m.ADAPTER).rglob(name))
        if len(hits) != 1 or sha(hits[0]) != want:
            raise SystemExit(f"适配器文件 {name} 在冻结后改过，拒绝读测试集。")
    return doc


def _keep(rows, base, type_id):
    return [r for r in rows if r["post"]["labels"].get(type_id) is not None
            and base[r["id"]][type_id] is not None
            and (type_id not in s1m.HOT_ONLY or base[r["id"]][type_id] > 0)]


def cmd_freeze(args) -> None:
    if RECORD.exists():
        raise SystemExit("测试月已经读过，不能再改冻结文件。")
    rows = r1.load_train(args.samples)
    base = r1.baselines(rows, args.cache)
    manifest_path = MODEL_DIR / s1m.MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not manifest.get("stack"):
        raise SystemExit("第三轮清单里还没有合成系数（先跑 s1_round3.py evaluate --out）。")
    frozen: dict = {"round1": {}, "round2": {}, "round3_recal": {}}
    for t in r1.STAR:
        keep = _keep(rows, base, t)
        b = [base[r["id"]][t] for r in keep]
        y = np.array([float(r["post"]["labels"][t]) for r in keep])
        w = np.array([float(r.get("weight") or 1.0) for r in keep])
        x1 = np.array([r1.features(p, r) for p, r in zip(b, keep, strict=True)])
        frozen["round1"][t] = {"l2": 1.0, "beta": r1.fit_logistic(x1, y, w, l2=1.0).tolist()}
        losses = {l2: r2.evaluate(keep, b, t, l2=l2)["full"] for l2 in L2_GRID}
        l2 = pick_l2(losses)
        x2 = r2._x(keep, b)
        frozen["round2"][t] = {"l2": l2, "validation_loss": {str(k): v for k, v in losses.items()},
                               "beta": r2.r1.fit_logistic(x2, y, w, l2=l2).tolist()}
        own = [i for i, r in enumerate(keep) if r["source"] == "own"]
        xb = np.array([[r1._logit(b[i])] for i in own])
        frozen["round3_recal"][t] = r1.fit_logistic(xb, y[own], np.ones(len(own)),
                                                    l2=1.0).tolist()
    test = [json.loads(line) for line in open(args.samples, encoding="utf-8")]
    test = [r for r in test if r["split"] == "test"]
    files = sorted(p for p in (MODEL_DIR / s1m.ADAPTER).rglob("*") if p.is_file())
    doc = {"frozen_at": datetime.now(BJ).isoformat(timespec="seconds"),
           "samples_sha": sha(args.samples), "types_version": mt.VERSION,
           "test_month": "2026-11", "test_cutoff": "样本表构建时已出赛果的 11 月场次（到 11-23）",
           "test_ids": sorted(r["id"] for r in test if r["source"] == "own"),
           "fd_test_ids": sorted(r["id"] for r in test if r["source"] == "fd"),
           "model_dir": str(MODEL_DIR), "model_manifest_sha": sha(manifest_path),
           "adapter_sha": {p.name: sha(p) for p in files}, "primary": PRIMARY,
           "indicators": list(r2.NAMES), **frozen}
    FREEZE.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已冻结 → {FREEZE}：测试集深研 {len(doc['test_ids'])} 场、"
          f"外部 {len(doc['fd_test_ids'])} 场")
    for t in r1.STAR:
        print(f"  {t}: 第二轮收缩强度 {frozen['round2'][t]['l2']:g}")


def _sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def cmd_run(args) -> None:
    """`--rehearse N`：演练——拿训练段里 N 场深研场与 N 场外部场冒充测试集，结果写到
    `--record`（不碰正式的结果文件），用来在真读之前把整条路径跑通。"""
    record_path = args.record or RECORD
    if args.rehearse and record_path == RECORD:
        raise SystemExit("演练必须用 --record 指定另一个结果文件。")
    doc = guard(FREEZE, record_path)
    if sha(args.samples) != doc["samples_sha"]:
        raise SystemExit("样本表与冻结时不同，拒绝读测试集。")
    split = "train" if args.rehearse else "test"
    rows = {}
    for line in open(args.samples, encoding="utf-8"):
        row = json.loads(line)
        if row["split"] == split:
            rows[row["id"]] = row
    if args.rehearse:
        picks = sorted(rows)
        doc = {**doc, "test_ids": [i for i in picks if i.startswith("own|")][:args.rehearse],
               "fd_test_ids": [i for i in picks if i.startswith("fd|")][:args.rehearse]}
    own = [rows[i] for i in doc["test_ids"]]
    fd = [rows[i] for i in doc["fd_test_ids"]]
    base = {r["id"]: {t: mt.implied(r["input"]["market"]["fair"])[t] for t in r1.STAR}
            for r in own + fd}
    model = s1m.load(Path(doc["model_dir"]))
    score = s1m.load_scorer(Path(doc["model_dir"]))
    texts = {r["id"]: s1m.text_of(r["input"]["research"]) for r in own}
    text_p = {}
    have = [i for i, t in texts.items() if t]
    for start in range(0, len(have), 64):
        chunk = have[start:start + 64]
        for i, probs in zip(chunk, score([texts[i] for i in chunk]), strict=True):
            text_p[i] = probs
    names = {t.id: t.name for t in mt.TYPES}
    result, pooled = {"own": {}, "fd": {}}, []
    for t in r1.STAR:
        keep = _keep(own, base, t)
        b = np.array([base[r["id"]][t] for r in keep])
        y = np.array([float(r["post"]["labels"][t]) for r in keep])
        x1 = np.array([r1.features(p, r) for p, r in zip(b, keep, strict=True)])
        p1 = r1.predict(np.array(doc["round1"][t]["beta"]), x1)
        beta2 = np.array(doc["round2"][t]["beta"])
        p2f = r1.predict(beta2, r2._x(keep, list(b)))
        p2m = r1.predict(beta2, r2._x([r2.masked(r) for r in keep], list(b)))
        rc = np.array(doc["round3_recal"][t])
        p3r = _sigmoid(rc[0] + rc[1] * np.array([r1._logit(v) for v in b]))
        p3f = np.array([s1m.stack(v, text_p.get(r["id"], {}).get(t), model.stack[t])
                        if r["id"] in text_p else p3r[k]
                        for k, (v, r) in enumerate(zip(b, keep, strict=True))])
        losses = {name: r1._row_loss(p, y) for name, p in (
            ("base", b), ("r1", p1), ("r2_full", p2f), ("r2_mask", p2m), ("r3_full", p3f),
            ("r3_recal", p3r))}
        days = [r["day"] for r in keep]
        per = [{"day": d, "loss": {k: float(v[i]) for k, v in losses.items()}}
               for i, d in enumerate(days)]
        pooled.extend(per)
        result["own"][t] = {
            "n": len(keep), "rate": float(y.mean()),
            "loss": {k: float(v.mean()) for k, v in losses.items()},
            "r3_full_vs_recal": pooled_diff(per, "r3_full", "r3_recal"),
            "r3_full_vs_base": pooled_diff(per, "r3_full", "base"),
            "r2_full_vs_mask": pooled_diff(per, "r2_full", "r2_mask"),
            "r1_vs_base": pooled_diff(per, "r1", "base")}
        keep_fd = _keep(fd, base, t)
        if keep_fd:
            bf = np.array([base[r["id"]][t] for r in keep_fd])
            yf = np.array([float(r["post"]["labels"][t]) for r in keep_fd])
            pf = r1.predict(np.array(doc["round1"][t]["beta"]),
                            np.array([r1.features(p, r) for p, r in zip(bf, keep_fd, strict=True)]))
            perf = [{"day": r["day"], "loss": {"base": float(lb), "r1": float(lp)}}
                    for r, lb, lp in zip(keep_fd, r1._row_loss(bf, yf), r1._row_loss(pf, yf),
                                         strict=True)]
            result["fd"][t] = {"n": len(keep_fd), "rate": float(yf.mean()),
                               "r1_vs_base": pooled_diff(perf, "r1", "base")}
    record = {"read_at": datetime.now(BJ).isoformat(timespec="seconds"),
              "freeze_sha": sha(FREEZE), "primary": doc["primary"],
              "primary_result": pooled_diff(pooled, "r3_full", "r3_recal"),
              "secondary_pooled": {"r2_full_vs_mask": pooled_diff(pooled, "r2_full", "r2_mask"),
                                   "r1_vs_base": pooled_diff(pooled, "r1", "base"),
                                   "r3_full_vs_base": pooled_diff(pooled, "r3_full", "base")},
              "n_rows": len(pooled), "result": result}
    if args.rehearse:
        record["rehearsal"] = f"训练段 {args.rehearse} 场冒充测试集，不是测试读数"
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    m, lo, hi = record["primary_result"]
    print(f"主读数（{len(pooled)} 个『场×类型』）：第三轮 − 再校准 = "
          f"{m:+.4f} [{lo:+.4f}, {hi:+.4f}]")
    for k, (m, lo, hi) in record["secondary_pooled"].items():
        print(f"  合并 {k}: {m:+.4f} [{lo:+.4f}, {hi:+.4f}]")
    print("类型\tn\t出现率\t基线\t第一轮\t二轮遮掉\t二轮带深研\t三轮再校准\t三轮带文字\t三轮−再校准")
    for t, r in result["own"].items():
        loss = r["loss"]
        m, lo, hi = r["r3_full_vs_recal"]
        print(f"{names[t]}\t{r['n']}\t{100 * r['rate']:.1f}%\t{loss['base']:.4f}\t"
              f"{loss['r1']:.4f}\t"
              f"{loss['r2_mask']:.4f}\t{loss['r2_full']:.4f}\t{loss['r3_recal']:.4f}\t"
              f"{loss['r3_full']:.4f}\t{m:+.4f} [{lo:+.4f}, {hi:+.4f}]")
    print(f"结果 → {record_path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("freeze", "run"))
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--rehearse", type=int, default=0, help="演练：用训练段 N 场冒充测试集")
    ap.add_argument("--record", type=Path, help="结果写到哪里（演练时必须给）")
    args = ap.parse_args()
    {"freeze": cmd_freeze, "run": cmd_run}[args.cmd](args)


if __name__ == "__main__":
    main()
