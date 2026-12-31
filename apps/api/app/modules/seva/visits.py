"""Clinical visit lifecycle, BMW Rules 2016 bio-waste payout gate & NABL cold-chain SLA."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.modules.billing.schemas import format_inr
from app.modules.seva.catalog import (
    SIX_PILLAR_CATALOG,
    assert_not_excluded_hrt,
    resolve_bookable_pillar,
)
from app.modules.seva.events import VisitBackupFlippedEvent, VisitRedFlagDetectedEvent
from app.modules.seva.onboarding import PractitionerOnboardingService
from app.modules.seva.schemas import (
    SKILL_RANK,
    CareHouseholdDTO,
    CareLabSampleDTO,
    CareServiceItemDTO,
    CareVisitDTO,
    CareVisitStatus,
    SevaAuditSink,
)
from app.ports.whatsapp import WhatsAppMessage, WhatsAppProviderPort

BACKUP_FLIP_BONUS_PAISE = 5_000  # ₹50
POST_INJECTION_WAIT_MINUTES = 15
NABL_COLD_CHAIN_SLA_MINUTES = 90
SAFETY_CHECKIN_TIMEOUT_MINUTES = 20
MAX_OTP_ATTEMPTS = 5
_STARTABLE_STATUSES = frozenset(
    {
        CareVisitStatus.SCHEDULED,
        CareVisitStatus.PRIMARY_CONFIRMED,
        CareVisitStatus.FLIPPED_TO_BACKUP,
        CareVisitStatus.EN_ROUTE,
        CareVisitStatus.ARRIVED,
    }
)


class ClinicalSafetyError(ValueError):
    """Raised when a clinical, consent, bio-waste, or safety guardrail is violated."""


def _build_default_catalog() -> dict[str, CareServiceItemDTO]:
    """Build visit service catalog strictly from the 6-Pillar Clinical Catalog (ADR-009)."""
    out: dict[str, CareServiceItemDTO] = {}
    for p in SIX_PILLAR_CATALOG:
        out[p.code] = CareServiceItemDTO(
            code=p.code,
            name_en=p.name,
            name_hi=p.name,
            min_skill_level=p.min_skill_level,
            single_price_paise=p.base_price_paise,
            single_price_display=format_inr(p.base_price_paise),
            couple_price_paise=None,
            couple_price_display=None,
            kit_cost_paise=2500 if p.generates_biowaste else 0,
            practitioner_payout_paise=(p.base_price_paise * 6000) // 10_000,
            couple_bonus_paise=0,
            requires_rx=p.requires_rx,
            requires_otp_consent=True,
            sterile_kit_sku=f"KIT-{p.code}",
            generates_biowaste=p.generates_biowaste,
            first_dose_iv_blocked=True,
            duration_minutes=45,
        )
    return out


def detect_vital_red_flag(vitals: dict[str, str | int | float | bool | None]) -> str | None:
    """Return red-flag reason string if any vital reading requires immediate MBBS review."""
    sys_bp = vitals.get("systolic_bp")
    if isinstance(sys_bp, int | float) and (sys_bp >= 170 or sys_bp <= 85):
        return f"Abnormal systolic BP: {sys_bp}"
    spo2 = vitals.get("spo2")
    if isinstance(spo2, int | float) and spo2 < 92:
        return f"Low SpO2: {spo2}%"
    sugar = vitals.get("blood_sugar_mg_dl")
    if isinstance(sugar, int | float) and (sugar >= 300 or sugar <= 65):
        return f"Abnormal blood sugar: {sugar} mg/dL"
    if vitals.get("ecg_abnormal") is True:
        return "Abnormal 12-lead ECG"
    return None


class CareVisitService:
    """Enforces all clinical, OTP consent, bio-waste payout, and SLA invariants."""

    def __init__(
        self,
        *,
        onboarding: PractitionerOnboardingService,
        whatsapp_port: WhatsAppProviderPort | None = None,
        audit_sink: SevaAuditSink | None = None,
        otp_secret: str | None = None,
        cert_expiry_checker: Callable[[UUID, UUID], bool] | None = None,
        tier_multiplier_provider: Callable[[UUID, UUID], int] | None = None,
        on_visit_completed: Callable[[CareVisitDTO], None] | None = None,
    ) -> None:
        self._onboarding = onboarding
        self._whatsapp = whatsapp_port
        self._audit = audit_sink
        self._cert_expiry_checker = cert_expiry_checker
        self._tier_multiplier_provider = tier_multiplier_provider
        self._on_visit_completed = on_visit_completed
        secret_val = otp_secret or secrets.token_hex(32)
        self._otp_secret = secret_val.encode("utf-8")
        self._catalog: dict[str, CareServiceItemDTO] = _build_default_catalog()
        self._visits: dict[UUID, CareVisitDTO] = {}
        self._otp_hashes: dict[UUID, str] = {}
        self._otp_failed_attempts: dict[UUID, int] = {}
        self._completed_at: dict[UUID, datetime] = {}
        self._lab_samples: dict[UUID, CareLabSampleDTO] = {}
        self._backup_events: list[VisitBackupFlippedEvent] = []
        self._red_flag_events: list[VisitRedFlagDetectedEvent] = []

    def _hash_otp(self, visit_id: UUID, otp: str) -> str:
        return hmac.new(
            self._otp_secret, f"{visit_id}:{otp.strip()}".encode(), hashlib.sha256
        ).hexdigest()

    def list_catalog(self) -> tuple[CareServiceItemDTO, ...]:
        return tuple(self._catalog.values())

    def get_catalog_item(self, code: str) -> CareServiceItemDTO:
        assert_not_excluded_hrt(code)
        pillar = resolve_bookable_pillar(code)
        return self._catalog[pillar.code]

    def schedule_visit(
        self,
        *,
        tenant_id: UUID,
        household: CareHouseholdDTO,
        patient_id: UUID,
        service_code: str,
        slot_start: datetime,
        slot_end: datetime,
        is_couple: bool = False,
        subscription_id: UUID | None = None,
        rx_doc_key: str | None = None,
        is_first_dose_iv_antibiotic: bool = False,
        is_blood_transfusion: bool = False,
        assigned_practitioner_id: UUID | None = None,
        backup_practitioner_id: UUID | None = None,
        visit_id: UUID | None = None,
    ) -> tuple[CareVisitDTO, str]:
        if is_first_dose_iv_antibiotic:
            raise ClinicalSafetyError(
                "First-dose IV antibiotics are strictly prohibited for home visits (ADR-008)."
            )
        if is_blood_transfusion:
            raise ClinicalSafetyError(
                "Blood transfusions are strictly prohibited for home visits (ADR-008)."
            )
        if slot_end <= slot_start:
            raise ValueError("slot_end must be after slot_start")

        svc = self.get_catalog_item(service_code)
        if svc.requires_rx and not (rx_doc_key and rx_doc_key.strip()):
            raise ClinicalSafetyError(
                f"Service {svc.code} requires an uploaded doctor prescription (rx_doc_key)."
            )

        primary_id = assigned_practitioner_id or household.primary_practitioner_id
        backup_id = backup_practitioner_id or household.backup_practitioner_id
        if primary_id is not None:
            prac = self._onboarding.get_practitioner(primary_id)
            if not prac.active:
                raise ClinicalSafetyError("Assigned practitioner is not active.")
            if self._cert_expiry_checker is not None and self._cert_expiry_checker(
                tenant_id, primary_id
            ):
                raise ClinicalSafetyError(
                    "Practitioner dispatch is paused due to expired certification."
                )
            if SKILL_RANK[prac.skill_level] < SKILL_RANK[svc.min_skill_level]:
                raise ClinicalSafetyError(
                    f"Service {svc.code} requires skill level >= {svc.min_skill_level.value}."
                )
            self._onboarding.check_slot_safety(
                practitioner=prac, slot_start=slot_start, slot_end=slot_end
            )

        price_p = (
            svc.couple_price_paise
            if (is_couple and svc.couple_price_paise is not None)
            else svc.single_price_paise
        )
        payout_p = svc.practitioner_payout_paise + (svc.couple_bonus_paise if is_couple else 0)

        vid = visit_id or uuid4()
        plain_otp = f"{secrets.randbelow(10_000):04d}"
        self._otp_hashes[vid] = self._hash_otp(vid, plain_otp)

        dto = CareVisitDTO(
            id=vid,
            tenant_id=tenant_id,
            household_id=household.id,
            patient_id=patient_id,
            subscription_id=subscription_id,
            service_code=svc.code,
            assigned_practitioner_id=primary_id,
            backup_practitioner_id=backup_id,
            flipped_to_backup=False,
            backup_bonus_paise=0,
            slot_start=slot_start,
            slot_end=slot_end,
            status=CareVisitStatus.SCHEDULED,
            rx_doc_key=rx_doc_key.strip() if rx_doc_key else None,
            patient_otp_verified_at=None,
            sterile_kit_id=None,
            safety_checkin_started_at=None,
            safety_cleared_at=None,
            silent_sos_triggered_at=None,
            post_injection_wait_until=None,
            vitals_json=None,
            red_flag_detected=False,
            mbbs_review_called_at=None,
            escalated_trip_id=None,
            generates_biowaste=svc.generates_biowaste,
            biowaste_photo_key=None,
            price_paise=price_p,
            price_display=format_inr(price_p),
            payout_paise=payout_p,
            payout_display=format_inr(payout_p),
            payout_eligible=False,
        )
        self._visits[vid] = dto
        return dto, plain_otp

    def confirm_primary(self, *, visit_id: UUID, practitioner_id: UUID) -> CareVisitDTO:
        v = self.get_visit(visit_id)
        if v.assigned_practitioner_id != practitioner_id:
            raise PermissionError("Only the assigned primary practitioner can confirm this visit.")
        if v.status != CareVisitStatus.SCHEDULED:
            raise ClinicalSafetyError(f"Cannot confirm visit in status {v.status.value}")
        updated = replace(v, status=CareVisitStatus.PRIMARY_CONFIRMED)
        self._visits[visit_id] = updated
        return updated

    def flip_to_backup(
        self,
        *,
        visit_id: UUID,
        now: datetime | None = None,
    ) -> tuple[CareVisitDTO, VisitBackupFlippedEvent]:
        """Auto-flip unconfirmed visit to Fixed Backup Nurse with ₹50 (5000 paise) bonus."""
        v = self.get_visit(visit_id)
        if v.status != CareVisitStatus.SCHEDULED:
            raise ClinicalSafetyError("Only unconfirmed scheduled visits can flip to backup.")
        if v.backup_practitioner_id is None:
            raise ClinicalSafetyError("No backup practitioner assigned to household/visit.")
        svc = self.get_catalog_item(v.service_code)
        backup = self._onboarding.get_practitioner(v.backup_practitioner_id)
        if not backup.active:
            raise ClinicalSafetyError("Backup practitioner is not active.")
        if self._cert_expiry_checker is not None and self._cert_expiry_checker(
            v.tenant_id, v.backup_practitioner_id
        ):
            raise ClinicalSafetyError(
                "Backup practitioner dispatch is paused due to expired certification."
            )
        if SKILL_RANK[backup.skill_level] < SKILL_RANK[svc.min_skill_level]:
            raise ClinicalSafetyError(
                f"Backup practitioner does not meet {svc.min_skill_level.value} requirement."
            )
        self._onboarding.check_slot_safety(
            practitioner=backup, slot_start=v.slot_start, slot_end=v.slot_end
        )
        current = now or datetime.now(tz=UTC)
        new_payout = v.payout_paise + BACKUP_FLIP_BONUS_PAISE
        updated = replace(
            v,
            assigned_practitioner_id=v.backup_practitioner_id,
            flipped_to_backup=True,
            backup_bonus_paise=BACKUP_FLIP_BONUS_PAISE,
            payout_paise=new_payout,
            payout_display=format_inr(new_payout),
            status=CareVisitStatus.FLIPPED_TO_BACKUP,
        )
        self._visits[visit_id] = updated
        ev = VisitBackupFlippedEvent(
            event_type="seva.visit_flipped_to_backup",
            tenant_id=v.tenant_id,
            visit_id=visit_id,
            from_practitioner_id=v.assigned_practitioner_id,
            to_backup_practitioner_id=v.backup_practitioner_id,
            backup_bonus_paise=BACKUP_FLIP_BONUS_PAISE,
            occurred_at=current,
        )
        self._backup_events.append(ev)
        return updated, ev

    def mark_arrived(self, *, visit_id: UUID, now: datetime | None = None) -> CareVisitDTO:
        v = self.get_visit(visit_id)
        current = now or datetime.now(tz=UTC)
        updated = replace(
            v,
            status=CareVisitStatus.ARRIVED,
            safety_checkin_started_at=current,
        )
        self._visits[visit_id] = updated
        return updated

    def trigger_silent_sos(
        self, *, visit_id: UUID, actor_user_id: UUID, now: datetime | None = None
    ) -> CareVisitDTO:
        v = self.get_visit(visit_id)
        current = now or datetime.now(tz=UTC)
        updated = replace(v, silent_sos_triggered_at=current)
        self._visits[visit_id] = updated
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=v.tenant_id,
                actor_user_id=actor_user_id,
                actor_role="practitioner",
                action="seva.nurse_silent_sos_triggered",
                resource_type="care_visit",
                resource_id=visit_id,
                metadata={"triggered_at": current.isoformat()},
            )
        return updated

    def start_visit_with_otp(
        self,
        *,
        visit_id: UUID,
        patient_otp: str,
        sterile_kit_id: UUID | None = None,
        now: datetime | None = None,
    ) -> CareVisitDTO:
        """Verify 4-digit patient OTP consent before starting clinical procedures."""
        v = self.get_visit(visit_id)
        if v.status not in _STARTABLE_STATUSES:
            raise ClinicalSafetyError(f"Cannot start visit from status {v.status.value}.")
        if self._otp_failed_attempts.get(visit_id, 0) >= MAX_OTP_ATTEMPTS:
            raise ClinicalSafetyError("Patient OTP verification locked after max failed attempts.")
        svc = self.get_catalog_item(v.service_code)
        expected_hash = self._otp_hashes.get(visit_id, "")
        candidate_hash = self._hash_otp(visit_id, patient_otp)
        if not expected_hash or not hmac.compare_digest(candidate_hash, expected_hash):
            self._otp_failed_attempts[visit_id] = self._otp_failed_attempts.get(visit_id, 0) + 1
            raise ClinicalSafetyError("Invalid 4-digit patient OTP consent code.")

        current = now or datetime.now(tz=UTC)
        post_inj_until = (
            current + timedelta(minutes=POST_INJECTION_WAIT_MINUTES)
            if svc.code == "P1_SKILLED_NURSING"
            else None
        )
        updated = replace(
            v,
            status=CareVisitStatus.IN_PROGRESS,
            patient_otp_verified_at=current,
            sterile_kit_id=sterile_kit_id,
            post_injection_wait_until=post_inj_until,
            safety_cleared_at=current,
        )
        self._visits[visit_id] = updated
        return updated

    async def record_vitals_and_notify(
        self,
        *,
        visit_id: UUID,
        household: CareHouseholdDTO,
        vitals: dict[str, str | int | float | bool | None],
        now: datetime | None = None,
    ) -> tuple[CareVisitDTO, VisitRedFlagDetectedEvent | None]:
        v = self.get_visit(visit_id)
        current = now or datetime.now(tz=UTC)
        red_flag_reason = detect_vital_red_flag(vitals)
        updated = replace(
            v,
            vitals_json=dict(vitals),
            red_flag_detected=red_flag_reason is not None,
        )
        self._visits[visit_id] = updated

        rf_event: VisitRedFlagDetectedEvent | None = None
        if red_flag_reason is not None:
            rf_event = VisitRedFlagDetectedEvent(
                event_type="seva.visit_red_flag_mbbs_review_required",
                tenant_id=v.tenant_id,
                visit_id=visit_id,
                patient_id=v.patient_id,
                reason=red_flag_reason,
                occurred_at=current,
            )
            self._red_flag_events.append(rf_event)

        if self._whatsapp is not None and household.whatsapp_report_opt_in:
            await self._whatsapp.send_template(
                WhatsAppMessage(
                    phone_e164=household.payer_whatsapp_e164,
                    template_name="shravan_visit_vitals_report",
                    locale="en",
                    parameters={
                        "visit_id": str(visit_id),
                        "service_code": v.service_code,
                        "red_flag": "YES" if red_flag_reason else "NO",
                    },
                )
            )
        return updated, rf_event

    def upload_biowaste_photo(self, *, visit_id: UUID, biowaste_photo_key: str) -> CareVisitDTO:
        if not biowaste_photo_key.strip():
            raise ValueError("biowaste_photo_key must be non-empty")
        v = self.get_visit(visit_id)
        updated = replace(v, biowaste_photo_key=biowaste_photo_key.strip())
        self._visits[visit_id] = updated
        return updated

    def complete_visit(
        self,
        *,
        visit_id: UUID,
        actor_user_id: UUID,
        now: datetime | None = None,
    ) -> CareVisitDTO:
        """Complete visit & unlock practitioner payout ONLY if BMW Rules 2016 photo gate passes."""
        v = self.get_visit(visit_id)
        if v.status != CareVisitStatus.IN_PROGRESS:
            raise ClinicalSafetyError(
                f"Visit must be in_progress (OTP-verified) before completion; got {v.status.value}"
            )
        current = now or datetime.now(tz=UTC)
        if v.generates_biowaste and not v.biowaste_photo_key:
            raise ClinicalSafetyError(
                "BMW Rules 2016 gate: sealed bio-waste photo is mandatory before payout."
            )
        if v.post_injection_wait_until is not None and current < v.post_injection_wait_until:
            raise ClinicalSafetyError(
                "15-minute post-injection observation timer has not elapsed yet."
            )

        final_payout = v.payout_paise
        if v.assigned_practitioner_id is not None and self._tier_multiplier_provider is not None:
            bp = self._tier_multiplier_provider(v.tenant_id, v.assigned_practitioner_id)
            final_payout = (v.payout_paise * bp) // 10000

        updated = replace(
            v,
            status=CareVisitStatus.COMPLETED,
            payout_eligible=True,
            payout_paise=final_payout,
            payout_display=format_inr(final_payout),
        )
        self._visits[visit_id] = updated
        self._completed_at[visit_id] = current
        if v.assigned_practitioner_id is not None:
            self._onboarding.record_completed_visit(
                practitioner_id=v.assigned_practitioner_id,
                actor_user_id=actor_user_id,
                now=current,
            )
        if self._on_visit_completed is not None:
            self._on_visit_completed(updated)
        return updated

    def find_eligible_visit1_for_credit(
        self, *, tenant_id: UUID, household_id: UUID
    ) -> tuple[int, datetime | None]:
        """Return (price_paise, completed_at) for the household's latest completed single visit."""
        candidates = [
            (self._completed_at[v.id], v.price_paise)
            for v in self._visits.values()
            if v.tenant_id == tenant_id
            and v.household_id == household_id
            and v.status == CareVisitStatus.COMPLETED
            and v.subscription_id is None
            and v.id in self._completed_at
        ]
        if not candidates:
            return 0, None
        candidates.sort(key=lambda item: item[0], reverse=True)
        comp_at, price_p = candidates[0]
        return price_p, comp_at

    def attach_escalated_trip(self, *, visit_id: UUID, trip_id: UUID) -> CareVisitDTO:
        v = self.get_visit(visit_id)
        updated = replace(
            v,
            escalated_trip_id=trip_id,
            status=CareVisitStatus.ESCALATED_TO_VAHAN,
        )
        self._visits[visit_id] = updated
        return updated

    def collect_lab_sample(
        self,
        *,
        visit_id: UUID,
        tube_barcode: str,
        nabl_lab_partner: str,
        panel_code: str,
        b2b_lab_cost_paise: int,
        now: datetime | None = None,
    ) -> CareLabSampleDTO:
        v = self.get_visit(visit_id)
        current = now or datetime.now(tz=UTC)
        sample = CareLabSampleDTO(
            id=uuid4(),
            tenant_id=v.tenant_id,
            visit_id=visit_id,
            patient_id=v.patient_id,
            tube_barcode=tube_barcode.strip(),
            nabl_lab_partner=nabl_lab_partner.strip(),
            panel_code=panel_code.strip(),
            collected_at=current,
            sla_deadline_at=current + timedelta(minutes=NABL_COLD_CHAIN_SLA_MINUTES),
            lab_dropped_at=None,
            cold_box_verified=True,
            b2b_lab_cost_paise=b2b_lab_cost_paise,
            report_pdf_key=None,
        )
        self._lab_samples[sample.id] = sample
        return sample

    def get_visit(self, visit_id: UUID) -> CareVisitDTO:
        v = self._visits.get(visit_id)
        if v is None:
            raise KeyError(f"Care visit not found: {visit_id}")
        return v

    def get_otp_hash(self, visit_id: UUID) -> str | None:
        return self._otp_hashes.get(visit_id)

    def cache_visit(self, visit: CareVisitDTO, *, otp_hash: str | None = None) -> None:
        self._visits[visit.id] = visit
        if otp_hash:
            self._otp_hashes[visit.id] = otp_hash

    def list_visits(self, tenant_id: UUID) -> tuple[CareVisitDTO, ...]:
        return tuple(v for v in self._visits.values() if v.tenant_id == tenant_id)

    def list_lab_samples(self, tenant_id: UUID) -> tuple[CareLabSampleDTO, ...]:
        return tuple(s for s in self._lab_samples.values() if s.tenant_id == tenant_id)
