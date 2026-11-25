"""探针：同一底座换成答案确定的赛前任务，量它读不读得懂中文深研。标签只来自赛前输入。"""
import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "s1_probe.py"
_SPEC = importlib.util.spec_from_file_location("s1_probe", _PATH)
assert _SPEC and _SPEC.loader
probe = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(probe)


def _row(fair, research=None, post=None):
    return {"input": {"market": {"fair": fair}, "has_research": True,
                      "research": research or {"summary": "主队状态好。"}},
            "post": post or {}}


def test_probe_labels_come_from_the_pre_match_price():
    hot_home = _row({"3": 0.60, "1": 0.22, "0": 0.18})
    even_away = _row({"3": 0.30, "1": 0.30, "0": 0.40})
    assert probe.label(hot_home, "hot") is True and probe.label(hot_home, "home_fav") is True
    assert probe.label(even_away, "hot") is False and probe.label(even_away, "home_fav") is False


def test_probe_label_for_the_style_section_reads_the_model_text_itself():
    with_style = _row({"3": 0.4, "1": 0.3, "0": 0.3},
                      research={"style_matchup": "主队压迫，客队反击。", "summary": "摘要。"})
    assert probe.label(with_style, "has_style") is True
    assert probe.label(_row({"3": 0.4, "1": 0.3, "0": 0.3}), "has_style") is False


def test_probe_labels_never_touch_post_match_fields():
    row = _row({"3": 0.60, "1": 0.22, "0": 0.18})
    row.pop("post")
    assert [probe.label(row, t) for t in probe.PROBES] == [True, True, False]


def test_auc_counts_ties_as_half():
    assert probe.auc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]) == 1.0
    assert probe.auc([0.1, 0.2, 0.8, 0.9], [1, 1, 0, 0]) == 0.0
    assert probe.auc([0.5, 0.5, 0.5, 0.5], [1, 0, 1, 0]) == 0.5
    assert probe.auc([0.5, 0.5], [1, 1]) is None


def test_report_gives_n_rate_auc_and_accuracy_per_probe():
    rows = [dict(_row({"3": p, "1": 0.2, "0": 0.8 - p}), id=str(i))
            for i, p in enumerate((0.65, 0.60, 0.40, 0.30))]
    preds = {r["id"]: {"hot": s, "home_fav": s, "has_style": 0.1}
             for r, s in zip(rows, (0.9, 0.7, 0.3, 0.2), strict=True)}
    out = probe.report(rows, preds)
    assert out["hot"] == {"n": 4, "rate": 0.5, "auc": 1.0, "acc": 1.0, "majority": 0.5}
    assert out["has_style"]["auc"] is None and out["has_style"]["majority"] == 1.0


def test_paired_auc_difference_is_zero_for_identical_scores_and_positive_for_better_ones():
    labels = [1, 1, 1, 0, 0, 0] * 5
    good = [0.9, 0.8, 0.7, 0.3, 0.2, 0.1] * 5
    bad = [0.5, 0.2, 0.9, 0.6, 0.4, 0.8] * 5
    same = probe.auc_diff(good, good, labels, boots=200, seed=1)
    assert same == (0.0, 0.0, 0.0)
    diff, lo, hi = probe.auc_diff(good, bad, labels, boots=200, seed=1)
    assert diff == pytest.approx(1.0 - probe.auc(bad, labels)) and lo > 0 and lo <= diff <= hi
