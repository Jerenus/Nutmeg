"""价格位移模型第一轮（事前读法：docs/superpowers/specs/2026-12-03-line-move-model-prereg.md）。

底座：外部场 2019/20–2024/25 训练，只用截点价、大小球价、日历与联赛；带 L2 的逻辑回归（T1 大位移、
T2 方向）与岭回归（T3 位移量）。留出段＝2025/26 与 2026/27，**只读一次**。

  dry   训练段内自检：拿 2024/25 当假留出段，训练用更早的五个赛季。不碰真留出段、不碰深研场。
  read  真读数：R1–R3、R6 在外部留出段；R4 把底座搬到深研场；R5 深研场上按比赛日 5 折，
        「底座 + 深研事实」对「只有底座」。结果写 `.nutmeg-data/models/s1-line-move/report.json`。

用法：uv run python experiments/s1_line_move.py dry
      uv run python experiments/s1_line_move.py read
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

import s1_round1 as r1  # noqa: E402

TABLE = Path(".nutmeg-data/models/s1-samples/s1-unified-2026-12-03.jsonl.gz")
SAMPLES = Path("experiments/decision-samples-v1.jsonl")
OUT = Path(".nutmeg-data/models/s1-line-move")
TRAIN_SEASONS = ("1920", "2021", "2122", "2223", "2324", "2425")
HOLD_SEASONS = ("2526", "2627")
BIG_PP = 2.0
L2 = 1.0
TOP_SHARE = 0.30
BOOTS = 1000
FACES = ("3", "1", "0")
PASS = {"R1_auc": 0.58, "R1_low": 0.55, "R2_low": 0.52, "R3_max": -0.00035, "R6_recall": 0.40,
        "R6_low": 0.30}


# ---------- 取数 ----------

def load() -> tuple[list[dict], list[dict]]:
    fd, own = [], []
    with gzip.open(TABLE, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if not row["post"].get("move"):
                continue
            if row["source"] == "fd":
                if not row.get("dup_of"):
                    fd.append(row)
            else:
                own.append(row)
    return fd, own


def season(row: dict) -> str:
    return row["id"].split("|")[1]


def fav_of(fair: dict) -> str:
    return max(FACES, key=lambda f: fair[f])


def targets(row: dict) -> tuple[float, float, float, float]:
    """→ (大位移, 方向, 热门面位移 pp, 平局面位移 pp)。"""
    fair, move = row["input"]["market"]["fair"], row["post"]["move"]
    fav = fav_of(fair)
    return float(abs(move[fav]) >= BIG_PP), float(move[fav] > 0), move[fav], move["1"]


def actual(row: dict) -> str:
    ft = row["post"]["ft"]
    return "3" if ft[0] > ft[1] else ("1" if ft[0] == ft[1] else "0")


class Base:
    """底座特征：截点价、大小球、日历、联赛。联赛表只从训练段取，没见过的归「其他」（全 0）。"""

    def __init__(self, train: list[dict]):
        self.leagues = sorted({r["league"] for r in train if r["source"] == "fd"})
        over = [r["input"]["market"].get("over25") for r in train]
        self.over_mean = float(np.mean([o for o in over if o is not None]))
        fav = np.array([max(r["input"]["market"]["fair"].values()) for r in train])
        self.cuts = np.quantile(fav, np.linspace(0.1, 0.9, 9))

    def row(self, r: dict) -> list[float]:
        fair = r["input"]["market"]["fair"]
        fav = fav_of(fair)
        p = sorted((fair[f] for f in FACES), reverse=True)
        over = r["input"]["market"].get("over25")
        day = date.fromisoformat(r["day"])
        x = [p[0], p[0] ** 2, p[1], fair["1"], float(fav == "3"), float(fav == "0"),
             over if over is not None else self.over_mean, float(over is None),
             float(day.weekday() in (1, 2, 3))]
        x += [float(p[0] > c) for c in self.cuts]
        x += [float(day.weekday() == k) for k in range(6)]
        x += [float(day.month == m) for m in range(1, 12)]
        x += [float(r["source"] == "fd" and r["league"] == code) for code in self.leagues]
        return x

    def matrix(self, rows: list[dict]) -> np.ndarray:
        return np.array([self.row(r) for r in rows], dtype=float)


def ridge_fit(x: np.ndarray, y: np.ndarray, l2: float = L2) -> np.ndarray:
    x1 = np.column_stack([np.ones(len(x)), x])
    pen = np.eye(x1.shape[1]) * l2
    pen[0, 0] = 1e-6
    return np.linalg.solve(x1.T @ x1 + pen, x1.T @ y)


def ridge_predict(beta: np.ndarray, x: np.ndarray) -> np.ndarray:
    return np.column_stack([np.ones(len(x)), x]) @ beta


# ---------- 读数 ----------

def auc(score: np.ndarray, y: np.ndarray) -> float:
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1)
    s = score[order]
    start = 0
    for i in range(1, len(s) + 1):          # 并列取平均名次
        if i == len(s) or s[i] != s[start]:
            if i - start > 1:
                ranks[order[start:i]] = (start + 1 + i) / 2
            start = i
    pos = y.sum()
    neg = len(y) - pos
    if pos == 0 or neg == 0:
        return float("nan")
    return float((ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * neg))


def by_day(days: list[str]) -> list[np.ndarray]:
    groups: dict = {}
    for i, day in enumerate(days):
        groups.setdefault(day, []).append(i)
    return [np.array(v) for v in groups.values()]


def boot(stat, days: list[str], *, seed: int = 7) -> tuple[float, float, float]:
    """按比赛日整簇自助：`stat(下标数组) → 数`。"""
    groups = by_day(days)
    point = stat(np.concatenate(groups))
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(BOOTS):
        pick = rng.integers(0, len(groups), len(groups))
        vals.append(stat(np.concatenate([groups[k] for k in pick])))
    low, high = np.nanpercentile(vals, [2.5, 97.5])
    return float(point), float(low), float(high)


def outcome_gain(rows: list[dict], d_fav: np.ndarray, d_draw: np.ndarray) -> np.ndarray:
    """逐场：−ln(截点价 + 预测位移 给实际结果的概率) + ln(截点价给的概率)。负＝更准。"""
    out = []
    for r, a, b in zip(rows, d_fav, d_draw, strict=True):
        fair = r["input"]["market"]["fair"]
        fav = fav_of(fair)
        dog = next(f for f in FACES if f not in (fav, "1"))
        shift = {fav: a / 100, "1": b / 100} if fav != "1" else {"1": a / 100}
        new = {f: fair[f] + shift.get(f, 0.0) for f in FACES}
        if fav != "1":
            new[dog] = fair[dog] - a / 100 - b / 100
        new = {f: min(max(v, 1e-4), 1.0) for f, v in new.items()}
        total = sum(new.values())
        act = actual(r)
        out.append(-np.log(new[act] / total) + np.log(fair[act]))
    return np.array(out)


def fit_base(train: list[dict]) -> dict:
    base = Base(train)
    x = base.matrix(train)
    t = np.array([targets(r) for r in train])
    ones = np.ones(len(train))
    return {"base": base,
            "big": r1.fit_logistic(x, t[:, 0], ones, l2=L2),
            "dir": r1.fit_logistic(x, t[:, 1], ones, l2=L2),
            "fav": ridge_fit(x, t[:, 2]), "draw": ridge_fit(x, t[:, 3])}


def score(model: dict, rows: list[dict]) -> dict:
    x = model["base"].matrix(rows)
    return {"big": r1.predict(model["big"], x), "dir": r1.predict(model["dir"], x),
            "fav": ridge_predict(model["fav"], x), "draw": ridge_predict(model["draw"], x)}


def read_block(rows: list[dict], pred: dict) -> dict:
    t = np.array([targets(r) for r in rows])
    days = [r["day"] for r in rows]
    gain = outcome_gain(rows, pred["fav"], pred["draw"])

    def recall(idx):
        n_top = max(1, int(round(TOP_SHARE * len(idx))))
        top = idx[np.argsort(-pred["big"][idx])[:n_top]]
        return t[top, 0].sum() / max(t[idx, 0].sum(), 1.0)

    return {"n": len(rows), "big_rate": float(t[:, 0].mean()), "up_rate": float(t[:, 1].mean()),
            "R1_auc_big": boot(lambda i: auc(pred["big"][i], t[i, 0]), days),
            "R2_auc_dir": boot(lambda i: auc(pred["dir"][i], t[i, 1]), days),
            "R3_outcome_gain": boot(lambda i: float(gain[i].mean()), days),
            "R6_recall_top30": boot(recall, days),
            "T3_mse_gain_vs_zero": boot(
                lambda i: float(((t[i, 2] - pred["fav"][i]) ** 2).mean()
                                - (t[i, 2] ** 2).mean()), days)}


def show(title: str, block: dict) -> None:
    f = lambda v, k=4: f"{v[0]:+.{k}f} [{v[1]:+.{k}f}, {v[2]:+.{k}f}]"  # noqa: E731
    print(f"\n[{title}] n={block['n']}｜大位移占 {block['big_rate']:.1%}"
          f"｜热门被买高占 {block['up_rate']:.1%}")
    print(f"  R1 大位移 AUC        {f(block['R1_auc_big'], 3)}")
    print(f"  R2 方向 AUC          {f(block['R2_auc_dir'], 3)}")
    print(f"  R3 赛果对数损失差    {f(block['R3_outcome_gain'], 5)}")
    print(f"  R6 前 30% 抓到的大位移 {f(block['R6_recall_top30'], 3)}")
    print(f"  T3 位移量均方误差差（对「不动」） {f(block['T3_mse_gain_vs_zero'], 3)}")


# ---------- 深研事实（R5）----------

def fact_features(row: dict, load: dict | None) -> list[float]:
    a = (row["judgments"] or {}).get("analyst") or {}
    ans = a.get("answers") or {}
    fair = row["input"]["market"]["fair"]
    fav = fav_of(fair)
    fav_side = {"3": "home", "0": "away"}.get(fav)
    dog_side = {"home": "away", "away": "home"}.get(fav_side)
    yes = lambda key: float(ans.get(key) == "yes")  # noqa: E731
    rest = lambda side: ((load or {}).get(side) or {}).get("rest_days")  # noqa: E731
    fr, dr = rest(fav_side) if fav_side else None, rest(dog_side) if dog_side else None
    return [float(a.get("anchor_integrity") == "fail"), float(a.get("hole_rel") == "fav"),
            float(ans.get("S_spine_intact") == "no"),
            yes(f"F_absence_{fav_side}") if fav_side else 0.0,
            yes(f"F_absence_{dog_side}") if dog_side else 0.0,
            float(a.get("market_read") == "overpriced"),
            float(a.get("label") in ("real", "strong")),
            float(a.get("stance_structure") == "single"),
            float((a.get("confidence") or 0) >= 3),
            float(fr is not None and fr <= 3), float(dr is not None and dr <= 3),
            float(fr is not None and dr is not None and fr < dr)]


def r5(own: list[dict], model: dict) -> dict:
    loads = {}
    for line in SAMPLES.open(encoding="utf-8"):
        doc = json.loads(line)
        for key in (doc.get("match_id"), doc.get("key"),
                    f"{doc.get('date')}|{doc.get('jczq_code')}" if doc.get("jczq_code") else None):
            if key:
                loads.setdefault(key, doc.get("load"))
    pred = score(model, own)
    t = np.array([targets(r) for r in own])
    folds = np.array([r["fold"] for r in own])
    days = [r["day"] for r in own]
    logit = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))  # noqa: E731
    facts = np.array([fact_features(r, loads.get(r["id"].split("|", 1)[1])) for r in own])
    xb_big, xb_fav = logit(pred["big"])[:, None], pred["fav"][:, None]
    out = {k: np.zeros(len(own)) for k in ("big_base", "big_full", "fav_base", "fav_full")}
    ones = np.ones(len(own))
    for k in sorted(set(folds.tolist())):
        h = folds == k
        for name, x in (("base", xb_big), ("full", np.hstack([xb_big, facts]))):
            beta = r1.fit_logistic(x[~h], t[~h, 0], ones[~h], l2=L2)
            out[f"big_{name}"][h] = r1.predict(beta, x[h])
        for name, x in (("base", xb_fav), ("full", np.hstack([xb_fav, facts]))):
            out[f"fav_{name}"][h] = ridge_predict(ridge_fit(x[~h], t[~h, 2]), x[h])
    return {"n": len(own),
            "auc_big_base": boot(lambda i: auc(out["big_base"][i], t[i, 0]), days),
            "auc_big_full": boot(lambda i: auc(out["big_full"][i], t[i, 0]), days),
            "R5_auc_big_full_minus_base": boot(
                lambda i: auc(out["big_full"][i], t[i, 0]) - auc(out["big_base"][i], t[i, 0]),
                days),
            "R5_mse_fav_full_minus_base": boot(
                lambda i: float(((t[i, 2] - out["fav_full"][i]) ** 2).mean()
                                - ((t[i, 2] - out["fav_base"][i]) ** 2).mean()), days)}


# ---------- 命令 ----------

def cmd_dry(_args) -> None:
    fd, _ = load()
    train = [r for r in fd if season(r) in TRAIN_SEASONS[:-1]]
    fake = [r for r in fd if season(r) == TRAIN_SEASONS[-1]]
    model = fit_base(train)
    print(f"自检：训练 {len(train)} 场（到 2023/24），假留出段 2024/25 {len(fake)} 场；"
          f"特征 {model['base'].matrix(fake[:2]).shape[1]} 列")
    show("训练段内（样本内，只看有没有算错）", read_block(train[:8000], score(model, train[:8000])))
    show("假留出段 2024/25（仍属训练段，不是读数）", read_block(fake, score(model, fake)))


def cmd_read(_args) -> None:
    fd, own = load()
    train = [r for r in fd if season(r) in TRAIN_SEASONS]
    hold = [r for r in fd if season(r) in HOLD_SEASONS]
    model = fit_base(train)
    report = {"train_n": len(train), "pass_lines": PASS,
              "hold": read_block(hold, score(model, hold)),
              "own_transfer": read_block(own, score(model, own)),
              "own_facts": r5(own, model)}
    show("外部留出段 2025/26 + 2026/27（主读数 R1–R3、R6）", report["hold"])
    show("R4 底座搬到深研场", report["own_transfer"])
    f = lambda v, k=3: f"{v[0]:+.{k}f} [{v[1]:+.{k}f}, {v[2]:+.{k}f}]"  # noqa: E731
    o = report["own_facts"]
    print(f"\n[R5 深研场折外，n={o['n']}]")
    print(f"  大位移 AUC：只有底座 {f(o['auc_big_base'])}｜底座 + 深研事实 {f(o['auc_big_full'])}")
    print(f"  差（正＝深研事实加分） {f(o['R5_auc_big_full_minus_base'])}")
    print(f"  热门面位移均方误差差（负＝加分） {f(o['R5_mse_fav_full_minus_base'])}")
    h = report["hold"]
    verdict = {
        "R1": h["R1_auc_big"][0] >= PASS["R1_auc"] and h["R1_auc_big"][1] > PASS["R1_low"],
        "R2": h["R2_auc_dir"][1] > PASS["R2_low"],
        "R3": h["R3_outcome_gain"][2] < 0 and h["R3_outcome_gain"][0] <= PASS["R3_max"],
        "R5": o["R5_auc_big_full_minus_base"][1] > 0,
        "R6": (h["R6_recall_top30"][0] >= PASS["R6_recall"]
               and h["R6_recall_top30"][1] > PASS["R6_low"]),
    }
    report["verdict"] = verdict
    print("\n过线：" + "｜".join(f"{k} {'过' if v else '不过'}" for k, v in verdict.items()))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"报告 → {OUT / 'report.json'}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("dry").set_defaults(fn=cmd_dry)
    sub.add_parser("read").set_defaults(fn=cmd_read)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
