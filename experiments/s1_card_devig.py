#!/usr/bin/env python
"""类型卡的去水修正：只读回测（2026-12-21，Jun 12-21「试这个」；证据 §25，读法在 §25.1 事前写死）。

现役类型卡拿比例去水价反推比分矩阵（`match_types.implied`）。主候选只换矩阵的输入：
`prices.devig_power` 的 M2（平局保留比例值），β＝11-16 外部开发段的拟合值 1.0937，原样套。
热门是谁、在哪一档仍按比例价定（热门线不动），所以类型的定义与赛后标签两边相同。
副候选（参照）：逐类 logistic 再校准，系数在外部开发段上拟合，套到外部留出段与深研场。

只读：不改生产代码、类型表、门槛、类型卡。
用法：nice -n 10 uv run python experiments/s1_card_devig.py --samples <samples-2026-12-01.jsonl> \\
        --fd-root .nutmeg-data/external/football-data --out <输出目录>
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from nutmeg.data.prices import devig_power
from nutmeg.decision import dcfit
from nutmeg.decision import match_types as mt

_R1 = importlib.util.spec_from_file_location("s1_round1", Path(__file__).with_name("s1_round1.py"))
r1 = importlib.util.module_from_spec(_R1)
_R1.loader.exec_module(r1)

BETA = 1.0937
"""11-16 外部开发段 M2 的拟合值
（`prescreen/2026-11-16-devig-exponent.json` 的 betas_applied.M2）。"""
CUTOFF = "2026-11-30"
INDUCTION = "2026-10-31"
DEV = ("1920", "2021", "2122", "2223")
HOLD = ("2324", "2425", "2526", "2627")
STAR = ("upset", "stalemate", "cagey", "shootout", "rout")
MARKET_TYPES = tuple(t for t in mt.TYPES if mt.implied({"3": 0.5, "1": 0.3, "0": 0.2},
                                                         types=(t,))[t.id] is not None)
"""有市场隐含概率的类（要半场比分的规则在比分矩阵上是 None：半场→全场一轴与两个半场标记）。"""
FACES = ("3", "1", "0")


def corrected(fair: dict) -> dict:
    out = devig_power({f: 1.0 / fair[f] for f in FACES}, BETA, fixed=("1",))
    return {f: out[f] for f in FACES}


def implied_split(matrix_fair: dict, rule_fair: dict) -> dict:
    """照 `match_types.implied`：矩阵用 `matrix_fair` 拟合，
    规则（热门是谁、档位）用 `rule_fair` 判。"""
    target = {"ph": matrix_fair["3"], "pd": matrix_fair["1"], "pa": matrix_fair["0"], "ttg": None}
    params, _ = dcfit.fit(target, fix_rho=-0.06)
    cells = dcfit.matrix(*params)
    out = {}
    for t in MARKET_TYPES:
        total = 0.0
        for score, p in cells.items():
            hit = t.rule(mt.Obs(ht=None, ft=score, fair=rule_fair))
            if hit is None:
                total = None
                break
            if hit:
                total += p
        out[t.id] = None if total is None else round(total, 4)
    return out


def _both(fair: dict) -> tuple[dict, dict]:
    return implied_split(fair, fair), implied_split(corrected(fair), fair)


# ---------- 样本 ----------

def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x > 1.0 else None


def _day(s: str) -> str | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def load_fd(root: Path) -> list[dict]:
    """外部联赛表：市场均价收盘列 AvgC*（比例去水）、全场比分；开球晚于 11-30 的行不读。"""
    rows = []
    for path in sorted(root.glob("*/*.csv")):
        season = path.parent.name
        if season not in DEV + HOLD:
            continue
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
            for r in csv.DictReader(fh):
                day = _day(r.get("Date") or "")
                odds = [_f(r.get(c)) for c in ("AvgCH", "AvgCD", "AvgCA")]
                ft = (_int(r.get("FTHG")), _int(r.get("FTAG")))
                if not day or day > CUTOFF or None in odds or None in ft:
                    continue
                inv = [1 / o for o in odds]
                fair = {f: v / sum(inv) for f, v in zip(FACES, inv, strict=True)}
                ht = (_int(r.get("HTHG")), _int(r.get("HTAG")))
                rows.append({"id": f"{season}|{path.stem}|{day}|{r.get('HomeTeam')}",
                             "split": "dev" if season in DEV else "hold", "day": day,
                             "fair": fair,
                             "labels": mt.label_post(None if None in ht else ht, ft, fair)})
    return rows


def load_own(samples: Path) -> list[dict]:
    rows = []
    with open(samples, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["source"] != "own" or r["split"] != "train":
                continue
            if r["day"] > CUTOFF:
                raise SystemExit(f"深研场 {r['id']} 晚于 {CUTOFF}，拒绝")
            rows.append({"id": r["id"], "split": "own", "day": r["day"],
                         "fair": {f: float(r["input"]["market"]["fair"][f]) for f in FACES},
                         "labels": r["post"]["labels"]})
    return rows


def attach(rows: list[dict], cache: Path, procs: int) -> None:
    done = json.loads(cache.read_text()) if cache.exists() else {}
    todo = [r for r in rows if r["id"] not in done]
    if todo:
        with Pool(procs) as pool:
            got = pool.map(_both, [r["fair"] for r in todo], chunksize=200)
        for r, (cur, new) in zip(todo, got, strict=True):
            done[r["id"]] = {"cur": cur, "new": new}
        cache.write_text(json.dumps(done))
    for r in rows:
        r["cur"], r["new"] = done[r["id"]]["cur"], done[r["id"]]["new"]


# ---------- 读数 ----------

def is_hot(r: dict) -> bool:
    return max(r["fair"].values()) >= mt.HOT


def points(rows: list[dict], t: str):
    keep = [r for r in rows if r["labels"].get(t) is not None and (t != "upset" or is_hot(r))]
    y = np.array([float(r["labels"][t]) for r in keep])
    return keep, y


def _lg(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def recal_coefs(dev: list[dict]) -> dict:
    out = {}
    for t in (x.id for x in MARKET_TYPES):
        keep, y = points(dev, t)
        if len(keep) < 100 or y.sum() < 10:
            continue
        beta = r1.fit_logistic(_lg([r["cur"][t] for r in keep])[:, None], y, np.ones(len(y)),
                               l2=0.0)
        out[t] = [float(beta[0]), float(beta[1])]
    return out


def read(rows: list[dict], coefs: dict) -> dict:
    out, pooled = {}, {"new": ([], []), "recal": ([], [])}
    for t in (x.id for x in MARKET_TYPES):
        keep, y = points(rows, t)
        if len(keep) < 30 or y.sum() < 5:
            continue
        days = [r["day"] for r in keep]
        cur = np.array([r["cur"][t] for r in keep])
        new = np.array([r["new"][t] for r in keep])
        l_cur, l_new = r1._row_loss(cur, y), r1._row_loss(new, y)
        item = {"n": len(keep), "rate": float(y.mean()), "cur_mean": float(cur.mean()),
                "new_mean": float(new.mean()), "loss_cur": float(l_cur.mean()),
                "new_vs_cur": r1.cluster_ci(l_new - l_cur, days)}
        if t in coefs:
            a, b = coefs[t]
            rec = r1.predict(np.array([a, b]), _lg(cur)[:, None])
            l_rec = r1._row_loss(rec, y)
            item["recal_mean"] = float(rec.mean())
            item["recal_vs_cur"] = r1.cluster_ci(l_rec - l_cur, days)
        out[t] = item
        if t in STAR:
            pooled["new"][0].extend((l_new - l_cur).tolist())
            pooled["new"][1].extend(days)
            if t in coefs:
                pooled["recal"][0].extend((l_rec - l_cur).tolist())
                pooled["recal"][1].extend(days)
    out["_star"] = {k: {"n_rows": len(d), "ci": r1.cluster_ci(np.array(d), days)}
                    for k, (d, days) in pooled.items() if d}
    return out


def flags(own: list[dict]) -> dict:
    """现役门槛下新旧两套「点到」；新口径门槛照 t0 定义（归纳段截点前深研场的 90% 分位）重算。"""
    at = {t.id: t.flag_at for t in mt.TYPES if t.flag_at is not None}
    ind = [r for r in own if r["day"] <= INDUCTION]
    out = {}
    for t, thr in at.items():
        cur = {r["id"] for r in own if r["cur"][t] >= thr}
        new = {r["id"] for r in own if r["new"][t] >= thr}
        q_cur = float(np.quantile([r["cur"][t] for r in ind], 0.9))
        q_new = float(np.quantile([r["new"][t] for r in ind], 0.9))
        new_q = {r["id"] for r in own if r["new"][t] >= round(q_new, 2)}
        out[t] = {"threshold": thr, "n_cur": len(cur), "n_new": len(new),
                  "overlap": len(cur & new), "induction_n": len(ind),
                  "q90_cur": q_cur, "q90_new": q_new,
                  "n_new_at_q90": len(new_q), "overlap_cur_vs_new_q90": len(cur & new_q)}
    return out


def _ci(v) -> str:
    return f"{v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--fd-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--procs", type=int, default=6)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    fd, own = load_fd(args.fd_root), load_own(args.samples)
    attach(fd, args.out / "implied-fd.json", args.procs)
    attach(own, args.out / "implied-own.json", args.procs)
    dev = [r for r in fd if r["split"] == "dev"]
    hold = [r for r in fd if r["split"] == "hold"]
    coefs = recal_coefs(dev)
    report = {"beta": BETA, "model": "M2", "n": {"dev": len(dev), "hold": len(hold),
                                                "own": len(own)},
              "recal_coefs": coefs, "hold": read(hold, coefs), "own": read(own, coefs),
              "flags": flags(own)}
    report["verdict"] = {
        "hold_upper_lt_0": report["hold"]["_star"]["new"]["ci"][2] < 0,
        "own_point_le_0": report["own"]["_star"]["new"]["ci"][0] <= 0}
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    names = {t.id: t.name for t in mt.TYPES}
    print(f"外部开发 {len(dev)}、留出 {len(hold)}、深研 {len(own)}；β={BETA}（M2）")
    for part in ("hold", "own"):
        r = report[part]
        print(f"\n【{part}】五类合并 修正 − 现役 = {_ci(r['_star']['new']['ci'])}"
              f"（{r['_star']['new']['n_rows']} 行）；再校准 − 现役 = "
              f"{_ci(r['_star']['recal']['ci']) if 'recal' in r['_star'] else '—'}")
        print("类型 | n | 实际 | 现役 | 修正 | 再校准 | 修正 − 现役 | 再校准 − 现役")
        for t in (x.id for x in MARKET_TYPES):
            if t not in r:
                continue
            i = r[t]
            star = " ★" if t in STAR else ""
            print(f"{names[t]}{star} | {i['n']} | {i['rate']:.1%} | {i['cur_mean']:.1%} | "
                  f"{i['new_mean']:.1%} | {i.get('recal_mean', float('nan')):.1%} | "
                  f"{_ci(i['new_vs_cur'])} | "
                  f"{_ci(i['recal_vs_cur']) if 'recal_vs_cur' in i else '—'}")
    print("\n点到（深研场）：", json.dumps(report["flags"], ensure_ascii=False))
    print("判法：", report["verdict"])


if __name__ == "__main__":
    main()
