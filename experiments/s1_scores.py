#!/usr/bin/env python
"""给只有胜平负、没有比分的深研场补比分（2026-11-24；Jun「那 70 场比分要补，是完整样本的内容」）。

足彩独有的场，样本表里只有官方胜平负。类型表要半场与全场比分才能打标，所以把比分补回来。
**只进标签**——比分是赛后的东西，永远不进样本的输入。

两个来源，官方优先：
  · 体彩官方开奖历史（`zucai_official.fetch_history`）：每场带全场 `czScore` 与半场 `czHalfScore`，
    按「期号 + 场次号」直接对上，不用对队名；只覆盖最近 100 期。
  · 公开赛事接口：官方表里没有的行才用。两队都要经实体别名表对上同一场（对不上就留着，不猜）。
闸：补来的全场比分必须与样本表里的官方胜平负一致，不一致不存；半场比分每一边都不能比全场多，
否则只留全场。公开接口先补过的行，官方到了以后换成官方的，并记两边是否一致。
结果写 `experiments/s1-scores.json`（按样本表的 key），`s1_samples.py` 读它。

用法：uv run python experiments/s1_scores.py [--samples …] [--out experiments/s1-scores.json]
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from nutmeg.decision.bj_time import BJ, aware

SRC = "public-scoreboard"
OFFICIAL = "sporttery-official"
OUT = Path("experiments/s1-scores.json")


def face_of(ft) -> str:
    return "3" if ft[0] > ft[1] else "0" if ft[0] < ft[1] else "1"


def missing(table: Path) -> list[dict]:
    """样本表里有深研、有官方胜平负、但没有全场比分的行。"""
    out = []
    with open(table, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            result = row.get("result") or {}
            researched = (row.get("research") or {}).get("src")
            if researched and result.get("face") and not result.get("ft"):
                out.append(row)
    return out


def _pair(text) -> list[int] | None:
    try:
        home, away = str(text).split(":")
        return [int(home), int(away)]
    except ValueError:
        return None


def _sane_half(ht, ft):
    return ht if ht and ht[0] <= ft[0] and ht[1] <= ft[1] else None


def official_table(payload: dict) -> dict:
    """官方开奖历史的原始响应 → {(期号, 场次号): {ft, ht}}。全场比分读不出的场不收。"""
    out = {}
    for item in (payload.get("value") or {}).get("list") or []:
        for match in item.get("matchList") or []:
            ft = _pair(match.get("czScore"))
            if ft is None:
                continue
            key = (str(item.get("lotteryDrawNum")), int(match.get("matchNum")))
            out[key] = {"ft": ft, "ht": _sane_half(_pair(match.get("czHalfScore")), ft)}
    return out


def backfill_official(rows: list[dict], cache: dict, table: dict, *, now: str) -> dict:
    """按期号 + 场次号从官方表补比分进 `cache`。已是官方来源的跳过；
    公开接口补过的换成官方并对账。"""
    stats: dict[str, int] = {}

    def note(kind: str) -> None:
        stats[kind] = stats.get(kind, 0) + 1

    for row in rows:
        key, where = str(row.get("key")), row.get("zucai") or {}
        old = cache.get(key) or {}
        if old.get("src") == OFFICIAL:
            note("known")
            continue
        try:
            got = table.get((str(where.get("issue")), int(where.get("no"))))
        except (TypeError, ValueError):
            got = None
        if got is None:
            note("not_in_official")
            continue
        if face_of(got["ft"]) != (row.get("result") or {}).get("face"):
            note("face_mismatch")
            continue
        note(("confirmed" if old["ft"] == got["ft"] else "conflict") if old.get("ft") else "filled")
        cache[key] = {"ft": got["ft"], "ht": got["ht"], "src": OFFICIAL,
                      "issue": str(where["issue"]), "no": int(where["no"]), "fetched_at": now}
    return stats


def backfill(rows: list[dict], cache: dict, *, scores: Callable, half: Callable, find: Callable,
             now: str) -> dict:
    """逐行补比分进 `cache`（原地改）；返回各种结局的计数。同一比赛日只取一次板面。"""
    stats: dict[str, int] = {}
    boards: dict = {}

    def note(kind: str) -> None:
        stats[kind] = stats.get(kind, 0) + 1

    for row in rows:
        key = str(row.get("key"))
        if key in cache:
            note("known")
            continue
        try:
            kickoff = aware(row.get("kickoff")).astimezone(BJ)
        except ValueError:
            note("no_kickoff")
            continue
        day = kickoff.date()
        if day not in boards:
            boards[day] = scores(day)
        fid = find(boards[day], row.get("home"), row.get("away"), kickoff,
                   row.get("competition") or "")
        fixture = next((f for f in boards[day] if str(f["fixture_id"]) == str(fid)), None)
        if fixture is None:
            note("not_found")
            continue
        ft = fixture.get("ft")
        if not ft:
            note("not_final")
            continue
        if face_of(ft) != (row.get("result") or {}).get("face"):
            note("face_mismatch")
            continue
        ht = _sane_half(half(fid), ft)
        cache[key] = {"ft": list(ft), "ht": list(ht) if ht else None, "src": SRC,
                      "fixture_id": str(fid), "names": [fixture["home"], fixture["away"]],
                      "fetched_at": now}
        note("filled")
    return stats


def main() -> None:
    from nutmeg.data.lineup_sources import public_half_time, public_scores
    from nutmeg.decision.lineup_watch import _league_resolver, _resolver, find_fixture

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--samples", type=Path, default=Path("experiments/decision-samples-v1.jsonl"))
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--official-file", type=Path, help="已存下的官方开奖历史响应；不给就现取一次")
    ap.add_argument("--no-public", action="store_true", help="只用官方，不去公开赛事接口")
    args = ap.parse_args()
    cache = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else {}
    resolve, resolve_league = _resolver(), _league_resolver()

    def find(fixtures, home, away, kickoff, competition):
        return find_fixture(fixtures, home, away, kickoff, competition, resolve=resolve,
                            resolve_league=resolve_league)

    from nutmeg.decision.zucai_official import fetch_history

    rows = missing(args.samples)
    now = datetime.now(BJ).isoformat(timespec="seconds")
    payload = (json.loads(args.official_file.read_text(encoding="utf-8")) if args.official_file
               else fetch_history(page_size=130))
    official = backfill_official(rows, cache, official_table(payload), now=now)
    print("官方开奖：" + "、".join(f"{k} {v}" for k, v in sorted(official.items())))
    stats = ({} if args.no_public else
             backfill(rows, cache, scores=public_scores, half=public_half_time, find=find, now=now))
    args.out.write_text(json.dumps(dict(sorted(cache.items())), ensure_ascii=False, indent=1)
                        + "\n", encoding="utf-8")
    print(f"公开接口（缺比分的深研行共 {len(rows)}）："
          + "、".join(f"{k} {v}" for k, v in sorted(stats.items())))
    print(f"比分账 {len(cache)} 条 → {args.out}")


if __name__ == "__main__":
    main()
