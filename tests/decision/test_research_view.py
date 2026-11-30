"""研究块口径（样本表与系统一打分共用一处）。"""
import importlib.util
from pathlib import Path

from nutmeg.decision import research_view as rv


def test_hole_v2_side_maps_to_fav_or_dog():
    rs = {"hole_location": {"side": "away", "unit": "defense", "priced_in": False}}
    assert rv.hole_from_research(rs, "0")["rel"] == "fav"
    assert rv.hole_from_research(rs, "3")["rel"] == "dog"
    assert rv.hole_from_research(rs, "3")["schema"] == "v2"


def test_research_block_reads_rubric_and_licence():
    rs = {"stance": {"face": "3", "structure": "single", "market_read": "agree"},
          "anchor_integrity": "fail",
          "license_questions": {"q1_spine": False, "q4_no_context_flag": True},
          "rubric": {"items": {"F_absence_home": {"p": 0.9, "answer": "yes"}}},
          "nondirectional_flags": ["dressing_room_turmoil"],
          "captured_at": "2026-11-30T13:02:00+08:00"}
    b = rv.research_block(rs, "3", "2026-12-01T01:30:00+08:00")
    assert b["anchor_integrity"] == "fail"
    assert b["license_questions"]["q1_spine"] is False
    assert b["rubric"]["F_absence_home"]["answer"] == "yes"
    assert b["prospective"] is True
    assert b["schema"] == "v2"


def test_builder_uses_the_same_functions():
    path = Path(__file__).parents[2] / "experiments" / "decision_samples_build.py"
    spec = importlib.util.spec_from_file_location("dsb", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.research_block is rv.research_block
    assert mod.hole_from_research is rv.hole_from_research
