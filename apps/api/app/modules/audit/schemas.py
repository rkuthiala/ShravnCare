"""Public DTOs for the audit module (ADR-001, SCHEMA.md §8)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class DpdpPurpose(StrEnum):
    EMERGENCY_DISPATCH = "emergency_dispatch"
    BILLING = "billing"
    ANALYTICS_AGGREGATE = "analytics_aggregate"
    ABDM_SHARING = "abdm_sharing"
    MARKETING = "marketing"


class ConsentAction(StrEnum):
    GRANTED = "granted"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True, slots=True)
class AuditModuleStatus:
    module: str = "audit"
    implemented: bool = True


@dataclass(frozen=True, slots=True)
class AuditRecord:
    id: UUID
    tenant_id: UUID | None
    actor_user_id: UUID
    actor_role: str
    acting_on_tenant: UUID | None
    action: str
    resource_type: str
    resource_id: UUID | None
    metadata: dict[str, str | int | bool | None]
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class ConsentRecord:
    id: UUID
    user_id: UUID
    tenant_id: UUID | None
    consent_text_id: UUID
    action: ConsentAction
    purpose: DpdpPurpose
    recorded_at: datetime
