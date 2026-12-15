"""今日盘面难度（2026-12-14 Jun 拍板：分析包首页第一块，取代「空仓」结论词）。

难度只用一个数：**P9＝最强 9 场最大面概率连乘**（按最大面从高到低取前 9 场，A→B→b→C，D 先丢；
概率用当期市场去水价）。口径与算法照 `experiments/shape_difficulty_backtest.py`（`lfav9`），那里
150 期（26035 起）回测：P9 与任九单注奖金 Spearman ρ=−0.38 [−0.51, −0.23]，单变量 R² 0.16；
同一个 P9 下单注奖金的 80% 区间跨两个数量级。所以**难度只说明奖金量级和命中频率，不当换票形
的开关**（六条按难度换形的规则样本外全负）。

本模块只做三件机械的事，不出建议：
- `p9`：给一板三面概率，算 P9；
- `reference`：读回测脚本落盘的小 JSON（`--summary-json` 产出）——150 期的 P9、log 任九单注对
  log P9 的回归、三分位切点、各票形的机械重放成绩。优先读 ¥800 帽版
  `.nutmeg-data/reports/*-shape-difficulty-summary-800.json`（2026-12-14 Jun 改单票帽 ¥800：
  旧形原样保留，另加 ¥520–800 之间的形与丢光 C 帽 800），没有再回落到旧的
  `*-shape-difficulty-summary.json`；
- `read`：把今天的 P9 放进参考分布——分位、所在段、按回归换算的单注奖金中位与 80% 区间。

页面只排版这些数；缺参考文件或缺价时写「缺」，不补算。

2026-12-15（Jun：难度要分得细，不能只分 3 档；每档给版型建议）：回测脚本加 `--fine-bands 7`，小 JSON
多一块 `bands`——150 期按 P9 七分位切成七档（极难→极易），每档的分位区间、P9 区间、9 热门全开次数、
任九单注中位与四分位、各票形机械重放，以及按事前写定判据算出的版型建议（换主形 / 倍投 / 冲 14 场 /
分析价值）。`fine_band` 只按切点找档，`advice_lines` 只把那一档的建议排成句子；三分位读数照旧保留。
"""
# ruff: noqa: E501  （页面句子一行一句，不折行）
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from pathlib import Path

from nutmeg.decision.files import read_json

FACES = ("3", "1", "0")
PICK = 9
Z80 = 1.2816                     # 正态 80% 区间的单侧分位（回测 §1c 同一个数）
SUMMARY_GLOBS = ("*-shape-difficulty-summary-800.json",   # ¥800 帽版优先（2026-12-14）
                 "*-shape-difficulty-summary.json")       # 旧 ¥520 版回落
BANDS = ("难", "中", "易")         # 三分位：P9 低＝难
NOTE = "难度说明奖金量级和命中频率；版型建议照细档回测的事前判据给，判据不过就不换形。"


def top_faces(board: Iterable[Mapping[str, float]]) -> list[float]:
    """每场最大面概率（0–1），从高到低。缺面的场不进。"""
    out = []
    for p in board:
        vals = [float(p[f]) for f in FACES if isinstance(p.get(f), (int, float))]
        if len(vals) == 3:
            out.append(max(vals))
    return sorted(out, reverse=True)


def p9(board: Iterable[Mapping[str, float]]) -> float | None:
    """最强 9 场最大面概率连乘（概率 0–1）。不够 9 场有价 → None。"""
    tops = top_faces(board)
    return math.prod(tops[:PICK]) if len(tops) >= PICK else None


def log_p9(board: Iterable[Mapping[str, float]]) -> float | None:
    """回测里的 `lfav9`：Σ log(最大面)，前 9 场。"""
    tops = top_faces(board)
    return sum(math.log(x) for x in tops[:PICK]) if len(tops) >= PICK else None


def latest_summary(data_dir: Path | str) -> Path | None:
    """¥800 帽版有就取最新一份，没有再取旧版最新一份。"""
    reports = Path(data_dir) / "reports"
    for pattern in SUMMARY_GLOBS:
        files = sorted(reports.glob(pattern))
        if files:
            return files[-1]
    return None


def reference(data_dir: Path | str) -> dict | None:
    """回测小 JSON（最新一份）→ dict，带 `file`；没有或缺必需键 → None。"""
    path = latest_summary(data_dir)
    doc = read_json(path, None) if path is not None else None
    if not isinstance(doc, dict):
        return None
    fit = doc.get("fit") or {}
    coefs = ("intercept", "slope", "resid_sd")
    if not (isinstance(doc.get("log_p9"), dict) and doc["log_p9"]
            and all(isinstance(fit.get(k), (int, float)) for k in coefs)):
        return None
    return {**doc, "file": path.name}


def read(lp9: float | None, ref: dict | None) -> dict | None:
    """今天的 log P9 → {p9, pct, band, n, median, lo, hi}。`pct` 是参考期里 P9 不高于今天的占比
    （越低越难）；`band` 按参考三分位切点；奖金 = exp(截距 + 斜率×log P9)，
    80% 区间 ±1.2816 残差 sd。"""
    if lp9 is None or ref is None:
        return None
    values = sorted(float(v) for v in ref["log_p9"].values())
    fit = ref["fit"]
    mu = fit["intercept"] + fit["slope"] * lp9
    spread = Z80 * fit["resid_sd"]
    cuts = ref.get("terciles") or []
    band = BANDS[sum(lp9 >= c for c in cuts)] if len(cuts) == 2 else None
    return {"p9": math.exp(lp9), "pct": sum(v <= lp9 for v in values) / len(values),
            "band": band, "n": len(values), "median": math.exp(mu),
            "lo": math.exp(mu - spread), "hi": math.exp(mu + spread), "fine": fine_band(lp9, ref)}


def fine_band(lp9: float | None, ref: dict | None) -> dict | None:
    """今天落在细档的哪一档（`ref["bands"]`，回测 `--fine-bands`）→ 那一档的项加 `of`（总档数）。
    参考文件没有细档或切点与档数对不上 → None。"""
    bands = (ref or {}).get("bands")
    if lp9 is None or not isinstance(bands, dict):
        return None
    items, cuts = bands.get("items") or [], bands.get("cuts") or []
    if not items or len(cuts) != len(items) - 1:
        return None
    return {**items[sum(lp9 >= c for c in cuts)], "of": len(items)}


def _short(name: str | None) -> str:
    """回测票形名 → 页面短名：「R-2单7双×3(¥768)」→「2单7双×3 ¥768」。"""
    s = str(name or "缺")
    s = s[2:] if s[:2] in ("R-", "S-") else s
    return s.replace("(", " ").replace(")", "").replace("·", " ")


def _pct(x) -> str:
    return f"{x * 100:+.0f}%" if isinstance(x, (int, float)) else "缺"


def advice_lines(item: dict | None) -> list[tuple[str, str]]:
    """一档的版型建议 → [(项, 句)]：任九主形、倍投、14 场、分析价值、样本内最好的另一形。只排版。"""
    if not item or not isinstance(item.get("advice"), dict):
        return []
    a, shapes = item["advice"], item.get("shapes") or {}
    main = shapes.get(a.get("main")) or {}
    n = item.get("n")
    lines = [("任九主形", f"{_short(a.get('main'))}{'（本档换形）' if a.get('switched') else ''}："
                       f"本档 {main.get('hits', '缺')}/{main.get('n', '缺')} 期中，中时奖金中位 "
                       f"¥{main.get('med_prize', 0):,.0f}，去掉最大一注后回报率 {_pct(main.get('roi_ex_top'))}")]
    lines.append(("倍投", f"可以，{a['mult']}" if a.get("mult") else
                  f"不倍投（判据要主形本档去掉最大一注后回报率 >0 且中 ≥5 次；本档 {_pct(main.get('roi_ex_top'))}、"
                  f"{main.get('hits', '缺')} 次）"))
    hits = a.get("sfc_hits") or {}
    exp = a.get("sfc_exp") or {}
    one = next((k for k in hits if "14单" in k), None)
    sfc_txt = (f"本档 14 场单式一等 {hits[one]}/{n}（按市场价预期 {exp.get(one, 0):.2f} 次）" if one else "")
    best = max((k for k in hits if k != one), key=lambda k: hits[k], default=None)
    if best:
        sfc_txt += f"；复式里一等最多的 {_short(best)} {hits[best]}/{n}"
    lines.append(("14 场", f"可以冲：{_short(a['sfc'])}" if a.get("sfc") else f"不冲（{sfc_txt}）"))
    pred = a.get("pred_prize")
    lines.append(("分析价值", f"{a.get('analysis', '缺')}"
                  + (f"（这一档中一次任九单注按回归约 ¥{pred:,.0f}：越难，研究对的一格越值钱；这是描述，不是回测出的研究价值）"
                     if isinstance(pred, (int, float)) else "")))
    if a.get("best_alt") and not a.get("switched"):
        lines.append(("样本内另一形", f"{_short(a['best_alt'])} 去掉最大一注 {_pct(a.get('best_alt_ex_top'))}"
                      f"（2单7双 {_pct((shapes.get('R-2单7双') or {}).get('roi_ex_top'))}）——同档配对差的区间含 0，不够换形"))
    return lines


def shape_key(faces: Mapping[str, str]) -> tuple[str, int, int, int] | None:
    """票面 →（通道, 单, 双, 包）。9 场是任九、14 场是胜负彩，别的 → None。"""
    widths = [len(str(f)) for f in faces.values()]
    channel = {9: "renjiu", 14: "sfc"}.get(len(widths))
    if channel is None or any(w not in (1, 2, 3) for w in widths):
        return None
    return channel, widths.count(1), widths.count(2), widths.count(3)


def history_for(shape: Mapping, ref: dict | None) -> dict | None:
    """包里的一种票形 → 它在回测里的机械重放成绩（`ref["shapes"]` 的一项）。

    认法：标签带「白防线」→ 同通道白防线形，取预算不低于票价的最小一档（¥256 / ¥512 / ¥768；
    没有价取 ¥256）；带「丢光」→ 丢光 C，有帽与参考文件 `slip_cap` 相同的那条就取它（¥800 版是
    帽 800），否则取第一条；带「初稿」→ 没有机械同形（研究处方形重放不了）；其余按（通道, 单,
    双, 包）找 `kind=plain`、不倍投的那一形（¥800 版有 2单6双1包 等含包形）。找不到 → None。"""
    if not ref or not isinstance(ref.get("shapes"), dict):
        return None
    label = str(shape.get("label") or "") + str(shape.get("role") or "")
    key = shape_key(shape.get("faces") or {})
    if key is None or "初稿" in label:
        return None
    channel = key[0]
    entries = [{"name": name, **v} for name, v in ref["shapes"].items() if isinstance(v, dict)]
    price = shape.get("price")
    if "白防线" in label:
        lines = sorted((x for x in entries if x.get("kind") == "white_line"
                        and x.get("channel") == channel
                        and isinstance(x.get("budget"), (int, float))),
                       key=lambda x: x["budget"])
        floor = price if isinstance(price, (int, float)) else 256
        return next((x for x in lines if x["budget"] >= floor), lines[-1] if lines else None)
    if "丢光" in label:
        drops = [x for x in entries if x.get("kind") == "drop_c"]
        same_cap = (x for x in drops if x.get("cap") == ref.get("slip_cap"))
        return next(same_cap, drops[0] if drops else None)
    return next((x for x in entries if x.get("kind") == "plain" and x.get("mult", 1) == 1
                 and (x.get("channel"), x.get("singles"), x.get("doubles"), x.get("packs"))
                 == key), None)
