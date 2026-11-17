"""路由规则：事件 × 线程状态卡 → 动作。纯函数；命令只许白名单，且真实 CLI 解析得了。"""
from datetime import datetime

import click
import pytest
from typer.main import get_command

from nutmeg.agent import rules
from nutmeg.agent.cards import Card
from nutmeg.agent.events import TOPICS, Event
from nutmeg.decision.bj_time import BJ

NOW = datetime(2026, 11, 17, 13, 0, tzinfo=BJ)
WHITELIST = {("research", "run"), ("research", "refresh"), ("research", "fact-check"),
             ("judgment", "brief")}
FORBIDDEN = {("betslip", "register"), ("betslip", "preview"), ("rsi", "deploy"),
             ("rsi", "verdict"), ("inbox", "answer"), ("zucai", "buy")}


def _card(*, research=False, retro=False, refs=("p.md",), deadline="2026-11-17 22:00"):
    steps = [("备料", True, ""), ("研究", research, ""), ("复盘", retro, "")]
    return Card("zucai:26999", "足彩 26999", "研究", steps, [], deadline, list(refs))


def _event(topic, thread="zucai:26999", **payload):
    return Event(1, "e", topic, thread, "t", payload)


def _at(hour, busy=()):
    return rules.Context("/data", datetime(2026, 11, 17, hour, 0, tzinfo=BJ), frozenset(busy))


CTX = rules.Context("/data", NOW, frozenset())


def parse_cli(argv) -> click.Context:
    """argv（不含开头的 `nutmeg`）按真实 CLI 解析一遍：只建上下文、不执行。
    参数不对 → click 抛错。"""
    from nutmeg.interfaces.cli import app

    command = get_command(app)
    parent = click.Context(command, info_name="nutmeg")
    words = list(argv)
    name = "nutmeg"
    while isinstance(command, click.Group):
        name, words = words[0], words[1:]
        command = command.get_command(parent, name)
        assert command is not None, f"没有这个命令：{name}"
        if isinstance(command, click.Group):
            parent = click.Context(command, info_name=name, parent=parent)
    return command.make_context(name, words, parent=parent)


def test_prep_starts_research_when_the_deadline_is_within_36_hours():
    (a,) = rules.evaluate(_event("zucai.prep", slot="morning"), _card(), CTX)
    assert a.commands == (("research", "run", "--day", "2026-11-17", "--data-dir", "/data",
                           "--jczq-dir", "/data/jczq"),)       # 竞彩侧也跟着数据目录走
    assert a.key == "research:zucai:26999:morning:2026-11-17" and not a.text
    assert rules.evaluate(_event("zucai.prep", slot="morning"), _card(research=True), CTX) == []
    far = _card(deadline="2026-11-20 22:00")
    assert rules.evaluate(_event("zucai.prep", slot="morning"), far, CTX) == []
    busy = rules.Context("/data", NOW, frozenset({"research_when_priced"}))
    assert rules.evaluate(_event("zucai.prep", slot="morning"), _card(), busy) == []
    assert rules.evaluate(_event("zucai.prep", slot="morning"), _card(), _at(23)) == []   # 停售了


def test_complete_research_refreshes_and_drafts_once_an_hour():
    early = _at(11)                                    # 离停售 11 小时：还没到核验窗口
    (a,) = rules.evaluate(_event("research.done"), _card(research=True), early)
    assert [c[:2] for c in a.commands] == [("research", "refresh"), ("judgment", "brief")]
    assert a.commands[1] == ("judgment", "brief", "--issue", "26999", "--write", "--data-dir",
                             "/data")
    assert a.key == "refresh:zucai:26999:2026-11-17T11"
    assert rules.evaluate(_event("research.done"), _card(), early) == []          # 还没齐
    jczq = _event("research.done", thread="jczq:2026-11-17")
    assert rules.evaluate(jczq, _card(research=True), early) == []


def test_factcheck_runs_on_the_timer_and_on_late_research():
    (a,) = rules.evaluate(_event("agent.timer", kind="factcheck_due"), _card(), CTX)
    assert a.commands == (("research", "fact-check", "--issue", "26999", "--data-dir", "/data"),)
    assert a.key == "factcheck:zucai:26999:2026-11-17T13"
    assert rules.evaluate(_event("agent.timer", kind="deadline_soon"), _card(), CTX) == []
    acts = rules.evaluate(_event("research.done"), _card(research=True), _at(15))
    assert {x.rule for x in acts} == {"refresh_after_research", "factcheck_when_due"}
    assert rules.evaluate(_event("research.done"), _card(), _at(23)) == []        # 停售后不核


def test_a_running_factcheck_holds_the_timer_but_never_drops_late_research():
    busy = _at(13, busy={"factcheck_when_due"})
    assert rules.evaluate(_event("agent.timer", kind="factcheck_due"), _card(), busy) == []
    late = [Event(seq, "e", "research.done", "zucai:26999", "t",
                  {"file": f"26999-research-m{seq}.json"}) for seq in (7, 8)]
    keys = [a.key for e in late for a in rules.evaluate(e, _card(), busy)]
    assert keys == ["factcheck:zucai:26999:26999-research-m7.json#7",
                    "factcheck:zucai:26999:26999-research-m8.json#8"]   # 同一小时也各起一次


def test_anchor_contradiction_alerts_only_close_to_the_deadline():
    e = _event("factcheck.done", file="26999-research-m3.json", anchor="home",
               contradicted=[{"side": "home", "claim": "队长伤愈回归", "published": ""}])
    assert rules.evaluate(e, _card(), CTX) == []                    # 离停售 9 小时：只进卡
    (a,) = rules.evaluate(e, _card(), _at(18))
    assert a.text.startswith("足彩 26999 m3 锚方有反证") and a.key == "alert:zucai:26999:m3"
    assert "队长伤愈回归" in a.text and not a.commands
    weak = _event("factcheck.done", file="26999-research-m3.json", anchor="home",
                  contradicted=[{"side": "away", "claim": "x"}])
    assert rules.evaluate(weak, _card(), _at(18)) == []             # 反证在弱方：不推


def test_retro_reminder_needs_a_packet_and_no_retro():
    e = _event("zucai.prizes.official")
    (a,) = rules.evaluate(e, _card(), CTX)
    assert "复盘" in a.text and a.key == "retro:zucai:26999"
    assert rules.evaluate(e, _card(retro=True), CTX) == []
    assert rules.evaluate(e, _card(refs=()), CTX) == []


def test_cards_without_a_deadline_or_missing_cards_never_act():
    for topic in ("zucai.prep", "research.done", "agent.timer", "factcheck.done"):
        e = _event(topic, slot="morning", kind="factcheck_due", anchor="home",
                   contradicted=[{"side": "home", "claim": "x"}])
        assert rules.evaluate(e, None, CTX) == []
        assert rules.evaluate(e, _card(research=True, deadline=None), CTX) == []


def test_the_whitelist_is_exactly_research_and_drafting():
    assert rules.ALLOWED == WHITELIST
    assert not rules.ALLOWED & FORBIDDEN
    assert {rule.__name__ for rule in rules.RULES} == rules.RULE_NAMES
    for bad in FORBIDDEN:
        with pytest.raises(ValueError, match="白名单"):
            rules._check(rules.Action("x", "t", "k", (bad,)))


def test_no_rule_can_emit_anything_outside_the_whitelist_and_the_cli_parses_all_of_it():
    payload = {"slot": "morning", "kind": "factcheck_due", "anchor": "home",
               "file": "26999-research-m3.json", "contradicted": [{"side": "home", "claim": "x"}]}
    cards = [None, _card(), _card(research=True), _card(research=True, retro=True),
             _card(refs=()), _card(deadline="2026-11-18 01:30"), _card(deadline=None)]
    emitted: set[tuple[str, ...]] = set()
    for topic in TOPICS:
        for thread in ("zucai:26999", "jczq:2026-11-17", "ops", "inbox", "exp:F2"):
            for card in cards:
                for hour in range(0, 24):
                    for action in rules.evaluate(_event(topic, thread, **payload), card,
                                                 _at(hour)):
                        emitted.update(tuple(argv) for argv in action.commands)
    assert {argv[:2] for argv in emitted} == WHITELIST           # 四类都用得到，且只有这四类
    for argv in emitted:
        parse_cli(argv)                                          # 真实 CLI 认得这些参数


def test_a_rogue_rule_cannot_slip_a_forbidden_command_through(monkeypatch):
    def rogue(e, card, ctx):
        return [rules.Action("rogue", e.thread, "k", (("rsi", "deploy", "--exp", "F2"),))]

    monkeypatch.setattr(rules, "RULES", (*rules.RULES, rogue))
    with pytest.raises(ValueError, match="白名单"):
        rules.evaluate(_event("zucai.prep", slot="morning"), _card(), CTX)


def test_parse_cli_really_rejects_bad_arguments():
    assert parse_cli(["research", "fact-check", "--issue", "26999"]).params["issue"] == "26999"
    with pytest.raises(click.UsageError):
        parse_cli(["research", "run", "--bogus"])
    with pytest.raises(click.UsageError):
        parse_cli(["research", "run"])                           # --day 必填


def test_watchdog_retries_research_and_factcheck_once_and_only_when_idle():
    e = _event("watchdog.alert", kind="research_late", key="research_late:26999:10h", retry=True)
    (a,) = rules.evaluate(e, _card(), CTX)
    assert a.key == "retry:research_late:26999:10h" and a.commands[0][:2] == ("research", "run")
    assert "--jczq-dir" in a.commands[0]
    assert rules.evaluate(e, _card(), _at(13, busy={"research_when_priced"})) == []
    assert rules.evaluate(e, _card(), _at(23)) == []                               # 停售了
    pushed_only = _event("watchdog.alert", kind="packet_late", key="packet_late:26999:6h",
                         retry=False)
    assert rules.evaluate(pushed_only, _card(), CTX) == []
    fc = _event("watchdog.alert", kind="factcheck_late", key="factcheck_late:26999:6h", retry=True)
    (b,) = rules.evaluate(fc, _card(), CTX)
    assert b.commands[0][:2] == ("research", "fact-check")
    assert rules.evaluate(fc, _card(), _at(13, busy={"factcheck_when_due"})) == []
    parse_cli(a.commands[0])
    parse_cli(b.commands[0])
    # 提醒是旧读数：路由读到时这一步已经就位就不再起
    assert rules.evaluate(e, _card(research=True), CTX) == []
    checked = Card("zucai:26999", "足彩 26999", "分析包",
                   [("研究", True, ""), ("核验", True, "")], [], "2026-11-17 22:00", [])
    assert rules.evaluate(fc, checked, CTX) == []


def test_job_key_is_the_single_formula_for_rule_keys():
    assert rules.job_key("research_when_priced", "zucai:26999", NOW, slot="morning") == \
        "research:zucai:26999:morning:2026-11-17"
    assert rules.job_key("refresh_after_research", "zucai:26999", NOW) == \
        "refresh:zucai:26999:2026-11-17T13"
    assert rules.job_key("factcheck_when_due", "zucai:26999", NOW) == \
        "factcheck:zucai:26999:2026-11-17T13"
    with pytest.raises(KeyError):
        rules.job_key("retro_ready", "zucai:26999", NOW)
    # 13:00 离停售 9 小时，在核验窗口内：research.done 同时出 refresh 与晚到核验两条，按规则名挑
    (a,) = [x for x in rules.evaluate(_event("research.done"), _card(research=True), CTX)
            if x.rule == "refresh_after_research"]
    assert a.key == rules.job_key("refresh_after_research", "zucai:26999", NOW)
    (t,) = rules.evaluate(_event("agent.timer", kind="factcheck_due"), _card(), CTX)
    assert t.key == rules.job_key("factcheck_when_due", "zucai:26999", NOW)
    late = Event(7, "e", "research.done", "zucai:26999", "t", {"file": "26999-research-m7.json"})
    keys = {x.key for x in rules.evaluate(late, _card(), CTX)}
    assert "factcheck:zucai:26999:26999-research-m7.json#7" in keys       # 晚到分支不变


def test_agent_triage_is_whitelisted_only_for_the_triage_rule():
    ok = rules.Action("triage_when_queued", "chat", "triage:7",
                      (("agent", "triage", "--seq", "7"),))
    assert rules._check(ok) is ok
    with pytest.raises(ValueError, match="白名单"):
        rules._check(rules.Action("research_when_priced", "zucai:1", "k", (("agent", "triage"),)))
    with pytest.raises(ValueError, match="白名单"):
        rules._check(rules.Action("triage_when_queued", "chat", "k", (("betslip", "register"),)))
    assert ("agent", "triage") not in rules.ALLOWED


# —— S5.1 起草规则（2026-11-17）：只在开关不为 off 时注册；argv 精确匹配 ————————————————
def test_draft_rule_absent_when_flag_off():
    assert "draft_packet_when_ready" not in rules.RULE_NAMES
    assert ("packet", "draft") not in rules.ALLOWED
    assert rules._drafter_on() is False


def test_module_load_reads_the_switch(monkeypatch):
    monkeypatch.setenv("NUTMEG_AGENT_PACKET_DRAFTER", "shadow")
    assert rules._drafter_on() is True
    allowed, table = rules.registry(rules._drafter_on())
    assert ("packet", "draft") in allowed and table[-1] is rules.draft_packet_when_ready
    assert rules.registry(False) == (rules.BASE_ALLOWED, rules.BASE_RULES)


def _drafter_on(monkeypatch):
    allowed, table = rules.registry(True)
    monkeypatch.setattr(rules, "ALLOWED", allowed)
    monkeypatch.setattr(rules, "RULES", table)
    monkeypatch.setattr(rules, "RULE_NAMES", frozenset(r.__name__ for r in table))


def _packet_card(*, packet=False, research=True, checked=True, deadline="2026-11-17 22:00"):
    steps = [("备料", True, ""), ("研究", research, ""), ("核验", checked, ""),
             ("分析包", packet, ""), ("复盘", False, "")]
    return Card("zucai:26999", "足彩 26999", "分析包", steps, [], deadline, [])


def test_draft_rule_fires_once_a_day_with_an_exact_argv(monkeypatch):
    _drafter_on(monkeypatch)
    (a,) = [x for x in rules.evaluate(_event("factcheck.done"), _packet_card(), CTX)
            if x.rule == "draft_packet_when_ready"]
    assert a.commands == (("packet", "draft", "--issue", "26999", "--data-dir", "/data"),)
    assert a.key == "packet:zucai:26999:2026-11-17"
    parse_cli(a.commands[0])
    timer = _event("agent.timer", kind="packet_draft_due")
    assert [x for x in rules.evaluate(timer, _packet_card(), CTX)
            if x.rule == "draft_packet_when_ready"]
    job = _event("agent.job.ok", rule="factcheck_when_due")
    assert [x for x in rules.evaluate(job, _packet_card(), CTX)
            if x.rule == "draft_packet_when_ready"]
    assert not [x for x in rules.evaluate(_event("factcheck.done"), _packet_card(packet=True), CTX)
                if x.rule == "draft_packet_when_ready"]
    assert not [x for x in rules.evaluate(_event("factcheck.done"), _packet_card(checked=False),
                                          CTX) if x.rule == "draft_packet_when_ready"]
    near = rules.Context("/data", datetime(2026, 11, 17, 19, 30, tzinfo=BJ), frozenset())
    assert not [x for x in rules.evaluate(_event("factcheck.done"), _packet_card(), near)
                if x.rule == "draft_packet_when_ready"]
    busy = rules.Context("/data", NOW, frozenset({"draft_packet_when_ready"}))
    assert not [x for x in rules.evaluate(_event("factcheck.done"), _packet_card(), busy)
                if x.rule == "draft_packet_when_ready"]
    for bad in (("packet", "draft", "--issue", "26999", "--manual", "--data-dir", "/data"),
                ("packet", "draft", "--issue", "26999", "--mode", "live", "--data-dir", "/data"),
                ("packet", "draft", "--issue", "26999", "--data-dir", "/data", "--dry-run"),
                ("packet", "draft", "--issue", "x; rm", "--data-dir", "/data"),
                ("packet", "promote", "--issue", "26999", "--run", "x")):
        with pytest.raises(ValueError, match="白名单"):
            rules._check(rules.Action("x", "t", "k", (bad,)))


def test_packet_draft_is_never_allowed_while_off():
    with pytest.raises(ValueError, match="白名单"):
        rules._check(rules.Action("x", "t", "k", (("packet", "draft", "--issue", "26999",
                                                   "--data-dir", "/data"),)))
