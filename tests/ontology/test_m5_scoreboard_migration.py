from datetime import UTC, datetime
from pathlib import Path

from nutmeg.config.settings import AppSettings
from nutmeg.ontology.actions.artifact_ingest import ArtifactIngestRequest
from nutmeg.ontology.actions.models import ActorRole
from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork
from nutmeg.ontology.scoreboard.models import ScoreboardObservationRow
from nutmeg.ontology.wiring import build_ontology_kernel

AT = "2026-08-24T10:00:00+00:00"


def _kernel(tmp_path: Path):
    kernel = build_ontology_kernel(AppSettings(data_dir=tmp_path / "data"))
    report = kernel.initialize()
    return kernel, report


def _artifact(kernel, key: str) -> tuple[str, str]:
    outcome = kernel.artifact_ingest.ingest(
        ArtifactIngestRequest(
            content=f'{{"key":"{key}"}}'.encode(),
            content_type="application/json",
            source_name="m5-test",
            source_type="fixture",
            actor_id="source:m5-test",
            actor_role=ActorRole.CONNECTOR,
            idempotency_key=f"m5:artifact:{key}",
            retrieved_at=datetime(2026, 8, 24, 10, tzinfo=UTC),
        )
    )
    artifact_id = next(
        ref.object_id
        for ref in outcome.result_refs
        if ref.object_type == "source_artifact"
    )
    return outcome.action_id, artifact_id


def _observation(
    observation_id: str,
    action_id: str,
    *,
    supersedes: str | None = None,
) -> ScoreboardObservationRow:
    return ScoreboardObservationRow(
        scoreboard_observation_id=observation_id,
        group_key="adjudications",
        metric_key="rejected_evidence_coverage",
        tally="4/5",
        detail="four of five decisions record rejected evidence",
        status="active",
        numerator=4.0,
        denominator=5.0,
        value=0.8,
        unit="ratio",
        evidence_refs=[{"object_type": "adjudication", "object_id": "adj-1"}],
        effective_at=AT,
        recorded_at=AT,
        supersedes_observation_id=supersedes,
        action_id=action_id,
    )


def test_repository_round_trips_observation_revisions_and_latest_as_of(
    tmp_path: Path,
) -> None:
    kernel, _report = _kernel(tmp_path)
    action_one, _artifact_one = _artifact(kernel, "observation-one")
    action_two, _artifact_two = _artifact(kernel, "observation-two")
    first = _observation("sbo-1", action_one)
    second = _observation("sbo-2", action_two, supersedes="sbo-1")

    with OntologyUnitOfWork(kernel.engine) as uow:
        uow.scoreboard.insert_observation(first)
        assert uow.scoreboard.observation("sbo-1") == first
        uow.scoreboard.insert_observation(second)

    with OntologyUnitOfWork(kernel.engine) as uow:
        assert uow.scoreboard.latest_observations(AT) == [second]
        assert uow.scoreboard.count_observations() == 2
