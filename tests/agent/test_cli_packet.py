"""`nutmeg packet …`：开关 off 一律不真调（--manual 也一样）、档位取 min(参数, 设置)、
--manual 真调用要 --confirm-usd、promote 不覆盖会话的包。"""
from datetime import datetime

import pytest
from typer.testing import CliRunner

from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.cli import app
from tests.agent.test_packet_drafter import _issue


@pytest.fixture(autouse=True)
def _frozen_now(monkeypatch):
    """夹具的截止是写死的 2026-11-17 22:00；命令读真时钟，过了那天就全成「离截止太近」。"""
    import nutmeg.interfaces.cli.packet as cli_packet

    monkeypatch.setattr(cli_packet, "_now", lambda: datetime(2026, 11, 16, 12, 0, tzinfo=BJ))


def test_draft_refuses_when_off_and_dry_run_is_free(tmp_path, monkeypatch):
    _issue(tmp_path)
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "off")
    r = CliRunner().invoke(app, ["packet", "draft", "--issue", "26999", "--data-dir",
                                 str(tmp_path)])
    assert r.exit_code == 2 and "未启用" in r.output
    r = CliRunner().invoke(app, ["packet", "draft", "--issue", "26999", "--dry-run", "--manual",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert '"dry_run"' in r.output
    assert not (tmp_path / "zucai" / "drafts").exists() and not (tmp_path / "agent").exists()


def test_manual_cannot_bypass_the_off_switch(tmp_path, monkeypatch):
    """评审修订（2026-11-17）：开关 off 时 --manual 也不真调，带不带 --confirm-usd 都退 2。"""
    import nutmeg.agent.workers.packet_drafter as pd

    _issue(tmp_path)
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "off")
    seen = []
    monkeypatch.setattr(pd, "run", lambda d, i, **kw: seen.append(kw) or {"status": "ready"})
    for extra in ([], ["--confirm-usd", "999"]):
        r = CliRunner().invoke(app, ["packet", "draft", "--issue", "26999", "--manual", *extra,
                                     "--data-dir", str(tmp_path)])
        assert r.exit_code == 2 and "未启用" in r.output
    assert seen == []


def test_shadow_setting_never_runs_live(tmp_path, monkeypatch):
    import nutmeg.agent.workers.packet_drafter as pd

    _issue(tmp_path)
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "shadow")
    seen = {}
    monkeypatch.setattr(pd, "run", lambda d, i, **kw: seen.update(kw) or {"status": "dry_run"})
    CliRunner().invoke(app, ["packet", "draft", "--issue", "26999", "--mode", "live",
                             "--data-dir", str(tmp_path)])
    assert seen["mode"] == "shadow"


def test_manual_real_run_needs_an_explicit_spend_confirmation(tmp_path, monkeypatch):
    """开关开着时 --manual 真调用必须当次写明肯花多少：不带 --confirm-usd 或给的数小于最坏成本
    → 退 2，只有零成本的预演。"""
    import nutmeg.agent.workers.packet_drafter as pd

    _issue(tmp_path)
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "shadow")
    seen = []

    def fake(d, i, **kw):
        seen.append(kw)
        return {"status": "dry_run", "usd_cap": 13.2} if kw.get("dry_run") else {"status": "ready"}

    monkeypatch.setattr(pd, "run", fake)
    r = CliRunner().invoke(app, ["packet", "draft", "--issue", "26999", "--manual",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 2 and "--confirm-usd" in r.output
    r = CliRunner().invoke(app, ["packet", "draft", "--issue", "26999", "--manual",
                                 "--confirm-usd", "5", "--data-dir", str(tmp_path)])
    assert r.exit_code == 2
    assert all(kw.get("dry_run") for kw in seen)                   # 至今只有零成本的预演
    r = CliRunner().invoke(app, ["packet", "draft", "--issue", "26999", "--manual",
                                 "--confirm-usd", "13.2", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and seen[-1].get("manual") is True and not seen[-1].get("dry_run")


def test_promote_refuses_when_live_exists(tmp_path):
    _issue(tmp_path)
    (tmp_path / "zucai" / "26999-packet.md").write_text("会话", "utf-8")
    r = CliRunner().invoke(app, ["packet", "promote", "--issue", "26999", "--run", "nope",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 1 and "拒绝" in r.output
    assert (tmp_path / "zucai" / "26999-packet.md").read_text("utf-8") == "会话"


def test_drafts_hides_shadow_paths_before_close(tmp_path, monkeypatch):
    from datetime import datetime

    import nutmeg.agent.workers.packet_drafter as pd
    import nutmeg.interfaces.cli.packet as cli_packet
    from nutmeg.agent import events
    from nutmeg.decision.bj_time import BJ
    from tests.agent.test_packet_drafter import NOW, Caller, _capture

    _issue(tmp_path)
    report = pd.run(tmp_path, "26999", now=NOW, mode="shadow", call=Caller(), capture=_capture)
    monkeypatch.setattr(cli_packet, "_now", lambda: datetime(2026, 11, 17, 12, 0, tzinfo=BJ))
    r = CliRunner().invoke(app, ["packet", "drafts", "--issue", "26999", "--data-dir",
                                 str(tmp_path)])
    assert "盲测中" in r.output and report["dir"] not in r.output
    r = CliRunner().invoke(app, ["packet", "drafts", "--issue", "26999", "--reveal",
                                 "--data-dir", str(tmp_path)])
    assert report["dir"] in r.output
    assert events.after(tmp_path, 0)[-1].topic == "packet.draft.revealed"
