"""固定词表：中文术语 ↔ 英文术语（第 ②、③ 块共用，2026-11-25）。

三个地方用同一张表：英文研究的提示词（中 → 英）、历史译文说明
（`experiments/s1-translate-instructions.md` 的 "Fixed vocabulary"，本表即抄自那里）、
展现层回译（英 → 中，`present_zh`）。英文研究按表写、回译按表译，Jun 读到的术语才和中文研究一致。

改词表就升 `GLOSSARY_VERSION`：旁车里记着译它时用的版本，版本对不上的旁车会重译。
"""
from __future__ import annotations

import re

GLOSSARY_VERSION = "g1"

TERMS: tuple[tuple[str, str], ...] = (
    ("主队", "the home side"), ("客队", "the away side"),
    ("热门", "favourite"), ("弱方", "underdog"), ("翻车", "upset"),
    ("锚方", "anchor side"), ("中轴", "spine"), ("洞", "hole"),
    ("价内", "priced in"), ("未价", "not priced in"),
    ("强弱天平", "strength balance"), ("表态", "stance"), ("崩塌故事", "collapse story"),
    ("胜平负", "1X2"), ("让球", "handicap"),
    ("让胜", "handicap win"), ("让平", "handicap draw"), ("让负", "handicap loss"),
    ("大球", "over"), ("小球", "under"), ("零封", "clean sheet"), ("轮换", "rotation"),
    ("伤停", "injuries and suspensions"),
    ("体彩", "Sporttery"), ("竞彩", "Jingcai"), ("足彩", "Zucai"), ("任九", "Renjiu"),
    ("国际盘", "international odds"), ("去水", "de-vigged"), ("隐含概率", "implied probability"),
    ("未证实", "unconfirmed"), ("待确认", "to be confirmed"),
)
"""（中文, 英文）。每个英文词只对一个中文词——回译（英 → 中）用的就是这里的中文。"""

ALTERNATES = {"冷门方": "underdog", "洞位": "hole", "胜负彩": "Zucai",
              "国际欧赔": "international odds"}
"""中文的另一种写法 → 英文（只在中 → 英时用；回译一律译回 `TERMS` 里的那个写法）。"""

_HINTS = {"upset": "the favourite fails to win", "hole": "a weakness in a unit",
          "over": "goals-line bet only", "under": "goals-line bet only",
          "Sporttery": "China Sports Lottery", "Zucai": "14-match pool"}
"""给译者看的限定语（英文词 → 一句解释），只进提示词。"""

NOT_CHECKED = frozenset({"over", "under"})
"""在词表里、但平常话里到处都是的英文词：进提示词，不进机械核对（否则 "over the last five
matches" 也会被要求译出「大球」）。"""


def to_zh_lines() -> str:
    """回译提示词里的词表：一行一条 `English → 中文`。"""
    return "\n".join(f"{en} ({_HINTS[en]}) → {zh}" if en in _HINTS else f"{en} → {zh}"
                     for zh, en in TERMS)


def _pattern(en: str) -> re.Pattern[str]:
    """整词、不分大小写、允许复数 s（holes、underdogs、clean sheets）；词组中间的空格也认连字符
    （handicap-win）。"""
    body = r"[ \-]".join(re.escape(word) for word in en.split(" "))
    return re.compile(rf"(?<![A-Za-z0-9]){body}s?(?![A-Za-z0-9])", re.IGNORECASE)


_CHECKED = sorted(((en, zh, _pattern(en)) for zh, en in TERMS if en not in NOT_CHECKED),
                  key=lambda row: -len(row[0]))


def term_spans(text: str) -> list[tuple[int, int, str, str]]:
    """英文串里出现的词表词 → [(起, 止, 英文词, 中文词)]，按出现位置。长词先占位：
    "not priced in" 占住之后，里面的 "priced in" 不再另算。"""
    taken: list[tuple[int, int, str, str]] = []
    for en, zh, pattern in _CHECKED:
        for found in pattern.finditer(text or ""):
            if all(found.end() <= a or found.start() >= b for a, b, _, _ in taken):
                taken.append((found.start(), found.end(), en, zh))
    return sorted(taken)


def expected_zh(text: str) -> list[tuple[str, str]]:
    """这段英文的中文译文里必须出现的词：[(英文词, 中文词)]，按首次出现的先后，不重复。"""
    out: list[tuple[str, str]] = []
    for _, _, en, zh in term_spans(text):
        if (en, zh) not in out:
            out.append((en, zh))
    return out
