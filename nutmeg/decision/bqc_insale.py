"""6 场半全场在售期（只读取数）：期号、六场对阵与开球、停售时刻。

来源是 500 的 `https://trade.500.com/zc6/`（`/jq4/` 也会跳到这里；进球彩是 `/jqc/`，别抓错）：
`expect=NNNNN`（页首「当前期」写的是早年旧期号，不用它）、`截止时间： YYYY-MM-DD HH:MM:SS`、
`#vsTable` 里每场一行 `<tr data-vs="主,客 半">`。2026-12-30 核过一期（26265）：期号、停售、对阵与
官方 `getFootBallMatchV1`（param=98）一致；官方只给开球日期，所以开球时刻取这里。

`save` 写 `<data>/bqc/issues/<期>.json`：一期的票按停售日归到哪一期、自由票最晚什么时候能标，
都读它（`free_allowance`）。不出票、不碰登记簿。
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

from nutmeg.decision.files import read_json, write_text_atomic
from nutmeg.decision.jqc_insale import _stamp

INSALE_URL = "https://trade.500.com/zc6/"

_ISSUE_RE = re.compile(r"/zc6/index\.php\?expect=(\d{5})\"")
_END_RE = re.compile(r"截止时间：\s*(\d{4}-\d\d-\d\d \d\d:\d\d)")
_ROW_RE = re.compile(r'<tr data-vs="([^",]+),([^"]+?)\s*半">(.*?)</tr>', re.S)
_NO_RE = re.compile(r'<td rowspan="2">(\d)</td>')
_LEAGUE_RE = re.compile(r'class="league"><a[^>]*>([^<]*)</a>')
_WHEN_RE = re.compile(r"(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})")


def parse_page(html: str, *, today: date) -> dict | None:
    """→ {issue, sale_end, matches[6]}；结构缺任何一块返回 None（不猜）。"""
    issue, end = _ISSUE_RE.search(html), _END_RE.search(html)
    if not issue or not end:
        return None
    matches = []
    for home, away, row in _ROW_RE.findall(html):
        no, when, league = _NO_RE.search(row), _WHEN_RE.search(row), _LEAGUE_RE.search(row)
        if not no or not when:
            return None
        matches.append({"no": int(no[1]), "league": league[1].strip() if league else None,
                        "home": home.strip(), "away": away.strip(),
                        "kickoff": _stamp(*(int(x) for x in when.groups()), today)})
    if [m["no"] for m in matches] != [1, 2, 3, 4, 5, 6]:
        return None
    return {"issue": issue[1], "sale_end": end[1], "matches": matches, "source_url": INSALE_URL}


def fetch(*, now: datetime, fetcher=None) -> dict | None:
    if fetcher is None:
        from nutmeg.data.fcom500 import Fcom500Client

        with Fcom500Client() as client:
            html = client.get(INSALE_URL)
    else:
        html = fetcher(INSALE_URL)
    page = parse_page(html, today=now.date())
    return page and {**page, "fetched_at": now.isoformat(timespec="seconds")}


def issue_path(data_dir: Path | str, issue: str) -> Path:
    return Path(data_dir) / "bqc" / "issues" / f"{issue}.json"


def save(data_dir: Path | str, page: dict) -> Path:
    path = issue_path(data_dir, page["issue"])
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(page, ensure_ascii=False, indent=1) + "\n")
    return path


def load(data_dir: Path | str, issue: str) -> dict:
    """存过的那一期；没有 → {}。"""
    doc = read_json(issue_path(data_dir, issue), {})
    return doc if isinstance(doc, dict) else {}


def render(page: dict | None) -> str:
    if page is None:
        return "半全场在售期：unknown（500 /zc6/ 页没解析出期号 / 截止 / 六场）"
    return "\n".join([
        f"半全场在售期 第{page['issue']}期  停售 {page['sale_end']}  （取数 {page['fetched_at']}）",
        *(f"  {m['no']}. {m['home']}-{m['away']}（{m['league']}，开球 {m['kickoff']}）"
          for m in page["matches"])])
