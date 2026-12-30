# ruff: noqa: E501  （冻结口径一行一句，不折行）
"""6 场半全场的冻结大众模型与纸面票（前瞻实验 BQ1；Jun 2026-12-30「60 个有效读数」）。

- 一场九格（半场 × 全场），概率＝体彩半全场九格价倒数归一（`prices.devig`）；场与场独立相乘。
- 大众占比 share ∝ P^b · exp(θ半场平 · 半场平 + θ翻盘 · 半场领先而全场没赢)，一场内归一，六场相乘。
- 参数由 `experiments/bqc_paper_clue.py` 在 122 期上拟合（停售 2026-05-20 至 2026-12-10，样本内），
  2026-12-30 冻结；与 `experiments/registry/BQ1.json` 的 `falsifier.model` 逐字一致（测试守卫）。改了＝换口径，另登记。

只做算术，不读写文件。
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from itertools import combinations, product

import numpy as np

from nutmeg.data.prices import devig

CELLS = ("hh", "hd", "ha", "dh", "dd", "da", "ah", "ad", "aa")
"""体彩九格的键：前一个字母半场、后一个全场（h 主胜 / d 平 / a 主负）。"""
FACE = {"h": "3", "d": "1", "a": "0"}
CELL_FACES = tuple(FACE[c[0]] + FACE[c[1]] for c in CELLS)
HALF_DRAW = np.array([c[0] == "d" for c in CELLS], float)
TURN = np.array([c[0] != "d" and c[0] != c[1] for c in CELLS], float)
MATCHES = 6

CROWD = (1.3515625, 0.421875, 0.8984375)
"""冻结参数：b、θ半场平、θ翻盘。"""
NOTES = 192
POOL = 8 * NOTES
"""单式票先取概率前 1,536 注，再按概率 ÷ 预测占比取前 192 注。"""


def frozen_model() -> dict:
    return {"crowd_b": CROWD[0], "theta_half_draw": CROWD[1], "theta_turn": CROWD[2],
            "cells": list(CELLS), "notes": NOTES, "pool": POOL}


def model_hash(model: dict | None = None) -> str:
    raw = json.dumps(model or frozen_model(), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def fair_cells(hafu: dict) -> list[float] | None:
    """体彩一场的 `hafu` → 九格去水概率（`CELLS` 次序）；缺任一格 → None，不补。"""
    fair = devig({c: (hafu or {}).get(c) for c in CELLS})
    return [fair[c] for c in CELLS] if len(fair) == len(CELLS) else None


def crowd_shares(fair, crowd: Sequence[float] = CROWD) -> np.ndarray:
    """n×9 的去水概率 → 同形状的大众占比（每场归一）。"""
    s = np.asarray(fair, float) ** crowd[0] * np.exp(crowd[1] * HALF_DRAW + crowd[2] * TURN)
    return s / s.sum(axis=1, keepdims=True)


def cell_index(draw: Sequence[str]) -> list[int]:
    """12 格开奖（每场先半场后全场，3/1/0）→ 六场各开出九格里的哪一格。"""
    return [CELL_FACES.index(draw[2 * k] + draw[2 * k + 1]) for k in range(MATCHES)]


def log_of(table, idx: Sequence[int]) -> float:
    """六场各一格的概率（或占比）相乘后的自然对数。"""
    return float(np.log(np.asarray(table, float)[range(MATCHES), list(idx)]).sum())


_SUBSETS = [s for n in (1, 2, 3) for s in combinations("hda", n)]
_BOXES = [(h, f, [i for i, c in enumerate(CELLS) if c[0] in h and c[1] in f])
          for h, f in product(_SUBSETS, _SUBSETS)]


def best_rectangle(fair, cap: int = NOTES) -> tuple[float, int, list[str]]:
    """≤cap 注的单张复式里全中概率最高的：(概率, 注数, 12 格各选的面)。同概率取注数少的。"""
    states: dict[int, tuple[float, tuple]] = {1: (1.0, ())}
    for p in np.asarray(fair, float):
        options: dict[int, tuple[float, tuple]] = {}
        for half, full, cells in _BOXES:
            n, mass = len(half) * len(full), float(p[cells].sum())
            if n not in options or mass > options[n][0]:
                options[n] = (mass, (half, full))
        step: dict[int, tuple[float, tuple]] = {}
        for used, (q, picked) in states.items():
            for n, (mass, box) in options.items():
                if used * n <= cap and (used * n not in step or q * mass > step[used * n][0]):
                    step[used * n] = (q * mass, picked + box)
        states = step
    notes = max(states, key=lambda n: (states[n][0], -n))
    mass, picked = states[notes]
    return mass, notes, ["".join(FACE[c] for c in face) for face in picked]


def build_tickets(fair) -> dict:
    """两张纸面票：`rect` 命中率最高的单张复式；`value` 概率前 1,536 注里概率 ÷ 预测占比最高的 192 注单式。"""
    p_hit, notes, faces = best_rectangle(fair)
    log_p, log_s = np.zeros(1), np.zeros(1)
    for p, s in zip(np.asarray(fair, float), crowd_shares(fair), strict=True):
        log_p = (log_p[:, None] + np.log(p)).ravel()
        log_s = (log_s[:, None] + np.log(s)).ravel()
    pool = np.argsort(-log_p, kind="stable")[:POOL]
    pick = pool[np.argsort(-(log_p[pool] - log_s[pool]), kind="stable")[:NOTES]]
    pick = pick[np.argsort(-log_p[pick], kind="stable")]
    combos = np.stack(np.unravel_index(pick, (len(CELLS),) * MATCHES), axis=1)
    return {"rect": {"faces": faces, "notes": notes, "p_hit": p_hit},
            "value": {"combos": [[int(i) for i in c] for c in combos], "notes": len(pick),
                      "p_hit": float(np.exp(log_p[pick]).sum())}}


def ticket_hits(ticket: dict, draw: Sequence[str]) -> tuple[int, bool]:
    """(对了几格, 是否全中)。单式取与开奖同格最多的那一注。"""
    if "faces" in ticket:
        right = sum(d in f for d, f in zip(draw, ticket["faces"], strict=True))
    else:
        right = max(sum(a == b for a, b in zip("".join(CELL_FACES[i] for i in c), draw, strict=True))
                    for c in ticket["combos"])
    return right, right == 2 * MATCHES
