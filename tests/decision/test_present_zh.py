"""展现层译回中文（第 ③ 块 ③-1）：英文研究的自由文字译一次存旁车，显示时按原文指纹查。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from nutmeg.decision import present_zh as pz
from nutmeg.decision import rubric_reader

URL = "https://example.com/news/como-team-news-d117a1"
RESEARCH = {
    "name": "科莫 vs 雅典AEK", "lang": "en", "model": "opus",
    "names_en": {"home": "Como", "away": "AEK Athens", "league": "UEFA Champions League"},
    "captured_at": "2026-11-23T21:33:12+08:00",
    "summary": "Premise correction: AEK Athens sit 29th. Como won 7 of their last 8.",
    "anchor_side": "home", "anchor_integrity": "pass", "confidence": 3,
    "hole_location": {"unit": "none", "side": "home", "priced_in": True,
                      "detail": "Como are without Kean; the spine is intact."},
    "death_three_proofs": {"home": {"proof_count": "0/3", "verdict": "alive",
                                    "detail": "Como have a full scoring mechanism."}},
    "schedule": {"kickoff_local": "2026-11-24T21:00:00+01:00", "referee": "Daniel Siebert",
                 "venue": "Stadio Giuseppe Sinigaglia, Como",
                 "home_prev": "2026-11-21 Serie A, Como 2-0 Cagliari (3 days of rest)"},
    "market_snapshot": {"fair_home": 0.743, "source": "the board at 13:30",
                        "opening_to_current_move": "unconfirmed"},
    "stance": {"face": "3", "structure": "single", "why_not_market": "none",
               "market_read": "agree",
               "falsifier": "Void if Como fail to win inside 90 minutes."},
    "strength_balance": {
        "verdict": "home_clear",
        "home_state": f"Como are in form: 7 wins in 8. Sources: {URL} ｜ Kean, also sidelined",
        "underdog_path": {"side": "away", "strength": "weak",
                          "routes": ["set-piece headers", "low block for a draw"]},
        "events": [{"event": "Kean out for months with a leg injury", "side": "home",
                    "direction": "down", "grade": "moderate", "priced_in": True,
                    "source": f"{URL} ｜ Kean, also sidelined long term"}]},
    "rubric": {"version": "r3", "items": {
        "F_absence_home": {"answer": "yes", "p": 0.95, "source_tier": "press",
                           "source": f"{URL} ｜ Kean, also sidelined long term",
                           "captured_at": "2026-11-23T21:33:12+08:00",
                           "note": "Kean is out for months; Douvikas leads the line."},
        "S_dead_face": {"answer": "none", "p": 1.0, "source": "", "note": ""}}},
    "precedents": [["0", "2026-03-20 Como lost 2-4 at home to Cagliari", "none"]],
    "premise_corrections": [{
        "subject": "gre-aek", "subject_type": "team", "field": "league_position_2026_11_20",
        "given": "ranked 15th overall", "correct": "29th after matchday 4, on 3 points",
        "evidence": f"the league table at {URL}", "as_of": "2026-11-20"}],
    "stop_rule": {"reason": "coverage", "counter_note": "Searched for Como team news."},
    "coverage": {"counter_note": "Searched for Como team news.", "stop_reason": "coverage"},
    "sources_consulted": [{"url": URL, "site": "example.com", "used_for": ["home_state"],
                           "fetched_at": "2026-11-23T13:30:00+08:00"}],
    "evidence_sources": {"urls": [URL], "quotes": {"rows": [
        {"url": URL, "quote": "Kean, also sidelined long term", "state": "found"}]}},
    "rubric_notes": ["rubric item coerced to abstain"],
    "stance_notes": ["why_not_market structure to none"],
    "rubric_missing": False,
}
PROSE = [
    "Como have a full scoring mechanism.",
    "Como are without Kean; the spine is intact.",
    "2026-03-20 Como lost 2-4 at home to Cagliari",
    "29th after matchday 4, on 3 points",
    "ranked 15th overall",
    "Kean is out for months; Douvikas leads the line.",
    "2026-11-21 Serie A, Como 2-0 Cagliari (3 days of rest)",
    "Void if Como fail to win inside 90 minutes.",
    "Searched for Como team news.",
    "Kean out for months with a leg injury",
    f"Como are in form: 7 wins in 8. Sources: {URL} ｜ Kean, also sidelined",
    "set-piece headers",
    "low block for a draw",
    "Premise correction: AEK Athens sit 29th. Como won 7 of their last 8.",
]


# ── 指纹与旁车路径 ──────────────────────────────────────────────────────────

def test_fingerprint_ignores_surrounding_space_and_unicode_composition():
    composed, decomposed = "Jovi\u0107 is fit", "Jovic\u0301 is fit"
    assert pz.fingerprint(composed) == pz.fingerprint(f"  {decomposed}\n")
    assert pz.fingerprint(composed) != pz.fingerprint("Jovic is fit")
    assert len(pz.fingerprint(composed)) == 16
    assert int(pz.fingerprint(composed), 16) >= 0


def test_src_sha_follows_content_and_order():
    assert pz.src_sha(["a b", "c d"]) == pz.src_sha(["a b ", "c d"])
    assert pz.src_sha(["a b", "c d"]) != pz.src_sha(["c d", "a b"])
    assert pz.src_sha(["a b", "c d"]) != pz.src_sha(["a b", "c e"])


def test_sidecar_sits_next_to_the_research_and_is_never_taken_for_research(tmp_path):
    day = tmp_path / "jczq" / "daily" / "2026-11-24"
    zucai = tmp_path / "zucai"
    day.mkdir(parents=True)
    zucai.mkdir()
    jczq, issue = day / "research-周二006.json", zucai / "26170-research-m3.json"
    assert pz.sidecar_path(jczq) == day / "zh-周二006.json"
    assert pz.sidecar_path(issue) == zucai / "26170-zh-m3.json"
    for path in (jczq, issue, pz.sidecar_path(jczq), pz.sidecar_path(issue)):
        path.write_text("{}", encoding="utf-8")
    assert not rubric_reader.is_research_file(pz.sidecar_path(jczq))
    assert not rubric_reader.is_research_file(pz.sidecar_path(issue))
    assert rubric_reader.research_files(tmp_path, day="2026-11-24") == [jczq]
    assert rubric_reader.research_files(tmp_path, issue="26170") == [issue]


# ── 哪些串要译 ──────────────────────────────────────────────────────────────

def test_prose_strings_are_the_free_text_a_person_reads_in_a_stable_order():
    assert pz.prose_strings(RESEARCH) == PROSE
    shuffled = dict(reversed(list(RESEARCH.items())))
    assert pz.prose_strings(shuffled) == PROSE                       # 不随键的书写顺序变


def test_prose_strings_leave_out_enums_citations_names_and_bookkeeping():
    got = pz.prose_strings(RESEARCH)
    joined = "\n".join(got)
    for enum in ("home_clear", "pass", "weak", "alive", "coverage", "press", "agree", "single",
                 "unconfirmed", "league_position_2026_11_20", "gre-aek", "0/3", "r3"):
        assert enum not in got, enum
    assert not any(s.startswith("http") for s in got)                 # 整串是引文的不译
    assert "sidelined long term" not in joined and "league table" not in joined
    assert "科莫" not in joined and "opus" not in joined               # name / model 不是正文
    assert "Daniel Siebert" not in got                                # 只有名字，没有要译的词
    assert "Stadio Giuseppe Sinigaglia, Como" not in got
    assert "the board at 13:30" not in got                            # source 键是出处
    assert "rubric item coerced to abstain" not in got                # 系统自己写的备注
    assert "why_not_market structure to none" not in got
    assert not any("UEFA" in s for s in got)                          # names_en 整块不译


def test_prose_strings_keep_each_sentence_once():
    assert pz.prose_strings(RESEARCH).count("Searched for Como team news.") == 1
    doc = {"summary": "Como are strong.", "stance": {"falsifier": "  Como are strong. "}}
    assert pz.prose_strings(doc) == ["Como are strong."]


def test_prose_strings_skip_text_that_is_already_chinese():
    doc = {"summary": "科莫缺 Kean、Jesús Rodríguez，但中轴完整（hhad 让球 -1）。",
           "stance": {"falsifier": "Como fail to win."}}
    assert pz.prose_strings(doc) == ["Como fail to win."]


@pytest.mark.parametrize("text", [
    "", "  ", "home_clear", "2026-11-24", "74%", "3", URL, f"{URL} ｜ a quote with words",
    f"{URL} ｜ a quote; with more words", "Daniel Siebert", "AEK 8/1", "科莫主场进攻高产。",
    "科莫缺 Kean、Diao，Caqueret 存疑",
    f"Sources: {URL} ｜ Kean, also sidelined long term; {URL} ｜ back after injury",
    f"来源：{URL} ｜ την ήττα από την Ίντερ (2-0)；{URL} ｜ Kean, also sidelined long term",
    f"科莫状态火热，近 8 场 7 胜。来源：{URL} ｜ Kean, also sidelined long term",
])
def test_needs_translation_is_false_when_there_is_nothing_to_translate(text):
    assert pz.needs_translation(text) is False


@pytest.mark.parametrize("text", [
    "Como are in form.", "set-piece headers", "No precedent found", "Kean is out",
    "Como 缺 Kean, but the spine is intact and the bench is deep",
    f"Como are in form. Sources: {URL} ｜ την ήττα από την Ίντερ (2-0)",   # 正文带着引文尾巴
])
def test_needs_translation_is_true_for_english_prose(text):
    assert pz.needs_translation(text) is True


# ── 机械核对（设计稿 3.4 五项）────────────────────────────────────────────────

NAMES = {"Como": "科莫", "AEK Athens": "雅典AEK", "UEFA Champions League": "欧冠"}
EN = ("Como are without Kean and Douvikas is a doubt, but the spine is intact; "
      "AEK Athens sit 29th on 3 points and lost 2-3 on 2026-11-04.")
ZH = "科莫缺 Kean，Douvikas 出战存疑，但中轴完整；雅典AEK 以 3 分排第 29，2026-11-04 以 2-3 告负。"


def test_check_passes_a_faithful_translation():
    assert pz.check(EN, ZH, names=NAMES) == []
    assert pz.check("Kean is out", "Kean 缺阵") == []


@pytest.mark.parametrize("chinese", ["", "   ", None, 3])
def test_check_reports_a_missing_translation(chinese):
    assert pz.check(EN, chinese, names=NAMES) == ["empty"]


def test_check_reports_text_that_was_copied_back_or_left_half_in_english():
    assert "not_chinese" in pz.check(EN, EN, names=NAMES)
    half = "科莫缺 Kean and Douvikas is a doubt, but the spine is intact; 雅典AEK 以 3 分排第 29"
    assert "not_chinese" in pz.check(EN, half, names=NAMES)
    assert "not_chinese" in pz.check("Kean is out", "Kean")           # 一个汉字都没有


def test_check_wants_every_number_score_date_and_percent_kept():
    english = "Odds imply 57% for a 2-1 win on 2026-11-24; 2 goals in 12 games, xG 1.85."
    good = "赔率隐含 57%，2026-11-24 以 2-1 取胜；12 场进 2 球，xG 1.85。"
    assert pz.check(english, good) == []
    assert pz.check(english, good.replace("57%", "一半以上")) == ["number_missing:57%"]
    assert pz.check(english, good.replace("2-1", "一球")) == ["number_missing:2-1"]
    assert pz.check(english, good.replace("1.85", "接近两个")) == ["number_missing:1.85"]
    # 12 里的 2 不算数：单独的 2 丢了要报
    assert pz.check("They scored 2 goals in 12 games.", "他们 12 场都有进球。") == [
        "number_missing:2"]


def test_check_accepts_a_count_folded_into_a_fraction_or_a_range():
    """中文常把「6 场丢 15 球」写成 15/6、把「第 17 到 18」写成 17-18——数还在，不算丢。"""
    english = "They conceded 15 in 6 matches and sit 17th-18th."
    assert pz.check(english, "6 场丢 15 球，排第 17-18。") == []
    assert pz.check(english, "本季失 15/6 场，排第 17-18。") == []
    assert pz.check(english, "本季失 15/8 场，排第 17-18。") == ["number_missing:6"]


def test_check_accepts_a_date_written_the_chinese_way_without_leading_zeros():
    assert pz.check("Unbeaten away since 2026-03-01.", "自 2026年3月1日起客场不败。") == []
    assert pz.check("Unbeaten away since 2026-03-01.", "自 2026年3月起客场不败。") == [
        "number_missing:2026-03-01"]


def test_check_does_not_treat_the_digit_in_a_label_as_a_number():
    # J2、R32、U21 这类标签里的数字不是数量；标签译成「日乙」「32 强」都行
    assert pz.check("They are fourth in J2 after the R32 exit.", "日乙第四，上一轮出局后。") == []


def test_check_leaves_identifiers_and_quoted_foreign_words_out_of_the_language_test():
    english = ("osasuna_box_defence_admitted: Ramis admits 'llevamos dos semanas sin estar bien "
               "en la defensa'; 8 conceded in 5 rounds")
    chinese = ("osasuna_box_defence_admitted：Ramis 自认「llevamos dos semanas sin estar bien "
               "en la defensa」；5 轮丢 8 球")
    assert pz.check(english, chinese) == []
    assert pz.needs_translation("atletico_late_breakthrough_away：9/13 客场 3-0 皇家社会") is False
    assert pz.needs_translation("budimir_single_point_of_failure") is False
    assert pz.zh_share("双方新帅首秀（coach_debut 对称）") == 1.0
    # 出处写成站名（golazo.ro）不是没译的英文
    english = "Hagi spoke publicly about his future after the thrashing (golazo.ro, ziare.com)"
    assert pz.check(english, "惨败后哈吉公开谈去留（来源：golazo.ro、ziare.com）") == []


def test_check_accepts_a_citation_whose_brackets_were_made_full_width():
    english = f"Zhu is suspended ({URL} ｜ back line must be rebuilt); the coach will rotate."
    chinese = f"Zhu 停赛（{URL} ｜ back line must be rebuilt）；主帅会轮换。"
    assert pz.check(english, chinese) == []
    assert pz.check(english, chinese.replace("back line must be rebuilt", "后防要重组")) == [
        "quote_changed"]


def test_check_accepts_the_usual_chinese_ways_of_writing_the_same_number():
    english = "Odds imply 57% for a 2-1 win on 2026-11-24; 2 goals in 12 games."
    assert pz.check(english, "赔率隐含 57％，2026年11月24日以 2:1 取胜；12 场进两球。") == []
    assert pz.check("Capacity is 13,602 and they sit 1st.", "容量 13602，排名第一。") == []
    assert pz.check("They are 4th.", "他们排第 14。") == ["number_missing:4"]


def test_check_does_not_count_number_words_or_digits_inside_glossary_terms():
    english = "Two wins from five; the 1X2 market agrees."
    assert pz.check(english, "五场两胜；胜平负市场同意。") == []


def test_check_wants_urls_and_quoted_evidence_untouched():
    english = f"Como are in form, see {URL} for more. Sources: {URL} ｜ Kean, also sidelined"
    good = f"科莫状态正好，详见 {URL}。来源：{URL} ｜ Kean, also sidelined"
    assert pz.check(english, good) == []
    assert pz.check(english, good.replace("Kean, also sidelined", "Kean 也长期缺阵")) == [
        "quote_changed"]
    assert pz.check("Como are in form, see " + URL, "科莫状态正好，详见官网") == ["url_missing"]


def test_check_ignores_the_wording_inside_quoted_evidence():
    """引文原句里的数字、英文小写词、词表词都不算正文——它本来就该原样留着。"""
    english = (f"Como are in good form. Sources: {URL} ｜ the underdog lost 9 of 10 and the "
               "favourite kept a clean sheet in every one of those matches at home")
    chinese = ("科莫状态很好。来源：" + english.split("Sources: ")[1])
    assert pz.check(english, chinese) == []


def test_check_wants_team_names_replaced_from_the_names_table():
    assert pz.check(EN, ZH.replace("科莫", "Como"), names=NAMES) == ["name_not_replaced:Como"]
    assert pz.check(EN, ZH.replace("雅典AEK", "AEK"), names=NAMES) == [
        "name_not_replaced:AEK Athens"]
    assert pz.check("Comoros are not Como's rivals.", "科摩罗不是科莫的对手。",
                    names={"Como": "科莫"}) == []


def test_check_skips_the_name_checks_when_no_names_table_is_given():
    """没有名字表就分不清句中大写的词是队名（该换成中文）还是人名（该原样留着），这一项不查。"""
    assert pz.check(EN, ZH) == []
    assert pz.check(EN, ZH.replace("Kean", "基恩"), names={}) == []
    assert pz.check(EN, ZH.replace("Kean", "基恩"), names=NAMES) == ["latin_name_lost:Kean"]


def test_check_wants_player_names_kept_in_latin_script():
    assert pz.check(EN, ZH.replace("Douvikas", "杜维卡斯"), names=NAMES) == [
        "latin_name_lost:Douvikas"]
    assert pz.check(EN, ZH.replace("Kean", "基恩"), names=NAMES) == ["latin_name_lost:Kean"]


def test_check_of_latin_names_is_conservative():
    # 句首的词（可能只是普通词）、全大写缩写、月份星期、词表里的专名都不要求原样出现
    english = ("Kean is out. On Sunday in November the VAR room and the Zucai pool both "
               "said so: Renjiu players noticed it.")
    chinese = "基恩缺阵。11 月的周日，视频裁判室和足彩奖池都这么说：任九玩家注意到了。"
    assert pz.check(english, chinese) == []


def test_check_wants_glossary_terms_translated_by_the_table():
    english = "The underdog has a real path; the hole at left-back is not priced in."
    assert pz.check(english, "弱方有真实路径；左后卫的洞未价。") == []
    assert pz.check(english, "冷门方有真实路径；左后卫的漏洞尚未计入价格。") == [
        "term:underdog→弱方", "term:not priced in→未价"]


def test_check_flags_a_translation_far_too_short_or_too_long():
    english = ("The home side press high and win the ball early, while the away side sit "
               "deep and wait for set pieces because their midfield cannot keep the ball "
               "under pressure.")
    faithful = "主队高位逼抢、早早断球，客队深度回收等定位球，因为中场在压迫下拿不住球。"
    assert pz.check(english, faithful) == []
    assert pz.check(english, "主队压迫，客队回收。") == ["length_ratio"]
    assert pz.check(english, "主队客队" + "很长的话" * 60) == ["length_ratio"]
    assert pz.check("Kean is out", "Kean 缺阵") == []                  # 短串不查长度比


# ── 译一份研究、写旁车 ──────────────────────────────────────────────────────

SMALL = {
    "name": "科莫 vs 雅典AEK", "lang": "en", "captured_at": "2026-11-23T21:33:12+08:00",
    "summary": "Como won 7 of their last 8 and the spine is intact.",
    "stance": {"face": "3", "structure": "single",
               "falsifier": "Void if Como fail to win inside 90 minutes."},
    "strength_balance": {"verdict": "home_clear",
                         "underdog_path": {"strength": "weak", "routes": ["set-piece headers"]},
                         "events": [{"event": "Kean out for months", "side": "home",
                                     "source": f"{URL} ｜ Kean, also sidelined long term"}]},
}
TABLE = {
    "Como won 7 of their last 8 and the spine is intact.": "科莫近 8 场赢了 7 场，中轴完整。",
    "Void if Como fail to win inside 90 minutes.": "科莫 90 分钟内没赢即作废。",
    "set-piece headers": "定位球头球",
    "Kean out for months": "Kean 缺阵数月",
}
NAMES_SMALL = {"Como": "科莫"}


def _write(path: Path, doc: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def _translator(table=None, calls=None, code=0, wrap="{}"):
    """假译者：照表译；`calls` 收下每次调用的（提示词, 输入项）。"""
    table = TABLE if table is None else table

    def claude(prompt: str, stdin: str) -> tuple[int, str]:
        items = json.loads(stdin)
        if calls is not None:
            calls.append((prompt, items))
        answer = {item["k"]: table[item["en"]] for item in items if item["en"] in table}
        return code, wrap.replace("{}", json.dumps(answer, ensure_ascii=False))

    return claude


def _research(tmp_path, doc=None, name="research-周二006.json") -> Path:
    return _write(tmp_path / "jczq" / "daily" / "2026-11-24" / name, SMALL if doc is None else doc)


def test_build_prompt_carries_the_glossary_the_names_table_and_the_rules():
    prompt = pz.build_prompt({"Como": "科莫", "AEK Athens": "雅典AEK"})
    assert "Simplified Chinese" in prompt
    assert "anchor side → 锚方" in prompt and "not priced in → 未价" in prompt
    assert "Como → 科莫" in prompt and "AEK Athens → 雅典AEK" in prompt
    for kept in ("q2", "hhad", "F14", "r3", "URL", "｜", "JSON"):
        assert kept in prompt, kept
    assert "€17m" in prompt                                           # 数量级不许换算成「万」
    assert "(no names given)" in pz.build_prompt(None)
    assert "Como → 科莫" not in pz.build_prompt(None)


def test_build_stdin_numbers_the_strings_and_passes_earlier_problems_along():
    assert json.loads(pz.build_stdin(["a b", "Jović is fit"])) == [
        {"k": "0", "en": "a b"}, {"k": "1", "en": "Jović is fit"}]
    assert "Jović" in pz.build_stdin(["Jović is fit"])                # 不转义成 \u
    assert json.loads(pz.build_stdin(["a b"], problems=[["term:underdog→弱方"]])) == [
        {"k": "0", "en": "a b", "problems": ["term:underdog→弱方"]}]


def test_translate_file_writes_a_sidecar_keyed_by_fingerprint_in_one_call(tmp_path):
    from datetime import datetime

    from nutmeg.decision import glossary
    from nutmeg.decision.bj_time import BJ

    path = _research(tmp_path)
    before = path.read_bytes()
    calls: list = []
    doc = pz.translate_file(path, claude=_translator(calls=calls), names=NAMES_SMALL,
                            now=datetime(2026, 11, 24, 12, 30, tzinfo=BJ))

    assert len(calls) == 1
    prompt, items = calls[0]
    assert "Como → 科莫" in prompt
    assert [item["en"] for item in items] == pz.prose_strings(SMALL)
    assert path.read_bytes() == before                                # 研究原件一个字不动
    target = tmp_path / "jczq" / "daily" / "2026-11-24" / "zh-周二006.json"
    assert json.loads(target.read_text(encoding="utf-8")) == doc
    assert "科莫" in target.read_text(encoding="utf-8")                # 不转义、可直接读
    assert doc["strings"] == {pz.fingerprint(en): zh for en, zh in TABLE.items()}
    assert doc["src_sha"] == pz.src_sha(pz.prose_strings(SMALL))
    assert doc["glossary"] == glossary.GLOSSARY_VERSION
    assert doc["at"] == "2026-11-24T12:30:00+08:00"
    assert isinstance(doc["model"], str) and doc["model"]
    assert doc["untranslated"] == [] and doc["problems"] == {}
    assert doc["checks"] == {"total": 4, "retried": 0, "failed": 0}


@pytest.mark.parametrize("lang", [None, "zh", "EN"])
def test_translate_file_does_nothing_for_research_that_is_not_english(tmp_path, lang):
    doc = {k: v for k, v in SMALL.items() if k != "lang"} | ({"lang": lang} if lang else {})
    path = _research(tmp_path, doc)
    assert pz.translate_file(path, claude=lambda p, s: pytest.fail("中文研究不该调译者")) is None
    assert not pz.sidecar_path(path).exists()


def test_translate_file_skips_a_current_sidecar_and_redoes_a_stale_one(tmp_path, monkeypatch):
    from nutmeg.decision import glossary

    path = _research(tmp_path)
    calls: list = []
    claude = _translator(calls=calls)
    assert pz.translate_file(path, claude=claude, names=NAMES_SMALL) is not None
    assert pz.translate_file(path, claude=claude, names=NAMES_SMALL) is None   # 同一份不译第二次
    assert len(calls) == 1
    assert pz.translate_file(path, claude=claude, names=NAMES_SMALL, force=True) is not None
    assert len(calls) == 2

    changed = json.loads(json.dumps(SMALL))                           # 研究改了一句 → 重译
    changed["stance"]["falsifier"] = "Kean out for months"
    _research(tmp_path, changed)
    assert pz.translate_file(path, claude=claude, names=NAMES_SMALL) is not None
    assert len(calls) == 3

    monkeypatch.setattr(glossary, "GLOSSARY_VERSION", "g2")           # 词表升版 → 重译
    assert pz.translate_file(path, claude=claude, names=NAMES_SMALL)["glossary"] == "g2"
    assert len(calls) == 4


def test_translate_file_retries_only_the_failed_strings_once(tmp_path):
    path = _research(tmp_path)
    summary = "Como won 7 of their last 8 and the spine is intact."
    bad = {**TABLE, summary: "科莫近 8 场赢了大半，中轴完整。",          # 丢了一个数
           "set-piece headers": "set-piece headers"}                  # 原样抄回
    calls: list = []
    first = _translator(table=bad, calls=calls)
    second = _translator(table={**TABLE, "set-piece headers": "set-piece headers"}, calls=calls)

    def claude(prompt, stdin):
        return (first if not calls else second)(prompt, stdin)

    doc = pz.translate_file(path, claude=claude, names=NAMES_SMALL)

    assert len(calls) == 2
    retry = calls[1][1]
    assert [item["k"] for item in retry] == ["0", "1"]
    assert {item["en"]: item["problems"] for item in retry} == {
        summary: ["number_missing:7"], "set-piece headers": ["not_chinese"]}
    headers = pz.fingerprint("set-piece headers")
    assert doc["strings"][pz.fingerprint(summary)] == TABLE[summary]  # 重译过了 → 入旁车
    assert headers not in doc["strings"]                              # 仍不过 → 不入旁车
    assert doc["untranslated"] == [headers]
    assert doc["problems"] == {headers: ["not_chinese"]}
    assert doc["checks"] == {"total": 4, "retried": 2, "failed": 1}
    assert len(doc["strings"]) == 3


def test_translate_file_treats_a_string_the_translator_left_out_as_failed(tmp_path):
    path = _research(tmp_path)
    partial = {k: v for k, v in TABLE.items() if k != "set-piece headers"}
    doc = pz.translate_file(path, claude=_translator(table=partial), names=NAMES_SMALL)
    assert doc["problems"] == {pz.fingerprint("set-piece headers"): ["empty"]}
    assert doc["checks"] == {"total": 4, "retried": 1, "failed": 1}


def test_translate_file_reads_the_first_json_object_out_of_a_chatty_answer(tmp_path):
    path = _research(tmp_path)
    wrap = "Here you go:\n```json\n{}\n```\nDone."
    doc = pz.translate_file(path, claude=_translator(wrap=wrap), names=NAMES_SMALL)
    assert doc["checks"] == {"total": 4, "retried": 0, "failed": 0}


@pytest.mark.parametrize("claude", [
    _translator(code=1), lambda p, s: (0, "sorry, I cannot"), lambda p, s: (0, "[1, 2]"),
    lambda p, s: (0, '{"0": "科莫'),
])
def test_translate_file_raises_and_writes_nothing_when_the_translator_fails(tmp_path, claude):
    path = _research(tmp_path)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        pz.translate_file(path, claude=claude, names=NAMES_SMALL)
    assert not pz.sidecar_path(path).exists()
    assert path.read_bytes() == before


def test_translate_file_writes_nothing_when_the_retry_call_fails(tmp_path):
    path = _research(tmp_path)
    calls: list = []
    first = _translator(table={**TABLE, "set-piece headers": "x"}, calls=calls)

    def claude(prompt, stdin):
        return first(prompt, stdin) if not calls else (1, "")

    with pytest.raises(ValueError):
        pz.translate_file(path, claude=claude, names=NAMES_SMALL)
    assert not pz.sidecar_path(path).exists()


def test_translate_file_needs_no_call_when_there_is_nothing_to_translate(tmp_path):
    path = _research(tmp_path, {"lang": "en", "name": "甲 vs 乙", "anchor_side": "home"})
    doc = pz.translate_file(path, claude=lambda p, s: pytest.fail("没有要译的串不该调译者"))
    assert doc["strings"] == {} and doc["checks"] == {"total": 0, "retried": 0, "failed": 0}
    assert pz.sidecar_path(path).exists()


def test_translate_file_uses_the_module_translator_by_default(tmp_path, monkeypatch):
    path = _research(tmp_path)
    monkeypatch.setattr(pz, "_claude_cli", _translator())
    assert pz.translate_file(path, names=NAMES_SMALL)["checks"]["failed"] == 0


def test_status_tells_what_a_run_would_do_without_calling_anything(tmp_path):
    path = _research(tmp_path)
    assert pz.status(path) == {"lang": "en", "strings": 4, "sidecar": "missing"}
    pz.translate_file(path, claude=_translator(), names=NAMES_SMALL)
    assert pz.status(path) == {"lang": "en", "strings": 4, "sidecar": "current"}
    _research(tmp_path, {**SMALL, "summary": "Kean out for months"})
    assert pz.status(path) == {"lang": "en", "strings": 3, "sidecar": "stale"}
    old = _research(tmp_path, {"name": "甲 vs 乙", "summary": "甲更强。"},
                    name="research-周二007.json")
    assert pz.status(old) == {"lang": "zh", "strings": 0, "sidecar": "missing"}


# ── 查表与截断 ──────────────────────────────────────────────────────────────

def test_load_lookup_merges_the_sidecars_that_exist(tmp_path):
    first = _research(tmp_path)
    second = _research(tmp_path, {**SMALL, "summary": "Kean out for months"},
                       name="research-周二007.json")
    missing = tmp_path / "jczq" / "daily" / "2026-11-24" / "research-周二008.json"
    pz.translate_file(first, claude=_translator(), names=NAMES_SMALL)
    pz.translate_file(second, claude=_translator(), names=NAMES_SMALL)
    lookup = pz.load_lookup([first, second, missing])
    assert lookup[pz.fingerprint("set-piece headers")] == "定位球头球"
    assert lookup[pz.fingerprint("Kean out for months")] == "Kean 缺阵数月"
    assert len(lookup) == 4
    assert pz.load_lookup([missing]) == {} and pz.load_lookup([]) == {}


def test_load_lookup_ignores_a_sidecar_it_cannot_read(tmp_path):
    path = _research(tmp_path)
    pz.sidecar_path(path).write_text("{not json", encoding="utf-8")
    assert pz.load_lookup([path]) == {}


def test_zh_shows_the_stored_chinese_wherever_the_sentence_was_copied():
    lookup = {pz.fingerprint("Kean out for months"): "Kean 缺阵数月"}
    assert pz.zh("Kean out for months", lookup) == ("Kean 缺阵数月", True)
    assert pz.zh("  Kean out for months\n", lookup) == ("Kean 缺阵数月", True)


@pytest.mark.parametrize("text", [
    "Como are in form.",
    "Counter-attack",                 # 单个词不进译者（和枚举分不开），显示时照实标「未译」
    "Daniel Siebert",
])
def test_zh_marks_latin_text_it_has_no_chinese_for(text):
    assert pz.zh(text, {}) == (text, False)                           # 调用方标「未译」


@pytest.mark.parametrize("text", [
    "科莫状态火热，近 8 场 7 胜。", "科莫缺 Kean、Diao，Caqueret 存疑", "2-1", "74%", "",
    URL, f"{URL} ｜ Kean, also sidelined long term",                   # 引文本来就不译
    f"来源：{URL} ｜ την ήττα από την Ίντερ (2-0)",
])
def test_zh_leaves_alone_what_needs_no_translation(text):
    assert pz.zh(text, {}) == (text, True)


def test_clip_keeps_the_chinese_cut_as_it_is_today():
    text = "科莫状态火热，近 8 场 7 胜，欧冠第 4。"
    assert pz.clip(text, 6, "zh") == text[:6]
    assert pz.clip(text, 300, "zh") == text
    assert pz.clip(text, 6, None) == text[:6]                         # 没写语言的旧文件按中文


def test_clip_gives_english_three_times_the_room_and_cuts_between_words():
    text = "Como are in form and the spine is intact"
    assert pz.clip(text, 20, "en") == text                            # 40 个字符 ≤ 60
    assert pz.clip(text, 5, "en") == "Como are in…"                   # 上限 15：不切在 form 中间
    assert pz.clip(text, 4, "en") == "Como are in…"                   # 上限 12：落在空格后
    assert pz.clip(text, 8, "en") == "Como are in form and the…"      # 上限 24：正好切在词尾
    assert pz.clip("Supercalifragilistic words", 2, "en") == "Superc…"   # 没有词边界就硬切
    assert len(pz.clip(text * 5, 10, "en")) <= 31


def test_name_problems_are_recorded_as_warnings_and_do_not_block_a_translation(tmp_path):
    """名字两项只作提醒：现有的中文研究里队名、赛事名本来就有多种写法，名字表列不全
    （892 份历史研究反向核对，这两项会标出三成以上的串）。数字、引文、术语、漏译仍然拦。"""
    assert pz.blocking(["latin_name_lost:Kean", "name_not_replaced:Como"]) == []
    assert pz.blocking(["latin_name_lost:Kean", "number_missing:57%"]) == ["number_missing:57%"]
    path = tmp_path / "research-周二001.json"
    path.write_text(json.dumps({"lang": "en", "summary": EN}, ensure_ascii=False),
                    encoding="utf-8")
    said = ZH.replace("Kean", "基恩")                       # 人名被译成了中文
    calls = []

    def claude(prompt, stdin):
        calls.append(stdin)
        return 0, json.dumps({"0": said}, ensure_ascii=False)

    doc = pz.translate_file(path, claude=claude, names=NAMES)
    assert len(calls) == 1                                   # 不为名字重译
    assert doc["strings"] == {pz.fingerprint(EN): said} and doc["untranslated"] == []
    assert doc["warnings"] == {pz.fingerprint(EN): ["latin_name_lost:Kean"]}
