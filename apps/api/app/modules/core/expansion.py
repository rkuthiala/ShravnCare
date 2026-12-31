"""Unserviced-area demand tracker & anti-spam partner referral engine for ShravnCare (ADR-009)."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

from app.modules.core.schemas import AuditSink

_VALID_VERTICAL_CODES = frozenset({"seva", "homecare"})
_VALID_SERVICE_PILLARS = frozenset(
    {
        "skilled_nursing",
        "elder_neuro_geriatric",
        "post_surgical_physio",
        "home_diagnostics",
        "step_down_icu",
        "oncology_palliative",
    }
)
_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")
_INDIAN_10_DIGIT_RE = re.compile(r"^[6-9]\d{9}$")
_INVITE_COOLDOWN_DAYS = 30
_EMERGENCY_HELPLINES: tuple[str, ...] = ("108", "112")


class OperatorReferralStatus(StrEnum):
    NEW = "NEW"
    INVITED = "INVITED"
    CONTACTED = "CONTACTED"
    ONBOARDED = "ONBOARDED"
    OPTED_OUT = "OPTED_OUT"


@dataclass(frozen=True, slots=True)
class UnservicedDemandEventDTO:
    id: UUID
    vertical_code: str
    service_pillar: str | None
    lat: float
    lng: float
    city: str
    pincode: str
    user_id: UUID | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class UnservicedDemandResultDTO:
    event: UnservicedDemandEventDTO
    message_en: str
    message_hi: str
    emergency_helplines: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class OperatorReferralDTO:
    id: UUID
    vertical_code: str
    operator_name: str
    operator_phone: str
    city: str
    pincode: str
    notes: str | None
    referral_count: int
    recommended_by_user_id: UUID | None
    status: OperatorReferralStatus
    last_invited_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class OutreachOptOutDTO:
    id: UUID
    phone: str
    reason: str | None
    opted_out_at: datetime


@dataclass(frozen=True, slots=True)
class GrowthOutboxEventDTO:
    id: UUID
    event_type: str
    entity_type: str
    entity_id: UUID
    entity_version: int
    tenant_id: UUID | None
    payload: dict[str, str | int | None]
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class ReferralSubmissionResultDTO:
    referral: OperatorReferralDTO
    outreach_queued: bool
    suppression_reason: str | None
    outbox_event: GrowthOutboxEventDTO | None


def normalize_e164(phone: str) -> str:
    """Normalize an Indian or international phone string to strict E.164."""
    cleaned = re.sub(r"[\s\-()]+", "", phone.strip())
    if _INDIAN_10_DIGIT_RE.match(cleaned):
        cleaned = f"+91{cleaned}"
    elif cleaned.startswith("0") and len(cleaned) == 11 and _INDIAN_10_DIGIT_RE.match(cleaned[1:]):
        cleaned = f"+91{cleaned[1:]}"
    elif cleaned.startswith("91") and len(cleaned) == 12 and _INDIAN_10_DIGIT_RE.match(cleaned[2:]):
        cleaned = f"+{cleaned}"
    if not _E164_RE.match(cleaned):
        raise ValueError("Phone number must be valid E.164 or 10-digit Indian mobile number")
    return cleaned


class ExpansionService:
    """Manages unserviced-area demand capture, partner referrals, and anti-spam outreach."""

    def __init__(
        self,
        *,
        audit_sink: AuditSink | None = None,
        auto_outreach_enabled: bool = False,
    ) -> None:
        self._audit = audit_sink
        self._auto_outreach_enabled = auto_outreach_enabled
        self._demand_events: list[UnservicedDemandEventDTO] = []
        self._referrals_by_key: dict[tuple[str, str], OperatorReferralDTO] = {}
        self._referrals_by_id: dict[UUID, OperatorReferralDTO] = {}
        self._opt_outs: dict[str, OutreachOptOutDTO] = {}
        self._outbox: list[GrowthOutboxEventDTO] = []

    @property
    def auto_outreach_enabled(self) -> bool:
        return self._auto_outreach_enabled

    def set_auto_outreach_enabled(
        self,
        *,
        enabled: bool,
        actor_user_id: UUID,
        audit_note: str,
        tenant_id: UUID | None = None,
    ) -> bool:
        note = audit_note.strip()
        if len(note) < 5:
            raise ValueError("Audit note (min 5 chars) is required to toggle auto_outreach_enabled")
        previous = self._auto_outreach_enabled
        self._auto_outreach_enabled = enabled
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                actor_role="master_admin",
                action="platform_config.auto_outreach_toggled",
                resource_type="system_config",
                resource_id=UUID("00000000-0000-0000-0000-000000000002"),
                metadata={
                    "key": "auto_outreach_enabled",
                    "previous": previous,
                    "enabled": enabled,
                    "note": note,
                },
            )
        return self._auto_outreach_enabled

    def record_unserviced_demand(
        self,
        *,
        vertical_code: str = "seva",
        service_pillar: str | None = None,
        lat: float,
        lng: float,
        city: str,
        pincode: str,
        user_id: UUID | None = None,
        now: datetime | None = None,
    ) -> UnservicedDemandResultDTO:
        vcode = vertical_code.strip().lower()
        if vcode not in _VALID_VERTICAL_CODES:
            raise ValueError(f"Unsupported vertical_code: {vertical_code}")
        pillar_clean: str | None = None
        if service_pillar is not None:
            pillar_clean = service_pillar.strip().lower()
            if pillar_clean not in _VALID_SERVICE_PILLARS:
                raise ValueError(f"Invalid service_pillar: {service_pillar}")
        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
            raise ValueError("Invalid latitude/longitude coordinates")
        city_clean = city.strip()
        pin_clean = pincode.strip()
        if not city_clean or not pin_clean:
            raise ValueError("City and pincode are required")

        event = UnservicedDemandEventDTO(
            id=uuid4(),
            vertical_code=vcode,
            service_pillar=pillar_clean,
            lat=lat,
            lng=lng,
            city=city_clean,
            pincode=pin_clean,
            user_id=user_id,
            created_at=now or datetime.now(tz=UTC),
        )
        self._demand_events.append(event)
        return UnservicedDemandResultDTO(
            event=event,
            message_en=(
                f"ShravnCare is not yet live in {city_clean} ({pin_clean}). "
                "For medical emergencies, please call 108 or 112 immediately."
            ),
            message_hi=(
                f"श्रवण केयर अभी {city_clean} ({pin_clean}) में लाइव नहीं है। "
                "आपातकालीन स्थिति में कृपया तुरंत 108 या 112 पर कॉल करें।"
            ),
            emergency_helplines=_EMERGENCY_HELPLINES,
        )

    def _latest_invite_for_phone(self, phone_e164: str) -> datetime | None:
        latest: datetime | None = None
        for ref in self._referrals_by_key.values():
            if ref.operator_phone == phone_e164 and ref.last_invited_at is not None:
                if latest is None or ref.last_invited_at > latest:
                    latest = ref.last_invited_at
        return latest

    def _evaluate_outreach_eligibility(
        self,
        *,
        phone_e164: str,
        last_invited_at: datetime | None,
        current_status: OperatorReferralStatus,
        now: datetime,
    ) -> tuple[bool, str | None]:
        if phone_e164 in self._opt_outs or current_status == OperatorReferralStatus.OPTED_OUT:
            return False, "opted_out"
        if current_status == OperatorReferralStatus.ONBOARDED:
            return False, "already_onboarded"
        if current_status == OperatorReferralStatus.CONTACTED:
            return False, "already_engaged"
        if not self._auto_outreach_enabled:
            return False, "auto_outreach_disabled"
        effective_last = last_invited_at
        cross_vertical_last = self._latest_invite_for_phone(phone_e164)
        if cross_vertical_last is not None and (
            effective_last is None or cross_vertical_last > effective_last
        ):
            effective_last = cross_vertical_last
        if effective_last is not None and (now - effective_last) < timedelta(
            days=_INVITE_COOLDOWN_DAYS
        ):
            return False, "cooldown_30d_active"
        return True, None

    def submit_operator_referral(
        self,
        *,
        operator_name: str,
        operator_phone: str,
        city: str,
        pincode: str,
        vertical_code: str = "seva",
        notes: str | None = None,
        recommended_by_user_id: UUID | None = None,
        now: datetime | None = None,
    ) -> ReferralSubmissionResultDTO:
        vcode = vertical_code.strip().lower()
        if vcode not in _VALID_VERTICAL_CODES:
            raise ValueError(f"Unsupported vertical_code: {vertical_code}")
        name_clean = operator_name.strip()
        city_clean = city.strip()
        pin_clean = pincode.strip()
        if not name_clean or not city_clean or not pin_clean:
            raise ValueError("operator_name, city, and pincode are required")
        phone_e164 = normalize_e164(operator_phone)
        ts = now or datetime.now(tz=UTC)
        key = (phone_e164, vcode)

        existing = self._referrals_by_key.get(key)
        is_opted_out = phone_e164 in self._opt_outs

        if existing is not None:
            new_status = OperatorReferralStatus.OPTED_OUT if is_opted_out else existing.status
            incoming_note = notes.strip() if notes and notes.strip() else None
            if existing.notes and incoming_note and incoming_note not in existing.notes:
                merged_notes = f"{existing.notes} | {incoming_note}"[:500]
            else:
                merged_notes = existing.notes or incoming_note
            updated = replace(
                existing,
                referral_count=existing.referral_count + 1,
                notes=merged_notes,
                status=new_status,
                updated_at=ts,
            )
            eligible, reason = self._evaluate_outreach_eligibility(
                phone_e164=phone_e164,
                last_invited_at=updated.last_invited_at,
                current_status=updated.status,
                now=ts,
            )
            outbox_event: GrowthOutboxEventDTO | None = None
            if eligible:
                updated = replace(
                    updated,
                    status=OperatorReferralStatus.INVITED,
                    last_invited_at=ts,
                )
                outbox_event = self._emit_referral_outbox(updated, ts)
            self._referrals_by_key[key] = updated
            self._referrals_by_id[updated.id] = updated
            return ReferralSubmissionResultDTO(
                referral=updated,
                outreach_queued=eligible,
                suppression_reason=reason,
                outbox_event=outbox_event,
            )

        initial_status = (
            OperatorReferralStatus.OPTED_OUT if is_opted_out else OperatorReferralStatus.NEW
        )
        referral = OperatorReferralDTO(
            id=uuid4(),
            vertical_code=vcode,
            operator_name=name_clean,
            operator_phone=phone_e164,
            city=city_clean,
            pincode=pin_clean,
            notes=notes.strip() if notes and notes.strip() else None,
            referral_count=1,
            recommended_by_user_id=recommended_by_user_id,
            status=initial_status,
            last_invited_at=None,
            created_at=ts,
            updated_at=ts,
        )
        eligible, reason = self._evaluate_outreach_eligibility(
            phone_e164=phone_e164,
            last_invited_at=None,
            current_status=referral.status,
            now=ts,
        )
        outbox_event = None
        if eligible:
            referral = replace(
                referral,
                status=OperatorReferralStatus.INVITED,
                last_invited_at=ts,
            )
            outbox_event = self._emit_referral_outbox(referral, ts)

        self._referrals_by_key[key] = referral
        self._referrals_by_id[referral.id] = referral
        return ReferralSubmissionResultDTO(
            referral=referral,
            outreach_queued=eligible,
            suppression_reason=reason,
            outbox_event=outbox_event,
        )

    def _emit_referral_outbox(
        self, referral: OperatorReferralDTO, ts: datetime
    ) -> GrowthOutboxEventDTO:
        event = GrowthOutboxEventDTO(
            id=uuid4(),
            event_type="growth.operator_referral_created",
            entity_type="operator_referral",
            entity_id=referral.id,
            entity_version=referral.referral_count,
            tenant_id=None,
            payload={
                "referral_id": str(referral.id),
                "operator_name": referral.operator_name,
                "operator_phone": referral.operator_phone,
                "city": referral.city,
                "pincode": referral.pincode,
                "vertical_code": referral.vertical_code,
                "referral_count": referral.referral_count,
            },
            occurred_at=ts,
        )
        self._outbox.append(event)
        return event

    def record_outreach_opt_out(
        self,
        *,
        phone: str,
        reason: str | None = None,
        actor_user_id: UUID | None = None,
        actor_role: str = "system",
        now: datetime | None = None,
    ) -> OutreachOptOutDTO:
        phone_e164 = normalize_e164(phone)
        ts = now or datetime.now(tz=UTC)
        existing = self._opt_outs.get(phone_e164)
        if existing is None:
            record = OutreachOptOutDTO(
                id=uuid4(),
                phone=phone_e164,
                reason=reason.strip() if reason and reason.strip() else "STOP",
                opted_out_at=ts,
            )
            self._opt_outs[phone_e164] = record
        else:
            record = existing

        for key, ref in list(self._referrals_by_key.items()):
            if ref.operator_phone == phone_e164 and ref.status != OperatorReferralStatus.OPTED_OUT:
                updated = replace(ref, status=OperatorReferralStatus.OPTED_OUT, updated_at=ts)
                self._referrals_by_key[key] = updated
                self._referrals_by_id[updated.id] = updated

        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=None,
                actor_user_id=actor_user_id or UUID("00000000-0000-0000-0000-000000000001"),
                actor_role=actor_role,
                action="growth.outreach_opt_out",
                resource_type="outreach_opt_out",
                resource_id=record.id,
                metadata={"phone_last4": phone_e164[-4:], "reason": record.reason or "STOP"},
            )
        return record

    def update_referral_status(
        self,
        *,
        referral_id: UUID,
        new_status: OperatorReferralStatus,
        actor_user_id: UUID,
        actor_role: str,
        now: datetime | None = None,
    ) -> OperatorReferralDTO:
        if referral_id not in self._referrals_by_id:
            raise KeyError(f"Operator referral not found: {referral_id}")
        if new_status not in (
            OperatorReferralStatus.CONTACTED,
            OperatorReferralStatus.ONBOARDED,
            OperatorReferralStatus.OPTED_OUT,
        ):
            raise ValueError(f"Unsupported manual status transition: {new_status.value}")
        ts = now or datetime.now(tz=UTC)
        current = self._referrals_by_id[referral_id]
        if current.status == OperatorReferralStatus.OPTED_OUT:
            raise ValueError("Cannot transition out of permanent OPTED_OUT state")
        updated = replace(current, status=new_status, updated_at=ts)
        self._referrals_by_id[referral_id] = updated
        self._referrals_by_key[(updated.operator_phone, updated.vertical_code)] = updated

        if new_status == OperatorReferralStatus.OPTED_OUT:
            self.record_outreach_opt_out(
                phone=updated.operator_phone,
                reason="sales_manual_opt_out",
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                now=ts,
            )

        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=None,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="growth.operator_referral_status_updated",
                resource_type="operator_referral",
                resource_id=updated.id,
                metadata={
                    "previous_status": current.status.value,
                    "new_status": new_status.value,
                },
            )
        return updated

    def list_demand_events(self) -> tuple[UnservicedDemandEventDTO, ...]:
        return tuple(self._demand_events)

    def list_referrals(self) -> tuple[OperatorReferralDTO, ...]:
        return tuple(
            sorted(
                self._referrals_by_id.values(),
                key=lambda r: (-r.referral_count, -r.updated_at.timestamp()),
            )
        )

    def list_outbox_events(self) -> tuple[GrowthOutboxEventDTO, ...]:
        return tuple(self._outbox)

    def is_opted_out(self, phone: str) -> bool:
        return normalize_e164(phone) in self._opt_outs
