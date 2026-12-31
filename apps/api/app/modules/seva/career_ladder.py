"""Pure Hexagonal Domain Core: 4-Tier Caregiver Career Ladder & Partner Academy (0% AI).

Implements:
- Asset-light accredited training partner registry (HSSC / NSDC / INC / Private Hospital)
- Practical SOP micro-certifications with automated expiry checks pausing dispatch
- 4-Tier Deterministic Ladder with integer basis-point pay multipliers:
  - TIER_1_AIDE: 10000 bp (1.00x)
  - TIER_2_GERIATRIC_SPECIALIST: 11500 bp (+15%)
  - TIER_3_SKILLED_RN: 12500 bp (+25%)
  - TIER_4_LEAD_COORDINATOR: 14000 bp (+40%)
- Sponsored Upskilling Credit Ledger (integer *_paise, partner-institute-only redemption,
  off-platform forfeiture of accrued credits and tier pay multipliers).

Zero FastAPI, SQLAlchemy, Pydantic, or third-party vendor imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

VISIT_UPSKILLING_CREDIT_PAISE: int = 5000  # ₹50 per verified in-app visit


class AccreditationBody(StrEnum):
    HSSC = "HSSC"
    NSDC = "NSDC"
    INC_STATE_COUNCIL = "INC_STATE_COUNCIL"
    PRIVATE_HOSPITAL_ACADEMY = "PRIVATE_HOSPITAL_ACADEMY"


class CaregiverTier(StrEnum):
    TIER_1_AIDE = "TIER_1_AIDE"
    TIER_2_GERIATRIC_SPECIALIST = "TIER_2_GERIATRIC_SPECIALIST"
    TIER_3_SKILLED_RN = "TIER_3_SKILLED_RN"
    TIER_4_LEAD_COORDINATOR = "TIER_4_LEAD_COORDINATOR"


class SopModuleCode(StrEnum):
    WOUND_CARE = "WOUND_CARE"
    DEMENTIA_CARE = "DEMENTIA_CARE"
    CATHETER_RYLES = "CATHETER_RYLES"
    VITALS_RPM = "VITALS_RPM"
    GERIATRIC_FOUNDATION = "GERIATRIC_FOUNDATION"
    RN_CLINICAL_LEAD = "RN_CLINICAL_LEAD"


class CreditEntryKind(StrEnum):
    VISIT_ACCRUAL = "VISIT_ACCRUAL"
    PARTNER_REDEMPTION = "PARTNER_REDEMPTION"
    OFF_PLATFORM_FORFEITURE = "OFF_PLATFORM_FORFEITURE"


TIER_PAY_MULTIPLIER_BP: dict[CaregiverTier, int] = {
    CaregiverTier.TIER_1_AIDE: 10000,
    CaregiverTier.TIER_2_GERIATRIC_SPECIALIST: 11500,
    CaregiverTier.TIER_3_SKILLED_RN: 12500,
    CaregiverTier.TIER_4_LEAD_COORDINATOR: 14000,
}

CORE_SOP_MODULES: frozenset[SopModuleCode] = frozenset(
    {
        SopModuleCode.WOUND_CARE,
        SopModuleCode.DEMENTIA_CARE,
        SopModuleCode.CATHETER_RYLES,
        SopModuleCode.VITALS_RPM,
    }
)


class UpskillingCreditError(ValueError):
    """Raised on invalid upskilling credit redemption or cash-out attempt."""


@dataclass(frozen=True, slots=True)
class CertificationSnapshot:
    module_code: SopModuleCode
    certificate_number: str
    issued_at: datetime
    expires_at: datetime
    verified: bool


@dataclass(frozen=True, slots=True)
class CareerEvaluation:
    tier: CaregiverTier
    pay_multiplier_bp: int
    active_modules: tuple[SopModuleCode, ...]
    expired_modules: tuple[SopModuleCode, ...]
    dispatch_paused_cert_expiry: bool
    next_tier: CaregiverTier | None
    visits_needed_for_next_tier: int
    missing_modules_for_next_tier: tuple[SopModuleCode, ...]


@dataclass(frozen=True, slots=True)
class CreditLedgerDraft:
    entry_kind: CreditEntryKind
    amount_paise: int
    training_partner_id: UUID | None
    reference_id: str
    note: str


def compute_tier_payout_paise(*, base_payout_paise: int, tier: CaregiverTier) -> int:
    """Compute integer-paise caregiver payout using basis-point tier multiplier (floor div)."""
    if base_payout_paise < 0:
        raise ValueError("base_payout_paise must be non-negative")
    bp = TIER_PAY_MULTIPLIER_BP[tier]
    return (base_payout_paise * bp) // 10000


def evaluate_career_progression(
    *,
    verified_visits_count: int,
    certifications: tuple[CertificationSnapshot, ...],
    off_platform_forfeited: bool = False,
    now: datetime | None = None,
) -> CareerEvaluation:
    """Deterministically evaluate caregiver tier, pay multiplier, and certificate expiry block."""
    if verified_visits_count < 0:
        raise ValueError("verified_visits_count must be non-negative")
    check_now = now or datetime.now(UTC)

    active_set: set[SopModuleCode] = set()
    expired_candidates: set[SopModuleCode] = set()

    for cert in certifications:
        if not cert.verified:
            continue
        if cert.expires_at > check_now:
            active_set.add(cert.module_code)
        else:
            expired_candidates.add(cert.module_code)

    # A module is expired only if not superseded by an active renewed certificate
    expired_only = tuple(sorted(expired_candidates - active_set, key=lambda m: m.value))
    active_sorted = tuple(sorted(active_set, key=lambda m: m.value))
    dispatch_paused = len(expired_only) > 0

    if off_platform_forfeited:
        return CareerEvaluation(
            tier=CaregiverTier.TIER_1_AIDE,
            pay_multiplier_bp=TIER_PAY_MULTIPLIER_BP[CaregiverTier.TIER_1_AIDE],
            active_modules=active_sorted,
            expired_modules=expired_only,
            dispatch_paused_cert_expiry=dispatch_paused,
            next_tier=None,
            visits_needed_for_next_tier=0,
            missing_modules_for_next_tier=(),
        )

    active_core = active_set & CORE_SOP_MODULES
    has_rn = SopModuleCode.RN_CLINICAL_LEAD in active_set

    if verified_visits_count >= 100 and has_rn and len(active_core) == 4:
        tier = CaregiverTier.TIER_4_LEAD_COORDINATOR
        next_tier: CaregiverTier | None = None
        visits_needed = 0
        missing_next: tuple[SopModuleCode, ...] = ()
    elif verified_visits_count >= 50 and has_rn and len(active_core) >= 3:
        tier = CaregiverTier.TIER_3_SKILLED_RN
        next_tier = CaregiverTier.TIER_4_LEAD_COORDINATOR
        visits_needed = max(0, 100 - verified_visits_count)
        missing_next = tuple(sorted(CORE_SOP_MODULES - active_core, key=lambda m: m.value))
    elif verified_visits_count >= 20 and len(active_set) >= 2:
        tier = CaregiverTier.TIER_2_GERIATRIC_SPECIALIST
        next_tier = CaregiverTier.TIER_3_SKILLED_RN
        visits_needed = max(0, 50 - verified_visits_count)
        missing_list: list[SopModuleCode] = []
        if not has_rn:
            missing_list.append(SopModuleCode.RN_CLINICAL_LEAD)
        if len(active_core) < 3:
            for mod in sorted(CORE_SOP_MODULES - active_core, key=lambda m: m.value):
                missing_list.append(mod)
                if len(active_core) + len([m for m in missing_list if m in CORE_SOP_MODULES]) >= 3:
                    break
        missing_next = tuple(missing_list)
    else:
        tier = CaregiverTier.TIER_1_AIDE
        next_tier = CaregiverTier.TIER_2_GERIATRIC_SPECIALIST
        visits_needed = max(0, 20 - verified_visits_count)
        missing_next = (
            ()
            if len(active_set) >= 2
            else (SopModuleCode.GERIATRIC_FOUNDATION, SopModuleCode.VITALS_RPM)
        )

    return CareerEvaluation(
        tier=tier,
        pay_multiplier_bp=TIER_PAY_MULTIPLIER_BP[tier],
        active_modules=active_sorted,
        expired_modules=expired_only,
        dispatch_paused_cert_expiry=dispatch_paused,
        next_tier=next_tier,
        visits_needed_for_next_tier=visits_needed,
        missing_modules_for_next_tier=missing_next,
    )


def build_visit_accrual_entry(
    *,
    visit_id: UUID,
    off_platform_forfeited: bool,
    credit_paise: int = VISIT_UPSKILLING_CREDIT_PAISE,
) -> CreditLedgerDraft:
    """Create a non-cash upskilling credit accrual for a verified in-app visit."""
    if off_platform_forfeited:
        raise UpskillingCreditError("OFF_PLATFORM_FORFEITED_NO_ACCRUAL")
    if credit_paise <= 0:
        raise UpskillingCreditError("CREDIT_AMOUNT_MUST_BE_POSITIVE")
    return CreditLedgerDraft(
        entry_kind=CreditEntryKind.VISIT_ACCRUAL,
        amount_paise=credit_paise,
        training_partner_id=None,
        reference_id=str(visit_id),
        note="Verified in-app visit upskilling credit",
    )


def build_partner_redemption_entry(
    *,
    current_balance_paise: int,
    amount_paise: int,
    training_partner_id: UUID | None,
    partner_active: bool,
    enrollment_ref: str,
) -> CreditLedgerDraft:
    """Redeem upskilling credits ONLY toward an active accredited training partner (never cash)."""
    if training_partner_id is None or not partner_active:
        raise UpskillingCreditError("ACCREDITED_TRAINING_PARTNER_REQUIRED")
    if amount_paise <= 0:
        raise UpskillingCreditError("REDEMPTION_AMOUNT_MUST_BE_POSITIVE")
    if amount_paise > current_balance_paise:
        raise UpskillingCreditError("INSUFFICIENT_UPSKILLING_CREDITS")
    return CreditLedgerDraft(
        entry_kind=CreditEntryKind.PARTNER_REDEMPTION,
        amount_paise=-amount_paise,
        training_partner_id=training_partner_id,
        reference_id=enrollment_ref,
        note="Redeemed toward accredited partner institute certification",
    )


def build_off_platform_forfeiture_entry(
    *,
    current_balance_paise: int,
    incident_ref: str,
) -> CreditLedgerDraft:
    """Zero out accrued upskilling credits when caregiver goes off-platform."""
    forfeit_amount = -max(0, current_balance_paise)
    return CreditLedgerDraft(
        entry_kind=CreditEntryKind.OFF_PLATFORM_FORFEITURE,
        amount_paise=forfeit_amount,
        training_partner_id=None,
        reference_id=incident_ref,
        note="Off-platform bypass: accrued upskilling credits and tier multiplier forfeited",
    )
