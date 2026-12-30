# ruff: noqa: E501  （研究脚本：中文说明与表头行宽）
"""按价极致形的历史回放（2026-12-30，只读；Jun：「对往期的票面来说，命中率、实际概率有这么高吗」）。

**这是历史回放，读数只当线索不当证据。** 不改规则、不动已登记实验的口径与计数代码。

================ 以下规则在读任何赛果之前写死（先提交脚本，再跑） ================

一、样本与价
1. 不碰段：`holdout.issue_inside`，一期里任何一场在 2026-12-23 00:00 以后开球，整期不读赛果、不进样本。赛果只能经 `Results` 取，
   它先过这道闸。
2. 主样本 A＝有停售前快照的期。价取 `<期>-odds*.json`（不含 intl）里 14 场齐、`captured_at` 严格早于停售时刻的最后一份；没记停售时刻的
   用最早一场开球时刻代替，两个都没有钟点的期不进 A。赔率取倒数按比例去水。
   不用 `legs-base.fair` 当 26147 以前的价：那一段的 fair 和同时刻的 500 均价最多差 14 个点（掺了旧价或判断），不是市场价。
   26147 起两者相同（脚本逐期核对并报出最大差）。
3. 补充样本 B＝不在 A 里、有 `<期>-zgzcw.json` 的期：10-07 一次回取的赛后快照≈收盘价，停售那一刻拿不到。和 A 分开报，合计另列。

二、票（只看价，`gen` 这一步不读赛果，写盘后 `score` 才读赛果）
- sfc486：胜负彩一张，≤243 注（¥486），全对概率最高（`two_paths.best_single` 穷举）。
- rj840x3：任九三张，单张 ≤162 注（¥324），合计 ≤420 注（¥840），14 场里自由选场，至少中一张最高（`two_paths.best_group`，默认种子与起点）。
- sfc512：胜负彩一张 ≤256 注。  rj512x2：任九两张合计 ≤256 注，单张只受合计管。
- 对照：rj840x1、rj512x1＝同样的钱只买一张任九（穷举）。

三、读法
1. 准不准：每期算赛前概率 p；Σp 对实际命中次数，双侧精确检验（泊松二项，两尾取小的一尾乘 2），95% 区间＝把每期 p 在 logit 上平移同一个量、
   命中次数刚好落在 2.5% 尾的那两个平移对应的 Σp。**主读数只有一个：A 样本 rj840x3 至少中一张**；其余都是附读，没有做多重比较校正。
   p<0.05 才说「有偏」；否则说「看不出偏」，同时报区间。Σp<3 的行只写「期数不够，看不出来」。
   胜负彩读三列：全对、对 13 场、对 13 场以上（泊松二项算赛前概率）。
2. 作废场：官方规则每个面都算中；算赛前概率时那一格也按 1 算，报出有几期。
3. 逐格：同一期同一场同一写法只算一次（三张票里重复的格去重）。热门＝三面里价最高的一面；大热门 ≥57%，小热门 45–57%，其余 <45%。
   死格分：大热门单、小热门单、别的单、双、包（包不会死）；热门没赢再分开平 / 开负（负＝对手赢）。
4. 三张同死：数「把票打死的不同场次」「其中单押的大热门有几个」「全板 14 场大热门倒了几个」。
5. 别的写法：定稿 `final`（26187 起）、初稿 D0（`-draft-d0.json`，没有就 `-draft.json`，`built_at` 须早于停售；候选「初稿」）、Jun 的实票（账本 purchased＝true）。
   各按同一份 A 价重算 p。D0 另配一张**同样注数**的按价单张，只有这一对能直接比（配对，报只有一边中的期数与二项检验）；其余预算不同，只并排。
6. 附读：税前奖金（官方每注奖金，不算我方稀释），任九与胜负彩一二等。只为说明「中得多」和「赚得多」是两回事，不下结论。

用法（数据根只读；输出落在本目录 `price-shape-backtest/`）：
    uv run python -m experiments.price_shape_backtest gen   --data-dir <数据根>
    uv run python -m experiments.price_shape_backtest score --data-dir <数据根> [--log]
    uv run python -m experiments.price_shape_backtest extra --data-dir <数据根>

`extra` 是**看过 score 的结果之后**才加的附查（票面不变，只换读法），不改上面任何读数：去水指数换成 2026-11-16 用外部 30,172 场定的
1.0909 再算一遍概率；只留同一价源的期；去掉作废场的期；按全板倒几个大热门看还中不中；中的期奖金够不够本。
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from experiments import holdout
from nutmeg.decision import double_basis as db
from nutmeg.decision import slip_group
from nutmeg.decision import two_paths as tp
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.crowd_model import load_board
from nutmeg.decision.files import read_json
from nutmeg.gym.prizes import load_prizes

OUT = Path(__file__).with_name("price-shape-backtest")
NOS = [str(i) for i in range(1, 15)]
KEY = {"3": "home", "1": "draw", "0": "away"}
BIG, SMALL = 0.57, 0.45
SETS = {"sfc486": ("sfc", 1, 243, 243), "sfc512": ("sfc", 1, 256, 256),
        "rj840x3": ("rj", 3, 162, 420), "rj840x1": ("rj", 1, 420, 420),
        "rj512x2": ("rj", 2, 256, 256), "rj512x1": ("rj", 1, 256, 256)}
CN = {"sfc486": "胜负彩一张 ≤¥486", "sfc512": "胜负彩一张 ≤¥512", "rj840x3": "任九三张合计 ≤¥840",
      "rj840x1": "任九一张 ≤¥840", "rj512x2": "任九两张合计 ≤¥512", "rj512x1": "任九一张 ≤¥512"}


# —— 价与样本 ——————————————————————————————————————————————————

def devig(doc: dict) -> dict:
    fair = {}
    for m in doc.get("matches") or []:
        try:
            inv = {k: 1 / float(m[k]) for k in KEY.values()}
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
        s = sum(inv.values())
        fair[str(m["match_no"])] = {k: v / s for k, v in inv.items()}
    return fair


def kickoffs(z: Path, issue: str) -> list:
    ks = [m.get("kickoff_bj") or m.get("match_date") for m in (read_json(z / f"{issue}-issue.json", {}) or {}).get("matches") or []]
    if ks:
        return ks
    snaps = (read_json(z / f"{issue}-zgzcw.json", {}) or {}).get("snapshots") or []
    return [str(m.get("kj_time") or "")[:16] for m in (snaps[-1]["raw"].get("matchInfo") or [])] if snaps else []


def cutoff(z: Path, issue: str):
    doc = read_json(z / f"{issue}-issue.json", {}) or {}
    if doc.get("sale_deadline"):
        return parse_bj(doc["sale_deadline"])
    clocked = [parse_bj(k) for k in kickoffs(z, issue) if len(str(k)) > 10]
    return min(clocked) if len(clocked) == 14 else None


def price_a(z: Path, issue: str) -> dict | None:
    end, best = cutoff(z, issue), None
    if end is None:
        return None
    for path in z.glob(f"{issue}-odds*.json"):
        if "intl" in path.name:
            continue
        doc = read_json(path, {}) or {}
        when, fair = parse_bj(doc.get("captured_at")), devig(doc)
        if when and when < end and len(fair) == 14 and (best is None or when > best[0]):
            best = (when, path.name, fair, doc)
    if best is None:
        return None
    legs = db.fair_of((read_json(z / f"{issue}-legs-base.json", {}) or {}).get("legs"))
    gap = max((abs(legs[n][k] - best[2][n][k]) for n in legs for k in KEY.values()), default=None)
    return {"tier": "A", "source": best[1], "label": ((best[3].get("sources") or [{}])[0] or {}).get("label"),
            "at": best[0].isoformat(), "deadline": end.isoformat(), "legs_gap": gap, "fair": best[2]}


def price_b(z: Path, issue: str) -> dict | None:
    got = load_board(z, issue)
    if not got or len(got[1]) != 14:
        return None
    return {"tier": "B", "source": f"{issue}-zgzcw.json", "label": "zgzcw 回取，约等于收盘价", "at": got[0], "deadline": None,
            "legs_gap": None, "fair": {str(m.no): {KEY[f]: p for f, p in m.p.items()} for m in got[1]}}


def make(job: tuple[str, dict]) -> dict:
    issue, price = job
    fair, sets = price["fair"], {}
    for name, (kind, n, slip, total) in SETS.items():
        if n == 1:
            faces = [tp.best_single(fair, NOS, total, pick=None if kind == "sfc" else 9)]
            same = None
        else:
            faces, same = tp.best_group(fair, [NOS[:9]] * n, slip_notes=slip, total_notes=total, pool=NOS)
        sets[name] = {"faces": faces, "same": same, "notes": [notes(f) for f in faces]}
    return {"issue": issue, **price, "sets": sets}


def notes(faces: dict) -> int:
    return math.prod(len(f) for f in faces.values())


def gen(data: Path) -> None:
    z, jobs, skip = data / "zucai", [], []
    for issue in sorted({p.name[:5] for pat in ("26*-zgzcw.json", "26*-odds*.json") for p in z.glob(pat)}):
        if holdout.issue_inside(kickoffs(z, issue)):
            skip.append(issue)
            continue
        if price := price_a(z, issue) or price_b(z, issue):
            jobs.append((issue, price))
        else:
            skip.append(issue)
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(make, jobs))
    OUT.mkdir(exist_ok=True)
    (OUT / "tickets.json").write_text(json.dumps({"skipped": skip, "issues": rows}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"出票 {len(rows)} 期；A {sum(r['tier'] == 'A' for r in rows)}、B {sum(r['tier'] == 'B' for r in rows)}；不进样本 {skip}")


# —— 赛果（只在 score 里取） ————————————————————————————————————————

class Results:
    def __init__(self, z: Path):
        self.z, self.rows = z, load_prizes(z)

    def __call__(self, issue: str) -> tuple[list[str], dict] | None:
        if holdout.issue_inside(kickoffs(self.z, issue)):
            raise holdout.HoldoutError(f"{issue} 在不碰段里")
        row = self.rows.get(issue) or {}
        codes = str(row.get("results") or "").split()
        return (codes, row) if len(codes) == 14 else None


# —— 概率与检验 ————————————————————————————————————————————————

def pmf(ps) -> list[float]:
    out = [1.0]
    for p in ps:
        out = [(out[i] if i < len(out) else 0) * (1 - p) + (out[i - 1] * p if i else 0) for i in range(len(out) + 1)]
    return out


def tails(ps, k) -> tuple[float, float]:
    d = pmf(ps)
    return sum(d[:k + 1]), sum(d[k:])


def shift(ps, d):
    return [1 / (1 + math.exp(-(math.log(p / (1 - p)) + d))) if 0 < p < 1 else p for p in ps]


def interval(ps, k) -> tuple[float, float]:
    def solve(fn):
        lo, hi = -12.0, 12.0
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if fn(mid) else (lo, mid)
        return sum(shift(ps, lo))
    low = 0.0 if k == 0 else solve(lambda d: tails(shift(ps, d), k)[1] < 0.025)
    high = float(len(ps)) if k == len(ps) else solve(lambda d: tails(shift(ps, d), k)[0] > 0.025)
    return low, high


def calib(ps, k) -> dict:
    a, b = tails(ps, k)
    return {"n": len(ps), "sum_p": sum(ps), "hits": k, "p_two": min(1.0, 2 * min(a, b)), "ci": interval(ps, k)}


def mass(fair, no, face, void) -> float:
    return 1.0 if no in void else min(1.0, db._mass(fair, no, face))


def judge(faces: dict, fair: dict, codes: list[str], row: dict, kind: str) -> dict:
    """一张票：赛前概率（作废场按 1）、对几场、死在哪几格、税前奖金。"""
    void = {str(i + 1) for i, c in enumerate(codes) if c == "*"}
    dead = [n for n, f in faces.items() if n not in void and codes[int(n) - 1] not in f]
    ps = [mass(fair, n, f, void) for n, f in faces.items()]
    d = pmf(ps)
    out = {"p": d[-1], "p13": d[-2], "right": len(faces) - len(dead), "dead": sorted(dead, key=int), "hit": not dead, "prize": 0.0,
           "cost": 2 * notes(faces)}
    if kind == "rj":
        # 选场多于 9 场的复式：至少 9 场对就中，注数按对的场里任取 9 场数（错的场不能选）
        out["p"] = sum(d[9:])
        out["hit"] = out["right"] >= 9
        won = math.comb(out["right"], 9) if out["hit"] else 0
        out["prize"] = won * (row.get("renjiu") or {}).get("stake_amount", 0)
    else:
        first, second = ((row.get(k) or {}).get("stake_amount", 0) for k in ("sfc_first", "sfc_second"))
        if not dead:
            out["prize"] = first + sum(len(f) - 1 for f in faces.values()) * second
        elif len(dead) == 1:
            out["prize"] = len(faces[dead[0]]) * second
    return out


def any_p(tickets: list[dict], fair: dict, codes) -> float:
    void = {str(i + 1) for i, c in enumerate(codes) if c == "*"}
    if any(len(t) != 9 for t in tickets):
        return float("nan")
    use = {n: ({"home": 1.0, "draw": 1.0, "away": 1.0} if n in void else f) for n, f in fair.items()}
    if not void:
        return slip_group.p_any(tickets, fair)
    # 作废场从票里拿掉再容斥：每张票剩下的场都要对
    total = 0.0
    for s in range(1, 2 ** len(tickets)):
        members = [t for i, t in enumerate(tickets) if s >> i & 1]
        p = 1.0
        for n in {n for t in members for n in t} - void:
            face = [f for f in "310" if all(f in t[n] for t in members if n in t)]
            p *= db._mass(use, n, "".join(face)) if face else 0.0
        total += (1 if len(members) % 2 else -1) * p
    return total


def top(fair, no) -> tuple[str, float]:
    face = max("310", key=lambda f: fair[no][KEY[f]])
    return face, fair[no][KEY[face]]


def band(p) -> str:
    return "大热门 ≥57" if p >= BIG else "小热门 45–57" if p >= SMALL else "热门 <45"


def fell(code, fav) -> str:
    return "平" if code == "1" else "负" if code != fav else "赢"


# —— 汇总 ——————————————————————————————————————————————————————

def pc(x, d=2) -> str:
    return "—" if x is None or x != x else f"{x * 100:.{d}f}%"


def table(head: list[str], rows: list[list]) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
                      *("| " + " | ".join(str(c) for c in r) + " |" for r in rows)]) + "\n"


def verdict(c: dict) -> str:
    if c["sum_p"] < 3:
        return "期数不够，看不出来"
    if c["p_two"] < 0.05:
        return "有偏：中得比算的" + ("多" if c["hits"] > c["sum_p"] else "少")
    return "看不出偏"


def crow(name, c) -> list:
    return [name, c["n"], f"{c['sum_p']:.2f}", c["hits"], f"{c['ci'][0]:.1f}–{c['ci'][1]:.1f}", f"{c['p_two']:.2f}", verdict(c)]


CHEAD = ["写法", "期", "算出的命中次数 Σp", "实际", "实际命中率对应的 Σp 95% 区间", "p", "读法"]


def cells_of(tickets, fair, codes) -> dict:
    """去重的格：(场, 写法) → 是否活、热门、价。"""
    out = {}
    for t in tickets:
        for n, f in t.items():
            c = codes[int(n) - 1]
            if c == "*":
                continue
            fav, p = top(fair, n)
            out[(n, f)] = {"alive": c in f, "p": min(1.0, db._mass(fair, n, f)), "fav": fav, "fav_p": p, "code": c,
                           "kind": "包" if len(f) == 3 else "双" if len(f) == 2 else f"{band(p)}单" if f == fav else "别的单"}
    return out


def score(data: Path, log: bool) -> None:
    z = data / "zucai"
    results, doc = Results(z), read_json(OUT / "tickets.json", None)
    issues, noresult = [], []
    for r in doc["issues"]:
        got = results(r["issue"])
        if got is None:
            noresult.append(r["issue"])
            continue
        codes, prow = got
        r["codes"], r["prow"], r["scored"] = codes, prow, {}
        for name, s in r["sets"].items():
            kind = SETS[name][0]
            ts = [judge(f, r["fair"], codes, prow, kind) for f in s["faces"]]
            r["scored"][name] = {"t": ts, "any": any_p(s["faces"], r["fair"], codes) if kind == "rj" else ts[0]["p"],
                                 "hit": any(t["hit"] for t in ts)}
        issues.append(r)
    A, B = ([r for r in issues if r["tier"] == t] for t in "AB")
    md, js = [], {"noresult": noresult, "skipped": doc["skipped"]}

    def add(title, body, note=""):
        md.append(f"### {title}\n\n{note + chr(10) + chr(10) if note else ''}{body}")

    # 盘点
    void = [r["issue"] for r in issues if "*" in r["codes"]]
    gaps = [(r["issue"], r["legs_gap"]) for r in A if r["legs_gap"] is not None]
    after = [g for i, g in gaps if i >= "26147"]
    add("表 0 样本", table(["样本", "期数", "起止", "价"], [
        ["A 主样本", len(A), f"{A[0]['issue']}–{A[-1]['issue']}", "停售前最后一份快照（多为 500 均价）"],
        ["B 补充", len(B), f"{B[0]['issue']}–{B[-1]['issue']}", "zgzcw 10-07 回取，约等于收盘价"]]),
        f"没有赛果不计：{noresult or '无'}；不碰段或缺价不计：{doc['skipped'] or '无'}。A 里缺的号：{[str(i) for i in range(int(A[0]['issue']), int(A[-1]['issue']) + 1) if str(i) not in {r['issue'] for r in A}]}（落在 B 或没有数据）。含作废场的期：{void or '无'}。"
        f"legs-base 与所用快照的最大差：26147 以前 {pc(max((g for i, g in gaps if i < '26147'), default=None), 1)}，26147 起 {pc(max(after, default=None), 1)}。"
        f"快照早于停售的小时数中位 {sorted((parse_bj(r['deadline']) - parse_bj(r['at'])).total_seconds() / 3600 for r in A)[len(A) // 2]:.1f}。A 的价源：{dict(Counter(str(r['label'])[:18] for r in A))}。")

    # 1 准不准
    js["calib"] = {}
    for tag, rows in (("A", A), ("B", B), ("A＋B", A + B)):
        body = []
        for name in SETS:
            c = calib([r["scored"][name]["any"] for r in rows], sum(r["scored"][name]["hit"] for r in rows))
            js["calib"][f"{tag}:{name}"] = c
            body.append(crow(CN[name] + ("·全对" if name.startswith("sfc") else "·至少中一张"), c))
            if name.startswith("sfc"):
                for label, fp, fh in (("·恰好对 13 场", lambda t: t["p13"], lambda t: t["right"] == 13),
                                      ("·对 13 场以上", lambda t: t["p"] + t["p13"], lambda t: t["right"] >= 13)):
                    ts = [r["scored"][name]["t"][0] for r in rows]
                    c = calib([fp(t) for t in ts], sum(fh(t) for t in ts))
                    js["calib"][f"{tag}:{name}{label}"] = c
                    body.append(crow(CN[name] + label, c))
        add(f"表 1-{tag} 算出的概率对实际", table(CHEAD, body))

    # 按赛前概率高低切三段（只看主读数）
    rows = sorted(A, key=lambda r: r["scored"]["rj840x3"]["any"])
    k = len(rows) // 3
    body = []
    for nm, part in (("低", rows[:k]), ("中", rows[k:-k]), ("高", rows[-k:])):
        c = calib([r["scored"]["rj840x3"]["any"] for r in part], sum(r["scored"]["rj840x3"]["hit"] for r in part))
        body.append(crow(nm, c))
    half = len(A) // 2
    for nm, part in ((f"前半 {A[0]['issue']}–{A[half - 1]['issue']}", A[:half]), (f"后半 {A[half]['issue']}–{A[-1]['issue']}", A[half:])):
        body.append(crow(nm, calib([r["scored"]["rj840x3"]["any"] for r in part], sum(r["scored"]["rj840x3"]["hit"] for r in part))))
    add("表 1b 任九三张 ¥840：按赛前概率三等分、按时间对半（A）", table(CHEAD, body))

    # 逐期表
    def rr(r, name):
        s = r["scored"][name]
        return [pc(s["any"]), ("中 " if s["hit"] else "") + "/".join(str(t["right"]) for t in s["t"])]
    head = ["期", "价", "胜负彩¥486 全对", "对几场", "任九三张 至少一张", "各对几场", "胜负彩¥512", "对几场", "任九两张", "各对几场"]
    add("表 2 逐期（A 在前，B 在后）", table(head, [[r["issue"], r["tier"], *rr(r, "sfc486"), *rr(r, "rj840x3"), *rr(r, "sfc512"), *rr(r, "rj512x2")] for r in A + B]))

    # 3 死在哪
    for tag, rows in (("A", A), ("A＋B", A + B)):
        body = []
        for name in ("sfc486", "rj840x3", "rj512x2"):
            tally = {}
            for r in rows:
                for c in cells_of(r["sets"][name]["faces"], r["fair"], r["codes"]).values():
                    t = tally.setdefault(c["kind"], [0, 0, 0.0, 0.0, 0, 0])
                    t[0] += 1
                    t[1] += c["alive"]
                    t[2] += c["p"]
                    t[3] += c["p"] * (1 - c["p"])
                    if not c["alive"]:
                        t[4 if fell(c["code"], c["fav"]) == "平" else 5] += 1
            for kind in ("大热门 ≥57单", "小热门 45–57单", "热门 <45单", "别的单", "双", "包"):
                if kind in tally:
                    n, ok, e, v, dr, ls = tally[kind]
                    body.append([CN[name], kind, n, f"{e:.1f}（{pc(e / n, 1)}）", f"{ok}（{pc(ok / n, 1)}）", f"{(ok - e) / math.sqrt(v):+.2f}" if v > 1e-9 else "—", n - ok, dr, ls])
        add(f"表 3-{tag} 各类格活了多少、死在什么上", table(["写法", "格", "去重格数", "按价该活", "实际活", "z", "死", "开平", "热门负或对手赢"], body))
    body = []
    for tag, rows in (("A", A), ("B", B), ("A＋B", A + B)):
        for b in ("大热门 ≥57", "小热门 45–57", "热门 <45"):
            got = [(p, r["codes"][int(n) - 1], f) for r in rows for n in NOS for f, p in [top(r["fair"], n)] if band(p) == b and r["codes"][int(n) - 1] != "*"]
            e, w = sum(g[0] for g in got), sum(g[1] == g[2] for g in got)
            v = sum(g[0] * (1 - g[0]) for g in got)
            body.append([tag, b, len(got), f"{e:.1f}（{pc(e / len(got), 1)}）", f"{w}（{pc(w / len(got), 1)}）", f"{(w - e) / math.sqrt(v):+.2f}", sum(g[1] == "1" for g in got), sum(g[1] not in ("1", g[2]) for g in got)])
    add("表 3b 对照：板上所有热门（不管票上怎么写）", table(["样本", "热门价", "场", "按价该赢", "实际赢", "z", "开平", "开负"], body))

    # 每期死几格
    body = []
    for tag, rows in (("A", A), ("A＋B", A + B)):
        body.append([tag, *(sum(r["scored"]["sfc486"]["t"][0]["right"] == k for r in rows) for k in range(14, 6, -1)), sum(r["scored"]["sfc486"]["t"][0]["right"] < 7 for r in rows)])
    add("表 3c 胜负彩 ¥486 对几场的分布（期数）", table(["样本", *map(str, range(14, 6, -1)), "<7"], body))

    # 4 轮流单押
    body, falls, ones = [], [], []
    for tag, rows in (("A", A), ("B", B), ("A＋B", A + B)):
        s = [r["scored"]["rj840x3"] for r in rows]
        single, common, big_dead, big_all, killers = [], [], Counter(), Counter(), Counter()
        shared_kill = 0
        for r, x in zip(rows, s, strict=True):
            fs = r["sets"]["rj840x3"]["faces"]
            allsingle = {n for n in NOS if all(len(f.get(n, "")) == 1 for f in fs)}
            common.append(len(allsingle))
            single.append(len({n for f in fs for n, v in f.items() if len(v) == 1}))
            if not x["hit"]:
                dead = {n for t in x["t"] for n in t["dead"]}
                killers[len(dead)] += 1
                big_dead[len({n for f, t in zip(fs, x["t"], strict=True) for n in t["dead"] if len(f[n]) == 1 and top(r["fair"], n)[1] >= BIG})] += 1
                big_all[sum(top(r["fair"], n)[1] >= BIG and r["codes"][int(n) - 1] not in ("*", top(r["fair"], n)[0]) for n in NOS)] += 1
                shared_kill += bool(allsingle & set.intersection(*(set(t["dead"]) for t in x["t"])))
        e_t, a_t = sum(t["p"] for x in s for t in x["t"]), sum(t["hit"] for x in s for t in x["t"])
        body.append([tag, len(rows), f"{sum(x['any'] for x in s):.1f}", sum(x["hit"] for x in s), f"{e_t:.1f}", a_t, dict(sorted(Counter(sum(t["hit"] for t in x["t"]) for x in s).items())), f"{sum(common) / len(rows):.1f} / {sum(single) / len(rows):.1f}"])
        falls.append([tag, sum(not x["hit"] for x in s), dict(sorted(killers.items())), dict(sorted(big_dead.items())), dict(sorted(big_all.items())), shared_kill])
        ones.append([tag, *(f"{sum(r['scored'][n]['any'] for r in rows):.1f} / {sum(r['scored'][n]['hit'] for r in rows)}" for n in ("rj840x3", "rj840x1", "rj512x2", "rj512x1"))])
    add("表 4 任九三张轮流单押", table(["样本", "期", "至少中一张：算出", "实际", "逐张命中数：算出", "实际", "一期中几张的分布", "每期三张都单押的场 / 单押过的场"], body))
    add("表 4b 三张同死的期", table(["样本", "同死期数", "打死票的不同场数（场数：期数）", "其中单押的大热门倒了几个", "全板大热门倒了几个", "死因里有三张同押的单"], falls))
    add("表 4c 分几张买与一张买（算出 / 实际中的期数）", table(["样本", "¥840 三张", "¥840 一张", "¥512 两张", "¥512 一张"], ones))

    # 2 别的写法
    by = {r["issue"]: r for r in A}
    slips = [json.loads(x) for x in (data / "betslips.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    groups: dict[str, list] = {}
    for issue, r in by.items():
        end = parse_bj(r["deadline"])
        d0 = z / f"{issue}-draft-d0.json"
        draft = read_json(d0 if d0.exists() else z / f"{issue}-draft.json", {}) or {}
        when = parse_bj(draft.get("built_at"))
        for kind, ch in (("rj", "renjiu"), ("sfc", "shengfucai")):
            if when and when < end:
                c = next((c for c in draft.get("candidates") or [] if c.get("label") == "初稿" and c.get("channel") == ch), None)
                if c:
                    groups.setdefault(f"D0:{kind}", []).append((issue, [c["faces"]], [1]))
                    n = notes(c["faces"])
                    twin = tp.best_single(r["fair"], NOS, n, pick=9 if kind == "rj" else None)
                    groups.setdefault(f"D0同注按价:{kind}", []).append((issue, [twin], [1]))
            mine = [s for s in slips if str(s.get("issue")) == issue and s.get("channel") == ch and s.get("purchased")]
            if mine:
                groups.setdefault(f"实票:{kind}", []).append((issue, [s["faces"] for s in mine], [int(s.get("multiplier") or 1) for s in mine]))
        final = (read_json(z / f"{issue}-packet.json", {}) or {}).get("final") or {}
        if (final.get("sfc") or {}).get("faces"):
            groups.setdefault("定稿:sfc", []).append((issue, [final["sfc"]["faces"]], [1]))
        if ts := [t["faces"] for t in (final.get("renjiu") or {}).get("tickets") or []]:
            groups.setdefault("定稿:rj", []).append((issue, ts, [1] * len(ts)))
    body, detail, keep = [], [], {}
    for gname in ("定稿:sfc", "定稿:rj", "D0:sfc", "D0同注按价:sfc", "D0:rj", "D0同注按价:rj", "实票:sfc", "实票:rj"):
        kind, got = gname.split(":")[1], []
        for issue, faces, mult in groups.get(gname, []):
            r = by[issue]
            ts = [judge(f, r["fair"], r["codes"], r["prow"], kind) for f in faces]
            p = any_p(faces, r["fair"], r["codes"]) if kind == "rj" and all(len(f) == 9 for f in faces) else 1 - math.prod(1 - t["p"] for t in ts)
            got.append({"issue": issue, "p": p, "hit": any(t["hit"] for t in ts), "right": [t["right"] for t in ts],
                        "cost": sum(t["cost"] * m for t, m in zip(ts, mult, strict=True)), "prize": sum(t["prize"] * m for t, m in zip(ts, mult, strict=True))})
        keep[gname] = {g["issue"]: g for g in got}
        same = [by[g["issue"]]["scored"]["sfc486" if kind == "sfc" else "rj840x3"] for g in got]
        if not got:
            continue
        c = calib([g["p"] for g in got], sum(g["hit"] for g in got))
        body.append([gname.split(":")[0] + ("·胜负彩" if kind == "sfc" else "·任九"), len(got), f"{got[0]['issue']}–{got[-1]['issue']}", f"¥{sum(g['cost'] for g in got) / len(got):.0f}", f"{c['sum_p']:.2f}", c["hits"],
                     f"{sum(max(g['right']) for g in got) / len(got):.2f}", sum(max(g["right"]) >= (13 if kind == "sfc" else 8) for g in got),
                     f"{sum(s['any'] for s in same):.2f} / {sum(s['hit'] for s in same)}", f"{sum(max(t['right'] for t in s['t']) for s in same) / len(same):.2f}"])
    add("表 5 同一批期里别的写法", table(["写法", "期", "起止", "每期平均花费", "Σp（同一份价）", "中", "最好一张平均对几场", "最好一张 ≥13（任九 ≥8）的期", "同批期按价极致形（胜负彩¥486 / 任九三张¥840）Σp / 中", "它最好一张平均对几场"], body), "实票有好几张时，胜负彩的 Σp 按各张独立近似，只当参考。")
    body = []
    for kind in ("rj", "sfc"):
        a, b = keep.get(f"D0:{kind}", {}), keep.get(f"D0同注按价:{kind}", {})
        w, lo = sum(a[i]["hit"] and not b[i]["hit"] for i in a), sum(b[i]["hit"] and not a[i]["hit"] for i in a)
        diff = [b[i]["right"][0] - a[i]["right"][0] for i in a]
        m = sum(diff) / len(diff)
        se = math.sqrt(sum((d - m) ** 2 for d in diff) / (len(diff) - 1) / len(diff))
        js[f"pair:{kind}"] = [len(a), w, lo, m, se]
        body.append(["任九" if kind == "rj" else "胜负彩", len(a), sum(a[i]["hit"] for i in a), sum(b[i]["hit"] for i in a), w, lo, f"{calib([0.5] * (w + lo), lo)['p_two']:.2f}" if w + lo else "—", f"{m:+.2f}（{m - 1.96 * se:+.2f} 到 {m + 1.96 * se:+.2f}）"])
    add("表 5b 初稿 D0 对同样注数的按价单张（配对）", table(["玩法", "期", "D0 中", "按价中", "只有 D0 中", "只有按价中", "p", "按价多对几场"], body))
    last = [i for i in by if i >= "26187"]
    for i in last:
        for g, d in keep.items():
            if i in d and "同注" not in g:
                x = d[i]
                detail.append([i, g.replace(":sfc", "·胜负彩").replace(":rj", "·任九"), f"¥{x['cost']}", pc(x["p"]), "/".join(map(str, x["right"])), "中" if x["hit"] else "没中"])
        for name in ("sfc486", "sfc512", "rj840x3", "rj512x2"):
            s = by[i]["scored"][name]
            detail.append([i, "按价·" + CN[name], f"¥{sum(t['cost'] for t in s['t'])}", pc(s["any"]), "/".join(str(t["right"]) for t in s["t"]), "中" if s["hit"] else "没中"])
    add("表 5c 有定稿的期逐张", table(["期", "写法", "花费", "赛前概率", "各张对几场", "结果"], detail))

    # 附读：奖金
    body = []
    for tag, rows in (("A", A), ("A＋B", A + B)):
        for name in SETS:
            cost = sum(t["cost"] for r in rows for t in r["scored"][name]["t"])
            wins = sorted((sum(t["prize"] for t in r["scored"][name]["t"]) for r in rows), reverse=True)
            body.append([tag, CN[name], f"¥{cost:,}", f"¥{sum(wins):,.0f}", f"{sum(wins) / cost:.2f}", f"{(sum(wins) - wins[0]) / cost:.2f}", sum(w > 0 for w in wins)])
    for g, d in keep.items():
        cost, wins = sum(x["cost"] for x in d.values()), sorted((x["prize"] for x in d.values()), reverse=True)
        if d:
            body.append(["A 内有留档的期", g.replace(":sfc", "·胜负彩").replace(":rj", "·任九"), f"¥{cost:,}", f"¥{sum(wins):,.0f}", f"{sum(wins) / cost:.2f}", f"{(sum(wins) - wins[0]) / cost:.2f}", sum(w > 0 for w in wins)])
    add("表 6 附读：税前奖金（不算我方稀释，不下结论）", table(["样本", "写法", "花费", "奖金", "回收率", "去掉最大一期", "有奖的期"], body))

    OUT.mkdir(exist_ok=True)
    (OUT / "tables.md").write_text("\n".join(md), encoding="utf-8")
    js["issues"] = [{"issue": r["issue"], "tier": r["tier"], "scored": {n: {"any": s["any"], "hit": s["hit"], "t": s["t"]} for n, s in r["scored"].items()}} for r in issues]
    js["others"] = keep
    (OUT / "scores.json").write_text(json.dumps(js, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    main = js["calib"]["A:rj840x3"]
    print("\n".join(md))
    if log:
        from experiments.attempts import log_attempt
        log_attempt("price_shape_backtest 按价极致形历史回放", f"A n={main['n']} 任九三张≤¥840 至少中一张（主读数）；附读未校正多重比较",
                    f"Σp={main['sum_p']:.2f} hits={main['hits']} ci={main['ci'][0]:.1f}-{main['ci'][1]:.1f} p={main['p_two']:.3f}", verdict(main) + "；历史回放只当线索不当证据")


BETA = 1.0909      # experiments/prescreen/2026-11-16-devig-exponent.json 的 betas_applied.M1（外部开发集，和足彩样本无关）


def power(fair: dict) -> dict:
    out = {}
    for n, f in fair.items():
        w = {k: v ** BETA for k, v in f.items()}
        out[n] = {k: v / sum(w.values()) for k, v in w.items()}
    return out


def extra(data: Path) -> None:
    results = Results(data / "zucai")
    rows = [(r, *results(r["issue"])) for r in read_json(OUT / "tickets.json", None)["issues"]]
    A = [x for x in rows if x[0]["tier"] == "A"]
    live = [x for x in A if "在售页" in str(x[0]["label"])]
    clean = [x for x in A if "*" not in x[1]]
    md = []

    def line(nm, part, name, fair_of):
        kind = SETS[name][0]
        ps, k = [], 0
        for r, codes, prow in part:
            fair, faces = fair_of(r["fair"]), r["sets"][name]["faces"]
            ts = [judge(f, fair, codes, prow, kind) for f in faces]
            ps.append(any_p(faces, fair, codes) if kind == "rj" else ts[0]["p"])
            k += any(t["hit"] for t in ts)
        return crow(f"{nm}·{CN[name]}", calib(ps, k))

    def same(f):
        return f
    body = [line(nm, part, name, fn) for name in ("rj840x3", "rj512x2", "rj840x1", "rj512x1", "sfc486")
            for nm, part, fn in (("A 原口径", A, same), ("A 去水指数 1.0909", A, power), ("A＋B 去水指数 1.0909", rows, power))]
    body += [line("A 只留 500 在售页价", live, "rj840x3", same), line("A 去掉作废场的期", clean, "rj840x3", same)]
    md.append("### 附表 E1 换去水指数、换样本（看过结果后加的）\n\n" + table(CHEAD, body))
    body = []
    for b, lo, hi in (("大热门 ≥57", BIG, 1.01), ("小热门 45–57", SMALL, BIG)):
        got = [(power(r["fair"])[n][KEY[f]], c[int(n) - 1] == f) for r, c, _ in A for n in NOS for f, p in [top(r["fair"], n)] if lo <= p < hi and c[int(n) - 1] != "*"]
        e, w, v = sum(g[0] for g in got), sum(g[1] for g in got), sum(g[0] * (1 - g[0]) for g in got)
        body.append([b, len(got), f"{e:.1f}（{pc(e / len(got), 1)}）", f"{w}（{pc(w / len(got), 1)}）", f"{(w - e) / math.sqrt(v):+.2f}"])
    md.append("### 附表 E2 去水指数 1.0909 下的热门（A）\n\n" + table(["热门价（按原口径分档）", "场", "按价该赢", "实际赢", "z"], body))
    tally: dict[int, list] = {}
    prizes = []
    for r, codes, prow in A:
        ts = [judge(f, r["fair"], codes, prow, "rj") for f in r["sets"]["rj840x3"]["faces"]]
        k = sum(top(r["fair"], n)[1] >= BIG and codes[int(n) - 1] not in ("*", top(r["fair"], n)[0]) for n in NOS)
        t = tally.setdefault(k, [0, 0])
        t[0] += 1
        t[1] += any(x["hit"] for x in ts)
        prizes.append((sum(x["cost"] for x in ts), sum(x["prize"] for x in ts), prow["renjiu"]["stake_amount"], any(x["hit"] for x in ts)))
    md.append("### 附表 E3 任九三张：全板倒几个大热门，还中不中（A）\n\n" + table(["全板倒了几个大热门", "期", "中"], [[k, *tally[k]] for k in sorted(tally)]))
    won, lost = ([p for p in prizes if p[3] is w] for w in (True, False))

    def med(xs):
        return sorted(xs)[len(xs) // 2]
    md.append("### 附表 E4 任九三张：中的期够不够本（A，税前）\n\n" + table(["读数", "值"], [
        ["平均每期花费", f"¥{sum(p[0] for p in prizes) / len(prizes):.0f}"], ["中的期，单注奖金中位", f"¥{med([p[2] for p in won]):,.0f}"],
        ["没中的期，单注奖金中位", f"¥{med([p[2] for p in lost]):,.0f}"], ["中的期里，奖金盖过当期花费的", f"{sum(p[1] > p[0] for p in won)} / {len(won)}"]]))
    (OUT / "extra.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("gen", "score", "extra"))
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--log", action="store_true")
    args = ap.parse_args()
    if args.step == "score":
        score(args.data_dir, args.log)
    else:
        {"gen": gen, "extra": extra}[args.step](args.data_dir)
