#!/usr/bin/env python
"""系统一两段式试训（2026-12-21，Jun 当晚定「直接做两段式试训（先盲看给标签，再打分）」；
证据 §27，读法在 §27.1 事前写死）。

第一段（盲看）：GLiNER 第四轮配方，输入只有「哪一边是热门」一行 + 删掉价格信息的英文深研；
  不给市场行、不给结构化信号。题目同 §24：
    A  热门（比例去水 ≥45%、高于平局）胜不胜；
    B  热门不胜时开平还是开负（只在热门没赢的场上出题）。
  一题一例（§24 的教训）。对照臂：Haiku 零样本读同一份删价输入、答同样的题。
第二段（打分）：每折内 sigmoid(a + b·logit(修正去水市场) + c·logit(第一段))。
主读数：第一印象和市场再校准相差 ≥5 个点的场上，sign(第一段 − 市场) ×（实际 − 市场）的均值。

只用训练段（2026-11-30 及以前开球的场）；比赛日分组 5 折沿用样本表的 `fold`。

子命令（每步一个进程；已有产物自己跳过，被打断后重跑即可续）：
  blind     删价：深研 → 盲看文字，写 work/blind.json 与 work/leak-text.json（残留价格词比例）
  pretrain  外部场固定抽的 4,000 场只给「热门在哪边」一行打底
  cv        `--fold K`：在打底适配器上用深研场接着练，打留出折
  final     全部深研场接着练一遍（成品，只留档，不接入）
  haiku     Haiku 零样本（`claude -p --model haiku`），同一份盲看输入
  evaluate  主读数、副读数、防泄露检查 → work/report.json
用法：nice -n 10 uv run --with "gliner2[train]==2.2.0" python experiments/s1_two_stage.py cv \\
        --samples … --work … --fold 0
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

from nutmeg.decision import s1_model as s1m
from nutmeg.decision.bj_time import BJ

_AB = importlib.util.spec_from_file_location(
    "s1_ab_trial", Path(__file__).with_name("s1_ab_trial.py"))
ab = importlib.util.module_from_spec(_AB)
_AB.loader.exec_module(ab)
r4, r3, r1 = ab.r4, ab.r3, ab.r1

CUTOFF = ab.CUTOFF
SEED = ab.SEED
D_GAP = 0.05
"""意见不同：第一段（跨折再校准后）与市场再校准相差 ≥5 个点。§27.1 事前定。"""
MIN_N = 60
"""意见不同的场少于 60 场：写「样本不够，不判」。§27.1 事前定。"""
INSAMPLE_N = ab.INSAMPLE_N
HAIKU_MODEL = "haiku"

# ---------- 删价 ----------

_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-Z\"'(\[0-9■①-⑩*])|\n+")

PRICE = re.compile("|".join([
    r"\bodds\b", r"odds-on", r"vig", r"\bimplied\b", r"\bpric", r"\bmarkets?\b", r"\bbook(ie|maker)",  # noqa: E501
    r"\bfirms\b", r"\bfair\b", r"\d\s?pp\b", r"\bhandicap", r"\basian\b", r"\bAH\b", r"\bwater\b",
    r"\bdrift", r"\bshorten", r"\blengthen", r"\bsteam", r"\bmoney\b", r"\bpunter", r"\bstake",
    r"\bbet(s|ting|tor)?\b", r"\bwager", r"\bpayout", r"\breturn rate", r"\bvalue\b", r"\boverpriced",  # noqa: E501
    r"\bunderpriced", r"\bEV\b", r"\bedge\b",
    r"\bopening(?:[- ](?:price|line|odds|number|quote|to)|\s+(?:and|vs\.?|to)\s+(?:current|closing))",  # noqa: E501
    r"\bsince (?:the )?open", r"\bopened at\b", r"\bclosing (?:price|line|odds|number)",
    r"\b(?:handicap|asian|goal|goals|stale|the) line\b", r"\blines?\s+(?:moved|move|movement)",
    r"\b1x2\b", r"\baxis\b", r"\bcoin[- ]?(?:flip|toss)", r"\bbanker", r"\bexpression\b",
    r"\b(?:over|under)\s?[0-9]\.5\b", r"\bbtts\b", r"both teams to score", r"\bconf(?:idence)? \d",
    r"\bfade", r"anti-bias", r"source_disagreement", r"stale-line", r"\bjingcai\b", r"sporttery",
    r"500\.com", r"pinnacle", r"bet365", r"william hill", r"polymarket", r"draftkings", r"betano",
    r"titan", r"\bmacau", r"\bcrown\b", r"\bpriced[_ ]in", r"\bdead[_ ]face", r"\bfaces?\b",
    r"\b(?:heavy|strong|slight|clear|big|huge|overwhelming|narrow|nominal|moderate|marginal|"
    r"short|odds-on|hot|firm) favou?rites?\b", r"\bfavou?rites? (?:at|of|priced)\b", r"\boutsiders?\b",  # noqa: E501
    r"\d\s*(?:→|->)\s*\d", r"@\s?\d",
    r"\b(?:about|around|roughly|approx(?:imately)?|~|≈)\s?\d+(?:\.\d+)?\s?%", r"\(\s*~?\d+(?:\.\d+)?\s?%\s*\)",  # noqa: E501
    r"\d+(?:\.\d+)?\s?%\s*(?:probability|chance|likelihood)", r"\b\d\.\d{2,3}\s*/\s*\d", r"\b\d{1,2}(?:\.\d+)?\s*/\s*\d{1,2}"  # noqa: E501
    r"(?:\.\d+)?\s*/\s*\d{1,2}(?:\.\d+)?\b",
]), re.I)
"""一句里有这些词就整句删：价格、赔率、盘口、水位、走向、投注层用语（方向轴、胆、表达）、带档位的
「热门」说法、赔率三联写法。宁可多删。"""

_DEC = re.compile(r"\b\d{1,2}\.\d{2,3}\b")
_STATS = re.compile(r"\bx(?:g|ga|gd)\b|per (?:game|match|90)|ppg|rating|points per|\bxpts\b", re.I)
_PCT = re.compile(r"\d+(?:\.\d+)?\s?%")
_PCT_PRICE = re.compile(r"\bwin|\bdraw|victor|favou?r|chance|probab|likel|direction|\bhome\b|\baway\b|"  # noqa: E501
                        r"true figure|\bband\b|\bsides?\b|\bresult", re.I)
_PCT_STAT = re.compile(r"possession|of (?:their|the|his|its|all|these|those) (?:\w+ )?(?:games|matches)|"  # noqa: E501
                       r"conversion|\bsaves?\b|pass(?:es|ing)?\b|duels?|aerial|shots?|accuracy|"
                       r"clean sheets?|minutes", re.I)


def price_sentence(s: str) -> bool:
    """这一句要不要删。"""
    if PRICE.search(s):
        return True
    if _DEC.search(s) and not _STATS.search(s):
        return True
    return bool(_PCT.search(s) and _PCT_PRICE.search(s) and not _PCT_STAT.search(s))


def strip_text(text: str) -> tuple[str, int, int]:
    """→ (删价后的文字, 原句数, 删掉的句数)。"""
    sents = [s.strip() for s in _SPLIT.split(str(text)) if s and s.strip()]
    keep = [s for s in sents if not price_sentence(s)]
    return " ".join(keep), len(sents), len(sents) - len(keep)


def strip_block(block: dict | None) -> tuple[dict, int, int]:
    """深研英文块里模型读的六节（`s1m.EN_FIELDS`），逐句删价。其余字段（结论、问题表、priced_in
    等）本来就不进模型，这里也不带。"""
    out, n, cut = {}, 0, 0
    for _, keys in s1m.EN_FIELDS:
        for key in keys:
            value = (block or {}).get(key)
            if not s1m._filled(value):
                continue
            items = value if isinstance(value, list) else [value]
            kept = []
            for item in items:
                text, a, b = strip_text(item)
                n, cut = n + a, cut + b
                if text:
                    kept.append(text)
            if kept:
                out[key] = kept if isinstance(value, list) else " ".join(kept)
    return out, n, cut


AUDIT = {
    "price_words": re.compile(r"\bodds\b|\bpric|\bmarket|\bbook|\bimplied|vig\b|de-?vig|handicap|"
                              r"\bfair\b|\bpp\b|\bmoney\b|\bdrift|shorten|\bline\b|\bbet\b|\bvalue\b|"
                              r"\bfavou?rite", re.I),
    "odds_numbers": re.compile(r"\b[1-9]\.\d{2}\b"),
    "strict_price_words": re.compile(r"\bodds\b|\bpric|\bmarket|\bbookm|\bbookie|\bimplied|"
                                     r"de-?vig|handicap|\bfair\b|\d\s?pp\b|\bdrift|shorten|"
                                     r"\bmoney\b|asian|\bfavou?rite (?:at|priced)", re.I),
    "odds_numbers_non_xg": re.compile(r"^(?!.*\bx(?:g|ga|gd)\b)(?!.*per (?:game|match)).*"
                                      r"\b[1-9]\.\d{2}\b", re.I),
    "result_pct": re.compile(r"\d+(?:\.\d+)?\s?%[^.;]{0,40}\b(?:win|draw|loss|victor|chance)|"
                             r"\b(?:win|draw|loss|victor|chance)[^.;]{0,40}\d+(?:\.\d+)?\s?%", re.I),  # noqa: E501
}
"""删价之后的残留检查：比删价规则更宽的一组词（包括 line、favourite、两位小数），残留不一定是价格，
报比例并抽样看。"""


def fav_line(row: dict) -> str:
    fav = ab.fav_of(row)
    return f"Favourite: {'home' if fav == '3' else 'away'} side."


def blind_texts(row: dict, blind: dict, variant: str = "full") -> list[str]:
    """盲看输入：热门在哪边一行 + 删价研究（`favonly`＝只有那一行；`first`＝第一段）。"""
    line = fav_line(row)
    if variant == "favonly":
        return [line]
    chunks = s1m.texts_en(line, blind.get(row["id"]), reading=r4.READING)
    return chunks[:1] if variant == "first" else chunks


def cmd_blind(args) -> None:
    own, _ = ab.load_rows(args.samples)
    rows = [r for r in ab.in_scope(own) if r["input"].get("research_en")]
    blind, stat = {}, {"rows": len(rows), "sentences": 0, "cut": 0, "words_before": 0,
                       "words_after": 0, "empty_after": 0}
    hits = {k: 0 for k in AUDIT}
    hits_any = 0
    sent_hits = {k: 0 for k in AUDIT}
    kept_sents = 0
    samples: dict[str, list] = {k: [] for k in AUDIT}
    rng = random.Random(SEED)
    for r in rows:
        src = r["input"]["research_en"]
        out, n, cut = strip_block(src)
        blind[r["id"]] = out
        stat["sentences"] += n
        stat["cut"] += cut
        before = " ".join(t for _, t in s1m._sections_en(src))
        after = " ".join(t for _, t in s1m._sections_en(out))
        stat["words_before"] += len(before.split())
        stat["words_after"] += len(after.split())
        stat["empty_after"] += not after.strip()
        any_hit = False
        for k, pat in AUDIT.items():
            if pat.search(after):
                hits[k] += 1
                any_hit = True
        hits_any += any_hit
        for s in _SPLIT.split(after):
            if not s.strip():
                continue
            kept_sents += 1
            for k, pat in AUDIT.items():
                if pat.search(s):
                    sent_hits[k] += 1
                    samples[k].append(s.strip()[:240])
    leak = {"rows": len(rows), "kept_sentences": kept_sents,
            "rows_with_residual": {k: v / len(rows) for k, v in hits.items()},
            "rows_with_any_residual": hits_any / len(rows),
            "sentences_with_residual": {k: v / max(kept_sents, 1) for k, v in sent_hits.items()},
            "samples": {k: rng.sample(v, min(25, len(v))) for k, v in samples.items()}}
    stat["cut_share"] = stat["cut"] / max(stat["sentences"], 1)
    stat["words_kept_share"] = stat["words_after"] / max(stat["words_before"], 1)
    (args.work / "blind.json").write_text(json.dumps(blind, ensure_ascii=False), encoding="utf-8")
    (args.work / "leak-text.json").write_text(json.dumps({"strip": stat, "residual": leak},
                                                         ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    print(json.dumps(stat, ensure_ascii=False))
    print(json.dumps({k: v for k, v in leak.items() if k != "samples"}, ensure_ascii=False))


def _blind(work: Path) -> dict:
    return json.loads((work / "blind.json").read_text(encoding="utf-8"))


# ---------- GLiNER 第一段 ----------

def examples(rows: list[dict], variant: str, blind: dict) -> list:
    """一题一例（§24 的教训）：A 在范围内的每一段都出；B 只在热门没赢的场上另出一例。"""
    from gliner2.training import Classification, InputExample

    out = []
    for row in rows:
        a, b = ab.targets(row)
        if a is None:
            continue
        bodies = blind_texts(row, blind, variant)
        task_a = Classification(task="favourite_wins", labels=["yes", "no"],
                                true_label="yes" if a else "no")
        out.extend(InputExample(text=body, classifications=[task_a]) for body in bodies)
        if b is not None:
            task_b = Classification(task="if_favourite_fails", labels=["draw", "underdog_wins"],
                                    true_label="draw" if b else "underdog_wins")
            out.extend(InputExample(text=body, classifications=[task_b]) for body in bodies)
    random.Random(SEED).shuffle(out)
    return out


def score_rows(score, rows: list[dict], blind: dict, variants: tuple[str, ...]) -> dict:
    plan = {r["id"]: {v: blind_texts(r, blind, v) for v in variants} for r in rows}
    unique = sorted({t for p in plan.values() for ts in p.values() for t in ts})
    probs = {t: ab._norm(p) for t, p in zip(unique, score(unique), strict=True)}
    return {rid: {v: {"A": s1m.combine([probs[t][0] for t in ts]),
                      "B": s1m.combine([probs[t][1] for t in ts])} for v, ts in p.items()}
            for rid, p in plan.items()}


def collapsed(preds: dict, variant: str = "full") -> bool:
    return any(len({round(p[variant][k], 4) for p in preds.values()}) < 10 for k in ("A", "B"))


def own_rows(samples: Path) -> list[dict]:
    own, _ = ab.load_rows(samples)
    return [r for r in ab.in_scope(own) if r["input"].get("research_en")]


def cmd_pretrain(args) -> None:
    path = args.work / "pretrain.json"
    if path.exists():
        print("打底已做过，跳过")
        return
    own, ext = ab.load_rows(args.samples)
    picked = r4.pick(r4.pretrain_rows(own, ext))[:args.limit * 4 if args.limit else None]
    rows = ab.in_scope(picked)
    built = examples(rows, "favonly", {})
    print(f"打底：外部场固定抽 {len(picked)} 场（早于 {min(r['day'] for r in own)}），"
          f"范围内 {len(rows)} 场 → {len(built)} 例（只有热门在哪边一行）", flush=True)
    extractor, secs = r4._train(built, args.work / "pretrain", args, epochs=r4.PRETRAIN_EPOCHS,
                                start=None)
    blind = _blind(args.work)
    check = own_rows(args.samples)[:args.limit or 150]
    preds = score_rows(ab._scorer(extractor, args.device), check, blind, ("full", "favonly"))
    if not args.limit and collapsed(preds):
        raise SystemExit("打底之后模型塌了（对所有场给同样的概率），不往下做。")
    path.write_text(json.dumps({"picked": len(picked), "rows": len(rows), "examples": len(built),
                                "seconds": round(secs), "base": r3.current_base(), "hp": r3.HP,
                                "preds": preds}), encoding="utf-8")
    print(f"打底完成：{len(rows)} 场 {secs / 60:.1f} 分钟；抽 {len(preds)} 场深研场核对，没有塌",
          flush=True)


def cmd_cv(args) -> None:
    path = args.work / f"oof-fold{args.fold}.json"
    if path.exists():
        print(f"第 {args.fold} 折已有，跳过")
        return
    blind = _blind(args.work)
    have = own_rows(args.samples)
    fit = [r for r in have if r["fold"] != args.fold][:args.limit or None]
    held = [r for r in have if r["fold"] == args.fold][:args.limit or None]
    built = examples(fit, "full", blind)
    print(f"第 {args.fold} 折：深研 {len(fit)} 场 → {len(built)} 例；留出 {len(held)} 场",
          flush=True)
    extractor, secs = r4._train(built, args.work / f"fold{args.fold}", args,
                                epochs=r4.TUNE_EPOCHS, start=args.work / "pretrain" / "final")
    score = ab._scorer(extractor, args.device)
    preds = score_rows(score, held, blind, ("full", "first", "favonly"))
    if not args.limit and collapsed(preds):
        raise SystemExit(f"第 {args.fold} 折训练后模型塌了，不落盘。")
    rng = random.Random(SEED + args.fold)
    ins_rows = sorted(rng.sample(fit, min(INSAMPLE_N, len(fit))), key=lambda r: r["id"])
    insample = score_rows(score, ins_rows[:args.limit or None], blind, ("full",))
    path.write_text(json.dumps({"fold": args.fold, "base": r3.current_base(),
                                "train_own": len(fit), "examples": len(built),
                                "seconds": round(secs), "hp": r3.HP, "epochs": r4.TUNE_EPOCHS,
                                "batch": args.batch, "accum": args.accum, "preds": preds,
                                "insample": insample,
                                "written_at": datetime.now(BJ).isoformat(timespec="seconds")}),
                    encoding="utf-8")
    print(f"第 {args.fold} 折：{secs / 60:.1f} 分钟，预测 {len(preds)} 场，"
          f"样本内 {len(insample)} 场",
          flush=True)


def cmd_final(args) -> None:
    """全部深研场接着练一遍：成品适配器只留档（Jun「训练好的要合并留存」），不冻结、不接入、
    不给任何场打分。"""
    path = args.work / "final.json"
    if path.exists():
        print("成品已做过，跳过")
        return
    blind = _blind(args.work)
    rows = own_rows(args.samples)[:args.limit or None]
    built = examples(rows, "full", blind)
    print(f"成品：深研 {len(rows)} 场 → {len(built)} 例", flush=True)
    _, secs = r4._train(built, args.work / "final", args, epochs=r4.TUNE_EPOCHS,
                        start=args.work / "pretrain" / "final")
    path.write_text(json.dumps({"train_own": len(rows), "examples": len(built),
                                "seconds": round(secs), "base": r3.current_base(), "hp": r3.HP,
                                "written_at": datetime.now(BJ).isoformat(timespec="seconds")}),
                    encoding="utf-8")
    print(f"成品完成：{secs / 60:.1f} 分钟", flush=True)


# ---------- Haiku 对照臂 ----------

SHAPES = ("upset", "dull_draw", "cagey", "open", "one_sided")
HAIKU_PROMPT = """You are a football pre-match first-impression rater. Answer only from the pre-match material the user gives you: no search, no tools, no knowledge of how the match actually ended. The material has had all betting prices removed on purpose; do not try to reconstruct them.
Output a single JSON object and nothing else (no explanation, no code fences).

Fields:
- "favourite_wins": probability (0 to 1) that the named favourite wins the match in 90 minutes.
- "draw_if_not": if the favourite does NOT win, probability (0 to 1) that the match is a draw rather than an underdog win.
- "shape": one word for the most likely shape of the match: upset (favourite fails to win), dull_draw (draw with at most 2 goals), cagey (at most 1 goal in total), open (both teams score and 4+ goals), one_sided (one side wins by 3+).

Format:
{"favourite_wins":0.00,"draw_if_not":0.00,"shape":"cagey"}"""  # noqa: E501


def haiku_stdin(row: dict, blind: dict) -> str:
    sections = s1m._sections_en(blind.get(row["id"]))
    body = s1m._no_urls("\n".join(t for _, t in sections))
    return f"Match: {row['home']} vs {row['away']} (home vs away).\n{fav_line(row)}\n\n{body}"


def _haiku_parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("没有 JSON")
    doc = json.loads(m.group(0))
    out = {}
    for k in ("favourite_wins", "draw_if_not"):
        p = float(doc[k])
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"{k} 越界")
        out[k] = p
    out["shape"] = doc.get("shape") if doc.get("shape") in SHAPES else None
    return out


def haiku_call(row: dict, blind: dict) -> dict:
    from nutmeg.decision.claude_models import run_claude_json

    last = ""
    for _ in range(3):
        code, text, meta = run_claude_json(HAIKU_PROMPT, haiku_stdin(row, blind),
                                           model=HAIKU_MODEL, timeout=300)
        last = (text or "")[-200:]
        if code == 0:
            try:
                return {"id": row["id"], "ok": True, **_haiku_parse(text),
                        "meta": {k: meta.get(k) for k in ("model", "cost_usd", "duration_s",
                                                          "output_tokens")}}
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                last = f"{exc}: {last}"
        time.sleep(3)
    return {"id": row["id"], "ok": False, "detail": last}


def cmd_haiku(args) -> None:
    blind = _blind(args.work)
    rows = own_rows(args.samples)[:args.limit or None]
    path = args.work / "haiku.jsonl"
    done = set()
    if path.exists():
        done = {d["id"] for d in map(json.loads, path.open(encoding="utf-8")) if d.get("ok")}
    todo = [r for r in rows if r["id"] not in done]
    print(f"Haiku：已有 {len(done)}，待跑 {len(todo)}", flush=True)
    t0, n, bad = time.time(), 0, 0
    with path.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(args.workers) as pool:
        for res in pool.map(lambda r: haiku_call(r, blind), todo):
            n += 1
            bad += 0 if res["ok"] else 1
            fh.write(json.dumps(res, ensure_ascii=False) + "\n")
            fh.flush()
            if n % 50 == 0:
                mins = (time.time() - t0) / 60
                print(f"  {n}/{len(todo)}，失败 {bad}，{mins:.1f} 分钟", flush=True)
    print(f"Haiku 完成：{n} 场，失败 {bad}，{(time.time() - t0) / 60:.1f} 分钟", flush=True)


def _haiku(work: Path) -> dict:
    path = work / "haiku.jsonl"
    out = {}
    if path.exists():
        for d in map(json.loads, path.open(encoding="utf-8")):
            if d.get("ok"):
                out[d["id"]] = d
    return out


# ---------- 读数 ----------

def _spearman(a, b) -> float:
    ra = np.argsort(np.argsort(a))
    rb = np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def _pts(v) -> list[float]:
    return [round(100 * x, 2) for x in v]


def read_arm(rows: list[dict], key: str, mkt: dict, first: dict) -> dict:
    """一个臂、一个目标的全部读数。

    `mkt`、`first`：场 id → 概率（修正去水市场列、第一段原始输出）。"""
    idx = 0 if key == "A" else 1
    keep = [r for r in rows if ab.targets(r)[idx] is not None and r["id"] in first]
    y = np.array([float(ab.targets(r)[idx]) for r in keep])
    folds = np.array([r["fold"] for r in keep])
    days = [r["day"] for r in keep]
    pm = np.array([mkt[r["id"]] for r in keep])
    p1_raw = np.array([first[r["id"]] for r in keep])
    xm = np.array([[ab._lg(p)] for p in pm])
    x1 = np.array([[ab._lg(p)] for p in p1_raw])
    recal = r4._oof_fit(xm, y, folds)                       # 市场再校准（同折）
    p1 = r4._oof_fit(x1, y, folds)                          # 第一段跨折再校准
    stack = r4._oof_fit(np.hstack([xm, x1]), y, folds)      # 第二段合成
    loss = {"market": r1._row_loss(pm, y), "recal": r1._row_loss(recal, y),
            "stack": r1._row_loss(stack, y), "first": r1._row_loss(p1, y),
            "first_raw": r1._row_loss(p1_raw, y)}
    out = {"n": len(keep), "rate": float(y.mean()), "market_mean": float(pm.mean()),
           "recal_mean": float(recal.mean()), "first_raw_mean": float(p1_raw.mean()),
           "loss": {k: float(v.mean()) for k, v in loss.items()},
           "spearman_first_raw_vs_market": _spearman(p1_raw, pm),
           "spearman_first_vs_market": _spearman(p1, pm),
           "spread_first_raw": _pts(np.quantile(p1_raw, [0.05, 0.5, 0.95])),
           "distinct_first_raw": len({round(v, 4) for v in p1_raw})}
    beta = r1.fit_logistic(np.hstack([xm, x1]), y, np.ones(len(y)), l2=r3.STACK_L2)
    out["coef_stack_all"] = {"a": float(beta[0]), "b": float(beta[1]), "c": float(beta[2])}
    beta1 = r1.fit_logistic(x1, y, np.ones(len(y)), l2=r3.STACK_L2)
    out["coef_first_all"] = {"a": float(beta1[0]), "b": float(beta1[1])}

    def disagree(p_first):
        gap = p_first - recal
        sel = np.abs(gap) >= D_GAP
        sgn = np.sign(gap[sel])
        resid = y[sel] - recal[sel]
        dd = [d for d, s in zip(days, sel, strict=True) if s]
        res = {"n": int(sel.sum()), "n_lower": int((gap[sel] < 0).sum()),
               "n_higher": int((gap[sel] > 0).sum())}
        if sel.sum() == 0:
            return res, sel
        res["directional"] = _pts(r1.cluster_ci(sgn * resid, dd))
        for name, mask in (("lower", sgn < 0), ("higher", sgn > 0)):
            if mask.sum():
                res[f"resid_{name}"] = _pts(r1.cluster_ci(
                    resid[mask], [d for d, m in zip(dd, mask, strict=True) if m]))
                res[f"n_{name}_check"] = int(mask.sum())
        lab1 = (p_first[sel] >= 0.5).astype(float)
        labm = (recal[sel] >= 0.5).astype(float)
        res["hit_first"] = float((lab1 == y[sel]).mean())
        res["hit_market"] = float((labm == y[sel]).mean())
        res["labels_differ"] = int((lab1 != labm).sum())
        if res["labels_differ"]:
            diff = lab1 != labm
            res["hit_first_where_labels_differ"] = float((lab1[diff] == y[sel][diff]).mean())
        res["loss_stack_minus_recal"] = list(r1.cluster_ci(loss["stack"][sel] - loss["recal"][sel],
                                                           dd))
        res["enough"] = bool(sel.sum() >= MIN_N)
        res["pass"] = bool(res["enough"] and res["directional"][1] > 0)
        return res, sel

    out["primary"], _ = disagree(p1)
    out["raw_disagree"], _ = disagree(p1_raw)              # 描述：不再校准第一段
    out["stack_minus_recal"] = list(r1.cluster_ci(loss["stack"] - loss["recal"], days))
    out["recal_minus_market"] = list(r1.cluster_ci(loss["recal"] - loss["market"], days))
    out["first_minus_const"] = list(r1.cluster_ci(
        loss["first"] - r1._row_loss(r4._oof_fit(np.zeros((len(y), 0)), y, folds), y), days))
    return out


def cmd_evaluate(args) -> None:
    rows = own_rows(args.samples)
    preds, ins, meta = _oof(args.work)
    hk = _haiku(args.work)
    report = {"read_at": datetime.now(BJ).isoformat(timespec="seconds"), "folds": meta,
              "d_gap": D_GAP, "min_n": MIN_N, "haiku_ok": len(hk), "rows": len(rows)}
    leak = json.loads((args.work / "leak-text.json").read_text(encoding="utf-8"))
    report["leak_text"] = {k: v for k, v in leak["residual"].items() if k != "samples"}
    report["strip"] = leak["strip"]
    for key in ("A", "B"):
        idx = 0 if key == "A" else 1
        mkt = {r["id"]: ab.market_cols(r)[idx] for r in rows}
        arms = {"gliner": {i: p["full"][key] for i, p in preds.items()},
                "gliner_first": {i: p["first"][key] for i, p in preds.items()},
                "gliner_favonly": {i: p["favonly"][key] for i, p in preds.items()},
                "haiku": {i: d["favourite_wins" if key == "A" else "draw_if_not"]
                          for i, d in hk.items()}}
        report[key] = {name: read_arm(rows, key, mkt, col) for name, col in arms.items() if col}
        report[key]["overfit"] = overfit(rows, preds, ins, key)
    if hk:
        shapes: dict[str, int] = {}
        for d in hk.values():
            shapes[d.get("shape") or "none"] = shapes.get(d.get("shape") or "none", 0) + 1
        report["haiku_shapes"] = shapes
        report["haiku_models"] = sorted({(d.get("meta") or {}).get("model") or "?"
                                         for d in hk.values()})
    (args.work / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    for key, name in (("A", "A 热门胜不胜"), ("B", "B 热门不胜时开平")):
        for arm, r in report[key].items():
            if arm == "overfit":
                continue
            p = r["primary"]
            print(f"【{name}｜{arm}】{r['n']} 场，实际 {r['rate']:.1%}，"
                  f"市场 {r['market_mean']:.1%}；"
                  f"秩相关(原始/再校准) {r['spearman_first_raw_vs_market']:+.2f}/"
                  f"{r['spearman_first_vs_market']:+.2f}")
            print(f"   意见不同 {p['n']} 场（低 {p['n_lower']} / 高 {p['n_higher']}）"
                  f"同向偏差 {p.get('directional')} 点；过：{p.get('pass')}；够：{p.get('enough')}")
            print(f"   看低组 实际−市场 {p.get('resid_lower')}；看高组 {p.get('resid_higher')}；"
                  f"命中 第一段 {p.get('hit_first')} / 市场 {p.get('hit_market')}；"
                  f"标签不同 {p.get('labels_differ')}")
            print(f"   合成−再校准 全部 {r['stack_minus_recal']}；意见不同 "
                  f"{p.get('loss_stack_minus_recal')}；再校准−修正去水 {r['recal_minus_market']}")
            print(f"   第一段（再校准）− 常数 {r['first_minus_const']}；"
                  f"系数 {r['coef_stack_all']}；"
                  f"原始口径意见不同 {r['raw_disagree'].get('n')} 场 "
                  f"{r['raw_disagree'].get('directional')}")
        print(f"   过拟合 {report[key]['overfit']}")


def overfit(rows: list[dict], preds: dict, ins: dict, key: str) -> dict:
    """原始概率（全文）：折外 − 样本内 的对数损失（各折训练段固定抽 150 场），只作描述。"""
    idx = 0 if key == "A" else 1
    by_id = {r["id"]: r for r in rows}

    def loss(pp: dict) -> np.ndarray:
        ids = [i for i in pp if ab.targets(by_id[i])[idx] is not None]
        return r1._row_loss(np.array([pp[i]["full"][key] for i in ids]),
                            np.array([float(ab.targets(by_id[i])[idx]) for i in ids]))

    lo = loss(preds)
    li = np.concatenate([loss(v) for v in ins.values()]) if ins else np.array([])
    return {"oof": float(lo.mean()) if len(lo) else None,
            "insample": float(li.mean()) if len(li) else None,
            "n_oof": len(lo), "n_insample": len(li)}


def _oof(work: Path) -> tuple[dict, dict, dict]:
    preds, ins, meta = {}, {}, {}
    for k in range(5):
        p = work / f"oof-fold{k}.json"
        if not p.exists():
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        preds.update(doc["preds"])
        ins[k] = doc["insample"]
        meta[k] = {key: doc[key] for key in ("train_own", "examples", "seconds")}
    return preds, ins, meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("blind", "pretrain", "cv", "final", "haiku", "evaluate"))
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--fold", type=int)
    ap.add_argument("--device", default="mps", choices=("mps", "cpu"))
    ap.add_argument("--batch", type=int)
    ap.add_argument("--accum", type=int)
    ap.add_argument("--checkpointing", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0, help="试跑：只取前 N 场，用来验管线，不出读数")
    args = ap.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    if args.cmd in ("pretrain", "cv", "final"):
        r3.use(r4.BASE)
        r3.HP.update(r4.LR)
    {"blind": cmd_blind, "pretrain": cmd_pretrain, "cv": cmd_cv, "final": cmd_final,
     "haiku": cmd_haiku, "evaluate": cmd_evaluate}[args.cmd](args)


if __name__ == "__main__":
    main()
