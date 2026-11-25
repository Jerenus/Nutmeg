"""第三轮：最终模型的适配器取自训练器自己落盘的检查点。"""
import importlib.util
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "s1_round3.py"
_SPEC = importlib.util.spec_from_file_location("s1_round3", _PATH)
assert _SPEC and _SPEC.loader
r3 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(r3)


def test_final_adapter_is_copied_from_the_trainers_checkpoint(tmp_path):
    run = tmp_path / "work" / "final"
    (run / "final").mkdir(parents=True)
    (run / "final" / "adapter_model.safetensors").write_bytes(b"weights")
    (run / "final" / "adapter_config.json").write_text("{}", encoding="utf-8")
    out = tmp_path / "model" / "adapter"
    out.mkdir(parents=True)  # 上一次失败留下的空目录不碍事

    files = r3.adopt_adapter(run, out)

    assert [p.name for p in files] == ["adapter_config.json", "adapter_model.safetensors"]
    assert (out / "adapter_model.safetensors").read_bytes() == b"weights"


def test_final_refuses_a_run_without_a_saved_adapter(tmp_path):
    (tmp_path / "final").mkdir()
    with pytest.raises(FileNotFoundError, match="adapter_model.safetensors"):
        r3.adopt_adapter(tmp_path, tmp_path / "adapter")


def test_text_defaults_to_the_shared_builder_and_can_be_swapped_for_translations():
    row = {"id": "a", "input": {"research": {"summary": "主队状态好。"}}}
    try:
        assert r3.text(row) == r3.s1m.text_of(row["input"]["research"])
        r3.use(base="en", texts={"a": "Summary: the home side are in form."})
        assert r3.text(row) == "Summary: the home side are in form."
        assert r3.text({"id": "missing", "input": {"research": {"summary": "x"}}}) == ""
        assert r3.current_base()["repo"] == "fastino/GLiNER2.5-Decide"
    finally:
        r3.use()
    assert r3.current_base() == {"repo": r3.REPO, "revision": r3.REVISION}
    assert r3.text(row) == r3.s1m.text_of(row["input"]["research"])


def test_every_base_is_pinned_to_a_revision_and_unknown_bases_are_refused():
    assert all(len(b["revision"]) == 40 for b in r3.BASES.values())
    with pytest.raises(KeyError):
        r3.use(base="nope")
