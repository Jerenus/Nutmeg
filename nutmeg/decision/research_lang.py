"""研究文件的语言属性（第 ② 块，设计 2026-11-25-research-english-design 4.1）。

研究文件顶层 `lang` 是 `"en"` 或 `"zh"`；没有这个字段的旧文件一律按 `zh`。凡是按语言分支的地方
都从 `lang_of` 取，不各自读字段。本模块只认字、不调模型、不读盘。
"""
from __future__ import annotations

import re
import unicodedata

LANGS = ("zh", "en")
DEFAULT_LANG = "zh"
CJK_SHARE_MAX = 0.30
"""英文研究的 `summary` 里中日韩字母占比的上限：超过就是「英文那一轮用中文答了」。
英文正文里夹中文队名、引一句中文原话远到不了三成；中文正文夹拉丁人名也远在三成以上。"""

_CJK_LETTER = re.compile(
    "[\u3040-\u30ff\u3100-\u312f\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff"
    "\U00020000-\U0003134f]"
)
# 再加中日韩标点与全角符号（「，。：（）｜」之类）：查「这段英文里还有没有中文痕迹」用
_CJK_ANY = re.compile(
    "[\u2e80-\u2fdf\u3000-\u303f\u3040-\u30ff\u3100-\u312f\u3400-\u4dbf\u4e00-\u9fff"
    "\uac00-\ud7af\uf900-\ufaff\ufe30-\ufe4f\uff00-\uffef\U00020000-\U0003134f]"
)


def check_lang(lang: str) -> str:
    """提示词、简报、校验的语言参数只许 `zh` / `en`；别的值当场报错，不静默退回中文。"""
    if lang not in LANGS:
        raise ValueError(f"研究语言只许 zh / en，实得 {lang!r}")
    return lang


def lang_of(research: object) -> str:
    """这份研究是用哪种语言写的：`"en"` 或 `"zh"`；缺字段、认不得的值、不是对象 → `"zh"`。"""
    if not isinstance(research, dict):
        return DEFAULT_LANG
    value = str(research.get("lang") or "").strip().lower()
    return value if value == "en" else DEFAULT_LANG


def has_cjk(text: object) -> bool:
    """有没有中日韩文字或全角标点。"""
    return bool(_CJK_ANY.search(str(text or "")))


def _letters(text: object) -> list[str]:
    return [ch for ch in str(text or "") if ch.isalpha()]


def cjk_share(text: object) -> float:
    """字母里中日韩文字占几成（数字、标点、空白、网址里的符号都不算字母）；没有字母 → 0。"""
    letters = _letters(text)
    if not letters:
        return 0.0
    return sum(1 for ch in letters if _CJK_LETTER.match(ch)) / len(letters)


def script_of(text: object) -> str:
    """一句话主要是哪种文字：`latin` / `cjk` / `other`（希腊文、西里尔文、阿拉伯文…，或没有字母）。
    过半才算；对照报告用它数引文原句的语言分布。"""
    letters = _letters(text)
    if not letters:
        return "other"
    cjk = sum(1 for ch in letters if _CJK_LETTER.match(ch))
    latin = sum(1 for ch in letters if unicodedata.name(ch, "").startswith("LATIN"))
    if cjk * 2 > len(letters):
        return "cjk"
    if latin * 2 > len(letters):
        return "latin"
    return "other"


def word_count(text: object) -> int:
    """按空白分的词数（英文长度下限用）。"""
    return len(str(text or "").split())
