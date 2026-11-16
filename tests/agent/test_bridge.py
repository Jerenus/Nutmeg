"""内核 outbox → 事件账：第一次从最新序号开始（不回灌），之后只转新的、按游标不重复；只读内核。"""
from nutmeg.agent import bridge, events
from nutmeg.ontology.actions.rsi_actions import (
    RecordVerdictRequest,
    RegisterExperimentRequest,
    RsiActions,
)
from nutmeg.ontology.actions.service import ActionService
from nutmeg.ontology.repository.connection import build_ontology_engine
from nutmeg.ontology.repository.migrations import run_migrations
from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork
from tests.ontology.test_rsi_actions import F2_DOC, HUMAN, SYSTEM, T0, _grade


def _kernel(data_dir):
    engine = build_ontology_engine(data_dir / "ontology" / "ontology.db")
    run_migrations(engine)
    return RsiActions(ActionService(lambda: OntologyUnitOfWork(engine)))


def test_bridge_starts_at_the_tip_then_converts_new_rsi_actions(tmp_path):
    actions = _kernel(tmp_path)
    actions.register_experiment(RegisterExperimentRequest(
        doc=F2_DOC, idempotency_key="reg:F2", requested_at=T0, **HUMAN))
    assert bridge.sync(tmp_path) == 0                      # 第一次：只记下最新序号
    actions.grade_experiment(_grade("F2", "g:p", mode="prospective", n=140, lo=2.5, hi=9.0))
    actions.record_verdict(RecordVerdictRequest(
        exp_id="F2", idempotency_key="v:s", requested_at=T0, **SYSTEM))
    assert bridge.sync(tmp_path) == 2
    rows = events.thread_events(tmp_path, "exp:F2")
    assert [r.topic for r in rows] == ["rsi.grade", "rsi.verdict"]
    assert rows[0].payload["exp_id"] == "F2" and rows[0].payload["n_cum"] == 140
    assert bridge.sync(tmp_path) == 0


def test_no_kernel_database_means_nothing_to_bridge(tmp_path):
    assert bridge.sync(tmp_path) == 0
    assert not (tmp_path / "ontology" / "ontology.db").exists()


def test_thread_for_prefers_experiment_then_board_then_match():
    assert bridge.thread_for({"exp_id": "F2", "board_key": "zucai:1"}) == "exp:F2"
    assert bridge.thread_for({"board_key": "zucai:26165"}) == "zucai:26165"
    assert bridge.thread_for({"match_id": "m-1"}) == "match:m-1"
    assert bridge.thread_for({}) == "ops"


def test_history_before_the_first_sync_is_not_replayed_and_rejections_are_skipped(tmp_path):
    from nutmeg.ontology.actions.models import ActorRole

    actions = _kernel(tmp_path)
    actions.register_experiment(RegisterExperimentRequest(
        doc=F2_DOC, idempotency_key="reg:F2", requested_at=T0, **HUMAN))
    actions.grade_experiment(_grade("F2", "g:old", mode="prospective", n=140, lo=2.5, hi=9.0))
    assert bridge.sync(tmp_path) == 0                       # 第一次之前的结账不回灌
    actions.record_verdict(RecordVerdictRequest(              # 人不能记判决 → rejected
        exp_id="F2", idempotency_key="v:h", requested_at=T0,
        actor_id="op:jun", actor_role=ActorRole.JUDGE_OPERATOR))
    assert bridge.sync(tmp_path) == 0
    assert events.thread_events(tmp_path, "exp:F2") == []


def test_kernel_times_are_stored_in_beijing_time(tmp_path):
    actions = _kernel(tmp_path)
    actions.register_experiment(RegisterExperimentRequest(
        doc=F2_DOC, idempotency_key="reg:F2", requested_at=T0, **HUMAN))
    bridge.sync(tmp_path)
    actions.grade_experiment(_grade("F2", "g:p", mode="prospective", n=140, lo=2.5, hi=9.0))
    bridge.sync(tmp_path)
    (row,) = events.thread_events(tmp_path, "exp:F2")
    assert row.occurred_at.endswith("+08:00")


def test_a_backlog_larger_than_one_batch_is_drained(tmp_path):
    actions = _kernel(tmp_path)
    actions.register_experiment(RegisterExperimentRequest(
        doc=F2_DOC, idempotency_key="reg:F2", requested_at=T0, **HUMAN))
    bridge.sync(tmp_path)
    for i in range(3):
        actions.grade_experiment(_grade("F2", f"g:{i}", mode="prospective", n=140 + i, lo=2.5,
                                        hi=9.0))
    assert bridge.sync(tmp_path, limit=1) == 3
