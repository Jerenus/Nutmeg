"""每个接缝写什么：线程键与载荷。全部旁路。"""
from types import SimpleNamespace as NS

from nutmeg.agent import emitters, events


def _topics(root):
    return [(e.topic, e.thread) for e in events.after(root, 0)]


def test_ops_prep_research_factcheck(tmp_path):
    emitters.ops_segment(tmp_path, NS(exit=1, label="zucai.prep", step=1, n=1, secs=2.0,
                                      tail="boom", ts="2026-11-17T11:00:05+08:00"))
    emitters.prep_done(tmp_path, "26166", "morning", prep_path="p", diff_path=None)
    out = tmp_path / "zucai" / "26166-research-m3.json"
    emitters.research_done(tmp_path, out, {"name": "甲-乙", "coverage": {"converged": True}},
                           day="2026-11-17")
    emitters.factcheck_done(out, {"anchor_side": "home"}, {"checks": [
        {"side": "home", "claim": "x", "verdict": "contradicted", "published": "2026-11-17"},
        {"side": "away", "claim": "y", "verdict": "confirmed"}]})
    assert _topics(tmp_path) == [("ops.run.failed", "ops"), ("zucai.prep", "zucai:26166"),
                                 ("research.done", "zucai:26166"),
                                 ("factcheck.done", "zucai:26166")]
    last = events.after(tmp_path, 0)[-1].payload
    assert last["anchor"] == "home" and [h["side"] for h in last["contradicted"]] == ["home"]


def test_slips_proposals_prizes_results_notify(tmp_path):
    slip = NS(issue="", placed_at="2026-11-17T10:00", slip_id="J1", channel="jczq",
              stake_yuan=100, purchased=True)
    emitters.slip_registered(tmp_path, slip)
    emitters.slip_previewed(tmp_path, placed_at="2026-11-17", channel="renjiu", issue="26166",
                            stake=256, vetoed=False)
    emitters.proposal_event(tmp_path, {"op": "create", "id": "P-1", "title": "t"})
    zdir = tmp_path / "zucai"
    issues = {"26165": {"renjiu": {"stake_amount": 1.0}}, "26164": {}}
    emitters.prizes_added(zdir, issues, before={"26164"})
    emitters.prizes_added(zdir, issues, before={"26164"})          # 同一期不记两次
    draw = NS(issue="26165", draw_date="2026-11-18", results={str(i): "3" for i in range(1, 15)})
    emitters.official_results(zdir, draw)
    emitters.notify_logged(tmp_path / "notifications" / "ledger.jsonl", kind="k", key="x",
                           error=None)
    emitters.notify_logged(tmp_path / "elsewhere.jsonl", kind="k", key="x", error=None)  # 认不出根
    assert _topics(tmp_path) == [
        ("slip.registered", "jczq:2026-11-17"), ("slip.previewed", "zucai:26166"),
        ("proposal.create", "inbox"), ("zucai.prizes.official", "zucai:26165"),
        ("zucai.results.official", "zucai:26165"), ("notify.sent", "notify")]


def test_a_broken_host_object_never_escapes_the_seam(tmp_path, capsys):
    emitters.slip_registered(tmp_path, object())                 # 没有任何票据属性
    emitters.ops_segment(tmp_path, None)
    assert "事件账没记上" in capsys.readouterr().err


def test_storage_failure_is_swallowed(tmp_path, capsys):
    blocker = tmp_path / "root"
    blocker.write_text("不是目录", encoding="utf-8")             # agent/events.db 建不出来
    emitters.prep_done(blocker, "26166", "morning")
    assert "事件账没记上" in capsys.readouterr().err


def test_overlap_research_also_lands_on_the_issue_thread(tmp_path):
    out = tmp_path / "jczq" / "daily" / "2026-11-17" / "research-周二009.json"
    emitters.research_done(tmp_path, out, {"name": "x"}, day="2026-11-17", also=["zucai:26999"])
    assert _topics(tmp_path) == [("research.done", "jczq:2026-11-17"),
                                 ("research.done", "zucai:26999")]
