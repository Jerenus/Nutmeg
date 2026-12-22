#!/usr/bin/env python
"""系统一 A/B 试验（2026-12-21，Jun 12-21 定；证据 §24，读法在 §24.1 事前写死）。

GLiNER 第四轮配方不动（打底、学习率、分段），只把输出头换成两个决策目标、
输入块多一行结构化判断信号：
  A  热门（比例去水 ≥45%、高于平局）胜不胜；
  B  热门不胜时开平还是开负（只在热门没赢的场上出题）。
只用训练段（2026-11-30 及以前开球的场）；比赛日分组 5 折沿用样本表的 `fold`。

子命令（每步一个进程；已有产物自己跳过，被打断后重跑即可续）：
  signals   从 11-30 截断的决策样本表算每场的信号行（`--decision`），写 work/signals.json
  pretrain  外部场固定抽的 4,000 场只给市场行打底（两道新题，只在范围内的场上出题）
  cv        `--fold K --arm text|mask`：text＝市场行+信号行+深研全文；
            mask＝对照 3（接着练和打分都只给市场行）
  evaluate  主读数、副读数、四个对照、塌与过拟合 → work/report.json
用法：nice -n 10 uv run --with "gliner2[train]==2.2.0" python experiments/s1_ab_trial.py cv \\
        --samples … --work … --fold 0 --arm text
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
from datetime import datetime
from pathlib import Path

import numpy as np

from nutmeg.decision import s1_model as s1m
from nutmeg.decision.bj_time import BJ

_R4 = importlib.util.spec_from_file_location("s1_round4", Path(__file__).with_name("s1_round4.py"))
r4 = importlib.util.module_from_spec(_R4)
_R4.loader.exec_module(r4)
r3, r1 = r4.r3, r4.r1

CUTOFF = "2026-11-30"
SEED = r4.SEED
MILD = 0.45
SCHEMA_AB = {"task_labels": {"favourite_wins": ["yes", "no"],
                             "if_favourite_fails": ["draw", "underdog_wins"]},
             "type_of": {"A": ("favourite_wins", "yes"), "A_no": ("favourite_wins", "no"),
                         "B": ("if_favourite_fails", "draw"),
                         "B_dog": ("if_favourite_fails", "underdog_wins")},
             "activation": "sigmoid"}
INSAMPLE_N = 150
R4_OOF = Path(__file__).resolve().parents[1] / ".nutmeg-data/models/s1-t0-r4-en-2026-12/work"
DRAWS = ("dull_draw", "low_draw", "open_draw")


# ---------- 范围与答案 ----------

def fav_of(row: dict) -> str | None:
    """热门：比例去水主、客较大的一方，≥45% 且高于平局；不在范围 → None。"""
    fair = row["input"]["market"]["fair"]
    fav = "3" if fair["3"] >= fair["0"] else "0"
    return fav if fair[fav] >= MILD and fair[fav] > fair["1"] else None


def face_of(row: dict) -> str | None:
    ft = (row.get("post") or {}).get("ft")
    if not ft:
        return None
    h, a = int(ft[0]), int(ft[1])
    return "3" if h > a else "0" if h < a else "1"


def targets(row: dict) -> tuple[int | None, int | None]:
    """(A, B)：A＝热门胜；B＝热门没赢时是不是平（热门赢了 → None）。
    不在范围或没赛果 → (None, None)。"""
    fav, face = fav_of(row), face_of(row)
    if fav is None or face is None:
        return None, None
    if face == fav:
        return 1, None
    return 0, int(face == "1")


def market_cols(row: dict) -> tuple[float, float]:
    """修正去水的 A 列（热门价）与 B 列（平 /（平 + 弱方胜））。"""
    from nutmeg.decision.s1_situations import corrected

    fav = fav_of(row)
    c = corrected({f: float(row["input"]["market"]["fair"][f]) for f in ("3", "1", "0")})
    dog = "0" if fav == "3" else "3"
    return c[fav], c["1"] / (c["1"] + c[dog])


def load_rows(samples: Path) -> tuple[list[dict], list[dict]]:
    own, ext = r4.load_rows(samples)
    late = [r["id"] for r in own if r["day"] > CUTOFF]
    if late:
        raise SystemExit(f"样本表里有 {len(late)} 场深研场晚于 {CUTOFF}，拒绝（只用训练段）")
    return own, ext


# ---------- 信号行 ----------

def _yn(x, yes="yes", no="no") -> str:
    return "missing" if x is None else yes if x is True else no


def signal_line(s: dict | None, hole_fav: bool | None) -> str:
    """六项结构化判断信号 → 一行英文；缺的写 missing（`s` 为 None＝这场对不上信号，六项都缺）。"""
    if s is None:
        parts = ["hole on favourite: missing", "upset two-step: missing",
                 "core warnings lit: missing", "anchor integrity fail: missing",
                 "veto warnings 2+: missing", "favourite fatigue high: missing"]
        return "Signals: " + "; ".join(parts) + "."
    from nutmeg.decision.s1_hot import CORE

    if s.get("hole_gate3") is True:
        hole = "level 3"
    elif s.get("hole_gate2") is True:
        hole = "level 2" if s.get("hole_gate3") is False else "level 2 or 3 (level 3 missing)"
    elif hole_fav is True and s.get("hole_gate2") is False:
        hole = "level 1"
    elif hole_fav is False:
        hole = "not on favourite"
    elif hole_fav is True:
        hole = "on favourite, level missing"
    else:
        hole = "missing"
    lit = sum(1 for f in CORE if s.get(f) is True)
    unknown = sum(1 for f in CORE if s.get(f) is None)
    core = (f"{lit} of 4" if lit >= 3 or not unknown
            else f"missing ({lit} lit, {unknown} unknown)")
    parts = [f"hole on favourite: {hole}",
             f"upset two-step: {_yn(s.get('fatigue_two_step'))}",
             f"core warnings lit: {core}",
             f"anchor integrity fail: {_yn(s.get('anchor_fail'))}",
             f"veto warnings 2+: {_yn(s.get('warn2'))}",
             f"favourite fatigue high: {_yn(s.get('fav_fatigue_high'))}"]
    return "Signals: " + "; ".join(parts) + "."


def cmd_signals(args) -> None:
    """深研场 → 信号行。决策样本表必须只含 11-30 及以前的行（建表后先截断）。"""
    from nutmeg.decision import s1_situations as st
    from nutmeg.decision.s1_monthly import load_views

    with open(args.decision, encoding="utf-8") as fh:
        drows = [json.loads(line) for line in fh if line.strip()]
    late = [r for r in drows if ((r.get("kickoff") or r.get("date") or "")[:10] or "9") > CUTOFF]
    if late:
        raise SystemExit(f"决策样本表里有 {len(late)} 行晚于 {CUTOFF}，拒绝")
    views, index = load_views(args.decision, args.scores, data_dir=None)
    alt: dict[str, dict] = {}
    for r in drows:
        keys = {r["key"]}
        if r.get("jczq_code") and r.get("date"):
            keys.add(f"{r['date']}|{r['jczq_code']}")
        z = r.get("zucai")
        if isinstance(z, dict) and z.get("issue"):
            keys.add(f"z{z['issue']}-{int(z.get('no') or 0):02d}")
        for k in keys:
            alt.setdefault(k, r)
    by_key = {v.key: v for v in views}
    own, _ = load_rows(args.samples)
    out, stat = {}, {"own": len(own), "matched": 0, "in_scope": 0, "in_scope_matched": 0,
                     "fav_disagree": 0}
    for row in own:
        drow = alt.get(row["id"][4:])
        view = None
        if drow is not None:
            view = index.get(drow.get("match_id") or "") or by_key.get(drow["key"])
        s = hf = None
        if view is not None and view.research is not None:
            s, hf = st.situations(view), st._hole_fav(view)
            stat["matched"] += 1
        if fav_of(row) is not None:
            stat["in_scope"] += 1
            if s is not None:
                stat["in_scope_matched"] += 1
                if view.fav != fav_of(row):
                    stat["fav_disagree"] += 1
        out[row["id"]] = signal_line(s, hf)
    (args.work / "signals.json").write_text(json.dumps(out, ensure_ascii=False, indent=0),
                                            encoding="utf-8")
    (args.work / "signals-coverage.json").write_text(json.dumps(stat, indent=1), encoding="utf-8")
    print(json.dumps(stat, ensure_ascii=False))


# ---------- 文字与打分 ----------

def _signals(work: Path) -> dict:
    return json.loads((work / "signals.json").read_text(encoding="utf-8"))


def texts(row: dict, variant: str, sig: dict) -> list[str]:
    """`full`＝市场行+信号行+全部段；`mask`＝只有市场行；`sig`＝市场行+信号行（不读研究）。"""
    line = row["input"]["market_line"]
    if variant == "mask":
        return [line]
    head = f"{line}\n{sig.get(row['id']) or signal_line(None, None)}"
    if variant == "sig":
        return [head]
    return s1m.texts_en(head, row["input"].get("research_en"), reading=r4.READING)


def _norm(p: dict) -> tuple[float, float]:
    a = p["A"] / max(p["A"] + p["A_no"], 1e-9)
    b = p["B"] / max(p["B"] + p["B_dog"], 1e-9)
    return a, b


def score_rows(score, rows: list[dict], sig: dict, variants: tuple[str, ...]) -> dict:
    """每场每份分：A、B 两个概率（每道题两个选项相除归一；多段在对数几率上取平均）。
    `first`＝全文的第一段。"""
    plan = {}
    for r in rows:
        plan[r["id"]] = {v: texts(r, "full" if v == "first" else v, sig) for v in variants}
        if "first" in variants:
            plan[r["id"]]["first"] = plan[r["id"]]["first"][:1]
    unique = sorted({t for p in plan.values() for ts in p.values() for t in ts})
    probs = {t: _norm(p) for t, p in zip(unique, score(unique), strict=True)}
    out = {}
    for rid, p in plan.items():
        out[rid] = {v: {"A": s1m.combine([probs[t][0] for t in ts]),
                        "B": s1m.combine([probs[t][1] for t in ts])} for v, ts in p.items()}
    return out


def collapsed(preds: dict) -> bool:
    for v in next(iter(preds.values())):
        for k in ("A", "B"):
            if len({round(p[v][k], 4) for p in preds.values()}) < 10:
                return True
    return False


def _one(task: str) -> dict:
    """只含一道题的题目表（打分时 A、B 各自单独问，与训练时一题一例对应）。"""
    keys = [k for k, (t, _) in SCHEMA_AB["type_of"].items() if t == task]
    return {"task_labels": {task: SCHEMA_AB["task_labels"][task]},
            "type_of": {k: SCHEMA_AB["type_of"][k] for k in keys},
            "activation": SCHEMA_AB["activation"]}


def _scorer(extractor, device: str):
    """A、B 分两次问，每次题目表里只有一道题。
    2026-12-21 第一次打底发现：同一例里同时出两道题时，B 只在热门没赢的场上出现，「题目里有没有 B」
    就泄露了 A 的答案——模型学成「有 B 就答 no」，打分时两题都在，A 对每一场都是 0.00002。"""
    sa = s1m.scorer_for_schema(extractor, _one("favourite_wins"), device=device)
    sb = s1m.scorer_for_schema(extractor, _one("if_favourite_fails"), device=device)

    def score(batch: list[str]) -> list[dict]:
        return [{**a, **b} for a, b in zip(sa(batch), sb(batch), strict=True)]

    return score


# ---------- 训练 ----------

def examples(rows: list[dict], variant: str, sig: dict) -> list:
    """一题一例：A 在范围内的每一段都出；B 只在热门没赢的场上另出一例（与 A 不同例，免得
    「有没有 B 这道题」泄露 A 的答案）。"""
    from gliner2.training import Classification, InputExample

    out = []
    for row in rows:
        a, b = targets(row)
        if a is None:
            continue
        bodies = texts(row, variant, sig)
        task_a = Classification(task="favourite_wins", labels=["yes", "no"],
                                true_label="yes" if a else "no")
        out.extend(InputExample(text=body, classifications=[task_a]) for body in bodies)
        if b is not None:
            task_b = Classification(task="if_favourite_fails", labels=["draw", "underdog_wins"],
                                    true_label="draw" if b else "underdog_wins")
            out.extend(InputExample(text=body, classifications=[task_b]) for body in bodies)
    random.Random(SEED).shuffle(out)
    return out


def in_scope(rows: list[dict]) -> list[dict]:
    return [r for r in rows if targets(r)[0] is not None]


def cmd_pretrain(args) -> None:
    path = args.work / "pretrain.json"
    if path.exists():
        print("打底已做过，跳过")
        return
    own, ext = load_rows(args.samples)
    picked = r4.pick(r4.pretrain_rows(own, ext))[:args.limit * 4 if args.limit else None]
    rows = in_scope(picked)
    built = examples(rows, "mask", {})
    print(f"打底：外部场固定抽 {len(picked)} 场（早于 {min(r['day'] for r in own)}），"
          f"范围内 {len(rows)} 场 → {len(built)} 段", flush=True)
    extractor, secs = r4._train(built, args.work / "pretrain", args, epochs=r4.PRETRAIN_EPOCHS,
                                start=None)
    sig = _signals(args.work)
    check = in_scope([r for r in own if r["input"].get("research_en")])[:args.limit or 150]
    preds = score_rows(_scorer(extractor, args.device), check, sig, ("full", "mask"))
    if not args.limit and collapsed(preds):
        raise SystemExit("打底之后模型塌了（对所有场给同样的概率），不往下做。")
    path.write_text(json.dumps({"picked": len(picked), "rows": len(rows), "segments": len(built),
                                "seconds": round(secs), "base": r3.current_base(), "hp": r3.HP,
                                "preds": preds}), encoding="utf-8")
    print(f"打底完成：{len(rows)} 场 {secs / 60:.1f} 分钟；抽 {len(preds)} 场深研场核对，没有塌",
          flush=True)


def cmd_cv(args) -> None:
    path = args.work / f"oof-{args.arm}-fold{args.fold}.json"
    if path.exists():
        print(f"{args.arm} 第 {args.fold} 折已有，跳过")
        return
    own, _ = load_rows(args.samples)
    sig = _signals(args.work)
    have = [r for r in in_scope(own) if r["input"].get("research_en")]
    fit = [r for r in have if r["fold"] != args.fold][:args.limit or None]
    held = [r for r in have if r["fold"] == args.fold][:args.limit or None]
    variant = "full" if args.arm == "text" else "mask"
    built = examples(fit, variant, sig)
    print(f"{args.arm} 第 {args.fold} 折：深研 {len(fit)} 场 → {len(built)} 段；"
          f"留出 {len(held)} 场", flush=True)
    extractor, secs = r4._train(built, args.work / f"fold-{args.arm}{args.fold}", args,
                                epochs=r4.TUNE_EPOCHS, start=args.work / "pretrain" / "final")
    score = _scorer(extractor, args.device)
    variants = ("full", "first", "mask", "sig") if args.arm == "text" else ("mask",)
    preds = score_rows(score, held, sig, variants)
    if not args.limit and collapsed(preds):
        raise SystemExit(f"{args.arm} 第 {args.fold} 折训练后模型塌了，不落盘。")
    rng = random.Random(SEED + args.fold)
    ins_rows = sorted(rng.sample(fit, min(INSAMPLE_N, len(fit))), key=lambda r: r["id"])
    ins_rows = ins_rows[:args.limit or None]
    insample = score_rows(score, ins_rows, sig, ("full", "mask") if args.arm == "text"
                          else ("mask",))
    path.write_text(json.dumps({"fold": args.fold, "arm": args.arm, "base": r3.current_base(),
                                "train_own": len(fit), "segments": len(built),
                                "seconds": round(secs), "hp": r3.HP, "epochs": r4.TUNE_EPOCHS,
                                "batch": args.batch, "accum": args.accum, "preds": preds,
                                "insample": insample,
                                "written_at": datetime.now(BJ).isoformat(timespec="seconds")}),
                    encoding="utf-8")
    print(f"{args.arm} 第 {args.fold} 折：{secs / 60:.1f} 分钟，预测 {len(preds)} 场，"
          f"样本内 {len(insample)} 场", flush=True)


# ---------- 读数 ----------

def _lg(p) -> float:
    return r1._logit(p)


def _oof(work: Path, arm: str) -> tuple[dict, dict, dict]:
    preds, ins, meta = {}, {}, {}
    for k in range(5):
        p = work / f"oof-{arm}-fold{k}.json"
        if not p.exists():
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        preds.update(doc["preds"])
        ins[k] = doc["insample"]
        meta[k] = {key: doc[key] for key in ("train_own", "segments", "seconds")}
    return preds, ins, meta


def r4_cols(pr: dict, row: dict) -> tuple[float, float]:
    """现有 r4 折外预测（全文那份）折成 A/B（§24.1 对照 4 的口径）。"""
    full = pr["full"]
    pf = row["input"]["market"]["fair"][fav_of(row)]
    a = full["hot_win"] if pf >= 0.57 else full["mild_win"]
    d = sum(full[t] for t in DRAWS)
    return a, d / max(d + full["dog_win"], 1e-9)


def _ci(v) -> str:
    return f"{v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]"


def read_target(rows: list[dict], key: str, cols: dict[str, dict]) -> dict:
    """一个目标的全部读数。`cols`：名字 → {场 id: 概率}，
    含 market、full、first、mask、sig、ctl、r4。"""
    idx = 0 if key == "A" else 1
    keep = [r for r in rows if targets(r)[idx] is not None and r["id"] in cols["full"]]
    y = np.array([float(targets(r)[idx]) for r in keep])
    folds = np.array([r["fold"] for r in keep])
    days = [r["day"] for r in keep]
    ones = np.ones(len(y))

    def x(name, ids=None):
        return np.array([[_lg(cols[name][r["id"]])] for r in keep])

    xm = x("market")
    loss_mkt = r1._row_loss(np.array([cols["market"][r["id"]] for r in keep]), y)
    recal = r1._row_loss(r4._oof_fit(xm, y, folds), y)
    out = {"n": len(keep), "rate": float(y.mean()),
           "market_mean": float(np.mean([cols["market"][r["id"]] for r in keep])),
           "loss_market": float(loss_mkt.mean()), "loss_recal": float(recal.mean())}
    stacked = {}
    for name in ("full", "mask", "ctl", "sig"):
        if any(r["id"] not in cols.get(name, {}) for r in keep):
            continue
        stacked[name] = r1._row_loss(r4._oof_fit(np.hstack([xm, x(name)]), y, folds), y)
    final = stacked["full"]
    beta = r1.fit_logistic(np.hstack([xm, x("full")]), y, ones, l2=r3.STACK_L2)
    out["coef_full"] = {"a": float(beta[0]), "b": float(beta[1]), "c": float(beta[2])}
    out["loss_final"] = float(final.mean())
    out["primary"] = r1.cluster_ci(final - recal, days)
    out["final_vs_market"] = r1.cluster_ci(final - loss_mkt, days)
    out["recal_vs_market"] = r1.cluster_ci(recal - loss_mkt, days)
    alone = {k: r1._row_loss(r4._oof_fit(x(k), y, folds), y)
             for k in ("full", "first", "mask", "sig")}
    out["secondary"] = r1.cluster_ci(alone["full"] - alone["mask"], days)
    out["full_vs_first"] = r1.cluster_ci(alone["full"] - alone["first"], days)
    out["sig_vs_mask"] = r1.cluster_ci(alone["sig"] - alone["mask"], days)
    out["full_vs_sig"] = r1.cluster_ci(alone["full"] - alone["sig"], days)
    out["mask_vs_recal"] = r1.cluster_ci(alone["mask"] - recal, days)
    if "sig" in stacked:
        out["stack_sig_vs_recal"] = r1.cluster_ci(stacked["sig"] - recal, days)
    if "ctl" in stacked:
        out["ctl_vs_recal"] = r1.cluster_ci(stacked["ctl"] - recal, days)
        out["final_vs_ctl"] = r1.cluster_ci(final - stacked["ctl"], days)
        out["ctl_alone_vs_mask"] = r1.cluster_ci(
            r1._row_loss(r4._oof_fit(x("ctl"), y, folds), y) - alone["mask"], days)
    # 对照 4：只在 r4 也有折外预测的场上，同样按折合成
    sub = np.array([r["id"] in cols["r4"] for r in keep])
    if sub.sum() >= 30:
        ks = [r for r, s in zip(keep, sub, strict=True) if s]
        ys, fs, ds = y[sub], folds[sub], [r["day"] for r in ks]
        xm_s = xm[sub]
        x4 = np.array([[_lg(cols["r4"][r["id"]])] for r in ks])
        l_r4 = r1._row_loss(r4._oof_fit(np.hstack([xm_s, x4]), ys, fs), ys)
        l_new = r1._row_loss(r4._oof_fit(np.hstack([xm_s, x("full")[sub]]), ys, fs), ys)
        l_rec = r1._row_loss(r4._oof_fit(xm_s, ys, fs), ys)
        out["r4"] = {"n": int(sub.sum()), "r4_vs_recal": r1.cluster_ci(l_r4 - l_rec, ds),
                     "final_vs_recal_same_rows": r1.cluster_ci(l_new - l_rec, ds),
                     "final_vs_r4": r1.cluster_ci(l_new - l_r4, ds)}
    out["verdict_increment"] = bool(out["primary"][2] < 0)
    return out


def overfit(rows: list[dict], preds: dict, ins: dict, key: str) -> dict:
    """原始概率（全文）：折外 − 样本内 的对数损失（各折样本内 150 场 vs 全部折外）。"""
    idx = 0 if key == "A" else 1
    by_id = {r["id"]: r for r in rows}

    def loss(pp: dict, variant: str):
        ids = [i for i in pp if targets(by_id[i])[idx] is not None]
        y = np.array([float(targets(by_id[i])[idx]) for i in ids])
        p = np.array([pp[i][variant][key] for i in ids])
        return r1._row_loss(p, y), [by_id[i]["day"] for i in ids]

    out = {}
    for variant in ("full", "mask"):
        lo, _ = loss(preds, variant)
        li = np.concatenate([loss(v, variant)[0] for v in ins.values()]) if ins else np.array([])
        out[variant] = {"oof": float(lo.mean()), "insample": float(li.mean()) if len(li) else None,
                        "n_oof": len(lo), "n_insample": len(li)}
    return out


def spread(preds: dict, key: str) -> dict:
    vals = np.array([p["full"][key] for p in preds.values()])
    q = np.quantile(vals, [0.05, 0.5, 0.95])
    return {"p05": float(q[0]), "p50": float(q[1]), "p95": float(q[2]),
            "distinct": len({round(v, 4) for v in vals})}


def cmd_evaluate(args) -> None:
    own, _ = load_rows(args.samples)
    rows = [r for r in in_scope(own) if r["input"].get("research_en")]
    preds, ins, meta = _oof(args.work, "text")
    ctl, _, meta_ctl = _oof(args.work, "mask")
    r4p = {}
    for k in range(5):
        r4p.update(json.loads((R4_OOF / f"oof-fold{k}.json").read_text())["preds"])
    report = {"read_at": datetime.now(BJ).isoformat(timespec="seconds"),
              "folds_text": meta, "folds_ctl": meta_ctl}
    for key in ("A", "B"):
        idx = 0 if key == "A" else 1
        cols = {"market": {r["id"]: market_cols(r)[idx] for r in rows},
                "full": {i: p["full"][key] for i, p in preds.items()},
                "first": {i: p["first"][key] for i, p in preds.items()},
                "mask": {i: p["mask"][key] for i, p in preds.items()},
                "sig": {i: p["sig"][key] for i, p in preds.items()},
                "ctl": {i: p["mask"][key] for i, p in ctl.items()},
                "r4": {r["id"]: r4_cols(r4p[r["id"]], r)[idx] for r in rows if r["id"] in r4p}}
        res = read_target(rows, key, cols)
        res["overfit"] = overfit(rows, preds, ins, key)
        res["spread"] = spread(preds, key)
        report[key] = res
    (args.work / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    for key, name in (("A", "A 热门胜不胜"), ("B", "B 热门不胜时开平")):
        r = report[key]
        print(f"\n【{name}】{r['n']} 场，实际 {r['rate']:.1%}，市场均值 {r['market_mean']:.1%}；"
              f"损失 市场 {r['loss_market']:.4f} / 再校准 {r['loss_recal']:.4f} / 合成 "
              f"{r['loss_final']:.4f}")
        print(f"  主读数 合成 − 市场再校准 = {_ci(r['primary'])}")
        print(f"  副读数 全文＋信号 − 只有市场行（模型内） = {_ci(r['secondary'])}")
        print(f"  对照1 合成 − 修正去水 = {_ci(r['final_vs_market'])}；再校准 − 修正去水 = "
              f"{_ci(r['recal_vs_market'])}")
        if "ctl_vs_recal" in r:
            print(f"  对照3 只给市场行另训的合成 − 再校准 = {_ci(r['ctl_vs_recal'])}；"
                  f"主模型合成 − 它 = {_ci(r['final_vs_ctl'])}")
        if "r4" in r:
            q = r["r4"]
            print(f"  对照4（{q['n']} 场）r4 合成 − 再校准 = {_ci(q['r4_vs_recal'])}；主模型同场 = "
                  f"{_ci(q['final_vs_recal_same_rows'])}；主模型 − r4 = {_ci(q['final_vs_r4'])}")
        print(f"  模型内 全文 − 第一段 = {_ci(r['full_vs_first'])}；信号行 − 只有市场行 = "
              f"{_ci(r['sig_vs_mask'])}；全文 − 信号行 = {_ci(r['full_vs_sig'])}；"
              f"只有市场行 − 再校准 = {_ci(r['mask_vs_recal'])}")
        print(f"  分散 {r['spread']}；过拟合 {r['overfit']}；系数 {r['coef_full']}")
        print(f"  判法：{'有增量' if r['verdict_increment'] else '没有增量'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("signals", "pretrain", "cv", "evaluate"))
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--decision", type=Path, help="signals：截到 11-30 的决策样本表")
    ap.add_argument("--scores", type=Path, help="signals：比分账（s1-scores.json）")
    ap.add_argument("--fold", type=int)
    ap.add_argument("--arm", choices=("text", "mask"), default="text")
    ap.add_argument("--device", default="mps", choices=("mps", "cpu"))
    ap.add_argument("--batch", type=int)
    ap.add_argument("--accum", type=int)
    ap.add_argument("--checkpointing", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="试跑：只取前 N 场，用来验管线，不出读数")
    args = ap.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    r3.use(r4.BASE)
    r3.HP.update(r4.LR)
    {"signals": cmd_signals, "pretrain": cmd_pretrain, "cv": cmd_cv,
     "evaluate": cmd_evaluate}[args.cmd](args)


if __name__ == "__main__":
    main()
