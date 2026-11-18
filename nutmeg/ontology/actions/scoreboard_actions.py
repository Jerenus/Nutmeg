"""Governed Action for scoreboard observations."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from nutmeg.ontology.actions.models import (
    ActionCommand,
    ActionOutcome,
    ActorRole,
    ObjectRef,
)
from nutmeg.ontology.actions.service import ActionService
from nutmeg.ontology.scoreboard.models import (
    ScoreboardObservationRow,
)


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


def _required(value: str, name: str) -> None:
    if not value.strip():
        raise ValueError(f"{name} is required")


@dataclass(frozen=True, slots=True)
class RecordScoreboardObservationRequest:
    group_key: str
    metric_key: str
    tally: str
    detail: str
    status: str
    numerator: float | None
    denominator: float | None
    value: float | None
    unit: str | None
    evidence_refs: list[ObjectRef]
    effective_at: datetime
    supersedes_observation_id: str | None
    actor_id: str
    actor_role: ActorRole
    idempotency_key: str
    requested_at: datetime

    def __post_init__(self) -> None:
        _require_aware(self.effective_at, "effective_at")
        _require_aware(self.requested_at, "requested_at")
        for name in ("group_key", "metric_key", "tally", "detail", "status"):
            _required(getattr(self, name), name)
        if not self.evidence_refs:
            raise ValueError("evidence_refs cannot be empty")
        if any(
            not ref.object_type.strip() or not ref.object_id.strip()
            for ref in self.evidence_refs
        ):
            raise ValueError("evidence_refs must contain non-blank object refs")
        for number, name in (
            (self.numerator, "numerator"),
            (self.denominator, "denominator"),
            (self.value, "value"),
        ):
            if number is not None and not math.isfinite(float(number)):
                raise ValueError(f"{name} must be finite")
        if self.denominator is not None and self.denominator < 0:
            raise ValueError("denominator cannot be negative")
        if (
            self.numerator is not None
            and self.denominator is not None
            and self.numerator > self.denominator
        ):
            raise ValueError("numerator cannot exceed denominator")


class ScoreboardActions:
    def __init__(self, action_service: ActionService) -> None:
        self._action_service = action_service

    def record_observation(
        self, request: RecordScoreboardObservationRequest
    ) -> ActionOutcome:
        evidence_refs = [ref.to_dict() for ref in request.evidence_refs]
        command = ActionCommand.create(
            action_type="record_scoreboard_observation",
            actor_id=request.actor_id,
            actor_role=request.actor_role,
            idempotency_key=request.idempotency_key,
            payload={
                "group_key": request.group_key,
                "metric_key": request.metric_key,
                "tally": request.tally,
                "detail": request.detail,
                "status": request.status,
                "numerator": request.numerator,
                "denominator": request.denominator,
                "value": request.value,
                "unit": request.unit,
                "evidence_refs": evidence_refs,
                "effective_at": request.effective_at.astimezone(UTC).isoformat(),
                "supersedes_observation_id": request.supersedes_observation_id,
            },
            requested_at=request.requested_at,
        )

        def handler(uow, action) -> tuple[ObjectRef, ...]:
            current = uow.scoreboard.current_observation(
                request.group_key, request.metric_key
            )
            if request.supersedes_observation_id is not None:
                superseded = uow.scoreboard.observation(
                    request.supersedes_observation_id
                )
                if superseded is None:
                    raise ValueError(
                        f"scoreboard observation {request.supersedes_observation_id} "
                        "does not exist"
                    )
                if (superseded.group_key, superseded.metric_key) != (
                    request.group_key,
                    request.metric_key,
                ):
                    raise ValueError("a revision must keep the same group and metric keys")
            if current is not None and (
                request.supersedes_observation_id
                != current.scoreboard_observation_id
            ):
                raise ValueError(
                    "a scoreboard observation revision must supersede the current leaf"
                )
            if current is None and request.supersedes_observation_id is not None:
                raise ValueError(
                    "a scoreboard observation revision must supersede the current leaf"
                )
            observation_id = f"sbo-{uuid4().hex}"
            uow.scoreboard.insert_observation(
                ScoreboardObservationRow(
                    scoreboard_observation_id=observation_id,
                    group_key=request.group_key,
                    metric_key=request.metric_key,
                    tally=request.tally,
                    detail=request.detail,
                    status=request.status,
                    numerator=request.numerator,
                    denominator=request.denominator,
                    value=request.value,
                    unit=request.unit,
                    evidence_refs=evidence_refs,
                    effective_at=request.effective_at.astimezone(UTC).isoformat(),
                    recorded_at=action.requested_at,
                    supersedes_observation_id=request.supersedes_observation_id,
                    action_id=action.action_id,
                )
            )
            return (ObjectRef("scoreboard_observation", observation_id),)

        return self._action_service.execute(command, handler)
