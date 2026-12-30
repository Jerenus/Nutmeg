# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F34「任九初稿 D0 中的次数，比按价该中的多吗」（Jun 2026-12-30「登记成前瞻观察」「190 期」
「遮住累计，逐期表照常给」「看 D0 自己，按价票并排」）。

登记原文只有一份：`experiments/registry/F34.json`（页面的「登记原文」也从那里读）。`issue_tallies.mechanical` 记
`d0hit.*`，累计满门槛前只显示期数；逐期表由 `judgment final-retro` 出（`retro_lines`），只写那一期；
`rsi grade --exp F34` → `rsi_grading.grade_f34_prospective` → 本模块 `reading`。

计数口径（登记后、读数前不改），只读 `<期>-draft-d0.json`（研究齐后第一次落盘的那版，整期重研也不换），不退回 `draft.json`：
- **主读数 `d0hit.d0`**：标「初稿」的任九那一张，九场全盖中官方开奖＝中，一期最多一次。
  该中＝`slip_group.p_all`，价用 D0 文件自己冻住的 `legs.*.belief`（组票那一刻的去水价），不读停售后还会刷新的 `legs-base`。
- **按价票 `d0hit.price`**：同一份价、注数不超过 D0 的 `two_paths.best_single`（穷举，赛后照样算得出同一张）。
- **并排，不单独判**：`d0hit.diff` 两张多中次数之差（方差按两张票同时中的概率算，不当成互相独立）；`d0hit.d0_beta` 换去水指数
  `BETA` 后的该中；`d0hit.d0_late` 用旁车 `two_paths.fair`（停售前写的那份价）算的该中。
- **整期记缺、不补、不算进期数**：没有 D0 文件；D0 是回填的；组票或定版不早于停售；组票规则或帽不是登记的那一套；
  没有九场的「初稿」；14 场的价不齐；D0 选到作废场。只有按价票选到作废场时，主读数照计，按价票与差记缺。
"""
from __future__ import annotations

import json
import math
from html import escape as e
from pathlib import Path

from nutmeg.data.prices import devig_power
from nutmeg.decision import double_basis as db
from nutmeg.decision import draft_d0, slip_group
from nutmeg.decision import two_paths as tp
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.zucai_official import VOID

EXP_ID = "F34"
FROM = 27001
"""计数起点（2026 年最后一期是 26190）：27001 的 D0 在登记之后才定版。冬歇的场照常计。"""
READ_AT = 190
"""第一次读数门槛（期；Jun 2026-12-30「190 期」）。"""
RULE, CAP_YUAN = "prescription_faithful", 512
"""登记时的初稿组票规则与帽（`zucai_draft`）。改了就不再计进这条，另开一条。"""
BETA = 1.0909
"""去水指数：`experiments/prescreen/2026-11-16-devig-exponent.json` 的 betas_applied.M1（外部样本定的）。"""
Z975 = 1.959964
REGISTRY = Path(__file__).resolve().parents[2] / "experiments" / "registry" / "F34.json"

PREFIX = "d0hit."
MAIN = "d0hit.d0"
COUNTERS = (MAIN, "d0hit.price", "d0hit.diff", "d0hit.d0_beta", "d0hit.d0_late", "d0hit.gap")
_NOTE = "前瞻实验 F34："
COUNTER_NOTES = {
    MAIN: _NOTE + "主读数，初稿 D0 任九中 / 期（带按价该中；27001 起）",
    "d0hit.price": _NOTE + "同注数按价票中 / 期（带按价该中）",
    "d0hit.diff": _NOTE + "D0 比按价票多中的次数（可为负）/ 期（带该中之差）",
    "d0hit.d0_beta": _NOTE + f"D0 中 / 期（该中换去水指数 {BETA} 重算）",
    "d0hit.d0_late": _NOTE + "D0 中 / 期（该中按 two_paths 那份停售前的价）",
    "d0hit.gap": _NOTE + "整期记缺：记缺的期 / 期",
}


# —— 一期 ——————————————————————————————————————————————————————————

def _fair(legs: dict | None, key: str) -> dict[str, dict]:
    return db.fair_of({n: {"fair": (leg or {}).get(key)} for n, leg in (legs or {}).items() if isinstance(leg, dict)})


def case(doc: dict | None, results: list[str], sale_deadline) -> tuple[dict | None, str | None]:
    """→ ({faces, notes, fair}, None) 或 (None, 整期记缺的原因)。"""
    if not doc:
        return None, "没有 D0 文件"
    of, closes = doc.get("d0_of") or {}, parse_bj(sale_deadline)
    if of.get("backfilled_from"):
        return None, "D0 是回填的"
    if closes is None:
        return None, "读不到停售时刻"
    for name, raw in (("组票", doc.get("built_at")), ("定版", of.get("frozen_at"))):
        at = parse_bj(raw)
        if at is None or at >= closes:
            return None, f"D0 {name}不早于停售（{raw}）"
    cand = draft_d0.initial(doc)
    if not cand or len(cand["faces"]) != 9 or not all(f and set(f) <= set("310") for f in cand["faces"].values()):
        return None, "D0 没有九场的任九「初稿」"
    if doc.get("rule") != RULE or cand.get("cap_yuan") != CAP_YUAN:
        return None, f"初稿规则或帽不是登记的那一套（{doc.get('rule')}，帽 {cand.get('cap_yuan')}）"
    fair = _fair(doc.get("legs"), "belief")
    if len(fair) != 14:
        return None, f"D0 文件里只有 {len(fair)} 场有价"
    faces = {db._no(n): f for n, f in cand["faces"].items()}
    if void := [n for n in faces if results[int(n) - 1] == VOID]:
        return None, f"D0 选到作废场（{'、'.join(void)}）"
    return {"faces": faces, "notes": math.prod(len(f) for f in faces.values()), "fair": fair}, None


def price_ticket(c: dict) -> dict[str, str]:
    """同一份价、注数不超过 D0 的按价票。"""
    return tp.best_single(c["fair"], sorted(c["fair"], key=int), c["notes"], pick=9)


def _right(faces: dict[str, str], results: list[str]) -> int:
    return sum(results[int(n) - 1] in f for n, f in faces.items())


def _late_fair(two_paths: dict | None, sale_deadline) -> dict | None:
    """旁车 `two_paths.fair`（{场: {3/1/0: 价}}），停售前写的才用。"""
    doc = two_paths if isinstance(two_paths, dict) else {}
    at, closes, fair = parse_bj(doc.get("at")), parse_bj(sale_deadline), doc.get("fair")
    if at is None or closes is None or at >= closes or not isinstance(fair, dict) or len(fair) != 14:
        return None
    return fair


def tallies(issue, doc: dict | None, two_paths: dict | None, results: list[str], *, source: str, sale_deadline=None) -> list[dict]:
    """期计数账各项（`issue_tallies.record` 的参数字典）。`FROM` 以前或开奖串不是 14 场 → []。"""
    if not (shows(issue) and len(results) == 14):
        return []
    c, why = case(doc, results, sale_deadline)
    if c is None:
        return [{"counter": k, "hits": 1 if k == "d0hit.gap" else None, "total": 1 if k == "d0hit.gap" else None,
                 "note": why, "source": source} for k in COUNTERS]
    out = []

    def rec(counter: str, hits: int, p: float, variance: float, note: str) -> None:
        out.append({"counter": counter, "hits": hits, "total": 1, "expected": p, "variance": variance, "note": note, "source": source})

    def gap(counter: str, note: str) -> None:
        out.append({"counter": counter, "hits": None, "total": None, "note": note, "source": source})

    faces, fair, price = c["faces"], c["fair"], price_ticket(c)
    right, p = _right(faces, results), slip_group.p_all([faces], fair)
    hit = int(right == 9)
    rec(MAIN, hit, p, p * (1 - p), f"{right}/9，{c['notes']} 注")
    if any(results[int(n) - 1] == VOID for n in price):
        gap("d0hit.price", "按价票选到作废场")
        gap("d0hit.diff", "按价票选到作废场")
    else:
        q, both = slip_group.p_all([price], fair), slip_group.p_all([faces, price], fair)
        other = _right(price, results)
        won = int(other == 9)
        rec("d0hit.price", won, q, q * (1 - q), f"{other}/9，{math.prod(len(f) for f in price.values())} 注")
        rec("d0hit.diff", hit - won, p - q, p * (1 - p) + q * (1 - q) - 2 * (both - p * q), f"D0 {right}/9，按价票 {other}/9")
    pb = slip_group.p_all([faces], {n: devig_power({k: 1 / v for k, v in f.items() if v > 0}, BETA) for n, f in fair.items()})
    rec("d0hit.d0_beta", hit, pb, pb * (1 - pb), f"去水指数 {BETA}")
    late = _late_fair(two_paths, sale_deadline)
    if late is None:
        gap("d0hit.d0_late", "旁车没有停售前写的 two_paths.fair")
    else:
        pl = math.prod(min(1.0, sum(float(late[n][f]) for f in face) / sum(map(float, late[n].values()))) for n, face in faces.items())
        rec("d0hit.d0_late", hit, pl, pl * (1 - pl), f"two_paths.fair（{two_paths['at']}）")
    out.append({"counter": "d0hit.gap", "hits": 0, "total": 1, "note": "能计", "source": source})
    return out


def retro_lines(issue, doc: dict | None, results: list[str], *, issue_doc: dict | None = None) -> list[str]:
    """一期的「初稿 D0 对同注数按价票」。只出这一期的数，不出累计。"""
    if not (shows(issue) and len(results) == 14):
        return []
    head = [f"**初稿 D0 对同注数按价票**（{FROM} 起；只记这一期，累计满门槛前不出）", ""]
    c, why = case(doc, results, (issue_doc or {}).get("sale_deadline"))
    if c is None:
        return [*head, f"本期记缺：{why}", ""]
    out = [*head, "| 票 | 注数 | 票面 | 对几场 | 中没中 | 按价该中 |", "|---|---|---|---|---|---|"]
    for name, faces in (("初稿 D0", c["faces"]), ("按价票", price_ticket(c))):
        void = [n for n in faces if results[int(n) - 1] == VOID]
        right = _right(faces, results)
        got = f"{right}/9 | {'中' if right == 9 else '没中'}" if not void else f"{right}/{9 - len(void)} | 记缺（选到作废场 {'、'.join(void)}）"
        text = "、".join(f"{n}:{faces[n]}" for n in sorted(faces, key=int))
        out.append(f"| {name} | {math.prod(len(f) for f in faces.values())} | {text} | {got} | {slip_group.p_all([faces], c['fair']) * 100:.1f}% |")
    return [*out, "", "价用 D0 组票那一刻的同一份；按价票的注数不超过 D0。一期的结果不说明哪张好。", ""]


# —— 主读数 ——————————————————————————————————————————————————————————

def _tails(ps: list[float], k: int) -> tuple[float, float]:
    """各期概率不同的「中 / 没中」相加：→ (P(次数 ≤ k), P(次数 ≥ k))。"""
    dist = [1.0]
    for p in ps:
        dist = [a * (1 - p) + b * p for a, b in zip([*dist, 0.0], [0.0, *dist], strict=True)]
    return sum(dist[:k + 1]), sum(dist[k:])


def exact_interval(ps: list[float], k: int) -> tuple[float, float]:
    """中了 k 次，真实该中次数的 95% 区间（两侧各 2.5%，不用正态近似）：各期概率在对数赔率上平移同一个量，
    找出 k 刚好落在尾部 2.5% 的两个平移，返回平移后的该中次数。"""
    def moved(d: float) -> list[float]:
        return [1 / (1 + math.exp(-(math.log(p / (1 - p)) + d))) if 0 < p < 1 else p for p in ps]

    def solve(left) -> float:
        lo, hi = -12.0, 12.0
        for _ in range(50):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if left(mid) else (lo, mid)
        return sum(moved(lo))

    low = 0.0 if k <= 0 else solve(lambda d: _tails(moved(d), k)[1] < 0.025)
    high = float(len(ps)) if k >= len(ps) else solve(lambda d: _tails(moved(d), k)[0] > 0.025)
    return low, high


def _of(rows: list[dict], counter: str, issues) -> list[dict]:
    keep = set(issues)
    return [r for r in rows if r.get("counter") == counter and r.get("total") is not None and str(r.get("issue")) in keep]


def _exact(rows: list[dict]) -> dict:
    n, hits, ps = len(rows), sum(int(r["hits"]) for r in rows), [float(r["expected"]) for r in rows]
    s = sum(ps)
    if not n:
        return {"n": 0, "hits": 0, "expected": 0.0, "metric_pp": 0.0, "ci_low_pp": 0.0, "ci_high_pp": 0.0}
    low, high = exact_interval(ps, hits)
    return {"n": n, "hits": hits, "expected": s, "metric_pp": (hits - s) / n * 100,
            "ci_low_pp": (low - s) / n * 100, "ci_high_pp": (high - s) / n * 100}


def qualifiers(rows: list[dict], issues: list[str]) -> list[str]:
    """读出「多」时必须一起写的两句（登记原文）：换去水指数后还是不是「多」；是不是 D0 独有。"""
    beta, diff = _exact(_of(rows, "d0hit.d0_beta", issues)), _of(rows, "d0hit.diff", issues)
    still = beta["n"] == len(issues) and beta["ci_low_pp"] >= 0
    first = (f"换去水指数 {BETA} 重算，该中 {beta['expected']:.1f} 次、实际中 {beta['hits']} 次（{beta['n']} 期）："
             + ("仍是「多」。" if still else "不再是「多」，多出来的可能只是去水偏差。"))
    gap = sum(int(r["hits"]) - float(r["expected"]) for r in diff)
    half = Z975 * math.sqrt(sum(float(r["variance"]) for r in diff))
    own = bool(diff) and gap - half > 0
    second = (f"D0 比同注数按价票多中的次数，减掉按价该有的差，是 {gap:+.1f} 次（95% 区间 {gap - half:+.1f} 到 {gap + half:+.1f}，{len(diff)} 期）："
              + ("整个在 0 以上，是 D0 比按价票多出来的。" if own else "看不出是 D0 独有。"))
    return [first, second]


def reading(rows: list[dict], *, n_min: int = READ_AT, issue_from: int = FROM, keep=None) -> dict:
    """登记的主读数，只读计数账 `d0hit.d0`：按期号累计到首次满 `n_min` 期为止，只判一次。
    `metric_pp`＝每 100 期比按价该中多中几次，95% 精确区间。`verdict` 没满写 None；读出「多」时 `qualifiers` 必有两句。"""
    used = sorted((r for r in rows if r.get("counter") == MAIN and r.get("total") is not None
                   and str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from
                   and (keep is None or keep(str(r["issue"])))), key=lambda r: int(r["issue"]))[:n_min]
    got, issues, crossed = _exact(used), [str(r["issue"]) for r in used], len(used) >= n_min
    verdict = None if not crossed else ("多" if got["ci_low_pp"] >= 0 else "少" if got["ci_high_pp"] < 0 else "看不出")
    return {"exp": EXP_ID, "issues": issues, **got, "crossed": crossed, "verdict": verdict,
            "qualifiers": qualifiers(rows, issues) if verdict == "多" else []}


def verdict_lines(r: dict) -> list[str]:
    """读数的文字：没满门槛 → []；「多」永远带着两句限定一起出。"""
    if r["verdict"] is None:
        return []
    head = {"多": "D0 中得比按价该中的多", "少": "D0 中得比按价该中的少", "看不出": "看不出（不等于正好照价）"}[r["verdict"]]
    return [f"{EXP_ID} 读数（{r['n']} 期）：按价该中 {r['expected']:.1f} 次，实际中 {r['hits']} 次 → {head}。", *r["qualifiers"]]


def progress(rows: list[dict], issue=None) -> dict:
    """满门槛前只许看这个：{n, gate, left, last, gap}，不碰中的次数。给了 `issue` 只数到那一期。"""
    keep = [r for r in rows if r.get("total") is not None and shows(r.get("issue"))
            and (issue is None or int(r["issue"]) <= int(issue))]
    main = [str(r["issue"]) for r in keep if r.get("counter") == MAIN]
    return {"n": len(main), "gate": READ_AT, "left": max(0, READ_AT - len(main)), "last": max(main, default=None, key=int),
            "gap": sum(int(r["hits"]) for r in keep if r.get("counter") == "d0hit.gap")}


def shows(issue) -> bool:
    return str(issue).isdigit() and int(issue) >= FROM


def page_column(issue, rows: list[dict] | None) -> str:
    """分析包页尾这一条的一栏，只写期数，不写中没中。`FROM` 以前的期 → ""。"""
    if not shows(issue):
        return ""
    if rows is None:
        body = '<p class="sub">计数账读不到，进度这一期写缺。</p>'
    else:
        g = progress(rows, issue)
        state = "已满门槛，等复盘读数" if g["left"] == 0 else f"还差 {g['left']} 期"
        since = f"记到第 {g['last']} 期" if g["last"] else "还没有开奖记数的期"
        body = (f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} 期｜{state}</p>'
                f'<p class="sub">{since}；记缺 {g["gap"]} 期（不补）。同注数按价票并排记；'
                "逐期表在每期复盘里，满门槛前不出累计，不拿它当选 D0 的理由。</p>")
    try:
        doc = json.loads(REGISTRY.read_text(encoding="utf-8"))
        text = "".join(f"<dt>{k}</dt><dd>{e(str(doc[f]))}</dd>" for k, f in
                       (("假设", "claim"), ("来历与门槛", "mechanism"), ("怎么计、怎么判", "stop_rule")))
    except (OSError, ValueError, KeyError):
        text = "<dt>登记原文</dt><dd>原件读不到</dd>"
    return (f'<div class="lab-col"><h3>初稿 D0 中的次数，比按价该中的多吗</h3>{body}'
            f'<details class="sec"><summary>登记原文</summary><dl>{text}</dl></details></div>')
