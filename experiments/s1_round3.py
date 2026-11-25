#!/usr/bin/env python
"""系统一第三轮（2026-11-24）：本地底座读深研文字，再和市场隐含概率合成。

底座：fastino/GLiNER2.5-multi-Decide（mDeBERTa-v3-base，2.87 亿参数，多语言；英文版不认中文词）。
读什么：`nutmeg.decision.s1_model.text_of`——与每日打分同一个函数。
学什么：类型表 t0 里带追问的五类，每类一个「是 / 否」任务；翻车只在有热门（≥57%）的场上学。
怎么学：少量参数微调（LoRA），超参数在看任何结果之前写死在 `HP`，不按验证结果回头调。
怎么验：只用训练段的深研场，按比赛日 5 折轮换；每一折的文字概率都来自没见过这一折的模型。
文字概率再和市场隐含概率合成（`s1_model.stack`，对数几率上的线性组合），合成系数同样按折拟合；
对照是同一批场上「只用市场隐含概率再校准」。区间按比赛日整簇重抽。测试月一行不读。

子命令（都要在带 gliner2 的环境里跑，`evaluate` 除外）：
  smoke    小样本训练一轮并计时（选设备、验管线）
  zeroshot 不微调的底座直接打分（参照）
  cv       5 折轮换训练与预测，每折一个文件，可续跑
  final    用全部训练段训练最终模型，存适配器与清单（合成系数由 evaluate 写入）
  evaluate 读各折预测，报读数并把合成系数写进清单（只要 numpy）

用法：uv run --with "gliner2[train]==2.2.0" python experiments/s1_round3.py cv --samples … --work …
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import importlib.util
import json
import shutil
import time
from pathlib import Path

import numpy as np

from nutmeg.decision import match_types as mt
from nutmeg.decision import s1_model as s1m

_R1 = importlib.util.spec_from_file_location("s1_round1",
                                             Path(__file__).with_name("s1_round1.py"))
r1 = importlib.util.module_from_spec(_R1)
_R1.loader.exec_module(r1)

REPO = "fastino/GLiNER2.5-multi-Decide"
REVISION = "36e46e4c94b7307e8bd59b23b6dfa36519a23269"
HP = {"epochs": 4, "batch_size": 2, "grad_accum": 4, "encoder_lr": 2e-4, "task_lr": 5e-4,
      "lora_r": 16, "lora_alpha": 32.0, "lora_dropout": 0.1, "targets": ["encoder", "classifier"],
      "warmup_ratio": 0.1, "weight_decay": 0.01, "seed": 42}
"""2026-11-24 看结果之前写死。每步 2 场、累积 4 步＝等效批量 8（本机内存吃紧）。"""
STACK_L2 = 1.0
VERSION = "s1-t0-r3"

BASES = {"multi": {"repo": REPO, "revision": REVISION},
         "en": {"repo": "fastino/GLiNER2.5-Decide",
                "revision": "9d1bfb848cd16d93ee56ccbc59cd92bf0f284d90"}}
"""底座对照用（证据 11.3）：`en` 是视频里的英文原版（DeBERTa-v3-large，4.86 亿参数），读译文。"""
_STATE: dict = {"base": "multi", "texts": None}


def use(base: str = "multi", texts: dict | None = None) -> None:
    """选底座与文字来源。`texts` 是「样本 id → 文字」（译文）；不给就用共用的 `text_of`。"""
    BASES[base]
    _STATE.update(base=base, texts=texts)


def current_base() -> dict:
    return dict(BASES[_STATE["base"]])


def is_default() -> bool:
    return _STATE == {"base": "multi", "texts": None}


def is_hot(row: dict) -> bool:
    return max(row["input"]["market"]["fair"].values()) >= mt.HOT


def label(row: dict, type_id: str) -> bool | None:
    if type_id in s1m.HOT_ONLY and not is_hot(row):
        return None
    return row["post"]["labels"].get(type_id)


def own_train(samples: Path) -> list[dict]:
    return [r for r in r1.load_train(samples) if r["source"] == "own"]


def text(row: dict) -> str:
    if _STATE["texts"] is not None:
        return _STATE["texts"].get(row["id"], "")
    return s1m.text_of(row["input"]["research"])


def examples(rows: list[dict]) -> list:
    from gliner2.training import Classification, InputExample

    out = []
    for row in rows:
        body = text(row)
        tasks = [Classification(task=s1m.TASKS[t], labels=list(s1m.LABELS),
                                true_label="yes" if label(row, t) else "no")
                 for t in s1m.TASKS if label(row, t) is not None]
        if body and tasks:
            out.append(InputExample(text=body, classifications=tasks))
    return out


def _use_device(device: str) -> None:
    """训练器只认 CUDA 或 CPU；在 Apple 芯片上把模型挪到 mps。"""
    import torch
    from gliner2.training import ExtractorTrainer

    if getattr(ExtractorTrainer, "_s1_device", None) == device:
        return
    original = getattr(ExtractorTrainer, "_s1_original_setup", ExtractorTrainer._setup_device)

    def setup(self):
        original(self)
        if device != "cpu":
            self.device = torch.device(device)
            self.model.to(self.device)

    ExtractorTrainer._s1_original_setup = original
    ExtractorTrainer._setup_device = setup
    ExtractorTrainer._s1_device = device


def base_model():
    from gliner2 import AutoExtractor

    base = current_base()
    return AutoExtractor.from_pretrained(base["repo"], revision=base["revision"])


def train(rows: list[dict], out_dir: Path, *, device: str, epochs: int | None = None,
          batch: int | None = None, accum: int | None = None, checkpointing: bool = False):
    from gliner2.training import ExtractorTrainer, TrainingConfig

    _use_device(device)
    extractor = base_model()
    cfg = TrainingConfig(
        output_dir=str(out_dir), experiment_name=VERSION,
        num_epochs=epochs or HP["epochs"], batch_size=batch or HP["batch_size"],
        gradient_accumulation_steps=accum or HP["grad_accum"], eval_batch_size=8,
        gradient_checkpointing=checkpointing,
        encoder_lr=HP["encoder_lr"], task_lr=HP["task_lr"], weight_decay=HP["weight_decay"],
        warmup_ratio=HP["warmup_ratio"], scheduler_type="linear", fp16=False, bf16=False,
        eval_strategy="no", save_best=False, save_total_limit=1, num_workers=0,
        pin_memory=False, seed=HP["seed"], logging_steps=20, use_lora=True,
        lora_r=HP["lora_r"], lora_alpha=HP["lora_alpha"], lora_dropout=HP["lora_dropout"],
        lora_target_modules=list(HP["targets"]), save_adapter_only=True)
    started = time.time()
    ExtractorTrainer(extractor, cfg).train(train_data=examples(rows))
    return extractor, time.time() - started


def predict(extractor, rows: list[dict], *, device: str) -> dict:
    score = s1m.scorer_for(extractor, s1m.TASKS, device=device)
    have = [r for r in rows if text(r)]
    out = {}
    for start in range(0, len(have), 64):
        chunk = have[start:start + 64]
        for row, probs in zip(chunk, score([text(r) for r in chunk]), strict=True):
            out[row["id"]] = probs
    return out


def _free(*objs) -> None:
    for obj in objs:
        del obj
    gc.collect()
    try:
        import torch
        if torch.backends.mps.is_available():
            torch.mps.empty_cache()
    except ImportError:
        pass


def cmd_smoke(args) -> None:
    rows = own_train(args.samples)[:args.rows]
    extractor, secs = train(rows, args.work / "smoke", device=args.device, epochs=1,
                            batch=args.batch, accum=args.accum,
                            checkpointing=args.checkpointing)
    print(f"设备 {args.device}：{len(rows)} 场训练 1 轮用时 {secs:.1f}s"
          f"（全量每折约 {secs / len(rows) * 480 * HP['epochs'] / 60:.1f} 分钟）")
    started = time.time()
    preds = predict(extractor, rows[:16], device=args.device)
    print(f"打分 16 场 {time.time() - started:.1f}s；例：{next(iter(preds.values()))}")


def cmd_zeroshot(args) -> None:
    import torch

    rows = own_train(args.samples)
    preds = predict(base_model(), rows, device=s1m.default_device(torch))
    (args.work / "oof-zeroshot.json").write_text(json.dumps(preds), encoding="utf-8")
    print(f"零样本打分 {len(preds)} 场 → {args.work / 'oof-zeroshot.json'}")


def cmd_cv(args) -> None:
    """`--fold K` 只训这一折（每折单独一个进程：同一进程连训几折，显存会越积越多）。"""
    rows = own_train(args.samples)
    for k in sorted({r["fold"] for r in rows}):
        if args.fold is not None and k != args.fold:
            continue
        path = args.work / f"oof-fold{k}.json"
        if path.exists():
            print(f"第 {k} 折已有，跳过")
            continue
        fit = [r for r in rows if r["fold"] != k]
        held = [r for r in rows if r["fold"] == k]
        extractor, secs = train(fit, args.work / f"fold{k}", device=args.device,
                                batch=args.batch, accum=args.accum,
                                checkpointing=args.checkpointing)
        preds = predict(extractor, held, device=args.device)
        path.write_text(json.dumps({"fold": k, "train_n": len(fit), "seconds": round(secs),
                                    "hp": HP, "base": current_base(), "batch": args.batch,
                                    "accum": args.accum, "preds": preds}), encoding="utf-8")
        print(f"第 {k} 折：训练 {len(fit)} 场 {secs / 60:.1f} 分钟，预测 {len(preds)} 场",
              flush=True)
        _free(extractor)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def adopt_adapter(run_dir: Path, dest: Path) -> list[Path]:
    """训练器在 `run_dir/final` 落盘的适配器 → 模型目录。训练结束后手里的底座已不是可另存的
    适配器对象（`save_lora_adapter` 会拒绝），所以直接取训练器自己存的那一份。"""
    src = run_dir / "final"
    if not (src / "adapter_model.safetensors").exists():
        raise FileNotFoundError(f"{src} 里没有 adapter_model.safetensors，训练没有存下适配器")
    shutil.copytree(src, dest, dirs_exist_ok=True)
    return sorted(p for p in dest.rglob("*") if p.is_file())


def cmd_final(args) -> None:
    if not is_default():
        raise SystemExit("最终模型只按冻结的配置训练（多语言底座、中文原文）；"
                         "对照用的底座不出成品。")
    rows = own_train(args.samples)
    extractor, secs = train(rows, args.work / "final", device=args.device)
    args.out.mkdir(parents=True, exist_ok=True)
    files = adopt_adapter(args.work / "final", args.out / s1m.ADAPTER)
    manifest = {"version": VERSION, "status": "shadow", "types_version": mt.VERSION,
                "base_model": REPO, "revision": REVISION, "text_cap": s1m.TEXT_CAP,
                "tasks": s1m.TASKS, "stack": None, "hp": HP, "train_rows": len(rows),
                "train_ids_sha": hashlib.sha256("\n".join(sorted(r["id"] for r in rows))
                                                .encode()).hexdigest(),
                "adapter_sha": {p.name: _sha(p) for p in files},
                "trained_seconds": round(secs)}
    (args.out / s1m.MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    check = predict(extractor, rows[:16], device=args.device)
    (args.out / "selfcheck.json").write_text(json.dumps(check), encoding="utf-8")
    print(f"最终模型：{len(rows)} 场 {secs / 60:.1f} 分钟 → {args.out}（自检 {len(check)} 场）")


def cmd_selfcheck(args) -> None:
    """从磁盘重新加载模型（每日打分走的同一条路），和训练刚结束时的打分逐项比对。"""
    rows = own_train(args.samples)[:16]
    want = json.loads((args.out / "selfcheck.json").read_text(encoding="utf-8"))
    got = {}
    score = s1m.load_scorer(args.out, device=args.device)
    for row, probs in zip(rows, score([text(r) for r in rows]), strict=True):
        got[row["id"]] = probs
    worst = max(abs(got[i][t] - want[i][t]) for i in want for t in want[i])
    print(f"自检 {len(want)} 场 × {len(s1m.TASKS)} 类：最大偏差 {worst:.2e}")
    if worst > 1e-3:
        raise SystemExit("从磁盘加载的模型与训练结束时不一致")


def _oof(work: Path) -> dict:
    out = {}
    for path in sorted(work.glob("oof-fold*.json")):
        out.update(json.loads(path.read_text(encoding="utf-8"))["preds"])
    return out


def stacked_oof(rows, base, text_p, type_id):
    """按折拟合合成系数：带文字（基线 + 文字）与只用基线再校准，两份预测。"""
    y = np.array([float(label(r, type_id)) for r in rows])
    xb = np.array([[r1._logit(b)] for b in base])
    xf = np.array([[r1._logit(b), r1._logit(t)] for b, t in zip(base, text_p, strict=True)])
    folds = np.array([r["fold"] for r in rows])
    full, recal = np.zeros(len(rows)), np.zeros(len(rows))
    ones = np.ones(len(rows))
    for k in sorted(set(folds.tolist())):
        held = folds == k
        full[held] = r1.predict(r1.fit_logistic(xf[~held], y[~held], ones[~held], l2=STACK_L2),
                                xf[held])
        recal[held] = r1.predict(r1.fit_logistic(xb[~held], y[~held], ones[~held], l2=STACK_L2),
                                 xb[held])
    coef = r1.fit_logistic(xf, y, ones, l2=STACK_L2)
    return y, full, recal, {"a": float(coef[0]), "b": float(coef[1]), "c": float(coef[2])}


def evaluate(rows: list[dict], base_cache: dict, preds: dict) -> dict:
    out = {}
    for t in s1m.TASKS:
        keep = [r for r in rows if label(r, t) is not None and r["id"] in preds
                and base_cache[r["id"]][t] is not None]
        base = [base_cache[r["id"]][t] for r in keep]
        y, full, recal, coef = stacked_oof(keep, base, [preds[r["id"]][t] for r in keep], t)
        days = [r["day"] for r in keep]
        lb, lr, lf = (r1._row_loss(p, y) for p in (base, recal, full))
        out[t] = {"n": len(keep), "rate": float(y.mean()), "base": float(lb.mean()),
                  "recal": float(lr.mean()), "full": float(lf.mean()),
                  "full_vs_recal": r1.cluster_ci(lf - lr, days),
                  "full_vs_base": r1.cluster_ci(lf - lb, days), "coef": coef}
    return out


def cmd_evaluate(args) -> None:
    rows = own_train(args.samples)
    base_cache = r1.baselines(rows, args.cache)
    names = {t.id: t.name for t in mt.TYPES}
    report = {}
    for tag, preds in (("零样本", json.loads((args.work / "oof-zeroshot.json").read_text())
                        if (args.work / "oof-zeroshot.json").exists() else None),
                       ("微调", _oof(args.work))):
        if not preds:
            continue
        res = evaluate(rows, base_cache, preds)
        report[tag] = res
        print(f"\n【{tag}】训练段深研场，按比赛日 5 折轮换；对数损失越低越好")
        print("类型\tn\t出现率\t基线\t基线再校准\t加文字\t加文字−再校准（负＝文字有用）\t加文字−基线\t文字系数")
        for t, r in res.items():
            d, lo, hi = r["full_vs_recal"]
            d2, lo2, hi2 = r["full_vs_base"]
            print(f"{names[t]}\t{r['n']}\t{100 * r['rate']:.1f}%\t{r['base']:.4f}\t"
                  f"{r['recal']:.4f}\t{r['full']:.4f}\t{d:+.4f} [{lo:+.4f}, {hi:+.4f}]\t"
                  f"{d2:+.4f} [{lo2:+.4f}, {hi2:+.4f}]\t{r['coef']['c']:+.3f}")
    (args.work / "round3-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                                 encoding="utf-8")
    if args.out and "微调" in report:
        path = args.out / s1m.MANIFEST
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["stack"] = {t: r["coef"] for t, r in report["微调"].items()}
        manifest["validation"] = {t: {k: r[k] for k in ("n", "base", "recal", "full",
                                                         "full_vs_recal", "full_vs_base")}
                                  for t, r in report["微调"].items()}
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n合成系数已写入 {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("smoke", "zeroshot", "cv", "final", "selfcheck", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--samples", type=Path, required=True)
        p.add_argument("--work", type=Path, required=True)
        p.add_argument("--device", default="mps", choices=("mps", "cpu"))
        p.add_argument("--rows", type=int, default=48)
        p.add_argument("--batch", type=int)
        p.add_argument("--accum", type=int)
        p.add_argument("--checkpointing", action="store_true")
        p.add_argument("--fold", type=int, help="cv：只训这一折")
        p.add_argument("--out", type=Path)
        p.add_argument("--cache", type=Path)
        p.add_argument("--base", default="multi", choices=sorted(BASES))
        p.add_argument("--texts", type=Path, help="「样本 id → 文字」的 JSON（译文）")
    args = ap.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    use(args.base, json.loads(args.texts.read_text(encoding="utf-8")) if args.texts else None)
    {"smoke": cmd_smoke, "zeroshot": cmd_zeroshot, "cv": cmd_cv, "final": cmd_final,
     "selfcheck": cmd_selfcheck, "evaluate": cmd_evaluate}[args.cmd](args)


if __name__ == "__main__":
    main()
