"""系统一校准器·外部场版（影子；2026-12-03 Jun「可以，同意，干」）。

现役的 situ-v1 只吃深研场（千场量级），首拟合只学到一个常数。这里把**价格层与赛程层**的局面
改用外部联赛数据拟合（约 5.5 万场）：标签只有赛果与收盘价，没有任何研究判断；机制原样复用
`s1_calib.fit_arrays`（岭回归、按比赛日分折选强度、一倍标准误选 λ、照市场端点与同一道启用门
`GATE`）。研究事实层这一版不接——等结构字段重写后用规则算出的版本再接。

外部场的损耗只从联赛赛程算（外部数据没有杯赛与欧战），「短休」「少休」对有杯赛、欧战的球队会
算宽；深研场的损耗来自全赛事的台账。两边口径不同，搬过来的赛程系数要单独看读数。

只出影子读数：不进 belief、不改档位、许可与默认动作，也不进分析包。
离线对照 `experiments/s1_calib_external.py`。
"""
from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path

from nutmeg.data.prices import devig
from nutmeg.decision import s1_calib as sc
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.files import write_text_atomic
from nutmeg.decision.s1_situations import MatchView, corrected, situations
from nutmeg.decision.team_load import LoadIndex

EXT_VERSION = "situ-ext-v1"
EXT_PREFIX = "s1-ext-"
FD_SUBDIR = Path("external") / "football-data"
"""外部联赛表在数据根下的位置：`<赛季>/<联赛>.csv`（football-data 的格式）。"""
_FACE = {"home": "3", "draw": "1", "away": "0"}
EXT_FEATURES = ("band_A", "band_B", "band_b", "band_C", "fav_away", "close_match",
                "fav_short_rest", "fav_less_rest", "fav_next_soon", "long_break")
"""价格层六个、赛程层四个。杯赛 / 洲际 / 国家队三个外部数据里没有，研究事实层的十一个等字段重写。"""
FACES = ("3", "1", "0")
_SIDE = {"3": ("home", "away"), "0": ("away", "home")}


def _clv(face_of):
    """收盘 − 截点（同为比例去水）。外部场的截点是赛前均价，不看 `price_src`。"""
    def y(v: MatchView):
        if v.closing is None:
            return None
        f = face_of(v)
        return v.closing[f] - v.fair[f]
    return y


EXT_TARGETS: dict[str, sc.Target] = {
    **{t.id: t for t in sc.TARGETS if t.kind == "prob"},
    "clv_fav": sc.Target("clv_fav", "盘口走向·热门", "pp", lambda v: 0.0, _clv(lambda v: v.fav)),
    "clv_draw": sc.Target("clv_draw", "盘口走向·平局", "pp", lambda v: 0.0, _clv(lambda v: "1")),
}


def external_views(rows: list[dict]) -> list[MatchView]:
    """外部联赛表的行 → 视图。每行要有 id / day / home / away / fair（3/1/0）/ ft；
    closing、ht、league 可缺。损耗按同一批行里各队的出场日期算（联赛口径）。"""
    index = LoadIndex(lambda name: None)
    for row in rows:
        day = date.fromisoformat(row["day"])
        index.add(row["home"], day)
        index.add(row["away"], day)
    views = []
    for row in rows:
        fair = {f: float(row["fair"][f]) for f in FACES}
        day = date.fromisoformat(row["day"])
        fav = max(FACES, key=lambda f: fair[f])
        fav_side, dog_side = _SIDE.get(fav, (None, None))
        load = {"home": index.features(row["home"], day), "away": index.features(row["away"], day)}
        ft, ht = row.get("ft"), row.get("ht")
        face = "3" if ft[0] > ft[1] else ("1" if ft[0] == ft[1] else "0")
        closing = row.get("closing")
        views.append(MatchView(
            key=row["id"], day=row["day"], kickoff=None, fair=fair, fair_c=corrected(fair),
            price_src="pre_match_avg", competition=None,
            load_fav=load[fav_side] if fav_side else None,
            load_dog=load[dog_side] if dog_side else None,
            research=None, face=face, ft=(int(ft[0]), int(ft[1])),
            ht=(int(ht[0]), int(ht[1])) if ht else None,
            closing={f: float(closing[f]) for f in FACES} if closing else None))
    return views


def fit_external(views: list[MatchView], *, cutoff: str, boot: int = sc.BOOT,
                 only: tuple[str, ...] | None = None) -> dict:
    """截止日之前开球的外部场 → 模型（结构同 `s1_calib.fit`，特征只有 `EXT_FEATURES`）。"""
    model = {"version": EXT_VERSION, "cutoff": cutoff, "features": list(EXT_FEATURES),
             "targets": {}}
    n_train = 0
    for tid, t in EXT_TARGETS.items():
        if only is not None and tid not in only:
            continue
        rows = []
        for v in views:
            if not v.day or not v.day < cutoff:
                continue
            y, base = t.y(v), t.base(v)
            if y is not None and base is not None:
                rows.append((v, y - base))
        if len(rows) < sc.MIN_ROWS:
            model["targets"][tid] = {"name": t.name, "kind": t.kind, "skipped": f"n={len(rows)}"}
            continue
        x = sc.design([v for v, _ in rows], EXT_FEATURES)
        res = sc.fit_arrays(x, [r for _, r in rows], [v.day for v, _ in rows], EXT_FEATURES,
                            boot=boot)
        model["targets"][tid] = {"name": t.name, "kind": t.kind, **res}
        n_train = max(n_train, len(rows))
    model["n_train"] = n_train
    return model


def predict_ext(target_model: dict, v: MatchView) -> float:
    """一个目标对一场的修正量（常数 + 触发的局面系数）；照市场端点下是 0。"""
    s = situations(v)
    return float(target_model["b0"]
                 + sum(target_model["beta"][f] for f in EXT_FEATURES if s.get(f)))


def predict(model: dict, v: MatchView) -> dict:
    """与 `s1_calib.predict` 同形的逐目标读数，供局面卡并排放一栏。"""
    s = situations(v)
    on = [f for f in model["features"] if s.get(f)]
    out = {}
    for tid, t in EXT_TARGETS.items():
        m = sc.regate(model["targets"].get(tid) or {})
        base = t.base(v)
        if "beta" not in m or base is None:
            continue
        adj = m["b0"] + sum(m["beta"][f] for f in on)
        fit_adj = m["b0_fit"] + sum(m["beta_fit"][f] for f in on)
        item = {"mode": m["mode"], "gate": sc.GATE, "base": round(base, 4), "adj": round(adj, 4),
                "contrib": {f: round(m["beta"][f], 4) for f in on if abs(m["beta"][f]) >= 1e-4},
                "fit_adj": round(fit_adj, 4)}
        if "mode_fit" in m:
            item["mode_fit"] = m["mode_fit"]
        if t.kind == "prob":
            item["p"] = round(min(0.99, max(0.01, base + adj)), 4)
        out[tid] = item
    return out


# ---------------- 取数、落盘（月初定时作业的 `s1-fit` 顺带跑）----------------

def _day(text: str | None) -> str | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(str(text or "").strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _fair(row: dict, cols: tuple[str, str, str]) -> dict | None:
    try:
        odds = {name: float(row[col]) for name, col in zip(_FACE, cols, strict=True)}
    except (KeyError, TypeError, ValueError):
        return None
    if min(odds.values()) <= 1.0:
        return None
    return {_FACE[name]: p for name, p in devig(odds).items()}


def _score(row: dict, home: str, away: str) -> tuple[int, int] | None:
    try:
        return int(float(row[home])), int(float(row[away]))
    except (KeyError, TypeError, ValueError):
        return None


def external_rows(root: Path) -> list[dict]:
    """外部联赛表 → 行。要有日期、赛前均价与全场比分；收盘均价、半场比分缺就留空。"""
    rows = []
    for path in sorted(Path(root).glob("*/*.csv")):
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
            for i, raw in enumerate(csv.DictReader(handle)):
                day = _day(raw.get("Date"))
                fair = _fair(raw, ("AvgH", "AvgD", "AvgA"))
                ft = _score(raw, "FTHG", "FTAG")
                if not (day and fair and ft and raw.get("HomeTeam") and raw.get("AwayTeam")):
                    continue
                rows.append({"id": f"fd|{path.parent.name}|{path.stem}|{i}", "day": day,
                             "home": raw["HomeTeam"], "away": raw["AwayTeam"],
                             "league": path.stem, "fair": fair,
                             "closing": _fair(raw, ("AvgCH", "AvgCD", "AvgCA")),
                             "ft": ft, "ht": _score(raw, "HTHG", "HTAG")})
    return rows


def model_dir_for(data_dir: Path, cutoff: str) -> Path:
    return Path(data_dir) / "models" / f"{EXT_PREFIX}{cutoff}"


def latest_model(data_dir: Path, day: str) -> Path | None:
    """截止日 ≤ day 的最新外部场版模型目录。"""
    base = Path(data_dir) / "models"
    got = sorted(p for p in base.glob(f"{EXT_PREFIX}*")
                 if (p / "model.json").exists() and p.name[len(EXT_PREFIX):] <= day)
    return got[-1] if got else None


def fit_and_save(data_dir: Path, *, cutoff: str, boot: int = sc.BOOT) -> Path:
    """截止日之前的外部场拟合，写 `models/s1-ext-<cutoff>/model.json`；目录已存在就拒绝。
    外部联赛表不在或一行都读不出 → ValueError（调用方决定跳过还是报错）。"""
    out = model_dir_for(data_dir, cutoff)
    if out.exists():
        raise FileExistsError(f"{out} 已存在（模型目录只新增不改）")
    root = Path(data_dir) / FD_SUBDIR
    rows = external_rows(root)
    if not rows:
        raise ValueError(f"外部联赛表 {root} 里没有可用的行")
    model = fit_external(external_views(rows), cutoff=cutoff, boot=boot)
    model["built_at"] = datetime.now(BJ).isoformat(timespec="seconds")
    model["source"] = str(FD_SUBDIR)
    model["rows"] = {"n": len(rows), "first": min(r["day"] for r in rows),
                     "last": max(r["day"] for r in rows)}
    out.mkdir(parents=True)
    write_text_atomic(out / "model.json", json.dumps(model, ensure_ascii=False, indent=1))
    return out
