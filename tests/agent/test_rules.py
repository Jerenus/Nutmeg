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
             ("judgment", "brief"),
             # 2026-11-19 全泳道：判决页、足彩官方赛果入库、复盘编码（整条 argv 精确匹配）
             ("research", "verdict"), ("zucai-official", "--issue"), ("retro", "encode")}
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


def test_no_rule_can_emit_anything_outside_the_whitelist_and_the_cli_parses_all_of_it(tmp_path):
    root = _prized(tmp_path)
    payload = {"slot": "morning", "kind": "factcheck_due", "anchor": "home",
               "rule": "jczq_research_when_board",
               "file": "26999-research-m3.json", "contradicted": [{"side": "home", "claim": "x"}]}
    cards = [None, _card(), _card(research=True), _card(research=True, retro=True),
             _card(refs=()), _card(deadline="2026-11-18 01:30"), _card(deadline=None),
             _settled_card(), _jczq(), _jczq(research=True), _jczq(research=True, verdict=True),
             _jczq(board=False), _jczq(deadline="2026-11-17 12:00")]
    emitted: set[tuple[str, ...]] = set()
    for topic in TOPICS:
        for thread in ("zucai:26999", "jczq:2026-11-17", "ops", "inbox", "exp:F2"):
            for card in cards:
                for hour in range(0, 24):
                    ctx = rules.Context(root, datetime(2026, 11, 17, hour, 0, tzinfo=BJ),
                                        frozenset())
                    for action in rules.evaluate(_event(topic, thread, **payload), card, ctx):
                        emitted.update(tuple(argv) for argv in action.commands)
    assert {argv[:2] for argv in emitted} == WHITELIST           # 每一类都用得到，且只有这几类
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



# —— 全泳道（2026-11-19）：竞彩研究 / 判决页、足彩结账 ————————————————————————————
JCZQ = "jczq:2026-11-17"


def _jczq(*, board=True, research=False, verdict=False, deadline=None, thread=JCZQ):
    steps = [("板面", board, ""), ("研究", research, ""), ("判决页", verdict, ""),
             ("实票", True, ""), ("赛果", False, "")]
    return Card(thread, f"竞彩 {thread[5:]}", "研究", steps, [], deadline, [])


def _settled_card(*, prizes=True, deadline="2026-11-16 22:00", retro=False):
    steps = [("研究", True, ""), ("停售", True, ""), ("赛果", True, ""),
             ("官方奖金", prizes, ""), ("复盘", retro, "")]
    return Card("zucai:26999", "足彩 26999", "复盘", steps, [], deadline, ["p.md"])


def _prized(tmp_path, *, renjiu=None) -> str:
    """数据根里放一份官方奖金缓存：26999 任九单注 117 元。"""
    zdir = tmp_path / "zucai"
    zdir.mkdir(parents=True, exist_ok=True)
    row = {"results": "3 1 0 3 1 0 3 1 0 3 1 0 3 1",
           "renjiu": {"stake_count": 5, "stake_amount": 117.0} if renjiu is None else renjiu}
    (zdir / "official-prizes.json").write_text(
        __import__("json").dumps({"issues": {"26999": row}}), encoding="utf-8")
    return str(tmp_path)


def _only(actions, rule):
    return [a for a in actions if a.rule == rule]


def test_a_board_landing_starts_jczq_research_at_most_once_an_hour():
    e = _event("read.drafted", JCZQ, match_id="m1")
    (a,) = rules.evaluate(e, _jczq(), CTX)
    assert a.rule == "jczq_research_when_board" and not a.text
    assert a.commands == (("research", "run", "--day", "2026-11-17", "--data-dir", "/data",
                           "--jczq-dir", "/data/jczq"),)
    assert a.key == "research:jczq:2026-11-17:2026-11-17T13"
    parse_cli(a.commands[0])
    assert _only(rules.evaluate(e, _jczq(research=True, verdict=True), CTX),
                 "jczq_research_when_board") == []             # 研究齐了
    assert rules.evaluate(e, _jczq(board=False), CTX) == []    # 没有板面
    assert rules.evaluate(e, None, CTX) == []
    assert rules.evaluate(e, _jczq(), _at(13, busy={"jczq_research_when_board"})) == []
    # 足彩那边的研究可能在跑别的日子：不互挡；撞在同一天由 `research run` 的当日锁挡（空跑）
    for running in ("research_when_priced", "retry_after_watchdog"):
        assert len(rules.evaluate(e, _jczq(), _at(13, busy={running}))) == 1
    # 足彩线程上的同名事件不归它管
    assert _only(rules.evaluate(_event("read.drafted"), _jczq(thread="zucai:26999"), CTX),
                 "jczq_research_when_board") == []


def test_jczq_rules_only_act_on_the_current_business_day():
    old = _event("read.drafted", "jczq:2026-11-15")
    assert rules.evaluate(old, _jczq(thread="jczq:2026-11-15"), CTX) == []
    night = rules.Context("/data", datetime(2026, 11, 18, 2, 0, tzinfo=BJ), frozenset())
    (a,) = rules.evaluate(_event("read.drafted", JCZQ), _jczq(), night)   # 凌晨仍算 11-17 的板
    assert a.key == "research:jczq:2026-11-17:2026-11-18T02"
    tomorrow = "jczq:2026-11-18"                         # 日历日已是 11-18：新板也收
    (b,) = rules.evaluate(_event("read.drafted", tomorrow), _jczq(thread=tomorrow), night)
    assert b.commands[0][3] == "2026-11-18"
    # 卡上有截止（当日最后一场开球）且已过 → 不起；还没过 → 起
    assert rules.evaluate(_event("read.drafted", JCZQ), _jczq(deadline="2026-11-17 12:00"),
                          CTX) == []
    assert len(rules.evaluate(_event("read.drafted", JCZQ), _jczq(deadline="2026-11-17 22:00"),
                              CTX)) == 1
    assert rules.evaluate(_event("read.drafted", "jczq:not-a-day"),
                          _jczq(thread="jczq:not-a-day"), CTX) == []


def test_a_finished_jczq_research_job_refreshes_then_writes_the_verdict_page():
    done = _event("agent.job.ok", JCZQ, rule="jczq_research_when_board", key="k", exit=0)
    (a,) = rules.evaluate(done, _jczq(research=True), CTX)
    assert a.rule == "jczq_verdict_when_ready"
    assert a.commands == (("research", "refresh", "--day", "2026-11-17", "--data-dir", "/data"),
                          ("research", "verdict", "--day", "2026-11-17", "--data-dir", "/data"))
    assert a.key == "verdict:jczq:2026-11-17:2026-11-17T13"
    for argv in a.commands:
        parse_cli(argv)
    assert len(rules.evaluate(done, _jczq(), CTX)) == 1         # 研究没齐也刷新出页（有几场算几场）
    assert rules.evaluate(done, _jczq(board=False), CTX) == []
    assert rules.evaluate(done, _jczq(research=True),
                          _at(13, busy={"jczq_verdict_when_ready"})) == []
    # 足彩那条刷新还在跑（同日截止的期）：让开，不同时写；等它带出的判读草稿事件再出页
    assert rules.evaluate(done, _jczq(research=True),
                          _at(13, busy={"refresh_after_research"})) == []
    other = _event("agent.job.ok", JCZQ, rule="refresh_after_research", key="k", exit=0)
    assert rules.evaluate(other, _jczq(research=True, verdict=True), CTX) == []   # 别的作业不算
    failed = _event("agent.job.failed", JCZQ, rule="jczq_research_when_board", key="k", exit=1)
    assert rules.evaluate(failed, _jczq(research=True, verdict=True), CTX) == []
    # 研究落盘事件本身不触发（固定作业与巡检起的研究各自带刷新）
    assert rules.evaluate(_event("research.done", JCZQ), _jczq(research=True, verdict=True),
                          CTX) == []


def test_a_refresh_without_a_verdict_page_writes_one_and_stays_quiet_afterwards():
    drafted = _event("read.drafted", JCZQ, match_id="m1")
    (a,) = rules.evaluate(drafted, _jczq(research=True), CTX)
    assert a.rule == "jczq_verdict_when_ready"
    assert a.commands == (("research", "verdict", "--day", "2026-11-17", "--data-dir", "/data"),)
    assert a.key == "verdict:jczq:2026-11-17:2026-11-17T13"      # 与上一条同键：一小时一页
    assert rules.evaluate(drafted, _jczq(research=True, verdict=True), CTX) == []
    busy = _at(13, busy={"refresh_after_research"})              # 只出页：足彩刷新在跑也不碍事
    assert len(rules.evaluate(drafted, _jczq(research=True), busy)) == 1


def test_official_prizes_settle_the_issue_once_with_the_cached_prize(tmp_path):
    ctx = rules.Context(_prized(tmp_path), NOW, frozenset())
    e = _event("zucai.prizes.official", renjiu={"stake_amount": 999999.0})   # 载荷里的数不作数
    (a,) = _only(rules.evaluate(e, _settled_card(), ctx), "settle_when_prized")
    assert a.commands == (
        ("zucai-official", "--issue", "26999", "--zucai-dir", f"{tmp_path}/zucai"),
        ("retro", "encode", "--issue", "26999", "--prize-per-note", "117.0", "--data-dir",
         str(tmp_path)))
    assert a.key == "settle:zucai:26999" and not a.text
    for argv in a.commands:
        parse_cli(argv)
    # 复盘提醒照旧同时出
    assert [x.key for x in _only(rules.evaluate(e, _settled_card(), ctx), "retro_ready")] == [
        "retro:zucai:26999"]
    assert _only(rules.evaluate(e, _settled_card(prizes=False), ctx), "settle_when_prized") == []
    selling = _settled_card(deadline="2026-11-17 22:00")           # 还没停售：不结
    assert _only(rules.evaluate(e, selling, ctx), "settle_when_prized") == []
    assert _only(rules.evaluate(e, _settled_card(deadline=None), ctx), "settle_when_prized") == []
    assert _only(rules.evaluate(e, _settled_card(), _at(13, busy={"settle_when_prized"})),
                 "settle_when_prized") == []
    assert _only(rules.evaluate(_event("zucai.results.official"), _settled_card(), ctx),
                 "settle_when_prized") == []


def test_settlement_needs_a_readable_prize_in_the_official_cache(tmp_path):
    e = _event("zucai.prizes.official")
    assert _only(rules.evaluate(e, _settled_card(), CTX), "settle_when_prized") == []   # 没缓存
    for bad in ({}, {"stake_amount": None}, {"stake_amount": "abc"}, {"stake_amount": -3},
                {"stake_amount": 0}):
        ctx = rules.Context(_prized(tmp_path, renjiu=bad), NOW, frozenset())
        assert _only(rules.evaluate(e, _settled_card(), ctx), "settle_when_prized") == []
    (tmp_path / "zucai" / "official-prizes.json").write_text("{not json", encoding="utf-8")
    ctx = rules.Context(str(tmp_path), NOW, frozenset())
    assert _only(rules.evaluate(e, _settled_card(), ctx), "settle_when_prized") == []


def test_the_new_commands_take_exactly_one_shape():
    ok = [("research", "verdict", "--day", "2026-11-17", "--data-dir", "/d"),
          ("zucai-official", "--issue", "26999", "--zucai-dir", "/d/zucai"),
          ("retro", "encode", "--issue", "26999", "--prize-per-note", "117.0", "--data-dir", "/d")]
    for argv in ok:
        assert rules._check(rules.Action("x", "t", "k", (argv,)))
    bad = [("research", "verdict", "--day", "2026-11-17"),                    # 少数据根
           ("zucai-official", "--issue", "26999"),                            # 少 --zucai-dir
           ("zucai-official", "--issue", "26999", "--zucai-dir", "zucai"),    # 相对路径
           ("retro", "encode", "--date", "2026-11-17", "--data-dir", "/d"),   # 竞彩编码不在内
           ("retro", "encode", "--issue", "26999", "--data-dir", "/d"),       # 不带单注
           ("retro", "encode", "--issue", "26999", "--prize-per-note", "1e9", "--data-dir", "/d"),
           ("retro", "encode", "--issue", "26999", "--prize-per-note", "117.0", "--data-dir",
            "/d", "--extra")]
    for argv in bad:
        with pytest.raises(ValueError, match="白名单"):
            rules._check(rules.Action("x", "t", "k", (argv,)))


def test_job_keys_of_the_new_rules():
    assert rules.job_key("jczq_research_when_board", JCZQ, NOW) == \
        "research:jczq:2026-11-17:2026-11-17T13"
    assert rules.job_key("jczq_verdict_when_ready", JCZQ, NOW) == \
        "verdict:jczq:2026-11-17:2026-11-17T13"
    assert rules.job_key("settle_when_prized", "zucai:26999", NOW) == "settle:zucai:26999"




# —— S5.3 批量提名（2026-11-30）：开关开着才注册；argv 精确；freeze 与补跑永不进白名单 ——————
def test_nominate_rule_absent_when_flag_off():
    assert "nominate_weekly" not in rules.RULE_NAMES and ("rsi", "nominate") not in rules.ALLOWED
    assert rules.registry(False, False) == (rules.BASE_ALLOWED, rules.BASE_RULES)


def test_nominate_rule_exact_argv_and_freeze_never_allowed(monkeypatch):
    allowed, table = rules.registry(False, True)
    monkeypatch.setattr(rules, "ALLOWED", allowed)
    monkeypatch.setattr(rules, "RULES", table)
    monday = rules.Context("/data", datetime(2026, 11, 23, 4, 0, tzinfo=BJ), frozenset())
    (a,) = rules.evaluate(_event("agent.timer", thread="ops", kind="nominate_due"), None, monday)
    assert a.commands == (("rsi", "nominate", "run", "--week", "2026-W48", "--data-dir",
                           "/data"),)
    assert a.key == "nominate:2026-W48"
    parse_cli(a.commands[0])
    for bad in (("rsi", "nominate", "freeze", "--by", "jun", "--proposal", "P-0123abcd"),
                ("rsi", "nominate", "run", "--week", "2026-W01", "--by", "jun",
                 "--data-dir", "/data")):
        with pytest.raises(ValueError, match="白名单"):
            rules._check(rules.Action("x", "t", "k", (bad,)))
    busy = rules.Context("/data", monday.now, frozenset({"nominate_weekly"}))
    assert not rules.evaluate(_event("agent.timer", thread="ops", kind="nominate_due"), None, busy)


# —— 2026-11-20：结账迟到的重试；竞彩卡的截止与判决页新鲜度接到规则上 ————————————
def _unsettled(*, settled=False, prizes=True, deadline="2026-11-16 22:00"):
    steps = [("研究", True, ""), ("停售", True, ""), ("赛果", True, ""),
             ("官方奖金", prizes, ""), ("结账", settled, ""), ("复盘", False, "")]
    return Card("zucai:26999", "足彩 26999", "结账", steps, [], deadline, ["p.md"])


def test_watchdog_settle_late_retries_the_same_pair_once_and_rechecks_the_card(tmp_path):
    ctx = rules.Context(_prized(tmp_path), NOW, frozenset())
    late = _event("watchdog.alert", kind="settle_late", key="settle_late:26999:1h", retry=True)
    (a,) = rules.evaluate(late, _unsettled(), ctx)
    assert a.rule == "retry_after_watchdog" and a.key == "retry:settle_late:26999:1h"
    prized = _event("zucai.prizes.official")
    (first,) = _only(rules.evaluate(prized, _unsettled(), ctx), "settle_when_prized")
    assert a.commands == first.commands                 # 与头一次逐字相同的一对命令
    for argv in a.commands:
        parse_cli(argv)
    # 提醒是旧读数：读到时已经结了、头一次或另一次重试还在跑 → 不起
    assert rules.evaluate(late, _unsettled(settled=True), ctx) == []
    for running in ("settle_when_prized", "retry_after_watchdog"):
        busy = rules.Context(str(tmp_path), NOW, frozenset({running}))
        assert rules.evaluate(late, _unsettled(), busy) == []
    # 条件与头一次相同：已停售、卡上官方奖金 ✓、缓存里读得到单注
    assert rules.evaluate(late, _unsettled(prizes=False), ctx) == []
    assert rules.evaluate(late, _unsettled(deadline="2026-11-17 22:00"), ctx) == []
    assert rules.evaluate(late, _unsettled(deadline=None), ctx) == []
    assert rules.evaluate(late, _unsettled(), CTX) == []            # /data 下没有奖金缓存
    assert rules.evaluate(late, None, ctx) == []
    # 只推不重试的那一档（次日）不起作业；旧卡没有「结账」一步时按没结处理
    pushed_only = _event("watchdog.alert", kind="settle_late", key="settle_late:26999:next-day",
                         retry=False)
    assert rules.evaluate(pushed_only, _unsettled(), ctx) == []
    assert len(rules.evaluate(late, _settled_card(), ctx)) == 1
    # 在售期的研究 / 核验重试不受影响：停售后照旧不起
    research = _event("watchdog.alert", kind="research_late", key="research_late:26999:10h",
                      retry=True)
    assert rules.evaluate(research, _unsettled(), ctx) == []


def _jczq_files(tmp_path, *, kickoff="2026-11-17T21:00:00+08:00"):
    import json
    import os

    ddir = tmp_path / "jczq" / "daily" / "2026-11-17"
    ddir.mkdir(parents=True)
    (ddir / "jczq-legs-base.json").write_text(json.dumps({"legs": {
        "周二001": {"match_id": "m1", "kickoff_bj": kickoff}}}), encoding="utf-8")

    def write(name, hhmm):
        path = ddir / name
        path.write_text("{}", encoding="utf-8")
        at = datetime.fromisoformat(f"2026-11-17T{hhmm}:00").replace(tzinfo=BJ).timestamp()
        os.utime(path, (at, at))

    return write


def test_a_real_jczq_card_stops_research_after_the_last_kickoff(tmp_path):
    from nutmeg.agent.cards import jczq_card

    _jczq_files(tmp_path)
    drafted = _event("read.drafted", JCZQ, match_id="m1")
    for hour, started in ((13, 1), (20, 1), (21, 0), (23, 0)):       # 21:00 开球
        ctx = rules.Context(str(tmp_path), datetime(2026, 11, 17, hour, 0, tzinfo=BJ), frozenset())
        card = jczq_card(tmp_path, "2026-11-17", now=ctx.now)
        assert card.deadline == "2026-11-17 21:00"
        assert len(_only(rules.evaluate(drafted, card, ctx), "jczq_research_when_board")) == started


def test_a_stale_verdict_page_is_rewritten_once_and_a_fresh_one_is_left_alone(tmp_path):
    from nutmeg.agent.cards import jczq_card

    write = _jczq_files(tmp_path, kickoff="2026-11-17T23:00:00+08:00")
    ctx = rules.Context(str(tmp_path), datetime(2026, 11, 17, 18, 5, tzinfo=BJ), frozenset())
    drafted = _event("read.drafted", JCZQ, match_id="m1")

    def verdicts():
        card = jczq_card(tmp_path, "2026-11-17", now=ctx.now)
        return _only(rules.evaluate(drafted, card, ctx), "jczq_verdict_when_ready")

    write("research-周二001.json", "10:05")
    write("verdict.html", "12:30")
    assert verdicts() == []                                   # 页面比研究新：不动
    write("research-周二001.json", "18:03")                    # 晚到的研究
    (a,) = verdicts()
    assert a.commands == (("research", "verdict", "--day", "2026-11-17", "--data-dir",
                           str(tmp_path)),)
    write("verdict.html", "18:03")                            # 出页与研究落盘同一秒
    assert verdicts() == []                                   # 不循环重出
    write("verdict.html", "18:04")
    assert verdicts() == []
