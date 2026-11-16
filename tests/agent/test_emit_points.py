"""调用点接线：真实函数跑一遍，事件账里应该出现对应事件。"""
import json
import subprocess
from datetime import datetime
from pathlib import Path

from nutmeg.agent import events
from nutmeg.decision.bj_time import BJ


def _topics(root: Path) -> list[str]:
    return [e.topic for e in events.after(root, 0)]


def test_ops_run_records_each_segment(tmp_path):
    from nutmeg.decision.ops_run import run_job

    codes = iter([0, 2])
    run_job("x.job", ["a", "b"], data_dir=tmp_path, cwd=tmp_path, echo=lambda s: None,
            echo_err=lambda s: None,
            runner=lambda cmd: subprocess.CompletedProcess(cmd, next(codes), "", ""))
    assert _topics(tmp_path) == ["ops.run.ok", "ops.run.failed"]


def test_proposals_and_notify_record(tmp_path):
    from nutmeg.decision.proposals import propose
    from nutmeg.notifications.notify import notify
    from tests.notifications.test_notify import FakeClient

    propose(tmp_path, title="t", body="b")
    notify("k", "key", "fp", "hi", client=FakeClient(), chat_ids=[1],   # 假客户端：测试绝不真推
           ledger=tmp_path / "notifications" / "ledger.jsonl", sleep=lambda _s: None)
    assert _topics(tmp_path) == ["proposal.create", "notify.sent"]


def test_slip_register_and_preview_record(tmp_path):
    from nutmeg.decision.betslip import BetSlip, SlipLeg, register_slip
    from nutmeg.decision.day_decisions import log_preview

    legs = [SlipLeg(key=str(i), market="had", selections=("home",),
                    fair={"home": 0.6, "draw": 0.25, "away": 0.15}) for i in range(1, 10)]
    slip = BetSlip(slip_id="R1", channel="renjiu", placed_at="2026-11-17", legs=legs,
                   faces={str(i): "3" for i in range(1, 10)}, issue="26166")
    register_slip(tmp_path, slip)
    log_preview(tmp_path, placed_at="2026-11-17", channel="renjiu", issue="26166", keys=["1"],
                stake=2, vetoed=False, now=datetime.now(BJ))
    assert [(e.topic, e.thread) for e in events.after(tmp_path, 0)] == [
        ("slip.registered", "zucai:26166"), ("slip.previewed", "zucai:26166")]


def test_prizes_cache_and_official_results_record(tmp_path):
    from nutmeg.decision.zucai_official import OfficialDraw, record_official_result
    from nutmeg.gym.prizes import build_prize_cache
    from tests.gym.test_prizes import ITEM

    zdir = tmp_path / "zucai"
    build_prize_cache(zdir, fetcher=lambda url: {"value": {"list": [ITEM]}}, page_size=1)
    build_prize_cache(zdir, fetcher=lambda url: {"value": {"list": [ITEM]}}, page_size=1)
    draw = OfficialDraw(issue="26127", draw_date="2026-09-18",
                        results={str(i): "3" for i in range(1, 15)}, renjiu=None,
                        sfc_first=None, sfc_second=None, sale_amount_rj=None)
    record_official_result(draw, zdir)
    assert _topics(tmp_path) == ["zucai.prizes.official", "zucai.results.official"]


def test_fact_check_records_under_the_issue_thread(tmp_path):
    from nutmeg.decision.fact_check import check_file
    from tests.decision.test_fact_check import RESEARCH

    path = tmp_path / "zucai" / "26999-research-m1.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    reply = {"checks": [{"i": i, "verdict": "confirmed"} for i in range(3)]}
    check_file(path, claude=lambda p, s: (0, json.dumps(reply), {}))
    assert [(e.topic, e.thread) for e in events.after(tmp_path, 0)] == [
        ("factcheck.done", "zucai:26999")]
