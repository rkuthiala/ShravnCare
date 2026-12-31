"""L1-L4 technician, nurse & doctor onboarding, BNSS Sec 163 verification & safety gates."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

from app.modules.seva.events import PractitionerStage2TriggeredEvent
from app.modules.seva.schemas import (
    SKILL_RANK,
    CarePractitionerDTO,
    SevaAuditSink,
    SevaAvailabilityMode,
    SevaPoliceStage,
    SevaSkillLevel,
)

ALLOWED_EMPLOYMENT_TYPES: frozenset[str] = frozenset(
    {"private_hospital", "freelance", "retired", "contract"}
)
STAGE2_TRIGGER_VISITS = 3
IST_TZ = timezone(timedelta(hours=5, minutes=30))
FEMALE_DAYTIME_START_HOUR = 7
FEMALE_DAYTIME_END_HOUR = 19


def is_night_ist(dt: datetime) -> bool:
    """Return True if dt falls outside 07:00-19:00 IST (timezone-aware safe)."""
    ist_dt = (
        dt.astimezone(IST_TZ)
        if dt.tzinfo is not None
        else dt.replace(tzinfo=UTC).astimezone(IST_TZ)
    )
    return ist_dt.hour < FEMALE_DAYTIME_START_HOUR or ist_dt.hour >= FEMALE_DAYTIME_END_HOUR


class OnboardingComplianceError(ValueError):
    """Raised when a practitioner violates clinical, govt-ban, or BNSS safety rules."""


class PractitionerOnboardingService:
    """Manages L1-L4 onboarding, Stage 1 -> Stage 2 BNSS verification & availability modes."""

    def __init__(self, *, audit_sink: SevaAuditSink | None = None) -> None:
        self._audit = audit_sink
        self._practitioners: dict[UUID, CarePractitionerDTO] = {}
        self._by_user: dict[UUID, UUID] = {}
        self._stage2_events: list[PractitionerStage2TriggeredEvent] = []

    def register_practitioner(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        skill_level: SevaSkillLevel,
        council_reg_number: str,
        years_experience: int,
        employment_type: str,
        govt_employee_ban_attested: bool,
        gender: str = "female",
        home_lat: float | None = None,
        home_lng: float | None = None,
        work_lat: float | None = None,
        work_lng: float | None = None,
        commute_corridor_radius_m: int = 1500,
        shift_end_buffer_min: int = 45,
        indemnity_policy_active: bool = False,
        allergy_kit_issued: bool = False,
        night_rapid_response_eligible: bool = False,
        actor_user_id: UUID | None = None,
        actor_role: str = "master_admin",
        practitioner_id: UUID | None = None,
    ) -> CarePractitionerDTO:
        emp = employment_type.strip().lower()
        if emp not in ALLOWED_EMPLOYMENT_TYPES:
            raise OnboardingComplianceError(
                "Regular full-time government hospital staff cannot be onboarded (ADR-008)."
            )
        if not govt_employee_ban_attested:
            raise OnboardingComplianceError(
                "Practitioner must attest non-government-employee status before onboarding."
            )
        if years_experience < 0:
            raise ValueError("years_experience must be >= 0")
        if shift_end_buffer_min < 45:
            raise ValueError("shift_end_buffer_min must be >= 45 minutes")
        if not council_reg_number.strip():
            raise ValueError("council_reg_number is required")

        pid = practitioner_id or uuid4()
        dto = CarePractitionerDTO(
            id=pid,
            tenant_id=tenant_id,
            user_id=user_id,
            skill_level=skill_level,
            council_reg_number=council_reg_number.strip(),
            years_experience=years_experience,
            employment_type=emp,
            govt_employee_ban_attested=True,
            police_stage=SevaPoliceStage.PENDING,
            completed_visits_count=0,
            home_lat=home_lat,
            home_lng=home_lng,
            work_lat=work_lat,
            work_lng=work_lng,
            commute_corridor_radius_m=commute_corridor_radius_m,
            shift_end_buffer_min=shift_end_buffer_min,
            gender=gender.strip().lower(),
            night_rapid_response_eligible=night_rapid_response_eligible,
            availability_mode=SevaAvailabilityMode.OFFLINE,
            indemnity_policy_active=indemnity_policy_active,
            allergy_kit_issued=allergy_kit_issued,
            active=False,
        )
        self._practitioners[pid] = dto
        self._by_user[user_id] = pid
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id or user_id,
                actor_role=actor_role,
                action="seva.practitioner_registered",
                resource_type="care_practitioner",
                resource_id=pid,
                metadata={"skill_level": skill_level.value, "employment_type": emp},
            )
        return dto

    def update_verification(
        self,
        *,
        practitioner_id: UUID,
        police_stage: SevaPoliceStage | None = None,
        indemnity_policy_active: bool | None = None,
        allergy_kit_issued: bool | None = None,
        night_rapid_response_eligible: bool | None = None,
        actor_user_id: UUID,
        actor_role: str = "master_admin",
    ) -> CarePractitionerDTO:
        p = self.get_practitioner(practitioner_id)
        new_stage = police_stage if police_stage is not None else p.police_stage
        new_indem = (
            indemnity_policy_active
            if indemnity_policy_active is not None
            else p.indemnity_policy_active
        )
        # Immediately revoke active/online standing if police stage or indemnity lapses
        must_deactivate = (
            new_stage in (SevaPoliceStage.PENDING, SevaPoliceStage.SUSPENDED)
            or not new_indem
            or (
                p.skill_level == SevaSkillLevel.L3_ICU_ER
                and new_stage != SevaPoliceStage.STAGE2_CHARACTER_CERT_VERIFIED
            )
        )
        updated = replace(
            p,
            police_stage=new_stage,
            indemnity_policy_active=new_indem,
            allergy_kit_issued=(
                allergy_kit_issued if allergy_kit_issued is not None else p.allergy_kit_issued
            ),
            night_rapid_response_eligible=(
                night_rapid_response_eligible
                if night_rapid_response_eligible is not None
                else p.night_rapid_response_eligible
            ),
            active=False if must_deactivate else p.active,
            availability_mode=(
                SevaAvailabilityMode.OFFLINE if must_deactivate else p.availability_mode
            ),
        )
        self._practitioners[practitioner_id] = updated
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=p.tenant_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="seva.practitioner_verification_updated",
                resource_type="care_practitioner",
                resource_id=practitioner_id,
                metadata={
                    "police_stage": updated.police_stage.value,
                    "indemnity_active": updated.indemnity_policy_active,
                },
            )
        return updated

    def activate_practitioner(
        self,
        *,
        practitioner_id: UUID,
        actor_user_id: UUID,
        actor_role: str = "master_admin",
    ) -> CarePractitionerDTO:
        p = self.get_practitioner(practitioner_id)
        if not p.govt_employee_ban_attested:
            raise OnboardingComplianceError("Government employee ban attestation required.")
        if not p.indemnity_policy_active:
            raise OnboardingComplianceError(
                "Active Group Medical Indemnity policy is required before activation."
            )
        if p.police_stage in (SevaPoliceStage.PENDING, SevaPoliceStage.SUSPENDED):
            raise OnboardingComplianceError(
                "At least Stage 1 BNSS digital verification is required before activation."
            )
        if (
            p.skill_level == SevaSkillLevel.L3_ICU_ER
            and p.police_stage != SevaPoliceStage.STAGE2_CHARACTER_CERT_VERIFIED
        ):
            raise OnboardingComplianceError(
                "L3 ICU/ER nurses require Stage 2 Citizen Character Certificate before activation."
            )
        updated = replace(p, active=True)
        self._practitioners[practitioner_id] = updated
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=p.tenant_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="seva.practitioner_activated",
                resource_type="care_practitioner",
                resource_id=practitioner_id,
                metadata={"skill_level": p.skill_level.value, "police_stage": p.police_stage.value},
            )
        return updated

    def set_availability_mode(
        self,
        *,
        practitioner_id: UUID,
        mode: SevaAvailabilityMode,
        now: datetime | None = None,
        actor_user_id: UUID | None = None,
    ) -> CarePractitionerDTO:
        p = self.get_practitioner(practitioner_id)
        if mode != SevaAvailabilityMode.OFFLINE and not p.active:
            raise OnboardingComplianceError("Practitioner must be active to go online.")
        current = now or datetime.now(tz=UTC)
        is_night = is_night_ist(current)

        if mode == SevaAvailabilityMode.RAPID_RESPONSE_STANDBY:
            if p.police_stage != SevaPoliceStage.STAGE2_CHARACTER_CERT_VERIFIED:
                raise OnboardingComplianceError(
                    "Rapid-response standby requires Stage 2 police verification."
                )
            if SKILL_RANK[p.skill_level] < SKILL_RANK[SevaSkillLevel.L2_GNM_BSC]:
                raise OnboardingComplianceError(
                    "Rapid-response standby is restricted to Clinical Tiers 3-5 (L2/L3/L4)."
                )
            if is_night and not p.night_rapid_response_eligible:
                raise OnboardingComplianceError(
                    "Nighttime rapid-response standby requires night_rapid_response_eligible=True."
                )

        updated = replace(p, availability_mode=mode)
        self._practitioners[practitioner_id] = updated
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=p.tenant_id,
                actor_user_id=actor_user_id or p.user_id,
                actor_role="practitioner",
                action="seva.availability_mode_changed",
                resource_type="care_practitioner",
                resource_id=practitioner_id,
                metadata={"mode": mode.value},
            )
        return updated

    def check_slot_safety(
        self,
        *,
        practitioner: CarePractitionerDTO,
        slot_start: datetime,
        slot_end: datetime | None = None,
    ) -> None:
        """Enforce 07:00-19:00 IST daytime-only rule for solo female home visits (start & end)."""
        if practitioner.gender == "female":
            if is_night_ist(slot_start):
                raise OnboardingComplianceError(
                    "Solo female nurse home visits are restricted to 07:00-19:00 IST (ADR-008)."
                )
            if slot_end is not None:
                end_ist = (
                    slot_end.astimezone(IST_TZ)
                    if slot_end.tzinfo is not None
                    else slot_end.replace(tzinfo=UTC).astimezone(IST_TZ)
                )
                if end_ist.hour < FEMALE_DAYTIME_START_HOUR or (
                    end_ist.hour > FEMALE_DAYTIME_END_HOUR
                    or (end_ist.hour == FEMALE_DAYTIME_END_HOUR and end_ist.minute > 0)
                ):
                    raise OnboardingComplianceError(
                        "Solo female nurse home visits must finish by 19:00 IST (ADR-008)."
                    )

    def record_completed_visit(
        self,
        *,
        practitioner_id: UUID,
        actor_user_id: UUID,
        now: datetime | None = None,
    ) -> tuple[CarePractitionerDTO, PractitionerStage2TriggeredEvent | None]:
        p = self.get_practitioner(practitioner_id)
        new_count = p.completed_visits_count + 1
        updated = replace(p, completed_visits_count=new_count)
        self._practitioners[practitioner_id] = updated
        ev: PractitionerStage2TriggeredEvent | None = None
        if (
            new_count == STAGE2_TRIGGER_VISITS
            and p.police_stage == SevaPoliceStage.STAGE1_DIGITAL_VERIFIED
        ):
            ev = PractitionerStage2TriggeredEvent(
                event_type="seva.bnss_stage2_character_cert_triggered",
                tenant_id=p.tenant_id,
                practitioner_id=practitioner_id,
                completed_visits_count=new_count,
                certificate_filing_type="individual_citizen_character_certificate",
                occurred_at=now or datetime.now(tz=UTC),
            )
            self._stage2_events.append(ev)
            if self._audit is not None:
                self._audit.record_audit(
                    tenant_id=p.tenant_id,
                    actor_user_id=actor_user_id,
                    actor_role="system",
                    action="seva.bnss_stage2_triggered",
                    resource_type="care_practitioner",
                    resource_id=practitioner_id,
                    metadata={
                        "completed_visits_count": new_count,
                        "filing_type": "individual_citizen_character_certificate",
                    },
                )
        return updated, ev

    def get_practitioner(self, practitioner_id: UUID) -> CarePractitionerDTO:
        p = self._practitioners.get(practitioner_id)
        if p is None:
            raise KeyError(f"Practitioner not found: {practitioner_id}")
        return p

    def cache_practitioner(self, prac: CarePractitionerDTO) -> None:
        self._practitioners[prac.id] = prac
        self._by_user[prac.user_id] = prac.id

    def list_practitioners(self, tenant_id: UUID) -> tuple[CarePractitionerDTO, ...]:
        return tuple(p for p in self._practitioners.values() if p.tenant_id == tenant_id)

    def list_stage2_events(self) -> tuple[PractitionerStage2TriggeredEvent, ...]:
        return tuple(self._stage2_events)
