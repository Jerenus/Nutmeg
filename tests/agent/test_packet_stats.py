"""草稿转正（原子、拒过期、拒盲测期、永不覆盖会话的包）与停售后盲测指标。"""
import json
from datetime import datetime
from pathlib import Path

import pytest

from nutmeg.agent.workers import packet_drafter as pd
from nutmeg.agent.workers import packet_stats as st
from nutmeg.decision.bj_time import BJ
from tests.agent.test_packet_drafter import NOW, Caller, _capture, _issue

AFTER = datetime(2026, 11, 18, 9, 0, tzinfo=BJ)


def _ready(tmp_path, mode="live"):
    _issue(tmp_path)
    return pd.run(tmp_path, "26999", now=NOW, mode=mode, call=Caller(), capture=_capture)


def test_promote_is_atomic_marks_provenance_and_refuses_twice(tmp_path):
    report = _ready(tmp_path)
    out = st.promote(tmp_path, "26999", report["run_id"], now=NOW)
    doc = json.loads((tmp_path / "zucai" / "26999-packet.json").read_text("utf-8"))
    assert doc["drafted_by"] == "packet-drafter" and doc["promoted_at"]
    assert "已过" in (tmp_path / "zucai" / "26999-packet.md").read_text("utf-8")
    assert out["copied"]
    with pytest.raises(st.PromoteRefused, match="已存在"):
        st.promote(tmp_path, "26999", report["run_id"], now=NOW)


def test_promote_never_overwrites_a_session_packet(tmp_path):
    report = _ready(tmp_path)
    (tmp_path / "zucai" / "26999-packet.md").write_text("会话手出", "utf-8")
    with pytest.raises(st.PromoteRefused, match="已存在"):
        st.promote(tmp_path, "26999", report["run_id"], now=NOW)
    assert (tmp_path / "zucai" / "26999-packet.md").read_text("utf-8") == "会话手出"
    assert not (tmp_path / "zucai" / "26999-packet.json").exists()   # 半截也不留


def test_promote_refuses_stale_inputs_and_blind_shadow(tmp_path):
    report = _ready(tmp_path, mode="shadow")
    with pytest.raises(st.PromoteRefused, match="盲测"):
        st.promote(tmp_path, "26999", report["run_id"], now=NOW)
    (tmp_path / "zucai" / "26999-research-m5.json").write_text('{"captured_at":"z"}', "utf-8")
    with pytest.raises(st.PromoteRefused, match="输入已变"):
        st.promote(tmp_path, "26999", report["run_id"], now=AFTER)
    assert not (tmp_path / "zucai" / "26999-packet.json").exists()


def test_promote_refuses_failed_or_unknown_runs(tmp_path):
    _issue(tmp_path)
    failed = pd.run(tmp_path, "26999", now=NOW, mode="live",
                    call=Caller(fail=("schema", "x")), capture=_capture)
    with pytest.raises(st.PromoteRefused, match="不能转正"):
        st.promote(tmp_path, "26999", failed["run_id"], now=NOW)
    with pytest.raises(st.PromoteRefused, match="没有草稿"):
        st.promote(tmp_path, "26999", "nope", now=NOW)


def test_draft_stats_counts_cells_against_outcomes(tmp_path):
    report = _ready(tmp_path, mode="shadow")
    run_dir = Path(report["dir"])
    final = json.loads((run_dir / "26999-packet.json").read_text("utf-8"))
    final["rows"][0]["default"] = "31"                                  # 人把单改成双
    final.pop("drafted_by")
    (tmp_path / "zucai" / "26999-packet.json").write_text(json.dumps(final, ensure_ascii=False),
                                                          "utf-8")
    (tmp_path / "zucai" / "official-results.json").write_text(
        json.dumps({"26999": "1 " + "0 " * 12 + "0"}), "utf-8")         # 官方串带空格
    out = st.draft_stats(tmp_path, "26999", now=AFTER)
    assert out["blind"] is True and out["cells"]["total"] > 0
    assert out["on_time"] is True and out["lead_hours"] >= 6          # 09:00 起草、22:00 停售
    assert out["cells"]["changed"] >= 1 and out["outcome"]["human_fixed"] == 1
    assert 0 <= out["cells"]["ci"][0] <= out["cells"]["agree_rate"] <= out["cells"]["ci"][1]
    with pytest.raises(st.PromoteRefused, match="停售后"):
        st.draft_stats(tmp_path, "26999", now=NOW)


def test_wilson():
    assert st.wilson(0, 0) == (0.0, 1.0)
    lo, hi = st.wilson(8, 10)
    assert 0.44 < lo < 0.5 and 0.94 < hi < 0.97
