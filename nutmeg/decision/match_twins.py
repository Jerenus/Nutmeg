"""同一场比赛在足彩、竞彩两边各有一个 match_id：把两边对成一个（2026-12-30）。

只读三处现成的对号，按顺序用，任一处连上就算：
1. 正式对号表（`zucai_identity.load_channel_map`，人工表优先）；
2. 样本表（`decision_samples_build` 已把两边并成一行的场：`src` 同时有 jczq 与 zucai）；
3. 前两处都没连上的：开球相差不到 24 小时，主队、客队都对得上（实体别名表两边都认得就以它为准，
   否则用备料对齐同一个 `zucai_prep._same_team`）。

对号表会漏：2026-11-02 至 12-20 漏 55 场（样本表都连上了），26175 场 3 国安两处都没连上。
"""
from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Sequence
from datetime import timedelta
from pathlib import Path

from nutmeg.decision.bj_time import BJ, parse_bj

NEAR = timedelta(hours=24)
"""期次文件有时只写日期（开球 00:00），所以不要求同一时刻；同一对球队 24 小时内不会踢两场。"""


def team_matcher() -> Callable[[str | None, str | None], bool]:
    """两个队名写法是不是同一队。"""
    from nutmeg.decision.entities import load_team_alias_table, resolve_team
    from nutmeg.decision.zucai_prep import _same_team, alias_resolver

    table, resolve = load_team_alias_table(), alias_resolver()

    def same(a: str | None, b: str | None) -> bool:
        if not a or not b:
            return False
        ia, ib = resolve_team(a, table), resolve_team(b, table)
        return ia == ib if ia and ib else _same_team(a, b, resolve)
    return same


def same_fixture(a: dict, b: dict, same: Callable[[str | None, str | None], bool]) -> bool:
    """两条记录（home / away / kickoff）是不是同一场。开球不明不猜。"""
    ka, kb = parse_bj(a.get("kickoff")), parse_bj(b.get("kickoff"))
    if ka is None or kb is None or abs(ka - kb) >= NEAR:
        return False
    return same(a.get("home"), b.get("home")) and same(a.get("away"), b.get("away"))


def sample_links(samples: Path) -> dict[tuple[str, int], str]:
    """样本表已并成一行的场：{(期号, 场号): 竞彩侧 match_id}。文件不在 → {}。"""
    out: dict[tuple[str, int], str] = {}
    try:
        with open(samples, encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line) if line.strip() else {}
                z = row.get("zucai") or {}
                both = {"jczq", "zucai"} <= set(row.get("src") or [])
                if row.get("match_id") and z.get("issue") and both:
                    out[(str(z["issue"]), int(z["no"]))] = row["match_id"]
    except FileNotFoundError:
        return {}
    return out


def channel_links(data_dir: Path, issues: Iterable[str]) -> dict[tuple[str, int], str]:
    """正式对号表：{(期号, 场号): 竞彩侧 match_id}。"""
    from nutmeg.decision.zucai_identity import load_channel_map

    return {(issue, no): mid for issue in set(issues)
            for mid, no in load_channel_map(Path(data_dir) / "zucai", issue).items()}


def unify(zucai: Sequence[dict], jczq: Sequence[dict], *, data_dir: Path,
          samples: Path) -> dict[str, str]:
    """{足彩侧 match_id: 竞彩侧 match_id}；没有对上的不在里面。

    `zucai` 每条要有 issue / no / match_id / home / away / kickoff；`jczq` 不用 issue / no，
    只给第 3 步用。第 3 步对上两场以上竞彩的不猜，留着不并。"""
    links = {**sample_links(samples),
             **channel_links(data_dir, (z["issue"] for z in zucai))}
    same = team_matcher()
    out: dict[str, str] = {}
    for z in zucai:
        mid = links.get((z["issue"], z["no"]))
        if mid is None:
            hits = {j["match_id"] for j in jczq if same_fixture(z, j, same)}
            mid = next(iter(hits)) if len(hits) == 1 else None
        if mid and mid != z["match_id"]:
            out[z["match_id"]] = mid
    return out


def zucai_rows(rows: Sequence[dict], *, data_dir: Path) -> set[str]:
    """样本表这些行里，哪些是足彩同场（返回行的 `key`）。

    对号表、样本表（已并成一行的，或足彩那行用 `same_match_as` 指着的）、队名核对，任一条中就算。
    给「足彩之外的竞彩场」用（F35）。期次文件一份都没有 → 报错：剔不了就不数，不当作没有同场。"""
    zdir = Path(data_dir) / "zucai"
    issues = sorted(zdir.glob("*-issue.json"))
    if not issues:
        raise ValueError("足彩期次文件读不到，剔不了足彩同场")
    mapped = set(channel_links(data_dir, (p.name.split("-")[0] for p in issues)).values())
    out = {r["key"] for r in rows if r.get("zucai") or "zucai" in (r.get("src") or [])
           or r.get("match_id") in mapped}
    out |= {r["same_match_as"] for r in rows if r.get("same_match_as")}
    rest = [(r, parse_bj(r.get("kickoff"))) for r in rows if r["key"] not in out]
    rest = [(r, k) for r, k in rest if k is not None]
    if not rest:
        return out
    first, last = min(k for _, k in rest) - NEAR, max(k for _, k in rest) + NEAR
    same = team_matcher()
    by_day: dict[str, list[dict]] = {}
    for path in issues:
        for m in json.loads(path.read_text(encoding="utf-8")).get("matches") or []:
            at = parse_bj(m.get("kickoff_bj") or m.get("match_date"))
            if at is not None and first <= at <= last:
                by_day.setdefault(at.astimezone(BJ).date().isoformat(), []).append(
                    {"home": m.get("home_team"), "away": m.get("away_team"),
                     "kickoff": at.isoformat()})
    for r, k in rest:
        near = {(k + d).astimezone(BJ).date().isoformat() for d in (-NEAR, timedelta(0), NEAR)}
        if any(same_fixture(m, r, same) for day in near for m in by_day.get(day, [])):
            out.add(r["key"])
    return out
