#!/usr/bin/env python
"""国家队热门被低估吗：外部大样本回测（2026-12-21，只读；口径见
`docs/superpowers/evidence/2026-12-21-natl-fav-external-backtest.md` 第〇节，写于抓数之前）。

四步，原始文件只放 `--raw` 目录（会话 scratchpad），不写 `.nutmeg-data`：

    uv run python scripts/natl_fav_backtest.py days   --raw DIR --from 2016-01-01 --to 2026-12-20
    uv run python scripts/natl_fav_backtest.py leagues --raw DIR          # 赛事名清单（不看赛果）
    uv run python scripts/natl_fav_backtest.py odds   --raw DIR --natl natl.json
    uv run python scripts/natl_fav_backtest.py read   --raw DIR --natl natl.json --out read.json

日页 `JcResult.aspx?d=` 按 `$` 三段：联赛表（`id^色^^简,繁^…`）/ 场次（字段见
`jczq_result_backfill.py`：0 id、1 开球、4 竞彩号、5 联赛 id、8/10 主客、11/12 全场进球）/
SP 段（`id^胜平负结果^SP^…`）。欧赔用 `nutmeg.data.titan007.parse_euro_odds`，共识用生产同一组
sharp 书与同一算法（各家终赔均值 → 比例去水）。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DAY_URL = "http://jc.titan007.com/handle/JcResult.aspx?d={d}"
EURO_URL = "http://1x2d.titan007.com/{mid}.js"
from nutmeg.data.http import BROWSER_UA  # noqa: E402

DAY_HEADERS = {"User-Agent": BROWSER_UA, "Referer": "http://jc.titan007.com/"}
EURO_HEADERS = {"User-Agent": BROWSER_UA, "Referer": "http://odds.titan007.com/"}
Z95 = 1.959964
IN_SAMPLE = ("2026-09-01", "2026-11-30")      # F28 背景读数所在的两个窗口：单列
LAST_DAY = "2026-11-30"                       # 之后的场不在范围内


def _get(client: httpx.Client, url: str, headers: dict) -> str | None:
    for wait in (0, 5, 20):
        if wait:
            time.sleep(wait)
        try:
            r = client.get(url, headers=headers, timeout=30)
        except httpx.HTTPError:
            continue
        if r.status_code == 200:
            return r.content.decode("utf-8", "replace")
        if r.status_code in (403, 404):
            return None
    return None


def cmd_days(a) -> None:
    out = Path(a.raw) / "days"
    out.mkdir(parents=True, exist_ok=True)
    d, end, bad = date.fromisoformat(a.date_from), date.fromisoformat(a.date_to), 0
    with httpx.Client() as client:
        while d <= end:
            p = out / f"{d.isoformat()}.txt"
            if not p.exists():
                text = _get(client, DAY_URL.format(d=d.isoformat()), DAY_HEADERS)
                if text is None or "$" not in text and text.strip():
                    bad += 1
                    print(f"{d} 失败（连续 {bad}）", flush=True)
                    if bad >= 5:
                        sys.exit("连续 5 天失败：停（疑似被拦），不重试")
                else:
                    bad = 0
                    p.write_text(text, encoding="utf-8")
                time.sleep(a.sleep)
            d += timedelta(days=1)
    print("days done", flush=True)


def _kick(raw: str) -> str | None:
    """`2018,5,20,20,00,00`（月份 0 起）→ `2018-06-20T20:00`（北京）。"""
    try:
        y, m, dd, hh, mm = (int(x) for x in raw.split(",")[:5])
    except ValueError:
        return None
    return f"{y:04d}-{m + 1:02d}-{dd:02d}T{hh:02d}:{mm:02d}"


def parse_day(text: str) -> list[dict]:
    parts = text.split("$")
    if len(parts) < 2:
        return []
    leagues = {}
    for chunk in parts[0].split("!"):
        f = chunk.split("^")
        if len(f) >= 4 and f[0].strip():
            leagues[f[0].strip()] = f[3].split(",")[0].strip()
    had = {}
    if len(parts) >= 3:
        for chunk in parts[2].split("!"):
            f = chunk.split("^")
            if len(f) >= 2 and f[0].strip():
                had[f[0].strip()] = f[1].strip()
    out = []
    for chunk in parts[1].split("!"):
        f = chunk.split("^")
        if len(f) < 13 or not f[0].strip():
            continue
        try:
            hg, ag = int(f[11]), int(f[12])
        except ValueError:
            hg = ag = None
        out.append({"id": f[0].strip(), "kickoff": _kick(f[1]), "code": f[4].strip(),
                    "league": leagues.get(f[5].strip(), ""), "home": f[8].split(",")[0],
                    "away": f[10].split(",")[0], "hg": hg, "ag": ag, "had": had.get(f[0].strip())})
    return out


def all_matches(raw: Path) -> list[dict]:
    seen, out = set(), []
    for p in sorted((raw / "days").glob("*.txt")):
        for m in parse_day(p.read_text(encoding="utf-8")):
            if m["id"] in seen or not m["kickoff"]:
                continue
            seen.add(m["id"])
            out.append(m)
    return out


def cmd_leagues(a) -> None:
    from nutmeg.decision.s1_situations import competition_kind

    c = Counter(m["league"] for m in all_matches(Path(a.raw)))
    rows = sorted(({"league": k, "n": v, "kind": competition_kind(k)} for k, v in c.items()),
                  key=lambda x: -x["n"])
    Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} 个赛事名 → {a.out}")


def _natl(path: str) -> dict:
    """附录清单：{赛事名: 组}，组 ∈ main / asian_games（单列）；不在清单里的不要。"""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def quotes(text: str) -> list:
    """生产解析器只认 27 字段行（2026-09 实测）；2016–2019 年前后的场每行 24 字段，前 22 位布局相同
    （0 公司 id、2 英文名、3–5 初赔、10–12 终赔、20 时间）。
    27 字段解不出就按同一组下标读 ≥22 字段的行。"""
    from nutmeg.data.titan007 import (
        _RE_EURO_GAME_ARRAY,
        _RE_EURO_ROW,
        Titan007BookQuote,
        Titan007ParseError,
        _odds_triplet,
        parse_euro_odds,
    )

    try:
        return parse_euro_odds(text)
    except Titan007ParseError:
        pass
    m = _RE_EURO_GAME_ARRAY.search(text or "")
    if m is None:
        raise Titan007ParseError("没有 game=Array")
    out = []
    for raw in _RE_EURO_ROW.findall(m.group(1)):
        f = raw.split("|")
        if len(f) < 22:
            continue
        op, cur = _odds_triplet(f, 3), _odds_triplet(f, 10)
        if op and cur:
            out.append(Titan007BookQuote(company_id=f[0].strip(), company_name=f[2].strip(),
                                         opening=op, current=cur, updated_at=None))
    if len(out) < 5:
        raise Titan007ParseError(f"只解出 {len(out)} 家")
    return out


def cmd_odds(a) -> None:
    from nutmeg.data.titan007 import Titan007Error
    from nutmeg.services.jczq_titan007_odds import _consensus_market, sharp_books

    raw, natl = Path(a.raw), _natl(a.natl)
    out = raw / "odds"
    out.mkdir(parents=True, exist_ok=True)
    todo = [m for m in all_matches(raw) if m["league"] in natl and m["kickoff"][:10] <= LAST_DAY]
    books, bad, done = sharp_books(), 0, 0
    print(f"{len(todo)} 场国家队比赛要取欧赔", flush=True)
    with httpx.Client() as client:
        for m in todo:
            p = out / f"{m['id']}.json"
            if p.exists():
                continue
            text = _get(client, EURO_URL.format(mid=m["id"]), EURO_HEADERS)
            doc: dict = {"id": m["id"], "fetched": date.today().isoformat()}
            if text is None:
                bad += 1
                doc["error"] = "http"
            else:
                try:
                    mk = _consensus_market(quotes(text), books)
                    bad = 0
                    doc.update(none=True) if mk is None else doc.update(
                        odds=mk.odds, fair=mk.fair_probability, books=mk.bookmaker_count,
                        opening=mk.opening_odds)
                except Titan007Error as exc:
                    doc["error"] = str(exc)[:120]
                    bad = 0
            if bad >= 10:
                sys.exit("连续 10 场 http 失败：停（疑似被拦），不重试")
            p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            done += 1
            if done % 100 == 0:
                print(f"{done}/{len(todo)}", flush=True)
            time.sleep(a.sleep)
    print("odds done", flush=True)


# ---------------- 读数 ----------------

FINALS = ("世界杯", "欧洲杯", "美洲杯", "亚洲杯", "非洲杯", "金杯赛", "联合会杯")
FRIENDLY = ("友谊", "国际赛", "Friendl")


def excess(rows: list[dict], key: str = "corr") -> dict:
    n = len(rows)
    if not n:
        return {"n": 0}
    won = sum(r["won"] for r in rows)
    sp = sum(r[key] for r in rows)
    var = sum(r[key] * (1 - r[key]) for r in rows)
    half = Z95 * math.sqrt(var) / n * 100
    pp = (won - sp) / n * 100
    return {"n": n, "won": won, "actual": won / n * 100, "market": sp / n * 100, "pp": pp,
            "lo": pp - half, "hi": pp + half, "half": half}


def build_rows(raw: Path, natl: dict) -> list[dict]:
    from nutmeg.decision import tier_edge

    out = []
    for m in all_matches(raw):
        grp = natl.get(m["league"])
        if grp is None or m["kickoff"][:10] > LAST_DAY:
            continue
        p = raw / "odds" / f"{m['id']}.json"
        if not p.exists():
            continue
        doc = json.loads(p.read_text(encoding="utf-8"))
        fair = doc.get("fair")
        if not fair:
            continue
        fav = max(fair, key=fair.get)
        if fav == "draw" or fair[fav] < 0.45:
            continue
        face = {"胜": "home", "平": "draw", "负": "away"}.get((m["had"] or "")[:1])
        if face is None and m["hg"] is not None:
            face = "home" if m["hg"] > m["ag"] else "away" if m["hg"] < m["ag"] else "draw"
        if face is None:
            continue
        corr = tier_edge.corrected(fair)[fav]
        day = m["kickoff"][:10]
        lg = m["league"]
        out.append({"id": m["id"], "day": day, "league": lg, "group": grp, "fav": fav,
                    "prop": fair[fav], "corr": corr, "won": int(face == fav), "books": doc["books"],
                    "in_sample": IN_SAMPLE[0] <= day <= IN_SAMPLE[1],
                    "friendly": any(w in lg for w in FRIENDLY),
                    "finals": any(w == lg or lg.startswith(w) for w in FINALS) and "预" not in lg})
    return out


def cmd_read(a) -> None:
    raw, natl = Path(a.raw), _natl(a.natl)
    rows = build_rows(raw, natl)
    main = [r for r in rows if r["group"] == "main" and not r["in_sample"]]
    res = {"n_rows": len(rows), "main": excess(main), "main_prop": excess(main, "prop"),
           "in_sample": excess([r for r in rows if r["group"] == "main" and r["in_sample"]]),
           "asian_games": excess([r for r in rows if r["group"] == "asian_games"]),
           "split": {
               "正式比赛": excess([r for r in main if not r["friendly"]]),
               "友谊赛": excess([r for r in main if r["friendly"]]),
               "热门价 45–57%": excess([r for r in main if r["prop"] < 0.57]),
               "热门价 ≥57%": excess([r for r in main if r["prop"] >= 0.57]),
               "热门在主场": excess([r for r in main if r["fav"] == "home" and not r["finals"]]),
               "热门在客场": excess([r for r in main if r["fav"] == "away" and not r["finals"]]),
               "大赛决赛圈（近似中立场）": excess([r for r in main if r["finals"]]),
           },
           "by_year": {}, "by_league": {}}
    by = defaultdict(list)
    for r in main:
        by[r["day"][:4]].append(r)
    res["by_year"] = {y: excess(v) for y, v in sorted(by.items())}
    lg = defaultdict(list)
    for r in main:
        lg[r["league"]].append(r)
    res["by_league"] = {k: excess(v) for k, v in sorted(lg.items(), key=lambda x: -len(x[1]))}
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    m = res["main"]
    print(json.dumps({k: res[k] for k in ("n_rows", "main", "main_prop", "in_sample")},
                     ensure_ascii=False, indent=1))
    print(f"主读数 n={m.get('n')} {m.get('pp', 0):+.1f} "
          f"[{m.get('lo', 0):+.1f}, {m.get('hi', 0):+.1f}]")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("days")
    s.add_argument("--raw", required=True)
    s.add_argument("--from", dest="date_from", required=True)
    s.add_argument("--to", dest="date_to", required=True)
    s.add_argument("--sleep", type=float, default=0.4)
    s = sub.add_parser("leagues")
    s.add_argument("--raw", required=True)
    s.add_argument("--out", required=True)
    s = sub.add_parser("odds")
    s.add_argument("--raw", required=True)
    s.add_argument("--natl", required=True)
    s.add_argument("--sleep", type=float, default=0.4)
    s = sub.add_parser("read")
    s.add_argument("--raw", required=True)
    s.add_argument("--natl", required=True)
    s.add_argument("--out", required=True)
    a = ap.parse_args()
    {"days": cmd_days, "leagues": cmd_leagues, "odds": cmd_odds, "read": cmd_read}[a.cmd](a)


if __name__ == "__main__":
    main()
