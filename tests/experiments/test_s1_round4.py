"""第四轮：英文原版底座学 28 类；先用外部场（只有市场行）打底，再用深研场接着训练。"""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "s1_round4.py"
_SPEC = importlib.util.spec_from_file_location("s1_round4", _PATH)
assert _SPEC and _SPEC.loader
r4 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(r4)

LINE = "Market: home strong favourite (home 61%, draw 22%, away 17%)."
LONG = " ".join(f"w{i}" for i in range(30))
HOT = {"3": 0.61, "1": 0.22, "0": 0.17}
EVEN = {"3": 0.36, "1": 0.30, "0": 0.34}


def _row(i, *, source="own", fold=0, en=True, day="2026-09-20", fair=HOT, labels=None):
    block = {"summary": LONG} if en else None
    return {"id": f"{source}{i}", "source": source, "fold": fold, "split": "train", "day": day,
            "input": {"market": {"fair": fair}, "market_line": LINE,
                      "has_research": source == "own", "research_en": block},
            "post": {"labels": labels or {}}}


def test_pretraining_uses_only_external_matches_played_before_any_researched_match():
    own = [_row(1, day="2026-09-16"), _row(2, day="2026-10-01")]
    ext = [_row(1, source="fd", day="2025-05-01"), _row(2, source="fd", day="2026-09-15"),
           _row(3, source="fd", day="2026-09-16"), _row(4, source="fd", day="2026-10-20")]
    assert [r["id"] for r in r4.pretrain_rows(own, ext)] == ["fd1", "fd2"]


def test_a_masked_row_reads_only_the_market_line():
    row = _row(1)
    assert r4.texts(row, "head", masked=True) == [LINE]
    assert r4.texts(row, "head")[0].startswith(LINE + "\nSummary: w0 w1")
    assert r4.texts(_row(2, source="fd", en=False), "chunks") == [LINE]


def test_scoring_gives_full_first_segment_and_masked_probabilities():
    rows = [_row(1), _row(2, source="fd", en=False)]
    seen = []

    def score(texts):
        seen.extend(texts)
        return [{"rout": 0.2 if t == LINE else (0.8 if "w0" in t else 0.2)} for t in texts]

    out = r4.score_rows(score, rows, "chunks", words=20)
    assert out["own1"]["mask"] == {"rout": pytest.approx(0.2)}
    assert out["own1"]["first"] == {"rout": pytest.approx(0.8)}
    # 两段：0.8 与 0.2 在对数几率上取平均
    assert out["own1"]["full"] == {"rout": pytest.approx(0.5)}
    assert out["fd2"]["full"] == out["fd2"]["mask"]
    assert seen.count(LINE) == 1                                    # 同样的文字只打一次分


def test_fine_tuning_rows_are_researched_matches_from_the_other_folds_with_english_text():
    own = [_row(i, fold=i % 2) for i in range(4)] + [_row(9, fold=1, en=False)]
    assert [r["id"] for r in r4.fit_rows(own, held=0)] == ["own1", "own3"]
    assert len(r4.fit_rows(own, held=None)) == 4


def test_answers_cover_every_question_that_applies_and_skip_hot_only_ones_otherwise():
    labels = {t: False for t in r4.SCHEMA["type_of"]}
    labels.update(even_split=True, tight_win=True, comeback=True, shootout=False)
    got = r4.answers(_row(1, fair=EVEN, labels=labels))
    assert got["result"] == "even_decided" and got["score_shape"] == "tight_win"
    assert got["half_to_full"] == "comeback" and "upset" not in got and len(got) == 8
    assert len(r4.answers(_row(2, fair=HOT, labels=dict(labels, even_split=False,
                                                         hot_win=True)))) == 10


def test_label_is_undefined_for_hot_only_types_without_a_hot_favourite():
    labels = {"upset": False, "fav_trailing_ht": False, "rout": True}
    assert r4.label28(_row(1, fair=EVEN, labels=labels), "upset") is None
    assert r4.label28(_row(1, fair=EVEN, labels=labels), "fav_trailing_ht") is None
    assert r4.label28(_row(1, fair=HOT, labels=labels), "upset") is False
    assert r4.label28(_row(1, fair=EVEN, labels=labels), "rout") is True


def test_a_type_without_a_market_probability_is_read_against_the_base_rate():
    rng = np.random.default_rng(0)
    rows, preds = [], {}
    for i in range(300):
        y = bool(rng.random() < 0.3)
        rows.append(_row(i, fold=i % 5, day=f"2026-09-{1 + i % 25:02d}", labels={"comeback": y}))
        p = float(np.clip((0.7 if y else 0.2) + rng.uniform(-0.1, 0.1), 0.01, 0.99))
        preds[rows[-1]["id"]] = {"full": {"comeback": p}, "mask": {"comeback": 0.3},
                                 "first": {"comeback": p}}
    out = r4.evaluate_type(rows, {r["id"]: {"comeback": None} for r in rows}, preds, "comeback")
    assert out["n"] == 300 and out["has_market"] is False
    assert out["final_vs_ref"][2] < 0                 # 读得出来 → 比只报出现率好
    assert out["coef"]["b"] is None


def test_a_collapsed_model_is_caught_before_the_next_step_builds_on_it():
    same = {"rout": 0.1429, "upset": 0.5}
    flat = {f"m{i}": {"full": same, "mask": same, "first": same} for i in range(50)}
    alive = {f"m{i}": {"full": {"rout": 0.05 + i / 100, "upset": 0.2 + i / 200},
                       "mask": {"rout": 0.05 + i / 120, "upset": 0.2},
                       "first": {"rout": 0.1, "upset": 0.2}} for i in range(50)}
    assert r4.collapsed(flat) is True and r4.collapsed(alive) is False


def test_pretraining_takes_a_fixed_sample_of_the_eligible_external_matches():
    ext = [_row(i, source="fd", day="2025-05-01") for i in range(40)]
    first = r4.pick(ext, n=10, seed=3)
    assert [r["id"] for r in first] == [r["id"] for r in r4.pick(ext[::-1], n=10, seed=3)]
    assert len(first) == 10 and len(r4.pick(ext, n=99, seed=3)) == 40


def test_round_four_uses_gentler_learning_rates_than_round_three():
    assert r4.LR["encoder_lr"] < 2e-4 and r4.LR["task_lr"] < 5e-4


def test_the_test_month_readout_also_compares_full_text_against_the_market_line_alone():
    rng = np.random.default_rng(1)
    rows, preds, base = [], {}, {}
    for i in range(200):
        y = bool(rng.random() < 0.3)
        rows.append(_row(i, day=f"2026-11-{1 + i % 20:02d}", labels={"comeback": y, "rout": y}))
        p = float(np.clip((0.7 if y else 0.2) + rng.uniform(-0.1, 0.1), 0.01, 0.99))
        both = {"comeback": p, "rout": p}
        flat = {"comeback": 0.3, "rout": 0.3}
        preds[rows[-1]["id"]] = {"full": both, "mask": flat, "first": both}
        base[rows[-1]["id"]] = {"comeback": None, "rout": 0.3}
    doc = {"stack": {"comeback": {"a": 0.0, "b": None, "c": 1.0},
                     "rout": {"a": 0.0, "b": 0.0, "c": 1.0}},
           "recal": {"rout": [0.0, 1.0]}, "train_rate": {"comeback": 0.3, "rout": 0.3}}
    out = r4.read_test(rows, preds, base, doc)
    assert set(out["result"]) == {"comeback", "rout"}
    assert out["result"]["comeback"]["has_market"] is False
    assert out["result"]["comeback"]["full_vs_mask"][2] < 0      # 全文读得出来 → 比只有市场行好
    assert abs(out["result"]["comeback"]["full_vs_first"][0]) < 1e-12
    assert out["n_rows"] == 200 and out["primary_result"][2] < 0  # 主读数只合并带追问的类


def test_staged_pretraining_starts_with_the_fixed_sample_and_uses_every_other_match_once():
    ext = [_row(i, source="fd", day="2025-05-01") for i in range(45)]
    parts = r4.stages(ext, n=10, seed=3)
    assert [r["id"] for r in parts[0]] == [r["id"] for r in r4.pick(ext, n=10, seed=3)]
    ids = [r["id"] for part in parts for r in part]
    assert sorted(ids) == sorted(r["id"] for r in ext) and len(set(ids)) == 45
    assert all(len(part) <= 10 for part in parts) and len(parts) == 5
    assert parts == r4.stages(ext[::-1], n=10, seed=3)              # 与传进来的顺序无关
    assert r4.stages(ext[:8], n=10, seed=3) == [r4.pick(ext[:8], n=10, seed=3)]


def test_each_pretraining_stage_has_its_own_folder_and_the_first_keeps_the_old_name(tmp_path):
    assert r4.stage_dir(tmp_path, 0) == tmp_path / "pretrain"
    assert r4.stage_dir(tmp_path, 3) == tmp_path / "pretrain-s3"


def test_two_sets_of_predictions_are_compared_row_by_row_on_the_matches_both_scored():
    rng = np.random.default_rng(2)
    rows, good, flat, base = [], {}, {}, {}
    for i in range(300):
        y = bool(rng.random() < 0.3)
        rows.append(_row(i, fold=i % 5, day=f"2026-09-{1 + i % 25:02d}",
                         labels={"comeback": y, "rout": y}))
        p = float(np.clip((0.7 if y else 0.2) + rng.uniform(-0.1, 0.1), 0.01, 0.99))
        q = float(rng.uniform(0.25, 0.35))
        rid = rows[-1]["id"]
        good[rid] = {k: {"comeback": p, "rout": p} for k in ("full", "first", "mask")}
        flat[rid] = {k: {"comeback": q, "rout": q} for k in ("full", "first", "mask")}
        base[rid] = {"comeback": None, "rout": 0.3}
    flat.pop(rows[0]["id"])                                         # 只比两边都打过分的场
    out = r4.compare(rows, base, flat, good)
    assert out["comeback"]["n"] == 299 and out["comeback"]["b_vs_a"][2] < 0   # 后者更好 → 负数
    assert out["_pooled_star"]["n_rows"] == 299                     # 合并只算带追问的类
    back = r4.compare(rows, base, good, flat)
    assert back["rout"]["b_vs_a"][1] > 0


def test_fine_tuning_can_start_from_the_plain_base_to_read_what_pretraining_adds(tmp_path):
    assert r4.tune_start(tmp_path, 0, scratch=False) == tmp_path / "pretrain" / "final"
    assert r4.tune_start(tmp_path, 4, scratch=False) == tmp_path / "pretrain-s4" / "final"
    assert r4.tune_start(tmp_path, 4, scratch=True) is None        # 不打底：只用深研场


def test_each_test_month_has_its_own_freeze_and_result_file_and_november_keeps_its_names():
    assert r4.freeze_paths("2026-11") == (r4.FREEZE, r4.RECORD)
    freeze, record = r4.freeze_paths("2026-12")
    assert freeze.name == "s1-freeze-2026-12-r4en.json"
    assert record.name == "s1-test-2026-12-r4en.json"


def test_the_primary_readout_text_for_november_is_unchanged_and_later_months_name_themselves():
    assert r4.primary_for("2026-11") == r4.PRIMARY
    later = r4.primary_for("2026-12")
    assert "2026-12" in later and "2026-11" not in later
