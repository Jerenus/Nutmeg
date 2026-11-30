#!/usr/bin/env python
"""系统一第四轮（2026-11-24）：英文原版底座，学类型表 t0 的全部 28 类。

Jun 当日定的四件事（设计稿 docs/superpowers/specs/2026-11-24-s1-english-design.md）：
  底座   `fastino/GLiNER2.5-Decide`（英文原版），系统一送入送出都是英文；
  标签   28 类全学——三条互斥轴各一道七选一，七个标记各一道是非题（`s1_model.schema28`）；
  样本   外部场用 2024/25 赛季起的那一批，尽量都当养料，同时不稀释深研场；
  测试   测试月仍是 2026-11（第二次读，Jun 明确同意）。

两步训练：
  打底   外部场没有深研，输入只有一行英文市场摘要。只用早于第一场深研场的外部场——这样外部场
         与任何一场深研场都不会是同一场比赛，答案漏不进验证。过 1 遍。
  接着练 在打底得到的适配器上，只用深研场继续训练。每段文字＝市场行 + 英文研究文字，按
         `chunks` 读法把全文切成几段（每场各段的概率在对数几率上取平均）。过 1 遍。

每场打三份分：`full`（全部段）、`first`（只读第一段，不用另训的对照）、`mask`（只有市场行）。
读数：带追问的五类合并的「合成 − 市场隐含再校准」是主读数（与前几轮同一定义）；28 类逐类另列，
市场没有隐含概率的类（半场→全场）对「只报出现率」比。区间按比赛日整簇重抽。

子命令：pretrain（`--stage K`，外部场分批打底）、cv（`--fold K`，每折一个进程）、evaluate、final、
selfcheck、freeze、test、compare（两套预测成对比较）。
用法：uv run --with "gliner2[train]==2.2.0" python experiments/s1_round4.py cv \\
        --samples … --work … --fold 0
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import random
from datetime import datetime
from pathlib import Path

import numpy as np

from nutmeg.decision import match_types as mt
from nutmeg.decision import s1_model as s1m
from nutmeg.decision.bj_time import BJ

_R3 = importlib.util.spec_from_file_location("s1_round3", Path(__file__).with_name("s1_round3.py"))
r3 = importlib.util.module_from_spec(_R3)
_R3.loader.exec_module(r3)
r1 = r3.r1

VERSION = "s1-t0-r4-en"
VERSION_STAGED = "s1-t0-r4b-en"
"""外部场分批用全之后的版本名（只在训练段验证上显示更好时才做成品）。"""
BASE = "en"
READING = "chunks"
PRETRAIN_EPOCHS = 1
PRETRAIN_N = 4000
"""打底用多少场外部场。第一次用全部 16,394 场、沿用第三轮的学习率：前 12%（约 2,000 场）损失就降到
平台，40% 处突然塌掉——此后对任何输入、任何选项都给同一个分数，76 分钟白跑。所以改成固定抽 4,000 场
（平台点的两倍）、学习率降到四分之一，并在每一步之后查一次「是不是塌了」。"""
LR = {"encoder_lr": 5e-5, "task_lr": 1.25e-4}
"""第三轮的学习率（2e-4 / 5e-4）是给多语言小底座定的；英文原版大三倍多，用它在真实任务上过拟合
（对攻一类给到 96% 的把握），长时间训练还会塌。第四轮统一降到四分之一。看第四轮任何读数之前定。"""
TUNE_EPOCHS = 1
"""每场约 4 段，过 1 遍约 220 个更新步，与前几轮「每场一段、过 4 遍」的步数相当。原定 2 遍；试跑量到
每折要 40 分钟以上，在看任何读数之前改为 1 遍。"""
SEED = 42
SCHEMA = s1m.schema28()
STAR = r1.STAR
FREEZE = Path("experiments/s1-freeze-2026-11-r4en.json")
RECORD = Path("experiments/s1-test-2026-11-r4en.json")
TEST_MONTH = "2026-11"


def freeze_paths(month: str = TEST_MONTH) -> tuple[Path, Path]:
    """测试月 → （冻结文件, 结果文件）。2026-11 沿用原来的两个文件名（2026-11-30 起月度滚动）。"""
    return (Path(f"experiments/s1-freeze-{month}-r4en.json"),
            Path(f"experiments/s1-test-{month}-r4en.json"))


def primary_for(month: str = TEST_MONTH) -> str:
    """主读数定义；2026-11 的原文一字不改（它是 11-24 冻结前写死的）。"""
    if month == TEST_MONTH:
        return PRIMARY
    return (f"测试月（{month}）深研场上，第四轮合成概率（市场隐含 + 英文底座读市场行与英文研究"
            "文字）对「只用市场隐含概率再校准」的对数损失差；带追问的五类逐行合并，按比赛日整簇"
            f"重抽 95% 区间。与第三、四轮的主读数同一定义。{month} 第一次读取。")
PRIMARY = ("测试月（2026-11）深研场上，第四轮合成概率（市场隐含 + 英文底座读市场行与英文研究"
           "文字）对「只用市场隐含概率再校准」的对数损失差；带追问的五类逐行合并，按比赛日整簇"
           "重抽 95% 区间。与第三轮的主读数同一定义。这是 2026-11 的第二次读取（Jun 2026-11-24 "
           "明确同意）。")


# ---------- 行与文字 ----------

def load_rows(samples: Path) -> tuple[list[dict], list[dict]]:
    rows = r1.load_train(samples)
    return ([r for r in rows if r["source"] == "own"], [r for r in rows if r["source"] == "fd"])


def pretrain_rows(own: list[dict], ext: list[dict]) -> list[dict]:
    """打底用的外部场：只取早于第一场深研场的（与任何深研场都不是同一场比赛）。"""
    first = min(r["day"] for r in own)
    return sorted((r for r in ext if r["day"] < first), key=lambda r: r["id"])


def pick(rows: list[dict], *, n: int = PRETRAIN_N, seed: int = SEED) -> list[dict]:
    """固定抽 n 场（按编号排序后用固定种子抽，和传进来的顺序无关）。"""
    ordered = sorted(rows, key=lambda r: r["id"])
    if len(ordered) <= n:
        return ordered
    return sorted(random.Random(seed).sample(ordered, n), key=lambda r: r["id"])


def stages(rows: list[dict], *, n: int = PRETRAIN_N, seed: int = SEED) -> list[list[dict]]:
    """分批打底（2026-11-25，Jun 要把外部场用全）：第 0 批就是 `pick` 抽的那 n 场，其余按固定种子
    打乱后切成差不多大的几批，每批不超过 n 场。每批单独一个进程，在上一批的适配器上接着练，练完
    查一次有没有塌——塌了只丢这一批，上一批的适配器还在。"""
    first = pick(rows, n=n, seed=seed)
    taken = {r["id"] for r in first}
    rest = sorted((r for r in rows if r["id"] not in taken), key=lambda r: r["id"])
    if not rest:
        return [first]
    random.Random(seed + 1).shuffle(rest)
    k = math.ceil(len(rest) / n)
    return [first] + [sorted(rest[i::k], key=lambda r: r["id"]) for i in range(k)]


def stage_dir(work: Path, stage: int) -> Path:
    """第 0 批沿用原来的目录名，之前只打过一批的工作目录可以直接接着用。"""
    return work / ("pretrain" if not stage else f"pretrain-s{stage}")


def tune_start(work: Path, stage: int, *, scratch: bool) -> Path | None:
    """接着练从哪里起：第 `stage` 批打底的适配器；`scratch`＝不打底，从底座起只用深研场练
    （2026-11-25 Jun：深研场是训练的重点——量一量外部场打底到底是帮忙还是稀释）。"""
    return None if scratch else stage_dir(work, stage) / "final"


def collapsed(preds: dict) -> bool:
    """模型是不是塌了：对所有场给出的概率几乎一样（每个类型在各场之间的取值不到 10 种）。"""
    types = next(iter(preds.values()))["mask"].keys()
    for kind in ("full", "mask"):
        distinct = [len({round(p[kind][t], 4) for p in preds.values()}) for t in types]
        if max(distinct) < 10:
            return True
    return False


def fit_rows(own: list[dict], *, held: int | None) -> list[dict]:
    """接着练用的行：验证折之外、有英文研究块的深研场。"""
    return [r for r in own if r["fold"] != held and r["input"].get("research_en")]


def texts(row: dict, reading: str = READING, *, masked: bool = False,
          words: int = s1m.EN_WORDS) -> list[str]:
    block = None if masked else row["input"].get("research_en")
    return s1m.texts_en(row["input"]["market_line"], block, reading=reading, words=words)


def score_rows(score, rows: list[dict], reading: str = READING, *,
               words: int = s1m.EN_WORDS) -> dict:
    """每场三份概率：`full`（全部段，对数几率上取平均）、`first`（只读第一段）、`mask`（只有市场行）。"""
    plan = {r["id"]: (texts(r, reading, words=words), texts(r, reading, masked=True, words=words))
            for r in rows}
    unique = sorted({t for full, mask in plan.values() for t in full + mask})
    probs = dict(zip(unique, score(unique), strict=True))
    out = {}
    for rid, (full, mask) in plan.items():
        types = probs[mask[0]].keys()
        out[rid] = {"full": {t: s1m.combine([probs[x][t] for x in full]) for t in types},
                    "first": {t: probs[full[0]][t] for t in types},
                    "mask": {t: probs[mask[0]][t] for t in types}}
    return out


def score_mask(score, rows: list[dict]) -> dict:
    """只读市场行的概率，三份填成同一份——用来比两批打底之后「只看价」读得怎么样。"""
    plan = {r["id"]: texts(r, masked=True)[0] for r in rows}
    unique = sorted(set(plan.values()))
    probs = dict(zip(unique, score(unique), strict=True))
    return {rid: {k: probs[body] for k in ("full", "first", "mask")} for rid, body in plan.items()}


def answers(row: dict) -> dict:
    return s1m.answers28(row["post"]["labels"], hot=r3.is_hot(row), schema=SCHEMA)


def label28(row: dict, type_id: str) -> bool | None:
    if type_id in s1m.HOT_ONLY_28 and not r3.is_hot(row):
        return None
    return row["post"]["labels"].get(type_id)


# ---------- 训练 ----------

def _examples(rows: list[dict], *, masked: bool) -> list:
    from gliner2.training import Classification, InputExample

    out = []
    for row in rows:
        tasks = [Classification(task=task, labels=list(SCHEMA["task_labels"][task]),
                                true_label=answer) for task, answer in answers(row).items()]
        if tasks:
            out.extend(InputExample(text=body, classifications=tasks)
                       for body in texts(row, masked=masked))
    random.Random(SEED).shuffle(out)
    return out


def _continued(adapter_dir: Path):
    """底座 + 打底得到的适配器权重（可继续训练）。先按同一套配置建一个空适配器，再把存下来的权重
    装进去，并核对每个权重都装上了——训练库保存适配器时会把模块名缩写，直接重新加载过不了它自己的
    「接着练」校验。"""
    from peft.utils import set_peft_model_state_dict
    from safetensors.torch import load_file

    base = _plain_base()
    for param in base.parameters():
        param.requires_grad = False
    model = base.apply_lora(r=r3.HP["lora_r"], alpha=r3.HP["lora_alpha"],
                            dropout=r3.HP["lora_dropout"], targets=list(r3.HP["targets"]),
                            use_dora=False)
    state = load_file(str(adapter_dir / "adapter_model.safetensors"))
    result = set_peft_model_state_dict(model, state)
    lost = [k for k in result.missing_keys if "lora_" in k]
    if lost or result.unexpected_keys:
        raise SystemExit(f"打底的适配器没有装全：缺 {len(lost)} 个、"
                         f"多 {len(result.unexpected_keys)} 个")
    # 适配器配置里的模块名被 PEFT 缩成了后缀；训练库的校验要的是完整路径。两者指的是同一批模块
    # （下面逐个核对过），把配置里的写法换成完整路径，校验才认。
    from gliner2.training.lora_targets import _resolve_targets
    from peft.tuners.tuners_utils import BaseTunerLayer

    want = set(_resolve_targets(model.get_base_model(), list(r3.HP["targets"])))
    wrapped = {name for name, module in model.get_base_model().named_modules()
               if isinstance(module, BaseTunerLayer)}
    if wrapped != want or len(state) != 2 * len(want):
        raise SystemExit(f"适配器挂载的模块（{len(wrapped)}）与配置要求的（{len(want)}）不一致")
    model.peft_config["default"].target_modules = want
    print(f"接着练：装入打底的适配器权重 {len(state)} 个（{len(want)} 个模块）", flush=True)
    return model


_plain_base = r3.base_model


def _train(examples: list, out_dir: Path, args, *, epochs: int, start: Path | None):
    r3.examples = lambda _rows: examples
    r3.base_model = (lambda: _continued(start)) if start else _plain_base
    model, secs = r3.train([], out_dir, device=args.device, batch=args.batch, accum=args.accum,
                           checkpointing=args.checkpointing, epochs=epochs)
    return getattr(model, "get_base_model", lambda: model)(), secs


def _scorer(extractor, device: str):
    return s1m.scorer_for_schema(extractor, SCHEMA, device=device)


def cmd_pretrain(args) -> None:
    own, ext = load_rows(args.samples)
    k = args.stage
    parts = stages(pretrain_rows(own, ext))
    if k >= len(parts):
        raise SystemExit(f"只有 {len(parts)} 批（0 到 {len(parts) - 1}）")
    rows = parts[k][:args.limit * 4 if args.limit else None]
    out_dir = stage_dir(args.work, k)
    path = out_dir.with_suffix(".json")
    if path.exists():
        doc = json.loads(path.read_text(encoding="utf-8"))
        if "mask_all" in doc or args.limit:
            print(f"打底第 {k} 批已做过，跳过")
            return
        # 分批之前打的那一批没有存「只读市场行」的概率：从磁盘加载适配器补打一次，不重训
        from gliner2.training import lora

        extractor = _plain_base()
        lora.load_lora_adapter(extractor, out_dir / "final")
        doc["mask_all"] = score_mask(_scorer(extractor, args.device), fit_rows(own, held=None))
        path.write_text(json.dumps(doc), encoding="utf-8")
        print(f"打底第 {k} 批已做过；补打 {len(doc['mask_all'])} 场深研场只读市场行的概率")
        return
    start = stage_dir(args.work, k - 1) / "final" if k else None
    if k and not stage_dir(args.work, k - 1).with_suffix(".json").exists():
        raise SystemExit(f"上一批（第 {k - 1} 批）还没有通过检查，不能接着练")
    built = _examples(rows, masked=True)
    print(f"打底第 {k} 批（共 {len(parts)} 批）：外部场 {len(rows)} 场"
          f"（早于 {min(r['day'] for r in own)}），{len(built)} 段", flush=True)
    extractor, secs = _train(built, out_dir, args, epochs=PRETRAIN_EPOCHS, start=start)
    score = _scorer(extractor, args.device)
    fit = fit_rows(own, held=None)
    preds = score_rows(score, fit[:args.limit or 150])
    if not args.limit and collapsed(preds):
        raise SystemExit(f"打底第 {k} 批之后模型塌了（对所有场给同样的概率），不往下做；"
                         f"上一批的适配器还在。")
    mask = score_mask(score, fit[:args.limit or None])
    path.write_text(json.dumps({"stage": k, "stages": len(parts), "rows": len(rows),
                                "seconds": round(secs), "base": r3.current_base(),
                                "epochs": PRETRAIN_EPOCHS, "batch": args.batch,
                                "accum": args.accum, "preds": preds, "mask_all": mask}),
                    encoding="utf-8")
    print(f"打底第 {k} 批完成：{len(rows)} 场 {secs / 60:.1f} 分钟；抽 {len(preds)} 场深研场"
          f"打分核对，没有塌；另给 {len(mask)} 场深研场只读市场行的概率", flush=True)


def cmd_cv(args) -> None:
    own, _ = load_rows(args.samples)
    path = args.work / f"oof-fold{args.fold}.json"
    if path.exists():
        print(f"第 {args.fold} 折已有，跳过")
        return
    fit = fit_rows(own, held=args.fold)[:args.limit or None]
    held = [r for r in own if r["fold"] == args.fold
            and r["input"].get("research_en")][:args.limit or None]
    built = _examples(fit, masked=False)
    print(f"第 {args.fold} 折：深研 {len(fit)} 场 → {len(built)} 段", flush=True)
    epochs = args.tune_epochs or TUNE_EPOCHS
    extractor, secs = _train(built, args.work / f"fold{args.fold}", args, epochs=epochs,
                             start=tune_start(args.work, args.stage, scratch=args.scratch))
    preds = score_rows(_scorer(extractor, args.device), held)
    if not args.limit and collapsed(preds):
        raise SystemExit(f"第 {args.fold} 折训练后模型塌了（对所有场给同样的概率），不落盘。")
    path.write_text(json.dumps({"fold": args.fold, "reading": READING, "base": r3.current_base(),
                                "pretrain_stage": None if args.scratch else args.stage,
                                "train_own": len(fit), "segments": len(built),
                                "seconds": round(secs), "hp": r3.HP, "epochs": epochs,
                                "batch": args.batch, "accum": args.accum, "preds": preds}),
                    encoding="utf-8")
    print(f"第 {args.fold} 折：{secs / 60:.1f} 分钟，预测 {len(preds)} 场", flush=True)


# ---------- 读数 ----------

def baselines28(rows: list[dict], cache_path: Path | None) -> dict:
    """每行 28 类的市场隐含概率（只用胜平负价；半场→全场一轴没有，记 None）。算一次存下来。"""
    cache = (json.loads(cache_path.read_text(encoding="utf-8"))
             if cache_path and cache_path.exists() else {})
    fresh = 0
    for row in rows:
        if row["id"] not in cache:
            cache[row["id"]] = mt.implied(row["input"]["market"]["fair"])
            fresh += 1
    if cache_path and fresh:
        cache_path.write_text(json.dumps(cache), encoding="utf-8")
    return cache


def _oof_fit(x: np.ndarray, y: np.ndarray, folds: np.ndarray) -> np.ndarray:
    """按折拟合的再校准（没有列就是只报训练折的出现率），返回折外预测。"""
    out, ones = np.zeros(len(y)), np.ones(len(y))
    for k in sorted(set(folds.tolist())):
        h = folds == k
        if x.shape[1]:
            out[h] = r1.predict(r1.fit_logistic(x[~h], y[~h], ones[~h], l2=r3.STACK_L2), x[h])
        else:
            out[h] = y[~h].mean()
    return out


def evaluate_type(rows: list[dict], base_cache: dict, preds: dict, type_id: str) -> dict | None:
    """一个类型的读数。有市场隐含概率的类：合成（市场 + 模型）对市场再校准；没有的类：模型自己
    再校准对「只报出现率」。另给模型内的两组对照：全部段对只有市场行、全部段对只读第一段。"""
    keep = [r for r in rows if label28(r, type_id) is not None and r["id"] in preds]
    y = np.array([float(label28(r, type_id)) for r in keep])
    if len(keep) < 30 or y.sum() < 5 or y.sum() > len(y) - 5:
        return None
    folds = np.array([r["fold"] for r in keep])
    days = [r["day"] for r in keep]
    logit = {k: np.array([[r1._logit(preds[r["id"]][k][type_id])] for r in keep])
             for k in ("full", "first", "mask")}
    base = [base_cache[r["id"]].get(type_id) for r in keep]
    has_market = all(b is not None for b in base)
    ones = np.ones(len(y))
    if has_market:
        xb = np.array([[r1._logit(b)] for b in base])
        ref = r1._row_loss(_oof_fit(xb, y, folds), y)
        x = np.hstack([xb, logit["full"]])
        beta = r1.fit_logistic(x, y, ones, l2=r3.STACK_L2)
        coef = {"a": float(beta[0]), "b": float(beta[1]), "c": float(beta[2])}
    else:
        ref = r1._row_loss(_oof_fit(np.zeros((len(y), 0)), y, folds), y)
        x = logit["full"]
        beta = r1.fit_logistic(x, y, ones, l2=r3.STACK_L2)
        coef = {"a": float(beta[0]), "b": None, "c": float(beta[1])}
    final = r1._row_loss(_oof_fit(x, y, folds), y)
    alone = {k: r1._row_loss(_oof_fit(v, y, folds), y) for k, v in logit.items()}
    return {"n": len(keep), "rate": float(y.mean()), "has_market": has_market,
            "ref": float(ref.mean()), "final": float(final.mean()),
            "final_vs_ref": r1.cluster_ci(final - ref, days),
            "full_vs_mask": r1.cluster_ci(alone["full"] - alone["mask"], days),
            "full_vs_first": r1.cluster_ci(alone["full"] - alone["first"], days),
            "mask_vs_ref": r1.cluster_ci(alone["mask"] - ref, days), "coef": coef,
            "_diff": (final - ref).tolist(), "_days": days}


def evaluate(rows: list[dict], base_cache: dict, preds: dict) -> dict:
    out = {t: evaluate_type(rows, base_cache, preds, t) for t in SCHEMA["type_of"]}
    diffs = [d for t in STAR if out[t] for d in out[t]["_diff"]]
    days = [d for t in STAR if out[t] for d in out[t]["_days"]]
    pooled = {"n_rows": len(diffs), "final_vs_ref": r1.cluster_ci(np.array(diffs), days)}
    for item in out.values():
        if item:
            item.pop("_diff")
            item.pop("_days")
    out["_pooled_star"] = pooled
    return out


def compare(rows: list[dict], base_cache: dict, preds_a: dict, preds_b: dict) -> dict:
    """两套预测在同一批场上的成对比较：每类「b 的终值损失 − a 的终值损失」（负数＝b 更好），
    再把带追问的五类合并。只比两边都打过分的场；终值的算法与 `evaluate_type` 相同。"""
    both = set(preds_a) & set(preds_b)
    a = {i: preds_a[i] for i in both}
    b = {i: preds_b[i] for i in both}
    out, diffs, days = {}, [], []
    for t in SCHEMA["type_of"]:
        ra, rb = evaluate_type(rows, base_cache, a, t), evaluate_type(rows, base_cache, b, t)
        if not ra or not rb:
            continue
        d = np.array(rb["_diff"]) - np.array(ra["_diff"])
        out[t] = {"n": ra["n"], "has_market": ra["has_market"],
                  "a_vs_ref": ra["final_vs_ref"], "b_vs_ref": rb["final_vs_ref"],
                  "b_vs_a": r1.cluster_ci(d, ra["_days"])}
        if t in STAR:
            diffs.extend(d.tolist())
            days.extend(ra["_days"])
    out["_pooled_star"] = {"n_rows": len(diffs),
                           "b_vs_a": r1.cluster_ci(np.array(diffs), days) if diffs else None}
    return out


def cmd_compare(args) -> None:
    """`--other` 给另一个工作目录：比两边的折外预测；不给就比本目录里第 `--stage` 批打底与
    第 0 批打底之后「只读市场行」的概率。前者是 a，后者是 b。"""
    own, _ = load_rows(args.samples)
    base_cache = baselines28(own, args.cache)
    if args.other:
        a, b = _oof(args.other), _oof(args.work)
        title = f"折外预测：{args.work.name}（b）对 {args.other}（a）"
    else:
        a, b = (json.loads(stage_dir(args.work, k).with_suffix(".json").read_text())["mask_all"]
                for k in (0, args.stage))
        title = f"打底之后只读市场行：第 {args.stage} 批（b）对第 0 批（a）"
    report = compare(own, base_cache, a, b)
    names = {t.id: t.name for t in mt.TYPES}
    print(f"\n【{title}】{len(set(a) & set(b))} 场；对数损失差，负数＝b 更好")
    print("类型 | n | 对照 | a − 对照 | b − 对照 | b − a")
    for t in SCHEMA["type_of"]:
        r = report.get(t)
        if not r:
            continue
        ref = "市场再校准" if r["has_market"] else "出现率"
        star = " ★" if t in STAR else ""
        print(f"{names[t]}{star} | {r['n']} | {ref} | {_ci(r['a_vs_ref'])} | "
              f"{_ci(r['b_vs_ref'])} | {_ci(r['b_vs_a'])}")
    pooled = report["_pooled_star"]
    print(f"带追问的五类合并（{pooled['n_rows']} 个「场 × 类型」）：b − a = "
          f"{_ci(pooled['b_vs_a'])}")
    if args.out:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


def _ci(v) -> str:
    return f"{v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]"


def print_report(report: dict, title: str) -> None:
    names = {t.id: t.name for t in mt.TYPES}
    print(title)
    print("类型 | n | 出现率 | 对照 | 终值 − 对照 | 模型内：全文 − 只有市场行 | 全文 − 只读第一段")
    for t in SCHEMA["type_of"]:
        r = report.get(t)
        if not r:
            print(f"{names[t]} | 样本或正例太少，不报")
            continue
        ref = "市场再校准" if r["has_market"] else "出现率"
        star = " ★" if t in STAR else ""
        print(f"{names[t]}{star} | {r['n']} | {r['rate']:.1%} | {ref} | {_ci(r['final_vs_ref'])} | "
              f"{_ci(r['full_vs_mask'])} | {_ci(r['full_vs_first'])}")
    pooled = report["_pooled_star"]
    print(f"带追问的五类合并（{pooled['n_rows']} 个「场 × 类型」）：合成 − 市场再校准 = "
          f"{_ci(pooled['final_vs_ref'])}")


def _oof(work: Path) -> dict:
    out = {}
    for path in sorted(work.glob("oof-fold*.json")):
        out.update(json.loads(path.read_text(encoding="utf-8"))["preds"])
    return out


def cmd_evaluate(args) -> None:
    own, _ = load_rows(args.samples)
    base_cache = baselines28(own, args.cache)
    for tag, preds in (("打底之后、接着练之前（全部训练场，样本内，只作核对）",
                        json.loads((args.work / "pretrain.json").read_text())["preds"]
                        if (args.work / "pretrain.json").exists() and args.pretrain else None),
                       ("接着练之后（折外）", _oof(args.work))):
        if not preds:
            continue
        folds = sorted({r["fold"] for r in own if r["id"] in preds})
        report = evaluate(own, base_cache, preds)
        print_report(report, f"\n【{tag}】{len(preds)} 场、折 {folds}；对数损失，负数＝更好")
        if tag.startswith("接着练"):
            (args.work / "round4-report.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
            if args.out:
                path = args.out / s1m.MANIFEST
                manifest = json.loads(path.read_text(encoding="utf-8"))
                manifest["stack"] = {t: (report[t]["coef"] if report[t] else None)
                                     for t in SCHEMA["type_of"]}
                manifest["validation"] = {
                    t: ({k: report[t][k] for k in ("n", "rate", "has_market", "final_vs_ref",
                                                   "full_vs_mask")} if report[t] else None)
                    for t in SCHEMA["type_of"]}
                manifest["validation"]["_pooled_star"] = report["_pooled_star"]
                path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                                encoding="utf-8")
                print(f"合成系数已写入 {path}")


# ---------- 成品 ----------

def cmd_final(args) -> None:
    own, ext = load_rows(args.samples)
    fit = fit_rows(own, held=None)
    built = _examples(fit, masked=False)
    extractor, secs = _train(built, args.work / "final", args, epochs=TUNE_EPOCHS,
                             start=stage_dir(args.work, args.stage) / "final")
    args.out.mkdir(parents=True, exist_ok=True)
    files = r3.adopt_adapter(args.work / "final", args.out / s1m.ADAPTER)
    base = r3.current_base()
    used = [r for part in stages(pretrain_rows(own, ext))[:args.stage + 1] for r in part]
    ids = "\n".join(sorted(r["id"] for r in fit + used))
    manifest = {"version": VERSION if not args.stage else VERSION_STAGED, "status": "shadow",
                "pretrain_stages": args.stage + 1, "types_version": mt.VERSION,
                "base_model": base["repo"], "revision": base["revision"], "lang": "en",
                "schema": s1m.SCHEMA_28, "reading": READING, "words": s1m.EN_WORDS,
                "max_chunks": s1m.EN_MAX_CHUNKS, "text_cap": s1m.TEXT_CAP, "stack": None,
                "hp": r3.HP, "pretrain_epochs": PRETRAIN_EPOCHS, "tune_epochs": TUNE_EPOCHS,
                "batch": args.batch, "accum": args.accum, "train_own": len(fit),
                "pretrain_ext": len(used),
                "train_ids_sha": hashlib.sha256(ids.encode()).hexdigest(),
                "adapter_sha": {p.name: r3._sha(p) for p in files}, "trained_seconds": round(secs)}
    (args.out / s1m.MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    check = score_rows(_scorer(extractor, args.device), fit[:12])
    (args.out / "selfcheck.json").write_text(json.dumps(check), encoding="utf-8")
    print(f"最终模型：深研 {len(fit)} 场（打底用过外部场 {len(used)} 场），{secs / 60:.1f} 分钟 "
          f"→ {args.out}")


def cmd_selfcheck(args) -> None:
    """从磁盘重新加载（每日打分走的同一条路），和训练刚结束时的打分逐项比对。"""
    own, _ = load_rows(args.samples)
    rows = fit_rows(own, held=None)[:12]
    want = json.loads((args.out / "selfcheck.json").read_text(encoding="utf-8"))
    got = score_rows(s1m.load_scorer(args.out, device=args.device), rows)
    worst = max(abs(got[i][k][t] - want[i][k][t])
                for i in want for k in want[i] for t in want[i][k])
    print(f"自检 {len(want)} 场 × 28 类 × 3 份：最大偏差 {worst:.2e}")
    if worst > 1e-3:
        raise SystemExit("从磁盘加载的模型与训练结束时不一致")


# ---------- 测试月 ----------

def _test_rows(samples: Path) -> list[dict]:
    with open(samples, encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    return [r for r in rows if r["split"] == "test" and r["source"] == "own"
            and r["input"].get("research_en")]


def cmd_freeze(args) -> None:
    freeze, record = freeze_paths(args.test_month)
    if record.exists():
        raise SystemExit("第四轮已经读过测试月，不能再改冻结文件。")
    manifest_path = args.out / s1m.MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not manifest.get("stack"):
        raise SystemExit("清单里还没有合成系数（先跑 evaluate --out）。")
    own, _ = load_rows(args.samples)
    base_cache = baselines28(own, args.cache)
    recal, rate = {}, {}
    for t in SCHEMA["type_of"]:
        keep = [r for r in own if label28(r, t) is not None]
        y = np.array([float(label28(r, t)) for r in keep])
        rate[t] = float(y.mean()) if len(y) else None
        base = [base_cache[r["id"]].get(t) for r in keep]
        if keep and all(b is not None for b in base):
            xb = np.array([[r1._logit(b)] for b in base])
            recal[t] = r1.fit_logistic(xb, y, np.ones(len(y)), l2=r3.STACK_L2).tolist()
    files = sorted(p for p in (args.out / s1m.ADAPTER).rglob("*") if p.is_file())
    with open(args.samples, encoding="utf-8") as handle:
        test_ids = sorted(json.loads(line)["id"] for line in handle
                          if '"split": "test"' in line and '"source": "own"' in line)
    doc = {"frozen_at": datetime.now(BJ).isoformat(timespec="seconds"),
           "samples_sha": r3._sha(args.samples), "types_version": mt.VERSION,
           "test_month": args.test_month, "second_read": args.test_month == TEST_MONTH,
           **({"second_read_consent": "Jun 2026-11-24「英文模型测试月还是 11 月」"}
              if args.test_month == TEST_MONTH else {}),
           "test_ids": test_ids, "model_dir": str(args.out),
           "model_manifest_sha": r3._sha(manifest_path),
           "adapter_sha": {p.name: r3._sha(p) for p in files},
           "primary": primary_for(args.test_month), "recal": recal, "train_rate": rate,
           "stack": manifest["stack"]}
    freeze.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已冻结 → {freeze}：测试月 {args.test_month}，测试集深研 {len(test_ids)} 场")


def read_test(rows: list[dict], preds: dict, base: dict, doc: dict) -> dict:
    """测试月的读数，全部用冻结文件里的系数，不在测试集上拟合任何东西。每类给终值对对照，
    另给模型内两组对照（模型原始概率的对数损失，不再校准）：全文对只有市场行、全文对只读第一段。
    主读数只合并带追问的五类。"""
    result, diffs, days = {}, [], []
    for t in SCHEMA["type_of"]:
        keep = [r for r in rows if label28(r, t) is not None]
        coef = doc["stack"].get(t)
        if len(keep) < 20 or not coef:
            continue
        y = np.array([float(label28(r, t)) for r in keep])
        d = [r["day"] for r in keep]
        final = np.array([s1m.stack(base[r["id"]].get(t), preds[r["id"]]["full"][t], coef)
                          for r in keep], dtype=float)
        if t in doc["recal"]:
            xb = np.array([[r1._logit(base[r["id"]][t])] for r in keep])
            ref = r1.predict(np.array(doc["recal"][t]), xb)
        else:
            ref = np.full(len(y), doc["train_rate"][t])
        l_final, l_ref = r1._row_loss(final, y), r1._row_loss(ref, y)
        raw = {k: r1._row_loss(np.array([preds[r["id"]][k][t] for r in keep], dtype=float), y)
               for k in ("full", "first", "mask")}
        result[t] = {"n": len(keep), "rate": float(y.mean()), "has_market": t in doc["recal"],
                     "ref": float(l_ref.mean()), "final": float(l_final.mean()),
                     "final_vs_ref": r1.cluster_ci(l_final - l_ref, d),
                     "full_vs_mask": r1.cluster_ci(raw["full"] - raw["mask"], d),
                     "full_vs_first": r1.cluster_ci(raw["full"] - raw["first"], d)}
        if t in STAR:
            diffs.extend((l_final - l_ref).tolist())
            days.extend(d)
    return {"result": result, "n_rows": len(diffs),
            "primary_result": r1.cluster_ci(np.array(diffs), days)}


def cmd_test(args) -> None:
    freeze, default_record = freeze_paths(args.test_month)
    record = args.record or default_record
    if Path(record).exists():
        raise SystemExit(f"这份结果已经存在（{record}）；测试月不再读。")
    doc = json.loads(freeze.read_text(encoding="utf-8"))
    if doc.get("test_month", TEST_MONTH) != args.test_month:
        raise SystemExit("冻结文件的测试月与 --test-month 不一致。")
    model_dir = Path(doc["model_dir"])
    if r3._sha(model_dir / s1m.MANIFEST) != doc["model_manifest_sha"]:
        raise SystemExit("模型清单在冻结后改过，拒绝读测试集。")
    for name, want in doc["adapter_sha"].items():
        if r3._sha(model_dir / s1m.ADAPTER / name) != want:
            raise SystemExit(f"适配器文件 {name} 在冻结后改过，拒绝读测试集。")
    if args.rehearse:
        if not args.record:
            raise SystemExit("演练必须用 --record 指定另一个结果文件。")
        rows = fit_rows(load_rows(args.samples)[0], held=None)[:args.rehearse]
    else:
        if r3._sha(args.samples) != doc["samples_sha"]:
            raise SystemExit("样本表与冻结时不是同一份，拒绝读测试集。")
        rows = _test_rows(args.samples)
    preds = score_rows(s1m.load_scorer(model_dir, device=args.device), rows)
    base = {r["id"]: mt.implied(r["input"]["market"]["fair"]) for r in rows}
    read = read_test(rows, preds, base, doc)
    result = read["result"]
    out = {"read_at": datetime.now(BJ).isoformat(timespec="seconds"),
           "rehearsal": bool(args.rehearse),
           "freeze_sha": r3._sha(freeze), "primary": doc["primary"], "n_matches": len(rows),
           "primary_result": read["primary_result"], "n_rows": read["n_rows"],
           "result": result}
    Path(record).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    names = {t.id: t.name for t in mt.TYPES}
    print(f"主读数（{len(rows)} 场、{read['n_rows']} 个「场 × 类型」）：合成 − 市场再校准 = "
          f"{_ci(out['primary_result'])}")
    print("类型 | n | 出现率 | 对照 | 对照的损失 | 终值的损失 | 终值 − 对照 | "
          "模型内：全文 − 只有市场行 | 全文 − 只读第一段")
    for t, r in result.items():
        ref = "市场再校准" if r["has_market"] else "出现率"
        star = " ★" if t in STAR else ""
        print(f"{names[t]}{star} | {r['n']} | {r['rate']:.1%} | {ref} | {r['ref']:.4f} | "
              f"{r['final']:.4f} | {_ci(r['final_vs_ref'])} | {_ci(r['full_vs_mask'])} | "
              f"{_ci(r['full_vs_first'])}")
    print(f"结果 → {record}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("pretrain", "cv", "evaluate", "final", "selfcheck", "freeze",
                                    "test", "compare"))
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--fold", type=int)
    ap.add_argument("--stage", type=int, default=0,
                    help="pretrain：打第几批；cv / final：从第几批打底的适配器接着练")
    ap.add_argument("--other", type=Path, help="compare：另一个工作目录（作 a）")
    ap.add_argument("--scratch", action="store_true", help="cv：不打底，从底座起只用深研场练")
    ap.add_argument("--tune-epochs", type=int, default=0, help="cv：深研场过几遍（默认 1）")
    ap.add_argument("--device", default="mps", choices=("mps", "cpu"))
    ap.add_argument("--batch", type=int)
    ap.add_argument("--accum", type=int)
    ap.add_argument("--checkpointing", action="store_true")
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--pretrain", action="store_true", help="evaluate：同时报打底之后的核对读数")
    ap.add_argument("--rehearse", type=int, default=0, help="test：用训练段 N 场冒充测试集")
    ap.add_argument("--record", type=Path, help="test：结果写到哪里（演练时必须给）")
    ap.add_argument("--test-month", default=TEST_MONTH,
                    help="freeze / test：测试月（默认 2026-11，沿用原文件名；月度滚动时给新月份）")
    ap.add_argument("--limit", type=int, default=0,
                    help="试跑：只取前 N 场（打底取 4N 场），用来验管线，不出读数")
    args = ap.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    r3.use(BASE)
    r3.HP.update(LR)
    {"pretrain": cmd_pretrain, "cv": cmd_cv, "evaluate": cmd_evaluate, "final": cmd_final,
     "selfcheck": cmd_selfcheck, "freeze": cmd_freeze, "test": cmd_test,
     "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    main()
