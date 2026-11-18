"""500.com 竞彩列表页：体彩盘面的备源，外加国际欧赔的值类型。

现在只做两件事：

1. ``Fcom500Client`` + ``parse_jczq_list`` + ``sporttery_value_from_jczq_board``：sporttery
   主源被 WAF 拦截或返回空壳时，``decision.market_data.fetch_sporttery_value_with_fallback``
   抓 ``trade.500.com/jczq/``（静态 HTML，gb2312）合成同形 value，只有 had / hhad 两池。
2. ``MarketOdds``：国际欧赔快照的值类型，``services.jczq_titan007_odds`` 产出、
   ``decision.market_data`` 落盘与回读。

欧赔 / 亚盘 / 进球数子页的解析器已删除。页面结构笔记：
``docs/superpowers/notes/fcom500-page-structure.md``。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import httpx

from nutmeg.data.http import BROWSER_UA, decode

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 20.0

__all__ = [
    "Fcom500Client",
    "Fcom500JczqMatch",
    "MarketOdds",
    "parse_jczq_list",
]


# ---------------------------------------------------------------------------
# fetch + decode client
# ---------------------------------------------------------------------------


class Fcom500Client:
    """HTTP client for 500.com pages: UA, timeout, gb2312→UTF-8 decode.

    Results are cached in-memory per URL (a daily run hits each page once).
    The ``transport`` argument is
    injectable so tests drive the parsers from recorded fixtures with no live
    network.
    """

    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = _DEFAULT_TIMEOUT,
        client: httpx.Client | None = None,
    ) -> None:
        self._client = client or httpx.Client(
            transport=transport,
            timeout=timeout,
            headers={"User-Agent": BROWSER_UA},
            follow_redirects=True,
        )
        self._cache: dict[str, str] = {}

    def get(self, url: str) -> str:
        """Fetch ``url`` and return UTF-8 text (gb2312 decoded). Cached per URL."""
        cached = self._cache.get(url)
        if cached is not None:
            return cached
        response = self._client.get(url)
        response.raise_for_status()
        text = decode(response.content, ("gb2312",), errors="ignore")
        self._cache[url] = text
        return text

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Fcom500Client":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


# ---------------------------------------------------------------------------
# the 竞彩 match list
# ---------------------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class Fcom500JczqMatch:
    """One match from ``trade.500.com/jczq/``.

    ``match_no`` is the 竞彩 number (周日NNN). ``fid`` is 500.com's internal id.
    """

    match_no: str
    fid: str
    home_team: str
    away_team: str
    league: str
    league_short: str
    kickoff: str
    # 体彩备源扩展（spec 2026-06-11）：tr data 属性 + data-sp 官方价
    had_sp: dict[str, float] = field(default_factory=dict)
    hhad_sp: dict[str, float] = field(default_factory=dict)
    hhad_line: float = 0.0
    business_date: str = ""
    match_date: str = ""
    match_time: str = ""
    is_selling: bool = False


# Each match is a <tr ... data-matchid="N" data-matchnum="周日NNN" ...>.
_MATCH_BLOCK_SPLIT = re.compile(r"(?=<tr[^>]*data-matchid=)")
_RE_MATCH_NO = re.compile(r'data-matchnum="(周[日一二三四五六]\d{3})"')
_RE_FID = re.compile(r"ouzhi-(\d+)\.shtml")
_RE_TEAMS = re.compile(r'class="team-[lr]"[^>]*title="([^"]+)"')
_RE_LEAGUE = re.compile(
    r'liansai\.500\.com/zuqiu-\d+/"[^>]*title="([^"]+)"[^>]*>([^<]+)<'
)
_RE_KICKOFF = re.compile(r'td-endtime"[^>]*title="([^"]+)"')
_RE_SP = re.compile(
    r'data-type="(nspf|spf)"\s+data-value="(\d)"\s+data-sp="([\d.]+)"'
)
_SP_OUTCOME = {"3": "home", "1": "draw", "0": "away"}
_RE_RANGQIU = re.compile(r'data-rangqiu="(-?\d+(?:\.\d+)?)"')
_RE_PROCESSDATE = re.compile(r'data-processdate="(\d{4}-\d{2}-\d{2})"')
_RE_MATCHDATE = re.compile(r'data-matchdate="(\d{4}-\d{2}-\d{2})"')
_RE_MATCHTIME = re.compile(r'data-matchtime="(\d{2}:\d{2})"')
_RE_ISEND = re.compile(r'data-isend="(\d+)"')


def parse_jczq_list(html: str) -> list[Fcom500JczqMatch]:
    """Parse ``trade.500.com/jczq/`` into one record per match.

    Establishes the 竞彩号 ↔ ``fid`` join entirely from this single page — no
    extra fetch needed to pair them. Malformed rows are skipped (graceful
    degradation), not raised on.
    """

    matches: list[Fcom500JczqMatch] = []
    seen: set[str] = set()
    for block in _MATCH_BLOCK_SPLIT.split(html):
        match_no_m = _RE_MATCH_NO.search(block)
        fid_m = _RE_FID.search(block)
        if not match_no_m or not fid_m:
            continue
        match_no = match_no_m.group(1)
        if match_no in seen:
            continue
        teams = _RE_TEAMS.findall(block)
        if len(teams) < 2:
            logger.warning("fcom500: match %s missing team names — skipped", match_no)
            continue
        league_m = _RE_LEAGUE.search(block)
        kickoff_m = _RE_KICKOFF.search(block)
        had_sp: dict[str, float] = {}
        hhad_sp: dict[str, float] = {}
        for market, value_key, sp in _RE_SP.findall(block):
            outcome = _SP_OUTCOME.get(value_key)
            if outcome is None:
                continue
            (had_sp if market == "nspf" else hhad_sp)[outcome] = float(sp)
        rangqiu_m = _RE_RANGQIU.search(block)
        processdate_m = _RE_PROCESSDATE.search(block)
        matchdate_m = _RE_MATCHDATE.search(block)
        matchtime_m = _RE_MATCHTIME.search(block)
        isend_m = _RE_ISEND.search(block)
        seen.add(match_no)
        matches.append(
            Fcom500JczqMatch(
                match_no=match_no,
                fid=fid_m.group(1),
                home_team=teams[0],
                away_team=teams[1],
                league=league_m.group(1) if league_m else "",
                league_short=league_m.group(2) if league_m else "",
                kickoff=(kickoff_m.group(1) if kickoff_m else "").replace("截止", ""),
                had_sp=had_sp,
                hhad_sp=hhad_sp,
                hhad_line=float(rangqiu_m.group(1)) if rangqiu_m else 0.0,
                business_date=processdate_m.group(1) if processdate_m else "",
                match_date=matchdate_m.group(1) if matchdate_m else "",
                match_time=matchtime_m.group(1) if matchtime_m else "",
                is_selling=bool(isend_m and isend_m.group(1) == "0"),
            )
        )
    return matches


def sporttery_value_from_jczq_board(
    matches: list[Fcom500JczqMatch],
) -> dict:
    """500.com 竞彩列表 → sporttery ``getMatchCalculatorV1`` 同形 ``value`` dict。

    体彩备源（spec 2026-06-11）：sporttery webapi 被 WAF 拦截/降级时，由
    trade.500.com 的体彩 sp 价合成引擎可直接消费的 value——下游
    （``bold_matches_from_sporttery`` / ``_board_matches`` / 快照 / --replay）
    零感知。只有 had/hhad 两池（trade 列表页所带）；ttg/crs 缺省，引擎
    spec §11.1 原生支持缺池。停售/缺 businessDate/两池全缺的场被排除——
    绝不猜测。顶层 ``nutmegSource`` 标记数据来源，引擎忽略、复盘可见。
    """
    by_date: dict[str, list[dict]] = {}
    for m in matches:
        if not m.is_selling:
            continue
        if not (m.business_date and m.match_date):
            continue
        sub: dict[str, object] = {
            "matchStatus": "Selling",
            "matchNumStr": m.match_no,
            "businessDate": m.business_date,
            "homeTeamAbbName": m.home_team,
            "awayTeamAbbName": m.away_team,
            "leagueAbbName": m.league_short,
            "matchDate": m.match_date,
            "matchTime": m.match_time,
        }
        if len(m.had_sp) == 3:
            sub["had"] = {
                "h": m.had_sp["home"],
                "d": m.had_sp["draw"],
                "a": m.had_sp["away"],
            }
        if len(m.hhad_sp) == 3:
            sub["hhad"] = {
                "h": m.hhad_sp["home"],
                "d": m.hhad_sp["draw"],
                "a": m.hhad_sp["away"],
                # sporttery 原样格式：负带号、正不带号（"-1" / "1"）
                "goalLineValue": f"{m.hhad_line:g}",
            }
        if "had" not in sub and "hhad" not in sub:
            continue
        by_date.setdefault(m.business_date, []).append(sub)
    return {
        "nutmegSource": "fcom500-fallback",
        "matchInfoList": [
            {"businessDate": business_date, "subMatchList": subs}
            for business_date, subs in sorted(by_date.items())
        ],
    }


# ---------------------------------------------------------------------------
# Shared market value type
# ---------------------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class MarketOdds:
    """A parsed market: per-outcome decimal odds + de-vigged fair probabilities.

    ``independent`` records the §4 verdict — ``True`` when the odds come from
    international bookmakers (a true conflict signal), ``False`` when they are
    体彩-derived (a flagged model-vs-体彩 weak signal). ``line`` carries the
    handicap / over-under line where applicable.
    """

    odds: dict[str, float]
    fair_probability: dict[str, float]
    independent: bool
    line: str | None = None
    bookmaker_count: int = 0
    opening_odds: dict[str, float] = field(default_factory=dict)
    per_book_odds: dict[str, list[float]] = field(default_factory=dict)
