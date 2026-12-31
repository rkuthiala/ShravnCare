"""6-Pillar Clinical Service Catalog for ShravnCare (ADR-009).

4 Live V1 Bookable Pillars + 2 Partner-Escalated Phase 2 Pillars.
Hard exclusion: Zero Menopause MHT, Male TRT, or IVF HRT services in V1.
Zero float/Decimal (ADR-002: integer paise BIGINT only).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.modules.billing.schemas import format_inr
from app.modules.seva.schemas import SevaSkillLevel

_EXCLUDED_HRT_TOKENS = frozenset(
    {"hrt", "mht", "trt", "hormone", "testosterone", "estradiol", "ivf_hormone"}
)


class ClinicalPillarStatus(StrEnum):
    LIVE_V1 = "live_v1"
    PARTNER_ESCALATED_PHASE2 = "partner_escalated_phase2"


class HrtExcludedError(ValueError):
    """Raised when an excluded V1 HRT/MHT/TRT service is requested."""


class PartnerEscalatedOnlyError(ValueError):
    """Raised when self-serve checkout is attempted on a Phase 2 partner-escalated pillar."""


@dataclass(frozen=True, slots=True)
class ClinicalPillarItemDTO:
    code: str
    pillar_number: int
    name: str
    clinical_scope: str
    status: ClinicalPillarStatus
    self_serve_bookable: bool
    min_skill_level: SevaSkillLevel
    base_price_paise: int
    requires_rx: bool
    generates_biowaste: bool
    cold_chain_sla_minutes: int | None = None
    pricing_unit: str = "per_visit"

    @property
    def base_price_display(self) -> str:
        return format_inr(self.base_price_paise)


SIX_PILLAR_CATALOG: tuple[ClinicalPillarItemDTO, ...] = (
    ClinicalPillarItemDTO(
        code="P1_SKILLED_NURSING",
        pillar_number=1,
        name="Skilled Nursing (IV, Wound & Catheter Care)",
        clinical_scope=(
            "GNM/B.Sc. RN visits for post-op, diabetic, and bedsore dressings, "
            "non-first-dose IV infusions, and Foley, Ryle's, or PICC line care."
        ),
        status=ClinicalPillarStatus.LIVE_V1,
        self_serve_bookable=True,
        min_skill_level=SevaSkillLevel.L2_GNM_BSC,
        base_price_paise=69_900,
        requires_rx=True,
        generates_biowaste=True,
        pricing_unit="per_visit",
    ),
    ClinicalPillarItemDTO(
        code="P2_ELDER_GERIATRIC",
        pillar_number=2,
        name="Long-Term Elder & Neuro-Geriatric Care",
        clinical_scope=(
            "Dementia and stroke support, scheduled vitals and RPM monitoring, "
            "fall and bedsore prevention, and NRI family care-management retainers."
        ),
        status=ClinicalPillarStatus.LIVE_V1,
        self_serve_bookable=True,
        min_skill_level=SevaSkillLevel.L2_GNM_BSC,
        base_price_paise=199_900,
        requires_rx=False,
        generates_biowaste=False,
        pricing_unit="per_month",
    ),
    ClinicalPillarItemDTO(
        code="P3_POSTOP_NEURO_PHYSIO",
        pillar_number=3,
        name="Post-Surgical & Neuro Physiotherapy",
        clinical_scope=(
            "Structured home rehabilitation for knee and hip replacement (TKR/THR), "
            "post-stroke neuro recovery, and cardiopulmonary conditioning."
        ),
        status=ClinicalPillarStatus.LIVE_V1,
        self_serve_bookable=True,
        min_skill_level=SevaSkillLevel.L2_GNM_BSC,
        base_price_paise=89_900,
        requires_rx=False,
        generates_biowaste=False,
        pricing_unit="per_session",
    ),
    ClinicalPillarItemDTO(
        code="P4_HOME_DIAGNOSTICS",
        pillar_number=4,
        name="Home Diagnostics & Point-of-Care Monitoring",
        clinical_scope=(
            "Home phlebotomy with 90-minute NABL cold-chain handoff, home ECG, "
            "ABG sampling, and Holter monitoring for immobile seniors."
        ),
        status=ClinicalPillarStatus.LIVE_V1,
        self_serve_bookable=True,
        min_skill_level=SevaSkillLevel.L1_DMLT_EMT,
        base_price_paise=49_900,
        requires_rx=False,
        generates_biowaste=True,
        cold_chain_sla_minutes=90,
        pricing_unit="per_visit",
    ),
    ClinicalPillarItemDTO(
        code="P5_STEPDOWN_ICU",
        pillar_number=5,
        name="Step-Down ICU-at-Home",
        clinical_scope=(
            "Ventilator and BiPAP support, tracheostomy management, and multi-parameter "
            "monitoring coordinated via clinical escalation with partner hospitals."
        ),
        status=ClinicalPillarStatus.PARTNER_ESCALATED_PHASE2,
        self_serve_bookable=False,
        min_skill_level=SevaSkillLevel.L3_ICU_ER,
        base_price_paise=450_000,
        requires_rx=True,
        generates_biowaste=True,
        pricing_unit="per_day_partner_quote",
    ),
    ClinicalPillarItemDTO(
        code="P6_ONCOLOGY_PALLIATIVE",
        pillar_number=6,
        name="Oncology Palliative & High-Acuity Chronic Care",
        clinical_scope=(
            "Pain and symptom control, chemo-port and drain care, and CHF/COPD/CKD "
            "stabilization coordinated via clinical escalation under specialist orders."
        ),
        status=ClinicalPillarStatus.PARTNER_ESCALATED_PHASE2,
        self_serve_bookable=False,
        min_skill_level=SevaSkillLevel.L3_ICU_ER,
        base_price_paise=250_000,
        requires_rx=True,
        generates_biowaste=True,
        pricing_unit="per_episode_partner_quote",
    ),
)

CATALOG_BY_CODE: dict[str, ClinicalPillarItemDTO] = {item.code: item for item in SIX_PILLAR_CATALOG}


def assert_not_excluded_hrt(service_code: str) -> None:
    """Hard V1 compliance guard rejecting Menopause MHT, Male TRT, and IVF HRT."""
    lowered = service_code.strip().lower()
    if any(tok in lowered for tok in _EXCLUDED_HRT_TOKENS):
        raise HrtExcludedError(
            "Hormone Replacement Therapy (MHT/TRT/IVF HRT) is excluded from ShravnCare V1."
        )


def resolve_bookable_pillar(service_code: str) -> ClinicalPillarItemDTO:
    """Resolve a service code for self-serve V1 booking, blocking HRT and Phase 2 pillars."""
    assert_not_excluded_hrt(service_code)
    code = service_code.strip().upper()
    item = CATALOG_BY_CODE.get(code)
    if item is None:
        raise KeyError(f"Unknown clinical service pillar: {service_code}")
    if not item.self_serve_bookable:
        raise PartnerEscalatedOnlyError(
            f"{item.name} is partner-escalated only and cannot be booked via self-serve checkout."
        )
    return item
