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
