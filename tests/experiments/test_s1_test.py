"""测试月读数：先冻结、只读一次、指纹不符就拒绝。"""
import importlib.util
import json
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "s1_test.py"
_SPEC = importlib.util.spec_from_file_location("s1_test", _PATH)
assert _SPEC and _SPEC.loader
st = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(st)


def test_pick_l2_takes_the_lowest_validation_loss_and_ties_go_to_the_stronger_shrinkage():
    assert st.pick_l2({3.0: 0.50, 10.0: 0.48, 30.0: 0.49}) == 10.0
    assert st.pick_l2({10.0: 0.48, 100.0: 0.48}) == 100.0


def test_pooled_difference_weights_every_type_row_equally_and_resamples_days():
    rows = [{"day": "a", "loss": {"new": 0.4, "old": 0.5}},
            {"day": "a", "loss": {"new": 0.6, "old": 0.5}},
            {"day": "b", "loss": {"new": 0.2, "old": 0.5}}]
    mean, low, high = st.pooled_diff(rows, "new", "old", boots=400)
    assert mean == pytest.approx((-0.1 + 0.1 - 0.3) / 3)
    assert low <= mean <= high


def _freeze(tmp_path, **over):
    model = tmp_path / "model"
    model.mkdir()
    (model / "manifest.json").write_text('{"v": 1}', encoding="utf-8")
    doc = {"test_ids": ["own|a"], "model_dir": str(model),
           "model_manifest_sha": st.sha(model / "manifest.json")}
    doc.update(over)
    path = tmp_path / "freeze.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path, model


def test_the_readout_refuses_to_run_twice(tmp_path):
    freeze, _ = _freeze(tmp_path)
    record = tmp_path / "record.json"
    record.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as err:
        st.guard(freeze, record)
    assert "已经读过" in str(err.value)


def test_the_readout_refuses_a_model_changed_after_freezing(tmp_path):
    freeze, model = _freeze(tmp_path)
    (model / "manifest.json").write_text('{"v": 2}', encoding="utf-8")
    with pytest.raises(SystemExit) as err:
        st.guard(freeze, tmp_path / "record.json")
    assert "冻结后" in str(err.value)


def test_guard_returns_the_frozen_document_when_everything_matches(tmp_path):
    freeze, _ = _freeze(tmp_path)
    assert st.guard(freeze, tmp_path / "record.json")["test_ids"] == ["own|a"]
