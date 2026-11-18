"""足彩人群层的市场底座：中国足彩网（zgzcw）胜负彩对阵接口 → 每场市场概率与联赛。

为什么是 zgzcw（2026-10-07 勘察）：500「本站用户投注比例」列已隐藏、popularity JSON 全 404，
zgzcw `renqiInfo` 历史全空——逐场人群比例拿不到，人群改由官方奖金反推（crowd_model）。
反推要求每期同一口径的市场概率：zgzcw `europeSp` 可回取 26035 起全部期次，故全部期次统一用它
（与 500 14:00 快照逐场差最多 8pp，混源会把源差当成人群偏离）。
"""
from __future__ import annotations

import json
import time
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nutmeg.data.http import BROWSER_UA
from nutmeg.data.prices import devig
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.files import read_json

ZGZCW_URL = "https://cp.zgzcw.com/lottery/zcplayvs.action?lotteryId=13&issue={issue}"
FACES = ("3", "1", "0")
# zgzcw 的写法（2026-10-07 回填 26035–26135 全量核对）：国际友谊 / 世欧预 / 世界杯附 等。
NATIONAL = frozenset({"友谊赛", "国际友谊", "国际赛", "欧国联", "世预赛", "世欧预", "欧预赛",
                      "亚预赛", "世界杯", "世界杯附", "欧洲杯", "亚洲杯", "美洲杯", "非洲杯",
                      "金杯赛", "亚运男足", "亚运女足"})
TOP5 = frozenset({"英超", "西甲", "德甲", "意甲", "法甲"})

Fetcher = Callable[[str], dict]


@dataclass(frozen=True)
class CrowdMatch:
    no: int
    league: str
    home: str
    away: str
    p: dict[str, float]          # {"3","1","0"} 去水市场概率，和为 1
    asian: str = ""
    # Polymarket 关注度（2026-10-09）：成交量（千美元）与本期名次；没上 Polymarket＝None
    pm_volume_k: float | None = None
    pm_rank: int | None = None

    @property
    def league_group(self) -> str:
        return league_group(self.league)

    @property
    def fav_face(self) -> str:
        return max(FACES, key=lambda f: self.p[f])


def league_group(league: str) -> str:
    """联赛名 → national / top5 / other（人群模型与规则赛同一口径，唯一一处）。"""
    if league in NATIONAL:
        return "national"
    return "top5" if league in TOP5 else "other"


def europe_sp(row: dict) -> tuple[float, float, float] | None:
    """zgzcw 一行的 `europeSp`（主 平 客三个欧赔，空格分隔）；缺/坏 → None。唯一一处解析。"""
    try:
        h, d, a = (float(x) for x in str(row.get("europeSp") or "").split())
    except ValueError:
        return None
    return h, d, a


def parse_zgzcw(doc: dict) -> list[CrowdMatch]:
    """`matchInfo` 顺序即场号；`europeSp` 缺/坏的场跳过（场号不顺延）。"""
    out = []
    for no, m in enumerate(doc.get("matchInfo") or [], start=1):
        sp = europe_sp(m)
        if sp is None:
            continue
        fair = devig(dict(zip(FACES, sp, strict=True)))
        if len(fair) != 3:  # 有面赔率 ≤0：devig 会丢掉那一面，这场不可用
            continue
        # zgzcw 两字联赛名常带全角空格（「德　甲」），去掉一切空白后再归组。
        out.append(CrowdMatch(no=no, league="".join(str(m.get("leageName") or "").split()),
                              home=str(m.get("hostName") or ""), away=str(m.get("guestName") or ""),
                              p=fair, asian=str(m.get("yapan") or "")))
    return out


def board_path(zdir: Path, issue: str) -> Path:
    return Path(zdir) / f"{issue}-zgzcw.json"


def _default_fetcher(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA,
                                               "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 —— 固定 https 源
        return json.loads(resp.read().decode("utf-8"))


def fetch_issue(zdir: Path, issue: str, *, fetcher: Fetcher | None = None,
                now: datetime | None = None) -> Path:
    """拉一次快照追加到 `<期>-zgzcw.json`；无可用对阵时 ValueError、不写文件。"""
    url = ZGZCW_URL.format(issue=issue)
    raw = (fetcher or _default_fetcher)(url)
    if not parse_zgzcw(raw):
        raise ValueError(f"zgzcw {issue} 无可用对阵（matchInfo 空或 europeSp 全缺）")
    path = board_path(zdir, issue)
    doc = (json.loads(path.read_text("utf-8")) if path.exists()
           else {"issue": issue, "source": url, "snapshots": []})
    at = (now or datetime.now(BJ)).isoformat(timespec="seconds")
    doc["snapshots"].append({"fetched_at": at, "raw": raw})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


def last_snapshot(zdir: Path, issue: str) -> dict | None:
    """最后一张 zgzcw 快照 `{fetched_at, raw}`；无文件 / 读不了 / 无快照 → None。唯一一处取法。"""
    snaps = (read_json(board_path(zdir, issue), {}) or {}).get("snapshots") or []
    return snaps[-1] if snaps else None


def last_match_info(zdir: Path, issue: str) -> list[dict]:
    """最后一张快照的 `matchInfo` 原始行（顺序即场号）；没有 → []。"""
    return ((last_snapshot(zdir, issue) or {}).get("raw") or {}).get("matchInfo") or []


def load_board(zdir: Path, issue: str) -> tuple[str, list[CrowdMatch]] | None:
    """最后一张快照 → (fetched_at, 板面)；无文件/无快照 → None。"""
    snap = last_snapshot(zdir, issue)
    if snap is None:
        return None
    from dataclasses import replace

    from nutmeg.decision.crowd_polymarket import attention_for_issue

    attention = attention_for_issue(zdir, issue)
    board = [replace(m, pm_volume_k=attention[m.no][0], pm_rank=attention[m.no][1])
             if m.no in attention else m for m in parse_zgzcw(snap["raw"])]
    return snap["fetched_at"], board


def backfill(zdir: Path, issues: Iterable[str], *, fetcher: Fetcher | None = None,
             sleep: Callable[[float], None] = time.sleep, pause: float = 1.0) -> dict[str, str]:
    """逐期回取；已有快照跳过；单期失败只记账不中断。→ {期: ok|skip|fail: …}"""
    out: dict[str, str] = {}
    for issue in issues:
        if load_board(zdir, issue):
            out[issue] = "skip"
            continue
        try:
            fetch_issue(zdir, issue, fetcher=fetcher)
            out[issue] = "ok"
        except (OSError, ValueError) as exc:
            out[issue] = f"fail: {exc}"[:120]
        sleep(pause)
    return out
