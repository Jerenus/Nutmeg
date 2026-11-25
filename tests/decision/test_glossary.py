"""固定词表（第 ③ 块 ③-1）：英文研究、历史译文说明、回译三处共用一张表。"""
from __future__ import annotations

import re
from pathlib import Path

from nutmeg.decision import glossary

INSTRUCTIONS = Path(__file__).resolve().parents[2] / "experiments" / "s1-translate-instructions.md"


def _instruction_pairs() -> list[tuple[list[str], list[str]]]:
    """译文说明里 "Fixed vocabulary" 那一段 → [(中文各写法, 英文各写法)]。
    一行里用全角分号隔开若干条；`甲 / 乙 → a / b` 两边个数相同是逐个对应，
    只有一个英文是几个中文写法共用它；英文后面括号里的是解释，不是词。"""
    lines = INSTRUCTIONS.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if "Fixed vocabulary" in line)
    out = []
    for line in lines[start + 1:]:
        if not line.startswith("  - "):
            break
        for part in line[4:].split("；"):
            zh, en = part.split("→")
            en = re.sub(r"\([^)]*\)", "", en)
            out.append(([s.strip() for s in zh.split("/")], [s.strip() for s in en.split("/")]))
    return out


def test_version_is_recorded_for_sidecars():
    assert glossary.GLOSSARY_VERSION == "g1"


def test_every_pair_of_the_translate_instructions_is_in_the_table():
    pairs = _instruction_pairs()
    assert len(pairs) >= 25                                           # 说明里的表没被读丢
    table = {(zh, en) for zh, en in glossary.TERMS}
    known_zh = {zh for zh, _ in glossary.TERMS} | set(glossary.ALTERNATES)
    for zh_forms, en_forms in pairs:
        if len(zh_forms) == len(en_forms):                            # 价内 / 未价 → a / b
            for zh, en in zip(zh_forms, en_forms, strict=True):
                assert (zh, en) in table, (zh, en)
        else:                                                         # 弱方 / 冷门方 → underdog
            [en] = en_forms
            assert (zh_forms[0], en) in table, (zh_forms[0], en)      # 第一个写法是回译用的正名
            for alt in zh_forms[1:]:
                assert glossary.ALTERNATES[alt] == en, alt
        assert set(zh_forms) <= known_zh


def test_each_english_term_maps_back_to_exactly_one_chinese_word():
    english = [en for _, en in glossary.TERMS]
    assert len(english) == len(set(english))
    assert dict(glossary.TERMS)["锚方"] == "anchor side"
    assert dict(glossary.TERMS)["弱方"] == "underdog"
    assert "冷门方" not in dict(glossary.TERMS)


def test_to_zh_lines_lists_english_then_chinese_for_the_translator_prompt():
    lines = glossary.to_zh_lines().splitlines()
    assert len(lines) == len(glossary.TERMS)
    assert "anchor side → 锚方" in lines and "not priced in → 未价" in lines
    # 平常话里也出现的词带一句限定，免得译者见 over 就写「大球」
    assert "over (goals-line bet only) → 大球" in lines


def test_expected_zh_finds_the_terms_an_english_text_uses():
    text = "The Anchor Side's spine is intact; the hole at left-back is priced in."
    assert glossary.expected_zh(text) == [("anchor side", "锚方"), ("spine", "中轴"),
                                          ("hole", "洞"), ("priced in", "价内")]


def test_expected_zh_prefers_the_longest_term_and_whole_phrases():
    assert glossary.expected_zh("This is not priced in yet.") == [("not priced in", "未价")]
    assert glossary.expected_zh("A handicap win is the stance.") == [
        ("handicap win", "让胜"), ("stance", "表态")]
    assert glossary.expected_zh("Both are priced in; the other is not priced in.") == [
        ("priced in", "价内"), ("not priced in", "未价")]
    # 整词：whole 不是 hole，understand 不是 under，rotational 不是 rotation
    assert glossary.expected_zh("The whole plan is understandable and rotational.") == []
    assert glossary.expected_zh("") == []


def test_expected_zh_counts_plurals_and_skips_words_too_ordinary_to_enforce():
    assert glossary.expected_zh("Two holes; both underdogs rely on clean sheets.") == [
        ("hole", "洞"), ("underdog", "弱方"), ("clean sheet", "零封")]
    # over / under 在词表里（盘口用语），但平常话里到处都是，不拿来核对
    assert glossary.expected_zh("Over the last five matches they were under pressure.") == []


def test_expected_zh_reads_a_hyphenated_compound_as_the_same_term():
    assert glossary.expected_zh("A Handicap-win trap; the price is not-priced-in.") == [
        ("handicap win", "让胜"), ("not priced in", "未价")]
