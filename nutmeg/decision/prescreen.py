"""标准化预筛跑器（2026-11-16，Jun：RSI 要延续、因子晋级要更快）。

此前每个预筛是一份手写脚本（`experiments/prescreen/` 23 份），取价链、切分、对照、区间各写各的，
也不进任何试验账。这里把它们收成一条命令：

- **固定样本表**：`fd`＝football-data 主表 22 个联赛的市场均价收盘（`AvgC*`，2019/20 起才有；
  不用 Pinnacle 列——站方声明 2025-07-23 起失真）；`jc`＝上赛季起的竞彩终盘
  （`jc-history` × titan007 sharp）。
- **冻结切分**：fd 开发 1920–2223、留出 2324–2627；jc 以 2026-02-01 为界。
  改切分＝改本文件，要过代码审查。
- **同概率档对照**：效应＝选中格的「命中−价格」减去同一切分、同一面、同一 5pp 价格档的平均残差。
  比例去水把热门低估 2–4pp（证据 evidence/2026-11-16-frontier-retrofit.md 一），不对照的话
  任何「挑热门」的因子都会把这个形状重新发现一遍。生残差照样报出来。
- **开发段过了才揭留出段**：开发段按声明方向 z≥2 才算留出段；否则留出段不看、不进族。
  开发段随便挖，留出段每揭一次都记账——这是让探索变快而不把留出段用脏的办法。
- **试验账与族级校正**：每跑一次追加 `experiments/prescreen/trials.jsonl`；揭过留出段的试验
  （同一因子取最近一次）做 Benjamini–Hochberg（q=0.10）。
- **产出直接喂登记**：揭了留出段就给出 `external_prescreen` 块，原样贴进登记原件
  （`rsi_prereg.require_external_first` 要的字段）。

规则语言与人群层同一套（`crowd_trigger.validate/evaluate`），只是字段集不同（`FIELDS`）。
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from nutmeg.data.prices import devig
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.crowd_source import NATIONAL, TOP5
from nutmeg.decision.crowd_trigger import evaluate, validate

FIELDS = frozenset({"face", "p_face", "p_home", "p_draw", "p_away", "fav_face", "is_fav",
                    "league", "league_group", "move_pp", "overround",
                    # 2026-11-16 补：赛程（本面那队距上一场的天数、与对手之差；平局面为空）、
                    # 大小球（收盘 2.5 球大的去水概率 %，只 fd）、
                    # 价差（本面最高价与均价的隐含概率差 pp，只 fd）
                    "rest_days", "rest_diff", "p_over25", "spread_pp",
                    # 2026-11-23 补（只 fd；平局面为空）：近期状态＝本面那队在同一张联赛表里
                    # 前 5 场的积分、与对手之差；强度＝表内滚动 Elo 给本面那队的期望得分减市场
                    # 期望得分（胜 + 平/2），单位 pp
                    "form_pts", "form_diff", "elo_edge_pp"})
REST_MAX_DAYS = 60     # 隔了两个月以上＝跨赛季或表里缺场，不当休息天数
FORM_GAMES = 5
ELO_START, ELO_K, ELO_HOME = 1500.0, 20.0, 65.0
ELO_MIN_GAMES = 15     # 两队在表内都打满这么多场才给强度差：升班马与表头几轮的评分还没收敛
CODE = {"home": "3", "draw": "1", "away": "0"}
FD_DEV = frozenset({"1920", "2021", "2122", "2223"})
FD_HOLDOUT = frozenset({"2324", "2425", "2526", "2627"})
FD_DIVS = ("E0", "E1", "E2", "E3", "EC", "SC0", "SC1", "SC2", "SC3", "D1", "D2", "I1", "I2",
           "SP1", "SP2", "F1", "F2", "N1", "B1", "P1", "T1", "G1")
FD_TOP5 = frozenset({"E0", "D1", "I1", "SP1", "F1"})
FD_SECOND = frozenset({"E1", "D2", "I2", "SP2", "F2"})
FD_URL = "https://football-data.co.uk/mmz4281/{season}/{div}.csv"
JC_HOLDOUT_FROM = "2026-02-01"
DEV_GATE_Z = 2.0
BIN = 0.05
BOOTS = 2000
Q = 0.10
LEDGER = Path("experiments/prescreen/trials.jsonl")
_JC_FACE = {"胜": "home", "平": "draw", "负": "away"}
_HOLDOUT_LABEL = {"fd": "2324–2627 赛季", "jc": f"{JC_HOLDOUT_FROM} 起"}


@dataclass(frozen=True)
class Cell:
    """一个 (场, 面)：簇（fd＝联赛|赛季，jc＝比赛日）、切分、面、去水价格、开没开、可触发事实。"""
    cluster: str
    split: str
    face: str
    p: float
    hit: bool
    facts: dict


def _odds(row: dict, keys: tuple[str, str, str]) -> dict[str, float] | None:
    out = {}
    for face, key in zip(("home", "draw", "away"), keys, strict=True):
        try:
            value = float(row.get(key) or "")
        except ValueError:
            return None
        if value <= 1.0:
            return None
        out[face] = value
    return out


def _cells(cluster: str, split: str, league: str | None, group: str | None, close: dict,
           opening: dict | None, result: str, *, rest: tuple = (None, None),
           over_under: dict | None = None, best: dict | None = None,
           form: tuple = (None, None), elo_home: float | None = None) -> list[Cell]:
    fair = devig(close)
    if len(fair) != 3:
        return []
    before = devig(opening) if opening else {}
    fav = max(fair, key=fair.get)
    overround = round((sum(1 / v for v in close.values()) - 1) * 100, 2)
    ou = devig(over_under) if over_under else {}
    shared = {"p_home": round(100 * fair["home"], 2), "p_draw": round(100 * fair["draw"], 2),
              "p_away": round(100 * fair["away"], 2), "fav_face": CODE[fav], "league": league,
              "league_group": group, "overround": overround,
              "p_over25": round(100 * ou["over"], 2) if len(ou) == 2 else None}
    days = {"home": rest[0], "away": rest[1], "draw": None}
    other = {"home": rest[1], "away": rest[0], "draw": None}
    pts = {"home": form[0], "away": form[1], "draw": None}
    rival = {"home": form[1], "away": form[0], "draw": None}
    market = {"home": fair["home"] + fair["draw"] / 2, "away": fair["away"] + fair["draw"] / 2}
    rated = {"home": elo_home, "away": None if elo_home is None else 1 - elo_home}
    return [Cell(cluster, split, CODE[face], fair[face], result == face,
                 {**shared, "face": CODE[face], "p_face": round(100 * fair[face], 2),
                  "is_fav": face == fav,
                  "move_pp": (round(100 * (fair[face] - before[face]), 2)
                              if len(before) == 3 else None),
                  "rest_days": days[face],
                  "rest_diff": (days[face] - other[face]
                                if days[face] is not None and other[face] is not None else None),
                  "spread_pp": (round(100 * (1 / close[face] - 1 / best[face]), 2)
                                if best else None),
                  "form_pts": pts[face],
                  "form_diff": (pts[face] - rival[face]
                                if pts[face] is not None and rival[face] is not None else None),
                  "elo_edge_pp": (round(100 * (rated[face] - market[face]), 2)
                                  if rated.get(face) is not None else None)})
            for face in ("home", "draw", "away")]


def _rest(day: str, team: str, last: dict[str, str]) -> int | None:
    """距这队在同一张表里上一场的天数；没有上一场或隔了两个月以上 → None。"""
    from datetime import date

    prev = last.get(team)
    last[team] = day
    if prev is None:
        return None
    gap = (date.fromisoformat(day) - date.fromisoformat(prev)).days
    return gap if 0 < gap <= REST_MAX_DAYS else None


class _Strength:
    """同一张联赛表里的滚动近期积分与 Elo：先读赛前值，再用赛果更新（赛果永远不进当场的字段）。"""

    def __init__(self) -> None:
        self.recent: dict[str, list[int]] = defaultdict(list)
        self.rating: dict[str, float] = defaultdict(lambda: ELO_START)
        self.played: dict[str, int] = defaultdict(int)

    def form(self, team: str) -> int | None:
        last = self.recent[team][-FORM_GAMES:]
        return sum(last) if len(last) == FORM_GAMES else None

    def expected_home(self, home: str, away: str) -> float:
        return 1 / (1 + 10 ** (-(self.rating[home] + ELO_HOME - self.rating[away]) / 400))

    def elo_home(self, home: str, away: str) -> float | None:
        if min(self.played[home], self.played[away]) < ELO_MIN_GAMES:
            return None
        return self.expected_home(home, away)

    def update(self, home: str, away: str, result: str) -> None:
        score = {"home": 1.0, "draw": 0.5, "away": 0.0}[result]
        shift = ELO_K * (score - self.expected_home(home, away))
        self.rating[home] += shift
        self.rating[away] -= shift
        for team, pts in ((home, {1.0: 3, 0.5: 1, 0.0: 0}[score]),
                          (away, {1.0: 0, 0.5: 1, 0.0: 3}[score])):
            self.recent[team].append(pts)
            self.played[team] += 1


def _fd_date(text: str) -> str | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def fd_group(div: str) -> str:
    return "top5" if div in FD_TOP5 else "second" if div in FD_SECOND else "other"


def fd_cells(root: Path) -> list[Cell]:
    """football-data 主表 → 格。只收冻结切分里的赛季、三面收盘均价齐全、赛果 H/D/A 的场。
    休息天数只看同一张联赛表（杯赛、欧战不在表里），所以偏长——是下界不准、方向可用。"""
    rows: list[tuple[str, str, str, dict]] = []
    for path in sorted(Path(root).glob("*/*.csv")):
        season, div = path.parent.name, path.stem
        if season not in FD_DEV and season not in FD_HOLDOUT:
            continue
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
            for row in csv.DictReader(handle):
                rows.append((div, season, _fd_date(row.get("Date") or "") or "", row))
    out: list[Cell] = []
    last: dict[str, str] = {}
    strength = _Strength()
    for div, season, day, row in sorted(rows, key=lambda r: (r[0], r[2])):
        result = {"H": "home", "D": "draw", "A": "away"}.get((row.get("FTR") or "").strip())
        close = _odds(row, ("AvgCH", "AvgCD", "AvgCA"))
        home, away = f"{div}|{row.get('HomeTeam')}", f"{div}|{row.get('AwayTeam')}"
        rest = (_rest(day, home, last), _rest(day, away, last)) if day else (None, None)
        form = (strength.form(home), strength.form(away))
        elo_home = strength.elo_home(home, away)
        if result is not None:
            strength.update(home, away, result)
        if result is None or close is None:
            continue
        ou = {}
        for side, key in (("over", "AvgC>2.5"), ("under", "AvgC<2.5")):
            try:
                ou[side] = float(row.get(key) or "")
            except ValueError:
                ou = {}
                break
        split = "dev" if season in FD_DEV else "holdout"
        out += _cells(f"{div}|{season}", split, div, fd_group(div), close,
                      _odds(row, ("AvgH", "AvgD", "AvgA")), result, rest=rest,
                      over_under=ou or None, best=_odds(row, ("MaxCH", "MaxCD", "MaxCA")),
                      form=form, elo_home=elo_home)
    return out


def jc_group(league: str | None) -> str | None:
    if not league:
        return None
    return "national" if league in NATIONAL else "top5" if league in TOP5 else "other"


def jc_cells(data_dir: Path) -> list[Cell]:
    """竞彩：`jc-history` 赛果 × 当日 titan007 终盘 sharp（收盘与开盘）。上赛季的板面文件不全，
    `league` 多为空——联赛类叶子在空值上一律不触发。"""
    root = Path(data_dir) / "jczq"
    history = json.loads((root / "jc-history.json").read_text(encoding="utf-8"))
    out: list[Cell] = []
    last: dict[str, str] = {}
    for day in sorted(history):
        path = root / "daily" / day / "closing_odds.json"
        rests = {code: (_rest(day, str(m.get("home")), last), _rest(day, str(m.get("away")), last))
                 for code, m in history[day].items() if m.get("home") and m.get("away")}
        if not path.exists():
            continue
        closing = json.loads(path.read_text(encoding="utf-8"))
        split = "holdout" if day >= JC_HOLDOUT_FROM else "dev"
        for code, match in history[day].items():
            result = _JC_FACE.get(((match.get("sp") or {}).get("had") or {}).get("outcome"))
            sharp = (closing.get(code) or {}).get("sharp") or {}
            close = _odds(sharp.get("odds") or {}, ("home", "draw", "away"))
            if result is None or close is None:
                continue
            opening = _odds(sharp.get("opening_odds") or {}, ("home", "draw", "away"))
            league = match.get("league")
            out += _cells(day, split, league, jc_group(league), close, opening, result,
                          rest=rests.get(code, (None, None)))
    return out


def excess(cells: list[Cell]) -> np.ndarray:
    """每格「命中−价格」减去同切分、同面、同 5pp 价格档的平均残差。"""
    resid = np.array([float(c.hit) - c.p for c in cells])
    keys = [(c.split, c.face, int(c.p / BIN)) for c in cells]
    total: dict[tuple, float] = defaultdict(float)
    count: dict[tuple, int] = defaultdict(int)
    for key, r in zip(keys, resid, strict=True):
        total[key] += r
        count[key] += 1
    return resid - np.array([total[k] / count[k] for k in keys])


def _upper_tail(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def _summary(values: np.ndarray, raw: np.ndarray, clusters: list[str], sign: float,
             seed: int) -> dict:
    """按簇整簇自助：均值、95% 区间、z（声明方向）、单侧 p。"""
    if len(values) == 0:
        return {"n": 0, "excess_pp": None, "raw_pp": None, "ci": None, "z": 0.0, "p_one": 1.0}
    groups: dict[str, list[int]] = defaultdict(list)
    for i, cluster in enumerate(clusters):
        groups[cluster].append(i)
    sums = np.array([values[idx].sum() for idx in groups.values()])
    counts = np.array([len(idx) for idx in groups.values()])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(sums), (BOOTS, len(sums)))
    boots = sums[pick].sum(axis=1) / counts[pick].sum(axis=1)
    mean = float(values.mean())
    se = float(boots.std()) or float("inf")
    z = sign * mean / se
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {"n": int(len(values)), "clusters": len(groups), "excess_pp": round(100 * mean, 2),
            "raw_pp": round(100 * float(raw.mean()), 2),
            "ci": [round(100 * float(lo), 2), round(100 * float(hi), 2)],
            "z": round(z, 2), "p_one": round(_upper_tail(z), 5)}


def trial_hash(table: str, factor: dict, direction: str) -> str:
    key = json.dumps({"table": table, "factor": factor, "direction": direction},
                     sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(key.encode()).hexdigest()[:12]


# 冻结切分的版本串：进数据指纹，切分一改指纹就变（2026-11-17 S5 P0）
SPLIT_VERSION = "fd:dev=1920-2223,holdout=2324-2627|jc:holdout>=2026-02-01"


def read_trials(path: Path) -> list[dict]:
    """试验账全部行（缺文件＝空）。"""
    path = Path(path)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()] if path.exists() else []


def bh(p_values: list[float], q: float) -> set[int]:
    """Benjamini–Hochberg：返回过门的下标。注意 BH 对加入的试验不单调（强 p 会抬高排位门槛）。"""
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    cut = 0
    for rank, i in enumerate(order, 1):
        if p_values[i] <= q * rank / len(p_values):
            cut = rank
    return {order[r] for r in range(cut)}


def _measure(chosen: np.ndarray, cells: list[Cell], *, direction: str, table: str,
             trial_id: str, digest: str, factor: dict, seed: int, dev_only: bool) -> dict:
    sign = 1.0 if direction == "pos" else -1.0
    ex = excess(cells)
    raw = np.array([float(c.hit) - c.p for c in cells])

    def part(split: str) -> dict:
        mask = chosen & np.array([c.split == split for c in cells], dtype=bool)
        idx = np.flatnonzero(mask)
        return _summary(ex[idx], raw[idx], [cells[i].cluster for i in idx], sign, seed)

    dev = part("dev")
    revealed = (not dev_only) and dev["z"] >= DEV_GATE_Z
    holdout = part("holdout") if revealed else None
    out = {"id": trial_id, "table": table, "factor": factor, "direction": direction,
           "hash": digest, "dev": dev, "revealed": revealed, "holdout": holdout,
           "pool": {s: sum(1 for c in cells if c.split == s) // 3 for s in ("dev", "holdout")}}
    if dev_only:
        out["dev_only"] = True
        out["dev_gate"] = dev["z"] >= DEV_GATE_Z
    if revealed and holdout["n"]:
        out["external_prescreen"] = {
            "source": f"{table} 留出段（{_HOLDOUT_LABEL[table]}），同概率档对照的超额残差",
            "n": holdout["n"], "effect_pp": holdout["excess_pp"],
            "ci_low_pp": holdout["ci"][0], "ci_high_pp": holdout["ci"][1],
            "script": f"nutmeg rsi prescreen run --table {table} （试验 {digest}）"}
    return out


def run(factor: dict, cells: list[Cell], *, direction: str, table: str, trial_id: str,
        seed: int = 7, dev_only: bool = False) -> dict:
    """跑一个因子。direction＝pos（声明效应为正）/ neg。开发段 z≥2 才揭留出段；
    `dev_only=True` 永不揭（批量提名的 --dry-run 用：开发段随便挖，留出段每揭一次都要记账）。"""
    validate(factor, fields=FIELDS)
    if direction not in ("pos", "neg"):
        raise ValueError("direction 只许 pos / neg")
    chosen = np.array([evaluate(factor, c.facts) for c in cells], dtype=bool)
    return _measure(chosen, cells, direction=direction, table=table, trial_id=trial_id,
                    digest=trial_hash(table, factor, direction), factor=factor, seed=seed,
                    dev_only=dev_only)


def run_mask(mask, cells: list[Cell], *, table: str, trial_id: str, direction: str = "pos",
             seed: int = 7) -> dict:
    """诱饵（零假设对照）：随机掩码当因子，永远只算开发段，不揭留出段、不进任何族。"""
    mask = np.asarray(mask, dtype=bool)
    if len(mask) != len(cells):
        raise ValueError("掩码长度与格数不符")
    digest = hashlib.sha1(f"mask|{table}|{trial_id}".encode()).hexdigest()[:12]
    return _measure(mask, cells, direction=direction, table=table, trial_id=trial_id,
                    digest=digest, factor={"mask": trial_id}, seed=seed, dev_only=True)


def fd_fingerprint(root: Path) -> str:
    """fd 主表的数据指纹（含切分版本）：任何一个文件补下或重下都会变。"""
    h = hashlib.sha256(SPLIT_VERSION.encode())
    for season in sorted(FD_DEV | FD_HOLDOUT):
        for path in sorted((Path(root) / season).glob("*.csv")):
            h.update(f"{season}/{path.name}:".encode())
            h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()[:16]


def append_trial(path: Path, result: dict) -> None:
    row = {"at": datetime.now(BJ).isoformat(timespec="seconds"),
           **{k: result[k] for k in ("id", "table", "factor", "direction", "hash", "dev",
                                     "revealed", "holdout")}}
    if "external_prescreen" in result:
        row["external_prescreen"] = result["external_prescreen"]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def family(path: Path) -> dict:
    """试验账的族：试过几个不同因子、揭过几次留出段；揭过的（同一因子取最近一次）做 BH。"""
    latest: dict[str, dict] = {}
    for row in read_trials(path):
        latest[row["hash"]] = row
    shown = [r for r in latest.values() if r.get("revealed") and r.get("holdout")]
    passed = bh([r["holdout"]["p_one"] for r in shown], Q)
    return {"tries": len(latest), "revealed": len(shown), "q": Q,
            "rows": [{"id": r["id"], "hash": r["hash"], "p_one": r["holdout"]["p_one"],
                      "excess_pp": r["holdout"].get("excess_pp"), "bh_pass": i in passed}
                     for i, r in enumerate(shown)]}


def evidence_from_trial(path: Path, digest: str) -> dict:
    """登记用（`rsi register --from-trial`）：从试验账取这个试验最近一次的 external_prescreen。
    没揭留出段、留出段区间含 0、或族级 BH 不过 → 拒绝（ValueError）。"""
    rows = read_trials(path)
    mine = [r for r in rows if r.get("hash") == digest]
    if not mine:
        raise ValueError(f"试验账里没有 {digest}（先跑 nutmeg rsi prescreen run）")
    row = mine[-1]
    ext = row.get("external_prescreen")
    if not row.get("revealed") or not ext:
        raise ValueError(f"试验 {digest} 没揭留出段（开发段没过 z≥{DEV_GATE_Z}），不能当外部证据")
    if float(ext["ci_low_pp"]) <= 0 <= float(ext["ci_high_pp"]):
        raise ValueError(f"试验 {digest} 留出段区间 [{ext['ci_low_pp']}, {ext['ci_high_pp']}] 含 0")
    fam = family(path)
    if not any(r["hash"] == digest and r["bh_pass"] for r in fam["rows"]):
        raise ValueError(f"试验 {digest} 族级 BH 不过（揭过留出段 {fam['revealed']} 个，q={Q}）")
    return {**ext, "trial": digest}

