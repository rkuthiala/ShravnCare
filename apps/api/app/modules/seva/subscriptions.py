"""Pure integer-paise ShravnCare subscriptions (Essential/Gold/Platinum, ADR-002/008)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.modules.billing.schemas import format_inr
from app.modules.seva.schemas import (
    SevaAuditSink,
    ShravanCycle,
    ShravanSubscriptionDTO,
    ShravanTier,
)

# Monthly base rates in integer paise (ADR-002; zero floats/Decimals)
SHRAVAN_BASE_MONTHLY_PAISE: dict[tuple[ShravanTier, bool], int] = {
    (ShravanTier.ESSENTIAL, False): 199_900,  # ₹1,999
    (ShravanTier.ESSENTIAL, True): 329_900,  # ₹3,299
    (ShravanTier.GOLD, False): 329_900,  # ₹3,299
    (ShravanTier.GOLD, True): 549_900,  # ₹5,499
    (ShravanTier.PLATINUM, False): 499_900,  # ₹4,999
    (ShravanTier.PLATINUM, True): 829_900,  # ₹8,299
}

CYCLE_MONTHS: dict[ShravanCycle, int] = {
    ShravanCycle.MONTHLY: 1,
    ShravanCycle.QUARTERLY: 3,
    ShravanCycle.ANNUAL: 12,
}

CYCLE_DISCOUNT_BP: dict[ShravanCycle, int] = {
    ShravanCycle.MONTHLY: 0,
    ShravanCycle.QUARTERLY: 500,  # -5%
    ShravanCycle.ANNUAL: 1000,  # -10%
}

# Included monthly credits per tier: (visits, lab_credits, ecg_credits, mbbs_reviews)
TIER_MONTHLY_CREDITS: dict[ShravanTier, tuple[int, int, int, int]] = {
    ShravanTier.ESSENTIAL: (2, 1, 0, 0),
    ShravanTier.GOLD: (4, 2, 1, 1),
    ShravanTier.PLATINUM: (8, 2, 2, 2),
}

VISIT1_CREDIT_WINDOW_HOURS = 48


def list_shravan_plans_catalog() -> list[dict[str, object]]:
    """Single source of truth for ShravnCare tiers, quotas, and integer-paise rates."""
    meta: dict[ShravanTier, tuple[str, str, bool]] = {
        ShravanTier.ESSENTIAL: ("Essential Care", "एसेंशियल केयर", False),
        ShravanTier.GOLD: ("Gold Family Care", "गोल्ड फैमिली केयर", True),
        ShravanTier.PLATINUM: ("Platinum Senior Shield", "प्लैटिनम सीनियर शील्ड", False),
    }
    plans: list[dict[str, object]] = []
    for tier in (ShravanTier.ESSENTIAL, ShravanTier.GOLD, ShravanTier.PLATINUM):
        single_p = SHRAVAN_BASE_MONTHLY_PAISE[(tier, False)]
        couple_p = SHRAVAN_BASE_MONTHLY_PAISE[(tier, True)]
        visits, labs, ecgs, mbbs = TIER_MONTHLY_CREDITS[tier]
        name_en, name_hi, featured = meta[tier]
        plans.append(
            {
                "tier": tier.value,
                "name_en": name_en,
                "name_hi": name_hi,
                "featured": featured,
                "single_monthly_paise": single_p,
                "single_monthly_display": format_inr(single_p),
                "couple_monthly_paise": couple_p,
                "couple_monthly_display": format_inr(couple_p),
                "monthly_visits": visits,
                "monthly_lab_credits": labs,
                "monthly_ecg_credits": ecgs,
                "monthly_mbbs_reviews": mbbs,
                "quarterly_discount_bp": CYCLE_DISCOUNT_BP[ShravanCycle.QUARTERLY],
                "annual_discount_bp": CYCLE_DISCOUNT_BP[ShravanCycle.ANNUAL],
                "visit1_credit_window_hours": VISIT1_CREDIT_WINDOW_HOURS,
            }
        )
    return plans


def calculate_shravan_price_paise(
    *,
    tier: ShravanTier,
    is_couple: bool,
    cycle: ShravanCycle,
    visit1_fee_paise: int = 0,
    visit1_completed_at: datetime | None = None,
    now: datetime | None = None,
) -> tuple[int, int, int, int]:
    """Return (base_monthly_paise, discount_bp, applied_credit_paise, billed_amount_paise).

    Strictly integer paise + basis-point floor division (ADR-002).
    """
    if visit1_fee_paise < 0:
        raise ValueError("visit1_fee_paise must be >= 0")

    base_monthly = SHRAVAN_BASE_MONTHLY_PAISE[(tier, is_couple)]
    months = CYCLE_MONTHS[cycle]
    discount_bp = CYCLE_DISCOUNT_BP[cycle]

    gross = base_monthly * months
    discount_paise = (gross * discount_bp) // 10_000
    after_discount = gross - discount_paise

    applied_credit = 0
    if visit1_fee_paise > 0 and visit1_completed_at is not None:
        current = now or datetime.now(tz=UTC)
        elapsed = current - visit1_completed_at
        if timedelta(0) <= elapsed <= timedelta(hours=VISIT1_CREDIT_WINDOW_HOURS):
            applied_credit = min(visit1_fee_paise, after_discount)

    billed = max(0, after_discount - applied_credit)
    return base_monthly, discount_bp, applied_credit, billed


class ShravanSubscriptionService:
    """Manages ShravnCare Essential/Gold/Platinum subscriptions (zero medicine perks)."""

    def __init__(self, *, audit_sink: SevaAuditSink | None = None) -> None:
        self._audit = audit_sink
        self._subs: dict[UUID, ShravanSubscriptionDTO] = {}

    def create_subscription(
        self,
        *,
        tenant_id: UUID,
        household_id: UUID,
        tier: ShravanTier,
        is_couple: bool,
        billing_cycle: ShravanCycle,
        actor_user_id: UUID,
        visit1_fee_paise: int = 0,
        visit1_completed_at: datetime | None = None,
        now: datetime | None = None,
        subscription_id: UUID | None = None,
    ) -> ShravanSubscriptionDTO:
        current = now or datetime.now(tz=UTC)
        base_m, disc_bp, credit_p, billed_p = calculate_shravan_price_paise(
            tier=tier,
            is_couple=is_couple,
            cycle=billing_cycle,
            visit1_fee_paise=visit1_fee_paise,
            visit1_completed_at=visit1_completed_at,
            now=current,
        )
        months = CYCLE_MONTHS[billing_cycle]
        v_m, l_m, e_m, d_m = TIER_MONTHLY_CREDITS[tier]
        sid = subscription_id or uuid4()
        dto = ShravanSubscriptionDTO(
            id=sid,
            tenant_id=tenant_id,
            household_id=household_id,
            tier=tier,
            is_couple=is_couple,
            billing_cycle=billing_cycle,
            base_monthly_paise=base_m,
            discount_bp=disc_bp,
            visit1_credit_paise=credit_p,
            billed_amount_paise=billed_p,
            billed_amount_display=format_inr(billed_p),
            remaining_visits=v_m * months,
            remaining_lab_credits=l_m * months,
            remaining_ecg_credits=e_m * months,
            remaining_mbbs_reviews=d_m * months,
            status="active",
            current_period_start=current,
            current_period_end=current + timedelta(days=30 * months),
        )
        self._subs[sid] = dto
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                actor_role="customer",
                action="seva.shravan_subscription_created",
                resource_type="shravan_subscription",
                resource_id=sid,
                metadata={
                    "tier": tier.value,
                    "is_couple": is_couple,
                    "billing_cycle": billing_cycle.value,
                    "billed_amount_paise": billed_p,
                    "visit1_credit_paise": credit_p,
                },
            )
        return dto

    def get_subscription(self, subscription_id: UUID) -> ShravanSubscriptionDTO:
        sub = self._subs.get(subscription_id)
        if sub is None:
            raise KeyError(f"Shravan subscription not found: {subscription_id}")
        return sub

    def cache_subscription(self, sub: ShravanSubscriptionDTO) -> None:
        self._subs[sub.id] = sub

    def list_household_subscriptions(
        self, tenant_id: UUID, household_id: UUID
    ) -> tuple[ShravanSubscriptionDTO, ...]:
        return tuple(
            s
            for s in self._subs.values()
            if s.tenant_id == tenant_id and s.household_id == household_id
        )
