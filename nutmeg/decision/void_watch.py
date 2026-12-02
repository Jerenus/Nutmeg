"""停售前的作废场信号（2026-11-28，26172 复盘）：只取数、只展示，不改票。

起因：26172 场 10、13（荷乙）改期，官方按作废场开奖（任选都算中）。事后回查，约 295 家公司
对这两场的最后一次改价停在北京时间 19:22 之前，而同轮完赛的场一直改到开球前——停售（22:00）
前两个半小时信号就在，系统没取。

两路信号，各自独立：
1. 500 足彩比分页的状态栏（一期一页）：出现「改期 / 推迟 / 延期 / 待定 / 取消 / 腰斩 / 中断」。
   停售前 4 小时内随首发巡检每 15 分钟读一次。
2. 球探单场欧赔页各家的最后改价时间（一场一页）：这场近两小时没有任何一家改价，而同期其它
   未开球的场中位有 ≥3 家在改。只在停售前 90 / 30 / 10 分钟三个刻度各查一次（一场一页，
   别打爆对方）。
   用 26172 当晚的页面回放：21:36 报出场 10，21:52 两场都报出，20:36 报不出——这一路偏晚，
   主要靠第 1 路。

任何一路命中就推一条（同一批场只推一次）。推送只说事实与来源数；票怎么改由 Jun 定——
RULEBOOK「作废场」一条：两个来源都确认才按作废场摆。
"""
from __future__ import annotations

import json
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.lineup_watch import (
    Notify,
    _fp,
    _linked,
    _zucai_dir,
    issue_doc,
    load_state,
    save_state,
)

VOID_WORDS = ("改期", "推迟", "延期", "待定", "取消", "腰斩", "中断")
WATCH_WINDOW_MIN = 240          # 停售前多少分钟内读状态栏
FREEZE_MARKS_MIN = (90, 30, 10)  # 停售前这三个刻度各查一次各家改价时间
FREEZE_RECENT_MIN = 120         # 「近期」＝最近多少分钟
FREEZE_MIN_PEERS = 3            # 同期其它场近期在改价的家数中位，至少这么多才算「别的场在动」

STATUS_URL = "https://live.500.com/zucai.php?e={issue}"
TITAN_URL = "http://1x2d.titan007.com/{match_id}.js"
TITAN_REFERER = "http://1x2.titan007.com/"

FetchStatus = Callable[[str], dict[str, str]]
FetchChanges = Callable[[str], dict[str, list[datetime]]]

_ROW = re.compile(r'<tr[^>]*\bid="a\d+"[^>]*>(.*?)</tr>', re.S)
_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_TAG = re.compile(r"<[^>]+>")
_STAMP = re.compile(r"(\d{4}),(\d{1,2})-1,(\d{1,2}),(\d{1,2}),(\d{1,2}),(\d{1,2})")


def parse_500_status(html: str) -> dict[str, str]:
    """{场号: 状态栏文字}。行＝`<tr id="a…">`，第 1 格场号、第 5 格状态。"""
    out: dict[str, str] = {}
    for row in _ROW.findall(html):
        cells = [_TAG.sub("", c).strip() for c in _CELL.findall(row)]
        if len(cells) >= 5 and cells[0].isdigit():
            out[cells[0]] = cells[4]
    return out


def parse_titan_last_changes(js: str) -> list[datetime]:
    """单场欧赔页 `var game=Array("…|2026,11-1,27,06,01,00|…", …)`：每家一行，取行内的
    最后改价时间（UTC；月份写成 `11-1`＝11 月）。"""
    m = re.search(r"var game=Array\((.*?)\);", js, re.S)
    out: list[datetime] = []
    for row in re.findall(r'"([^"]*)"', m.group(1)) if m else []:
        for field in row.split("|"):
            s = _STAMP.fullmatch(field)
            if s:
                y, mo, d, hh, mi, ss = (int(x) for x in s.groups())
                out.append(datetime(y, mo, d, hh, mi, ss, tzinfo=timezone.utc))
                break
    return out


def frozen_matches(changes: dict[str, list[datetime]], *, now: datetime,
                   kickoffs: dict[str, datetime] | None = None) -> dict[str, dict]:
    """{场号: {"stale_min": 最后一次改价距今分钟, "peers_moving": 同期其它场近期改价家数中位}}。

    只看还没开球的场。「冻结」＝这场近 `FREEZE_RECENT_MIN` 分钟没有任何一家改价，而其它场的
    中位 ≥`FREEZE_MIN_PEERS` 家在改；其它场也安静时不算（深夜、离开球还远）。"""
    kickoffs = kickoffs or {}
    live = {no: ts for no, ts in changes.items()
            if ts and not (no in kickoffs and kickoffs[no] <= now)}
    recent = {no: sum(1 for t in ts if (now - t).total_seconds() <= FREEZE_RECENT_MIN * 60)
              for no, ts in live.items()}
    out: dict[str, dict] = {}
    for no, ts in live.items():
        peers = [n for other, n in recent.items() if other != no]
        if recent[no] or not peers:
            continue
        moving = statistics.median(peers)
        if moving >= FREEZE_MIN_PEERS:
            out[no] = {"stale_min": int((now - max(ts)).total_seconds() // 60),
                       "peers_moving": int(moving)}
    return out


def fetch_500_status(issue: str) -> dict[str, str]:
    from nutmeg.data.http import get_text

    return parse_500_status(get_text(STATUS_URL.format(issue=issue), encodings=("gb18030",),
                                     errors="replace"))


def fetch_titan_changes(data_dir: Path, issue: str, *, pause: float = 0.4,
                        ) -> dict[str, list[datetime]]:
    """各场的球探 match id 取自备料落盘的 `<期>-odds-intl.json`；一场一页，间隔 `pause` 秒。"""
    from nutmeg.data.http import get_text

    try:
        doc = json.loads((_zucai_dir(data_dir) / f"{issue}-odds-intl.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    out: dict[str, list[datetime]] = {}
    for m in doc.get("matches") or []:
        mid = m.get("titan007_match_id")
        if not mid:
            continue
        try:
            out[str(m.get("match_no"))] = parse_titan_last_changes(
                get_text(TITAN_URL.format(match_id=mid), referer=TITAN_REFERER, errors="replace"))
        except Exception:  # noqa: BLE001 — 单场取不到不挡其它场
            continue
        time.sleep(pause)
    return out


def _names(doc: dict) -> dict[str, str]:
    return {str(m.get("match_no")): f"{m.get('home_team', '')}-{m.get('away_team', '')}"
            for m in doc.get("matches") or []}


def _kickoffs(doc: dict) -> dict[str, datetime]:
    out = {}
    for m in doc.get("matches") or []:
        k = parse_bj(m.get("kickoff_bj"))
        if k is not None:
            out[str(m.get("match_no"))] = k.astimezone(timezone.utc)
    return out


def run_void_watch(data_dir: Path, issue: str, *, now: datetime, notify_fn: Notify,
                   fetch_status: FetchStatus | None = None,
                   fetch_changes: FetchChanges | None = None,
                   dry_run: bool = False, base_url: str = "") -> list[dict]:
    """停售前 `WATCH_WINDOW_MIN` 分钟内巡一次。窗口外不打网；取数失败只是没有信号。"""
    doc = issue_doc(data_dir, issue)
    deadline = parse_bj((doc or {}).get("sale_deadline")) if doc else None
    if deadline is None:
        return []
    left = (deadline - now).total_seconds() / 60
    if left <= 0 or left > WATCH_WINDOW_MIN:
        return []
    fetch_status = fetch_status or fetch_500_status
    fetch_changes = fetch_changes or (lambda iss: fetch_titan_changes(Path(data_dir), iss))
    state = load_state(data_dir, issue)
    done = state.setdefault("void", {})

    reasons: dict[str, list[str]] = {}
    try:
        for no, word in (fetch_status(issue) or {}).items():
            if any(w in word for w in VOID_WORDS):
                reasons.setdefault(no, []).append(f"500 标「{word}」")
    except Exception:  # noqa: BLE001
        pass
    mark = next((str(m) for m in sorted(FREEZE_MARKS_MIN) if left <= m), None)
    checked = done.setdefault("freeze_checked", [])
    if mark is not None and mark not in checked:
        try:
            utc = now.astimezone(timezone.utc)
            for no, f in frozen_matches(fetch_changes(issue) or {}, now=utc,
                                        kickoffs=_kickoffs(doc)).items():
                reasons.setdefault(no, []).append(
                    f"各家报价 {f['stale_min']} 分钟没动，"
                    f"同期其它场中位 {f['peers_moving']} 家在动")
        except Exception:  # noqa: BLE001
            pass
        if not dry_run:
            checked.append(mark)
            save_state(data_dir, issue, state)
    if not reasons:
        return [{"issue": issue, "status": "no_signal"}]

    nos = sorted(reasons, key=int)
    key = "+".join(nos)
    if key in done.get("pushed", []):
        return [{"issue": issue, "status": "already_pushed", "matches": nos}]
    names = _names(doc)
    parts = [f"场 {no} {names.get(no, '')}（{'；'.join(reasons[no])}）" for no in nos]
    text = (f"{issue} 停售前 {int(left)} 分（{deadline.astimezone(BJ).strftime('%H:%M')}）："
            f"疑似作废场——{'；'.join(parts)}。两个来源都确认（状态栏加报价停盘，或官方公告）后，"
            f"九场里这场任放一面即可；只有一个来源时先当普通场。")
    notify_fn("zucai.void", f"{issue}:{key}", _fp(text), _linked(text, issue, base_url),
              dry_run=dry_run)
    if not dry_run:
        done.setdefault("pushed", []).append(key)
        save_state(data_dir, issue, state)
    return [{"issue": issue, "status": "pushed" if not dry_run else "dry_run", "matches": nos,
             "text": text}]
