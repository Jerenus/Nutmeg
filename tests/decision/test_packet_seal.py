"""分析包旁车的停售指纹（Jun 2026-12-24 同意，26190 起）：停售后只写一次、`results` 不算、
对不上只提醒并写明哪一格、旧期标「无指纹」、计数读数不受影响。"""
import json
from datetime import datetime, timedelta

from typer.testing import CliRunner

from nutmeg.decision import packet_seal as ps
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.cli import app

NEW, OLD = "26190", "26189"
CLOSE = datetime(2026, 12, 29, 22, 0, tzinfo=BJ)
PACKET = {"issue": NEW, "main_shape": {"faces": {"1": "3", "2": "31"}},
          "rows": [{"no": "1", "default": "3", "flags": []}, {"no": "2", "default": "31"}],
          "final": {"t2": [{"no": "2", "note": "原话"}]}}


def _zdir(tmp_path, issue=NEW, packet=PACKET):
    zdir = tmp_path / "zucai"
    zdir.mkdir(exist_ok=True)
    (zdir / f"{issue}-issue.json").write_text(json.dumps({
        "issue_id": issue, "sale_deadline": CLOSE.isoformat(), "matches": [
            {"match_no": n, "home_team": f"主{n}", "away_team": f"客{n}",
             "kickoff_bj": (CLOSE + timedelta(hours=3)).isoformat()}
            for n in range(1, 15)]}), "utf-8")
    _put(zdir, packet, issue)
    return zdir


def _put(zdir, packet, issue=NEW):
    (zdir / f"{issue}-packet.json").write_text(json.dumps(packet, ensure_ascii=False), "utf-8")


def test_the_seal_is_written_once_after_the_deadline(tmp_path):
    zdir = _zdir(tmp_path)
    assert ps.seal(zdir, NEW, now=CLOSE - timedelta(minutes=1)) is None
    assert not ps.seal_path(zdir, NEW).exists()
    assert "停售后 7 分钟" in ps.seal(zdir, NEW, now=CLOSE + timedelta(minutes=7))
    first = ps.seal_path(zdir, NEW).read_bytes()
    _put(zdir, {**PACKET, "rows": []})
    assert ps.seal(zdir, NEW, now=CLOSE + timedelta(minutes=22)) is None
    assert ps.seal_path(zdir, NEW).read_bytes() == first


def test_old_issues_and_missing_packets_get_no_seal(tmp_path):
    zdir = _zdir(tmp_path, OLD)
    assert ps.seal(zdir, OLD, now=CLOSE + timedelta(minutes=7)) is None
    assert ps.compare(zdir, OLD)["state"] == "none"
    assert "无指纹" in ps.check_lines(zdir, OLD)[0]
    zdir = _zdir(tmp_path)
    (zdir / f"{NEW}-packet.json").unlink()
    assert ps.seal(zdir, NEW, now=CLOSE + timedelta(minutes=7)) is None


def test_results_may_be_filled_and_every_other_change_is_named(tmp_path):
    zdir = _zdir(tmp_path)
    ps.seal(zdir, NEW, now=CLOSE + timedelta(minutes=7))
    _put(zdir, {**PACKET, "results": {"1": "3"}})
    assert ps.compare(zdir, NEW)["state"] == "same"
    assert "一致" in ps.check_lines(zdir, NEW)[0]
    # 前面插一行：只有新行算多出来，后面的行照场号认
    _put(zdir, {**PACKET, "rows": [{"no": "9", "default": "1"}, PACKET["rows"][0],
                                   {"no": "2", "default": "310"}], "final": {"t2": []}})
    got = ps.compare(zdir, NEW)
    assert got["changed"] == ["rows[no=2].default"]
    assert got["added"] == ["final.t2", "rows[no=9].default", "rows[no=9].no"]
    assert got["removed"] == ["final.t2[no=2].no", "final.t2[no=2].note"]
    text = "\n".join(ps.check_lines(zdir, NEW))
    assert "⚠️" in text and "rows[no=2].default" in text and "没有改数" in text


def test_the_lineup_job_seals_and_a_dry_run_does_not(tmp_path):
    zdir = _zdir(tmp_path)
    args = ["zucai-lineup-watch", "--data-dir", str(tmp_path), "--issue", NEW,
            "--now", (CLOSE + timedelta(minutes=5)).isoformat()]
    assert CliRunner().invoke(app, [*args, "--dry-run"]).exit_code == 0
    assert not ps.seal_path(zdir, NEW).exists()
    run = CliRunner().invoke(app, args)
    assert run.exit_code == 0 and "旁车指纹已留" in run.output
    assert ps.seal_path(zdir, NEW).exists()


def test_a_broken_packet_does_not_stop_the_lineup_job(tmp_path):
    zdir = _zdir(tmp_path)
    (zdir / f"{NEW}-packet.json").write_text("{", "utf-8")
    run = CliRunner().invoke(app, [
        "zucai-lineup-watch", "--data-dir", str(tmp_path), "--issue", NEW,
        "--now", (CLOSE + timedelta(minutes=5)).isoformat()])
    assert run.exit_code == 0 and "旁车指纹没留成" in run.output


def test_tally_auto_reports_the_seal_and_never_changes_the_counts(tmp_path):
    zdir = _zdir(tmp_path)
    (zdir / "official-results.json").write_text(json.dumps({NEW: " ".join(["3"] * 14)}), "utf-8")

    def tally(name):
        ledger = tmp_path / name
        run = CliRunner().invoke(app, ["retro", "tally", "auto", "--issue", NEW,
                                       "--zucai-dir", str(zdir), "--ledger", str(ledger)])
        assert run.exit_code == 0, run.output
        return run.output, ledger.read_text("utf-8")

    before, rows = tally("a.jsonl")
    assert "无指纹" in before
    ps.seal(zdir, NEW, now=CLOSE + timedelta(minutes=7))
    same, rows_same = tally("b.jsonl")
    assert "一致" in same and rows_same == rows
    doc = json.loads(ps.seal_path(zdir, NEW).read_text("utf-8"))
    doc["leaves"]["rows[no=1].default"] = "x"
    ps.seal_path(zdir, NEW).write_text(json.dumps(doc), "utf-8")
    changed, rows_changed = tally("c.jsonl")
    assert "对不上" in changed and "rows[no=1].default" in changed and rows_changed == rows
