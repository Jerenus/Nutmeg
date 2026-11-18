from pathlib import Path

from nutmeg.ontology.repository.connection import build_ontology_engine
from nutmeg.ontology.repository.migrations import run_migrations
from nutmeg.ontology.repository.rsi import (
    AmendmentRow,
    DutyInstanceRow,
    DutyRow,
    ExperimentRow,
)
from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork
from nutmeg.product.repository import ProductReadRepository


def test_experiments_timeline_and_duties_due(tmp_path: Path):
    engine = build_ontology_engine(tmp_path / "o.db")
    run_migrations(engine)
    with OntologyUnitOfWork(engine) as uow:
        uow.rsi.insert_experiment(
            ExperimentRow(
                exp_id="F2",
                claim="c",
                mechanism="m",
                tier="observation",
                layer="judgment",
                population="zucai",
                min_tier="price_only",
                window={"issue_from": "26126", "issue_to": "26137"},
                falsifier={
                    "metric": "home_resid_pp",
                    "stratum": "zucai",
                    "n_min": 140,
                    "bound": "ci_upper",
                    "threshold_pp": 2.0,
                    "direction": "lt_means_falsified",
                },
                stop_rule="s",
                quota_slot=False,
                buckets=[],
                rule_ids=[],
                replay_spec=None,
                dream_ref=None,
                variants_tried=None,
                source_doc="x",
                registered_at="2026-09-14",
                frozen_hash="h" * 64,
                created_at="2026-09-18T20:00:00+08:00",
            )
        )
        uow.rsi.insert_duty(
            DutyRow(
                duty_id="F2:obs",
                exp_id="F2",
                recurrence="per_day",
                scope="day",
                deadline_rule="earliest_kickoff",
                instrument=["x", "{issue}"],
                artifact_glob="y",
                description="",
            )
        )
        uow.rsi.insert_duty_instance(
            DutyInstanceRow(
                duty_id="F2:obs",
                day="2026-09-19",
                match_id="",
                issue="26129",
                due_at="2026-09-19T00:30:00+08:00",
                fulfilled_at=None,
                artifact_path=None,
                artifact_hash=None,
            )
        )
    repo = ProductReadRepository(engine)
    exps = repo.experiments(as_of="2026-09-18T21:00:00+08:00")
    assert [e["exp_id"] for e in exps] == ["F2"] and exps[0]["status"] == "registered"
    assert exps[0]["falsifier"]["threshold_pp"] == 2.0
    tl = repo.experiment_timeline("F2", as_of="2026-09-18T21:00:00+08:00")
    assert tl[0]["kind"] == "registered" and tl[0]["at"] == "2026-09-18T20:00:00+08:00"
    assert tl[0]["falsifier"]["threshold_pp"] == 2.0
    due = repo.duties_due("2026-09-19", now="2026-09-18T21:00:00+08:00")
    assert [d["duty_id"] for d in due] == ["F2:obs"]
    assert repo.experiments(as_of="2026-09-18T19:00:00+08:00") == []  # 登记之前看不见
    # 2026-10-19：UTC 的 as_of 按时刻比（登记 20:00+08:00 ＝ 12:00Z；13:00Z 已经看得见）
    assert [e["exp_id"] for e in repo.experiments(as_of="2026-09-18T13:00:00+00:00")] == ["F2"]
    assert repo.experiments(as_of="2026-09-18T11:00:00+00:00") == []


def test_timeline_and_duties_compare_instants_not_offset_strings(tmp_path: Path):
    """库里的 RSI 时间戳是 +08:00，as_of / now 可以是 UTC：按字符串比，登记后 8 小时内的实验
    时间线是空的、同时段的记录看不见、已过期的 duty 还挂着。"""
    engine = build_ontology_engine(tmp_path / "o.db")
    run_migrations(engine)
    with OntologyUnitOfWork(engine) as uow:
        uow.rsi.insert_experiment(
            ExperimentRow(
                exp_id="F2", claim="c", mechanism="m", tier="observation", layer="judgment",
                population="zucai", min_tier="price_only",
                window={"issue_from": "26126", "issue_to": "26137"},
                falsifier={"metric": "home_resid_pp", "stratum": "zucai", "n_min": 140,
                           "bound": "ci_upper", "threshold_pp": 2.0,
                           "direction": "lt_means_falsified"},
                stop_rule="s", quota_slot=False, buckets=[], rule_ids=[], replay_spec=None,
                dream_ref=None, variants_tried=None, source_doc="x",
                registered_at="2026-09-14", frozen_hash="h" * 64,
                created_at="2026-09-18T20:00:00+08:00",          # ＝ 12:00Z
            )
        )
        uow.rsi.insert_amendment(
            AmendmentRow(
                amendment_id="am-1", exp_id="F2", what="w", why="y", rule_check="ok",
                mechanism_note=None, amended_at="2026-09-18T20:30:00+08:00",  # ＝ 12:30Z
            )
        )
        uow.rsi.insert_duty(
            DutyRow(duty_id="F2:obs", exp_id="F2", recurrence="per_day", scope="day",
                    deadline_rule="earliest_kickoff", instrument=["x"], artifact_glob="y",
                    description="")
        )
        uow.rsi.insert_duty_instance(
            DutyInstanceRow(duty_id="F2:obs", day="2026-09-19", match_id="", issue="26129",
                            due_at="2026-09-19T00:30:00+08:00",       # ＝ 09-18 16:30Z
                            fulfilled_at=None, artifact_path=None, artifact_hash=None)
        )
    repo = ProductReadRepository(engine)

    # 13:00Z 在登记（12:00Z）与修订（12:30Z）之后；字符串序相反（"…T20…" > "…T13…"）
    kinds = [r["kind"] for r in repo.experiment_timeline("F2", as_of="2026-09-18T13:00:00Z")]
    assert kinds == ["registered", "amendment"]
    # 12:15Z 夹在两者之间
    kinds = [r["kind"] for r in repo.experiment_timeline("F2", as_of="2026-09-18T12:15:00Z")]
    assert kinds == ["registered"]
    # 11:00Z 在登记之前；写成 +10:00 时字符串序相反（"…T21…" > "…T20…"）
    assert repo.experiment_timeline("F2", as_of="2026-09-18T21:00:00+10:00") == []

    # duty 到期 16:30Z：16:00Z 还没到期，17:00Z 已过期；字符串序两次都说「没到期」
    assert [d["duty_id"] for d in repo.duties_due("2026-09-19", now="2026-09-18T16:00:00Z")] == [
        "F2:obs"
    ]
    assert repo.duties_due("2026-09-19", now="2026-09-18T17:00:00Z") == []
