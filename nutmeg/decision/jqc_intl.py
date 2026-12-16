"""JQ1 修订：体彩没开的场用国际盘补价。

Jun 2026-12-16「体彩板缺的场用国际盘补价（改实验规则和代码）」。

只在 `jqc_paper.run_day` 本来要记缺票的那一次尝试里调用，只补体彩缺价的那几场；体彩有价的场
一律用体彩价。补价要两样都齐才算有价，缺一样整场仍是 unknown（照记缺票，写清缺哪一项）：

- 胜平负：项目现有的国际欧赔通道（titan007，写 `zucai/<期>-odds-intl.json` 的那条，
  `services.zucai_titan007_odds.collect_zucai_euro_titan007`）：开球时刻完全相同 + 队名消歧，
  入选书目的即时赔共识去水。titan007 这条拿不到时，退回下面 ESPN 同一场的 DraftKings 三路
  （单家，记来源）。
- 进球数：titan007 的大小球在加密端点上没接；用 ESPN 公开赛事接口（匿名、免费、不带凭据）
  summary 里 DraftKings 的大小球主线（x.5 线 + 大/小美式赔率，去水取大球概率）。
  只有胜平负、没有任何进球数线 → 不出（不拿胜平负单独解 λ）。

ESPN 认场：开球时刻（换算 UTC）完全相同的场里，用中文名经 `team_aliases`（体彩中文名 → 英文名）
对 ESPN 队名，主客都中才算；titan007 胜平负在手时允许只中一边，但 DraftKings 三路与 titan007
共识任一项差 > `GUARD_PP` 就当认错场、不用。对不上或不唯一一律 unknown，不猜。

λ：`jqc_model.solve_over`（三路 + 一条半球线，同专题历史回放的做法）。
冻结模型（网格、C、b、θ）不动。
请求只带浏览器 UA，不带任何个人信息。不写任何文件。
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer/all"
GUARD_PP = 0.10          # DraftKings 三路与 titan007 共识的最大允许差（概率，任一项）
HOW = "intl:1x2+ou"

_STOP = {"club", "city", "united", "real", "sporting", "athletic", "atletico", "royal", "union",
         "olympique", "dynamo", "calcio", "sport", "football", "town", "county", "rovers",
         "wanderers", "saint", "santa", "deportivo", "racing", "borussia", "stade", "the"}


# ── 名字 ──────────────────────────────────────────────────────────────────────
def _fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", str(text or ""))
    raw = "".join(c for c in raw if not unicodedata.combining(c)).casefold()
    return re.sub(r"[^a-z0-9 ]+", " ", raw.replace("ø", "o").replace("ß", "ss")).strip()


def _tokens(text: str) -> set[str]:
    return {t for t in _fold(text).split() if len(t) >= 4 and t not in _STOP}


def en_hit(alias: str, names: list[str]) -> bool:
    """英文别名与 ESPN 某个队名是否指同一队：去重音、去空格后互为子串（≥4 字符），或共有一个
    ≥4 字符的非通用词（Bayern München / Bayern Munich）。"""
    a = _fold(alias).replace(" ", "")
    for name in names:
        b = _fold(name).replace(" ", "")
        if a and b and min(len(a), len(b)) >= 4 and (a in b or b in a):
            return True
        if _tokens(alias) & _tokens(name):
            return True
    return False


def english_names(short: str, full: list[str] | tuple[str, ...] = (),
                  aliases: dict[str, str] | None = None) -> set[str]:
    """500 三字简称 + titan007 全名 → 别名表里的英文名（精确键；简称再看唯一前缀）。"""
    if aliases is None:
        from nutmeg.data.team_aliases import load_team_aliases

        aliases = load_team_aliases()
    out = {aliases[n] for n in [short, *full] if n in aliases}
    short = (short or "").strip()
    if len(short) >= 3:
        pref = {v for k, v in aliases.items() if k.startswith(short)}
        if len(pref) == 1:
            out |= pref
    return out


# ── ESPN ──────────────────────────────────────────────────────────────────────
def _american(raw) -> float | None:
    try:
        v = float(str(raw).replace("+", ""))
    except (TypeError, ValueError):
        return None
    if v == 0 or -100 < v < 100:
        return None
    return 1 + (v / 100 if v > 0 else 100 / -v)


def _utc(kickoff_bj: str) -> datetime:
    from nutmeg.decision.bj_time import BJ

    return datetime.fromisoformat(kickoff_bj).replace(tzinfo=BJ).astimezone(timezone.utc)


def espn_events(kickoff_bj: str, get: Callable[[str], object]) -> list[dict]:
    """开球时刻（北京）完全相同的 ESPN 场：{event_id, home[names], away[names]}。"""
    at = _utc(kickoff_bj)
    days = sorted({(at - timedelta(hours=5)).date(), at.date()})
    seen: dict[str, dict] = {}
    for day in days:
        doc = get(f"{ESPN_BASE}/scoreboard?dates={day:%Y%m%d}&limit=1000") or {}
        for ev in doc.get("events") or []:
            try:
                when = datetime.fromisoformat(str(ev.get("date")).replace("Z", "+00:00"))
            except ValueError:
                continue
            if when.astimezone(timezone.utc) != at:
                continue
            sides: dict[str, list[str]] = {}
            for c in ((ev.get("competitions") or [{}])[0].get("competitors") or []):
                t = c.get("team") or {}
                sides[str(c.get("homeAway"))] = [str(t.get(k)) for k in
                                                 ("displayName", "shortDisplayName", "name",
                                                  "location") if t.get(k)]
            if sides.get("home") and sides.get("away"):
                seen.setdefault(str(ev.get("id")), {"event_id": str(ev.get("id")),
                                                    "home": sides["home"], "away": sides["away"]})
    return list(seen.values())


def pick_event(events: list[dict], home_en: set[str], away_en: set[str], *,
               need_both: bool) -> tuple[dict | None, str]:
    scored = []
    for ev in events:
        h = any(en_hit(a, ev["home"]) for a in home_en)
        w = any(en_hit(a, ev["away"]) for a in away_en)
        if h or w:
            scored.append((ev, h and w))
    both = [ev for ev, b in scored if b]
    if len(both) == 1:
        return both[0], "主客队名都对上"
    if len(both) > 1:
        return None, f"ESPN 同刻对上不止一场（{[e['event_id'] for e in both]}），不猜"
    if need_both:
        return None, ("ESPN 同刻没有主客队名都对上的场"
                      + ("" if home_en and away_en else "（别名表缺这队的英文名）"))
    if len(scored) == 1:
        return scored[0][0], "只对上一边队名（另有 titan007 胜平负核对）"
    if not scored:
        return None, ("ESPN 同刻没有队名对得上的场"
                      + ("" if home_en or away_en else "（别名表缺这两队的英文名）"))
    return None, f"ESPN 同刻对上不止一场（{[e['event_id'] for e in scored]}），不猜"


def espn_lines(event_id: str, get: Callable[[str], object]) -> dict:
    """summary.pickcenter → {provider, three_odds|None, total|None}。"""
    doc = get(f"{ESPN_BASE}/summary?event={event_id}") or {}
    for pc in doc.get("pickcenter") or []:
        provider = str((pc.get("provider") or {}).get("name") or "")
        home = _american((pc.get("homeTeamOdds") or {}).get("moneyLine"))
        away = _american((pc.get("awayTeamOdds") or {}).get("moneyLine"))
        draw = _american((pc.get("drawOdds") or {}).get("moneyLine"))
        over, under = _american(pc.get("overOdds")), _american(pc.get("underOdds"))
        line = pc.get("overUnder")
        out = {"provider": provider, "three_odds": None, "total": None}
        if home and draw and away:
            out["three_odds"] = [home, draw, away]
        if over and under and isinstance(line, (int, float)):
            out["total"] = {"line": float(line), "over_odds": pc.get("overOdds"),
                            "under_odds": pc.get("underOdds"), "over_dec": over,
                            "under_dec": under}
        if out["three_odds"] or out["total"]:
            return out
    return {"provider": None, "three_odds": None, "total": None}


# ── titan007 ──────────────────────────────────────────────────────────────────
def titan_three_live(matches: list[dict]) -> dict[int, dict]:
    """现有国际欧赔通道：{场号: {fair, books, titan007_match_id, align_source, names}}。"""
    from nutmeg.data.titan007 import Titan007Client
    from nutmeg.services.zucai_titan007_odds import collect_zucai_euro_titan007

    rows: list = []

    client = Titan007Client()

    def board():
        got = list(client.fetch_board())
        rows.extend(got)
        return got

    def schedule(day: str):
        got = list(client.fetch_schedule(day))
        rows.extend(got)
        return got

    try:
        doc = {"matches": [{"match_no": m["no"], "home_team": m["home"], "away_team": m["away"],
                            "kickoff_bj": m["kickoff"]} for m in matches]}
        got = collect_zucai_euro_titan007(doc, board_fetcher=board,
                                          odds_fetcher=client.fetch_euro_odds,
                                          schedule_fetcher=schedule)
    finally:
        client.close()
    by_id = {r.match_id: r for r in rows}
    for rec in got.values():
        row = by_id.get(rec["titan007_match_id"])
        rec["names"] = ([list(row.home_names), list(row.away_names)] if row is not None
                        else [[], []])
    return got


# ── 补价 ──────────────────────────────────────────────────────────────────────
def price_match(m: dict, titan: dict | None, *, get, aliases, fetched_at: str) -> dict:
    """一场 → 补价 {status: ok, how, three, goal_line, over_p, lambda, odds, source} 或
    {status: unknown, why, missing: [胜平负|进球数]}。"""
    from nutmeg.decision import jqc_model as M

    src: dict = {"kind": "intl", "fetched_at": fetched_at}
    three = None
    if titan and titan.get("fair"):
        f = titan["fair"]
        three = [float(f["home"]), float(f["draw"]), float(f["away"])]
        src["three"] = {"source": "titan007", "books": titan.get("books"),
                        "titan007_match_id": titan.get("titan007_match_id"),
                        "align_source": titan.get("align_source"), "fair": three,
                        "fetched_at": fetched_at}
    names = (titan or {}).get("names") or [[], []]
    home_en = english_names(m["home"], names[0], aliases)
    away_en = english_names(m["away"], names[1], aliases)
    ev, how_matched = None, "没查"
    lines = {"provider": None, "three_odds": None, "total": None}
    try:
        ev, how_matched = pick_event(espn_events(m["kickoff"], get), home_en, away_en,
                                     need_both=three is None)
        if ev is not None:
            lines = espn_lines(ev["event_id"], get)
    except Exception as exc:  # noqa: BLE001 —— ESPN 不可用 → 这场没有进球数线
        how_matched = f"ESPN 取数失败：{type(exc).__name__}: {str(exc)[:80]}"
    dk_three = M.fair_list(lines["three_odds"]) if lines["three_odds"] else None
    if ev is not None and three is not None and dk_three is not None:
        gap = max(abs(a - b) for a, b in zip(three, dk_three, strict=True))
        if gap > GUARD_PP:
            how_matched = (f"ESPN 场 {ev['event_id']} 的 {lines['provider']} 三路与 titan007 "
                           f"共识差 {gap:.0%}（>{GUARD_PP:.0%}），疑似认错场，不用")
            ev, lines, dk_three = None, {"provider": None, "three_odds": None, "total": None}, None
    if ev is not None and how_matched.startswith("只对上一边") and dk_three is None:
        how_matched = (f"ESPN 场 {ev['event_id']} 只对上一边队名，又没有三路可与 titan007 核对，"
                       "不用")
        ev, lines = None, {"provider": None, "three_odds": None, "total": None}
    if three is None and dk_three is not None:
        three = dk_three
        src["three"] = {"source": f"espn:{lines['provider']}", "espn_event_id": ev["event_id"],
                        "odds_dec": lines["three_odds"], "fair": three, "fetched_at": fetched_at}
    total = lines["total"]
    if total is not None and total["line"] % 1 != 0.5:
        how_matched = f"{lines['provider']} 大小球线 {total['line']} 不是半球线（有走水），不用"
        total = None
    missing = []
    if three is None:
        missing.append("胜平负")
    if total is None:
        missing.append("进球数")
    if missing:
        why = []
        if three is None:
            why.append("胜平负：titan007 对不上或入选书目不足，ESPN 也没有可用三路")
        if total is None:
            why.append("进球数：" + (f"ESPN 场 {ev['event_id']} 没有大小球线"
                                    if ev is not None and lines["total"] is None
                                    else how_matched))
        return {"status": "unknown", "missing": missing,
                "why": "国际盘补价不齐（" + "；".join(why) + "）",
                "source": src}
    over_p = M.fair_list([total["over_dec"], total["under_dec"]])[0]
    src["totals"] = {"source": f"espn:{lines['provider']}", "espn_event_id": ev["event_id"],
                     "matched": how_matched, "line": total["line"],
                     "over_odds": total["over_odds"], "under_odds": total["under_odds"],
                     "over_p": over_p, "fetched_at": fetched_at}
    lh, la = M.solve_over(three, total["line"], over_p)
    return {"status": "ok", "how": HOW, "three": three, "line": 0, "goal_line": total["line"],
            "over_p": over_p, "lambda": [lh, la],
            "odds": {"three_fair": three, "goal_line": total["line"], "over_p": over_p},
            "source": src}


def fill_missing(view: dict, *, titan=None, get=None, aliases=None,
                 clock: Callable[[], datetime] | None = None) -> dict:
    """在售期取数（四场体彩价不齐）→ 只对体彩缺价的场补国际盘价的新 view。

    补齐 → `complete=True`，补价场的 `price.status=ok`、`price.how=intl:1x2+ou`，
    `intl_filled=[场号…]`；补不齐 → `complete=False`，缺的场的 `price.why` 写清缺哪一项。
    取数任何一步失败都只让那一项缺席，从不抛。"""
    from nutmeg.decision.bj_time import BJ

    if get is None:
        from nutmeg.data.http import get_json as get
    titan = titan_three_live if titan is None else titan
    now = (clock or (lambda: datetime.now(BJ)))()
    fetched_at = now.isoformat(timespec="seconds")
    todo = [m for m in view["matches"] if m["price"]["status"] != "ok"]
    notes = list(view.get("notes") or [])
    try:
        tt = titan(todo) if todo else {}
    except Exception as exc:  # noqa: BLE001
        tt = {}
        notes.append(f"titan007 国际欧赔取数失败：{type(exc).__name__}: {str(exc)[:100]}")
    out_matches, filled = [], []
    for m in view["matches"]:
        if m["price"]["status"] == "ok":
            out_matches.append(m)
            continue
        p = price_match(m, tt.get(m["no"]), get=get, aliases=aliases, fetched_at=fetched_at)
        if p["status"] == "ok":
            filled.append(m["no"])
            p["sporttery_why"] = m["price"].get("why")
        else:
            p["why"] = f"体彩：{m['price'].get('why')}；{p['why']}"
        out_matches.append({**m, "price": p})
    complete = all(e["price"]["status"] == "ok" for e in out_matches)
    return {**view, "matches": out_matches, "complete": complete, "intl_filled": filled,
            "intl_attempted_at": fetched_at, "notes": notes}

