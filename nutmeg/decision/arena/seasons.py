"""竞足竞赛赛季闸门（2026-11-17，S5.2 评审后独立先修）。

规格（`docs/superpowers/specs/2026-11-07-jingzu-competition-rsi-design.md` §5、§8）：赛季内不改
规则、不插队；季末签字后新季才开；未签字时上季阵容继续跑。此前两处漏洞：
`arena admit` 默认 S1、直接入库（赛季中途插队，且用 S1 已用过的封存段）；`freeze_day` 给
`rules/*/*.json` 全部出票、不看赛季（往 rules/S2/ 写一个文件，下一次 18:40 就出票）。

SEASONS：已开赛季 → (开赛日, 季末签字提案号)。S1 是首季（开赛前签，无提案号）。之后每加一季
必须带 Jun 签过的季末提案号（`P-xxxxxxxx`），且只能由人改本文件（代码审查）。
"""
from __future__ import annotations

import re

from nutmeg.decision.arena.ledger import arena_dir, read_jsonl

FIRST = "S1"
SEASONS: dict[str, tuple[str, str | None]] = {"S1": ("2026-11-07", None)}
_PROPOSAL = re.compile(r"^P-[0-9a-f]{8}$")


def check_registry() -> list[str]:
    """登记表自检：非首季必须带签字提案号。"""
    return [f"{s} 缺季末签字提案号" for s, (_, pid) in SEASONS.items()
            if s != FIRST and not (pid and _PROPOSAL.match(pid))]


def ticketable(season: str, day: str) -> bool:
    """该赛季的规则这一天能不能出票：赛季已登记，非首季须已开赛，且没有更晚登记的赛季已开赛
    （新季开了上季自动停；新季没开上季继续跑——规格 §8「未签字时上季阵容继续跑」）。"""
    if season not in SEASONS:
        return False
    start = SEASONS[season][0]
    if season != FIRST and day < start:
        return False
    return not any(other_start > start and other_start <= day
                   for other, (other_start, _) in SEASONS.items() if other != season)


def admission_block(data_dir, season: str) -> str | None:
    """入赛（`arena admit` / `arena init`）的拒绝理由；None＝可以写规则。"""
    start = SEASONS.get(season, (None, None))[0]
    if start is not None:
        days = sorted(row["day"] for row in read_jsonl(arena_dir(data_dir) / "days.jsonl")
                      if row.get("day", "") >= start)
        if days:
            return (f"{season} 已有冻结日（{days[0]} 起 {len(days)} 天）：赛季内不许插队，"
                    "新规则等季末签字后进下一季")
    if season != FIRST:
        return ("新季准入要等 season.py（滚动封存、sealed_used.jsonl、季末签字）；"
                "backtest.SEALED 是 S1 已用过的封存段，不能给新季用")
    return None
