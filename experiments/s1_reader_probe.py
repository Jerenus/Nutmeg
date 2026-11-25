#!/usr/bin/env python
"""读者 B 本地版探针（2026-11-25，Jun 问「接入替换原本 haiku 的场景之前，模型有没有效」）。

系统里用 haiku 的只有一处：读者 B（`nutmeg/decision/rubric_reader.py`）——读分析员写下的证据，答固定
问题表，与分析员的答案算两读一致性。第四轮的模型答的是另一套题（28 类比赛类型），顶替不了它。这个
探针量的是：同一个英文底座，换成问题表里的题来学，在没见过的场上能不能答对。

  输入   与第四轮相同：一行英文市场摘要 + 英文研究文字，分段读（`s1_round4.score_rows`）。
  题目   问题表里答案是封闭选项、训练段里答案够多的 9 道（`TASKS`）。答案来自研究里分析员自己的
         作答；早期研究没有问题表的，用读者 B（haiku）的侧车答案（`answers_src`）。
  训练   只用训练段深研场；留出一折验，其余各折训练。从底座起训，不用外部场打底（外部场没有文字）。
  读数   每题：与已有答案的一致率、Cohen's kappa（按比赛日整簇重抽的 95% 区间）、只猜最多的那个
         选项能有多少；另给「只读市场行」的同一组数——读文字得到的一致性要明显高过它，才说明是读出来的。
  标尺   `benchmark`：同一批场上 haiku 与分析员的一致性（两边都答了的题），本地模型要够得着它。

答案都是赛前写下的输入，不是赛果；测试月一行不读。

子命令：cv（`--fold K`，每折一个进程）、evaluate、benchmark。
用法：uv run --with "gliner2[train]==2.2.0" python experiments/s1_reader_probe.py cv \\
        --samples … --work … --fold 0 --batch 1 --accum 8 --checkpointing
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
from collections import Counter
from pathlib import Path

import numpy as np

_R4 = importlib.util.spec_from_file_location("s1_round4", Path(__file__).with_name("s1_round4.py"))
r4 = importlib.util.module_from_spec(_R4)
_R4.loader.exec_module(r4)
r3 = r4.r3

TASKS: dict[str, tuple[str, tuple[str, ...]]] = {
    "S_anchor_side": ("which_side_is_clearly_stronger", ("home", "away", "none")),
    "S_spine_intact": ("stronger_side_spine_is_intact", ("yes", "no")),
    "S_underdog_path": ("underdog_has_a_real_path_to_a_result", ("yes", "no")),
    "S_draw_mode": ("low_scoring_draw_is_a_likely_mode", ("yes", "no")),
    "F_absence_home": ("home_key_player_absence_is_confirmed", ("yes", "no")),
    "F_absence_away": ("away_key_player_absence_is_confirmed", ("yes", "no")),
    "F_suspension": ("which_side_has_a_confirmed_suspension", ("home", "away", "both", "none")),
    "F_goalkeeper": ("which_side_changes_its_starting_goalkeeper", ("home", "away", "none")),
    "O_other_event": ("which_side_has_another_confirmed_setback", ("home", "away", "none")),
}
"""问题表的题号 → （给模型看的英文题目，选项）。弃权、unknown、写成概率的答案不当训练目标。
2026-11-25 看任何读数之前写死。"""
MIN_N = 30
SEED = 42


def answers(row: dict) -> dict:
    """这一场可以当训练目标的答案：题目 → 选项。"""
    given = (row["input"].get("research") or {}).get("answers") or {}
    return {task: given[item] for item, (task, labels) in TASKS.items()
            if given.get(item) in labels}


def spec() -> dict:
    """给 `s1_model.scorer_for_schema` 的题目表；每个「题号=选项」一个分数。"""
    return {"task_labels": {task: list(labels) for task, labels in TASKS.values()},
            "type_of": {f"{item}={label}": (task, label)
                        for item, (task, labels) in TASKS.items() for label in labels},
            "activation": "sigmoid"}


def choose(probs: dict, item: str) -> str:
    return max(TASKS[item][1], key=lambda label: probs[f"{item}={label}"])


def kappa(a: list, b: list) -> float | None:
    """Cohen's kappa；一边只给一种答案时按定义是 0。"""
    if not a:
        return None
    n = len(a)
    agree = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb.get(k, 0) for k in ca) / n ** 2
    return (agree - expected) / (1 - expected) if expected < 1 else 0.0


def _kappa_ci(truth: list, said: list, days: list, *, n_boot: int = 1000) -> list:
    rng = np.random.default_rng(SEED)
    days_a = np.asarray(days)
    index = {d: np.where(days_a == d)[0] for d in sorted(set(days))}
    keys = list(index)
    draws = []
    for _ in range(n_boot):
        pick = np.concatenate([index[keys[i]] for i in rng.integers(0, len(keys), len(keys))])
        draws.append(kappa([truth[i] for i in pick], [said[i] for i in pick]))
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return [kappa(truth, said), float(lo), float(hi)]


def _one(truth: list, said: list, days: list) -> dict:
    return {"n": len(truth), "agree": sum(x == y for x, y in zip(truth, said, strict=True))
            / len(truth), "kappa": _kappa_ci(truth, said, days)}


def readout(rows: list[dict], preds: dict) -> dict:
    """每题：n、只猜最多的选项的一致率、读全文与只读市场行各自的一致率和 kappa；再按答案是谁给的
    （分析员 / 读者 B）分开报读全文的一致性。答案不足 `MIN_N` 条的题不报。"""
    out = {}
    for item, (task, _) in TASKS.items():
        keep = [r for r in rows if r["id"] in preds and task in answers(r)]
        if len(keep) < MIN_N:
            continue
        truth = [answers(r)[task] for r in keep]
        days = [r["day"] for r in keep]
        said = {k: [choose(preds[r["id"]][k], item) for r in keep] for k in ("full", "mask")}
        by_src = {}
        for src in ("analyst", "reader"):
            idx = [i for i, r in enumerate(keep)
                   if r["input"]["research"].get("answers_src") == src]
            if idx:
                by_src[src] = {"n": len(idx), "agree": sum(truth[i] == said["full"][i]
                                                         for i in idx) / len(idx),
                               "kappa": kappa([truth[i] for i in idx],
                                              [said["full"][i] for i in idx])}
        out[item] = {"n": len(keep), "majority": max(Counter(truth).values()) / len(keep),
                     "full": _one(truth, said["full"], days),
                     "mask": _one(truth, said["mask"], days), "by_src": by_src}
    return out


# ---------- 训练 ----------

def _examples(rows: list[dict]) -> list:
    from gliner2.training import Classification, InputExample

    out = []
    for row in rows:
        given = answers(row)
        tasks = [Classification(task=task, labels=list(labels), true_label=given[task])
                 for task, labels in TASKS.values() if task in given]
        if tasks:
            out.extend(InputExample(text=body, classifications=tasks) for body in r4.texts(row))
    random.Random(SEED).shuffle(out)
    return out


def cmd_cv(args) -> None:
    from nutmeg.decision import s1_model as s1m

    own, _ = r4.load_rows(args.samples)
    path = args.work / f"reader-fold{args.fold}.json"
    if path.exists():
        print(f"第 {args.fold} 折已有，跳过")
        return
    fit = r4.fit_rows(own, held=args.fold)[:args.limit or None]
    held = [r for r in own if r["fold"] == args.fold
            and r["input"].get("research_en")][:args.limit or None]
    built = _examples(fit)
    print(f"读者探针第 {args.fold} 折：深研 {len(fit)} 场 → {len(built)} 段；留出 {len(held)} 场",
          flush=True)
    extractor, secs = r4._train(built, args.work / f"reader{args.fold}", args,
                                epochs=r4.TUNE_EPOCHS, start=None)
    preds = r4.score_rows(s1m.scorer_for_schema(extractor, spec(), device=args.device), held)
    if not args.limit and r4.collapsed(preds):
        raise SystemExit(f"第 {args.fold} 折训练后模型塌了，不落盘。")
    path.write_text(json.dumps({"fold": args.fold, "base": r3.current_base(),
                                "train_own": len(fit), "segments": len(built),
                                "seconds": round(secs), "hp": r3.HP,
                                "tasks": {k: list(v) for k, v in TASKS.items()},
                                "preds": preds}), encoding="utf-8")
    print(f"读者探针第 {args.fold} 折：{secs / 60:.1f} 分钟，预测 {len(preds)} 场", flush=True)


# ---------- 读数 ----------

def _held(work: Path) -> dict:
    out = {}
    for path in sorted(work.glob("reader-fold*.json")):
        out.update(json.loads(path.read_text(encoding="utf-8"))["preds"])
    return out


def _ci(v) -> str:
    return f"{v[0]:+.2f} [{v[1]:+.2f}, {v[2]:+.2f}]"


def cmd_evaluate(args) -> None:
    own, _ = r4.load_rows(args.samples)
    preds = _held(args.work)
    report = readout(own, preds)
    print(f"\n【读者 B 本地版探针】留出 {len(preds)} 场；与已有答案的一致性")
    print("题 | n | 只猜最多的选项 | 读全文：一致率 | kappa [95%] | 只读市场行：一致率 | "
          "kappa [95%] | 答案出自分析员的场 | 答案出自 haiku 的场")
    for item, r in report.items():
        src = []
        for who in ("analyst", "reader"):
            got = r["by_src"].get(who)
            src.append(f"{got['agree']:.0%}（n={got['n']}，κ {got['kappa']:+.2f}）" if got else "—")
        print(f"{item} | {r['n']} | {r['majority']:.0%} | {r['full']['agree']:.0%} | "
              f"{_ci(r['full']['kappa'])} | {r['mask']['agree']:.0%} | {_ci(r['mask']['kappa'])} | "
              f"{src[0]} | {src[1]}")
    (args.work / "reader-probe-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


def cmd_benchmark(args) -> None:
    """标尺：训练段里分析员自己答过、同时有读者 B（haiku）侧车的场，两边都没弃权的题上的一致性。"""
    from nutmeg.decision.rubric_reader import sidecar_path

    own, _ = r4.load_rows(args.samples)
    src_of = {}
    with open(args.table, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if (row.get("research") or {}).get("src"):
                src_of[f"own|{row.get('key')}"] = row["research"]["src"]
    pairs: dict[str, list] = {item: [] for item in TASKS}
    files = 0
    for row in own:
        if args.fold and row["fold"] not in args.fold:
            continue
        path = Path(args.data_dir) / src_of.get(row["id"], "missing")
        side = sidecar_path(path)
        if not path.exists() or not side.exists():
            continue
        analyst = ((json.loads(path.read_text(encoding="utf-8")).get("rubric") or {})
                   .get("items") or {})
        reader = ((json.loads(side.read_text(encoding="utf-8")).get("b") or {}).get("items") or {})
        if not analyst or not reader:
            continue
        files += 1
        for item, (_, labels) in TASKS.items():
            a, b = analyst.get(item) or {}, reader.get(item) or {}
            if a.get("abstain") or b.get("abstain"):
                continue
            if a.get("answer") in labels and b.get("answer") in labels:
                pairs[item].append((a["answer"], b["answer"], row["day"]))
    print(f"\n【标尺：haiku 对分析员】{files} 场两边都有答案的研究")
    print("题 | 两边都答了的场数 | 一致率 | kappa [95%]")
    report = {}
    for item, got in pairs.items():
        if len(got) < MIN_N:
            print(f"{item} | {len(got)} | 太少，不报")
            continue
        a, b, days = (list(x) for x in zip(*got, strict=True))
        report[item] = _one(a, b, days)
        print(f"{item} | {len(got)} | {report[item]['agree']:.0%} | {_ci(report[item]['kappa'])}")
    if args.out:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("cv", "evaluate", "benchmark"))
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--fold", type=int, nargs="*")
    ap.add_argument("--device", default="mps", choices=("mps", "cpu"))
    ap.add_argument("--batch", type=int)
    ap.add_argument("--accum", type=int)
    ap.add_argument("--checkpointing", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="试跑：只取前 N 场")
    ap.add_argument("--table", type=Path, default=Path("experiments/decision-samples-v1.jsonl"))
    ap.add_argument("--data-dir", type=Path, default=Path(".nutmeg-data"))
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.work:
        args.work.mkdir(parents=True, exist_ok=True)
    r3.use(r4.BASE)
    r3.HP.update(r4.LR)
    if args.cmd == "cv":
        if not args.fold or len(args.fold) != 1:
            raise SystemExit("cv 要给一个 --fold")
        args.fold = args.fold[0]
    {"cv": cmd_cv, "evaluate": cmd_evaluate, "benchmark": cmd_benchmark}[args.cmd](args)


if __name__ == "__main__":
    main()
