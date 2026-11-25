"""读者 B 本地版探针：英文底座读英文研究文字，答问题表里的几道题，与已有答案比一致性。"""
import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "s1_reader_probe.py"
_SPEC = importlib.util.spec_from_file_location("s1_reader_probe", _PATH)
assert _SPEC and _SPEC.loader
rp = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(rp)


def _row(i, answers, *, src="analyst", fold=0, day="2026-09-20"):
    return {"id": f"own{i}", "source": "own", "fold": fold, "split": "train", "day": day,
            "input": {"market_line": "Market: no clear favourite.",
                      "research": {"answers": answers, "answers_src": src},
                      "research_en": {"summary": "w " * 30}}}


def test_only_answers_that_are_one_of_the_listed_options_become_training_targets():
    row = _row(1, {"S_anchor_side": "home", "S_underdog_path": 0.8, "F_suspension": "unknown",
                   "S_draw_mode": "no", "M_market_read": "agree"})
    assert rp.answers(row) == {rp.TASKS["S_anchor_side"][0]: "home",
                               rp.TASKS["S_draw_mode"][0]: "no"}


def test_the_question_table_for_the_scorer_names_every_item_option_pair():
    spec = rp.spec()
    task, labels = rp.TASKS["S_anchor_side"]
    assert spec["task_labels"][task] == list(labels) == ["home", "away", "none"]
    assert spec["type_of"]["S_anchor_side=away"] == (task, "away")
    assert spec["activation"] == "sigmoid"


def test_the_model_answer_is_the_option_with_the_highest_probability():
    probs = {"S_anchor_side=home": 0.2, "S_anchor_side=away": 0.7, "S_anchor_side=none": 0.4,
             "S_draw_mode=yes": 0.1, "S_draw_mode=no": 0.6}
    assert rp.choose(probs, "S_anchor_side") == "away"
    assert rp.choose(probs, "S_draw_mode") == "no"


def test_kappa_is_one_for_identical_answers_and_zero_when_one_side_always_says_the_same():
    assert rp.kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"]) == pytest.approx(1.0)
    assert rp.kappa(["a", "b", "a", "b"], ["a", "a", "a", "a"]) == pytest.approx(0.0)
    assert rp.kappa([], []) is None


def test_the_readout_compares_reading_the_text_with_reading_only_the_market_line():
    rows, preds = [], {}
    for i in range(120):
        truth = ("home", "away", "none")[i % 3]
        rows.append(_row(i, {"S_anchor_side": truth}, day=f"2026-09-{1 + i % 20:02d}",
                         src="analyst" if i % 4 else "reader"))
        full = {f"S_anchor_side={lab}": (0.9 if lab == truth else 0.1)
                for lab in ("home", "away", "none")}
        flat = {"S_anchor_side=home": 0.5, "S_anchor_side=away": 0.3, "S_anchor_side=none": 0.2}
        preds[rows[-1]["id"]] = {"full": full, "first": full, "mask": flat}
    out = rp.readout(rows, preds)["S_anchor_side"]
    assert out["n"] == 120 and out["majority"] == pytest.approx(1 / 3)
    assert out["full"]["agree"] == pytest.approx(1.0)
    assert out["full"]["kappa"][0] == pytest.approx(1.0)
    assert out["mask"]["kappa"][0] == pytest.approx(0.0)
    assert out["by_src"]["reader"]["n"] == 30


def test_items_with_too_few_answers_are_left_out_of_the_readout():
    rows = [_row(i, {"S_draw_mode": "no"}) for i in range(10)]
    preds = {r["id"]: {k: {"S_draw_mode=yes": 0.1, "S_draw_mode=no": 0.9}
                       for k in ("full", "first", "mask")} for r in rows}
    assert "S_draw_mode" not in rp.readout(rows, preds)
