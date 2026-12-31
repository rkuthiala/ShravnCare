"""Celery Beat SLA monitor for AarogyaSeva & ShravnCare (auto-backup flip, SOS, NABL 90m)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.modules.seva.schemas import CareVisitStatus
from app.modules.seva.visits import (
    NABL_COLD_CHAIN_SLA_MINUTES,
    SAFETY_CHECKIN_TIMEOUT_MINUTES,
    CareVisitService,
)

PRE_SLOT_CHECKIN_LEAD_MIN = 30
AUTO_FLIP_GRACE_MIN = 10  # Unconfirmed by T-20m -> auto-flip to backup with ₹50 bonus


@dataclass(frozen=True, slots=True)
class SevaSlaSweepResult:
    flipped_to_backup_ids: tuple[UUID, ...]
    safety_escalation_visit_ids: tuple[UUID, ...]
    nabl_sla_breach_sample_ids: tuple[UUID, ...]


def run_seva_sla_sweep(
    *,
    visit_service: CareVisitService,
    tenant_id: UUID,
    now: datetime | None = None,
) -> SevaSlaSweepResult:
    """Enforce: (1) 30m check-in -> 10m auto-backup flip, (2) 20m safety timer, (3) 90m NABL SLA."""
    current = now or datetime.now(tz=UTC)
    flipped: list[UUID] = []
    safety_alerts: list[UUID] = []
    nabl_breaches: list[UUID] = []

    for v in visit_service.list_visits(tenant_id):
        # 1. 30-min pre-slot check-in -> 10-min auto-flip to backup (+₹50 bonus)
        flip_deadline = v.slot_start - timedelta(
            minutes=PRE_SLOT_CHECKIN_LEAD_MIN - AUTO_FLIP_GRACE_MIN
        )
        if (
            v.status == CareVisitStatus.SCHEDULED
            and v.backup_practitioner_id is not None
            and current >= flip_deadline
        ):
            visit_service.flip_to_backup(visit_id=v.id, now=current)
            flipped.append(v.id)

        # 2. 20-min nurse arrival safety check-in escalation
        if (
            v.status == CareVisitStatus.ARRIVED
            and v.safety_checkin_started_at is not None
            and v.safety_cleared_at is None
            and current
            >= v.safety_checkin_started_at + timedelta(minutes=SAFETY_CHECKIN_TIMEOUT_MINUTES)
        ):
            safety_alerts.append(v.id)

    # 3. 90-min NABL cold-chain lab drop SLA
    for sample in visit_service.list_lab_samples(tenant_id):
        deadline = sample.collected_at + timedelta(minutes=NABL_COLD_CHAIN_SLA_MINUTES)
        if sample.lab_dropped_at is None and current >= deadline:
            nabl_breaches.append(sample.id)

    return SevaSlaSweepResult(
        flipped_to_backup_ids=tuple(flipped),
        safety_escalation_visit_ids=tuple(safety_alerts),
        nabl_sla_breach_sample_ids=tuple(nabl_breaches),
    )
