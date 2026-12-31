"""NMC-Compliant Freelancer / Gig Medical Professional Service-Fee Ledger (ADR-002, ADR-009).

Enforces:
1. Independent Doctors, RNs, and Physiotherapists earn fair-market service fees STRICTLY
   for documented clinical work performed (care plan sign-off, tele-consult, weekly RPM review,
   clinical escalation supervision, geo-fenced nursing/physio visit).
2. Hardcoded NMC Professional Conduct guard: REJECTS any attempt to pay a registered doctor
   a per-patient referral commission, finder's fee, or fee-split.
3. Every entry requires a verifiable non-empty clinical_artifact_id (and bio-waste proof when
   applicable), computes integer-paise TDS Sec 194J (10% = 1000 bp) + GST metadata, and gates
   T+0 instant payout eligibility on verified clinical documentation (anti-disintermediation).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from app.modules.billing.schemas import format_inr

TDS_SEC_194J_BP = 1000  # 10.00% under Income Tax Act Sec 194J
GST_PROFESSIONAL_BP = 1800  # 18.00% when practitioner is GST-registered


class NmcComplianceViolationError(ValueError):
    """Raised when an NMC-prohibited doctor referral commission or fee-split is attempted."""


class ClinicalArtifactRequiredError(ValueError):
    """Raised when a gig clinical service-fee entry lacks verifiable clinical documentation."""


class GigRole(StrEnum):
    DOCTOR = "doctor"
    RN = "rn"
    PHYSIOTHERAPIST = "physiotherapist"
    DMLT = "dmlt"


class GigWorkType(StrEnum):
    CARE_PLAN_AUTHORING = "care_plan_authoring"
    TELE_CONSULT = "tele_consult"
    WEEKLY_VITALS_RPM_REVIEW = "weekly_vitals_rpm_review"
    CLINICAL_ESCALATION_SUPERVISION = "clinical_escalation_supervision"
    GEOFENCED_NURSING_VISIT = "geofenced_nursing_visit"
    GEOFENCED_PHYSIO_VISIT = "geofenced_physio_visit"
    # Explicitly modeled so attempted misuse triggers hard NmcComplianceViolationError
    REFERRAL_COMMISSION = "referral_commission"
    FEE_SPLIT = "fee_split"


_PROHIBITED_NMC_WORK_TYPES = frozenset({GigWorkType.REFERRAL_COMMISSION, GigWorkType.FEE_SPLIT})


@dataclass(frozen=True, slots=True)
class GigServiceFeeEntryDTO:
    id: UUID
    tenant_id: UUID
    practitioner_id: UUID
    practitioner_role: GigRole
    work_type: GigWorkType
    clinical_artifact_id: str
    clinical_artifact_type: str
    biowaste_proof_verified: bool
    gross_fee_paise: int
    tds_sec_194j_bp: int
    tds_paise: int
    gst_bp: int
    gst_paise: int
    net_payable_paise: int
    practitioner_gstin: str | None
    t0_payout_eligible: bool
    recorded_at: datetime

    @property
    def gross_fee_display(self) -> str:
        return format_inr(self.gross_fee_paise)

    @property
    def net_payable_display(self) -> str:
        return format_inr(self.net_payable_paise)


class FreelancerGigLedgerService:
    """Append-only NMC-compliant clinical service-fee ledger (integer paise only)."""

    def __init__(self) -> None:
        self._entries: dict[UUID, GigServiceFeeEntryDTO] = {}

    def record_service_fee(
        self,
        *,
        tenant_id: UUID,
        practitioner_id: UUID,
        practitioner_role: GigRole,
        work_type: GigWorkType,
        clinical_artifact_id: str,
        clinical_artifact_type: str,
        gross_fee_paise: int,
        geofence_verified: bool = True,
        requires_biowaste_proof: bool = False,
        biowaste_proof_verified: bool = False,
        practitioner_gstin: str | None = None,
        now: datetime | None = None,
    ) -> GigServiceFeeEntryDTO:
        # Hardcoded NMC Professional Conduct Guard
        if work_type in _PROHIBITED_NMC_WORK_TYPES:
            raise NmcComplianceViolationError(
                "NMC Professional Conduct prohibits referral commissions or fee-splitting "
                "for medical professionals; fees are strictly for documented clinical work."
            )
        if not isinstance(gross_fee_paise, int) or isinstance(gross_fee_paise, bool):
            raise TypeError("gross_fee_paise must be an int")
        if gross_fee_paise <= 0:
            raise ValueError("gross_fee_paise must be > 0")

        clean_artifact = clinical_artifact_id.strip()
        clean_type = clinical_artifact_type.strip()
        if not clean_artifact or not clean_type:
            raise ClinicalArtifactRequiredError(
                "Every clinical service-fee entry requires a verifiable clinical_artifact_id "
                "and clinical_artifact_type."
            )
        if (
            work_type
            in (
                GigWorkType.GEOFENCED_NURSING_VISIT,
                GigWorkType.GEOFENCED_PHYSIO_VISIT,
            )
            and not geofence_verified
        ):
            raise ClinicalArtifactRequiredError(
                "Geo-fenced visit check-in verification is required before recording visit fees."
            )
        if requires_biowaste_proof and not biowaste_proof_verified:
            raise ClinicalArtifactRequiredError(
                "BMW Rules 2016 bio-waste photo proof is required before releasing visit payout."
            )

        clean_gstin = practitioner_gstin.strip().upper() if practitioner_gstin else None
        if clean_gstin is not None and len(clean_gstin) != 15:
            raise ValueError("practitioner_gstin must be 15 characters when provided")

        tds_paise = (gross_fee_paise * TDS_SEC_194J_BP) // 10_000
        gst_bp = GST_PROFESSIONAL_BP if clean_gstin else 0
        gst_paise = (gross_fee_paise * gst_bp) // 10_000
        net_payable_paise = gross_fee_paise + gst_paise - tds_paise

        entry = GigServiceFeeEntryDTO(
            id=uuid4(),
            tenant_id=tenant_id,
            practitioner_id=practitioner_id,
            practitioner_role=practitioner_role,
            work_type=work_type,
            clinical_artifact_id=clean_artifact,
            clinical_artifact_type=clean_type,
            biowaste_proof_verified=biowaste_proof_verified,
            gross_fee_paise=gross_fee_paise,
            tds_sec_194j_bp=TDS_SEC_194J_BP,
            tds_paise=tds_paise,
            gst_bp=gst_bp,
            gst_paise=gst_paise,
            net_payable_paise=net_payable_paise,
            practitioner_gstin=clean_gstin,
            t0_payout_eligible=True,
            recorded_at=now or datetime.now(tz=UTC),
        )
        self._entries[entry.id] = entry
        return entry

    def list_entries(
        self, *, tenant_id: UUID, practitioner_id: UUID | None = None
    ) -> tuple[GigServiceFeeEntryDTO, ...]:
        return tuple(
            e
            for e in self._entries.values()
            if e.tenant_id == tenant_id
            and (practitioner_id is None or e.practitioner_id == practitioner_id)
        )
