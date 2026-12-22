"""不碰段：按开球时刻判段内、宁可多挡、只读一次。"""
import importlib.util
import json
from datetime import datetime
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "holdout.py"
_SPEC = importlib.util.spec_from_file_location("holdout_under_test", _PATH)
assert _SPEC and _SPEC.loader
h = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(h)

OPEN = {"start": "2026-12-23T00:00:00+08:00", "end": None, "reads": []}
CLOSED = {**OPEN, "end": "2027-01-10T00:00:00+08:00"}
ASK = {"rule_version": "v2", "commit": "abc", "reading": "主读数"}


def _t(text):
    return datetime.fromisoformat(text)


@pytest.mark.parametrize(("kickoff", "want"), [
    ("2026-12-22 23:59", False), ("2026-12-23 00:00", True), ("2026-12-22T16:00:00+00:00", True),
    ("2026-12-22T15:59:00+00:00", False), ("2027-06-01 20:00", True),
    ("2026-12-22", False), ("2026-12-23", True), (None, True), ("", True), ("待定", True)])
def test_open_ended_segment_goes_by_kickoff_and_unknown_counts_as_inside(kickoff, want):
    assert h.inside(kickoff, OPEN) is want


def test_end_is_exclusive_once_set():
    assert h.inside("2027-01-09 23:59", CLOSED) and not h.inside("2027-01-10 00:00", CLOSED)


def test_one_match_inside_takes_the_whole_issue():
    assert h.issue_inside(["2026-12-22 22:00", "2026-12-23 03:00"], OPEN)
    assert not h.issue_inside(["2026-12-22 22:00", "2026-12-22 23:00"], OPEN)
    assert h.issue_inside([], OPEN)


def test_split_reports_how_many_rows_it_dropped():
    rows = [{"k": "2026-12-20 20:00"}, {"k": "2026-12-24 20:00"}, {"k": None}]
    assert h.split(rows, lambda r: r["k"], OPEN) == (rows[:1], 2)


def test_a_missing_or_broken_registry_is_an_error_not_an_open_door(tmp_path):
    for name, text in (("a.json", None), ("b.json", "{"), ("c.json", '{"start": ""}'),
                       ("d.json", json.dumps({**OPEN, "end": "2026-12-01"}))):
        if text is not None:
            (tmp_path / name).write_text(text, encoding="utf-8")
        with pytest.raises(h.HoldoutError):
            h.load(tmp_path / name)


def test_the_segment_is_read_once_after_it_ends_with_a_rule_from_before_it(tmp_path):
    path = tmp_path / "h.json"
    before, after = _t("2026-12-22T12:00:00+08:00"), _t("2027-01-11T12:00:00+08:00")

    def claim(doc=None, *, now=after, committed=before, **ask):
        if doc is not None:
            path.write_text(json.dumps(doc), encoding="utf-8")
        return h.claim_read(**{**ASK, **ask}, now=now, path=path, when_of=lambda _: committed)

    for bad in (lambda: claim(OPEN), lambda: claim(CLOSED, now=before),
                lambda: claim(CLOSED, committed=_t("2026-12-23T00:00:00+08:00")),
                lambda: claim(CLOSED, reading=" ")):
        with pytest.raises(h.HoldoutError):
            bad()
        assert json.loads(path.read_text(encoding="utf-8"))["reads"] == []
    claim(CLOSED)
    (read,) = json.loads(path.read_text(encoding="utf-8"))["reads"]
    assert (read["rule_version"], read["commit"], read["reading"]) == ("v2", "abc", "主读数")
    with pytest.raises(h.HoldoutError):
        claim()


def test_unknown_commit_is_refused():
    with pytest.raises(h.HoldoutError):
        h.commit_time("0" * 40)


def test_the_registered_segment_is_the_one_that_was_decided():
    doc = h.load()
    assert datetime.fromisoformat(doc["start"]) == _t("2026-12-23T00:00:00+08:00")
