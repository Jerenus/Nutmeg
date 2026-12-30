"""进球彩在售期取数（只读）：期号、四场对阵、停售时刻、四场赛前价。

- 期号 / 对阵 / 停售：500 的 `https://trade.500.com/jqc/`（`/jq4/` 是六场半全场，别抓错）。
  页面服务端渲染：`当前第NNNNN期`、`官方售彩截止时间：MM-DD HH:MM`、每场一行
  `<tr class="bet-tb-tr" data-cid=… data-vs=…>`，`td-endtime` 是开球时刻。
- 赛前价：体彩竞彩计算器（项目已有的 `SportteryJczqCalculatorProvider`，官方接口），取不到时退回
  本地每日快照 `jczq/daily/<日>/sporttery_markets.json`。要胜平负（没有就让球胜平负 + 让球线）
  与总进球八档两样都齐才算有价；只有胜平负定不了进球总量（`goals_view.NO_TOTALS_WHY`），
  那一场整场写 unknown，不拿别的口径补。
- 对场：开球时刻完全相同 + 主或客队名互为前缀（500 的三字简称对体彩简称 / 全称）；
  对不上或对上不止一场都写 unknown，不猜。

不写任何文件；纸面票落盘在 `jqc_paper`。
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

INSALE_URL = "https://trade.500.com/jqc/"

_ISSUE_RE = re.compile(r"当前第(\d{5})期")
_END_RE = re.compile(r"官方售彩截止时间：\s*(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})")
_ROW_RE = re.compile(r'<tr class="bet-tb-tr[^"]*"(.*?)</tr>', re.S)
_CID_RE = re.compile(r'data-cid="(\d+)"')
_LEAGUE_RE = re.compile(r'td-evt"><a[^>]*>([^<]*)</a>')
_TIME_RE = re.compile(r'td-endtime">([^<]*)<')
_TEAM_RE = re.compile(r'<a[^>]*class="team-([lr])">([^<]+)</a>')
_FID_RE = re.compile(r"ouzhi-(\d+)\.shtml")
_MD_HM = re.compile(r"(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})")


def _stamp(mon: int, day: int, hour: int, minute: int, today: date) -> str:
    from nutmeg.decision.zucai_gate import _resolve_year

    return datetime(_resolve_year(mon, day, today), mon, day, hour, minute).strftime(
        "%Y-%m-%d %H:%M")


def parse_page(html: str, *, today: date) -> dict | None:
    """`/jqc/` 页 → {issue, sale_end, matches[4]}；结构缺任何一块返回 None（不猜）。"""
    issue = _ISSUE_RE.search(html)
    end = _END_RE.search(html)
    if not issue or not end:
        return None
    matches = []
    for row in _ROW_RE.findall(html):
        cid = _CID_RE.search(row)
        teams = dict(_TEAM_RE.findall(row))
        when = _MD_HM.search((_TIME_RE.search(row) or [None, ""])[1] or "")
        if not cid or "l" not in teams or "r" not in teams or not when:
            continue
        lg = _LEAGUE_RE.search(row)
        fid = _FID_RE.search(row)
        matches.append({
            "no": int(cid.group(1)), "league": lg.group(1).strip() if lg else None,
            "home": teams["l"].strip(), "away": teams["r"].strip(),
            "kickoff": _stamp(*(int(x) for x in when.groups()), today),
            "fid_500": fid.group(1) if fid else None,
        })
    if len(matches) != 4 or sorted(m["no"] for m in matches) != [1, 2, 3, 4]:
        return None
    return {"issue": issue.group(1), "sale_end": _stamp(*(int(x) for x in end.groups()), today),
            "matches": sorted(matches, key=lambda m: m["no"]), "source_url": INSALE_URL}


def fetch_page(fetcher=None) -> str:
    if fetcher is not None:
        return fetcher(INSALE_URL)
    from nutmeg.data.fcom500 import Fcom500Client

    with Fcom500Client() as client:
        return client.get(INSALE_URL)


# ── 体彩价 ──────────────────────────────────────────────────────────────────
def _board_rows(value: dict, source: str) -> list[dict]:
    from nutmeg.data.sporttery_board import flatten

    stamp = value.get("lastUpdateTime") if isinstance(value, dict) else None
    out = []
    for m in flatten(value):
        d, t = str(m.get("matchDate") or ""), str(m.get("matchTime") or "")
        if not d or not t:
            continue
        out.append({
            "match_id": str(m.get("matchId") or ""), "match_num": m.get("matchNumStr"),
            "business_date": m.get("businessDate"), "kickoff": f"{d} {t[:5]}",
            "home": [str(m.get(k) or "") for k in ("homeTeamAbbName", "homeTeamAllName")],
            "away": [str(m.get(k) or "") for k in ("awayTeamAbbName", "awayTeamAllName")],
            "had": m.get("had") if isinstance(m.get("had"), dict) else {},
            "hhad": m.get("hhad") if isinstance(m.get("hhad"), dict) else {},
            "ttg": m.get("ttg") if isinstance(m.get("ttg"), dict) else {},
            "hafu": m.get("hafu") if isinstance(m.get("hafu"), dict) else {},
            "source": source, "source_time": str(stamp) if stamp else None,
        })
    return out


def board_rows(data_dir: Path, *, days: list[str], live: bool = True,
               live_fetch=None) -> tuple[list[dict], list[str]]:
    """体彩行：在线计算器（先）+ 本地快照（`days` 各一份，后到的不覆盖先到的）。"""
    rows: list[dict] = []
    notes: list[str] = []
    if live:
        try:
            if live_fetch is not None:
                value = live_fetch()
            else:
                import nutmeg.services.jczq as jczq_service

                fetched = jczq_service.SportteryJczqCalculatorProvider().fetch()
                value = fetched.get("value") if "value" in fetched else fetched
            rows += _board_rows(value or {}, "sporttery_live")
        except Exception as exc:  # noqa: BLE001 —— 在线失败退回快照，并记下原因
            notes.append(f"体彩在线计算器失败：{type(exc).__name__}: {str(exc)[:120]}")
    for day in days:
        path = Path(data_dir) / "jczq" / "daily" / day / "sporttery_markets.json"
        if not path.exists():
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            notes.append(f"快照读不了：{path}")
            continue
        rows += _board_rows(doc.get("value", doc) if isinstance(doc, dict) else {},
                            f"snapshot:{day}")
    return rows, notes


def _name_hit(short: str, names: list[str]) -> bool:
    short = short.strip()
    if len(short) < 2:
        return False
    return any(n and (n.startswith(short) or short.startswith(n)) for n in names)


def match_board(match: dict, rows: list[dict]) -> tuple[dict | None, str]:
    """一场 → 体彩行。开球时刻相同 + 主或客队名互为前缀；唯一才算对上（同一场的在线行优先）。"""
    cands = [r for r in rows if r["kickoff"] == match["kickoff"]
             and (_name_hit(match["home"], r["home"]) or _name_hit(match["away"], r["away"]))]
    ids = {r["match_id"] for r in cands}
    if not cands:
        return None, "体彩板上没有这场（开球时刻 + 队名都对不上）"
    if len(ids) > 1:
        return None, f"对上不止一场（{sorted(ids)}），不猜"
    return cands[0], "ok"


def _num(raw) -> float | None:
    try:
        v = float(str(raw).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def price_of(row: dict) -> dict:
    """体彩行 → {status, three, line, ttg, lambda, odds}。缺总进球或胜平负整场 unknown。"""
    from nutmeg.decision import jqc_model as M

    odds = {"had": {k: row["had"].get(k) for k in ("h", "d", "a")},
            "hhad": {k: row["hhad"].get(k) for k in ("h", "d", "a", "goalLine")},
            "ttg": {f"s{i}": row["ttg"].get(f"s{i}") for i in range(8)}}
    ttg = M.fair_list([_num(row["ttg"].get(f"s{i}")) for i in range(8)])
    if ttg is None:
        return {"status": "unknown", "why": "体彩没开总进球（或八档不齐）", "odds": odds}
    three = M.fair_list([_num(row["had"].get(k)) for k in ("h", "d", "a")])
    line, how = 0, "had+ttg"
    if three is None:
        three = M.fair_list([_num(row["hhad"].get(k)) for k in ("h", "d", "a")])
        try:
            line = int(float(str(row["hhad"].get("goalLine"))))
        except (TypeError, ValueError):
            three = None
        how = "hhad+ttg"
    if three is None:
        return {"status": "unknown", "why": "体彩胜平负与让球胜平负都没有", "odds": odds}
    lh, la = M.solve(three, line, ttg)
    return {"status": "ok", "how": how, "three": three, "line": line, "ttg": ttg,
            "lambda": [lh, la], "odds": odds}


def insale_view(data_dir: Path, *, now: datetime, html: str | None = None,
                fetcher=None, live: bool = True, live_fetch=None,
                page: dict | None = None) -> dict:
    """在售期一页：期号、停售、四场（对阵、开球、体彩行、价或 unknown 的原因）。"""
    from datetime import timedelta

    if page is None:
        page = parse_page(html if html is not None else fetch_page(fetcher), today=now.date())
    if page is None:
        return {"status": "unknown", "why": "500 /jqc/ 页没解析出在售期（期号 / 截止 / 四场）"}
    sale_day = date.fromisoformat(page["sale_end"][:10])
    days = sorted({(sale_day + timedelta(days=d)).isoformat() for d in (-1, 0, 1, 2)}
                  | {now.date().isoformat()}, reverse=True)
    rows, notes = board_rows(data_dir, days=days, live=live, live_fetch=live_fetch)
    out_matches = []
    for m in page["matches"]:
        row, why = match_board(m, rows)
        entry = {**m, "board": None, "price": {"status": "unknown", "why": why}}
        if row is not None:
            entry["board"] = {k: row.get(k) for k in ("match_id", "match_num", "business_date",
                                                      "source", "source_time")}
            entry["price"] = price_of(row)
        out_matches.append(entry)
    complete = all(e["price"]["status"] == "ok" for e in out_matches)
    return {"status": "ok", "issue": page["issue"], "sale_end": page["sale_end"],
            "fetched_at": now.isoformat(timespec="seconds"), "matches": out_matches,
            "complete": complete, "notes": notes, "source_url": page.get("source_url")}


def render(view: dict) -> str:
    if view.get("status") != "ok":
        return f"进球彩在售期：unknown（{view.get('why')}）"
    lines = [f"进球彩在售期 第{view['issue']}期  停售 {view['sale_end']}  "
             f"（取数 {view['fetched_at']}；四场价{'齐' if view['complete'] else '不齐'}）"]
    for m in view["matches"]:
        p = m["price"]
        head = f"  {m['no']}. {m['home']}-{m['away']}（{m['league']}，开球 {m['kickoff']}）"
        if p["status"] != "ok":
            lines.append(f"{head}  价 unknown：{p.get('why')}")
            continue
        b = m["board"]
        o = p["odds"]
        three = (f"胜平负 {o['had']['h']}/{o['had']['d']}/{o['had']['a']}" if p["how"] == "had+ttg"
                 else f"让球({p['line']:+d}) {o['hhad']['h']}/{o['hhad']['d']}/{o['hhad']['a']}")
        ttg = "/".join(str(o["ttg"][f"s{i}"]) for i in range(8))
        lines.append(f"{head}\n     体彩 {b['match_num']}（{b['source']}）{three}；"
                     f"总进球 0–7+ {ttg}\n     λ主 {p['lambda'][0]:.2f} λ客 {p['lambda'][1]:.2f}")
    for n in view.get("notes") or []:
        lines.append(f"  ⚠️{n}")
    return "\n".join(lines)
