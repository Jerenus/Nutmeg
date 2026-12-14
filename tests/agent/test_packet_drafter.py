"""分析包起草员：预检、输入哈希、逐行校验（④⑤ 只许降）、编排（预算硬上界、只写草稿目录、
登录/额度中止降级、开关是真调模型的最后一道闸）。测试一律注入 call=（conftest 有保险丝）。"""
import hashlib
import json
from datetime import datetime
from pathlib import Path

from nutmeg.agent import budget, events
from nutmeg.agent.workers import packet_drafter as pd
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import CallResult
from tests.agent.test_cards import _issue as _card_issue

NOW = datetime(2026, 11, 17, 9, 0, tzinfo=BJ)        # 停售 2026-11-17 22:00：离停售 13 小时
ROW = {"conds": [{"no": i, "mark": "✓", "why": "x"} for i in range(1, 6)], "anchor": "齐",
       "hole": "无", "flip": "客·弱·价内 → 0", "consistency": "同向", "crowd": None,
       "converged": True, "watch": "门将", "unknowable": "名单 02:45 出",
       "c1": {"path": "p", "move": "m", "q3a": "✗", "fav": "f", "weak_check": "w"},
       "evidence_md": "证据", "rule_b_coin": False}


def _issue(root, issue="26999", deadline="2026-11-17 22:00"):
    """状态卡的期次夹具，腿表改成三面和为 1（场 1 B 档 70/18/12，其余 D 档 40/30/30）。"""
    z = _card_issue(root, issue=issue, deadline=deadline)
    legs = {str(i): {"fair": ({"home": 0.70, "draw": 0.18, "away": 0.12} if i == 1
                              else {"home": 0.40, "draw": 0.30, "away": 0.30})}
            for i in range(1, 15)}
    legs["1"] |= {"anchor_integrity": "pass", "license_questions": {"q5_no_rotation_window": True}}
    (z / f"{issue}-legs-base.json").write_text(json.dumps({"legs": legs}), encoding="utf-8")
    return z


SHAPES = {"logic": ["钱押在…", "两两同死…", "至少中一张…", "本质上是…"], "notes": ""}


def test_effective_mode_never_exceeds_the_setting():
    assert pd.effective_mode("live", manual=False, setting="shadow") == "shadow"
    assert pd.effective_mode(None, manual=False, setting="live") == "live"
    assert pd.effective_mode("live", manual=False, setting="off") == "off"
    assert pd.effective_mode("live", manual=True, setting="live") == "shadow"   # manual 最高 shadow
    assert pd.effective_mode(None, manual=True, setting="off") == "off"         # manual 绕不过 off


def test_preflight_reasons(tmp_path):
    _issue(tmp_path)
    assert pd.preflight(tmp_path, "26999", now=NOW, mode="off").reason == "flag_off"
    assert pd.preflight(tmp_path, "26999", now=NOW, mode="shadow") is None
    late = datetime(2026, 11, 17, 20, 0, tzinfo=BJ)
    assert pd.preflight(tmp_path, "26999", now=late, mode="shadow").reason == "too_close"
    (tmp_path / "zucai" / "26999-packet.md").write_text("会话的包", "utf-8")
    assert pd.preflight(tmp_path, "26999", now=NOW, mode="live").reason == "live_packet_exists"
    assert pd.preflight(tmp_path, "26999", now=NOW, mode="shadow") is None


def test_gather_and_input_hash_change_when_research_changes(tmp_path):
    z = _issue(tmp_path)
    inputs = pd.gather(tmp_path, "26999", now=NOW)
    assert len(inputs.matches) == 14 and inputs.matches[0].tier == "B"
    assert inputs.matches[0].anchor_contradicted == ["x"]           # _issue 给 m1 写了锚方反证
    h1 = pd.input_hash(inputs)
    (z / "26999-research-m5.json").write_text(json.dumps({"captured_at": "y"}), "utf-8")
    assert pd.input_hash(pd.gather(tmp_path, "26999", now=NOW)) != h1


def test_gather_reads_polymarket_rows_keyed_by_match_no(tmp_path):
    z = _issue(tmp_path)
    (z / "26999-polymarket.json").write_text(json.dumps(
        {"snapshots": [{"rows": {"3": {"volume": 30000.0}}}]}), "utf-8")
    inputs = pd.gather(tmp_path, "26999", now=NOW)
    assert inputs.matches[2].crowd_row == {"volume": 30000.0}


def test_validate_row_c_tier_marks_one_and_two_by_code(tmp_path):
    """2026-12-14：C 档 ①② 由代码判（研究保面≠市场第二面；PM 热门面 +2pp 且有量），模型改不了。"""
    z = _issue(tmp_path)
    legs = json.loads((z / "26999-legs-base.json").read_text("utf-8"))
    legs["legs"]["2"] = {"fair": {"home": 0.50, "draw": 0.28, "away": 0.22},
                         "research_stance": {"face": "3", "cover": "1"}}
    (z / "26999-legs-base.json").write_text(json.dumps(legs), "utf-8")
    m = pd.gather(tmp_path, "26999", now=NOW).matches[1]
    m.tier = "C"
    row, lint = pd.validate_row(ROW, m)
    assert row["marks"]["1"] == "✗" and row["marks"]["2"] == "✗"
    assert any("C 档 ①" in x for x in lint) and any("C 档 ②" in x for x in lint)
    assert "研究保 1＝市场第二面" in row["cond"] and "PM 无此场" in row["cond"]


def test_validate_row_forces_q4_down_and_computes_k_and_default(tmp_path):
    _issue(tmp_path)
    m = pd.gather(tmp_path, "26999", now=NOW).matches[0]          # B 档、锚方有反证
    row, lint = pd.validate_row(ROW, m)
    assert row["cond"].split(" ④ ")[1].startswith("✗ 待核")
    assert row["k"] == 4 and row["n"] == 5 and row["licensed"] is True      # ⑥ 不再计数
    assert row["marks"] == {"1": "✓", "2": "✓", "3": "✓", "4": "✗", "5": "✓"}
    assert any("④" in x for x in lint)
    d = pd.gather(tmp_path, "26999", now=NOW).matches[1]          # D 档
    row, lint = pd.validate_row(ROW, d)
    assert row["k"] is None and row["c1"] is None and row["default"] == "丢"


# —— 编排 ————————————————————————————————————————————————————————————————
class Caller:
    def __init__(self, fail=None, on_call=None, bad_rows=0):
        self.n, self.fail, self.on_call, self.bad_rows = 0, fail, on_call, bad_rows

    def __call__(self, system, stdin, *, schema, budget_usd, timeout):
        self.n += 1
        if self.on_call:
            self.on_call(self.n)
        if self.fail:
            return CallResult(1, "", {"cost_usd": 0.01}, self.fail[0], self.fail[1])
        if "logic" in schema["properties"]:
            return CallResult(0, json.dumps(SHAPES, ensure_ascii=False), {"cost_usd": 0.2}, None)
        if self.bad_rows:
            self.bad_rows -= 1
            return CallResult(0, "oops", {"cost_usd": 0.1}, "schema", "oops")
        return CallResult(0, json.dumps(ROW, ensure_ascii=False), {"cost_usd": 0.1,
                                                                    "model": "m"}, None)


def _capture(data_dir, issue, out_dir, *, now):
    table = "\n".join(f"| {i} | 格 |" for i in range(1, 15))
    for name in ("counter-matrix", "structure-align", "dead-align"):
        (Path(out_dir) / f"{issue}-{name}.md").write_text(table + "\n", "utf-8")
    return {"rsi-columns": "列", "crowd-pool": "池", "fact-flags": "反证", "tier-edges": "边线",
            "account-month": "账", "counter-matrix": table, "structure-align": table,
            "dead-align": table}


def _snapshot(root):
    out = {}
    for p in sorted(Path(root).rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not rel.startswith(("zucai/drafts/", "agent/")):
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def _run(tmp_path, mode="shadow", caller=None):
    return pd.run(tmp_path, "26999", now=NOW, mode=mode, call=caller or Caller(),
                  capture=_capture)


def test_shadow_run_writes_only_under_drafts_and_records_events(tmp_path):
    _issue(tmp_path)
    before = _snapshot(tmp_path)
    caller = Caller()
    report = _run(tmp_path, caller=caller)
    assert report["status"] == "ready" and caller.n == 15
    assert _snapshot(tmp_path) == before                     # drafts/ 与 agent/ 之外零变化
    run_dir = Path(report["dir"])
    assert (run_dir / "26999-packet.json").exists() and (run_dir / "check.json").exists()
    doc = json.loads((run_dir / "26999-packet.json").read_text("utf-8"))
    assert doc["drafted_by"] == "packet-drafter" and doc["rows"][0]["d1"]["line"] == "| 1 | 格 |"
    assert not (tmp_path / "zucai" / "26999-packet.md").exists()
    assert not (tmp_path / "zucai" / "26999-packet.json").exists()
    topics = [e.topic for e in events.after(tmp_path, 0)]
    assert topics[-2:] == ["packet.draft.started", "packet.draft.ready"]
    assert report["lead_hours"] >= 12 and report["visible_from"] == report["deadline"]


def test_live_skips_without_calling_when_a_live_packet_exists(tmp_path):
    _issue(tmp_path)
    (tmp_path / "zucai" / "26999-packet.md").write_text("会话", "utf-8")
    caller = Caller()
    assert _run(tmp_path, mode="live", caller=caller)["reason"] == "live_packet_exists"
    assert caller.n == 0


def test_superseded_when_a_live_packet_appears_mid_run(tmp_path):
    _issue(tmp_path)
    md = tmp_path / "zucai" / "26999-packet.md"
    caller = Caller(on_call=lambda n: n == 7 and md.write_text("会话", "utf-8"))
    report = _run(tmp_path, mode="live", caller=caller)
    assert report["superseded_by_session"] is True and md.read_text("utf-8") == "会话"
    assert not (tmp_path / "zucai" / "26999-packet.json").exists()     # 会话的包不被覆盖、不补旁车


def test_auth_failure_aborts_marks_degraded_and_never_permanent(tmp_path):
    _issue(tmp_path)
    report = _run(tmp_path, caller=Caller(fail=("auth", "Please run /login")))
    assert report["status"] == "failed" and report["failure"] == "auth"
    assert budget.degraded(tmp_path, now=NOW) == "auth"
    assert "permanent" not in json.dumps(report)
    assert pd.preflight(tmp_path, "26999", now=NOW, mode="shadow").reason == "auth_or_limit_down"


def test_schema_failures_retry_at_most_three_rows(tmp_path):
    _issue(tmp_path / "a")
    assert _run(tmp_path / "a", caller=Caller(bad_rows=3))["status"] == "ready"
    _issue(tmp_path / "b")
    report = _run(tmp_path / "b", caller=Caller(bad_rows=4))
    assert report["status"] == "failed" and report["failure"] == "schema"


def test_budget_exhausted_skips_before_any_call(tmp_path, monkeypatch):
    _issue(tmp_path)
    monkeypatch.setitem(budget.LANES, "packet_draft", {"calls": 5, "usd": 1.0})
    caller = Caller()
    assert _run(tmp_path, caller=caller)["reason"] == "budget_exhausted" and caller.n == 0


def test_same_inputs_is_a_noop_and_max_runs_counts_manual(tmp_path):
    z = _issue(tmp_path)
    assert _run(tmp_path)["status"] == "ready"
    assert _run(tmp_path)["reason"] == "same_inputs_drafted"
    (z / "26999-research-m5.json").write_text(json.dumps({"captured_at": "y2"}), "utf-8")
    assert _run(tmp_path)["status"] == "ready"
    (z / "26999-research-m6.json").write_text(json.dumps({"captured_at": "y3"}), "utf-8")
    assert _run(tmp_path)["reason"] == "max_runs"


def test_unexpected_error_still_settles_budget_and_records_failure(tmp_path):
    _issue(tmp_path)

    def broken_capture(*a, **kw):
        raise RuntimeError("采集炸了")

    report = pd.run(tmp_path, "26999", now=NOW, mode="shadow", call=Caller(),
                    capture=broken_capture)
    assert report["status"] == "failed" and report["failure"] == "error"
    assert budget.usage(tmp_path, now=NOW)["day"]["packet_draft"]["calls"] == 0   # 占位全退
    assert [e.topic for e in events.after(tmp_path, 0)][-1] == "packet.draft.failed"
    assert not list(pd.drafts_dir(tmp_path, "26999").glob(".tmp-*"))


def test_real_model_calls_need_the_switch_even_with_manual(tmp_path, monkeypatch):
    """不注入 call＝要真调模型：开关 off → 一次都不调（`manual=True` 也一样，没有旁路）。"""
    _issue(tmp_path)
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "off")
    assert pd.run(tmp_path, "26999", now=NOW, mode="shadow", capture=_capture)["reason"] \
        == "flag_off"
    assert pd.run(tmp_path, "26999", now=NOW, mode="shadow", capture=_capture,
                  manual=True)["reason"] == "flag_off"
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "shadow")
    out = pd.run(tmp_path, "26999", now=NOW, mode="live", capture=_capture)
    assert out["reason"] == "flag_off"                          # 参数 live 高于设置 shadow
    assert not pd.runs(tmp_path, "26999")


def test_default_call_refuses_when_off_even_if_called_directly(monkeypatch):
    """Python 直调 `_default_call` 也绕不过开关（conftest 的保险丝换掉了它，这里取原件）。"""
    import importlib

    import pytest

    fresh = importlib.reload(pd)
    try:
        monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "off")
        with pytest.raises(fresh.DraftFailed, match="off"):
            fresh._default_call()
        monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "shadow")
        call = fresh._default_call()
        monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "off")       # 跑到一半被关掉
        with pytest.raises(fresh.DraftFailed, match="开关"):
            call("S", "in", schema={}, budget_usd=0.1, timeout=1)
    finally:
        importlib.reload(pd)
        monkeypatch.setattr(pd, "_default_call", _refuse)


def _refuse(*args, **kwargs):
    raise AssertionError("测试不许真调模型：pd.run 必须注入 call=")


def test_dry_run_makes_no_call_and_no_write(tmp_path):
    _issue(tmp_path)
    before = _snapshot(tmp_path)
    caller = Caller()
    report = pd.run(tmp_path, "26999", now=NOW, mode="shadow", call=caller, capture=_capture,
                    dry_run=True)
    assert report["status"] == "dry_run" and caller.n == 0 and report["calls_max"] == 19
    assert _snapshot(tmp_path) == before and not (tmp_path / "zucai" / "drafts").exists()
    assert not (tmp_path / "agent").exists()                   # 没有事件、没有预算账
