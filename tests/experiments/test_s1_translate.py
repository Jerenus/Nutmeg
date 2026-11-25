"""历史深研译成英文：抽出中文串、按原形状放回、对不上就拒绝。"""
import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "s1_translate.py"
_SPEC = importlib.util.spec_from_file_location("s1_translate", _PATH)
assert _SPEC and _SPEC.loader
tr = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tr)

BLOCK = {"summary": "主队更强。", "anchor_side": "home", "answers": {"F_rotation": "none"},
         "tactical_scenarios": ["主队先进球。", "0-0 at half time"],
         "hole_location": {"unit": "defense", "detail": "客队中卫缺阵。"}}


def test_zh_strings_lists_only_chinese_text_in_a_stable_order_with_where_it_sits():
    got = tr.zh_strings(BLOCK)
    assert got == [("hole_location.detail", "客队中卫缺阵。"), ("summary", "主队更强。"),
                   ("tactical_scenarios[0]", "主队先进球。")]
    # 与键的书写顺序无关
    assert tr.zh_strings({"b": "乙", "a": "甲"}) == [("a", "甲"), ("b", "乙")]


def test_apply_puts_english_back_in_the_same_shape_and_leaves_the_rest_alone():
    en = ["The away centre-back is out.", "The home side are stronger.",
          "The home side score first."]
    out = tr.apply(BLOCK, en)
    assert out["summary"] == "The home side are stronger."
    assert out["tactical_scenarios"] == ["The home side score first.", "0-0 at half time"]
    assert out["hole_location"] == {"unit": "defense", "detail": "The away centre-back is out."}
    assert out["anchor_side"] == "home" and out["answers"] == {"F_rotation": "none"}
    assert BLOCK["summary"] == "主队更强。"            # 原块不动


def test_apply_refuses_a_translation_with_the_wrong_number_of_strings():
    with pytest.raises(ValueError, match="3"):
        tr.apply(BLOCK, ["only one"])


def test_request_and_ledger_round_trip_and_a_changed_source_is_refused():
    row = {"id": "own|x", "home": "甲队", "away": "乙队", "league": "英超",
           "input": {"research": BLOCK}}
    req = tr.request(row)
    assert [f["where"] for f in req["fields"]] == ["@home", "@away", "@league",
                                                   "hole_location.detail", "summary",
                                                   "tactical_scenarios[0]"]
    assert [f["k"] for f in req["fields"]] == ["0", "1", "2", "3", "4", "5"]
    answer = {"id": "own|x", "fields": {str(i): f"en{i}" for i in range(6)}}
    entry = tr.entry(row, answer, translator="t", prompt="tr1", at="2026-11-24")
    assert entry["src_sha"] == tr.src_sha(row) and entry["en"] == [f"en{i}" for i in range(6)]
    names, block = tr.english(row, entry)
    assert names == {"home": "en0", "away": "en1", "league": "en2"}
    assert block["summary"] == "en4" and block["hole_location"]["detail"] == "en3"
    changed = {**row, "input": {"research": {**BLOCK, "summary": "主队更强了。"}}}
    with pytest.raises(ValueError, match="原文"):
        tr.english(changed, entry)
    with pytest.raises(ValueError, match="缺"):
        tr.entry(row, {"id": "own|x", "fields": {"0": "a"}}, translator="t", prompt="tr1", at="d")


def test_leftover_chinese_is_measured_so_a_skipped_string_gets_caught():
    assert tr.cjk_share("The home side (甲) lead.") < 0.1
    assert tr.cjk_share("主队更强。") == 1.0
