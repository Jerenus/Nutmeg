"""研究文件的语言属性（第 ② 块 4.1）：`lang` 缺省＝中文；按语言分支的小规则。"""
import pytest

from nutmeg.decision.research_lang import cjk_share, has_cjk, lang_of, script_of
from nutmeg.decision.rubric_items import ITEMS, question_table
from nutmeg.decision.stance import validate_stance


def test_lang_of_reads_the_file_attribute_and_treats_missing_or_unknown_as_chinese():
    assert lang_of({"lang": "en"}) == "en"
    assert lang_of({"lang": "EN "}) == "en"
    assert lang_of({"lang": "zh"}) == "zh"
    assert lang_of({}) == "zh"                      # 1,181 份旧文件都没有这个字段
    assert lang_of({"lang": "fr"}) == "zh"
    assert lang_of({"lang": None}) == "zh"
    assert lang_of(None) == "zh" and lang_of("en") == "zh"


def test_cjk_share_counts_letters_only_so_urls_numbers_and_punctuation_do_not_dilute():
    assert cjk_share("") == 0.0 and cjk_share("2-1, 74.3% !!") == 0.0
    assert cjk_share("Como are clearly stronger.") == 0.0
    assert cjk_share("科莫明显更强。") == 1.0
    # 英文正文里夹一个中文队名：远低于三成
    assert cjk_share("Como (科莫) are clearly stronger than AEK Athens tonight.") < 0.10
    # 中文正文里夹几个拉丁人名：远高于三成
    assert cjk_share("科莫缺 Kean、Diao，前场轮换深度变薄，但主力中锋都在。") > 0.60


def test_has_cjk_sees_fullwidth_punctuation_as_well_as_han_characters():
    assert has_cjk("URL ｜ quote") and has_cjk("（x）") and has_cjk("锚方")
    assert not has_cjk("p∈[0,1] or null → ≤40 … ⚠️ Fàbregas ①")


def test_script_of_buckets_a_quote_by_its_dominant_letters():
    assert script_of("Kean, also sidelined long term") == "latin"
    assert script_of("基恩长期伤停") == "cjk"
    assert script_of("ο τραυματίας Αριάγκα") == "other"      # 希腊文不算拉丁也不算中文
    assert script_of("2-1 (74%)") == "other"


def test_every_rubric_item_has_an_english_wording_without_cjk_characters():
    assert len(ITEMS) == 15
    for item in ITEMS.values():
        assert item.text_en.strip(), item.id
        assert not has_cjk(item.text_en), item.id
        assert item.text.strip() and has_cjk(item.text), item.id      # 中文题面还在


def test_english_question_table_keeps_ids_types_and_options_and_drops_all_cjk():
    zh, en = question_table().splitlines(), question_table(lang="en").splitlines()
    assert len(zh) == len(en) == 15
    for zh_line, en_line, item in zip(zh, en, ITEMS.values(), strict=True):
        head = f"- {item.id} [{item.phase}/{item.type}]"
        assert zh_line.startswith(head) and en_line.startswith(head)
        assert "/".join(item.options) in en_line
        assert item.text_en in en_line and not has_cjk(en_line)
        assert ("source_tier" in en_line) == item.source_required


def test_question_table_rejects_an_unknown_language():
    with pytest.raises(ValueError):
        question_table(lang="fr")


def _stance(falsifier: str) -> dict:
    return {"face": "3", "structure": "single", "cover": None, "confidence": 3,
            "falsifier": falsifier, "why_not_market": "none", "tilt": None,
            "alt_face": "1", "market_read": "agree"}


def test_english_falsifier_needs_five_words_while_chinese_keeps_eight_characters():
    # 英文：四个词不够（哪怕字符数早过了 8），五个词够
    _, issues = validate_stance(_stance("Como fail to win"), confidence=3,
                                death_three_proofs={}, lang="en")
    assert [i.field for i in issues] == ["falsifier"] and "5" in issues[0].message
    _, issues = validate_stance(_stance("Void if Como fail to win in 90 minutes"),
                                confidence=3, death_three_proofs={}, lang="en")
    assert issues == []
    # 中文：照旧按 8 个字符，不传语言就是中文
    _, issues = validate_stance(_stance("科莫九十分钟没赢即作废"), confidence=3,
                                death_three_proofs={})
    assert issues == []
    _, issues = validate_stance(_stance("没赢作废"), confidence=3, death_three_proofs={})
    assert [i.field for i in issues] == ["falsifier"] and "8 字" in issues[0].message
    # 同一句四词英文在中文规则下是过的（12 个字符以上）——规则确实按语言分开了
    _, issues = validate_stance(_stance("Como fail to win"), confidence=3,
                                death_three_proofs={}, lang="zh")
    assert issues == []


# —— 开关 NUTMEG_RESEARCH_LANG ————————————————————————————————————

def test_research_lang_setting_defaults_to_chinese_and_only_allows_zh_or_en(monkeypatch):
    from nutmeg.config.settings import AppSettings

    monkeypatch.delenv("NUTMEG_RESEARCH_LANG", raising=False)
    assert AppSettings(_env_file=None).research_lang == "zh"
    monkeypatch.setenv("NUTMEG_RESEARCH_LANG", " EN ")
    assert AppSettings(_env_file=None).research_lang == "en"
    monkeypatch.setenv("NUTMEG_RESEARCH_LANG", "")
    assert AppSettings(_env_file=None).research_lang == "zh"
    monkeypatch.setenv("NUTMEG_RESEARCH_LANG", "english")
    with pytest.raises(ValueError):
        AppSettings(_env_file=None)


def test_research_lang_is_pinned_to_chinese_in_tests_even_if_dotenv_says_english(tmp_path):
    """Jun 切换之后本机 .env 是 en；测试里环境变量（conftest 钉的 zh）胜出，结果不跟着变。"""
    from nutmeg.config.settings import AppSettings

    env = tmp_path / ".env"
    env.write_text("NUTMEG_RESEARCH_LANG=en\n", "utf-8")
    assert AppSettings(_env_file=env).research_lang == "zh"


def test_env_example_lists_the_switch_with_its_default():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / ".env.example").read_text("utf-8")
    assert "\nNUTMEG_RESEARCH_LANG=zh\n" in text
