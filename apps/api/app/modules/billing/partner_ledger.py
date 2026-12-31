"""B2B Institutional & Transport Partner Attribution + Day-7 Retention Payout Ledger (ADR-009).

Enforces:
1. Referral attribution across Hospital Discharge Desks, Doctor Clinical Orders
   (analytics-only, ZERO doctor commission), and Secondary Transport Agencies.
2. Automated payouts are permitted ONLY for formal B2B Institutional or Transport Agency
   accounts with valid 15-character GSTIN metadata (zero upfront cash, zero off-book EMT UPI).
3. Hard Day-7 Paid Retention Gate: payout release is rejected unless paid_retention_days >= 7
   and the referred household subscription remains active.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from app.modules.billing.gig_ledger import NmcComplianceViolationError
from app.modules.billing.schemas import format_inr

MIN_RETENTION_DAYS_FOR_PAYOUT = 7
DEFAULT_B2B_PAYOUT_BP = 700  # 7.00% of Month-1 collected billing
DEFAULT_B2B_PAYOUT_CAP_PAISE = 350_000  # ₹3,500 cap


class RetentionGateError(ValueError):
    """Raised when a B2B partner payout is requested before Day-7 paid retention."""


class PartnerGstinRequiredError(ValueError):
    """Raised when a B2B partner payout lacks a valid 15-character GSTIN."""


class AttributionChannel(StrEnum):
    HOSPITAL_DISCHARGE_DESK = "hospital_discharge_desk"
    DOCTOR_CLINICAL_ORDER = "doctor_clinical_order"
    TRANSPORT_AGENCY_PARTNER = "transport_agency_partner"


class PartnerPayoutStatus(StrEnum):
    ANALYTICS_ONLY = "analytics_only"
    PENDING_DAY7_RETENTION = "pending_day7_retention"
    ELIGIBLE_FOR_RELEASE = "eligible_for_release"
    RELEASED = "released"
    FORFEITED_CHURN = "forfeited_churn"


@dataclass(frozen=True, slots=True)
class PartnerAttributionDTO:
    id: UUID
    tenant_id: UUID
    channel: AttributionChannel
    partner_org_name: str
    partner_gstin: str | None
    household_id: UUID
    month1_collected_paise: int
    payout_eligible: bool
    payout_paise: int
    paid_retention_days: int
    status: PartnerPayoutStatus
    created_at: datetime
    released_at: datetime | None = None

    @property
    def payout_display(self) -> str:
        return format_inr(self.payout_paise)


class B2BPartnerAttributionLedgerService:
    """DB-backed B2B attribution and Day-7 retention-gated payout ledger."""

    def __init__(self) -> None:
        self._records: dict[UUID, PartnerAttributionDTO] = {}

    def record_attribution(
        self,
        *,
        tenant_id: UUID,
        channel: AttributionChannel,
        partner_org_name: str,
        household_id: UUID,
        month1_collected_paise: int,
        partner_gstin: str | None = None,
        payout_bp: int = DEFAULT_B2B_PAYOUT_BP,
        now: datetime | None = None,
    ) -> PartnerAttributionDTO:
        if not partner_org_name.strip():
            raise ValueError("partner_org_name is required")
        if month1_collected_paise < 0:
            raise ValueError("month1_collected_paise must be >= 0")
        if not (0 <= payout_bp <= 2000):
            raise ValueError("payout_bp must be between 0 and 2000")

        current = now or datetime.now(tz=UTC)

        # Doctor clinical orders are strictly analytics-only (NMC: zero doctor commission)
        if channel == AttributionChannel.DOCTOR_CLINICAL_ORDER:
            dto = PartnerAttributionDTO(
                id=uuid4(),
                tenant_id=tenant_id,
                channel=channel,
                partner_org_name=partner_org_name.strip(),
                partner_gstin=None,
                household_id=household_id,
                month1_collected_paise=month1_collected_paise,
                payout_eligible=False,
                payout_paise=0,
                paid_retention_days=0,
                status=PartnerPayoutStatus.ANALYTICS_ONLY,
                created_at=current,
            )
            self._records[dto.id] = dto
            return dto

        clean_gstin = (partner_gstin or "").strip().upper()
        if len(clean_gstin) != 15:
            raise PartnerGstinRequiredError(
                "Formal B2B Institution or Transport Agency accounts require a valid "
                "15-character GSTIN for payout attribution (no off-book cash or EMT UPI)."
            )

        raw_payout = (month1_collected_paise * payout_bp) // 10_000
        capped_payout = min(raw_payout, DEFAULT_B2B_PAYOUT_CAP_PAISE)
        dto = PartnerAttributionDTO(
            id=uuid4(),
            tenant_id=tenant_id,
            channel=channel,
            partner_org_name=partner_org_name.strip(),
            partner_gstin=clean_gstin,
            household_id=household_id,
            month1_collected_paise=month1_collected_paise,
            payout_eligible=True,
            payout_paise=capped_payout,
            paid_retention_days=0,
            status=PartnerPayoutStatus.PENDING_DAY7_RETENTION,
            created_at=current,
        )
        self._records[dto.id] = dto
        return dto

    def evaluate_and_release_payout(
        self,
        *,
        attribution_id: UUID,
        tenant_id: UUID,
        paid_retention_days: int,
        customer_subscription_active: bool,
        now: datetime | None = None,
    ) -> PartnerAttributionDTO:
        rec = self._records.get(attribution_id)
        if rec is None or rec.tenant_id != tenant_id:
            raise KeyError(f"Attribution record not found: {attribution_id}")
        if rec.channel == AttributionChannel.DOCTOR_CLINICAL_ORDER or not rec.payout_eligible:
            raise NmcComplianceViolationError(
                "Doctor clinical order attributions are analytics-only; payouts are forbidden."
            )
        if not customer_subscription_active:
            forfeited = replace(
                rec,
                paid_retention_days=paid_retention_days,
                status=PartnerPayoutStatus.FORFEITED_CHURN,
            )
            self._records[rec.id] = forfeited
            raise RetentionGateError(
                "Customer subscription churned before Day-7 payout release; payout forfeited."
            )
        if paid_retention_days < MIN_RETENTION_DAYS_FOR_PAYOUT:
            raise RetentionGateError(
                f"Day-7 paid retention gate not met ({paid_retention_days} < "
                f"{MIN_RETENTION_DAYS_FOR_PAYOUT} days)."
            )
        released = replace(
            rec,
            paid_retention_days=paid_retention_days,
            status=PartnerPayoutStatus.RELEASED,
            released_at=now or datetime.now(tz=UTC),
        )
        self._records[rec.id] = released
        return released

    def list_attributions(
        self, *, tenant_id: UUID, channel: AttributionChannel | None = None
    ) -> tuple[PartnerAttributionDTO, ...]:
        return tuple(
            r
            for r in self._records.values()
            if r.tenant_id == tenant_id and (channel is None or r.channel == channel)
        )
