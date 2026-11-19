# tests/decision/test_workbench.py
from nutmeg.decision.workbench import append_event, read_events


def _daily(tmp_path, date="2026-07-08"):
    d = tmp_path / "daily" / date
    d.mkdir(parents=True)
    return tmp_path, date


def test_append_and_read_events_roundtrip(tmp_path):
    out, date = _daily(tmp_path)
    append_event(out, date, {"kind": "attention", "id": "A1", "match": "哈马比 vs 卡尔马"})
    append_event(out, date, {"kind": "read_draft", "id": "D1", "obj_id": "O1",
                             "payload": {"belief": {"home": 0.46}}})
    events = read_events(out, date)
    assert [e["kind"] for e in events] == ["attention", "read_draft"]
    assert events[1]["payload"]["belief"]["home"] == 0.46
    assert [e["seq"] for e in events] == [1, 2]            # 每条带自增 seq
