from nutmeg.decision.research_ledger import ResearchRunLedger


def _run(run_id: str, code: str, status: str) -> dict:
    return {
        "run_id": run_id,
        "idempotency_key": f"key:{run_id}",
        "day": "2026-09-19",
        "budget": 1,
        "concurrency": 1,
        "started_at": f"2026-09-19T10:0{run_id[-1]}:00+08:00",
        "finished_at": f"2026-09-19T10:0{run_id[-1]}:01+08:00",
        "matches": [{"code": code, "status": status}],
    }


def test_two_runs_append_and_daily_projection_keeps_both(tmp_path):
    ledger = ResearchRunLedger(tmp_path / "daily" / "2026-09-19")

    ledger.append(_run("run-1", "周六001", "done"))
    ledger.append(_run("run-2", "周六029", "done"))

    assert [row["run_id"] for row in ledger.runs()] == ["run-1", "run-2"]
    projection = ledger.daily_projection()
    assert projection["run_count"] == 2
    assert {row["code"] for row in projection["matches"]} == {"周六001", "周六029"}
    assert {row["run_id"] for row in projection["matches"]} == {"run-1", "run-2"}


def test_same_idempotency_key_does_not_append_twice(tmp_path):
    ledger = ResearchRunLedger(tmp_path / "daily" / "2026-09-19")
    run = _run("run-1", "周六001", "done")

    first = ledger.append(run)
    replay = ledger.append(run)

    assert replay == first
    assert len(ledger.runs()) == 1


def test_atomic_write_replaces_whole_files_and_leaves_no_temp(tmp_path):
    from nutmeg.decision.files import write_text_atomic as _atomic_text_write
    from nutmeg.decision.research_ledger import _atomic_json_write

    target = tmp_path / "nested" / "reads.json"
    _atomic_json_write(target, [{"名": "甲"}])
    assert target.read_text(encoding="utf-8") == '[\n {\n  "名": "甲"\n }\n]'
    _atomic_text_write(target, "第二版\n")
    assert target.read_text(encoding="utf-8") == "第二版\n"
    assert [p.name for p in target.parent.iterdir()] == ["reads.json"]


def test_atomic_write_keeps_the_old_file_when_the_new_one_cannot_be_built(tmp_path):
    import pytest

    from nutmeg.decision.research_ledger import _atomic_json_write

    target = tmp_path / "board.json"
    target.write_text('{"旧": 1}', encoding="utf-8")

    with pytest.raises(TypeError):
        _atomic_json_write(target, {"坏": object()})

    assert target.read_text(encoding="utf-8") == '{"旧": 1}'
    assert [p.name for p in tmp_path.iterdir()] == ["board.json"]


def test_atomic_write_gives_new_files_the_ordinary_permissions(tmp_path):
    """临时文件默认是 0600；换名后数据文件不该悄悄变成只有属主可读。"""
    import os
    import stat

    from nutmeg.decision.research_ledger import _atomic_json_write

    plain = tmp_path / "plain.json"
    plain.write_text("{}", encoding="utf-8")
    target = tmp_path / "atomic.json"
    _atomic_json_write(target, {})

    assert stat.S_IMODE(os.stat(target).st_mode) == stat.S_IMODE(os.stat(plain).st_mode)
