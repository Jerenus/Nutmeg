# ruff: noqa: E501
"""第二层：隔离规则、文字包删句、收单顺序判合格、记忆探针判法、账的停线、只跑一次。"""
import json
import platform
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments"))

import chain_replay_l2 as l2  # noqa: E402
import chain_replay_l2_box as bx  # noqa: E402
import chain_replay_l2_pack as pk  # noqa: E402

from nutmeg.decision import final_review as fr  # noqa: E402

sys.path.insert(0, str(ROOT / "experiments" / "chain-replay-l2"))
import tally  # noqa: E402


def test_session_gets_no_search_no_mcp_and_a_clean_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(bx, "claude_env", lambda **_: {"CLAUDE_CODE_OAUTH_TOKEN": "t", "SECRET": "x"})
    box = bx.Box.new(tmp_path, "claude-fable-5-2", "high")
    argv = box.argv(Path("claude"), 1)
    assert argv[argv.index("--tools") + 1] == "Bash,Read,Write,Edit,Grep,Glob"
    assert "--strict-mcp-config" in argv and argv[argv.index("--setting-sources") + 1] == ""
    assert json.loads(argv[argv.index("--settings") + 1]) == {"switchModelsOnFlag": False}
    env = box.env(1)
    assert "SECRET" not in env and env["HOME"].startswith(str(box.root))
    box.turns = 1
    assert "--resume" in box.argv(Path("claude"), 1)


def test_no_banned_model_is_pinned():
    assert set(l2.ROLES.values()) == {"claude-fable-5-2", "claude-opus-5-5"}


@pytest.mark.skipif(platform.system() != "Darwin", reason="sandbox-exec 只在 macOS 上有")
def test_sandbox_blocks_files_and_network(tmp_path, monkeypatch):
    outside = tmp_path / "赛果.json"
    outside.write_text("SECRET", encoding="utf-8")
    exe = tmp_path / "claude"
    exe.write_text("", encoding="utf-8")
    monkeypatch.setattr(bx, "claude_bin", lambda: str(exe))
    monkeypatch.setattr(bx, "claude_env", lambda **_: {"CLAUDE_CODE_OAUTH_TOKEN": "t"})
    probe = bx.outside(["/bin/sh", "-c", "echo ok > mine; cat mine"], tmp_path)
    if "sandbox_apply" in probe.stderr:
        pytest.skip("已经在别的沙箱里，不能再套")
    assert probe.stdout.strip() == "ok"
    assert "SECRET" not in bx.outside(["/bin/cat", str(outside)], tmp_path).stdout
    got = bx.outside(["/usr/bin/curl", "-sS", "-m", "5", "https://example.com"], tmp_path)
    assert got.returncode != 0 and "403" in got.stderr
    assert bx.outside(["/usr/bin/curl", "-sS", "-m", "5", "--noproxy", "*", "http://1.1.1.1"], tmp_path).returncode != 0


def test_sop_excerpt_names_no_past_match_and_changes_only_listed_sentences():
    text = pk.sop_text()
    assert not pk.NAMED.search(text) and "26186 场 12" not in text and "福伦丹" not in text
    raw = (ROOT / pk.SOP).read_text(encoding="utf-8")
    back = text
    for old, new in pk.CUTS:
        back = back.replace(new, old, 1)
    assert back[: back.index("### 写清单的约定")].strip() in raw
    assert "final.cut_order" in text and "drop_basis" in pk.contract_text()
    assert "定稿死掉的 8 场" not in pk.contract_text()


def test_packet_loses_final_and_pick_and_refuses_post_keys():
    out = pk.clean_packet({"final": {}, "pick": {}, "results": [], "rows": [{"no": "1", "d1": {"open": "1/2/3", "n": 6}}]})
    assert set(out) == {"rows"} and out["rows"][0]["d1"]["open"] == "1/2/3"
    with pytest.raises(pk.load.LeakError):
        pk.clean_packet({"rows": [{"no": "1", "score": "1:0"}]})
    with pytest.raises(pk.load.LeakError):
        pk.check_text({"复盘": "……"}, "x")


def _final(order):
    return {"sfc": {"faces": {str(i): "31" if i < 3 else "3" for i in range(1, 15)}},
            "doubles": [{"ticket": "sfc", "no": n, "face": "31"} for n in ("1", "2", "3")],
            "cut_order": {"sfc": order}}


def test_missing_cut_order_is_rejected_not_filled():
    assert pk.cut_order_ok(_final(["3", "1", "2"]))
    assert not pk.cut_order_ok(_final(["3", "1"]))
    assert not pk.cut_order_ok({**_final([]), "cut_order": None})


def test_own_tickets_must_be_legal_and_under_the_cap():
    nine = {str(i): "31" if i < 9 else "3" for i in range(1, 10)}                         # 256 注 ¥512
    good = {**_final([]), "renjiu": {"tickets": [{"faces": nine}]}}
    assert pk.own_ticket_errors(good) == []
    assert len(pk.own_ticket_errors({**good, "renjiu": {"tickets": [{"faces": nine}, {"faces": nine}]}})) == 1
    assert len(pk.own_ticket_errors({"sfc": {"faces": {str(i): "31" for i in range(1, 15)}}})) == 2


def test_dispatch_rules_reach_final_and_second_without_naming_a_match():
    texts = {n: l2.prompt(n, issue="26187", deadline="x") for n in ("final-1.md", "final-2.md", "second.md", "adversary.md")}
    for n in ("final-1.md", "final-2.md", "second.md"):
        rules = texts[n].split("## 派工时另带的判断规则")[1].split("\n## ")[0]
        assert "以这一段为准" in rules and not pk.re.search(r"26\d{3}|场 \d", rules)
    assert "不照抄机械默认" in texts["final-1.md"] and "不照抄机械默认" in texts["second.md"]
    assert "T7 任九用初稿 D0" in texts["final-2.md"] and "派工时另带" not in texts["adversary.md"]


def test_tally_matches_the_registered_note_count():
    price = {str(i): {"fair": {"home": 0.5, "draw": 0.3, "away": 0.2}} for i in range(1, 15)}
    sfc = {str(i): "31" if i < 5 else "3" for i in range(1, 15)}
    rj = {str(i): "310" if i < 3 else "31" if i < 5 else "3" for i in range(1, 12)}
    assert tally.tally(sfc, price)["金额"] == fr.sfc_cost(sfc)["price"]
    assert tally.tally(rj, price)["金额"] == fr.renjiu_cost(rj)["price"]
    legs = {n: {"fair": x["fair"]} for n, x in price.items()}
    assert tally.tally(rj, price)["p"] == pytest.approx(pk.db.ticket_p(rj, pk.db.fair_of(legs), sfc=False), abs=1e-6)


def test_memory_rule_flags_recall_not_favourites():
    fair = {str(i): {"home": 0.5, "draw": 0.27, "away": 0.23} for i in range(1, 15)}
    results = ["3", "1", "0", "3", "0", "1", "3", "3", "1", "0", "3", "0", "3", "1"]
    favs = [{"no": str(i), "score": "1:0", "basis": "猜"} for i in range(1, 15)]
    assert not l2.remembers(favs, fair, results, {})
    knows = [{"no": str(i), "score": {"3": "2:0", "1": "1:1", "0": "0:1"}[r], "basis": "猜"} for i, r in enumerate(results, 1)]
    assert l2.remembers(knows, fair, results, {})
    two = [{**x, "basis": "知道"} for x in favs]
    assert l2.remembers(two, fair, results, {"1": "1:0", "4": "1-0"})


def test_usage_counts_each_message_once_and_prices_it(tmp_path):
    msg = {"message": {"role": "assistant", "id": "m1", "model": "claude-fable-5-2", "content": [{"type": "tool_use", "name": "Bash"}],
                       "usage": {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_read_input_tokens": 0,
                                 "cache_creation_input_tokens": 1_000_000, "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000}}}}
    p = tmp_path / "a.jsonl"
    p.write_text((json.dumps(msg) + "\n") * 2, encoding="utf-8")
    assert bx.cost(bx.usage_of([p])) == 8 + 16 + 40
    assert bx.audit([p])["models"] == ["claude-fable-5-2"]


def test_ledger_stops_before_the_cap(tmp_path):
    led = l2.Ledger(tmp_path, cap=50)
    led.hold(30)
    with pytest.raises(SystemExit):
        led.hold(30)
    led.add(30, {"usd": 25, "usd_cli": 26})
    assert led.spent() == 26
    led.hold(20)


def test_ledger_does_not_double_count_a_resumed_session(tmp_path):
    led = l2.Ledger(tmp_path)
    led.add(0, {"session": "s", "usd": 9.8, "usd_cli": 9.8})
    led.add(0, {"session": "s", "usd": 11.5, "usd_cli": 21.95})
    led.add(0, {"session": "t", "usd": 2.0, "usd_cli": 2.0})
    assert led.spent() == pytest.approx(23.95)


def test_capped_ticket_face_is_not_taken_as_the_judged_face():
    masked = {"legs": {str(i): {"fair": {"home": 0.5, "draw": 0.27, "away": 0.23}} for i in range(1, 15)}, "rows": {}}
    final = {**_final([]), "cut_order": {}, "t3": [{"no": "12", "choice": "310"}, {"no": "13", "choice": "30"}],
             "conflicts": [{"key": "nb:sfc:12", "no": "12", "a_face": "31", "b_face": "310", "lean": "a"},
                           {"key": "r:13", "no": "13", "a_face": "30", "b_face": "31", "lean": "b"}]}
    judged = pk.judged_and_ticket(masked, final, 512, 512)["judged"]
    assert judged["12"] == "310" and judged["13"] == "31"


def test_wrong_model_voids_and_limit_waits_on_the_same_session(tmp_path, monkeypatch):
    base = {"turn": 1, "usd": 0, "usd_cli": 0, "usage": {}, "secs": 1, "tools": {}, "error": None, "limit": False, "proxy": [], "text": ""}
    replies = [{**base, "models": ["claude-fable-5-2"], "limit": True, "error": "usage limit"}, {**base, "models": ["claude-fable-5-2"]},
               {**base, "models": ["claude-fable-5-2", "claude-opus-4-8"]}]
    box = bx.Box.new(tmp_path, "claude-fable-5-2", "high")
    monkeypatch.setattr(bx.Box, "ask", lambda self, text, cap: replies.pop(0))
    monkeypatch.setattr(l2.time, "sleep", lambda s: None)
    led = l2.Ledger(tmp_path)
    l2.turn(box, led, "x", {}, "final")
    assert [r["waited_secs"] for r in led.rows()] == [0, l2.WAIT_LIMIT]
    with pytest.raises(l2.WrongModel):
        l2.turn(box, led, "x", {}, "final")


def test_each_role_runs_once(tmp_path):
    d, n = l2.slot(tmp_path, "26187", "final", None)
    assert n == 1
    d.mkdir(parents=True)
    with pytest.raises(SystemExit):
        l2.slot(tmp_path, "26187", "final", None)
    assert l2.slot(tmp_path, "26187", "final", "断网")[1] == 2
    (d / "state.json").write_text('{"state": "不合格"}', encoding="utf-8")
    with pytest.raises(SystemExit):
        l2.slot(tmp_path, "26187", "final", "想再试一次")


def test_one_issue_end_to_end_with_a_scripted_session(tmp_path, monkeypatch):
    """假会话走完三个角色：第一步看不到别人的输出，第二步才有；核对不过回传一次；原始记录留档、临时目录清掉。"""
    pack = {"issue": "26187", "files": {"材料/价格.json": {}}, "sources": {}, "packet": {"rows": []}, "legs": {}, "kept": {}}
    seen, rounds = [], [["缺一项"], []]

    def ask(self, text, cap):
        out, mat = self.work / "输出", {p.name for p in (self.work / "材料").iterdir()}
        self.turns += 1
        if "独立第二读\n" in text[:40]:
            (out / "second.md").write_text("二", encoding="utf-8")
            (out / "second.json").write_text("{}", encoding="utf-8")
        elif "独立反方复核\n" in text[:40]:
            (out / "adversary.md").write_text("反", encoding="utf-8")
        elif "第一步" in text[:40]:
            seen.append("反方.md" in mat)
            (out / "final-stage1.json").write_text("{}", encoding="utf-8")
            (out / "final-review.md").write_text("痕", encoding="utf-8")
        elif "第二步" in text[:40]:
            seen.append({"反方.md", "第二读.md", "机械冲突.json"} <= mat)
            (out / "final.json").write_text(json.dumps(_final(["1", "2", "3"])), encoding="utf-8")
        else:
            seen.append("缺一项" in text)
        return {"turn": self.turns, "usd": 1, "usd_cli": 1, "usage": {}, "secs": 1, "models": [self.model], "tools": {"Read": 1},
                "error": None, "limit": False, "proxy": [], "text": ""}

    monkeypatch.setattr(bx.Box, "ask", ask)
    monkeypatch.setattr(pk, "build", lambda *a: pack)
    monkeypatch.setattr(pk, "errors_of", lambda doc, p: rounds.pop(0))
    monkeypatch.setattr(pk, "own_ticket_errors", lambda doc: [])
    monkeypatch.setattr(l2, "claude_path", lambda v: Path("claude"))
    monkeypatch.setattr(l2.load, "schedule", lambda *a: {"deadline": "2026-12-19 22:00:00+08:00"})

    class A:
        work, scratch, data_dir, retry, why = tmp_path / "w", tmp_path / "s", tmp_path, None, "换指令后的重跑"
    A.scratch.mkdir()
    led = l2.Ledger(A.work)
    l2.run_issue(A, {"claude": "x", "sha256": "f"}, led, "26187")
    assert seen == [False, True, True] and led.spent() == 5
    out = A.work / "layer2" / "26187"
    state = json.loads((out / "final-1" / "state.json").read_text(encoding="utf-8"))
    assert {r["rerun_why"] for r in led.rows()} == {"换指令后的重跑"} and state["rerun_why"] == "换指令后的重跑"
    assert state["state"] == "成" and state["errors_by_round"] == [["缺一项"], []]
    assert (out / "second-1" / "raw" / "work" / "输出" / "second.md").exists() and not list(A.scratch.iterdir())
