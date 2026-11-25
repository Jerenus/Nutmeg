"""第一轮读数：市场隐含基线对「只看价格」的小模型，只在训练段上做按比赛日的轮换。"""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "s1_round1.py"
_SPEC = importlib.util.spec_from_file_location("s1_round1", _PATH)
assert _SPEC and _SPEC.loader
r1 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(r1)


def _row(i, *, split="train", source="fd", fold=0, day="2026-10-01", over=None, label=False):
    return {"id": f"r{i}", "source": source, "split": split, "fold": fold, "day": day,
            "weight": 1.0,
            "input": {"market": {"fair": {"3": 0.5, "1": 0.27, "0": 0.23}, "over25": over,
                                 "over25_src": "ou_avg" if over is not None else None,
                                 "ttg": None}},
            "post": {"labels": {"shootout": label}}}


def test_only_training_rows_are_ever_loaded(tmp_path):
    import json
    path = tmp_path / "s.jsonl"
    rows = [_row(1), _row(2, split="test"), _row(3, split="later")]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert [r["id"] for r in r1.load_train(path)] == ["r1"]


def test_logistic_fit_recovers_a_weighted_relationship():
    rng = np.random.default_rng(7)
    x = rng.normal(size=(4000, 1))
    y = (rng.random(4000) < 1 / (1 + np.exp(-(0.5 + 1.5 * x[:, 0])))).astype(float)
    beta = r1.fit_logistic(x, y, np.ones(4000), l2=0.0)
    assert beta[0] == pytest.approx(0.5, abs=0.15) and beta[1] == pytest.approx(1.5, abs=0.2)
    heavy = np.where(y == 1, 5.0, 1.0)                      # 加权后截距应明显变大
    assert r1.fit_logistic(x, y, heavy, l2=0.0)[0] > beta[0] + 1.0


def test_features_use_the_baseline_and_the_goal_price_with_a_missing_flag():
    with_price = r1.features(0.3, _row(1, over=0.6))
    without = r1.features(0.3, _row(2))
    assert with_price[0] == pytest.approx(np.log(0.3 / 0.7))
    assert with_price[1] == pytest.approx(np.log(0.6 / 0.4)) and with_price[2] == 1.0
    assert without[1] == 0.0 and without[2] == 0.0
    assert len(with_price) == len(without) == 4               # 末位：进球价是否来自体彩


def test_out_of_fold_predictions_come_from_models_that_never_saw_that_fold():
    rows = [_row(i, fold=i % 2, label=(i % 2 == 0)) for i in range(40)]
    base = [0.5] * 40                                         # 基线不带信息，标签只由折号决定
    pred = r1.out_of_fold(rows, base, "shootout", l2=1.0)
    # 留出的那一折在训练里只见过另一类标签，所以预测必然偏向错的一边
    assert all(p < 0.5 for r, p in zip(rows, pred, strict=True) if r["post"]["labels"]["shootout"])
    assert all(p > 0.5 for r, p in zip(rows, pred, strict=True)
               if not r["post"]["labels"]["shootout"])


def test_cluster_interval_resamples_whole_match_days():
    diffs = [0.1, 0.1, -0.3, -0.3]
    days = ["a", "a", "b", "b"]
    mean, low, high = r1.cluster_ci(diffs, days, boots=500, seed=1)
    assert mean == pytest.approx(-0.1)
    assert low == pytest.approx(-0.3) and high == pytest.approx(0.1)


def test_log_loss_clips_impossible_probabilities():
    assert r1.log_loss([0.0, 1.0], [False, True]) == pytest.approx(-np.log(1 - 1e-4))
    assert np.isfinite(r1.log_loss([0.0], [True]))
