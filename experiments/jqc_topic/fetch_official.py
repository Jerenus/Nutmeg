# ruff: noqa: E501
"""进球彩专题（2026-12-15）· 取数：官方开奖历史原始页 → 本地缓存 → 结构化表。

只读公开接口 webapi.sporttery.cn getHistoryPageListV1（与 `nutmeg/decision/zucai_official.py`
同一个接口）：gameNo=94＝4 场进球彩，gameNo=90＝胜负彩 14 场 + 任九。
礼貌频率：每页间隔 2 秒，失败退避 5/10/15 秒，已缓存的页不重抓。

    uv run python experiments/jqc_topic/fetch_official.py --data <.nutmeg-data> [--fetch] [--refresh-first N]

产物（不在仓库里，在数据目录下）：
  external/sporttery-history/g94/page-XXXX.json、g90/page-XXXX.json   原始响应
  analytics/jqc-topic-2026-12-15/jqc_issues.jsonl                     进球彩逐期
  analytics/jqc-topic-2026-12-15/sfc_issues.jsonl                     14 场 / 任九逐期
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

URL = ("https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry"
       "?gameNo={g}&provinceId=0&pageSize=100&isVerify=1&pageNo={n}")


def fetch(cache: Path, game: int, refresh_first: int = 0) -> None:
    from nutmeg.data.http import SPORTTERY_REFERER, get_json

    cache.mkdir(parents=True, exist_ok=True)
    pages, n = None, 1
    while pages is None or n <= pages:
        target = cache / f"page-{n:04d}.json"
        if n <= refresh_first and target.exists():
            target.unlink()
        if not target.exists():
            for attempt in range(3):
                try:
                    doc = get_json(URL.format(g=game, n=n), referer=SPORTTERY_REFERER, timeout=25)
                    if not (doc.get("value") or {}).get("list"):
                        raise ValueError("空列表")
                    target.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
                    break
                except Exception as exc:  # noqa: BLE001
                    print(f"g{game} page {n} attempt {attempt}: {exc!r}"[:200], file=sys.stderr)
                    time.sleep(5 * (attempt + 1))
            time.sleep(2.0)
        if pages is None:
            if not target.exists():
                raise SystemExit(f"g{game} 第一页就抓不到")
            pages = int(json.loads(target.read_text(encoding="utf-8"))["value"]["pages"])
            print(f"g{game}: {pages} 页", file=sys.stderr)
        n += 1


def num(raw):
    if raw in (None, "", {}):
        return None
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return None


def cell(tok: str):
    tok = tok.strip().replace("＋", "+")
    if tok in ("*", ""):
        return None
    return 3 if tok.startswith("3") else int(tok)


def raw_items(cache: Path) -> list[dict]:
    rows, seen = [], set()
    for page in sorted(cache.glob("page-*.json")):
        for r in json.loads(page.read_text(encoding="utf-8"))["value"]["list"]:
            key = str(r.get("lotteryDrawNum"))
            if key in seen:
                continue
            seen.add(key)
            rows.append(r)
    return rows


def levels(r: dict, key: str) -> list[dict]:
    return [{"level": p.get("prizeLevel"), "count": num(p.get("stakeCount")),
             "amount": num(p.get("stakeAmount")), "total": num(p.get("totalPrizeamount"))}
            for p in r.get(key) or []]


def structure_jqc(r: dict) -> dict:
    toks = str(r.get("lotteryDrawResult") or "").split()
    matches = []
    for m in r.get("matchList") or []:
        matches.append({"no": m.get("matchNum"), "league": (m.get("matchName") or "").strip(),
                        "home": (m.get("masterTeamAllName") or m.get("masterTeamName") or "").replace(" ", ""),
                        "away": (m.get("guestTeamAllName") or m.get("guestTeamName") or "").replace(" ", ""),
                        "home_short": (m.get("masterTeamName") or "").replace(" ", ""),
                        "away_short": (m.get("guestTeamName") or "").replace(" ", ""),
                        "score": m.get("czScore") or None, "half": m.get("czHalfScore") or None,
                        "infohub_id": m.get("infohubMatchId") or None, "start": m.get("startTime") or None})
    return {"issue": str(r["lotteryDrawNum"]), "draw_date": r.get("lotteryDrawTime"),
            "sale_begin": r.get("lotterySaleBeginTime"), "sale_end": r.get("lotterySaleEndtime"),
            "cells": [cell(t) for t in toks] if len(toks) == 8 else None, "draw_raw": r.get("lotteryDrawResult"),
            "sales": num(r.get("totalSaleAmount")), "levels": levels(r, "prizeLevelList"),
            "pool_after": num(r.get("poolBalanceAfterdraw")), "flow_fund": num(r.get("drawFlowFund")),
            "promotion_flag": r.get("lotteryPromotionFlag"), "matches": matches}


def structure_sfc(r: dict) -> dict:
    toks = str(r.get("lotteryDrawResult") or "").split()
    return {"issue": str(r["lotteryDrawNum"]), "draw_date": r.get("lotteryDrawTime"),
            "sale_end": r.get("lotterySaleEndtime"), "results": toks if len(toks) == 14 else None,
            "sales_sfc": num(r.get("totalSaleAmount")), "sales_rj": num(r.get("totalSaleAmountRj")),
            "sfc_levels": levels(r, "prizeLevelList"), "rj_levels": levels(r, "prizeLevelListRj"),
            "pool_after": num(r.get("poolBalanceAfterdraw")),
            "pool_after_rj": num(r.get("poolBalanceAfterdrawRj"))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--refresh-first", type=int, default=0, help="重抓前 N 页（新开奖的期在第 1 页）")
    a = ap.parse_args()
    raw = a.data / "external" / "sporttery-history"
    out = a.data / "analytics" / "jqc-topic-2026-12-15"
    out.mkdir(parents=True, exist_ok=True)
    for game, fn, name in ((94, structure_jqc, "jqc_issues.jsonl"), (90, structure_sfc, "sfc_issues.jsonl")):
        if a.fetch:
            fetch(raw / f"g{game}", game, a.refresh_first)
        items = raw_items(raw / f"g{game}")
        rows = sorted((fn(r) for r in items), key=lambda x: (x["draw_date"] or "", x["issue"]))
        with (out / name).open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"g{game}: {len(rows)} 期 → {out / name}", file=sys.stderr)


if __name__ == "__main__":
    main()
