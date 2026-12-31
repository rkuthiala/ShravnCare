"""3-mode institutional pricing policy & tenant-isolated sub-community beneficiary DB."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from app.modules.core.expansion import normalize_e164
from app.modules.core.schemas import AuditSink


class InstitutionPricingMode(StrEnum):
    GOVT_MANDATED_ALL = "govt_mandated_all"
    FREE_ALL = "free_all"
    SUBCOMMUNITY_FREE_PUBLIC_PAID = "subcommunity_free_public_paid"


@dataclass(frozen=True, slots=True)
class TenantBeneficiaryDTO:
    id: UUID
    tenant_id: UUID
    phone: str
    member_id: str | None
    label: str | None
    active: bool
    valid_until: datetime | None
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class BulkCsvImportResultDTO:
    imported_count: int
    skipped_count: int
    errors: tuple[str, ...]


class InstitutionalPricingService:
    """Manages 3-mode pricing policies and tenant-scoped free beneficiary lists."""

    def __init__(self, *, audit_sink: AuditSink | None = None) -> None:
        self._audit = audit_sink
        self._modes: dict[UUID, InstitutionPricingMode] = {}
        self._beneficiaries_by_key: dict[tuple[UUID, str], TenantBeneficiaryDTO] = {}
        self._beneficiaries_by_id: dict[UUID, TenantBeneficiaryDTO] = {}

    def get_pricing_mode(self, tenant_id: UUID) -> InstitutionPricingMode:
        return self._modes.get(tenant_id, InstitutionPricingMode.GOVT_MANDATED_ALL)

    def set_pricing_mode(
        self,
        *,
        tenant_id: UUID,
        mode: InstitutionPricingMode,
        actor_user_id: UUID,
        actor_role: str,
    ) -> InstitutionPricingMode:
        previous = self.get_pricing_mode(tenant_id)
        self._modes[tenant_id] = mode
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="tenant.pricing_mode_updated",
                resource_type="tenant",
                resource_id=tenant_id,
                metadata={"previous_mode": previous.value, "new_mode": mode.value},
            )
        return mode

    def add_beneficiary(
        self,
        *,
        tenant_id: UUID,
        phone: str,
        member_id: str | None = None,
        label: str | None = None,
        valid_until: datetime | None = None,
        actor_user_id: UUID | None = None,
        actor_role: str = "institution_admin",
        now: datetime | None = None,
    ) -> TenantBeneficiaryDTO:
        phone_e164 = normalize_e164(phone)
        ts = now or datetime.now(tz=UTC)
        norm_valid = (
            valid_until.replace(tzinfo=UTC)
            if valid_until is not None and valid_until.tzinfo is None
            else valid_until
        )
        key = (tenant_id, phone_e164)
        existing = self._beneficiaries_by_key.get(key)
        if existing is not None:
            clean_member = member_id.strip() if member_id and member_id.strip() else None
            updated = replace(
                existing,
                member_id=clean_member or existing.member_id,
                label=label.strip() if label and label.strip() else existing.label,
                active=True,
                valid_until=norm_valid,
                updated_at=ts,
            )
            self._beneficiaries_by_key[key] = updated
            self._beneficiaries_by_id[updated.id] = updated
            record = updated
        else:
            record = TenantBeneficiaryDTO(
                id=uuid4(),
                tenant_id=tenant_id,
                phone=phone_e164,
                member_id=member_id.strip() if member_id and member_id.strip() else None,
                label=label.strip() if label and label.strip() else None,
                active=True,
                valid_until=norm_valid,
                created_by=actor_user_id,
                created_at=ts,
                updated_at=ts,
            )
            self._beneficiaries_by_key[key] = record
            self._beneficiaries_by_id[record.id] = record

        if self._audit is not None and actor_user_id is not None:
            self._audit.record_audit(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="tenant.beneficiary_upserted",
                resource_type="tenant_free_beneficiary",
                resource_id=record.id,
                metadata={"phone_last4": phone_e164[-4:], "active": True},
            )
        return record

    def bulk_import_csv(
        self,
        *,
        tenant_id: UUID,
        csv_text: str,
        actor_user_id: UUID,
        actor_role: str = "institution_admin",
        now: datetime | None = None,
    ) -> BulkCsvImportResultDTO:
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        imported = 0
        skipped = 0
        errors: list[str] = []
        for idx, row in enumerate(reader, start=2):
            raw_phone = (row.get("phone") or "").strip()
            if not raw_phone:
                skipped += 1
                errors.append(f"Row {idx}: missing phone")
                continue
            raw_valid = (row.get("valid_until") or "").strip()
            valid_until: datetime | None = None
            if raw_valid:
                try:
                    parsed = datetime.fromisoformat(raw_valid.replace("Z", "+00:00"))
                    valid_until = parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
                except ValueError:
                    skipped += 1
                    errors.append(f"Row {idx}: invalid valid_until timestamp")
                    continue
            try:
                self.add_beneficiary(
                    tenant_id=tenant_id,
                    phone=raw_phone,
                    member_id=row.get("member_id"),
                    label=row.get("label"),
                    valid_until=valid_until,
                    actor_user_id=actor_user_id,
                    actor_role=actor_role,
                    now=now,
                )
                imported += 1
            except ValueError as exc:
                skipped += 1
                errors.append(f"Row {idx}: {exc}")
        return BulkCsvImportResultDTO(
            imported_count=imported,
            skipped_count=skipped,
            errors=tuple(errors[:25]),
        )

    def remove_beneficiary(
        self,
        *,
        tenant_id: UUID,
        beneficiary_id: UUID,
        actor_user_id: UUID,
        actor_role: str = "institution_admin",
        now: datetime | None = None,
    ) -> TenantBeneficiaryDTO:
        existing = self._beneficiaries_by_id.get(beneficiary_id)
        if existing is None or existing.tenant_id != tenant_id:
            raise KeyError(f"Beneficiary not found for tenant: {beneficiary_id}")
        updated = replace(existing, active=False, updated_at=now or datetime.now(tz=UTC))
        self._beneficiaries_by_id[beneficiary_id] = updated
        self._beneficiaries_by_key[(tenant_id, updated.phone)] = updated
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="tenant.beneficiary_deactivated",
                resource_type="tenant_free_beneficiary",
                resource_id=updated.id,
                metadata={"phone_last4": updated.phone[-4:]},
            )
        return updated

    def list_beneficiaries(self, tenant_id: UUID) -> tuple[TenantBeneficiaryDTO, ...]:
        return tuple(
            b for b in self._beneficiaries_by_id.values() if b.tenant_id == tenant_id and b.active
        )

    def is_active_beneficiary(
        self,
        *,
        tenant_id: UUID,
        phone: str | None,
        now: datetime | None = None,
    ) -> bool:
        """Strictly tenant-isolated active + non-expired beneficiary check."""
        if not phone:
            return False
        try:
            phone_e164 = normalize_e164(phone)
        except ValueError:
            return False
        rec = self._beneficiaries_by_key.get((tenant_id, phone_e164))
        if rec is None or rec.tenant_id != tenant_id or not rec.active:
            return False
        ts = now or datetime.now(tz=UTC)
        if rec.valid_until is not None:
            vu = rec.valid_until
            exp = vu.replace(tzinfo=UTC) if vu.tzinfo is None else vu
            if exp <= ts:
                return False
        return True
