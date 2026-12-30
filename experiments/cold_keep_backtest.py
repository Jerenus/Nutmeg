# ruff: noqa: E501  （研究脚本：中文说明与表头行宽）
"""怎么写票才「回得来」：把奖金高的冷场留在票里（2026-12-30 历史回看，只读）。

**这是历史回看，读数只当线索不当证据。** 不改规则、阈值、已登记实验的口径，不登记新实验。

================ 以下在读逐期赛果与奖金之前写死（先提交脚本和流水账，再跑） ================

写之前已经知道的（不是盲的，照实写）：上午 `price_shape_backtest` 的汇总与逐期中没中；11-17 奖金模型重拟合的结论
（奖金对数随意外度的斜率约 1，各种票形的模型期望回报几乎一样；样本 26035–26164，和这里的读数段有重叠）。

一、样本：沿用上午的 `price-shape-backtest/tickets.json`（同一批期、同一份价、同一种去水），赛果经它的 `Results` 取（先过不碰段的闸）。
   切分点 `CUT`＝26142：A 样本 91 期的前 45 期。**拟合段**＝期号 ≤26142 的 A 45 期 + B 63 期（作废场的期算不出意外度，剔除）；
   **读数段**＝A 里 26143–26188 的 46 期。凡是要拟合的只用拟合段（`fit` 这一步取读数段的期会报错）。

二、第 1 问：意外度 S＝−Σ ln(开出那一面的市场价)，14 场；热 7 场＝最大面价最高的 7 场，其余为冷 7 场。
   拟合段最小二乘：M0 ln奖金＝a+b·S；M1 ln奖金＝a+b热·S热+b冷·S冷，还原用 Duan 平滑。读数段只报：相关、残差均值与离散。
   另按「全板大热门（≥57%）倒了几个」列奖金中位。

三、第 3 问的写法，每期一张任九，注数帽 N 相同（花费 ≤N 注，不够的照实算花费）：
   W0 按价最优      `two_paths.best_single`（基准）
   D0 初稿          停售前最后一版，同上午
   换1 / 换2        W0 里价最高的 1 / 2 个单改押「热门不胜」的两面，其余 8 / 7 场在剩下的注数里重新按价最优
   丢1 / 丢2        W0 里价最高的 1 / 2 个单整场不选，从其余场里重新按价最优
   奖金加权         全对概率 × 估计奖金最大。M1 下每格的分量是 p^(1−b)，归一后交给 `best_single` 穷举，得到的就是期望奖金最高的一张
   折中             同上但指数取 1−t·b，t 从 0 到 1 每 0.05 一档，取「全对概率不低于 W0 一半」的最大 t
   防2              W0 里价最高的 2 个单改成「热门＋平」，其余 7 场在剩下的注数里重新按价最优
   除 W0、D0 外共 7 种，全部报。加 D0 是 8 个对比。

四、两个场子：
   甲（主）：注数帽＝当期 D0 的注数，有 D0 的期。乙：注数帽 256（¥512），A 全部期，没有 D0。
   **主读数＝甲、读数段 46 期，各写法回收率（奖金÷花费）减 W0 的回收率**，按期配对自助 10,000 次。
   「分得开」要同时满足：99.375% 区间（8 个对比的 Bonferroni）不含 0，且两边各去掉自己最大一期后差的方向不变。否则写「分不开」。
   附读：各写法去掉最大一期、最大两期的回收；乙的读数段；乙的 91 期（只列不用拟合的写法）；甲的 54 期（D0 对 W0，第 2 问）。

五、离分得开还有多远：用读数段的真实价和拟合段的 M1，模拟赛果（按价抽）与奖金（对数正态残差，单注封顶 500 万），每期 20,000 次，
   得到「价就是对的、奖金照拟合关系走」时各写法的回收期望、每期差的离散，以及要多少期才能以八成把握认出 0.20 的回收差（双侧 5%，单个对比）。
   这一步不读读数段赛果。

六、第 2 问（甲 54 期，纯描述）：D0 中的每一期的奖金在 A 91 期里排第几；D0 与 W0 不同的格分类（谁独有的场、按热门价分档；同场不同写法），
   各报按价该活与实际活；两边各去掉最大一期、最大两期的回收。

七、奖金：税前、官方每注奖金、不算我方稀释；中奖注数用 `betslip.winning_notes`（作废场所选的面都算中，上午那份每场只算一注，差额另报）。
   胜负彩只看一眼：注数帽＝D0 胜负彩注数，W0、D0、换1，含二等奖。

用法（数据根只读；输出落在 `cold-keep-backtest/`）：
    uv run python -m experiments.cold_keep_backtest {fit,gen,score} --data-dir <数据根>      # 依次跑；score 加 --log 记流水账
    uv run python -m experiments.cold_keep_backtest extra --data-dir <数据根>

`extra` 是**看过 score 的结果之后**才加的附查，不改上面任何定义与读数：自助区间在「一次没中」时塌成一个点，不能当证据，所以补
（1）各写法中的次数对按价该中；（2）最热的单实际赢多少；（3）不用拟合的写法在 B 样本 63 期上重算；（4）实际的差落在模拟分布的什么位置；
（5）照实际的离散，认出实际这么大的差要几期。
"""
from __future__ import annotations

import argparse
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from experiments import price_shape_backtest as base
from nutmeg.decision import double_basis as db
from nutmeg.decision import slip_group
from nutmeg.decision import two_paths as tp
from nutmeg.decision.betslip import winning_notes
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

OUT = Path(__file__).with_name("cold-keep-backtest")
CUT = "26142"
NOS, KEY = base.NOS, base.KEY
FLOOR, HOT, FLAT = 0.5, 7, 256
SEED, BOOTS, SIMS, CAP = 20261230, 10_000, 20_000, 5_000_000
OTHERS = ("D0", "换1", "换2", "丢1", "丢2", "奖金加权", "折中", "防2")
FITTED = ("奖金加权", "折中")
FAMILY = 100 * 0.05 / len(OTHERS)


# —— 样本与拟合 ————————————————————————————————————————————————

def rows_of() -> list[dict]:
    return read_json(base.OUT / "tickets.json", None)["issues"]


def heat(fair: dict) -> list[str]:
    return sorted(NOS, key=lambda n: (-base.top(fair, n)[1], int(n)))


def surprise(fair: dict, codes: list[str]) -> tuple[float, float] | None:
    if "*" in codes:
        return None
    t = [-math.log(fair[n][KEY[codes[int(n) - 1]]]) for n in heat(fair)]
    return sum(t[:HOT]), sum(t[HOT:])


def fallen(fair: dict, codes: list[str]) -> int:
    return sum(p >= base.BIG and codes[int(n) - 1] not in ("*", f) for n in NOS for f, p in [base.top(fair, n)])


def ols(x, y) -> dict:
    x = np.column_stack([np.ones(len(y)), x])
    coef = np.linalg.lstsq(x, y, rcond=None)[0]
    res = y - x @ coef
    rng = np.random.default_rng(SEED)
    boot = [np.linalg.lstsq(x[i], y[i], rcond=None)[0] for i in rng.integers(0, len(y), (2000, len(y)))]
    return {"coef": coef.tolist(), "ci": np.percentile(boot, [2.5, 97.5], axis=0).T.tolist(), "sd": float(res.std(ddof=x.shape[1])),
            "smear": float(np.exp(res).mean()), "corr": float(np.corrcoef(x @ coef, y)[0, 1]), "n": len(y)}


def front(results, issue: str):
    if issue > CUT:
        raise ValueError(f"{issue} 在读数段，拟合不许读")
    return results(issue)


def fit(data: Path) -> None:
    results, s, y, used = base.Results(data / "zucai"), [], [], []
    for r in rows_of():
        if r["issue"] > CUT or (got := front(results, r["issue"])) is None:
            continue
        part, prize = surprise(r["fair"], got[0]), (got[1].get("renjiu") or {}).get("stake_amount")
        if part and prize:
            s.append(part)
            y.append(math.log(prize))
            used.append(r["issue"])
    s, y = np.array(s), np.array(y)
    model = {"cut": CUT, "issues": used, "M0": ols(s.sum(axis=1), y), "M1": ols(s, y)}
    OUT.mkdir(exist_ok=True)
    (OUT / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print({k: v for k, v in model.items() if k != "issues"})


# —— 写法（只看价、初稿、拟合段的关系） ——————————————————————————————

def slopes(fair: dict, model: dict) -> dict[str, float]:
    _, hot, cold = model["M1"]["coef"]
    return {n: hot if i < HOT else cold for i, n in enumerate(heat(fair))}


def tilt(fair: dict, slope: dict, t: float) -> dict:
    """每面的分量 p^(1−t·b)，一场之内归一：没选的场分量正好是 1，`best_single` 直接能用。"""
    out = {}
    for n, f in fair.items():
        w = {k: p ** (1 - t * slope[n]) for k, p in f.items()}
        out[n] = {k: v / sum(w.values()) for k, v in w.items()}
    return out


def hottest(faces: dict, fair: dict, k: int) -> list[str]:
    return sorted((n for n, f in faces.items() if len(f) == 1), key=lambda n: (-db._mass(fair, n, faces[n]), int(n)))[:k]


def forced(fair: dict, cells: dict, cap: int, pick: int | None) -> dict:
    rest = [n for n in NOS if n not in cells]
    got = tp.best_single(fair, rest, cap // base.notes(cells), pick=None if pick is None else pick - len(cells))
    return {n: ({**got, **cells})[n] for n in NOS if n in got or n in cells}


def against(fair: dict, n: str) -> str:
    return "310".replace(base.top(fair, n)[0], "")


def guard(fair: dict, n: str) -> str:
    fav = base.top(fair, n)[0]
    if fav == "1":
        fav = max("30", key=lambda f: fair[n][KEY[f]])
    return "31" if fav == "3" else "10"


def write(fair: dict, cap: int, model: dict) -> dict[str, dict]:
    w0 = tp.best_single(fair, NOS, cap, pick=9)
    slope, p0 = slopes(fair, model), slip_group.p_all([w0], fair)
    out = {"W0": w0}
    for k in (1, 2):
        hot = hottest(w0, fair, k)
        out[f"换{k}"] = forced(fair, {n: against(fair, n) for n in hot}, cap, 9)
        out[f"丢{k}"] = tp.best_single(fair, [n for n in NOS if n not in hot], cap, pick=9)
    out["防2"] = forced(fair, {n: guard(fair, n) for n in hottest(w0, fair, 2)}, cap, 9)
    out["奖金加权"] = tp.best_single(tilt(fair, slope, 1.0), NOS, cap, pick=9)
    for i in range(20, -1, -1):
        got = tp.best_single(tilt(fair, slope, i / 20), NOS, cap, pick=9)
        if slip_group.p_all([got], fair) >= FLOOR * p0 - 1e-12:
            out["折中"] = got
            break
    return out


def d0_of(z: Path, r: dict) -> dict[str, dict]:
    path = z / f"{r['issue']}-draft-d0.json"
    doc = read_json(path if path.exists() else z / f"{r['issue']}-draft.json", {}) or {}
    when = parse_bj(doc.get("built_at"))
    if not when or when >= parse_bj(r["deadline"]):
        return {}
    return {c["channel"]: c["faces"] for c in reversed(doc.get("candidates") or []) if c.get("label") == "初稿"}


def make(job) -> dict:
    r, d0, model = job
    fair, out = r["fair"], {"issue": r["issue"], "fair": r["fair"], "乙": write(r["fair"], FLAT, model)}
    if rj := d0.get("renjiu"):
        out["甲"] = {**write(fair, base.notes(rj), model), "D0": rj}
    if sfc := d0.get("shengfucai"):
        w0 = tp.best_single(fair, NOS, base.notes(sfc))
        out["丙"] = {"W0": w0, "D0": sfc, "换1": forced(fair, {n: against(fair, n) for n in hottest(w0, fair, 1)}, base.notes(sfc), None)}
    return out


def gen(data: Path) -> None:
    model = read_json(OUT / "model.json", None)
    jobs = [(r, d0_of(data / "zucai", r), model) for r in rows_of() if r["tier"] == "A"]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(make, jobs))
    (OUT / "tickets.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"出票：乙 {len(rows)} 期、甲 {sum('甲' in r for r in rows)} 期、丙 {sum('丙' in r for r in rows)} 期")


# —— 记分 ——————————————————————————————————————————————————————

def pay(faces: dict, codes: list[str], prow: dict, kind: str) -> float:
    chosen = [len(f) for f in faces.values()]
    won = [len(f) if codes[int(n) - 1] == "*" else int(codes[int(n) - 1] in f) for n, f in faces.items()]
    first, second = winning_notes(chosen, won, pick=9 if kind == "rj" else None)
    if kind == "rj":
        return first * prow["renjiu"]["stake_amount"]
    return sum(k * (prow.get(lv) or {}).get("stake_amount", 0) for k, lv in ((first, "sfc_first"), (second, "sfc_second")) if k)


def grade(rows: list[dict], arena: str, kind: str = "rj") -> dict[str, list[dict]]:
    out: dict[str, list] = {}
    for r in rows:
        for name, faces in r.get(arena, {}).items():
            j = base.judge(faces, r["fair"], r["codes"], r["prow"], kind)
            out.setdefault(name, []).append({"issue": r["issue"], "p": j["p"], "hit": j["hit"], "right": j["right"], "cost": j["cost"],
                                             "prize": pay(faces, r["codes"], r["prow"], kind), "old": j["prize"]})
    return out


def ratio(xs: list[dict], drop: int = 0) -> float:
    """回收率；`drop`：去掉奖金最大的几期的奖金（花费照留，和上午同一算法）。"""
    prizes = sorted((x["prize"] for x in xs), reverse=True)
    return sum(prizes[drop:]) / sum(x["cost"] for x in xs)


def gap(xs: list[dict], ref: list[dict] | None = None) -> dict:
    """回收率（给了 `ref` 就是减去它）的按期自助区间：95% 与 8 个对比的 Bonferroni。"""
    idx = np.random.default_rng(SEED).integers(0, len(xs), (BOOTS, len(xs)))

    def draw(v):
        return np.array([x["prize"] for x in v])[idx].sum(axis=1) / np.array([x["cost"] for x in v])[idx].sum(axis=1)
    d = draw(xs) - (draw(ref) if ref else 0)
    q = np.percentile(d, [2.5, 97.5, FAMILY / 2, 100 - FAMILY / 2])
    return {"diff": ratio(xs) - (ratio(ref) if ref else 0), "ci": q[:2].tolist(), "wide": q[2:].tolist(), "sd": float(d.std())}


def apart(xs, ref, g: dict) -> bool:
    return (g["wide"][0] > 0 or g["wide"][1] < 0) and (ratio(xs, 1) - ratio(ref, 1)) * g["diff"] > 0


def rng2(ci) -> str:
    return f"{ci[0]:+.2f} 到 {ci[1]:+.2f}"


def board(got: dict[str, list[dict]], names) -> tuple[str, dict]:
    body, js = [], {}
    for name in names:
        xs, ref = got[name], None if name == "W0" else got["W0"]
        own, g = gap(xs), gap(xs, ref) if ref else None
        js[name] = {"n": len(xs), "cost": sum(x["cost"] for x in xs), "prize": sum(x["prize"] for x in xs), "hits": sum(x["hit"] for x in xs),
                    "sum_p": sum(x["p"] for x in xs), "ratio": [ratio(xs, k) for k in (0, 1, 2)], "own": own, "gap": g, "apart": bool(ref and apart(xs, ref, g))}
        v = js[name]
        body.append([name, f"¥{v['cost']:,}", f"¥{v['prize']:,.0f}", *(f"{q:.2f}" for q in v["ratio"]), f"{max(0, own['ci'][0]):.2f}–{own['ci'][1]:.2f}",
                     f"{v['sum_p']:.1f}", v["hits"], sum(x["prize"] > x["cost"] for x in xs), f"{g['diff']:+.2f}" if g else "—", rng2(g["ci"]) if g else "—",
                     ("分得开" if v["apart"] else "分不开") if g else "—"])
    return base.table(["写法", "花费", "奖金", "回收", "去掉最大一期", "去掉最大两期", "回收 95% 区间", "按价该中", "中", "回本的期", "比按价最优", "差的 95% 区间", "读法"], body), js


def simulate(rows: list[dict], arena: str, names, model: dict, draws: dict | None = None) -> dict:
    rng, (a, hot, cold), sd = np.random.default_rng(SEED), model["M1"]["coef"], model["M1"]["sd"]
    pays, cost = {n: np.zeros((len(rows), SIMS)) for n in names}, dict.fromkeys(names, 0)
    for i, r in enumerate(rows):
        order, log, opened = heat(r["fair"]), np.full(SIMS, a), {}
        for rank, n in enumerate(order):
            p = np.array([r["fair"][n][KEY[f]] for f in "310"])
            opened[n] = rng.choice(3, SIMS, p=p / p.sum())
            log += (hot if rank < HOT else cold) * -np.log(p)[opened[n]]
        prize = np.minimum(np.exp(log + rng.normal(0, sd, SIMS)), CAP)
        for name in names:
            faces = r[arena][name]
            ok = np.ones(SIMS, bool)
            for n, f in faces.items():
                ok &= np.isin(opened[n], ["310".index(x) for x in f])
            pays[name][i] = ok * prize
            cost[name] += 2 * base.notes(faces)
    roi, out = {n: pays[n].sum(axis=0) / cost[n] for n in names}, {}
    for n in names:
        d, sd_d = roi[n] - roi["W0"], float((roi[n] - roi["W0"]).std())
        if draws is not None:
            draws[n] = d
        out[n] = {"mean": float(roi[n].mean()), "band": np.percentile(roi[n], [2.5, 50, 97.5]).tolist(), "gap": float(d.mean()), "sd": sd_d,
                  "need": math.ceil(len(rows) * (2.8 * sd_d / 0.20) ** 2) if n != "W0" else None}
    return out


def cells(rows: list[dict]) -> str:
    """D0 与 W0 写得不同的格：谁独有的场、同场谁多押了哪些面。"""
    tally: dict[tuple, list] = {}
    for r in rows:
        a, b, fair = r["甲"]["D0"], r["甲"]["W0"], r["fair"]
        for n in NOS:
            fa, fb, code = a.get(n, ""), b.get(n, ""), r["codes"][int(n) - 1]
            if set(fa) == set(fb) or code == "*":
                continue
            fav, p = base.top(fair, n)
            tag = "只有 D0 选了" if not fb else "只有按价选了" if not fa else "同场，写法不同"

            def word(f, fav=fav):
                return "没选" if not f else ("热门单" if f == fav else "别的单") if len(f) == 1 else ("双（含热门）" if fav in f else "双（排热门）") if len(f) == 2 else "包"
            t = tally.setdefault((tag, base.band(p), word(fa), word(fb)), [0, 0.0, 0, 0.0, 0, 0])
            t[0] += 1
            for k, f in ((1, fa), (3, fb)):
                t[k] += min(1.0, db._mass(fair, n, f)) if f else 0
                t[k + 1] += bool(f) and code in f
            t[5] += code != fav
    return base.table(["哪类", "热门价", "D0 写", "按价写", "格数", "D0 该活 / 实活", "按价该活 / 实活", "热门没赢"],
                      [[*k, t[0], f"{t[1]:.1f} / {t[2]}" if k[2] != "没选" else "—", f"{t[3]:.1f} / {t[4]}" if k[3] != "没选" else "—", t[5]]
                       for k, t in sorted(tally.items(), key=lambda kv: (kv[0][0], -kv[1][0]))])


def med(xs) -> str:
    return f"¥{float(np.median(xs)):,.0f}" if len(xs) else "—"


def chart(points: list[tuple], m0: dict) -> str:
    """横轴：开出的 14 个结果按市场价是几分之一；纵轴：任九单注奖金。都取对数。"""
    w, h, left, right, up, down = 760, 470, 84, 24, 78, 62
    x0, x1 = math.floor(min(p[0] for p in points) / math.log(10)), math.ceil(max(p[0] for p in points) / math.log(10))
    y0, y1 = math.floor(math.log10(min(p[1] for p in points))), math.ceil(math.log10(max(p[1] for p in points)))

    def at(s, prize):
        return left + (s / math.log(10) - x0) / (x1 - x0) * (w - left - right), h - down - (math.log10(prize) - y0) / (y1 - y0) * (h - up - down)
    names = {2: "百", 3: "千", 4: "万", 5: "十万", 6: "百万", 7: "千万", 8: "亿", 9: "十亿", 10: "百亿"}
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="PingFang SC, Noto Sans CJK SC, sans-serif" role="img" aria-label="开出的结果越冷，任九单注奖金越高">',
         f'<rect width="{w}" height="{h}" fill="#ffffff"/>', '<text x="20" y="28" font-size="17" font-weight="600" fill="#191919">结果冷一倍，任九单注奖金大约也高一倍</text>']
    for i, (c, t) in enumerate((("#257de0", f"拟合段（≤{CUT}）"), ("#f47230", f"读数段（{int(CUT) + 1} 起）"))):
        s.append(f'<circle cx="{28 + i * 170}" cy="52" r="5" fill="{c}"/><text x="{40 + i * 170}" y="57" font-size="13" fill="#666666">{t}</text>')
    s.append('<path d="M368 52h22" stroke="#666666" stroke-width="2"/><text x="398" y="57" font-size="13" fill="#666666">只用拟合段拟合的线</text>')
    for k in range(y0, y1 + 1):
        _, y = at(x0 * math.log(10), 10 ** k)
        s.append(f'<path d="M{left} {y:.1f}H{w - right}" stroke="#e8e8e8"/><text x="{left - 8}" y="{y + 4:.1f}" font-size="12" text-anchor="end" fill="#666666">¥{10 ** k:,}</text>')
    for k in range(x0, x1 + 1):
        x, _ = at(k * math.log(10), 10 ** y0)
        s.append(f'<text x="{x:.1f}" y="{h - down + 20}" font-size="12" text-anchor="middle" fill="#666666">1/{names.get(k, f"10^{k}")}</text>')
    s.append(f'<text x="{(left + w - right) / 2}" y="{h - 14}" font-size="13" text-anchor="middle" fill="#666666">开出的 14 个结果，按市场价的概率（越往右越冷）</text>')
    a, b = m0["coef"]
    ends = [at(v, math.exp(a + b * v)) for v in (min(p[0] for p in points), max(p[0] for p in points))]
    s.append(f'<path d="M{ends[0][0]:.1f} {ends[0][1]:.1f}L{ends[1][0]:.1f} {ends[1][1]:.1f}" stroke="#666666" stroke-width="2"/>')
    for v, prize, late in points:
        x, y = at(v, prize)
        s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{"#f47230" if late else "#257de0"}" stroke="#ffffff" stroke-width="1.5"/>')
    return "\n".join([*s, "</svg>"]) + "\n"


def score(data: Path, log: bool) -> None:
    results, model, rows = base.Results(data / "zucai"), read_json(OUT / "model.json", None), read_json(OUT / "tickets.json", None)
    md, js = [], {}

    def add(title, body, note=""):
        md.append(f"### {title}\n\n{note + chr(10) + chr(10) if note else ''}{body}")

    def load(rs):
        for r in rs:
            r["codes"], r["prow"] = results(r["issue"])
        return rs
    rows = load(rows)
    late = [r for r in rows if r["issue"] > CUT]
    early = load([{"issue": r["issue"], "fair": r["fair"]} for r in rows_of() if r["issue"] <= CUT])

    # 第 1 问
    pts = [(*s, r["prow"]["renjiu"]["stake_amount"], r["issue"] > CUT) for r in [*early, *late] if (s := surprise(r["fair"], r["codes"]))]
    (OUT / "prize-vs-cold.svg").write_text(chart([(p[0] + p[1], p[2], p[3]) for p in pts], model["M0"]), encoding="utf-8")
    body = []
    for name, x in (("M0 一个斜率", lambda p: (p[0] + p[1],)), ("M1 热 7 / 冷 7", lambda p: p[:2])):
        m = model[name[:2]]
        res = np.array([math.log(p[2]) - m["coef"][0] - sum(b * v for b, v in zip(m["coef"][1:], x(p), strict=True)) for p in pts if p[3]])
        y = np.array([math.log(p[2]) for p in pts if p[3]])
        js[name[:2]] = {**m, "late_corr": float(np.corrcoef(y - res, y)[0, 1]), "late_bias": float(res.mean()), "late_sd": float(res.std(ddof=1)), "late_n": len(y)}
        v = js[name[:2]]
        body.append([name, m["n"], " / ".join(f"{b:.2f}（{lo:.2f}–{hi:.2f}）" for b, (lo, hi) in zip(m["coef"][1:], m["ci"][1:], strict=True)), f"{m['corr']:.2f}", f"{m['sd']:.2f}",
                     len(y), f"{v['late_corr']:.2f}", f"{v['late_bias']:+.2f}（±{1.96 * v['late_sd'] / math.sqrt(len(y)):.2f}）", f"{v['late_sd']:.2f}"])
    add("表 1 奖金对意外度（对数）", base.table(["关系", "拟合期数", "斜率（95% 区间）", "相关", "残差离散", "读数段期数", "相关", "平均偏差", "残差离散"], body))
    body = []
    for k in range(6):
        a, b = ([r["prow"]["renjiu"]["stake_amount"] for r in part if (fallen(r["fair"], r["codes"]) == k if k < 5 else fallen(r["fair"], r["codes"]) >= 5)] for part in (early, late))
        body.append([k if k < 5 else "5+", len(a), med(a), len(b), med(b), med(a + b), f"¥{min(a + b):,.0f}–¥{max(a + b):,.0f}" if a + b else "—"])
    add("表 2 全板大热门倒了几个，任九单注奖金", base.table(["倒几个", "拟合段期数", "奖金中位", "读数段期数", "奖金中位", "合起来中位", "最低到最高"], body))

    # 第 2 问
    jia = [r for r in rows if "甲" in r]
    got = grade(jia, "甲")
    t, js["甲54"] = board({k: got[k] for k in ("W0", "D0")}, ("W0", "D0"))
    add("表 3 D0 对同注数按价最优（54 期）", t)
    every = sorted((r["prow"]["renjiu"]["stake_amount"] for r in rows), reverse=True)
    body = []
    for x, y, r in zip(got["D0"], got["W0"], jia, strict=True):
        if x["hit"] or y["hit"]:
            prize = r["prow"]["renjiu"]["stake_amount"]
            body.append([r["issue"], f"¥{prize:,.0f}", f"{every.index(prize) + 1} / {len(every)}", fallen(r["fair"], r["codes"]), *(f"中，¥{v['prize']:,.0f}（花 ¥{v['cost']}）" if v["hit"] else f"对 {v['right']}（花 ¥{v['cost']}）" for v in (x, y))])
    add("表 4 D0 或按价票中了的期", base.table(["期", "单注奖金", "在 91 期里排第几", "大热门倒几个", "D0", "按价最优"], body))
    add("表 5 D0 与按价最优写得不同的格", cells(jia))
    shape = []
    for name in ("D0", "W0"):
        fs = [(r["fair"], r["甲"][name]) for r in jia]
        big = [sum(base.top(f, n)[1] >= base.BIG for n in t) / max(1, sum(base.top(f, n)[1] >= base.BIG for n in NOS)) for f, t in fs]
        shape.append([name, *(f"{sum(sum(len(v) == k for v in t.values()) for _, t in fs) / len(fs):.2f}" for k in (1, 2, 3)), f"{np.mean(big) * 100:.0f}%",
                      f"{sum(sum(base.top(f, n)[0] not in v for n, v in t.items()) for f, t in fs) / len(fs):.2f}", f"{sum(sum(base.top(f, n)[1] < base.SMALL for n in t) for f, t in fs) / len(fs):.2f}"])
    add("表 6 两张票的样子（每期平均）", base.table(["写法", "单", "双", "包", "板上大热门选进来的比例", "排掉热门的格", "选了几场硬币（<45%）"], shape))

    # 第 3 问
    names = ("W0", *OTHERS)
    arenas = (("甲·读数段", [r for r in late if "甲" in r], "甲", names, "表 7 主表：注数帽＝D0，读数段"),
              ("乙·读数段", late, "乙", tuple(n for n in names if n != "D0"), "表 8 注数帽 256（¥512），读数段"),
              ("乙·91期", rows, "乙", tuple(n for n in names if n not in ("D0", *FITTED)), "表 9 注数帽 256（¥512），A 全部期（只列不用拟合的写法）"))
    keep = {}
    for key, part, arena, use, title in arenas:
        keep[key] = grade(part, arena)
        t, js[key] = board(keep[key], use)
        add(title + f"（{len(part)} 期）", t)
    for key, part, arena, use, _ in arenas[:2]:
        js[f"模拟·{key}"] = sim = simulate(part, arena, use, model)
        add(f"表 {10 if arena == '甲' else 11} 价对、奖金照拟合关系走时应该看到什么（{key}，模拟 {SIMS:,} 次）",
            base.table(["写法", "期望回收", f"{len(part)} 期回收：低 2.5% / 中位 / 高 2.5%", "期望差", f"{len(part)} 期差的标准差", "认出 0.20 的差要几期"],
                       [[n, f"{v['mean']:.2f}", " / ".join(f"{q:.2f}" for q in v["band"]), "—" if n == "W0" else f"{v['gap']:+.2f}", "—" if n == "W0" else f"{v['sd']:.2f}", v["need"] or "—"] for n, v in sim.items()]))
    body = []
    for n in names:
        xs = [x for x in keep["甲·读数段"][n] if x["hit"]]
        body.append([n, len(xs), "、".join(f"{x['issue']} ¥{x['prize']:,.0f}" for x in sorted(xs, key=lambda x: -x["prize"])) or "没中"])
    add("表 12 主表里中的是哪几期", base.table(["写法", "中", "期与奖金（从大到小）"], body))
    old = {n: sum(x["old"] - x["prize"] for x in xs) for n, xs in grade(rows, "乙").items()}
    add("表 13 胜负彩看一眼（注数帽＝D0 胜负彩，54 期，含二等奖）", board(grade([r for r in rows if "丙" in r], "丙", "sfc"), ("W0", "D0", "换1"))[0],
        f"作废场中奖注数两种算法的差（乙 91 期，上午减这里）：{ {k: round(v) for k, v in old.items() if v} or '没有差'}。")
    js["逐期"] = keep
    (OUT / "tables.md").write_text("\n".join(md), encoding="utf-8")
    (OUT / "scores.json").write_text(json.dumps(js, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print("\n".join(md))
    if log:
        from experiments.attempts import log_attempt
        main = js["甲·读数段"]
        log_attempt("cold_keep_backtest 把冷场留在票里", f"甲 读数段 n={main['W0']['n']} 8 个对比（Bonferroni）；回收差对按价最优 {main['W0']['ratio'][0]:.2f}",
                    " ".join(f"{n}={main[n]['gap']['diff']:+.2f}[{main[n]['gap']['ci'][0]:+.2f},{main[n]['gap']['ci'][1]:+.2f}]" for n in OTHERS),
                    f"分得开的：{'、'.join(n for n in OTHERS if main[n]['apart']) or '没有'}；历史回看只当线索不当证据")


def extra(data: Path) -> None:
    results, model, js = base.Results(data / "zucai"), read_json(OUT / "model.json", None), read_json(OUT / "scores.json", None)
    rows, md, names = read_json(OUT / "tickets.json", None), [], ("W0", *OTHERS)
    plain = tuple(n for n in names if n not in ("D0", *FITTED))
    second = [{"issue": r["issue"], "fair": r["fair"], "乙": write(r["fair"], FLAT, model)} for r in rows_of() if r["tier"] == "B"]
    for r in [*rows, *second]:
        r["codes"], r["prow"] = results(r["issue"])
    late = [r for r in rows if r["issue"] > CUT]

    def hits(tag, got, use):
        return [[tag, *base.crow(n, base.calib([x["p"] for x in got[n]], sum(x["hit"] for x in got[n])))] for n in use]
    body = hits("甲 54 期", grade([r for r in rows if "甲" in r], "甲"), ("W0", "D0")) + hits("甲 读数段", js["逐期"]["甲·读数段"], names)
    body += hits("乙 91 期", js["逐期"]["乙·91期"], plain) + hits("乙 B 样本", grade(second, "乙"), plain)
    md.append("### 附表 E1 中的次数对按价该中\n\n" + base.table(["场子", *base.CHEAD], body))
    body = []
    for tag, part in (("A 91 期", rows), ("A 读数段", late), ("B 63 期", second)):
        for k in (1, 2):
            got = [(base.top(r["fair"], n)[1], r["codes"][int(n) - 1]) + (base.top(r["fair"], n)[0],) for r in part for n in hottest(r["乙"]["W0"], r["fair"], k)[k - 1:]]
            got = [g for g in got if g[1] != "*"]
            e, w, v = sum(g[0] for g in got), sum(g[1] == g[2] for g in got), sum(g[0] * (1 - g[0]) for g in got)
            body.append([tag, f"第 {k} 热的单", len(got), f"{e:.1f}（{base.pc(e / len(got), 1)}）", f"{w}（{base.pc(w / len(got), 1)}）", f"{(w - e) / math.sqrt(v):+.2f}"])
    md.append("### 附表 E2 按价最优里最热的单赢了多少\n\n" + base.table(["样本", "哪个单", "场", "按价该赢", "实际赢", "z"], body))
    md.append("### 附表 E3 不用拟合的写法在 B 样本上（63 期，26035–26102，收盘价，注数帽 256）\n\n" + board(grade(second, "乙"), plain)[0])
    body = []
    for key, arena, use in (("甲·读数段", "甲", names), ("乙·读数段", "乙", tuple(n for n in names if n != "D0"))):
        draws: dict = {}
        simulate([r for r in late if arena in r], arena, use, model, draws)
        for n in use[1:]:
            g = js[key][n]["gap"]
            need = [math.ceil(len(late) * (2.8 * sd / g["diff"]) ** 2) for sd in (g["sd"], float(draws[n].std()))]
            body.append([key, n, f"{g['diff']:+.2f}", f"{float((draws[n] <= g['diff']).mean()) * 100:.0f}%", f"{js[key][n]['hits']}", f"{need[0]:,}", f"{need[1]:,}"])
    md.append("### 附表 E4 实际的差，在「价对、奖金照拟合关系走」的模拟里排在什么位置\n\n"
              + base.table(["场子", "写法", "实际的差", "模拟里不高于它的比例", "中", "认出这么大的差要几期：照实际离散", "照模拟离散"], body))
    (OUT / "extra.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=("fit", "gen", "score", "extra"))
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--log", action="store_true")
    args = ap.parse_args()
    if args.step == "score":
        score(args.data_dir, args.log)
    else:
        {"fit": fit, "gen": gen, "extra": extra}[args.step](args.data_dir)
