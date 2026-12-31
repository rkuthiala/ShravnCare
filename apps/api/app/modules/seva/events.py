"""Domain events emitted by ShravnCare (ADR-008, ADR-009)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PractitionerStage2TriggeredEvent:
    event_type: str
    tenant_id: UUID
    practitioner_id: UUID
    completed_visits_count: int
    certificate_filing_type: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class VisitBackupFlippedEvent:
    event_type: str
    tenant_id: UUID
    visit_id: UUID
    from_practitioner_id: UUID | None
    to_backup_practitioner_id: UUID
    backup_bonus_paise: int
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class VisitRedFlagDetectedEvent:
    event_type: str
    tenant_id: UUID
    visit_id: UUID
    patient_id: UUID
    reason: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class EmergencyEscalationTriggeredEvent:
    event_type: str
    tenant_id: UUID
    escalation_id: UUID
    visit_id: UUID | None
    patient_id: UUID
    routing_mode: str
    vendor_code: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class PartnerFailoverExecutedEvent:
    event_type: str
    tenant_id: UUID
    escalation_id: UUID
    primary_vendor_code: str
    secondary_vendor_code: str
    breach_reason: str
    occurred_at: datetime
