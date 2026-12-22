"""迭代回路状态（2026-11-23）：该做而没做的从账上现算，只读。"""
import json
from datetime import datetime

from typer.testing import CliRunner

from nutmeg.decision import issue_tallies as it
from nutmeg.decision import iteration_loop as il
from nutmeg.decision import proposals
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.cli import app

NOW = datetime(2026, 11, 23, 15, 0, tzinfo=BJ)
DRAW = "3 3 3 1 0 3 1 3 3 3 0 3 1 0"


def _write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _issue(data, issue, deadline):
    _write(data / "zucai" / f"{issue}-issue.json", {"sale_deadline": deadline})


def _slip(data, slip_id, issue, channel="renjiu"):
    with (data / "betslips.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"slip_id": slip_id, "issue": issue, "channel": channel,
                            "purchased": True}) + "\n")


def test_retro_steps_name_the_next_command_for_each_unfinished_issue(tmp_path):
    data = tmp_path / "data"
    _issue(data, "26166", "2026-11-20T22:00:00+08:00")     # 开奖没入库
    _issue(data, "26167", "2026-11-21T22:00:00+08:00")     # 开奖了，没记账没计数
    _issue(data, "26168", "2026-11-22T20:30:00+08:00")     # 全做完
    _issue(data, "26169", "2026-11-24T22:00:00+08:00")     # 还没停售：不列
    _issue(data, "26100", "2026-08-01T22:00:00+08:00")     # 三周以前：不列
    _write(data / "zucai" / "official-results.json", {"26167": DRAW, "26168": DRAW})
    _write(data / "zucai" / "official-prizes.json",
           {"issues": {"26168": {"renjiu": {"stake_amount": 3660.0}}}})
    _slip(data, "26167-T1", "26167")
    _slip(data, "26168-T1", "26168")
    _write(data / "scoreboard.json", {"tickets": {"26168": {
        "draw": DRAW, "slips": [{"id": "26168-T1", "stake": 384, "payout": 0.0}]}}})
    (data / "zucai" / "26168-packet.md").write_text(
        "## §5 复盘\n开 3 3 3\n票 9/14\n结论一条\n", encoding="utf-8")
    tallies = [it.record("26168", "shape.d0", hits=0, total=1)]

    rows = {r["issue"]: r for r in il.retro_steps(data, tallies, NOW)}
    assert sorted(rows) == ["26166", "26167", "26168"]
    assert rows["26166"]["todo"] == ["uv run nutmeg zucai-official --issue 26166"]
    assert rows["26167"]["pending"] == ["26167-T1"]
    assert rows["26167"]["todo"] == ["uv run nutmeg retro encode --issue 26167",
                                     "uv run nutmeg retro tally auto --issue 26167"]
    done = rows["26168"]
    assert (done["encoded"], done["tallied"], done["retro"], done["prizes"], done["todo"]) == (
        True, True, True, True, [])


def test_jqc_tickets_without_a_scoreboard_row_are_listed(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    _slip(data, "26242-JQC1", "jqc-26242", channel="jinqiucai")
    _slip(data, "26243-JQC1", "jqc-26243", channel="jinqiucai")
    _write(data / "scoreboard.json", {"tickets": {"jqc-26242": {
        "slips": [{"id": "26242-JQC1", "stake": 256, "payout": 0.0}]}}})
    assert il.jqc_unsettled(data) == ["26243-JQC1"]


def test_counters_are_ready_after_ten_issues_and_carry_a_wilson_interval():
    rows = [it.record(str(26150 + i), "licence.k3", hits=1, total=1) for i in range(10)]
    rows += [it.record(str(26150 + i), "licence.k5", hits=1, total=1) for i in range(9)]
    # 并排形每期一格：基线 13 期就已过门槛，逐期行不够 10 条也算
    rows += [it.record("≤26161", "shape.d0", hits=4, total=13),
             it.record("26162", "shape.d0", hits=1, total=1)]
    ready = {c["counter"]: c for c in il.counters_ready(rows)}
    assert sorted(ready) == ["licence.k3", "shape.d0"]
    assert (ready["shape.d0"]["hits"], ready["shape.d0"]["total"]) == (5, 14)
    lo, hi = ready["licence.k3"]["ci"]
    assert 0.70 < lo < 0.75 and hi == 1.0          # 10/10 的 Wilson 下界约 72%


def test_counters_with_a_market_expectation_show_it_next_to_the_reading():
    """2026-12-15（许可单开平计数）：带市场预期的计数项在回路读数里一起给，能和市场比；
    有一期缺预期就不给。"""
    rows = [it.record(str(26185 + i), "licence.single_draw", hits=i % 2, total=1,
                      expected=0.25) for i in range(10)]
    rows += [it.record(str(26185 + i), "licence.single", hits=1, total=1,
                       expected=None if i == 3 else 0.6) for i in range(10)]
    ready = {c["counter"]: c for c in il.counters_ready(rows)}
    assert ready["licence.single_draw"]["expected"] == 2.5
    assert ready["licence.single"]["expected"] is None
    text = il.render({"at": "2026-12-15T10:00:00", "retro": [], "jqc_unsettled": [],
                      "counters_ready": list(ready.values()),
                      "proposals": {"pending": 0, "signed_not_done": [], "due_soon": []},
                      "corrections_open": [], "trials_unrevealed": 0,
                      "experiments": {"exits": [], "falsified_columns": [], "unreachable": [],
                                      "errors": []}})
    assert "licence.single_draw  5/10＝50% [" in text and "，市场预期 2.5（25%）" in text


def test_proposals_state_lists_signed_but_not_done_without_settling_due_ones(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    signed = proposals.propose(data, title="已签没做", at="2026-11-20T10:00:00+08:00")
    done = proposals.propose(data, title="已签已做", at="2026-11-20T10:01:00+08:00")
    due = proposals.propose(data, title="快到期", at="2026-11-12T10:00:00+08:00")
    proposals.answer(data, [signed, done], "sign", words="同意",
                     at="2026-11-21T09:00:00+08:00")
    proposals.done(data, done, result="做了", at="2026-11-22T09:00:00+08:00")
    before = (data / "proposals.jsonl").read_bytes()

    state = il.proposals_state(data, "2026-11-23")
    assert [r["id"] for r in state["signed_not_done"]] == [signed]
    assert [r["id"] for r in state["due_soon"]] == [due]
    assert state["pending"] == 1
    assert (data / "proposals.jsonl").read_bytes() == before     # 只读：不落到期默认答复


def test_cli_prints_every_section_and_writes_nothing(tmp_path):
    data = tmp_path / "data"
    _issue(data, "26168", "2026-11-22T20:30:00+08:00")
    before = sorted(p.relative_to(data).as_posix() for p in data.rglob("*") if p.is_file())
    result = CliRunner().invoke(app, ["retro", "loop", "--data-dir", str(data)])
    assert result.exit_code == 0, result.output
    for head in ("## 1 复盘与 2 计数", "## 2 计数项到读数门槛", "## 3 提案", "## 4–8"):
        assert head in result.output
    # 连内核库都不建：读路径只读
    assert sorted(p.relative_to(data).as_posix() for p in data.rglob("*") if p.is_file()) == before


def test_upset_shape_is_read_by_match_count_not_issue_count():
    """翻车形状原文「n=40 前只记不用」：按累计场数读，不按满 10 期。"""
    few = [it.record(str(26161 + i), "upset_shape.all", hits=2, total=3) for i in range(12)]
    assert not [c for c in il.counters_ready(few) if c["counter"] == "upset_shape.all"]
    enough = few + [it.record("26173", "upset_shape.all", hits=2, total=4)]
    ready = {c["counter"]: c for c in il.counters_ready(enough)}
    assert (ready["upset_shape.all"]["total"], ready["upset_shape.all"]["gate_n"]) == (40, 40)
    weak = [it.record(str(26161 + i), "upset_shape.weak", hits=1, total=2) for i in range(15)]
    assert not [c for c in il.counters_ready(weak) if c["counter"] == "upset_shape.weak"]


def test_kept_falsified_column_is_one_quiet_line_and_withdrawn_ones_are_gone():
    """2026-12-22 Jun：撤「关注度」「表态面」，留「初稿留丢」并标明已证伪——4–8 不再催这三列。"""
    exp = {"exits": [], "falsified_columns": [], "unreachable": [], "errors": [],
           "kept_columns": [{"exp": "S2", "columns": ["初稿留丢"]}]}
    text = il.render({"at": "2026-12-22T10:00:00", "retro": [], "jqc_unsettled": [],
                      "counters_ready": [],
                      "proposals": {"pending": 0, "signed_not_done": [], "due_soon": []},
                      "corrections_open": [], "trials_unrevealed": 0, "experiments": exp})
    assert "已证伪仍挂着分析包列" not in text
    assert "S2 →「初稿留丢」（Jun 2026-12-22 定了留，标「已证伪，仅供选场参考」；不再催）" in text
    assert "关注度" not in text and "表态面" not in text
