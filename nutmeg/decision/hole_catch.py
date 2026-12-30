# ruff: noqa: E501  （登记原文与说明一行一句，不折行）
"""两条前瞻实验（Jun 2026-12-19「两条都登记」）：只记数、只展示，不改任何票面规则、档位、许可与定稿。

来历：终审人工读法历史回测（`experiments/final_review_backtest.py`，报告
`.nutmeg-data/reports/2026-12-19-final-review-backtest.md`，26152–26185 共 34 期 474 场）顺带看到的两条：

- **甲 洞不在热门**：研究的洞不在热门一方时，热门开得比市场预期多（166 场开 104，市场预期 89.5；
  对照洞在热门 300 场开 163，预期 162.1）。
- **乙 对手抓不住**：「洞不在热门，或研究把翻车面标成弱」这组，热门没赢时开平 47/79（59%），
  另一组 61/125（49%），市场条件预期 51% / 49%，Fisher p≈0.15。

两条都是样本内、未做多重比较校正的结果，只作背景，**不计入前瞻计数**。这里冻结口径：分组判据、
热门定义与市场预期的算法就是回测用的那一段（回测脚本从这里 import，同一份代码），
`experiments/hole_catch_threshold.py` 用 26152–26185 重算，必须与报告逐数对上。

- 期计数账（`retro tally auto` 机械算，开奖后记，`issue_tallies.mechanical` 调 `tallies`）：
  `hole_fav.out|in|gap`、`catch_draw.no|yes|gap`，**26188 起记**，26187 及以前不回填。
- 第一次读数门槛（`READ_AT`，`experiments/hole_catch_threshold.py` 算，Jun 2026-12-19 定）：之前
  `retro tally show`、`retro loop` 与分析包页面只显示进度，不出开出数（`issue_tallies.BLIND_PREFIXES`）。
- 分析包页面：底稿末尾一节并排写两条的进度与离门槛还差多少（`page_html`），标「实验，未进规则」；
  不进首页推荐票的理由、不进决策层。
- RSI 内核正式登记（Jun 2026-12-19「现在就走正式登记」）：甲＝F23、乙＝F24（原件
  `experiments/registry/F23.json`、`F24.json`）。**一份数据两处读**：计数账（`experiments/issue-tallies.jsonl`
  里本模块 `tallies` 写的行）是唯一数据；`retro tally show`、分析包页面与内核结账（`rsi grade --exp F23|F24`
  → `rsi_grading.grade_f23_prospective` / `grade_f24_prospective` → 本模块 `reading`）都只读这份账，
  内核不另算一遍逐场，所以两边的数不会分家。
"""
from __future__ import annotations

from nutmeg.decision.zucai_official import VOID

FROM = 26188
"""前瞻计数从这一期起记（Jun 2026-12-19）；26187 及以前不计入。"""

READ_AT = {"hole_fav": 240, "catch_draw": 260}
"""第一次读数门槛（主组累计场数）：Jun 2026-12-19「按建议：240 场和 260 场」。由 `experiments/hole_catch_threshold.py` 算——
n＝(1.96＋0.84)²·v̄/δ²（双侧 95% 区间、功效 80%；v̄、δ 取回测主组：甲 0.233、+8.7/100 → 240；
乙 0.247、+8.6/100 → 260），再取到 10 的倍数，模拟核对功效 81%。δ 是样本内、事后挑出的效应，真实效应
只有一半时功效约 30%。按回测期速度（每期约 4.9 / 2.3 场、每周约 4.7 期）甲约 50 期、乙约 112 期。
登记进内核后改门槛＝改判据，走 `rsi amend` / 新 epoch，不在这里直接改。"""

EXP_ID = {"hole_fav": "F23", "catch_draw": "F24"}
"""RSI 内核里的实验号（Jun 2026-12-19「现在就走正式登记」）。"""

FACES = ("3", "1", "0")
DOG = {"3": "0", "0": "3"}


# —— 冻结口径（回测脚本从这里 import；改了就是另一个实验） ————————————————————————

def hole_in_fav(row: dict, fav: str | None) -> str:
    """洞在不在热门（旁车 `hole` 第一段）：锚方 / 两边 → 在；弱方 / 无 → 不在；写主队 / 客队按热门在哪边；
    别的 → 缺。"""
    head = str(row.get("hole") or "").split("·")[0].strip()
    if head.startswith("锚方") or head.startswith("两边"):
        return "在热门"
    if head.startswith("弱方") or head.startswith("无"):
        return "不在热门"
    if head.startswith("主队") and fav:
        return "在热门" if fav == "3" else "不在热门"
    if head.startswith("客队") and fav:
        return "在热门" if fav == "0" else "不在热门"
    return "缺"


def flip_label(row: dict) -> str | None:
    """旁车 `flip`「弱方·标签·…」的标签段：弱 → 弱；含强 / 真实 → 真实/强；认不出 → None。"""
    parts = str(row.get("flip") or "").split("·")
    if len(parts) < 2:
        return None
    lab = parts[1]
    if lab.startswith("弱"):
        return "弱"
    if "强" in lab or "真实" in lab:
        return "真实/强"
    return None


def catch_group(hole: str, label: str | None) -> str | None:
    """乙的分组：洞不在热门 或 翻车面标签弱 → 不能（对手抓不住）；两样都缺 → None；其余 → 能。"""
    if hole == "缺" and label is None:
        return None
    return "不能" if hole == "不在热门" or label == "弱" else "能"


def market(row: dict, leg: dict | None) -> tuple[str, dict[str, float]] | None:
    """(热门面, {面: 概率})：价取旁车 `market` 优先、再退 legs-base `fair`（`final_review.price`）；
    热门＝三面最大的面，平局最大不算热门（`final_review.fav_of`）。没价或没热门 → None。"""
    from nutmeg.decision.final_review import fav_of, price

    p = price(row, leg)
    fav = fav_of(row, leg)
    if not p or fav not in DOG:
        return None
    return fav, {f: p[f] / 100 for f in FACES}


def fav_expect(p: dict[str, float], fav: str) -> float:
    """甲的市场预期：热门的去水概率。"""
    return p[fav]


def draw_share_expect(p: dict[str, float], fav: str) -> float:
    """乙的市场条件预期：热门没赢时开平的概率＝平 /（平＋冷）。"""
    return p["1"] / (p["1"] + p[DOG[fav]])


# —— 逐场与期计数 —————————————————————————————————————————————————

def cells(packet: dict, legs: dict, results: list[str]) -> list[dict]:
    """一期每场（作废场不计）→ {no, opened, fav, p, hole, label, catch}；没价或没热门的场
    `fav`＝None（记缺）。与回测的 `match_rows` 同一个取场法。"""
    legs = legs if isinstance(legs, dict) else {}
    out = []
    for row in packet.get("rows") or []:
        if not isinstance(row, dict) or not str(row.get("no", "")).isdigit():
            continue
        no = str(int(row["no"]))
        if int(no) > len(results) or results[int(no) - 1] == VOID:
            continue
        got = market(row, legs.get(no))
        if got is None:
            out.append({"no": no, "opened": results[int(no) - 1], "fav": None, "p": None,
                        "hole": None, "label": None, "catch": None})
            continue
        fav, p = got
        hole, label = hole_in_fav(row, fav), flip_label(row)
        out.append({"no": no, "opened": results[int(no) - 1], "fav": fav, "p": p,
                    "hole": hole, "label": label, "catch": catch_group(hole, label)})
    return out


def late_packet(packet: dict, sale_deadline) -> str | None:
    """包不是停售前落盘的 → 原因（「包在停售后落盘…」）；停售前落盘 → None。读不出时刻也算不计
    （与 `packet_doc.licence_passed` / F21 同一条：赛后重建的包可能看过赛果）。"""
    from nutmeg.decision.bj_time import parse_bj

    built, closes = parse_bj(packet.get("built_at")), parse_bj(sale_deadline)
    if built is None or closes is None:
        return f"包的落盘时刻或停售时刻读不出（built_at={packet.get('built_at')}，停售={sale_deadline}），整期不计"
    if built >= closes:
        return f"包在停售后落盘（built_at={packet.get('built_at')}，停售={sale_deadline}），整期不计"
    return None


COUNTERS = ("hole_fav.out", "hole_fav.in", "hole_fav.gap", "catch_draw.no", "catch_draw.yes",
            "catch_draw.gap")


def tallies(issue: str, packet: dict, legs: dict, results: list[str], *, source: str,
            start: int | None = FROM, sale_deadline: str | None = None) -> list[dict]:
    """期计数账六项（`issue_tallies.record` 的参数字典，由调用方套 `record`）：

    - 甲 `hole_fav.out`＝洞不在热门的场：热门开出 / 场（`expected`＝热门去水概率之和）；
      `hole_fav.in`＝洞在热门的场（对照，同口径）；`hole_fav.gap`＝缺 / 场（洞位认不出、没价、平局最大；
      没价或平局最大的场谈不上热门没赢，乙不再重复记）。
    - 乙 `catch_draw.no`＝对手抓不住组（洞不在热门或翻车面标弱）里热门没赢的场：开平 / 场
      （`expected`＝平 /（平＋冷）之和）；`catch_draw.yes`＝另一组（对照）；`catch_draw.gap`＝
      缺 / 热门没赢的场（洞位与翻车面标签都认不出、分不了组）。
    主组与对照组带 `variance`＝各场 p(1−p) 之和（内核结账算区间用）。
    一项没有场记 0/0 并写明。缺的场写进备注，不补默认值。`start` 以前的期 / 开奖串不是 14 场 → []。
    前瞻记数（`start` 不是 None）只认停售前落盘的包：否则六项都记成只有文字的行（整期不计，原因写明）。
    `start=None` 只给回测重算用（不进账、不看落盘时刻，与回测报告同口径）。"""
    if start is not None and (not str(issue).isdigit() or int(issue) < start):
        return []
    if len(results) != 14:
        return []
    if start is not None and (why := late_packet(packet, sale_deadline)):
        return [{"counter": c, "hits": None, "total": None, "note": why, "source": source}
                for c in COUNTERS]
    ms = cells(packet, legs, results)
    priced = [m for m in ms if m["fav"]]
    nofav = [m["no"] for m in ms if not m["fav"]]

    def one_a(m) -> str:
        return f"{m['no']} 热{m['fav']} 开{m['opened']}{'✓' if m['opened'] == m['fav'] else '✗'}"

    def one_b(m) -> str:
        return f"{m['no']} 开{m['opened']}"

    def rec(counter, got, hit, exp, fmt, empty) -> dict:
        e = sum(exp(m) for m in got)
        note = ("、".join(fmt(m) for m in got) + f"；市场预期 {e:.2f}") if got else empty
        return {"counter": counter, "hits": sum(hit(m) for m in got), "total": len(got),
                "expected": e if got else None,
                "variance": sum(exp(m) * (1 - exp(m)) for m in got) if got else None,
                "note": note, "source": source}

    a_out = [m for m in priced if m["hole"] == "不在热门"]
    a_in = [m for m in priced if m["hole"] == "在热门"]
    a_gap = [f"{m['no']}（洞位缺）" for m in priced if m["hole"] == "缺"] + [f"{n}（没价或平局最大）" for n in nofav]
    won = lambda m: m["opened"] == m["fav"]  # noqa: E731
    p_fav = lambda m: fav_expect(m["p"], m["fav"])  # noqa: E731
    fails = [m for m in priced if not won(m)]
    b_no = [m for m in fails if m["catch"] == "不能"]
    b_yes = [m for m in fails if m["catch"] == "能"]
    b_gap = [f"{m['no']}（洞位与翻车面标签都缺）" for m in fails if m["catch"] is None]
    drew = lambda m: m["opened"] == "1"  # noqa: E731
    q = lambda m: draw_share_expect(m["p"], m["fav"])  # noqa: E731
    return [
        rec("hole_fav.out", a_out, won, p_fav, one_a, "本期没有洞不在热门的场"),
        rec("hole_fav.in", a_in, won, p_fav, one_a, "本期没有洞在热门的场"),
        {"counter": "hole_fav.gap", "hits": len(a_gap), "total": len(ms),
         "note": "缺：" + "、".join(a_gap) if a_gap else "本期没有缺", "source": source},
        rec("catch_draw.no", b_no, drew, q, one_b, "本期抓不住组没有热门没赢的场"),
        rec("catch_draw.yes", b_yes, drew, q, one_b, "本期另一组没有热门没赢的场"),
        {"counter": "catch_draw.gap", "hits": len(b_gap), "total": len(fails),
         "note": "缺：" + "、".join(b_gap) if b_gap else "本期没有缺", "source": source},
    ]


# —— 事前登记（Jun 2026-12-19「两条都登记」；读数前不改） ——————————————————————————

REGISTRATION = {
    "hole_fav": {
        "name": "洞不在热门时，热门开得比市场预期多",
        "hypothesis": "研究写的洞不在热门一方（洞在弱方，或没有洞）时，热门实际开出的比例高于市场去水概率给的预期。",
        "groups": "热门＝市场三面最大的面（出包时记下的市场价优先，没有再用基础盘口的去水价；平局最大的场没有热门，记缺）。洞位读分析包「洞」一栏的第一段：锚方 / 两边 → 洞在热门；弱方 / 无 → 洞不在热门；主队 / 客队按热门在哪边；认不出 → 缺。作废场不计。只认停售前落盘的分析包：包在停售后才落盘（赛后重建过）的期整期不计，写明原因。",
        "primary": "洞不在热门组：热门开出场数 − 市场预期（各场热门去水概率之和），折成每 100 场多开几场，带 95% 区间（正态近似，方差＝各场 p(1−p) 之和）。",
        "baseline": "市场预期（多开 0 场）；对照组＝洞在热门组，同一口径并排记。",
        "from": FROM,
        "read_at": "洞不在热门组累计满 {n} 场（不按期数；Jun 2026-12-19「按建议：240 场和 260 场」）",
        "read_at_how": "按回测主组算：每场方差均值 0.233、样本内每 100 场多开 8.7 场，双侧 95% 区间、功效 80% 要 240 场；真实效应只有一半时功效约三成。按回测期速度约 50 期（三月初）。",
        "unit": "场洞不在热门",
        "verdict": "只判一次，在第一次满门槛的那期复盘后判（按期号顺序累计，算到让主组首次满门槛的那一期为止，之后的期不进这次读数）：区间下界 ≥ 0 → 偏差还在；区间上界 < 0 → 方向反了；其余 → 看不出。对照组同样给区间，只作参照。到期仍不满门槛记作到期、不判方向。",
        "forbidden": "读数前不改分组口径、热门定义、市场预期算法与门槛；不进任何规则、档位、许可、默认动作、定稿与推荐票的理由；不提前看开出数（账照记，页面、复盘命令与实验结账在满门槛前都只显示进度）。",
        "background": "样本内（26152–26185，34 期 474 场，未做多重比较校正）：洞不在热门 166 场，热门开 104，市场预期 89.5（z +2.33）；洞在热门 300 场，开 163，预期 162.1；缺 8 场。只作背景，不计入前瞻计数。",
        "authorization": "Jun 2026-12-19「两条都登记」；门槛 Jun 2026-12-19「按建议：240 场和 260 场」；正式登记 Jun 2026-12-19「现在就走正式登记」",
    },
    "catch_draw": {
        "name": "对手抓不住时，热门没赢多半是平",
        "hypothesis": "「对手抓不住」组（洞不在热门，或研究把翻车面标成弱）里热门没赢的场，开平的比例高于市场条件预期。",
        "groups": "热门＝市场三面最大的面（出包时记下的市场价优先，没有再用基础盘口的去水价；平局最大的场没有热门，记缺）。洞位读分析包「洞」一栏的第一段：锚方 / 两边 → 洞在热门；弱方 / 无 → 洞不在热门；主队 / 客队按热门在哪边；认不出 → 缺。翻车面标签读分析包「翻车面」一栏的第二段：以「弱」开头 → 弱；含「强」或「真实」→ 真实/强；认不出 → 缺。洞不在热门或标签弱 → 抓不住组；洞位与标签都缺 → 缺；其余 → 另一组。只看热门没赢的场，作废场不计。只认停售前落盘的分析包：包在停售后才落盘（赛后重建过）的期整期不计，写明原因。",
        "primary": "抓不住组热门没赢的场：开平场数 − 市场条件预期（各场 平 /（平＋冷）之和），折成每 100 场多平几场，带 95% 区间（正态近似，方差＝各场 q(1−q) 之和，q＝平 /（平＋冷））。",
        "baseline": "市场条件预期（多平 0 场）；对照组＝另一组热门没赢的场，同一口径并排记；两组之差只作参照。",
        "from": FROM,
        "read_at": "抓不住组热门没赢的场累计满 {n} 场（不按期数；Jun 2026-12-19「按建议：240 场和 260 场」）",
        "read_at_how": "按回测主组算：每场方差均值 0.247、样本内每 100 场多平 8.6 场，双侧 95% 区间、功效 80% 要 260 场；真实效应只有一半时功效约三成。按回测期速度约 112 期（六月初）。",
        "unit": "场抓不住组热门没赢",
        "verdict": "只判一次，在第一次满门槛的那期复盘后判（按期号顺序累计，算到让主组首次满门槛的那一期为止，之后的期不进这次读数）：区间下界 ≥ 0 → 偏平还在；区间上界 < 0 → 方向反了；其余 → 看不出。到期仍不满门槛记作到期、不判方向。对照组同样给区间，只作参照。",
        "forbidden": "读数前不改分组口径、热门定义、市场条件预期算法与门槛；不进任何规则、档位、许可、默认动作、定稿与推荐票的理由；不提前看开出数（账照记，页面、复盘命令与实验结账在满门槛前都只显示进度）；另外不改「对手能不能抓」的机械读法与终审里各条判据的展示。",
        "background": "样本内（同一批 474 场）：抓不住组 220 场，热门没赢 79 场开平 47（59%），市场条件预期 51%；另一组 254 场，热门没赢 125 场开平 61（49%），预期 49%；Fisher p≈0.15，去掉停售后落盘的三期 p≈0.30。只作背景，不计入前瞻计数。",
        "authorization": "Jun 2026-12-19「两条都登记」；门槛 Jun 2026-12-19「按建议：240 场和 260 场」；正式登记 Jun 2026-12-19「现在就走正式登记」",
    },
}
"""两条的事前登记原文（26188 起算）。`read_at` 里的 {n} 取 `READ_AT`。"""

PREFIX = {"hole_fav": "hole_fav.", "catch_draw": "catch_draw."}
MAIN = {"hole_fav": "hole_fav.out", "catch_draw": "catch_draw.no"}
CONTROL = {"hole_fav": "hole_fav.in", "catch_draw": "catch_draw.yes"}
GAP = {"hole_fav": "hole_fav.gap", "catch_draw": "catch_draw.gap"}


def progress(rows: list[dict], issue: str | None = None) -> dict[str, dict]:
    """每条 → {n, gate, left, issues, control, gap, last}：只数场数，不碰开出数（门槛前不看）。
    `issue` 给了就只数这一期及以前的账（旧页重排不显示之后的期）。"""
    keep = [r for r in rows if str(r.get("issue", "")).isdigit() and int(r["issue"]) >= FROM
            and (issue is None or int(r["issue"]) <= int(issue)) and r.get("total") is not None]
    out = {}
    for exp in REGISTRATION:
        main = [r for r in keep if r["counter"] == MAIN[exp]]
        n = sum(int(r["total"]) for r in main)
        out[exp] = {"n": n, "gate": READ_AT[exp], "left": max(0, READ_AT[exp] - n),
                    "issues": len({r["issue"] for r in main}),
                    "control": sum(int(r["total"]) for r in keep if r["counter"] == CONTROL[exp]),
                    "gap": sum(int(r["hits"]) for r in keep if r["counter"] == GAP[exp]),
                    "last": max((r["issue"] for r in main), default=None, key=int)}
    return out


def ledger_rows() -> list[dict] | None:
    """仓库里的计数账（`issue_tallies.LEDGER`，按仓库根目录找，不靠当前目录）；读不了 → None。"""
    from pathlib import Path

    from nutmeg.decision import issue_tallies

    try:
        return issue_tallies.load(Path(__file__).resolve().parents[2] / issue_tallies.LEDGER)
    except (OSError, ValueError):
        return None


Z975 = 1.959964


def _sum_rows(got: list[dict]) -> dict:
    n = sum(int(r["total"]) for r in got)
    hits = sum(int(r["hits"]) for r in got)
    exp = sum(float(r.get("expected") or 0.0) for r in got)
    if any(int(r["total"]) and not isinstance(r.get("variance"), (int, float)) for r in got):
        bad = sorted({r["issue"] for r in got if int(r["total"]) and not isinstance(r.get("variance"), (int, float))}, key=int)
        raise ValueError(f"计数账这几期缺 variance：{'、'.join(bad)}——先重跑 `nutmeg retro tally auto --issue <期>`")
    var = sum(float(r.get("variance") or 0.0) for r in got)
    if not n:
        return {"n": 0, "hits": hits, "expected": exp, "variance": var, "metric_pp": 0.0,
                "ci_low_pp": 0.0, "ci_high_pp": 0.0}
    metric = (hits - exp) / n * 100
    half = Z975 * var ** 0.5 / n * 100
    return {"n": n, "hits": hits, "expected": exp, "variance": var, "metric_pp": metric,
            "ci_low_pp": metric - half, "ci_high_pp": metric + half}


def reading(rows: list[dict], exp: str, *, n_min: int | None = None, issue_from: int = FROM,
            keep=None) -> dict:
    """登记的主要读数（冻结；内核结账 `rsi_grading.grade_f23_prospective` / `grade_f24_prospective`
    与复盘只调这一份）：只读计数账里本模块写的行，不重算逐场。

    - 期：`issue_from` 起、有数的行（整期不计的只有文字的行跳过），`keep(期号)` 为假的跳过（到期之后的期）；
      按期号顺序累计主组场数，**算到让主组首次满 `n_min` 的那一期为止**，之后的期不进这次读数——
      什么时候结账都是同一批期（只判一次）。
    - 主组：开出 − 市场预期，折成每 100 场（pp）；95% 区间＝± 1.96·√Σp(1−p) / n（正态近似）。
    - 对照组：同一批期、同一口径，只作参照。
    → {exp, issues, n, hits, expected, variance, metric_pp, ci_low_pp, ci_high_pp, crossed, control}"""
    main_key, control_key = MAIN[exp], CONTROL[exp]
    usable = [r for r in rows if str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from
              and r.get("total") is not None and r.get("hits") is not None
              and (keep is None or keep(str(r["issue"])))]
    main = sorted((r for r in usable if r["counter"] == main_key), key=lambda r: int(r["issue"]))
    picked, n = [], 0
    for r in main:
        if n_min is not None and n >= n_min:
            break
        picked.append(r)
        n += int(r["total"])
    issues = [r["issue"] for r in picked]
    control = [r for r in usable if r["counter"] == control_key and r["issue"] in set(issues)]
    out = {"exp": exp, "issues": issues, **_sum_rows(picked),
           "crossed": n_min is not None and n >= n_min, "control": _sum_rows(control)}
    return out


def page_html(issue: str, rows: list[dict] | None, *, calm: dict | None = None) -> str:
    """分析包页面底稿末尾一节：各条并排写进度与离门槛还差多少（2026-12-20 起第三栏是 `dissent`，26189 起换成 `dissent_b`）。`FROM` 以前的期 → ""。
    `rows` 是计数账（读不到 → None，写明）；`calm` 是 F32 的进度（`upset_calm.page_progress`，读样本表）。只写场数，不写开出数。"""
    from html import escape as e

    if not str(issue).isdigit() or int(issue) < FROM:
        return ""
    head = (f'<section id="lab"><style>{CSS}</style><h2>前瞻实验（实验，未进规则）</h2>'
            f'<p class="lead">回测与复盘里看到的几条规律，从第 {FROM} 期起每期开奖后机器记数，攒满门槛只读一次。'
            "只记数、只展示：不进推荐票、定稿、许可与任何规则，读数前不作任何票面的理由；满门槛前不显示开出数。</p>")
    if rows is None:
        return head + '<p class="notice">计数账读不到，进度这一期写缺。</p></section>'
    got = progress(rows, issue)
    cols = []
    for exp, reg in REGISTRATION.items():
        g = got[exp]
        state = "已满门槛，等复盘读数" if g["left"] == 0 else f"还差 {g['left']} 场"
        since = f"已记 {g['issues']} 期，记到第 {g['last']} 期" if g["last"] else "还没有开奖记数的期"
        cols.append(
            f'<div class="lab-col"><h3>{e(reg["name"])}</h3>'
            f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} {e(reg["unit"])}｜{e(state)}</p>'
            f'<p class="sub">{e(since)}；对照组 {g["control"]} 场；缺数据 {g["gap"]} 场（不补默认值）。</p>'
            f'<details class="sec"><summary>登记原文</summary><dl>'
            f'<dt>假设</dt><dd>{e(reg["hypothesis"])}</dd>'
            f'<dt>分组</dt><dd>{e(reg["groups"])}</dd>'
            f'<dt>主要读数</dt><dd>{e(reg["primary"])}</dd>'
            f'<dt>对照</dt><dd>{e(reg["baseline"])}</dd>'
            f'<dt>门槛</dt><dd>{e(reg["read_at"].format(n=g["gate"]))}。{e(reg["read_at_how"])}</dd>'
            f'<dt>怎么判</dt><dd>{e(reg["verdict"])}</dd>'
            f'<dt>读数前不做</dt><dd>{e(reg["forbidden"])}</dd>'
            f'<dt>回测背景</dt><dd>{e(reg["background"])}</dd>'
            f"</dl></details></div>")
    from nutmeg.decision import (  # 第三栏：终审与异议方（F25 到 26188；26189 起 F25b）
        dissent,
        dissent_b,
    )

    cols.append((dissent_b if dissent_b.shows(issue) else dissent).page_column(issue, rows))
    from nutmeg.decision import collapse_team  # 第四栏：被说崩塌的队（F26，26189 起）

    if collapse_team.shows(issue):
        cols.append(collapse_team.page_column(issue, rows))
    from nutmeg.decision import win_path  # 第五栏：弱方赢球路径（F31，26191 起）

    if win_path.shows(issue):
        cols.append(win_path.page_column(issue, rows))
    from nutmeg.decision import upset_calm  # 第六栏：翻车面「放心」档（F32，26191 起）

    if upset_calm.shows(issue):
        cols.append(upset_calm.page_column(issue, calm))
    from nutmeg.decision import two_paths_watch  # 第七栏：两条路写法不同的场（F33，26191 起）

    if two_paths_watch.shows(issue):
        cols.append(two_paths_watch.page_column(issue, rows))
    from nutmeg.decision import d0_hits_watch  # 第八栏：初稿 D0 中的次数（F34，27001 起）

    if d0_hits_watch.shows(issue):
        cols.append(d0_hits_watch.page_column(issue, rows))
    from nutmeg.decision import story_price  # 第九栏：故事响、价不跟（F37，27001 起）

    if story_price.shows(issue):
        cols.append(story_price.page_column(issue, rows))
    from nutmeg.decision import fav_miss  # 第十栏：热门不胜三档（F38，27001 起）

    if fav_miss.shows(issue):
        cols.append(fav_miss.page_column(issue, rows))
    return head + f'<div class="lab-grid">{"".join(cols)}</div></section>'


CSS = """
#lab .lab-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:12px}
#lab .lab-col{border:1px solid var(--line,#ddd);border-radius:8px;padding:10px 12px}
#lab .lab-col h3{margin:0 0 6px;font-size:15px}
#lab .lab-n{margin:0 0 4px}
#lab .lab-n b{font-size:20px}
#lab dl{margin:6px 0 0}
#lab dt{font-weight:600;margin-top:6px}
#lab dd{margin:2px 0 0}
"""
