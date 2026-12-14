"""双排掉的不是最小面：买前的一行算术（P-611b2b61；只提示不否决）。"""
from nutmeg.decision.min_face import reminder_lines
from nutmeg.decision.precheck import build_slip, precheck

_FAIR = {str(i): {"home": 0.5, "draw": 0.3, "away": 0.2} for i in range(1, 15)}


def test_a_double_that_drops_a_bigger_face_than_the_smallest_gets_one_line():
    """26166 T1 场 1：双 30 排掉平 7.4%，留下的客胜只有 4.3%。"""
    fair = {"1": {"home": 0.883, "draw": 0.074, "away": 0.043}}
    lines = reminder_lines({"1": "30"}, fair, p=0.05)
    assert lines == ["ℹ️最小面：场 1 双 30 排掉的是 1（7.4%），最小面是 0（4.3%）；"
                     "同价改成 31，全对 5.00% → 5.17%"]
    assert reminder_lines({"1": "30"}, fair, p=0.00007)[0].endswith("全对 0.0070% → 0.0072%")


def test_doubles_on_the_smallest_face_singles_and_full_covers_are_silent():
    fair = {"1": {"home": 0.5, "draw": 0.3, "away": 0.2},
            "2": {"home": 0.5, "draw": 0.3, "away": 0.2},
            "3": {"home": 0.5, "draw": 0.3, "away": 0.2}}
    assert reminder_lines({"1": "31", "2": "3", "3": "310"}, fair, p=0.1) == []


def test_a_tie_between_the_dropped_face_and_the_smallest_is_silent():
    fair = {"1": {"home": 0.5, "draw": 0.25, "away": 0.25}}
    assert reminder_lines({"1": "30"}, fair, p=0.1) == []
    assert reminder_lines({"1": "31"}, fair, p=0.1) == []


def test_without_a_ticket_probability_the_line_stops_at_the_swap():
    fair = {"1": {"home": 0.5, "draw": 0.3, "away": 0.2}, "2": None}
    assert reminder_lines({"1": "30", "2": "30"}, fair) == [
        "ℹ️最小面：场 1 双 30 排掉的是 1（30.0%），最小面是 0（20.0%）；同价改成 31"]


def test_precheck_shows_the_line_as_a_reminder_and_does_not_veto_on_it(tmp_path):
    faces = "30 31 31 31 31 31 31 31 31 * * * * *"
    slip = build_slip(slip_id="preview", channel="renjiu", placed_at="2026-10-27", faces=faces,
                      issue="26151", fair=_FAIR)
    out = precheck(slip, tmp_path, log=False)
    hit = [x for x in out["reminders"] if x.startswith("ℹ️最小面")]
    assert len(hit) == 1 and "场 1 双 30 排掉的是 1（30.0%）" in hit[0]
    assert not any("最小面" in x for x in out["discipline"])
