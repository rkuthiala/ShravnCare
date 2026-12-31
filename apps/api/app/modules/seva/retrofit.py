"""Pure Hexagonal Domain Core: Turnkey Retrofit Execution Engine (0% Runtime AI).

Implements:
- 3 Standardized NRI Retrofit Packs (integer *_paise BIGINT, 18% GST floor division)
- Strict State Machine: QUOTED -> APPROVED_PAID -> PARTNER_DISPATCHED -> COMPLETED_VERIFIED
- Hardcoded Clinical Liability Guard: grab bars / wall-mounted rails CANNOT transition to
  COMPLETED_VERIFIED without BOTH Before/After photos AND Concrete/Solid-Wall Anchor-Bolt
  & Load-Test Proof Photo (ANCHOR_LOAD_TEST_PROOF_REQUIRED -> HTTP 422).

Zero FastAPI, SQLAlchemy, Pydantic, or third-party vendor imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.modules.seva.home_audit import HazardSeverity, HomeAuditHazardInput

RETROFIT_GST_BP: int = 1800  # 18% GST on retrofit materials & installation
CUSTOM_OT_BASE_INSTALL_PAISE: int = 199900  # ₹1,999 base installation/OT supervision


class RetrofitPackCode(StrEnum):
    BATHROOM_FALL_PROOF = "BATHROOM_FALL_PROOF"
    WHOLE_HOME_MOBILITY_NIGHT = "WHOLE_HOME_MOBILITY_NIGHT"
    CUSTOM_OT_RETROFIT = "CUSTOM_OT_RETROFIT"


class RetrofitStatus(StrEnum):
    QUOTED = "QUOTED"
    APPROVED_PAID = "APPROVED_PAID"
    PARTNER_DISPATCHED = "PARTNER_DISPATCHED"
    COMPLETED_VERIFIED = "COMPLETED_VERIFIED"


class RetrofitProofKind(StrEnum):
    BEFORE = "BEFORE"
    AFTER = "AFTER"
    ANCHOR_BOLT_LOAD_TEST = "ANCHOR_BOLT_LOAD_TEST"


class AnchorLoadTestProofRequiredError(ValueError):
    """Hard clinical liability guard: missing anchor-bolt load-test or before/after proof."""

    code: str = "ANCHOR_LOAD_TEST_PROOF_REQUIRED"


class RetrofitStateTransitionError(ValueError):
    """Raised on invalid retrofit state transitions."""


@dataclass(frozen=True, slots=True)
class RetrofitLineItem:
    item_code: str
    label: str
    qty: int
    unit_paise: int
    total_paise: int
    requires_wall_anchor: bool


@dataclass(frozen=True, slots=True)
class RetrofitQuoteSpec:
    pack_code: RetrofitPackCode
    contains_wall_mounted_rails: bool
    line_items: tuple[RetrofitLineItem, ...]
    subtotal_paise: int
    gst_paise: int
    total_paise: int


_ALLOWED_TRANSITIONS: dict[RetrofitStatus, RetrofitStatus] = {
    RetrofitStatus.QUOTED: RetrofitStatus.APPROVED_PAID,
    RetrofitStatus.APPROVED_PAID: RetrofitStatus.PARTNER_DISPATCHED,
    RetrofitStatus.PARTNER_DISPATCHED: RetrofitStatus.COMPLETED_VERIFIED,
}


def build_retrofit_quote(
    *,
    pack_code: RetrofitPackCode,
    hazards: tuple[HomeAuditHazardInput, ...] = (),
) -> RetrofitQuoteSpec:
    """Deterministically build an itemized integer-paise retrofit quote."""
    items: list[RetrofitLineItem] = []

    if pack_code == RetrofitPackCode.BATHROOM_FALL_PROOF:
        # Standard ₹11,999 pack (within ₹9,999 - ₹14,999 band)
        items = [
            RetrofitLineItem(
                "SS304_GRAB_BAR_WC",
                "Grade-304 SS Toilet Grab Bar (Heavy Anchor)",
                1,
                329900,
                329900,
                True,
            ),
            RetrofitLineItem(
                "SS304_GRAB_BAR_SHOWER",
                "Grade-304 SS Shower Grab Bar (Heavy Anchor)",
                1,
                329900,
                329900,
                True,
            ),
            RetrofitLineItem(
                "ANTI_SKID_NANO",
                "Anti-Skid Nano Floor Treatment (Wet Marble/Tile)",
                1,
                290100,
                290100,
                False,
            ),
            RetrofitLineItem(
                "RAISED_COMMODE_SEAT",
                "Ergonomic Raised Commode Seat & Lock",
                1,
                250000,
                250000,
                False,
            ),
        ]
    elif pack_code == RetrofitPackCode.WHOLE_HOME_MOBILITY_NIGHT:
        # Standard ₹19,999 pack (within ₹16,999 - ₹24,999 band)
        items = [
            RetrofitLineItem(
                "SS304_GRAB_BAR_SET", "Grade-304 SS Bathroom Grab Bar Pair", 2, 329900, 659800, True
            ),
            RetrofitLineItem(
                "ANTI_SKID_NANO", "Anti-Skid Nano Floor Treatment", 1, 290100, 290100, False
            ),
            RetrofitLineItem(
                "BED_ASSIST_RAIL", "Heavy-Duty Bedside Assist Rail", 1, 350000, 350000, True
            ),
            RetrofitLineItem(
                "NIGHT_MOTION_LEDS",
                "Motion-Sensor Night Path LED Strip Kit",
                1,
                350000,
                350000,
                False,
            ),
            RetrofitLineItem(
                "THRESHOLD_RAMPS",
                "Beveled Door-Sill & Threshold Anti-Trip Ramps",
                2,
                175000,
                350000,
                False,
            ),
        ]
    else:
        # CUSTOM_OT_RETROFIT: itemized BOM from Red & Amber hazards
        actionable = [
            h for h in hazards if h.severity in (HazardSeverity.RED, HazardSeverity.AMBER)
        ]
        if not actionable:
            raise ValueError("CUSTOM_OT_RETROFIT requires at least one RED or AMBER hazard")
        for hz in actionable:
            unit = hz.estimated_cost_paise if hz.estimated_cost_paise > 0 else 250000
            items.append(
                RetrofitLineItem(
                    item_code=hz.hazard_code,
                    label=f"{hz.room_label}: {hz.recommended_fix}",
                    qty=1,
                    unit_paise=unit,
                    total_paise=unit,
                    requires_wall_anchor=hz.requires_wall_anchor,
                )
            )
        items.append(
            RetrofitLineItem(
                item_code="OT_SUPERVISED_INSTALL",
                label="OT-Supervised Partner Installation & Load Inspection",
                qty=1,
                unit_paise=CUSTOM_OT_BASE_INSTALL_PAISE,
                total_paise=CUSTOM_OT_BASE_INSTALL_PAISE,
                requires_wall_anchor=False,
            )
        )

    subtotal_paise = sum(i.total_paise for i in items)
    gst_paise = (subtotal_paise * RETROFIT_GST_BP) // 10000
    total_paise = subtotal_paise + gst_paise
    contains_rails = any(i.requires_wall_anchor for i in items)

    return RetrofitQuoteSpec(
        pack_code=pack_code,
        contains_wall_mounted_rails=contains_rails,
        line_items=tuple(items),
        subtotal_paise=subtotal_paise,
        gst_paise=gst_paise,
        total_paise=total_paise,
    )


def assert_valid_retrofit_transition(current: RetrofitStatus, target: RetrofitStatus) -> None:
    """Enforce strict one-way retrofit state machine transitions."""
    expected = _ALLOWED_TRANSITIONS.get(current)
    if expected != target:
        raise RetrofitStateTransitionError(
            f"INVALID_RETROFIT_TRANSITION: cannot move from {current.value} to {target.value}"
        )


def validate_retrofit_completion(
    *,
    current_status: RetrofitStatus,
    contains_wall_mounted_rails: bool,
    attached_proof_kinds: set[RetrofitProofKind],
) -> None:
    """Enforce state + mandatory clinical liability proof before COMPLETED_VERIFIED.

    Any retrofit containing grab bars or wall-mounted rails MUST reject completion unless
    BOTH Before/After photos AND a Concrete/Solid-Wall Anchor-Bolt & Load-Test Proof Photo
    are attached.
    """
    assert_valid_retrofit_transition(current_status, RetrofitStatus.COMPLETED_VERIFIED)

    has_before = RetrofitProofKind.BEFORE in attached_proof_kinds
    has_after = RetrofitProofKind.AFTER in attached_proof_kinds
    has_anchor = RetrofitProofKind.ANCHOR_BOLT_LOAD_TEST in attached_proof_kinds

    if not (has_before and has_after):
        raise AnchorLoadTestProofRequiredError(
            "ANCHOR_LOAD_TEST_PROOF_REQUIRED: Both BEFORE and AFTER verification photos "
            "are required."
        )
    if contains_wall_mounted_rails and not has_anchor:
        raise AnchorLoadTestProofRequiredError(
            "ANCHOR_LOAD_TEST_PROOF_REQUIRED: Grab bars and wall-mounted rails require a "
            "Concrete/Solid-Wall Anchor-Bolt & Load-Test Proof photo before completion."
        )
