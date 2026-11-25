"""入库桥对英文研究（`lang: "en"`）的两处散文嗅探（第 ② 块 4.3）；中文路径由原测试守着。"""
from nutmeg.decision.research_intake import intake


def _leg():
    return {"name": "甲-乙", "faces": "310", "fair": {"home": 0.66, "draw": 0.20, "away": 0.14}}


def _research(**overrides):
    base = {
        "lang": "en",
        "match_no": 7,
        "anchor_integrity": "pass",
        "confidence": 4,
        "directional_flags": [],
        "nondirectional_flags": [],
        "crash_markers": [],
        "license_questions": {
            "q1_spine": True,
            "q2_route": True,
            "q3a_opponent_scores": True,
            "q3b_opponent_takes_points": False,
            "q4_no_context_flag": True,
        },
        "summary": "Como are clearly the stronger side at home.",
        "stance": {"face": "3", "structure": "single", "confidence": 4},
    }
    base.update(overrides)
    return base


def _codes(result) -> list[str]:
    return [i.code for i in result.issues]


def _mismatch(result) -> bool:
    return "license_prose_mismatch" in _codes(result)


# —— 查无先例 ————————————————————————————————————————

def test_english_no_precedent_prose_tagged_dead_is_dropped_with_the_same_warn_code():
    for desc in ("No precedent found for a 90-minute draw of this type",
                 "None found: no comparable away win against a top-five-league side",
                 "A same-type precedent was not found"):
        result = intake(_research(precedents=[["1", desc, "dead"]]), _leg())
        assert result.blocked is False, desc
        assert "precedents_absent_as_dead" in _codes(result), desc
        assert result.leg["precedents"] == [], desc


def test_english_no_precedent_prose_tagged_none_is_accepted():
    row = ["1", "No precedent found", "none"]
    result = intake(_research(precedents=[row]), _leg())
    assert "precedents_absent_as_dead" not in _codes(result)
    assert result.leg["precedents"] == [row]


def test_english_dead_precedent_naming_a_real_match_survives_its_carrier_reason():
    """与 26129 场9 同一类：命中的是「载体已不在」的理由里的 not found，不是先例本身。"""
    for desc in (
        "2022-08-30 Ligue 2, Dijon 0-2 Annecy (at Dijon); the players who carried that "
        "result are gone and comparable squad data was not found",
        "30 August 2022, Dijon 0-2 Annecy; no comparable squad data, carriers all gone",
    ):
        result = intake(_research(precedents=[["3", desc, "dead"]]), _leg())
        assert "precedents_absent_as_dead" not in _codes(result), desc
        assert result.leg["precedents"][0][2] == "dead", desc


def test_chinese_research_is_not_read_with_the_english_no_precedent_patterns():
    """没有 `lang` 的文件按中文读：英文措辞表不生效（中文路径一行不改）。"""
    row = ["1", "No precedent found for this type", "dead"]
    result = intake(_research(lang=None, precedents=[row]), _leg())
    assert "precedents_absent_as_dead" not in _codes(result)
    assert result.leg["precedents"] == [row]


# —— 编码与正文相反 ——————————————————————————————————

def test_english_prose_denying_what_the_coding_affirms_is_flagged():
    for summary in ("The anchor side's spine does not hold: both centre-backs are out.",
                    "Spine: not intact after the double suspension.",
                    "q1 is false because the goalkeeper is injured."):
        result = intake(_research(summary=summary), _leg())      # q1_spine 编码 true
        assert _mismatch(result), summary
        assert result.blocked is False


def test_english_prose_affirming_what_the_coding_denies_is_flagged():
    questions = {"q1_spine": True, "q2_route": False, "q3a_opponent_scores": True,
                 "q3b_opponent_takes_points": False, "q4_no_context_flag": True}
    for summary in ("The main line holds: Douvikas and Paz both start.",
                    "q2 = true, the route to goal is there."):
        result = intake(_research(summary=summary, license_questions=questions), _leg())
        assert _mismatch(result), summary


def test_english_prose_agreeing_with_the_coding_is_silent_in_both_polarities():
    # 编码 true，正文肯定
    for summary in ("The spine holds and the main line holds.",
                    "Spine intact; main line intact; q3a: true."):
        assert not _mismatch(intake(_research(summary=summary), _leg())), summary
    # 编码 false，正文否定——「does not hold」里有 hold，不能被当成肯定
    questions = {"q1_spine": False, "q2_route": False, "q3a_opponent_scores": False,
                 "q3b_opponent_takes_points": False, "q4_no_context_flag": True}
    for summary in ("The spine does not hold and the main line does not hold.",
                    "Spine not intact. Main line doesn't hold. q3b: false."):
        result = intake(_research(summary=summary, license_questions=questions), _leg())
        assert not _mismatch(result), summary


def test_english_prose_window_is_counted_in_words_and_stops_at_the_sentence_end():
    # 肯定词在下一句：不归这个标记
    summary = "We checked the spine first. The away attack holds little threat."
    questions = {"q1_spine": False, "q2_route": True, "q3a_opponent_scores": True,
                 "q3b_opponent_takes_points": False, "q4_no_context_flag": True}
    assert not _mismatch(intake(_research(summary=summary, license_questions=questions),
                                _leg()))
    # 肯定词在同一句但隔了八个词以上：不归这个标记
    summary = ("The spine was discussed at length by the local press all week before anyone "
               "said it holds.")
    assert not _mismatch(intake(_research(summary=summary, license_questions=questions),
                                _leg()))
    # 八个词以内：归它
    summary = "The spine, by every account this week, holds."
    assert _mismatch(intake(_research(summary=summary, license_questions=questions), _leg()))


def test_english_markers_match_whole_words_only():
    """`spineless`、`q10` 不是标记。"""
    questions = {"q1_spine": False, "q2_route": True, "q3a_opponent_scores": True,
                 "q3b_opponent_takes_points": False, "q4_no_context_flag": True}
    summary = "A spineless display last week, but the back line holds firm at home."
    assert not _mismatch(intake(_research(summary=summary, license_questions=questions),
                                _leg()))


def test_chinese_research_is_not_read_with_the_english_markers():
    summary = "The anchor side's spine does not hold."
    result = intake(_research(lang=None, summary=summary), _leg())
    assert not _mismatch(result)
