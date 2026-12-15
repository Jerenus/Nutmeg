# ruff: noqa: E501
"""进球彩专题（2026-12-15）· 模型层：市场价 → 每场「主队格 × 客队格」4×4 联合概率。

只做算术，不做判断；不接生产流程。三步：
1. 解 λ：市场三路（胜平负，或体彩让球三路）去水 + 一条进球总量约束（体彩总进球八档去水，或
   国际大小球 2.5 去水）→ 在 λ 网格上解独立泊松 (λ主, λ客)。做法与
   `experiments/prescreen/2026-11-20-goals-jqc-pool.py` 的 `solve` 相同（那份是归档脚本，这里抄一份）。
2. 联合 4×4：独立泊松的 0/1/2/3+ 格相乘（M0）；或 Dixon-Coles 低分格校正（M1，ρ 固定 −0.06，
   同 `nutmeg/decision/dcfit.py` 的缺省）；或 M0 × 经验校正表 C（M2：训练段「实际 ÷ M0 预测」的
   4×4 比值，逐场乘上后再归一）。哪一个用于选格，由 `analyze.py` 的样本外对数损失决定。
3. 一期 4 场 → 65,536 个组合的概率＝4 张 16 格表的外积（场与场之间独立）。

去水一律走项目唯一实现 `nutmeg.data.prices.devig`（按比例）。
"""
from __future__ import annotations

import csv
import math
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np

GRID = np.round(np.arange(0.10, 4.51, 0.02), 2)
KMAX = 12
CELLS = ("0", "1", "2", "3+")
FD_DIV = {"英超": "E0", "英冠": "E1", "英甲": "E2", "英乙": "E3", "德甲": "D1", "德乙": "D2",
          "意甲": "I1", "意乙": "I2", "西甲": "SP1", "西乙": "SP2", "法甲": "F1", "法乙": "F2",
          "荷甲": "N1", "葡超": "P1", "比甲": "B1", "苏超": "SC0", "土超": "T1", "希腊超": "G1"}


def num(raw):
    if raw in (None, "", {}):
        return None
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return None


def fair_list(odds):
    if any(o is None or o <= 1 for o in odds):
        return None
    from nutmeg.data.prices import devig

    fair = devig(dict(enumerate(odds)))
    return [fair[i] for i in range(len(odds))]


# ── λ 网格 ────────────────────────────────────────────────────────────────────
def _grid_tables():
    k = np.arange(KMAX + 1)
    fact = np.array([math.factorial(int(i)) for i in k], dtype=float)
    pm = np.exp(-GRID[:, None]) * GRID[:, None] ** k[None, :] / fact[None, :]
    pm = pm / pm.sum(1, keepdims=True)
    lh, la = np.meshgrid(np.arange(len(GRID)), np.arange(len(GRID)), indexing="ij")
    lh, la = lh.ravel(), la.ravel()
    joint = pm[lh][:, :, None] * pm[la][:, None, :]
    diff = k[:, None] - k[None, :]
    tot = k[:, None] + k[None, :]
    margin = {d: joint[:, diff == d].sum(1) for d in range(-KMAX, KMAX + 1)}
    totals = np.stack([joint[:, tot == t].sum(1) for t in range(7)]
                      + [joint[:, tot >= 7].sum(1)], axis=1)
    return lh, la, margin, totals


_LH, _LA, _MARGIN, _TOTALS = _grid_tables()
_OVER = _TOTALS[:, 3:].sum(1)
_TW: dict[int, np.ndarray] = {}


def _three_way(line: int) -> np.ndarray:
    if line not in _TW:
        win = sum(v for d, v in _MARGIN.items() if d + line > 0)
        draw = sum(v for d, v in _MARGIN.items() if d + line == 0)
        lose = sum(v for d, v in _MARGIN.items() if d + line < 0)
        _TW[line] = np.stack([win, draw, lose], axis=1)
    return _TW[line]


def solve(three, line: int = 0, *, over25: float | None = None, ttg=None) -> tuple[float, float]:
    loss = ((_three_way(line) - np.asarray(three)[None, :]) ** 2).sum(1)
    if ttg is not None:
        loss = loss + ((_TOTALS - np.asarray(ttg)[None, :]) ** 2).sum(1)
    if over25 is not None:
        loss = loss + 2 * (_OVER - over25) ** 2
    g = int(loss.argmin())
    return float(GRID[_LH[g]]), float(GRID[_LA[g]])


def solve_many(threes: np.ndarray, overs: np.ndarray, chunk: int = 150) -> np.ndarray:
    """批量（三路 + 大小球 2.5，让球线 0）→ [N, 2] λ。"""
    tw = _three_way(0)
    out = np.empty((len(threes), 2))
    for s in range(0, len(threes), chunk):
        t, o = threes[s:s + chunk], overs[s:s + chunk]
        loss = ((tw[None, :, :] - t[:, None, :]) ** 2).sum(2) + 2 * (_OVER[None, :] - o[:, None]) ** 2
        g = loss.argmin(1)
        out[s:s + chunk, 0] = GRID[_LH[g]]
        out[s:s + chunk, 1] = GRID[_LA[g]]
    return out


# ── 4×4 联合 ──────────────────────────────────────────────────────────────────
def cells1(lam: float) -> np.ndarray:
    p = np.array([math.exp(-lam) * lam ** k / math.factorial(k) for k in range(3)])
    return np.append(p, 1 - p.sum())


def joint_indep(lh: float, la: float) -> np.ndarray:
    return np.outer(cells1(lh), cells1(la))


def joint_dc(lh: float, la: float, rho: float = -0.06) -> np.ndarray:
    from nutmeg.decision.dcfit import goal_cells, matrix

    g = goal_cells(matrix(lh, la, rho))
    return np.array([[g[(i, j)] for j in range(4)] for i in range(4)])


def joint_corrected(lh: float, la: float, C: np.ndarray) -> np.ndarray:
    t = joint_indep(lh, la) * C
    return t / t.sum()


def joint(lh: float, la: float, kind: str, C: np.ndarray | None = None) -> np.ndarray:
    if kind == "M0":
        return joint_indep(lh, la)
    if kind == "M1":
        return joint_dc(lh, la)
    if kind == "M2":
        return joint_corrected(lh, la, C)
    raise ValueError(kind)


def combos(tables: list[np.ndarray]) -> np.ndarray:
    """4 张 4×4 表 → [4]*8 的组合概率（轴顺序＝主1 客1 主2 客2 …）。"""
    out = tables[0]
    for t in tables[1:]:
        out = np.multiply.outer(out, t)
    return out


# ── football-data 外部表 ───────────────────────────────────────────────────────
def fd_date(text: str):
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", (text or "").strip())
    if not m:
        return None
    d, mo, y = int(m[1]), int(m[2]), int(m[3])
    return f"{y + 2000 if y < 100 else y:04d}-{mo:02d}-{d:02d}"


def fd_files(data: Path) -> list[Path]:
    """football-data 全部赛季表；2627 用 12-15 拉新的那份（原 2627 只到 11-16）。"""
    base = data / "external" / "football-data"
    fresh = data / "external" / "football-data-refresh-2026-12-15"
    out = []
    for season in sorted(p for p in base.iterdir() if p.is_dir()):
        src = fresh / season.name if (fresh / season.name).is_dir() else season
        out += sorted(src.glob("*.csv"))
    return out


def first(row: dict, groups):
    for keys in groups:
        vals = [num(row.get(k)) for k in keys]
        if all(v and v > 1 for v in vals):
            return vals
    return None


PRE = ((("AvgH", "AvgD", "AvgA"), ("B365H", "B365D", "B365A")),
       (("Avg>2.5", "Avg<2.5"), ("B365>2.5", "B365<2.5")))
CLOSE = ((("AvgCH", "AvgCD", "AvgCA"), ("B365CH", "B365CD", "B365CA")),
         (("AvgC>2.5", "AvgC<2.5"), ("B365C>2.5", "B365C<2.5")))


def load_fd_rows(data: Path) -> list[dict]:
    rows = []
    for path in fd_files(data):
        with open(path, encoding="latin-1", newline="") as fh:
            for row in csv.DictReader(fh):
                row = {(k or "").lstrip("﻿"): v for k, v in row.items()}
                day = fd_date(row.get("Date") or "")
                hg, ag = (row.get("FTHG") or "").strip(), (row.get("FTAG") or "").strip()
                if not day or not hg.isdigit() or not ag.isdigit():
                    continue
                rec = {"div": path.stem, "season": path.parent.name, "date": day,
                       "time": row.get("Time") or "", "home": row.get("HomeTeam") or "",
                       "away": row.get("AwayTeam") or "", "hg": int(hg), "ag": int(ag)}
                for tag, (g3, gou) in (("pre", PRE), ("close", CLOSE)):
                    three, ou = first(row, g3), first(row, gou)
                    rec[f"three_{tag}"] = fair_list(three) if three else None
                    rec[f"over_{tag}"] = fair_list(ou)[0] if ou else None
                rows.append(rec)
    return rows


def fd_index(rows: list[dict]) -> dict:
    idx = defaultdict(list)
    for r in rows:
        idx[(r["div"], r["date"])].append(r)
    return idx


def _norm(name: str) -> set[str]:
    return {w for w in re.sub(r"[^a-z ]", " ", name.lower()).split() if len(w) > 2
            and w not in {"club", "calcio", "real", "sporting", "athletic", "city", "united"}}


def fd_find(m: dict, idx: dict, aliases: dict, learned: dict | None = None):
    """官方场 → football-data 行：联赛 + 北京日或前一日 + 全场比分；同分多场用别名表 / 学到的队名表认。
    （抄自 11-20 预筛；比分只用于认场，不进概率。）"""
    div = FD_DIV.get(m["league"])
    if not div:
        return None, "league_not_in_fd"
    sc = re.fullmatch(r"(\d+):(\d+)", m.get("score") or "")
    try:
        d0 = date.fromisoformat(m.get("start") or "")
    except ValueError:
        return None, "no_date"
    if not sc:
        return None, "no_score"
    cands = [r for off in (0, -1) for r in idx.get((div, (d0 + timedelta(days=off)).isoformat()), [])
             if r["hg"] == int(sc[1]) and r["ag"] == int(sc[2])]
    if not cands:
        return None, "no_row_same_score"
    if len(cands) == 1:
        return cands[0], "unique_score"
    for name in (m.get("home"), m.get("home_short")):
        eng = aliases.get(name or "")
        if eng:
            toks = _norm(eng)
            hits = [r for r in cands if toks & _norm(r["home"])]
            if len(hits) == 1:
                return hits[0], "alias"
    if learned:
        home, away = learned.get((div, m["home"])), learned.get((div, m["away"]))
        hits = [r for r in cands if (home and r["home"] == home) or (away and r["away"] == away)]
        if len(hits) == 1 and not (home and away and (hits[0]["home"] != home or hits[0]["away"] != away)):
            return hits[0], "learned"
    return None, "ambiguous"


# ── 体彩板面快照 ───────────────────────────────────────────────────────────────
def load_boards(data: Path) -> dict[str, dict]:
    """matchId → {raw, day}；同一场取最后一天的快照（同 11-20 预筛）。"""
    import json

    out = {}
    for path in sorted((data / "jczq" / "daily").glob("*/sporttery_markets.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        stack = [doc]
        while stack:
            o = stack.pop()
            if isinstance(o, dict):
                if "matchId" in o and "ttg" in o:
                    out[str(o["matchId"])] = {"raw": o, "day": path.parent.name}
                else:
                    stack.extend(o.values())
            elif isinstance(o, list):
                stack.extend(o)
    return out


def board_lambda(entry: dict):
    raw = entry["raw"]
    ttg = raw.get("ttg") if isinstance(raw.get("ttg"), dict) else {}
    tt = fair_list([num(ttg.get(f"s{i}")) for i in range(8)])
    if tt is None:
        return None
    had = raw.get("had") if isinstance(raw.get("had"), dict) else {}
    three = fair_list([num(had.get(k)) for k in ("h", "d", "a")])
    line, how = 0, "had+ttg"
    if three is None:
        hh = raw.get("hhad") if isinstance(raw.get("hhad"), dict) else {}
        three = fair_list([num(hh.get(k)) for k in ("h", "d", "a")])
        gl = num(hh.get("goalLine"))
        if three is None or gl is None:
            return None
        line, how = int(gl), "hhad+ttg"
    lh, la = solve(tuple(three), line, ttg=tt)
    return lh, la, how


def cell_of(goals: int) -> int:
    return min(int(goals), 3)
