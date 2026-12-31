# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""相似案例卡的赛后过程（Jun 2026-12-31「补材料后再试」）：只在翻结果那一步给，挑案例那一步看不到。

只读两份现成缓存，不联网、不花模型钱：
- `external/espn-match/events/`：进球时刻与写明的方式、红牌时刻、射门；
- `external/football-data-live/<季>/`：xG、射门、红牌张数、半场。两边都有时统计以它为准（同赛后记录）。

认场照赛后记录的老办法（两队编号、开球时刻、90 分钟比分都对才用）。北京时间 `cutoff` 起开球的场，在原文里认出日期
就跳过，整场不解析。缺哪样写在 `missing` 里，不补数。没有伤退、战术这类叙述材料：两份缓存都没有。
"""
from __future__ import annotations

import csv
import io
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from nutmeg.data.espn_match import CACHE
from nutmeg.decision import postmatch as pm
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.entities import load_team_alias_table, resolve_team
from nutmeg.decision.match_results import outcome_90

ZH = {"home": "主队", "away": "客队"}
GOALS, XG, SHOTS, REDS, SCORE = "进球过程", "xG", "射门", "红牌", "比分"
_KICK = re.compile(r'"kickoff": ?"([^"]+)"')
_FD_DAY = re.compile(r"^[^,]*,(\d\d)/(\d\d)/(\d{4}),(\d\d:\d\d)?")


def _events(root: Path, cutoff: str) -> dict[str, tuple[date, dict]]:
    out = {}
    for path in sorted(root.glob("*.json")):
        text = path.read_text(encoding="utf-8")
        m = _KICK.search(text)
        if not m:
            continue
        day = datetime.fromisoformat(m[1]).astimezone(BJ).date()
        if day.isoformat() < cutoff:
            doc = json.loads(text)["data"]
            out[doc["event_id"]] = (day, doc)
    return out


def _fd_rows(root: Path, cutoff: str, table: dict) -> list[pm.FdRow]:
    """当季表：文件里是英国时间，冬令时北京早 8 小时，截止前一天 16:00 起就是北京的截止日；时刻空的按当天最晚算。"""
    last = (date.fromisoformat(cutoff) - timedelta(days=1)).isoformat()
    out = []
    for path in sorted(root.glob("*/*.csv")):
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        keep = lines[:1] + [x for x in lines[1:] if (m := _FD_DAY.match(x)) and (f"{m[3]}-{m[2]}-{m[1]}", m[4] or "23:59") < (last, "16:00")]
        for raw in csv.DictReader(io.StringIO("\n".join(keep))):
            out.append(pm.FdRow(path.stem, pm._fd_day(raw["Date"]), pm._fd_team(raw["HomeTeam"], table),
                                pm._fd_team(raw["AwayTeam"], table), raw, f"{path.parent.name}/{path.name}"))
    return out


class _Board:
    """把事件缓存摆成 `postmatch.espn_match` 认得的取数口：只读、不联网。"""

    def __init__(self, events: dict[str, tuple[date, dict]]):
        self._docs, self._days = {i: d for i, (_, d) in events.items()}, defaultdict(list)
        for i, (day, d) in events.items():
            self._days[day].append({"event_id": i, "kickoff": d["kickoff"], "completed": d["completed"], **{s: d["names"][s] for s in ZH}})

    def board(self, day: date) -> list[dict]:
        return self._days.get(day, [])

    def summary(self, event_id: str) -> dict:
        return self._docs[event_id]


def _timeline(goals: list[dict]) -> list[str]:
    score, out = {"home": 0, "away": 0}, []
    for g in goals:
        score[g["side"]] += 1
        out.append(f"{g['minute']} {ZH[g['side']]}进球（{g['kind'] or '方式没写'}），{score['home']}-{score['away']}")
    return out


class Processes:
    def __init__(self, data_dir: Path, cutoff: str):
        self.cutoff, self.table = cutoff, load_team_alias_table()
        self.espn = _Board(_events(Path(data_dir) / CACHE / "events", cutoff))
        self.fd = _fd_rows(Path(data_dir) / pm.FD_LIVE, cutoff, self.table)
        self.english = pm._english_names()

    def _fd(self, fx: pm.Fixture) -> dict | None:
        got = pm.find_fd_row(self.fd, fx.day, fx.home_id, fx.away_id)
        if got is None:
            return None
        score = pm._num(got.row, "FTHG"), pm._num(got.row, "FTAG")
        if pm.UNKNOWN in score:
            return None
        if fx.score:
            return got.row if score == fx.score else None
        both = fx.home_id and fx.away_id and (got.home_id, got.away_id) == (fx.home_id, fx.away_id)
        return got.row if both and outcome_90(*score) == fx.outcome else None

    def of(self, row: dict) -> dict:
        """样本行 → {score, half, goals, reds, xg, shots, sot, missing, src}；比分等一律主队在前。"""
        if row["kickoff"][:10] >= self.cutoff:
            raise ValueError("不碰段的场不给赛后过程")
        res = row.get("result") or {}
        home, away, ft = row["home"], row["away"], res.get("ft")
        fx = pm.Fixture("", "", date.fromisoformat(row["kickoff"][:10]), row.get("competition") or "", home, away,
                        resolve_team(home, self.table), resolve_team(away, self.table), res.get("face"),
                        tuple(ft) if ft else None, kickoff=row["kickoff"])
        doc, _ = pm.espn_match(fx, self.espn, self.table, self.english) if fx.outcome else (None, "")
        fd = self._fd(fx) if fx.outcome else None

        def pair(col: str, espn_key: str | None = None) -> str | None:
            got = [pm._num(fd, f"{s}{col}") for s in "HA"]
            if pm.UNKNOWN in got and doc and espn_key:
                got = [doc["stats"][s][espn_key] for s in ZH]
            return None if pm.UNKNOWN in got or None in got else f"{got[0]}-{got[1]}"

        dash = lambda x: "-".join(map(str, x)) if x else None  # noqa: E731
        reds: list[str] | str | None = pair("R", "red")
        if doc and doc["cards"] is not None:
            reds = [f"{c['minute']} {ZH[c['side']]}" for c in doc["cards"] if c["card"] == "red" and c["period"] in (1, 2)]
        elif reds:
            reds = [] if reds == "0-0" else [f"主客张数 {reds}，时刻缺"]
        out = {"score": dash(ft) or (dash(doc["score_90"]) if doc else None) or (f"{pm._num(fd, 'FTHG')}-{pm._num(fd, 'FTAG')}" if fd else None),
               "half": dash(res.get("ht")) or (dash(doc["half"]) if doc else None) or (f"{pm._num(fd, 'HTHG')}-{pm._num(fd, 'HTAG')}" if fd and pm.UNKNOWN not in (pm._num(fd, "HTHG"), pm._num(fd, "HTAG")) else None),
               "goals": _timeline(doc["goals"]) if doc and doc["goals"] is not None else [] if ft == [0, 0] else None,
               "reds": reds, "xg": pair("xG"), "shots": pair("S", "shots"), "sot": pair("ST", "sot")}
        gaps = {SCORE: out["score"], GOALS: out["goals"], REDS: reds, XG: out["xg"], SHOTS: out["shots"]}
        return out | {"missing": [k for k, v in gaps.items() if v is None], "src": [n for n, x in (("ESPN", doc), ("football-data", fd)) if x]}


def level(process: dict) -> str:
    """覆盖分三档：有进球过程 / 只有 xG、射门、红牌这类统计 / 都没有。0-0 没有别的材料时不算有过程。"""
    if process["goals"] or process["goals"] == [] and process["src"]:
        return "进球过程"
    return "只有统计" if any(process[k] is not None for k in ("xg", "shots", "reds")) else "都没有"
