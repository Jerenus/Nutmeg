"""第二轮读数：基线之上加深研的结构化指标；同一批深研场上比「带深研」与「遮掉深研」。"""
import importlib.util
from pathlib import Path

_PATH = Path(__file__).parents[2] / "experiments" / "s1_round2.py"
_SPEC = importlib.util.spec_from_file_location("s1_round2", _PATH)
assert _SPEC and _SPEC.loader
r2 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(r2)

AWAY_FAV = {"3": 0.20, "1": 0.24, "0": 0.56}
BLOCK = {"anchor_side": "away", "anchor_integrity": "fail",
         "hole_location": {"side": "both", "unit": "defense", "priced_in": False},
         "underdog_path": {"side": "home", "strength": "real"}, "verdict": "away_clear",
         "directional_flags": ["x"], "crash_markers": [],
         "answers": {"F_absence_home": "yes", "F_absence_away": "no", "F_suspension": "both",
                     "F_rotation": "away", "F_goalkeeper": "none", "S_spine_intact": "no",
                     "S_underdog_path": 0.7, "S_draw_mode": "no"}}


def _row(research=BLOCK, fair=AWAY_FAV):
    return {"input": {"market": {"fair": fair}, "has_research": research is not None,
                      "research": research}}


def test_indicators_are_read_relative_to_the_market_favourite():
    f = dict(zip(r2.NAMES, r2.indicators(_row()), strict=True))
    assert f["has_research"] == 1 and f["anchor_is_fav"] == 1 and f["anchor_is_dog"] == 0
    assert f["integrity_fail"] == 1 and f["integrity_symmetric"] == 0
    assert f["hole_on_fav"] == 1 and f["hole_on_dog"] == 1 and f["hole_unpriced"] == 1
    assert f["hole_defensive"] == 1 and f["hole_attacking"] == 0
    assert f["dog_path_real"] == 1 and f["verdict_fav_clear"] == 1 and f["verdict_even"] == 0
    assert f["has_directional_flag"] == 1 and f["has_crash_marker"] == 0
    assert f["absence_fav"] == 0 and f["absence_dog"] == 1          # 热门是客队
    assert f["suspension_fav"] == 1 and f["suspension_dog"] == 1
    assert f["rotation_fav"] == 1 and f["rotation_dog"] == 0
    assert f["spine_broken"] == 1 and f["answer_dog_path"] == 1 and f["answer_draw_mode"] == 0


def test_a_match_without_research_has_every_indicator_at_zero():
    assert r2.indicators(_row(None)) == [0.0] * len(r2.NAMES)
    assert r2.indicators(r2.masked(_row())) == [0.0] * len(r2.NAMES)


def test_masking_does_not_touch_the_original_row():
    row = _row()
    r2.masked(row)
    assert row["input"]["research"] is BLOCK and row["input"]["has_research"] is True


def test_missing_fields_are_zero_not_errors():
    f = dict(zip(r2.NAMES, r2.indicators(_row({"anchor_side": "none"})), strict=True))
    assert f["has_research"] == 1 and f["anchor_none"] == 1
    assert sum(v for k, v in f.items() if k not in ("has_research", "anchor_none")) == 0
