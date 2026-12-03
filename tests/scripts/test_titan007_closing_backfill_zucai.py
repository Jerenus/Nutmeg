"""足彩期次的收盘价回填：开球前抓到的那一份不是收盘价，开球后要重抓（2026-12-03）。

起因：`collect_zucai` 见到场次已在文件里就跳过，而第一次抓发生在截止日上午备料时——
足彩独有场的「收盘价」因此一直是开球前约 16 小时的价（决策样本表里 124 场）。"""
import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "closing_backfill", ROOT / "scripts" / "titan007_closing_backfill.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

BJ = mod.BJ


def _world(tmp_path, *, kickoffs: dict[int, datetime], fetched: dict[int, datetime]) -> Path:
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "26999-odds-intl.json").write_text(json.dumps({"matches": [
        {"match_no": no, "titan007_match_id": f"id-{no}"} for no in kickoffs]}), encoding="utf-8")
    (zdir / "26999-issue.json").write_text(json.dumps({"matches": [
        {"match_no": no, "kickoff_bj": when.astimezone(BJ).strftime("%Y-%m-%d %H:%M")}
        for no, when in kickoffs.items()]}), encoding="utf-8")
    (zdir / "26999-closing-odds.json").write_text(json.dumps({
        str(no): {"match_id": f"id-{no}", "fetched_at": when.astimezone(UTC).isoformat(),
                  "sharp": {"tag": "old"}} for no, when in fetched.items()}), encoding="utf-8")
    return zdir


def _fake_fetch(calls):
    def fetch(client, match_id, sleep_s):
        calls.append(match_id)
        return {"match_id": match_id, "fetched_at": datetime.now(UTC).isoformat(),
                "sharp": {"tag": "new"}}, True
    return fetch


def test_entries_fetched_before_kickoff_are_refetched_once_the_match_is_over(tmp_path, monkeypatch):
    now = datetime.now(BJ)
    zdir = _world(
        tmp_path,
        kickoffs={1: now - timedelta(hours=20),      # 踢完了，文件里那份是开球前抓的 → 重抓
                  2: now - timedelta(hours=20),      # 踢完了，文件里那份是开球后抓的 → 不动
                  3: now + timedelta(hours=6),       # 还没踢，文件里已有赛前那份 → 不动
                  4: now - timedelta(minutes=30)},   # 刚开球，收盘价还没定 → 先不动
        fetched={1: now - timedelta(hours=36), 2: now - timedelta(hours=10),
                 3: now - timedelta(hours=2), 4: now - timedelta(hours=5)})
    calls = []
    monkeypatch.setattr(mod, "_fetch_entry", _fake_fetch(calls))

    stats = mod.collect_zucai(zucai_dir=zdir, sleep_s=0, limit=None, issues=None, dry_run=False,
                              client=object())

    assert calls == ["id-1"]
    assert stats["refetched"] == 1 and stats["skipped"] == 3
    doc = json.loads((zdir / "26999-closing-odds.json").read_text("utf-8"))
    assert doc["1"]["sharp"] == {"tag": "new"}
    assert [doc[k]["sharp"]["tag"] for k in ("2", "3", "4")] == ["old"] * 3


def test_without_a_kickoff_time_existing_entries_are_left_alone(tmp_path, monkeypatch):
    now = datetime.now(BJ)
    zdir = _world(tmp_path, kickoffs={1: now - timedelta(hours=20)},
                  fetched={1: now - timedelta(hours=36)})
    (zdir / "26999-issue.json").unlink()            # 没有开球时间可查 → 维持旧行为
    calls = []
    monkeypatch.setattr(mod, "_fetch_entry", _fake_fetch(calls))
    stats = mod.collect_zucai(zucai_dir=zdir, sleep_s=0, limit=None, issues=None, dry_run=False,
                              client=object())
    assert calls == [] and stats["skipped"] == 1 and stats["refetched"] == 0
