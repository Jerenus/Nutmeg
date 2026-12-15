"""深研英文提示词（第 ② 块 4.2）：契约、rubric、分析员定义、简报各一份英文版，与中文版逐段对应。"""
import re
from pathlib import Path

import pytest

from nutmeg.decision.research_lang import has_cjk
from nutmeg.decision.research_prompt import (
    RESEARCH_JSON_CONTRACT,
    render_brief,
    rubric_contract,
    system_prompt,
)
from nutmeg.decision.research_prompt_en import (
    FIXED_VOCABULARY,
    RESEARCH_JSON_CONTRACT_EN,
    RETRY_NOTE_EN,
)
from nutmeg.decision.rubric_items import ITEMS, RUBRIC_VERSION, question_table

AGENTS = Path(__file__).resolve().parents[2] / ".claude" / "agents"
_QUOTED = re.compile(r'"([^"\n]+)"')
_TICKED = re.compile(r"`([^`\n]+)`")


def _front_matter_and_body(path: Path) -> tuple[dict, str]:
    _, front, body = path.read_text(encoding="utf-8").split("---", 2)
    keys = dict(line.split(":", 1) for line in front.strip().splitlines())
    return {k.strip(): v.strip() for k, v in keys.items()}, body.strip()


def test_english_contract_keeps_every_key_and_enum_of_the_chinese_contract():
    """结构、必填键、枚举一个不改：中文契约里所有不含中文的带引号记号，英文契约里原样都在。"""
    tokens = {t for t in _QUOTED.findall(RESEARCH_JSON_CONTRACT) if not has_cjk(t)}
    assert len(tokens) > 80           # 真的抽到了键与枚举，而不是空集
    missing = sorted(t for t in tokens if f'"{t}"' not in RESEARCH_JSON_CONTRACT_EN)
    assert missing == []
    for shape in ('"unit": "attack|creation|spine|defense|goalkeeper|both|none"',
                  '"verdict": "home_clear|home_edge|even|away_edge|away_clear"',
                  '"strength": "none|weak|real|strong"', '"tilt": null',
                  '"q5_no_rotation_window": bool|null',
                  '"reason": "coverage|budget|dead_end"'):
        assert shape in RESEARCH_JSON_CONTRACT and shape in RESEARCH_JSON_CONTRACT_EN, shape


def test_english_contract_names_every_field_the_runner_requires():
    from nutmeg.decision.research_runner import _REQUIRED

    for key in _REQUIRED:
        assert f'"{key}"' in RESEARCH_JSON_CONTRACT_EN, key


def test_english_contract_requires_lang_and_names_en_and_fixes_the_sentence_conventions():
    text = RESEARCH_JSON_CONTRACT_EN
    assert '"lang": "en"' in text
    assert '"names_en": {"home": str, "away": str, "league": str}' in text
    for convention in ("Premise correction: …", "`unconfirmed`", "`No precedent found`"):
        assert convention in text, convention
    # 自由文字用英文、引文保留原文、画像可能是中文
    assert "written in English" in text and "original language" in text
    assert "may be in Chinese" in text
    # 检索不限语言；中文信息更全的题目不能少查
    for topic in ("the local language", "Chinese", "China Sports Lottery",
                  "Chinese Super League", "J-League"):
        assert topic in text, topic


def test_english_contract_carries_the_fixed_vocabulary_with_glosses_for_house_jargon():
    terms = dict(FIXED_VOCABULARY)
    for term in ("anchor side", "spine", "hole", "priced in / not priced in", "upset",
                 "strength balance", "stance", "collapse story", "unconfirmed",
                 "underdog", "de-vigged", "Zucai (14-match pool)"):
        assert term in terms, term
    for jargon in ("anchor side", "spine", "hole", "priced in / not priced in", "upset",
                   "strength balance", "stance", "collapse story"):
        assert terms[jargon].strip(), jargon            # 行话必须带一句解释
    for term, gloss in FIXED_VOCABULARY:
        assert term in RESEARCH_JSON_CONTRACT_EN, term
        assert gloss in RESEARCH_JSON_CONTRACT_EN, term
        assert not has_cjk(term + gloss), term


def _vocabulary_terms() -> set[str]:
    """提示词里那张词表拆成单个英文词：「a / b」算两条，括号里的说明不算。"""
    out = set()
    for entry, _gloss in FIXED_VOCABULARY:
        for part in entry.split(" / "):
            out.add(part.split(" (")[0].strip())
    return out


def test_the_analyst_is_told_exactly_the_english_words_the_back_translation_glossary_knows():
    """写的一侧（英文深研提示词）和读的一侧（回译词表）必须是同一批英文词：分析员用了词表外
    的说法，回译就按字面译；词表里有、提示词里没有，分析员就不知道该用它。"""
    from nutmeg.decision.glossary import TERMS

    assert _vocabulary_terms() == {en for _zh, en in TERMS}


def test_english_contract_and_retry_note_contain_no_cjk_characters():
    assert not has_cjk(RESEARCH_JSON_CONTRACT_EN)
    assert not has_cjk(RETRY_NOTE_EN)


def test_english_retry_note_keeps_the_marker_the_cli_uses_to_widen_the_turn_limit():
    from nutmeg.decision.research_runner import FIRST_MAX_TURNS, RETRY_MARKER, RETRY_NOTE

    assert RETRY_MARKER in RETRY_NOTE_EN and RETRY_MARKER in RETRY_NOTE
    assert f"{FIRST_MAX_TURNS} turns" in RETRY_NOTE_EN
    assert "at most 4 searches" in RETRY_NOTE_EN and "`unconfirmed`" in RETRY_NOTE_EN
    assert RETRY_NOTE_EN.startswith("\n\n")


def test_english_rubric_contract_carries_the_english_question_table_and_same_version():
    text = rubric_contract(lang="en")
    assert f'"version": "{RUBRIC_VERSION}"' in text
    assert question_table(lang="en") in text and question_table() not in text
    assert all(item_id in text for item_id in ITEMS)
    assert "forcibly changed to an abstention" in text
    assert not has_cjk(text)
    # 答案格式的键与中文版相同
    for key in ('"p"', '"source"', '"captured_at"', '"note"', '"answer"', '"belief"',
                '"items"'):
        assert key in rubric_contract() and key in text, key


def test_english_system_prompt_is_english_agent_body_plus_english_contract_and_rubric():
    prompt = system_prompt(lang="en")
    assert RESEARCH_JSON_CONTRACT_EN in prompt and rubric_contract(lang="en") in prompt
    assert RESEARCH_JSON_CONTRACT not in prompt
    assert "single-match deep-research analyst" in prompt
    assert "Anti-bias constraints" in prompt
    # 给 Jun 看的草稿标记只在文件里，不进发给模型的提示词
    assert "Draft for Jun" not in prompt
    assert not has_cjk(prompt)
    assert prompt.index("Anti-bias constraints") < prompt.index("## Output contract") \
        < prompt.index("Judgement rubric")


def test_prompt_functions_reject_an_unknown_language():
    leg = {"name": "A-B", "competition": "x", "kickoff_bj": "2026-11-25T04:00:00+08:00",
           "fair": {"home": 0.5, "draw": 0.3, "away": 0.2}}
    with pytest.raises(ValueError):
        system_prompt(lang="fr")
    with pytest.raises(ValueError):
        rubric_contract(lang="fr")
    with pytest.raises(ValueError):
        render_brief(code="周二006", leg=leg, profile_notes={}, lang="fr")


def test_english_analyst_definition_mirrors_the_chinese_one_section_by_section():
    zh_front, zh_body = _front_matter_and_body(AGENTS / "jczq-match-analyst.md")
    en_front, en_body = _front_matter_and_body(AGENTS / "jczq-match-analyst-en.md")
    assert list(en_front) == list(zh_front) == ["name", "description", "tools", "model"]
    assert en_front["name"] == "jczq-match-analyst-en"
    assert en_front["tools"] == zh_front["tools"] and en_front["model"] == zh_front["model"]
    assert "English" in en_front["description"]
    assert "Draft for Jun's review (2026-11-25); not used while NUTMEG_RESEARCH_LANG=zh." \
        in en_body.splitlines()[0]
    assert not has_cjk(en_body)

    def shape(body: str) -> tuple[int, int, int]:
        lines = body.splitlines()
        return (sum(line.startswith("## ") for line in lines),
                sum(line.startswith("- ") for line in lines),
                sum(bool(re.match(r"\d\. ", line)) for line in lines))

    assert shape(en_body) == shape(zh_body) == (9, 31, 4)
    # 中文正文里点到的每个字段名、旗名、枚举，英文正文里都在（契约打印命令换成英文那条）
    ticked = {t for t in _TICKED.findall(zh_body) if not has_cjk(t) and "uv run" not in t}
    assert len(ticked) > 40
    assert sorted(t for t in ticked if f"`{t}`" not in en_body) == []
    assert "research_prompt_en import RESEARCH_JSON_CONTRACT_EN" in en_body
    assert "lang='en'" in en_body


JCZQ_LEG = {"name": "科莫-雅典AEK", "competition": "欧冠",
            "kickoff_bj": "2026-11-25T04:00:00+08:00",
            "fair": {"home": 0.743, "draw": 0.154, "away": 0.103}, "hhad_line": -1}


def test_english_brief_gives_the_same_facts_in_the_same_order_with_english_labels():
    notes = {"home": "高位逼抢；主帅法布雷加斯", "away": "", "home_id": "ita-como"}
    zh = render_brief(code="周二006", leg=JCZQ_LEG, profile_notes=notes).splitlines()
    en = render_brief(code="周二006", leg=JCZQ_LEG, profile_notes=notes,
                      lang="en").splitlines()
    assert len(en) == len(zh) == 9
    assert en[0] == "# Jingcai 周二006 · 科莫-雅典AEK (欧冠)"
    assert en[1] == "Kick-off (Beijing time) 2026-11-25T04:00:00+08:00"
    assert en[2] == "De-vigged fair home/draw/away = 74.3% / 15.4% / 10.3%"
    assert en[3] == "Handicap line -1"
    # 画像原样给（库里是中文），注明可能是中文
    assert en[4].startswith("Home side profile (may be in Chinese")
    assert en[4].endswith(": 高位逼抢；主帅法布雷加斯")
    assert en[5].startswith("Away side profile (may be in Chinese") and en[5].endswith(": (none)")
    assert en[6] == "Home side store id: ita-como | Away side store id: (not in store)"
    for needed in ("verify independently", "head coach", "officially announced absences",
                   "league tier and position", "European / cup path",
                   "`Premise correction: …`", "premise_corrections", "store id above"):
        assert needed in en[7], needed
    assert en[8] == "Research this match only; reply with JSON only, as the output contract says."
    # 标签与指令里没有中文：去掉数据（对阵名、赛事、场次编号、画像）后不剩中日韩字符
    stripped = "\n".join(en)
    for data in ("周二006", "科莫-雅典AEK", "欧冠", "高位逼抢；主帅法布雷加斯"):
        stripped = stripped.replace(data, "")
    assert not has_cjk(stripped)


def test_english_brief_for_a_zucai_only_match_without_a_handicap_line():
    leg = {"name": "朗斯-里尔", "competition": "法甲", "kickoff_bj": "2026-10-10T02:45:00+08:00",
           "fair": {"home": 0.39, "draw": 0.26, "away": 0.35}}
    en = render_brief(code="足彩26136-06", leg=leg, profile_notes={}, lang="en").splitlines()
    assert en[0] == "# Zucai 26136-06 · 朗斯-里尔 (法甲)"
    assert en[3] == "Handicap line: none"
    assert en[6] == ("Home side store id: (not in store) | "
                     "Away side store id: (not in store)")


def test_both_contracts_fix_the_two_mandatory_schedule_items():
    """2026-12-15 Jun「让研究每场必答轮换和上一场」：四个键名固定，查不到写 not_found。"""
    for contract in (RESEARCH_JSON_CONTRACT, RESEARCH_JSON_CONTRACT_EN):
        for key in ("home_prev", "away_prev", "home_rotation", "away_rotation"):
            assert f'"{key}"' in contract, key
        assert '"window": "yes|no|not_found"' in contract
        assert '"kind": "league|cup|continental|national|not_found"' in contract
    # 同日 Jun「只算欧战和杯赛」：窗口与许可 q5 同一口径，联赛强强对话不算
    assert "联赛（包括强强对话）不算" in RESEARCH_JSON_CONTRACT
    assert "top-of-the-table" not in RESEARCH_JSON_CONTRACT_EN
    assert "only these two kinds count" in RESEARCH_JSON_CONTRACT_EN
