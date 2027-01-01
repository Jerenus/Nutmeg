# ruff: noqa: E501
"""`case_card.py lean`：登记、价、停售三道硬检查；额度闸按固定理由放行；会话失败当场记缺、不重试；旧命令 27003 起不接。"""
import json
from datetime import datetime, timedelta

import pytest

from experiments import case_card as cc
from nutmeg.decision import case_lean as cl
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import CallResult
from tests.experiments.test_case_card import world  # noqa: F401 - 夹具

NOW = datetime(2027, 1, 10, 18, tzinfo=BJ)
SIGNED = "2027-01-02T09:40:00+08:00"
ISSUE = "27003"


class Model:
    def __init__(self, picks=("C1", "C2"), lean="平", fail=()):
        self.picks, self.lean, self.fail, self.seen = picks, lean, list(fail), []

    def __call__(self, system, stdin, *, model, schema, budget_usd, timeout, effort):
        step = "pick" if schema is cc.PICK_SCHEMA else "lean"
        self.seen.append((step, stdin))
        meta = {"cost_usd": 0.1, "model": model}
        if step in self.fail:
            return CallResult(1, "", meta, "limit", "撞上每周额度")
        reply = ({"picks": [{"id": p, "alike": "a", "unlike": "b"} for p in self.picks], "known": [], "note": "差得远"}
                 if step == "pick" else {"lean": self.lean, "sure": "小", "why": "w", "wrong_if": "i"})
        return CallResult(0, json.dumps(reply, ensure_ascii=False), meta, None, "")


@pytest.fixture
def ready(world, monkeypatch):  # noqa: F811
    data, samples = world
    z = data / "zucai"
    ms = [{"match_no": n, "home_team": h, "away_team": a, "competition": "英超", "kickoff_bj": "2027-01-10T23:00:00+08:00"}
          for n, h, a in ((1, "甲", "乙"), (2, "丙", "丁"), (3, "戊", "己"))]
    (z / f"{ISSUE}-issue.json").write_text(json.dumps({"matches": ms, "sale_deadline": "2027-01-10 22:30"}), "utf-8")
    _price(data)
    monkeypatch.setattr("nutmeg.decision.fact_check.issue_research_by_no", lambda *a, **k: {1: data / "t.json", 2: data / "t.json"})
    monkeypatch.setattr(cl, "registered", lambda d: SIGNED)
    return data, samples


def _price(data, at="2027-01-10T17:20:00+08:00"):
    fair = {"home": 0.5, "draw": 0.28, "away": 0.22}
    (data / "zucai" / f"{ISSUE}-legs-base.json").write_text(json.dumps({"built_at": at, "legs": {n: {"fair": fair} for n in "123"}}), "utf-8")


def _run(ready, model, now=NOW, **k):
    data, samples = ready
    return cc.lean(data, ISSUE, samples, call=model, clock=lambda: now, ledger=data / "none.jsonl", **k)


def _sealed(data, name):
    return json.loads((cc.folder(data, ISSUE) / name).read_text("utf-8"))


def test_one_command_picks_everything_then_leans(ready, monkeypatch):
    data, _ = ready
    monkeypatch.setattr(cc, "ask", _stamped(cc.ask))
    m = Model()
    lines = _run(ready, m)
    assert [s for s, _ in m.seen] == ["pick", "pick", "lean", "lean"]                # 全部挑完才翻
    assert "opened" not in m.seen[0][1] and '"opened": "客胜"' in m.seen[2][1]
    assert lines == ["场 1：指平，把握小，已封存", "场 2：指平，把握小，已封存"]
    pack, card = _sealed(data, "pack.json"), _sealed(data, "call-1.json")
    assert (pack["version"], pack["prompt_sha"], pack["registered_at"], pack["price_at"]) == ("cc3", cl.SHA, SIGNED, "2027-01-10T17:20:00+08:00")
    assert card["lean_face"] == "1" and card["case_faces"] == ["0", "0"] and card["kickoff"].startswith("2027-01-10T23")
    cards, gap, why = cl.load(data, ISSUE, "2027-01-10 22:30")
    assert why is None and len(cards) == 2 and gap["3"] == "还没有赛前研究"
    assert "指平，把握小" in "\n".join(cc.show(data, ISSUE))
    before = (cc.folder(data, ISSUE) / "call-1.json").read_bytes()
    _run(ready, m)
    assert len(m.seen) == 4 and (cc.folder(data, ISSUE) / "call-1.json").read_bytes() == before


def _stamped(ask):
    """账上的时刻改成测试里的「现在」，封存时刻才落在停售前。"""
    def wrapped(*a, **k):
        reply, bill = ask(*a, **k)
        return reply, {**bill, "at": NOW.isoformat()}
    return wrapped


def test_it_refuses_before_writing_anything(ready, monkeypatch):
    data, _ = ready
    m = Model()

    def stop(match, **k):
        with pytest.raises(cc.CaseCardError, match=match):
            _run(ready, m, **k)

    stop("停售", now=datetime(2027, 1, 10, 22, 30, tzinfo=BJ))
    stop("不是售日 17:15", now=datetime(2027, 1, 10, 17, 0, tzinfo=BJ))
    _price(data, "2027-01-10T15:04:00+08:00")
    stop("不是售日 17:15")
    _price(data)
    monkeypatch.setattr(cl, "registered", lambda d: (NOW + timedelta(minutes=1)).isoformat())
    stop("不早于现在")

    def unsigned(d):
        raise ValueError("F39 还没登记，不开跑")
    monkeypatch.setattr(cl, "registered", unsigned)
    stop("还没登记")
    monkeypatch.setattr(cl, "registered", lambda d: SIGNED)
    monkeypatch.setattr(cc, "EFFORT", "high")
    stop("换口径")
    monkeypatch.setattr(cc, "EFFORT", cl.EFFORT)
    monkeypatch.setattr(cl, "progress", lambda rows: {"left": 0})
    stop("已经满 480 场")
    assert not m.seen and not cc.folder(data, ISSUE).exists()


def test_without_a_registration_the_real_check_refuses(world):  # noqa: F811
    with pytest.raises(ValueError, match="还没登记"):
        cl.registered(world[0])
    assert not (world[0] / "ontology").exists()


@pytest.mark.parametrize("fail, name", [("pick", "pick-1.json"), ("lean", "call-1.json")])
def test_a_dead_session_is_sealed_missing_and_never_retried(ready, fail, name):
    m = Model(fail=(fail,))
    assert all("缺，" in x and "limit" in x for x in _run(ready, m))
    assert "limit" in _sealed(ready[0], name)["missing"]
    n = len(m.seen)
    m.fail = []
    _run(ready, m)
    assert len(m.seen) == n
    cards, gap, _ = cl.load(ready[0], ISSUE, "2027-01-10 22:30")
    assert cards == [] and "limit" in gap["1"]


def test_no_similar_case_and_bad_answers_are_missing(ready):
    assert all("没找到够像的" in x for x in _run(ready, Model(picks=())))


def test_a_broken_lean_is_missing(ready):
    assert all("倾向或把握写坏了" in x for x in _run(ready, Model(lean="不动")))


def test_a_session_that_runs_past_the_close_does_not_count(ready):
    data, samples = ready
    ticks = iter([NOW, *[NOW] * 4, NOW, datetime(2027, 1, 10, 22, 31, tzinfo=BJ)])
    last = datetime(2027, 1, 10, 22, 31, tzinfo=BJ)
    lines = cc.lean(data, ISSUE, samples, call=Model(), clock=lambda: next(ticks, last), ledger=data / "none.jsonl")
    assert all("停售" in x for x in lines)


def test_old_steps_and_old_issues_are_closed(ready):
    data, samples = ready
    for step in (cc.pick, cc.reveal):
        with pytest.raises(cc.CaseCardError, match="只走 lean"):
            step(data, ISSUE, samples, call=Model(), now=NOW)
    with pytest.raises(cc.CaseCardError, match="27002 不跑"):
        cc.lean_ready(data, "27002", NOW)


@pytest.mark.parametrize("usage, passed", [({"Current week (Fable)": 93}, True), ({}, True), ({"Current week (Fable)": 40}, False)])
def test_the_gate_is_always_passed_with_the_fixed_reason(ready, monkeypatch, usage, passed):
    data, samples = ready
    done = []
    monkeypatch.setattr(cc, "lean_ready", lambda *a, **k: {})
    monkeypatch.setattr(cc, "_open", lambda *a: None)
    monkeypatch.setattr(cc, "lean", lambda *a, **k: done.append(1) or ["好"])
    monkeypatch.setattr("nutmeg.decision.jczq_final_runner._usage", lambda read: (usage, None))
    argv = ["lean", "--issue", ISSUE, "--data-dir", str(data), "--samples", str(samples)]
    assert cc.main(argv) == 2 and not done                                          # 不加 --confirm-usd 不花钱
    assert cc.main([*argv, "--confirm-usd", "--only", "1"]) == 2 and not done
    assert cc.main([*argv, "--confirm-usd", "--gate-pass", "别的理由"]) == 2 and not done
    assert cc.main([*argv, "--confirm-usd"]) == 0 and done
    log = cc.folder(data, ISSUE) / "gate-pass.jsonl"
    assert log.exists() is passed
    if passed:
        row = json.loads(log.read_text("utf-8"))
        assert row["reason"] == "F39 计数期，Jun 2027-01-02 定" and row["usage"] == usage


def test_score_gives_the_issue_table_only_after_the_draw(ready, monkeypatch):
    data, _ = ready
    monkeypatch.setattr(cc, "ask", _stamped(cc.ask))
    _run(ready, Model())
    with pytest.raises(cc.CaseCardError, match="还没有官方彩果"):
        cc.score_lines(data, ISSUE)
    (data / "zucai" / "official-results.json").write_text(json.dumps({ISSUE: " ".join(["1", "3", *["0"] * 12])}), "utf-8")
    text = "\n".join(cc.score_lines(data, ISSUE))
    assert "| 1 | 甲-乙 | 平 | 平 | 小 | 28.0 | 缺 | 缺 | 平 ✓ |" in text and "计 2 场：指的那一面开 1 场，市场预期 0.56 场" in text
