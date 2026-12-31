"""Public DTOs and contracts for the core tenancy module (ADR-001, ADR-006, SCHEMA.md §1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID


class TenantKind(StrEnum):
    INSTITUTION = "institution"
    SOLO_OPERATOR = "solo_operator"
    PLATFORM = "platform"


class TenantStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    GRACE = "grace"
    OVERDUE = "overdue"
    SUSPENDED_BILLING = "suspended_billing"
    OFFBOARDING = "offboarding"
    OFFBOARDED = "offboarded"


class ApplicantKind(StrEnum):
    INSTITUTION = "institution"
    SOLO_OPERATOR = "solo_operator"
    PROMOTION = "promotion"


class ApplicationStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    CLARIFICATION_REQUESTED = "clarification_requested"
    APPROVED = "approved"
    REJECTED = "rejected"


class AuditSink(Protocol):
    """Downward-safe audit callback protocol so core/identity/fleet never import audit."""

    def record_audit(
        self,
        *,
        tenant_id: UUID | None,
        actor_user_id: UUID,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: UUID | None = None,
        acting_on_tenant: UUID | None = None,
        metadata: dict[str, str | int | bool | None] | None = None,
    ) -> object: ...


@dataclass(frozen=True, slots=True)
class CoreModuleStatus:
    module: str = "core"
    implemented: bool = True


@dataclass(frozen=True, slots=True)
class TenantDTO:
    id: UUID
    kind: TenantKind
    name: str
    status: TenantStatus
    region_code: str
    active_vehicle_count: int = 0
    cash_fee_pending_paise: int = 0
    trial_days_override: int | None = None


@dataclass(frozen=True, slots=True)
class VerticalEntitlementDTO:
    tenant_id: UUID
    vertical_code: str
    is_enabled: bool
    updated_by: UUID
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class OnboardingApplicationDTO:
    id: UUID
    applicant_kind: ApplicantKind
    tenant_id: UUID | None
    declared_fleet_size: int
    status: ApplicationStatus
    clarification_note: str | None = None
    decided_at: datetime | None = None
