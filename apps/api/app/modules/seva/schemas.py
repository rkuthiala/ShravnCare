"""Public DTOs and enums for AarogyaSeva & ShravnCare (zero Any, integer paise only)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID


class SevaSkillLevel(StrEnum):
    L1_DMLT_EMT = "l1_dmlt_emt"
    L2_GNM_BSC = "l2_gnm_bsc"
    L3_ICU_ER = "l3_icu_er"
    L4_MBBS = "l4_mbbs"


SKILL_RANK: dict[SevaSkillLevel, int] = {
    SevaSkillLevel.L1_DMLT_EMT: 1,
    SevaSkillLevel.L2_GNM_BSC: 2,
    SevaSkillLevel.L3_ICU_ER: 3,
    SevaSkillLevel.L4_MBBS: 4,
}


class SevaPoliceStage(StrEnum):
    PENDING = "pending"
    STAGE1_DIGITAL_VERIFIED = "stage1_digital_verified"
    STAGE2_CHARACTER_CERT_VERIFIED = "stage2_character_cert_verified"
    SUSPENDED = "suspended"


class SevaAvailabilityMode(StrEnum):
    OFFLINE = "offline"
    SCHEDULED_CARE = "scheduled_care"
    RAPID_RESPONSE_STANDBY = "rapid_response_standby"


class ShravanTier(StrEnum):
    ESSENTIAL = "essential"
    GOLD = "gold"
    PLATINUM = "platinum"


class ShravanCycle(StrEnum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


class CareVisitStatus(StrEnum):
    SCHEDULED = "scheduled"
    PRIMARY_CONFIRMED = "primary_confirmed"
    FLIPPED_TO_BACKUP = "flipped_to_backup"
    EN_ROUTE = "en_route"
    ARRIVED = "arrived"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ESCALATED_TO_VAHAN = "escalated_to_vahan"


class RapidResponseStatus(StrEnum):
    OFFERING = "offering"
    ACCEPTED = "accepted"
    ON_SITE = "on_site"
    HANDED_OFF_TO_VAHAN = "handed_off_to_vahan"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SevaAuditSink(Protocol):
    """Minimal audit interface avoiding direct cross-module coupling (ADR-001)."""

    def record_audit(
        self,
        *,
        tenant_id: UUID | None,
        actor_user_id: UUID,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: UUID | None,
        metadata: dict[str, str | int | bool | None],
    ) -> object: ...


@dataclass(frozen=True, slots=True)
class CarePractitionerDTO:
    id: UUID
    tenant_id: UUID
    user_id: UUID
    skill_level: SevaSkillLevel
    council_reg_number: str
    years_experience: int
    employment_type: str
    govt_employee_ban_attested: bool
    police_stage: SevaPoliceStage
    completed_visits_count: int
    home_lat: float | None
    home_lng: float | None
    work_lat: float | None
    work_lng: float | None
    commute_corridor_radius_m: int
    shift_end_buffer_min: int
    gender: str
    night_rapid_response_eligible: bool
    availability_mode: SevaAvailabilityMode
    indemnity_policy_active: bool
    allergy_kit_issued: bool
    active: bool


@dataclass(frozen=True, slots=True)
class CareHouseholdDTO:
    id: UUID
    tenant_id: UUID
    payer_user_id: UUID
    payer_whatsapp_e164: str
    whatsapp_report_opt_in: bool
    address_line: str
    city: str
    pincode: str
    lat: float
    lng: float
    primary_practitioner_id: UUID | None
    backup_practitioner_id: UUID | None
    household_kyc_verified: bool


@dataclass(frozen=True, slots=True)
class CarePatientDTO:
    id: UUID
    tenant_id: UUID
    household_id: UUID
    full_name: str
    phone_e164: str | None
    year_of_birth: int | None
    gender: str | None
    aadhaar_kyc_verified: bool
    dpdp_family_consent_id: UUID | None
    chronic_conditions: tuple[str, ...]
    allergies: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CareServiceItemDTO:
    code: str
    name_en: str
    name_hi: str
    min_skill_level: SevaSkillLevel
    single_price_paise: int
    single_price_display: str
    couple_price_paise: int | None
    couple_price_display: str | None
    kit_cost_paise: int
    practitioner_payout_paise: int
    couple_bonus_paise: int
    requires_rx: bool
    requires_otp_consent: bool
    sterile_kit_sku: str
    generates_biowaste: bool
    first_dose_iv_blocked: bool
    duration_minutes: int


@dataclass(frozen=True, slots=True)
class ShravanSubscriptionDTO:
    id: UUID
    tenant_id: UUID
    household_id: UUID
    tier: ShravanTier
    is_couple: bool
    billing_cycle: ShravanCycle
    base_monthly_paise: int
    discount_bp: int
    visit1_credit_paise: int
    billed_amount_paise: int
    billed_amount_display: str
    remaining_visits: int
    remaining_lab_credits: int
    remaining_ecg_credits: int
    remaining_mbbs_reviews: int
    status: str
    current_period_start: datetime
    current_period_end: datetime


@dataclass(frozen=True, slots=True)
class CareVisitDTO:
    id: UUID
    tenant_id: UUID
    household_id: UUID
    patient_id: UUID
    subscription_id: UUID | None
    service_code: str
    assigned_practitioner_id: UUID | None
    backup_practitioner_id: UUID | None
    flipped_to_backup: bool
    backup_bonus_paise: int
    slot_start: datetime
    slot_end: datetime
    status: CareVisitStatus
    rx_doc_key: str | None
    patient_otp_verified_at: datetime | None
    sterile_kit_id: UUID | None
    safety_checkin_started_at: datetime | None
    safety_cleared_at: datetime | None
    silent_sos_triggered_at: datetime | None
    post_injection_wait_until: datetime | None
    vitals_json: dict[str, str | int | float | bool | None] | None
    red_flag_detected: bool
    mbbs_review_called_at: datetime | None
    escalated_trip_id: UUID | None
    generates_biowaste: bool
    biowaste_photo_key: str | None
    price_paise: int
    price_display: str
    payout_paise: int
    payout_display: str
    payout_eligible: bool


@dataclass(frozen=True, slots=True)
class CareLabSampleDTO:
    id: UUID
    tenant_id: UUID
    visit_id: UUID
    patient_id: UUID
    tube_barcode: str
    nabl_lab_partner: str
    panel_code: str
    collected_at: datetime
    sla_deadline_at: datetime
    lab_dropped_at: datetime | None
    cold_box_verified: bool
    b2b_lab_cost_paise: int
    report_pdf_key: str | None


@dataclass(frozen=True, slots=True)
class RapidResponseDispatchDTO:
    id: UUID
    tenant_id: UUID
    linked_trip_id: UUID
    practitioner_id: UUID
    status: RapidResponseStatus
    stipend_paise: int
    stipend_display: str
    dispatched_at: datetime
    on_site_at: datetime | None
    handed_off_at: datetime | None
    handoff_vitals_json: dict[str, str | int | float | bool | None] | None
