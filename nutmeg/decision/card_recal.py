"""前瞻实验 F29：类型卡五类的外部逐类再校准（2026-12-21 Jun「登记，照例走内核正式登记」）。

主张：类型卡带追问的五类（翻车、闷局平、互相保守、对攻、一边倒），用外部系数逐类 logistic
再校准 `sigmoid(a + b·logit(现役隐含))` 之后，对数损失比现役（`match_types.implied`，比例去水价
反推比分矩阵）低。系数在登记时一次定死（`COEFS`，`experiments/f29_card_recal_fit.py` 在
football-data 赛季 1920–2627、开球 ≤ 2026-11-30 上拟合），之后不再拟合。

只记数与展示，出口全 none：读数前类型卡、门槛、点到、展示都不动，这条实验不许被引用成任何
票面的理由。认法、系数、数据来源、门槛读数前都不改（改＝`rsi amend` / 新 epoch）。

- **外部新场**：football-data 主表 22 个联赛（`prescreen.FD_DIVS`）当季文件
  `external/football-data-live/<季>/<级别>.csv`，市场均价收盘 `AvgCH/AvgCD/AvgCA` 比例去水、要有全场
  比分；比赛日（文件里的当地日期）2026-12-22 起。按（比赛日、级别、主队、客队）去重。
- **深研场**：样本表视图（`s1_monthly.load_views`，与系统一周报同一份）里研究前瞻
  （`research.prospective`）、价是读判时的 15 家均价（`price_src == "read_time"`，与类型卡的
  `price_given` 同源；退到体彩价的场不计）、有全场比分的场；北京开球日 2026-12-22 起
  （12-01 至 12-21 是系统一冻结测试月，不读）。
- **逐行**：每场每类一行；翻车只在比例去水热门 ≥57% 的场上算（与类型定义同），赛后标签缺的类不计。
  行差＝再校准的对数损失 − 现役的对数损失（概率夹在 [1e-4, 1−1e-4]），负数＝再校准更准。
- **读数**：外部按（比赛日、编号）排序取前 `n_min` 场，五类合并的行差均值，区间按比赛日整簇自助
  2,000 次（种子 7）、95%；深研场取开球日不晚于外部第 `n_min` 场比赛日的场，同法读。只读一次。
- **判法**（两条同时成立才算过）：① 外部区间上沿 < 0；② 深研场点估计 ≤ 0。写进内核的 grade
  把两条合成一条边：`ci_high_pp`＝max(外部区间上沿, 深研场点估计)，内核 gt＋ci_lower 判——
  上沿 ≤ 0 成立、外部区间下沿 > 0 证伪（再校准显著更差）、其余看不出。单位：行差 × 1000。

类型规则钉在 `match_types.VERSION`（t0）与热门线 0.57：升版本而本文件没跟着改时，结账报错。
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path

import numpy as np

PIN_TYPES = "t0"
PIN_HOT = 0.57
STAR = ("upset", "stalemate", "cagey", "shootout", "rout")
FACES = ("3", "1", "0")
EPS = 1e-4
SCALE = 1000.0
"""grade 的单位：每行对数损失差 × 1000（千分之一 nat）。"""
BOOTS, SEED = 2000, 7

F29 = {"exp_id": "F29", "date_from": "2026-12-22", "n_min": 6100, "own_min": 300,
       "date_to": "2027-12-31"}
"""起点：登记次日（深研场同日起；12-01 至 12-21 的外部场 §25 没读过，但 10 个级别已由赛后画像每天
拉进 football-data-live 读过比分，干脆从登记次日起）。门槛 6,100 场：§25 留出段效应 −0.0006、
区间半宽 0.00020（25,525 场）→ 区间上沿 < 0、双侧 95%、功效 80% 约 6,012 场，取整到百。
按 2025/26 赛季逐月场数，12-22 起到赛季末约 4,100 场，下赛季约 10 月下旬满；到期 2027-12-31。
深研场至少 300 场（约一个月）才读。"""

COEFS: dict[str, tuple[float, float]] = {
    "upset": (-0.0641, 1.1326),
    "stalemate": (0.1311, 1.1542),
    "cagey": (-0.1452, 0.9281),
    "shootout": (-0.0932, 0.8652),
    "rout": (-0.0601, 0.9850),
}
"""(a, b)：football-data 22 个联赛、赛季 1920–2627（开球 ≤ 2026-11-30；本地文件实际到 11-09）
55,697 场上拟合，不加罚（`experiments/f29_card_recal_fit.py`，产出
`experiments/prescreen/2026-12-21-f29-card-recal.json`）。登记后不再拟合。"""


def _pin() -> None:
    from nutmeg.decision import match_types as mt

    if mt.VERSION != PIN_TYPES or mt.HOT != PIN_HOT:
        raise ValueError(f"类型规则变了（{mt.VERSION} / 热门线 {mt.HOT}，登记时 {PIN_TYPES} / "
                         f"{PIN_HOT}）：F29 认法冻结，改认法走 rsi amend")


def recal(p: float, type_id: str) -> float:
    a, b = COEFS[type_id]
    p = min(max(float(p), EPS), 1 - EPS)
    return 1.0 / (1.0 + math.exp(-(a + b * math.log(p / (1 - p)))))


def _loss(p: float, y: int) -> float:
    p = min(max(float(p), EPS), 1 - EPS)
    return -math.log(p) if y else -math.log(1 - p)


# ── 外部新场 ────────────────────────────────────────────────────────────────

def seasons_between(day_from: str, day_to: str) -> list[str]:
    from nutmeg.decision.postmatch import season_of

    a, b = season_of(date.fromisoformat(day_from)), season_of(date.fromisoformat(day_to))
    out, y = [], int(a[:2])
    while True:
        s = f"{y % 100:02d}{(y + 1) % 100:02d}"
        out.append(s)
        if s == b or len(out) > 5:
            return out
        y += 1


def _odd(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x > 1.0 else None


def _goals(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def _fd_day(s: str) -> str | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s.strip(), fmt).date().isoformat()
        except ValueError:
            pass
    return None


def fd_rows(data_dir: Path, *, date_from: str = F29["date_from"],
            date_to: str = F29["date_to"]) -> list[dict]:
    """football-data-live 当季文件 → 外部新场（比例去水、全场比分），按（比赛日、编号）排。"""
    from nutmeg.decision.postmatch import FD_LIVE
    from nutmeg.decision.prescreen import FD_DIVS

    seen: dict[str, dict] = {}
    for season in seasons_between(date_from, date_to):
        for div in FD_DIVS:
            path = Path(data_dir) / FD_LIVE / season / f"{div}.csv"
            if not path.exists():
                continue
            with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
                for r in csv.DictReader(fh):
                    day = _fd_day(r.get("Date") or "")
                    odds = [_odd(r.get(c)) for c in ("AvgCH", "AvgCD", "AvgCA")]
                    ft = (_goals(r.get("FTHG")), _goals(r.get("FTAG")))
                    if (not day or day < date_from or day > date_to or None in odds
                            or None in ft):
                        continue
                    inv = [1 / o for o in odds]
                    fair = {f: v / sum(inv) for f, v in zip(FACES, inv, strict=True)}
                    key = f"{div}|{day}|{r.get('HomeTeam')}|{r.get('AwayTeam')}"
                    seen[key] = {"id": key, "day": day, "fair": fair, "ft": ft}
    return sorted(seen.values(), key=lambda x: (x["day"], x["id"]))


def own_rows(views: Sequence, *, date_from: str = F29["date_from"],
             date_to: str = F29["date_to"]) -> list[dict]:
    """样本表视图 → 深研场（研究前瞻、读判时价、有全场比分），按（开球日、键）排。"""
    out = []
    for v in views:
        if (not (v.research or {}).get("prospective") or v.price_src != "read_time"
                or v.ft is None or not v.day or v.day < date_from or v.day > date_to):
            continue
        out.append({"id": v.key, "day": v.day, "fair": dict(v.fair), "ft": tuple(v.ft)})
    return sorted(out, key=lambda x: (x["day"], x["id"]))


# ── 读数 ────────────────────────────────────────────────────────────────────

def _fair_key(fair: dict) -> str:
    return "|".join(f"{float(fair[f]):.6f}" for f in FACES)


def row_diffs(rows: Sequence[dict], *, cache: dict | None = None) -> tuple[list[float], list[str]]:
    """每场每类一行：(再校准 − 现役 的对数损失差, 比赛日)。`cache`：fair 键 → 五类现役隐含。"""
    from nutmeg.decision import match_types as mt

    _pin()
    types = tuple(t for t in mt.TYPES if t.id in STAR)
    diffs, days = [], []
    for r in rows:
        k = _fair_key(r["fair"])
        cur = None if cache is None else cache.get(k)
        if cur is None:
            cur = {t: v for t, v in mt.implied(r["fair"], types=types).items()}
            if cache is not None:
                cache[k] = cur
        labels = mt.label_post(None, r["ft"], r["fair"], types=types)
        hot = max(r["fair"].values()) >= mt.HOT
        for t in STAR:
            y = labels.get(t)
            if y is None or cur.get(t) is None or (t == "upset" and not hot):
                continue
            diffs.append(_loss(recal(cur[t], t), int(y)) - _loss(cur[t], int(y)))
            days.append(r["day"])
    return diffs, days


def cluster_ci(diffs: Sequence[float], days: Sequence[str]) -> tuple[float, float, float]:
    """均值与 95% 区间，按比赛日整簇自助（与 §25 `s1_round1.cluster_ci` 同一算法）。"""
    d = np.asarray(diffs, dtype=float)
    groups: dict[str, list[int]] = {}
    for i, day in enumerate(days):
        groups.setdefault(day, []).append(i)
    sums = np.array([d[idx].sum() for idx in groups.values()])
    counts = np.array([len(idx) for idx in groups.values()])
    pick = np.random.default_rng(SEED).integers(0, len(sums), size=(BOOTS, len(sums)))
    means = sums[pick].sum(axis=1) / counts[pick].sum(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(d.mean()), float(low), float(high)


def counts(ext: Sequence[dict], own: Sequence[dict], *, n_min: int) -> dict:
    """进度：外部场数，以及截到外部第 n_min 场比赛日（没满就是全部）的深研场数。不碰赛果。"""
    cut = ext[n_min - 1]["day"] if len(ext) >= n_min else None
    return {"n_ext": len(ext), "n_own": len(own), "cutoff": cut,
            "n_own_cut": len(own) if cut is None else sum(r["day"] <= cut for r in own)}


def f29_reading(ext: Sequence[dict], own: Sequence[dict], *, n_min: int,
                cache: dict | None = None) -> dict:
    """外部取前 n_min 场（不足取全部），深研场取同一截止日之前的；两边五类合并行差。"""
    take = list(ext[:n_min])
    cut = take[-1]["day"] if take else ""
    own_take = [r for r in own if r["day"] <= cut]
    d_ext, days_ext = row_diffs(take, cache=cache)
    d_own, days_own = row_diffs(own_take, cache=cache)
    out = {"n_ext": len(take), "n_own": len(own_take), "cutoff": cut,
           "rows_ext": len(d_ext), "rows_own": len(d_own),
           "keys": [r["id"] for r in take] + [r["id"] for r in own_take],
           "ext": cluster_ci(d_ext, days_ext) if d_ext else None,
           "own": cluster_ci(d_own, days_own) if d_own else None,
           "_hash_src": [round(x, 9) for x in d_ext + d_own]}
    return out


def grade_f29(ext: Sequence[dict], own: Sequence[dict], *, window: dict, falsifier: dict,
              today: str, cache: dict | None = None):
    """(GradeResult | None, 进度文字)。外部没满 n_min 或深研场不足 own_min、且没到期 → None
    （不写 grade、不显示读数）。到期仍没满 → 用已有的场写一份 grade，内核判 expired。"""
    from nutmeg.decision.rsi_grading import GradeResult

    n_min = int(falsifier["n_min"])
    own_min = int(window.get("own_min") or F29["own_min"])
    c = counts(ext, own, n_min=n_min)
    due = today > str(window["date_to"])
    if (c["n_ext"] < n_min or c["n_own_cut"] < own_min) and not due:
        return None, (f"F29 [prospective] 读数前只看进度：外部新场 {c['n_ext']}/{n_min}，"
                      f"深研场 {c['n_own_cut']}（至少 {own_min}）；不写 grade、不显示读数；"
                      f"{window['date_to']} 到期")
    r = f29_reading(ext, own, n_min=n_min, cache=cache)
    if r["ext"] is None:
        raise ValueError("到期了但外部新场一场都没有：查 football-data-live 有没有在拉")
    m, lo, hi = r["ext"]
    own_pt = r["own"][0] if r["own"] else None
    edge = hi if own_pt is None else max(hi, own_pt)
    raw = json.dumps([r["keys"], r["_hash_src"]], ensure_ascii=False)
    g = GradeResult(stratum="pooled", n_cum=r["n_ext"], metric_value_pp=m * SCALE,
                    ci_low_pp=lo * SCALE, ci_high_pp=edge * SCALE,
                    cost_axis_pp=None if own_pt is None else own_pt * SCALE,
                    as_of_policy="football-data-live AvgC close (local day) + "
                                 "research_before_kickoff read_time price (decision-samples-v1)",
                    inputs_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                    computed_by="nutmeg.decision.card_recal.f29_reading",
                    selected_keys=tuple(r["keys"]))
    own_txt = ("深研场没有可读的场" if r["own"] is None else
               "深研场 {} 场 {} 行 {:+.3f} [{:+.3f}, {:+.3f}]".format(
                   r["n_own"], r["rows_own"], *(x * SCALE for x in r["own"])))
    note = (f"F29 读数（×1000）：外部前 {r['n_ext']} 场 {r['rows_ext']} 行（截到 {r['cutoff']}）"
            f"{m * SCALE:+.3f} [{lo * SCALE:+.3f}, {hi * SCALE:+.3f}]；{own_txt}；"
            f"写进内核的区间上沿＝max(外部上沿, 深研点估计)＝{edge * SCALE:+.3f}"
            + ("（到期、没满门槛）" if c["n_ext"] < n_min else ""))
    return g, note


def load_cache(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_cache(path: Path, cache: dict) -> None:
    from nutmeg.decision.files import write_text_atomic

    write_text_atomic(Path(path), json.dumps(cache, sort_keys=True))
