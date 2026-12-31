"""Stateful orchestration for Phase 2: Home Safety Audit, Turnkey Retrofit & Career Ladder.

Delegates 100% of scoring, pricing, credit-dedup, magic-byte validation, HMAC signing,
retrofit clinical liability guards, and career progression to pure Hexagonal domain cores:
- app.modules.seva.home_audit
- app.modules.seva.retrofit
- app.modules.seva.career_ladder
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.modules.billing.schemas import format_inr
from app.modules.seva.career_ladder import (
    VISIT_UPSKILLING_CREDIT_PAISE,
    AccreditationBody,
    CareerEvaluation,
    CaregiverTier,
    CertificationSnapshot,
    CreditEntryKind,
    SopModuleCode,
    build_off_platform_forfeiture_entry,
    build_partner_redemption_entry,
    build_visit_accrual_entry,
    compute_tier_payout_paise,
    evaluate_career_progression,
)
from app.modules.seva.home_audit import (
    HOME_AUDIT_FEE_PAISE,
    HazardSeverity,
    HomeAuditHazardInput,
    HssatDomain,
    NriReportTokenClaims,
    SteadiRiskBand,
    apply_retainer_credit,
    issue_nri_report_token,
    score_hssat_and_safety,
    validate_and_key_private_photo,
    verify_nri_report_token,
)
from app.modules.seva.retrofit import (
    RetrofitLineItem,
    RetrofitPackCode,
    RetrofitProofKind,
    RetrofitStatus,
    assert_valid_retrofit_transition,
    build_retrofit_quote,
    validate_retrofit_completion,
)


@dataclass(frozen=True, slots=True)
class HomeAuditHazardDTO:
    id: UUID
    audit_id: UUID
    domain: HssatDomain
    room_label: str
    severity: HazardSeverity
    hazard_code: str
    summary: str
    recommended_fix: str
    estimated_cost_paise: int
    requires_wall_anchor: bool


@dataclass(frozen=True, slots=True)
class HomeAuditPhotoDTO:
    id: UUID
    audit_id: UUID
    hazard_id: UUID | None
    domain: str
    label: str
    storage_key: str
    content_type: str
    byte_size: int
    sha256_hex: str
    uploaded_by: UUID
    created_at: datetime


@dataclass(frozen=True, slots=True)
class HomeSafetyAuditDTO:
    id: UUID
    tenant_id: UUID
    household_id: UUID
    patient_id: UUID | None
    auditor_user_id: UUID
    audit_fee_paise: int
    audit_fee_inr: str
    steadi_answers: dict[str, bool]
    steadi_score: int
    steadi_risk_band: SteadiRiskBand
    hssat_domain_scores: dict[str, int]
    safety_score: int
    red_hazard_count: int
    amber_hazard_count: int
    green_domain_count: int
    hazards: tuple[HomeAuditHazardDTO, ...]
    photos: tuple[HomeAuditPhotoDTO, ...]
    retainer_credit_applied: bool
    retainer_credit_subscription_id: UUID | None
    completed_at: datetime


@dataclass(frozen=True, slots=True)
class RetrofitProofPhotoDTO:
    id: UUID
    retrofit_order_id: UUID
    proof_kind: RetrofitProofKind
    storage_key: str
    content_type: str
    byte_size: int
    sha256_hex: str
    caption: str
    uploaded_by: UUID
    created_at: datetime


@dataclass(frozen=True, slots=True)
class RetrofitOrderDTO:
    id: UUID
    tenant_id: UUID
    audit_id: UUID
    household_id: UUID
    pack_code: RetrofitPackCode
    status: RetrofitStatus
    contains_wall_mounted_rails: bool
    line_items: tuple[RetrofitLineItem, ...]
    subtotal_paise: int
    gst_paise: int
    total_paise: int
    total_inr: str
    partner_vendor_name: str | None
    payment_ref: str | None
    proof_photos: tuple[RetrofitProofPhotoDTO, ...]
    approved_at: datetime | None
    dispatched_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class TrainingPartnerDTO:
    id: UUID
    tenant_id: UUID
    partner_name: str
    accreditation_body: AccreditationBody
    accreditation_code: str
    city: str
    active: bool


@dataclass(frozen=True, slots=True)
class CaregiverCertDTO:
    id: UUID
    tenant_id: UUID
    practitioner_id: UUID
    training_partner_id: UUID
    module_code: SopModuleCode
    certificate_number: str
    issued_at: datetime
    expires_at: datetime
    verified: bool


@dataclass(frozen=True, slots=True)
class UpskillingLedgerEntryDTO:
    id: UUID
    tenant_id: UUID
    practitioner_id: UUID
    entry_kind: CreditEntryKind
    amount_paise: int
    training_partner_id: UUID | None
    reference_id: str
    note: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class CaregiverCareerSummaryDTO:
    practitioner_id: UUID
    tenant_id: UUID
    current_tier: CaregiverTier
    pay_multiplier_bp: int
    verified_visits_count: int
    dispatch_paused_cert_expiry: bool
    off_platform_forfeited: bool
    active_modules: tuple[SopModuleCode, ...]
    expired_modules: tuple[SopModuleCode, ...]
    next_tier: CaregiverTier | None
    visits_needed_for_next_tier: int
    missing_modules_for_next_tier: tuple[SopModuleCode, ...]
    upskilling_credit_balance_paise: int
    upskilling_credit_balance_inr: str
    certifications: tuple[CaregiverCertDTO, ...]
    ledger: tuple[UpskillingLedgerEntryDTO, ...]


class SevaPhase2Service:
    """In-memory state cache + deterministic orchestrator for Phase 2 workflows."""

    def __init__(self, *, signing_secret: str) -> None:
        self._signing_secret = signing_secret
        self._audits: dict[UUID, HomeSafetyAuditDTO] = {}
        self._retrofits: dict[UUID, RetrofitOrderDTO] = {}
        self._partners: dict[UUID, TrainingPartnerDTO] = {}
        self._certs: dict[UUID, list[CaregiverCertDTO]] = {}
        self._ledger: dict[UUID, list[UpskillingLedgerEntryDTO]] = {}
        self._visits_count: dict[UUID, int] = {}
        self._forfeited: dict[UUID, bool] = {}

    # ── 1. Home Safety & Fall-Risk Audit ─────────────────────────────────────

    def create_home_audit(
        self,
        *,
        tenant_id: UUID,
        household_id: UUID,
        patient_id: UUID | None,
        auditor_user_id: UUID,
        steadi_answers: dict[str, bool],
        hazards: tuple[HomeAuditHazardInput, ...],
        completed_at: datetime | None = None,
    ) -> HomeSafetyAuditDTO:
        scored = score_hssat_and_safety(steadi_answers, hazards)
        audit_id = uuid4()
        ts = completed_at or datetime.now(UTC)
        hazard_dtos = tuple(
            HomeAuditHazardDTO(
                id=uuid4(),
                audit_id=audit_id,
                domain=h.domain,
                room_label=h.room_label.strip(),
                severity=h.severity,
                hazard_code=h.hazard_code.strip().upper(),
                summary=h.summary.strip(),
                recommended_fix=h.recommended_fix.strip(),
                estimated_cost_paise=h.estimated_cost_paise,
                requires_wall_anchor=h.requires_wall_anchor,
            )
            for h in hazards
        )
        dto = HomeSafetyAuditDTO(
            id=audit_id,
            tenant_id=tenant_id,
            household_id=household_id,
            patient_id=patient_id,
            auditor_user_id=auditor_user_id,
            audit_fee_paise=HOME_AUDIT_FEE_PAISE,
            audit_fee_inr=format_inr(HOME_AUDIT_FEE_PAISE),
            steadi_answers=dict(steadi_answers),
            steadi_score=scored.steadi.score,
            steadi_risk_band=scored.steadi.risk_band,
            hssat_domain_scores=dict(scored.domain_scores),
            safety_score=scored.safety_score,
            red_hazard_count=scored.red_hazard_count,
            amber_hazard_count=scored.amber_hazard_count,
            green_domain_count=scored.green_domain_count,
            hazards=hazard_dtos,
            photos=(),
            retainer_credit_applied=False,
            retainer_credit_subscription_id=None,
            completed_at=ts,
        )
        self._audits[audit_id] = dto
        return dto

    def cache_audit(self, dto: HomeSafetyAuditDTO) -> None:
        self._audits[dto.id] = dto

    def get_audit(self, audit_id: UUID) -> HomeSafetyAuditDTO:
        audit = self._audits.get(audit_id)
        if audit is None:
            raise KeyError(f"Home safety audit not found: {audit_id}")
        return audit

    def list_audits(self, *, tenant_id: UUID) -> list[HomeSafetyAuditDTO]:
        return [a for a in self._audits.values() if a.tenant_id == tenant_id]

    def attach_audit_photo(
        self,
        *,
        audit_id: UUID,
        tenant_id: UUID,
        uploaded_by: UUID,
        domain: str,
        label: str,
        raw_bytes: bytes,
        original_filename: str,
        hazard_id: UUID | None = None,
    ) -> tuple[HomeSafetyAuditDTO, HomeAuditPhotoDTO]:
        audit = self.get_audit(audit_id)
        if audit.tenant_id != tenant_id:
            raise PermissionError("Cross-tenant home audit access denied")
        validated = validate_and_key_private_photo(
            tenant_id=tenant_id,
            scope="home-audits",
            entity_id=audit_id,
            raw_bytes=raw_bytes,
            original_filename=original_filename,
        )
        photo = HomeAuditPhotoDTO(
            id=validated.photo_id,
            audit_id=audit_id,
            hazard_id=hazard_id,
            domain=domain.strip().upper(),
            label=label.strip(),
            storage_key=validated.storage_key,
            content_type=validated.content_type,
            byte_size=validated.byte_size,
            sha256_hex=validated.sha256_hex,
            uploaded_by=uploaded_by,
            created_at=datetime.now(UTC),
        )
        updated = replace(audit, photos=(*audit.photos, photo))
        self._audits[audit_id] = updated
        return updated, photo

    def issue_report_share_token(
        self,
        *,
        audit_id: UUID,
        tenant_id: UUID,
        ttl_seconds: int = 7 * 24 * 3600,
    ) -> tuple[str, datetime]:
        audit = self.get_audit(audit_id)
        if audit.tenant_id != tenant_id:
            raise PermissionError("Cross-tenant home audit access denied")
        return issue_nri_report_token(
            audit_id=audit.id,
            tenant_id=audit.tenant_id,
            household_id=audit.household_id,
            secret=self._signing_secret,
            ttl_seconds=ttl_seconds,
        )

    def verify_report_share_token(self, token: str) -> NriReportTokenClaims:
        return verify_nri_report_token(token=token, secret=self._signing_secret)

    def redeem_audit_retainer_credit(
        self,
        *,
        audit_id: UUID,
        tenant_id: UUID,
        subscription_id: UUID,
        retainer_month1_paise: int,
        subscribed_at: datetime | None = None,
    ) -> tuple[HomeSafetyAuditDTO, int, int]:
        audit = self.get_audit(audit_id)
        if audit.tenant_id != tenant_id:
            raise PermissionError("Cross-tenant home audit access denied")
        res = apply_retainer_credit(
            audit_completed_at=audit.completed_at,
            subscribed_at=subscribed_at or datetime.now(UTC),
            already_credited=audit.retainer_credit_applied,
            retainer_month1_paise=retainer_month1_paise,
        )
        updated = replace(
            audit,
            retainer_credit_applied=True,
            retainer_credit_subscription_id=subscription_id,
        )
        self._audits[audit_id] = updated
        return updated, res.credit_paise, res.net_month1_paise

    # ── 2. Turnkey Retrofit Execution Engine ─────────────────────────────────

    def create_retrofit_order(
        self,
        *,
        tenant_id: UUID,
        audit_id: UUID,
        pack_code: RetrofitPackCode,
    ) -> RetrofitOrderDTO:
        audit = self.get_audit(audit_id)
        if audit.tenant_id != tenant_id:
            raise PermissionError("Cross-tenant home audit access denied")
        hazard_inputs = tuple(
            HomeAuditHazardInput(
                domain=h.domain,
                room_label=h.room_label,
                severity=h.severity,
                hazard_code=h.hazard_code,
                summary=h.summary,
                recommended_fix=h.recommended_fix,
                estimated_cost_paise=h.estimated_cost_paise,
                requires_wall_anchor=h.requires_wall_anchor,
            )
            for h in audit.hazards
        )
        spec = build_retrofit_quote(pack_code=pack_code, hazards=hazard_inputs)
        order = RetrofitOrderDTO(
            id=uuid4(),
            tenant_id=tenant_id,
            audit_id=audit_id,
            household_id=audit.household_id,
            pack_code=spec.pack_code,
            status=RetrofitStatus.QUOTED,
            contains_wall_mounted_rails=spec.contains_wall_mounted_rails,
            line_items=spec.line_items,
            subtotal_paise=spec.subtotal_paise,
            gst_paise=spec.gst_paise,
            total_paise=spec.total_paise,
            total_inr=format_inr(spec.total_paise),
            partner_vendor_name=None,
            payment_ref=None,
            proof_photos=(),
            approved_at=None,
            dispatched_at=None,
            completed_at=None,
            created_at=datetime.now(UTC),
        )
        self._retrofits[order.id] = order
        return order

    def cache_retrofit(self, dto: RetrofitOrderDTO) -> None:
        self._retrofits[dto.id] = dto

    def get_retrofit(self, order_id: UUID) -> RetrofitOrderDTO:
        order = self._retrofits.get(order_id)
        if order is None:
            raise KeyError(f"Retrofit order not found: {order_id}")
        return order

    def list_retrofits(self, *, tenant_id: UUID) -> list[RetrofitOrderDTO]:
        return [o for o in self._retrofits.values() if o.tenant_id == tenant_id]

    def approve_retrofit(
        self, *, order_id: UUID, tenant_id: UUID, payment_ref: str
    ) -> RetrofitOrderDTO:
        order = self.get_retrofit(order_id)
        if order.tenant_id != tenant_id:
            raise PermissionError("Cross-tenant retrofit access denied")
        assert_valid_retrofit_transition(order.status, RetrofitStatus.APPROVED_PAID)
        updated = replace(
            order,
            status=RetrofitStatus.APPROVED_PAID,
            payment_ref=payment_ref.strip(),
            approved_at=datetime.now(UTC),
        )
        self._retrofits[order_id] = updated
        return updated

    def dispatch_retrofit(
        self, *, order_id: UUID, tenant_id: UUID, partner_vendor_name: str
    ) -> RetrofitOrderDTO:
        order = self.get_retrofit(order_id)
        if order.tenant_id != tenant_id:
            raise PermissionError("Cross-tenant retrofit access denied")
        assert_valid_retrofit_transition(order.status, RetrofitStatus.PARTNER_DISPATCHED)
        updated = replace(
            order,
            status=RetrofitStatus.PARTNER_DISPATCHED,
            partner_vendor_name=partner_vendor_name.strip(),
            dispatched_at=datetime.now(UTC),
        )
        self._retrofits[order_id] = updated
        return updated

    def attach_retrofit_proof(
        self,
        *,
        order_id: UUID,
        tenant_id: UUID,
        uploaded_by: UUID,
        proof_kind: RetrofitProofKind,
        caption: str,
        raw_bytes: bytes,
        original_filename: str,
    ) -> tuple[RetrofitOrderDTO, RetrofitProofPhotoDTO]:
        order = self.get_retrofit(order_id)
        if order.tenant_id != tenant_id:
            raise PermissionError("Cross-tenant retrofit access denied")
        validated = validate_and_key_private_photo(
            tenant_id=tenant_id,
            scope="retrofit-proofs",
            entity_id=order_id,
            raw_bytes=raw_bytes,
            original_filename=original_filename,
        )
        photo = RetrofitProofPhotoDTO(
            id=validated.photo_id,
            retrofit_order_id=order_id,
            proof_kind=proof_kind,
            storage_key=validated.storage_key,
            content_type=validated.content_type,
            byte_size=validated.byte_size,
            sha256_hex=validated.sha256_hex,
            caption=caption.strip(),
            uploaded_by=uploaded_by,
            created_at=datetime.now(UTC),
        )
        updated = replace(order, proof_photos=(*order.proof_photos, photo))
        self._retrofits[order_id] = updated
        return updated, photo

    def complete_retrofit(self, *, order_id: UUID, tenant_id: UUID) -> RetrofitOrderDTO:
        order = self.get_retrofit(order_id)
        if order.tenant_id != tenant_id:
            raise PermissionError("Cross-tenant retrofit access denied")
        proof_kinds = {p.proof_kind for p in order.proof_photos}
        validate_retrofit_completion(
            current_status=order.status,
            contains_wall_mounted_rails=order.contains_wall_mounted_rails,
            attached_proof_kinds=proof_kinds,
        )
        updated = replace(
            order,
            status=RetrofitStatus.COMPLETED_VERIFIED,
            completed_at=datetime.now(UTC),
        )
        self._retrofits[order_id] = updated
        return updated

    # ── 3. 4-Tier Caregiver Career Ladder & Partner Academy ──────────────────

    def register_training_partner(
        self,
        *,
        tenant_id: UUID,
        partner_name: str,
        accreditation_body: AccreditationBody,
        accreditation_code: str,
        city: str,
    ) -> TrainingPartnerDTO:
        dto = TrainingPartnerDTO(
            id=uuid4(),
            tenant_id=tenant_id,
            partner_name=partner_name.strip(),
            accreditation_body=accreditation_body,
            accreditation_code=accreditation_code.strip().upper(),
            city=city.strip(),
            active=True,
        )
        self._partners[dto.id] = dto
        return dto

    def list_training_partners(self, *, tenant_id: UUID) -> list[TrainingPartnerDTO]:
        return [p for p in self._partners.values() if p.tenant_id == tenant_id]

    def cache_training_partner(self, dto: TrainingPartnerDTO) -> None:
        self._partners[dto.id] = dto

    def add_certification(
        self,
        *,
        tenant_id: UUID,
        practitioner_id: UUID,
        training_partner_id: UUID,
        module_code: SopModuleCode,
        certificate_number: str,
        issued_at: datetime,
        expires_at: datetime,
    ) -> CaregiverCertDTO:
        partner = self._partners.get(training_partner_id)
        if partner is None or partner.tenant_id != tenant_id or not partner.active:
            raise ValueError("Accredited active training partner not found")
        if expires_at <= issued_at:
            raise ValueError("expires_at must be after issued_at")
        dto = CaregiverCertDTO(
            id=uuid4(),
            tenant_id=tenant_id,
            practitioner_id=practitioner_id,
            training_partner_id=training_partner_id,
            module_code=module_code,
            certificate_number=certificate_number.strip().upper(),
            issued_at=issued_at,
            expires_at=expires_at,
            verified=True,
        )
        self._certs.setdefault(practitioner_id, []).append(dto)
        return dto

    def accrue_visit_credit(
        self,
        *,
        tenant_id: UUID,
        practitioner_id: UUID,
        visit_id: UUID,
        credit_paise: int = VISIT_UPSKILLING_CREDIT_PAISE,
    ) -> UpskillingLedgerEntryDTO:
        for existing in self._ledger.get(practitioner_id, []):
            if (
                existing.entry_kind == CreditEntryKind.VISIT_ACCRUAL
                and existing.reference_id == str(visit_id)
            ):
                from app.modules.seva.career_ladder import UpskillingCreditError

                raise UpskillingCreditError("VISIT_CREDIT_ALREADY_ACCRUED")
        forfeited = self._forfeited.get(practitioner_id, False)
        draft = build_visit_accrual_entry(
            visit_id=visit_id,
            off_platform_forfeited=forfeited,
            credit_paise=credit_paise,
        )
        entry = UpskillingLedgerEntryDTO(
            id=uuid4(),
            tenant_id=tenant_id,
            practitioner_id=practitioner_id,
            entry_kind=draft.entry_kind,
            amount_paise=draft.amount_paise,
            training_partner_id=draft.training_partner_id,
            reference_id=draft.reference_id,
            note=draft.note,
            created_at=datetime.now(UTC),
        )
        self._ledger.setdefault(practitioner_id, []).append(entry)
        self._visits_count[practitioner_id] = self._visits_count.get(practitioner_id, 0) + 1
        return entry

    def redeem_upskilling_credits(
        self,
        *,
        tenant_id: UUID,
        practitioner_id: UUID,
        training_partner_id: UUID | None,
        amount_paise: int,
        enrollment_ref: str,
    ) -> UpskillingLedgerEntryDTO:
        partner = self._partners.get(training_partner_id) if training_partner_id else None
        partner_active = partner is not None and partner.tenant_id == tenant_id and partner.active
        balance = self.get_upskilling_balance_paise(practitioner_id)
        draft = build_partner_redemption_entry(
            current_balance_paise=balance,
            amount_paise=amount_paise,
            training_partner_id=training_partner_id,
            partner_active=partner_active,
            enrollment_ref=enrollment_ref.strip(),
        )
        entry = UpskillingLedgerEntryDTO(
            id=uuid4(),
            tenant_id=tenant_id,
            practitioner_id=practitioner_id,
            entry_kind=draft.entry_kind,
            amount_paise=draft.amount_paise,
            training_partner_id=draft.training_partner_id,
            reference_id=draft.reference_id,
            note=draft.note,
            created_at=datetime.now(UTC),
        )
        self._ledger.setdefault(practitioner_id, []).append(entry)
        return entry

    def forfeit_off_platform(
        self,
        *,
        tenant_id: UUID,
        practitioner_id: UUID,
        incident_ref: str,
    ) -> UpskillingLedgerEntryDTO:
        balance = self.get_upskilling_balance_paise(practitioner_id)
        draft = build_off_platform_forfeiture_entry(
            current_balance_paise=balance,
            incident_ref=incident_ref.strip(),
        )
        entry = UpskillingLedgerEntryDTO(
            id=uuid4(),
            tenant_id=tenant_id,
            practitioner_id=practitioner_id,
            entry_kind=draft.entry_kind,
            amount_paise=draft.amount_paise,
            training_partner_id=None,
            reference_id=draft.reference_id,
            note=draft.note,
            created_at=datetime.now(UTC),
        )
        self._ledger.setdefault(practitioner_id, []).append(entry)
        self._forfeited[practitioner_id] = True
        return entry

    def get_upskilling_balance_paise(self, practitioner_id: UUID) -> int:
        return sum(e.amount_paise for e in self._ledger.get(practitioner_id, []))

    def evaluate_practitioner(
        self,
        *,
        tenant_id: UUID,
        practitioner_id: UUID,
        verified_visits_override: int | None = None,
        now: datetime | None = None,
    ) -> CaregiverCareerSummaryDTO:
        if verified_visits_override is not None:
            self._visits_count[practitioner_id] = verified_visits_override
        visits = self._visits_count.get(practitioner_id, 0)
        certs = tuple(self._certs.get(practitioner_id, []))
        snaps = tuple(
            CertificationSnapshot(
                module_code=c.module_code,
                certificate_number=c.certificate_number,
                issued_at=c.issued_at,
                expires_at=c.expires_at,
                verified=c.verified,
            )
            for c in certs
        )
        forfeited = self._forfeited.get(practitioner_id, False)
        ev: CareerEvaluation = evaluate_career_progression(
            verified_visits_count=visits,
            certifications=snaps,
            off_platform_forfeited=forfeited,
            now=now,
        )
        bal = self.get_upskilling_balance_paise(practitioner_id)
        return CaregiverCareerSummaryDTO(
            practitioner_id=practitioner_id,
            tenant_id=tenant_id,
            current_tier=ev.tier,
            pay_multiplier_bp=ev.pay_multiplier_bp,
            verified_visits_count=visits,
            dispatch_paused_cert_expiry=ev.dispatch_paused_cert_expiry,
            off_platform_forfeited=forfeited,
            active_modules=ev.active_modules,
            expired_modules=ev.expired_modules,
            next_tier=ev.next_tier,
            visits_needed_for_next_tier=ev.visits_needed_for_next_tier,
            missing_modules_for_next_tier=ev.missing_modules_for_next_tier,
            upskilling_credit_balance_paise=bal,
            upskilling_credit_balance_inr=format_inr(bal),
            certifications=certs,
            ledger=tuple(self._ledger.get(practitioner_id, [])),
        )

    def hydrate_practitioner_state(
        self,
        *,
        practitioner_id: UUID,
        certs: list[CaregiverCertDTO],
        ledger: list[UpskillingLedgerEntryDTO],
        visits_count: int,
        forfeited: bool,
    ) -> None:
        self._certs[practitioner_id] = list(certs)
        self._ledger[practitioner_id] = list(ledger)
        self._visits_count[practitioner_id] = visits_count
        self._forfeited[practitioner_id] = forfeited

    def preview_tier_payout(self, *, base_payout_paise: int, tier: CaregiverTier) -> int:
        return compute_tier_payout_paise(base_payout_paise=base_payout_paise, tier=tier)
