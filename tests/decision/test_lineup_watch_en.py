"""首发复核读英文研究（`lang: "en"`，第 ② 块 4.3）：整词判缺阵、按英文标点分句、句首词不当人名。
中文路径由 test_lineup_watch.py 守着。"""
from nutmeg.decision.lineup_watch import compare, key_names

SUMMARY = (
    "Como are clearly stronger at home. Up front they are missing Kean, Diao and Addai, and "
    "Caqueret is doubtful, but the first-choice striker Douvikas, the playmaker Paz and the "
    "centre-backs Chalobah and Ramón are all available. For AEK, the winger Koïta is suspended "
    "after his red card against Real Madrid and Arriaga has been ruled out after surgery; "
    "the hosts expect Jović to lead the line."
)


def _research(**over) -> dict:
    base = {"lang": "en", "summary": SUMMARY, "hole_location": {"detail": ""},
            "strength_balance": {}}
    base.update(over)
    return base


def test_english_key_names_split_by_whole_word_absence_context():
    present, absent = key_names(_research())
    assert {"Kean", "Diao", "Addai", "Caqueret", "Koïta", "Arriaga"} <= absent
    assert {"Douvikas", "Paz", "Chalobah", "Ramón", "Jović"} <= present
    assert not ({"Douvikas", "Paz", "Chalobah", "Ramón", "Jović"} & absent)
    # 句首词不当人名：Como、Up、For 都不进任何一组
    assert not ({"Como", "Up", "For"} & (present | absent))


def test_english_without_and_about_and_route_do_not_read_as_absence():
    """旧的子串判法里 `out` 会命中 without、about、route。"""
    research = _research(summary=(
        "After the win the coach Fàbregas spoke about Paz without naming his line-up, and the "
        "quickest route to goal runs through Douvikas. There is no doubt that Perrone starts."
    ))
    present, absent = key_names(research)
    assert absent == set()
    assert {"Paz", "Douvikas", "Perrone"} <= present


def test_english_absence_phrases_each_mark_only_their_own_clause():
    research = _research(summary=(
        "The visitors travel with the striker Jović fit, the defender Vida is out, the "
        "midfielder Pineda was sidelined this week, the captain Mantalos misses the trip, and "
        "the keeper Strakosha remains unavailable; the youngster Zini is injured too."
    ))
    present, absent = key_names(research)
    assert absent == {"Vida", "Pineda", "Mantalos", "Strakosha", "Zini"}
    assert "Jović" in present


def test_english_names_come_from_nested_strength_balance_text_as_well():
    research = _research(
        summary="A home win is the base case.",
        hole_location={"detail": "The hosts' cover is thin with Kean out."},
        strength_balance={
            "home_state": "The hosts welcome back Chalobah after injury.",
            "events": [{"event": "The winger Koïta is suspended",
                        "source": "https://example.com/a | the suspended Koïta"}],
            "underdog_path": {"routes": ["set pieces to Jović"]},
        },
    )
    present, absent = key_names(research)
    assert {"Kean", "Koïta"} <= absent
    assert "Jović" in present
    # 「after injury」与 Chalobah 同一子句：整词判法下记缺阵（宁可漏报在阵，不误报）
    assert "Chalobah" in absent


def test_english_compare_keeps_dropping_names_that_are_not_on_the_published_sheet():
    lineups = [{"team": "Como", "xi": ["M. Kean", "Tasos Douvikas"], "bench": ["Nico Paz"]},
               {"team": "AEK", "xi": ["Luka Jović"], "bench": []}]
    verdict = compare(_research(), lineups)
    assert verdict.status == "affected"
    assert verdict.absent_but_starting == ["Kean"]        # 研究记缺阵的人首发
    assert verdict.present_but_bench == ["Paz"]           # 研究记在阵的人坐替补
    # Real、Madrid、AEK、Chalobah… 名单上没有的名字一律不算事
    quiet = compare(_research(), [{"team": "Como", "xi": ["Tasos Douvikas"], "bench": []}])
    assert quiet.status == "no_impact"


def test_chinese_research_keeps_the_substring_rule():
    """没有 `lang` 的文件按中文读：现役行为不变（`out` 仍是子串，命中 about）。"""
    research = {"summary": "the coach spoke about Paz", "hole_location": {},
                "strength_balance": {}}
    present, absent = key_names(research)
    assert "Paz" in absent and "Paz" not in present
