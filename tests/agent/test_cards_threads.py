"""设计 3.1 的另外三类线程卡（2026-11-19）：实票、实验、竞赛，以及 brief 里的聚合卡。
卡仍只从权威文件与内核推出，读卡不建库、不拿写入租约。"""
import json
from datetime import datetime

from typer.testing import CliRunner

from nutmeg.agent import cards
from nutmeg.config.settings import AppSettings
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.cli import app
from nutmeg.ontology import build_ontology_kernel
from nutmeg.ontology.repository.rsi import GradeRow, VerdictRow
from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork
from nutmeg.ontology.rsi.models import VERDICT_PROTOCOL
from tests.decision.test_account_slip_book import _slip

NOW = datetime(2026, 11, 19, 12, 0, tzinfo=BJ)


def _notes(card):
    return {name: note for name, _, note in card.steps}


def _done(card):
    return {name: ok for name, ok, _ in card.steps}


def _scoreboard(root, tickets):
    (root / "scoreboard.json").write_text(json.dumps({"tickets": tickets}), encoding="utf-8")


# ── 实票 ─────────────────────────────────────────────────────────

def test_slip_card_walks_from_register_to_payout(tmp_path):
    _slip(tmp_path, "26166-T1", "renjiu", "2026-11-18", issue="26166")
    card = cards.card_for(tmp_path, "slip:26166-T1", now=NOW)
    assert card.title == "实票 26166-T1（足彩 26166）" and card.stage == "结算"
    assert _notes(card)["预审"] == "没有预审记录（补登）"
    assert "任九" in _notes(card)["登记"] and "¥2" in _notes(card)["登记"]
    assert _done(card) == {"预审": True, "登记": True, "结算": False, "奖金": False}

    _scoreboard(tmp_path, {"26166": {"encoded_at": "2026-11-19T10:00:00+08:00", "slips": [
        {"id": "26166-T1", "stake": 2, "payout": 117.0}]}})
    card = cards.card_for(tmp_path, "slip:26166-T1", now=NOW)
    assert card.stage == "已收尾"
    assert _notes(card)["结算"] == "已结 2026-11-19"
    assert _notes(card)["奖金"].startswith("派 ¥117（净 +115）")
    assert cards.card_for(tmp_path, "slip:nope", now=NOW) is None


def test_slip_card_reads_the_preview_log_and_trial_slips(tmp_path):
    from nutmeg.decision.day_decisions import log_preview

    _slip(tmp_path, "J1", "jczq", "2026-11-19")
    _slip(tmp_path, "B1", "renjiu", "2026-11-18", issue="26166", purchased=False)
    log_preview(tmp_path, placed_at="2026-11-19", channel="jczq", issue="", keys=["2", "1"],
                stake=2, vetoed=True, now=datetime(2026, 11, 19, 9, 30, tzinfo=BJ))
    jczq = cards.card_for(tmp_path, "slip:J1", now=NOW)
    assert jczq.title == "实票 J1（竞彩 2026-11-19）"
    assert _notes(jczq)["预审"] == "09:30 审过，当时被否决"
    trial = cards.card_for(tmp_path, "slip:B1", now=NOW)
    assert trial.stage == "已收尾" and "试玩" in _notes(trial)["登记"]
    assert _notes(trial)["结算"] == "试玩票，不进净值"


def test_slips_card_aggregates_pending_and_recent_without_ticket_detail(tmp_path):
    assert cards.card_for(tmp_path, "slips", now=NOW) is None        # 没有票就没有这张卡
    _slip(tmp_path, "26166-T1", "renjiu", "2026-11-18", issue="26166")
    _slip(tmp_path, "26166-T2", "renjiu", "2026-11-18", issue="26166")
    _slip(tmp_path, "J1", "jczq", "2026-11-12")                     # 待结超过 5 天
    _slip(tmp_path, "26165-T1", "renjiu", "2026-11-16", issue="26165")
    _slip(tmp_path, "26160-T1", "renjiu", "2026-11-06", issue="26160")
    _scoreboard(tmp_path, {
        "26165": {"encoded_at": "2026-11-18T10:36:15+08:00",
                  "slips": [{"id": "26165-T1", "stake": 2, "payout": 117.0}]},
        "26160": {"encoded_at": "2026-11-07T15:45:00+08:00",       # 三天以前结的，不进概览
                  "slips": [{"id": "26160-T1", "stake": 2, "payout": 0.0}]}})
    card = cards.card_for(tmp_path, "slips", now=NOW)
    assert (card.thread, card.title, card.stage) == ("slips", "实票", "待结")
    assert _notes(card)["待结"] == "3 张 ¥6：足彩 26166 ×2、竞彩 2026-11-12 ×1"
    assert _notes(card)["近三天结掉"] == "1 张：注金 ¥2，派 ¥117，净 +115（足彩 26165 ×1）"
    assert _notes(card)["超期未结"] == "J1（登记超过 5 天还没结）"
    assert card.waiting == ["查结算：J1 登记超过 5 天还没结"]
    assert "T1" not in _notes(card)["待结"]                        # 不逐张列


# ── 实验 ─────────────────────────────────────────────────────────

DOC = {
    "claim": "表态面集合的命中率不低于市场同尺寸 top-k", "mechanism": "m", "tier": "observation",
    "layer": "judgment", "population": "zucai", "min_tier": "price_only",
    "window": {"date_from": "2026-10-20", "n_min": 120, "date_to": "2026-12-31"},
    "falsifier": {"metric": "x_pp", "stratum": "zucai", "n_min": 120,
                  "bound": "ci_upper", "threshold_pp": 0.0, "direction": "lt_means_falsified"},
    "stop_rule": "n≥120", "quota_slot": False, "buckets": [], "rule_ids": [],
    "source_doc": "experiments/prereg-x.json", "registered_at": "2026-10-19", "duties": [],
}


def _register(tmp_path, monkeypatch, **docs):
    data, reg = tmp_path / "data", tmp_path / "registry"
    data.mkdir(exist_ok=True)
    reg.mkdir(exist_ok=True)
    for exp_id, extra in docs.items():
        path = reg / f"{exp_id}.json"
        path.write_text(json.dumps({**DOC, "exp_id": exp_id, **extra}), encoding="utf-8")
        r = CliRunner().invoke(app, ["rsi", "register", "--by", "Jun", str(path),
                                     "--data-dir", str(data)])
        assert r.exit_code == 0, r.output
    monkeypatch.setattr(cards, "REGISTRY_DIR", reg)
    return data


def _grade(data, exp, n, value, lo, hi, at="2026-11-18T10:45:00+08:00"):
    kernel = build_ontology_kernel(AppSettings(data_dir=data.resolve()))
    with OntologyUnitOfWork(kernel.engine) as uow:
        uow.rsi.insert_grade(GradeRow(
            grade_id=f"g-{exp}-{n}", exp_id=exp, mode="prospective", stratum="zucai", n_cum=n,
            metric="x_pp", metric_value_pp=value, ci_low_pp=lo, ci_high_pp=hi,
            distance_to_falsifier_pp=0, cost_axis_pp=None, as_of_policy="t", computed_by="t",
            inputs_hash="t", graded_at=at))
    return f"g-{exp}-{n}"


def _verdict(data, exp, verdict, grade_id, **snap):
    kernel = build_ontology_kernel(AppSettings(data_dir=data.resolve()))
    with OntologyUnitOfWork(kernel.engine) as uow:
        uow.rsi.insert_verdict(VerdictRow(
            verdict_id=f"v-{exp}", exp_id=exp, verdict=verdict, grade_id=grade_id,
            criterion_snapshot={"protocol": VERDICT_PROTOCOL, **snap},
            decided_at="2026-11-18T10:45:00+08:00"))


def test_exp_card_counts_down_to_the_next_look(tmp_path, monkeypatch):
    data = _register(tmp_path, monkeypatch, F14b={})
    card = cards.card_for(data, "exp:F14b", now=NOW)
    assert (card.title, card.stage, card.deadline) == ("实验 F14b", "样本", "2026-12-31")
    assert _notes(card)["登记"].startswith("2026-10-19｜judgment·observation｜表态面集合")
    assert _notes(card)["样本"] == "0/120"
    assert _notes(card)["看点"] == "下一看 n=40（第 1/3 看），还差 40"

    _grade(data, "F14b", 50, 1.0, -3.0, 5.0)              # z≈0.49：没到提前结账的门槛
    card = cards.card_for(data, "exp:F14b", now=NOW)
    assert _notes(card)["样本"] == "50/120"
    assert _notes(card)["看点"] == "下一看 n=80（第 2/3 看），还差 30"
    assert _notes(card)["判决"] == "未证 50/120" and not _done(card)["判决"]
    assert cards.card_for(data, "exp:nope", now=NOW) is None


def test_exp_card_says_when_a_look_has_arrived(tmp_path, monkeypatch):
    data = _register(tmp_path, monkeypatch, F14b={})
    _grade(data, "F14b", 45, 6.0, 5.0, 7.0)               # z≈11.8 ≥ 3.471：第一看提前成立
    card = cards.card_for(data, "exp:F14b", now=NOW)
    assert card.stage == "看点"
    assert _notes(card)["看点"] == "到达：此刻可判 survived（第 1/3 看提前成立），闭环下一轮记判决"


def test_exp_card_waits_on_a_human_exit_until_it_is_answered(tmp_path, monkeypatch):
    exits = {"exits": {"on_survived": "rule:C1", "on_falsified": "none", "on_expired": "none"}}
    data = _register(tmp_path, monkeypatch, F20=exits)
    gid = _grade(data, "F20", 120, 6.0, 5.0, 7.0)
    _verdict(data, "F20", "survived", gid)
    row = {"id": "RSI-abc123@2026-11-18", "status": "pending", "ref": "rsi-loop exit:F20:survived"}
    monkeypatch.setattr(cards, "_pending_proposals", lambda *a, **k: [row])
    card = cards.card_for(data, "exp:F20", now=NOW)
    assert card.stage == "出口" and card.deadline is None
    assert _notes(card)["判决"] == "实证" and _notes(card)["看点"] == "终看结账"
    assert _notes(card)["出口"] == "待签 RSI-abc123@2026-11-18：`rule:C1`"
    assert card.waiting == ["Jun：签或否 RSI-abc123@2026-11-18（F20 判 survived → `rule:C1`）"]

    monkeypatch.setattr(cards, "_pending_proposals", lambda *a, **k: [])
    card = cards.card_for(data, "exp:F20", now=NOW)
    assert card.stage == "已收尾" and card.waiting == []
    assert _notes(card)["出口"] == "`rule:C1`（待签里没有开着的项）"


def test_exps_card_names_only_what_needs_doing(tmp_path, monkeypatch):
    soon = {"window": {"date_from": "2026-10-20", "n_min": 120, "date_to": "2026-11-30"}}
    exits = {"exits": {"on_survived": "rule:C1", "on_falsified": "none", "on_expired": "none"}}
    data = _register(tmp_path, monkeypatch, F14b={}, K2=soon, F20=exits, F18={},
                     F9={"role": "monitor"})
    _grade(data, "F14b", 70, 1.0, -3.0, 5.0)
    _grade(data, "K2", 25, 1.0, -3.0, 5.0)
    _grade(data, "F18", 45, 6.0, 5.0, 7.0)                # 看点到达
    _verdict(data, "F20", "survived", _grade(data, "F20", 120, 6.0, 5.0, 7.0))
    row = {"id": "RSI-abc123@2026-11-18", "status": "pending", "ref": "rsi-loop exit:F20:survived"}
    monkeypatch.setattr(cards, "_pending_proposals", lambda *a, **k: [row])
    card = cards.card_for(data, "exps", now=NOW)
    assert (card.thread, card.title, card.stage) == ("exps", "实验", "出口待办")
    assert _notes(card)["在跑"] == ("4 个（待判 3、只监测 1），已结账或退役 1 个；"
                                   "最近的看点：F14b 还差 10")
    assert _notes(card)["看点到达"] == "F18（可判 survived）"
    assert _notes(card)["出口待办"] == "F20 判 survived → `rule:C1`"
    assert _notes(card)["14 天内到期"] == "K2（2026-11-30，25/120）"
    assert card.waiting == ["Jun：签或否 RSI-abc123@2026-11-18（F20 判 survived → `rule:C1`）"]
    # 监测实验照常 grade、不走看点与判决：不占「卡在哪一步」，也没有到期
    monitor = cards.card_for(data, "exp:F9", now=NOW)
    assert (monitor.stage, monitor.deadline) == ("只监测", None)
    assert _notes(monitor)["看点"] == "只监测，不判决" and _notes(monitor)["判决"] == "不判决"


def test_a_retired_experiment_reads_as_retired(tmp_path, monkeypatch):
    data = _register(tmp_path, monkeypatch, F5={})
    r = CliRunner().invoke(app, ["rsi", "deploy", "--exp", "F5", "--retire", "--reason", "x",
                                 "--by", "Jun", "--data-dir", str(data)])
    assert r.exit_code == 0, r.output
    card = cards.card_for(data, "exp:F5", now=NOW)
    assert (card.stage, card.deadline) == ("已退役", None)
    assert _notes(card)["判决"] == "退役" and _notes(card)["出口"] == "退役，无出口"
    assert cards.card_for(data, "exps", now=NOW).steps[0][2].startswith("0 个（待判 0、只监测 0）")


def test_exp_cards_never_create_or_lock_the_kernel(tmp_path, monkeypatch):
    missing = cards.card_for(tmp_path, "exp:F14b", now=NOW)
    assert missing.stage == "读不出" and "内核库不在" in missing.steps[0][2]
    assert cards.card_for(tmp_path, "exps", now=NOW) is None
    assert not (tmp_path / "ontology").exists() and not (tmp_path / "state").exists()

    # 库在的时候也不开工作单元：那会去拿写入租约，路由每 30 秒读一轮卡，不能跟定时作业抢锁
    data = _register(tmp_path, monkeypatch, F14b={})

    def no_lease(self):
        raise AssertionError("读卡不该开 OntologyUnitOfWork")

    monkeypatch.setattr(OntologyUnitOfWork, "__enter__", no_lease)
    assert cards.card_for(data, "exp:F14b", now=NOW).stage == "样本"
    assert cards.card_for(data, "exps", now=NOW).stage == "正常"


def test_cli_card_and_brief_know_the_new_threads(tmp_path):
    _slip(tmp_path, "26166-T1", "renjiu", "2026-11-18", issue="26166")
    runner = CliRunner()
    one = runner.invoke(app, ["agent", "card", "slip:26166-T1", "--data-dir", str(tmp_path)])
    assert one.exit_code == 0
    assert one.output.startswith("slip:26166-T1｜实票 26166-T1（足彩 26166）")
    gone = runner.invoke(app, ["agent", "card", "exp:nope", "--data-dir", str(tmp_path)])
    assert gone.exit_code == 0 and "读不出" in gone.output          # 内核库不在：照实写，不当成没有
    none = runner.invoke(app, ["agent", "card", "arena:2026-11-19", "--data-dir", str(tmp_path)])
    assert none.exit_code == 1 and "没有这条线程" in none.output
    brief = runner.invoke(app, ["agent", "brief", "--data-dir", str(tmp_path)])
    assert "slips｜实票｜卡在：待结" in brief.output and "slip:26166-T1" not in brief.output


# ── 竞赛 ─────────────────────────────────────────────────────────

def _arena(root, *, frozen=True, tickets=2, settled=0):
    adir = root / "jczq" / "arena"
    adir.mkdir(parents=True, exist_ok=True)
    day = "2026-11-19"
    if frozen:
        (adir / "days.jsonl").write_text(json.dumps({
            "day": day, "frozen_at": f"{day}T18:40:05+08:00", "source": "sporttery",
            "candidates": 4, "tickets": tickets, "empty": ["a", "b", "c"]}) + "\n", "utf-8")
    rows = [{"ticket_id": f"{day}:T{i}", "day": day, "track": f"T{i}", "stake": 10}
            for i in range(tickets if frozen else 0)]
    rows.append({"ticket_id": "2026-11-18:T0", "day": "2026-11-18", "track": "T0", "stake": 10})
    (adir / "tickets.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")
    done = [{"ticket_id": f"{day}:T{i}", "day": day, "status": "lost", "payout": 0.0, "pnl": -10.0}
            for i in range(settled)]
    (adir / "settled.jsonl").write_text("".join(json.dumps(r) + "\n" for r in done), "utf-8")


def test_arena_card_freeze_then_settle_all_virtual(tmp_path):
    assert cards.card_for(tmp_path, "arena:2026-11-19", now=NOW) is None     # 没有竞赛目录
    _arena(tmp_path, frozen=False)
    card = cards.card_for(tmp_path, "arena:2026-11-19", now=NOW)
    assert (card.title, card.stage, card.deadline) == (
        "竞赛 2026-11-19（全程虚拟）", "冻结", "2026-11-19 18:40")
    assert _notes(card)["冻结"] == "未冻结（每天 18:40）"

    _arena(tmp_path, tickets=2, settled=1)
    late = datetime(2026, 11, 20, 9, 0, tzinfo=BJ)
    card = cards.card_for(tmp_path, "arena:2026-11-19", now=late)
    assert card.stage == "结算" and card.deadline is None
    assert _notes(card)["冻结"] == "18:40 冻结：候选 4 场，虚拟单 2 张，不出单的赛道 3 条"
    assert _notes(card)["结算"] == "1/2，虚拟净 -10"

    _arena(tmp_path, tickets=2, settled=2)
    assert cards.card_for(tmp_path, "arena:2026-11-19", now=late).stage == "已收尾"
    assert cards.card_for(tmp_path, "arena:not-a-day", now=late) is None


# ── brief ───────────────────────────────────────────────────────

def test_brief_appends_aggregate_cards_after_the_existing_ones(tmp_path, monkeypatch):
    base = [c.thread for c in cards.brief(tmp_path, now=NOW)]
    assert base == ["jczq:2026-11-19", "inbox", "wallet:2026-11", "ops"]   # 没有就不列

    data = _register(tmp_path, monkeypatch, F14b={})
    _slip(data, "26166-T1", "renjiu", "2026-11-18", issue="26166")
    _arena(data)
    threads = [c.thread for c in cards.brief(data, now=NOW)]
    assert threads == ["jczq:2026-11-19", "inbox", "wallet:2026-11", "ops",
                       "slips", "exps", "arena:2026-11-19"]
    assert not any(t.startswith(("slip:", "exp:")) for t in threads)       # 不逐张、逐个列
