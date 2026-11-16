"""钱包对账（类 Super-agent S3）：快照只追加、对账只读、差额只提示不改账。"""
import hashlib
import json
from datetime import datetime

import pytest
from typer.testing import CliRunner

from nutmeg.agent import cards, events, wallet
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.cli import app
from tests.decision.test_account_slip_book import _slip

NOW = datetime(2026, 11, 17, 21, 0, tzinfo=BJ)


def _pay(root, sid, payout, stake=2):
    path = root / "scoreboard.json"
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"tickets": {}}
    doc["tickets"][sid] = {"net": payout - stake, "stake": stake,
                           "slips": [{"id": sid, "stake": stake, "payout": payout}]}
    path.write_text(json.dumps(doc), encoding="utf-8")


def _tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_two_snapshots_reconcile_new_stakes_and_settled_payouts(tmp_path):
    _slip(tmp_path, "R1", "renjiu", "2026-11-16", issue="26165")      # 第一次快照时待结
    wallet.snapshot(tmp_path, 1000, at="2026-11-16T20:00:00+08:00")
    _slip(tmp_path, "R2", "renjiu", "2026-11-17", issue="26166")      # 之后新买 ¥2
    _pay(tmp_path, "R1", 50)                                          # R1 派奖 ¥50
    wallet.snapshot(tmp_path, 1048, at="2026-11-17T20:00:00+08:00")
    check = wallet.status(tmp_path)["check"]
    assert (check["stakes"], check["payouts"], check["expected"]) == (2.0, 50.0, 1048.0)
    assert check["ok"] and check["new"] == ["R2"] and check["settled"] == ["R1"]
    assert [e.topic for e in events.after(tmp_path, 0)].count("wallet.snapshot") == 2


def test_bought_and_settled_between_snapshots_counts_both(tmp_path):
    wallet.snapshot(tmp_path, 1000, at="2026-11-16T20:00:00+08:00")
    _slip(tmp_path, "R3", "renjiu", "2026-11-16", issue="26165")
    _pay(tmp_path, "R3", 0)
    _slip(tmp_path, "R4", "renjiu", "2026-11-17", issue="26166")
    wallet.snapshot(tmp_path, 996, at="2026-11-17T20:00:00+08:00")
    state = wallet.status(tmp_path)
    check = state["check"]
    assert (check["new"], check["settled"], check["expected"]) == (["R3", "R4"], ["R3"], 996.0)
    assert check["ok"] and state["latest"]["pending"] == ["R4"]
    _pay(tmp_path, "R4", 10)                                          # 第二次快照之后才派奖
    now = wallet.status(tmp_path)["now"]
    assert (now["new"], now["settled"], now["expected"]) == ([], ["R4"], 1006.0)


def test_mismatch_is_reported_not_corrected(tmp_path):
    _slip(tmp_path, "R1", "renjiu", "2026-11-16", issue="26165")
    wallet.snapshot(tmp_path, 1000, at="2026-11-16T20:00:00+08:00")
    wallet.snapshot(tmp_path, 990, at="2026-11-17T20:00:00+08:00", note="提现？")
    before = _tree(tmp_path)
    check = wallet.status(tmp_path)["check"]
    assert check["diff"] == -10.0 and not check["ok"] and check["note"] == "提现？"
    card = cards.wallet_card(tmp_path, now=NOW)
    r = CliRunner().invoke(app, ["wallet", "status", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "⚠️对不上" in r.output and "新登记：无；结掉：无" in r.output
    assert _tree(tmp_path) == before            # 对账、读卡、status 一个字节都不写
    steps = {name: (done, note) for name, done, note in card.steps}
    assert steps["对账"] == (False, "差 -10.00") and card.stage == "对账"
    assert any(w.startswith("钱包对不上 -10.00 元") for w in card.waiting)


def test_snapshot_appends_only_its_own_ledger(tmp_path):
    _slip(tmp_path, "R1", "renjiu", "2026-11-16", issue="26165")
    _pay(tmp_path, "R0", 0)
    before = _tree(tmp_path)
    row = wallet.snapshot(tmp_path, 1000, at="2026-11-17 20:00", note="首报")
    after = _tree(tmp_path)
    changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    assert {k for k in changed if not k.startswith("agent/events.db")} == {
        "wallet/snapshots.jsonl"}
    assert (row["at"], row["known"], row["pending"]) == (
        "2026-11-17T20:00:00+08:00", ["R1"], ["R1"])
    (event,) = [e for e in events.after(tmp_path, 0) if e.topic == "wallet.snapshot"]
    assert event.thread == "wallet:2026-11" and event.payload["balance"] == 1000.0
    assert event.occurred_at == row["at"]


@pytest.mark.parametrize("balance", [-1, float("nan"), float("inf")])
def test_bad_balance_is_rejected_and_nothing_is_written(tmp_path, balance):
    with pytest.raises(ValueError):
        wallet.snapshot(tmp_path, balance)
    with pytest.raises(ValueError):
        wallet.snapshot(tmp_path, 100, at="昨晚")
    assert list(tmp_path.iterdir()) == []


def test_status_on_an_empty_data_dir_creates_nothing(tmp_path):
    assert wallet.status(tmp_path) == {"latest": None, "check": None, "now": None}
    assert wallet.snapshots(tmp_path) == []
    assert list(tmp_path.iterdir()) == []


def test_wallet_card_on_an_empty_data_dir(tmp_path):
    card = cards.wallet_card(tmp_path, now=NOW)
    steps = {name: (done, note) for name, done, note in card.steps}
    assert steps["余额快照"] == (False, "未报（nutmeg wallet snapshot --balance <元>）")
    assert steps["对账"] == (True, "不足两次快照")
    assert steps["泳道"][1].endswith("arena ¥0（全程虚拟）")
    assert card.thread == "wallet:2026-11" and card.stage == "余额快照" and card.waiting == []
    wallet.snapshot(tmp_path, 1000, at="2026-11-17T20:00:00+08:00")
    card = cards.wallet_card(tmp_path, now=NOW)
    steps = {name: (done, note) for name, done, note in card.steps}
    assert steps["余额快照"] == (True, "11-17 20:00 ¥1,000.00；此刻应有 ¥1,000.00")
    assert card.stage == "正常" and card.waiting == []


def test_cli_snapshot_and_status(tmp_path):
    r = CliRunner().invoke(app, ["wallet", "status", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "还没报过余额" in r.output
    r = CliRunner().invoke(app, ["wallet", "snapshot", "--balance", "1000",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "¥1,000.00" in r.output
    r = CliRunner().invoke(app, ["wallet", "status", "--data-dir", str(tmp_path)])
    assert "此刻应有 ¥1,000.00" in r.output and "arena ¥0" in r.output
    r = CliRunner().invoke(app, ["wallet", "snapshot", "--balance", "-5",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 2 and "wallet error" in r.output
    assert len(wallet.snapshots(tmp_path)) == 1


def test_backfilled_snapshot_only_counts_slips_placed_by_its_time(tmp_path):
    """补记（--at）取 placed_at 不晚于 at 的票：之后才买的票不算「当时已买」。"""
    wallet.snapshot(tmp_path, 1000, at="2026-11-17T20:00:00+08:00")
    _slip(tmp_path, "J1", "jczq", "2026-11-18T10:00")              # 补记时刻之后才买
    row = wallet.snapshot(tmp_path, 1000, at="2026-11-18T08:00")
    assert (row["known"], row["pending"]) == ([], [])
    check = wallet.status(tmp_path)["check"]
    assert check["ok"] and check["new"] == [] and check["expected"] == 1000.0


def test_backfill_older_than_latest_does_not_become_latest(tmp_path):
    """补记一个比现有快照更早的时刻：按 at 排序，最近一次仍是时间上最晚的那次。"""
    wallet.snapshot(tmp_path, 1000, at="2026-11-17T20:00:00+08:00")
    wallet.snapshot(tmp_path, 1000, at="2026-11-10T20:00")
    assert [r["at"][:10] for r in wallet.snapshots(tmp_path)] == ["2026-11-10", "2026-11-17"]
    state = wallet.status(tmp_path)
    assert state["latest"]["at"] == "2026-11-17T20:00:00+08:00"
    check = state["check"]
    assert (check["from"][:10], check["to"][:10]) == ("2026-11-10", "2026-11-17")
    assert check["ok"] and check["diff"] == 0.0
    card = cards.wallet_card(tmp_path, now=NOW)
    assert card.waiting == [] and card.stage == "正常"
