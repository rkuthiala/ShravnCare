"""Append-only Audit & DPDP consent service (ADR-001, SCHEMA.md §8)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.modules.audit.schemas import (
    AuditModuleStatus,
    AuditRecord,
    ConsentAction,
    ConsentRecord,
    DpdpPurpose,
)


class AuditService:
    """Append-only audit log writer and DPDP consent recorder.

    Never exposes update or delete methods — corrections are compensating rows.
    """

    def __init__(self) -> None:
        self._records: list[AuditRecord] = []
        self._consents: list[ConsentRecord] = []

    def get_status(self) -> AuditModuleStatus:
        return AuditModuleStatus(module="audit", implemented=True)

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
    ) -> AuditRecord:
        if not action.strip():
            raise ValueError("action must not be empty")
        if not resource_type.strip():
            raise ValueError("resource_type must not be empty")
        entry = AuditRecord(
            id=uuid4(),
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            acting_on_tenant=acting_on_tenant,
            action=action.strip(),
            resource_type=resource_type.strip(),
            resource_id=resource_id,
            metadata=dict(metadata or {}),
            occurred_at=datetime.now(tz=UTC),
        )
        self._records.append(entry)
        return entry

    def list_for_tenant(self, tenant_id: UUID) -> tuple[AuditRecord, ...]:
        return tuple(r for r in self._records if r.tenant_id == tenant_id)

    def all_records(self) -> tuple[AuditRecord, ...]:
        return tuple(self._records)

    def record_dpdp_consent(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID | None,
        consent_text_id: UUID,
        action: ConsentAction,
        purpose: DpdpPurpose,
    ) -> ConsentRecord:
        rec = ConsentRecord(
            id=uuid4(),
            user_id=user_id,
            tenant_id=tenant_id,
            consent_text_id=consent_text_id,
            action=action,
            purpose=purpose,
            recorded_at=datetime.now(tz=UTC),
        )
        self._consents.append(rec)
        return rec

    def has_active_consent(self, user_id: UUID, purpose: DpdpPurpose) -> bool:
        matching = [c for c in self._consents if c.user_id == user_id and c.purpose == purpose]
        if not matching:
            return False
        return matching[-1].action == ConsentAction.GRANTED
