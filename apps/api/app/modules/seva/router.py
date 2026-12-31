"""FastAPI router for AarogyaSeva & ShravnCare (/v1/seva) mounted when 'seva' enabled."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.modules.identity.router import require_auth
from app.modules.identity.schemas import AuthContext
from app.modules.seva.onboarding import OnboardingComplianceError
from app.modules.seva.schemas import (
    CareHouseholdDTO,
    CarePatientDTO,
    CarePractitionerDTO,
    CareVisitDTO,
    SevaAvailabilityMode,
    SevaPoliceStage,
    SevaSkillLevel,
    ShravanCycle,
    ShravanSubscriptionDTO,
    ShravanTier,
)
from app.modules.seva.service import SevaService
from app.modules.seva.subscriptions import list_shravan_plans_catalog
from app.modules.seva.visits import ClinicalSafetyError

router = APIRouter(prefix="/v1/seva", tags=["seva"])

AuthDep = Annotated[AuthContext, Depends(require_auth)]
_OPS_ROLES = frozenset({"master_admin", "institution_admin", "dispatcher", "fleet_manager"})


def _get_seva(request: Request) -> SevaService:
    svc: SevaService = request.app.state.seva_service
    return svc


def _effective_tenant(ctx: AuthContext) -> UUID:
    tid = ctx.acting_on_tenant or ctx.tenant_id
    if tid is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant context required")
    return tid


async def _load_practitioner(
    request: Request, tid: UUID, practitioner_id: UUID
) -> CarePractitionerDTO:
    seva = _get_seva(request)
    try:
        return seva.onboarding.get_practitioner(practitioner_id)
    except KeyError:
        if request.app.state.settings.persistence_mode == "postgres":
            async with request.app.state.session_factory() as session:
                prac = await request.app.state.seva_repo.get_practitioner(
                    session, tenant_id=tid, practitioner_id=practitioner_id
                )
            if prac is not None:
                seva.onboarding.cache_practitioner(prac)
                return prac
        raise HTTPException(status_code=404, detail="Practitioner not found") from None


async def _load_household(request: Request, tid: UUID, household_id: UUID) -> CareHouseholdDTO:
    seva = _get_seva(request)
    try:
        return seva.get_household(household_id)
    except KeyError:
        if request.app.state.settings.persistence_mode == "postgres":
            async with request.app.state.session_factory() as session:
                h = await request.app.state.seva_repo.get_household(
                    session, tenant_id=tid, household_id=household_id
                )
            if h is not None:
                seva.cache_household(h)
                return h
        raise HTTPException(status_code=404, detail="Household not found") from None


async def _load_patient(request: Request, tid: UUID, patient_id: UUID) -> CarePatientDTO:
    seva = _get_seva(request)
    try:
        return seva.get_patient(patient_id)
    except KeyError:
        if request.app.state.settings.persistence_mode == "postgres":
            async with request.app.state.session_factory() as session:
                pt = await request.app.state.seva_repo.get_patient(
                    session, tenant_id=tid, patient_id=patient_id
                )
            if pt is not None:
                seva.cache_patient(pt)
                return pt
        raise HTTPException(status_code=404, detail="Patient not found") from None


async def _load_subscription(
    request: Request, tid: UUID, subscription_id: UUID
) -> ShravanSubscriptionDTO:
    seva = _get_seva(request)
    try:
        return seva.subscriptions.get_subscription(subscription_id)
    except KeyError:
        if request.app.state.settings.persistence_mode == "postgres":
            async with request.app.state.session_factory() as session:
                sub = await request.app.state.seva_repo.get_subscription(
                    session, tenant_id=tid, subscription_id=subscription_id
                )
            if sub is not None:
                seva.subscriptions.cache_subscription(sub)
                return sub
        raise HTTPException(status_code=404, detail="Subscription not found") from None


async def _load_visit(request: Request, tid: UUID, visit_id: UUID) -> CareVisitDTO:
    seva = _get_seva(request)
    try:
        return seva.visits.get_visit(visit_id)
    except KeyError:
        if request.app.state.settings.persistence_mode == "postgres":
            async with request.app.state.session_factory() as session:
                v = await request.app.state.seva_repo.get_visit(
                    session, tenant_id=tid, visit_id=visit_id
                )
                otp_hash = (
                    await request.app.state.seva_repo.get_visit_otp_hash(
                        session, tenant_id=tid, visit_id=visit_id
                    )
                    if v is not None
                    else None
                )
            if v is not None:
                seva.visits.cache_visit(v, otp_hash=otp_hash)
                return v
        raise HTTPException(status_code=404, detail="Visit not found") from None


class RegisterPractitionerRequest(BaseModel):
    user_id: UUID
    skill_level: SevaSkillLevel
    council_reg_number: str = Field(min_length=3, max_length=64)
    years_experience: int = Field(ge=0, le=60)
    employment_type: str
    govt_employee_ban_attested: bool
    gender: str = "female"
    home_lat: float | None = None
    home_lng: float | None = None
    work_lat: float | None = None
    work_lng: float | None = None
    indemnity_policy_active: bool = False
    allergy_kit_issued: bool = False
    night_rapid_response_eligible: bool = False


class VerifyPractitionerRequest(BaseModel):
    police_stage: SevaPoliceStage | None = None
    indemnity_policy_active: bool | None = None
    allergy_kit_issued: bool | None = None
    night_rapid_response_eligible: bool | None = None


class AvailabilityModeRequest(BaseModel):
    mode: SevaAvailabilityMode


class CreateHouseholdRequest(BaseModel):
    payer_whatsapp_e164: str = Field(min_length=10, max_length=20)
    address_line: str = Field(min_length=3, max_length=300)
    city: str = Field(min_length=2, max_length=80)
    pincode: str = Field(min_length=6, max_length=10)
    lat: float
    lng: float
    primary_practitioner_id: UUID | None = None
    backup_practitioner_id: UUID | None = None


class AddPatientRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone_e164: str | None = None
    year_of_birth: int | None = None
    gender: str | None = None
    aadhaar_kyc_verified: bool = True
    dpdp_family_consent_id: UUID | None = None
    chronic_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)


class CreateSubscriptionRequest(BaseModel):
    household_id: UUID
    tier: ShravanTier
    is_couple: bool = False
    billing_cycle: ShravanCycle = ShravanCycle.MONTHLY


class ScheduleVisitRequest(BaseModel):
    household_id: UUID
    patient_id: UUID
    service_code: str
    slot_start: datetime
    slot_end: datetime
    is_couple: bool = False
    subscription_id: UUID | None = None
    rx_doc_key: str | None = None
    is_first_dose_iv_antibiotic: bool = False
    is_blood_transfusion: bool = False
    assigned_practitioner_id: UUID | None = None
    backup_practitioner_id: UUID | None = None


class StartVisitRequest(BaseModel):
    patient_otp: str = Field(min_length=4, max_length=4)
    sterile_kit_id: UUID | None = None


class UploadBiowasteRequest(BaseModel):
    biowaste_photo_key: str = Field(min_length=3, max_length=256)


class EmergencyEscalationRequest(BaseModel):
    household_id: UUID
    patient_name: str = Field(min_length=2, max_length=120)
    drop_address: str = Field(min_length=3, max_length=300)
    drop_lat: float
    drop_lng: float
    clinical_summary: str = Field(min_length=3, max_length=1000)
    visit_id: UUID | None = None


class TrackingIngestRequest(BaseModel):
    live_tracking_url: str = Field(min_length=8, max_length=500)
    eta_minutes: int | None = Field(default=None, ge=1, le=180)


@router.get("/plans")
async def list_shravan_plans() -> dict[str, object]:
    """Single source of truth for ShravnCare plans, monthly visit quotas, and paise pricing."""
    plans = list_shravan_plans_catalog()
    return {"total": len(plans), "plans": plans}


@router.get("/catalog")
async def list_service_catalog(request: Request) -> dict[str, object]:
    pillars = _get_seva(request).list_six_pillar_catalog()
    return {
        "total": len(pillars),
        "live_v1_count": sum(1 for p in pillars if p.self_serve_bookable),
        "partner_escalated_count": sum(1 for p in pillars if not p.self_serve_bookable),
        "hrt_excluded_v1": True,
        "items": [
            {
                "code": p.code,
                "pillar_number": p.pillar_number,
                "name": p.name,
                "clinical_scope": p.clinical_scope,
                "status": p.status.value,
                "self_serve_bookable": p.self_serve_bookable,
                "min_skill_level": p.min_skill_level.value,
                "base_price_paise": p.base_price_paise,
                "base_price_display": p.base_price_display,
                "requires_rx": p.requires_rx,
                "generates_biowaste": p.generates_biowaste,
                "cold_chain_sla_minutes": p.cold_chain_sla_minutes,
                "pricing_unit": p.pricing_unit,
            }
            for p in pillars
        ],
    }


@router.get("/practitioners")
async def list_practitioners(
    request: Request,
    ctx: AuthDep,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, object]:
    if not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Ops role required")
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    items = [p for p in seva.onboarding._practitioners.values() if p.tenant_id == tid]
    # Exception-first: unverified or Stage-1 clinicians needing Visit #3 Stage-2 check first
    items.sort(
        key=lambda p: (
            0 if not p.active else 1,
            0 if p.police_stage.value != "stage2_character_cert_verified" else 1,
            str(p.id),
        )
    )
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    page = items[safe_offset : safe_offset + safe_limit]
    return {
        "total": len(items),
        "limit": safe_limit,
        "offset": safe_offset,
        "items": [
            {
                "id": str(p.id),
                "user_id": str(p.user_id),
                "skill_level": p.skill_level.value,
                "council_reg_number": p.council_reg_number,
                "police_stage": p.police_stage.value,
                "active": p.active,
                "availability_mode": p.availability_mode.value,
                "govt_employee_ban_attested": p.govt_employee_ban_attested,
                "indemnity_policy_active": p.indemnity_policy_active,
                "allergy_kit_issued": p.allergy_kit_issued,
                "completed_visits_count": p.completed_visits_count,
                "clean_ready": (
                    not p.active
                    and p.govt_employee_ban_attested
                    and p.indemnity_policy_active
                    and p.allergy_kit_issued
                    and p.police_stage.value != "suspended"
                ),
            }
            for p in page
        ],
    }


@router.post("/practitioners/bulk-verify-clean")
async def bulk_verify_clean_practitioners(
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    """1-click bulk Stage-1 verify & activate clean non-govt-attested clinicians with audit log."""
    if not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Ops role required")
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    verified_ids: list[str] = []
    skipped_ids: list[str] = []
    for p in list(seva.onboarding._practitioners.values()):
        if p.tenant_id != tid or p.active:
            continue
        if (
            not p.govt_employee_ban_attested
            or not p.indemnity_policy_active
            or not p.allergy_kit_issued
            or p.police_stage == SevaPoliceStage.SUSPENDED
        ):
            skipped_ids.append(str(p.id))
            continue
        updated = seva.onboarding.update_verification(
            practitioner_id=p.id,
            police_stage=SevaPoliceStage.STAGE1_DIGITAL_VERIFIED,
            indemnity_policy_active=True,
            allergy_kit_issued=True,
            night_rapid_response_eligible=p.night_rapid_response_eligible,
            actor_user_id=ctx.user_id,
        )
        updated = seva.onboarding.activate_practitioner(
            practitioner_id=updated.id,
            actor_user_id=ctx.user_id,
        )
        verified_ids.append(str(updated.id))
    return {
        "verified_count": len(verified_ids),
        "skipped_count": len(skipped_ids),
        "verified_ids": verified_ids,
        "skipped_ids": skipped_ids,
    }


@router.post("/practitioners")
async def register_practitioner(
    body: RegisterPractitionerRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    if not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Operations or admin role required")
    tid = _effective_tenant(ctx)
    try:
        prac = _get_seva(request).onboarding.register_practitioner(
            tenant_id=tid,
            user_id=body.user_id,
            skill_level=body.skill_level,
            council_reg_number=body.council_reg_number,
            years_experience=body.years_experience,
            employment_type=body.employment_type,
            govt_employee_ban_attested=body.govt_employee_ban_attested,
            gender=body.gender,
            home_lat=body.home_lat,
            home_lng=body.home_lng,
            work_lat=body.work_lat,
            work_lng=body.work_lng,
            indemnity_policy_active=body.indemnity_policy_active,
            allergy_kit_issued=body.allergy_kit_issued,
            night_rapid_response_eligible=body.night_rapid_response_eligible,
            actor_user_id=ctx.user_id,
        )
    except (OnboardingComplianceError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_practitioner(session, prac=prac)
            await session.commit()
    return {
        "id": str(prac.id),
        "skill_level": prac.skill_level.value,
        "police_stage": prac.police_stage.value,
        "active": prac.active,
    }


@router.patch("/practitioners/{practitioner_id}/verify")
async def verify_practitioner(
    practitioner_id: UUID,
    body: VerifyPractitionerRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    if not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Operations or admin role required")
    tid = _effective_tenant(ctx)
    prac = await _load_practitioner(request, tid, practitioner_id)
    if prac.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Practitioner not found")
    updated = _get_seva(request).onboarding.update_verification(
        practitioner_id=practitioner_id,
        police_stage=body.police_stage,
        indemnity_policy_active=body.indemnity_policy_active,
        allergy_kit_issued=body.allergy_kit_issued,
        night_rapid_response_eligible=body.night_rapid_response_eligible,
        actor_user_id=ctx.user_id,
    )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_practitioner(session, prac=updated)
            await session.commit()
    return {
        "id": str(updated.id),
        "police_stage": updated.police_stage.value,
        "indemnity_policy_active": updated.indemnity_policy_active,
    }


@router.post("/practitioners/{practitioner_id}/activate")
async def activate_practitioner(
    practitioner_id: UUID,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    if not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Operations or admin role required")
    tid = _effective_tenant(ctx)
    prac = await _load_practitioner(request, tid, practitioner_id)
    if prac.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Practitioner not found")
    try:
        updated = _get_seva(request).onboarding.activate_practitioner(
            practitioner_id=practitioner_id, actor_user_id=ctx.user_id
        )
    except OnboardingComplianceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_practitioner(session, prac=updated)
            await session.commit()
    return {"id": str(updated.id), "active": updated.active}


@router.patch("/practitioners/{practitioner_id}/availability")
async def set_practitioner_availability(
    practitioner_id: UUID,
    body: AvailabilityModeRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    prac = await _load_practitioner(request, tid, practitioner_id)
    if prac.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Practitioner not found")
    if prac.user_id != ctx.user_id and not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Not authorized to update availability")
    try:
        updated = _get_seva(request).onboarding.set_availability_mode(
            practitioner_id=practitioner_id, mode=body.mode, actor_user_id=ctx.user_id
        )
    except OnboardingComplianceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_practitioner(session, prac=updated)
            await session.commit()
    return {"id": str(updated.id), "availability_mode": updated.availability_mode.value}


@router.post("/households")
async def create_household(
    body: CreateHouseholdRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    for pid in (body.primary_practitioner_id, body.backup_practitioner_id):
        if pid is not None:
            prac = await _load_practitioner(request, tid, pid)
            if prac.tenant_id != tid and "master_admin" not in ctx.roles:
                raise HTTPException(status_code=404, detail="Practitioner not found")
    h = seva.create_household(
        tenant_id=tid,
        payer_user_id=ctx.user_id,
        payer_whatsapp_e164=body.payer_whatsapp_e164,
        address_line=body.address_line,
        city=body.city,
        pincode=body.pincode,
        lat=body.lat,
        lng=body.lng,
        primary_practitioner_id=body.primary_practitioner_id,
        backup_practitioner_id=body.backup_practitioner_id,
    )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_household(session, h=h)
            await session.commit()
    return {"id": str(h.id), "city": h.city, "pincode": h.pincode}


@router.post("/households/{household_id}/patients")
async def add_patient(
    household_id: UUID,
    body: AddPatientRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    h = await _load_household(request, tid, household_id)
    if h.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Household not found")
    if h.payer_user_id != ctx.user_id and not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Not authorized for this household")
    pt = _get_seva(request).add_patient(
        tenant_id=tid,
        household_id=household_id,
        full_name=body.full_name,
        phone_e164=body.phone_e164,
        year_of_birth=body.year_of_birth,
        gender=body.gender,
        aadhaar_kyc_verified=body.aadhaar_kyc_verified,
        chronic_conditions=tuple(body.chronic_conditions),
        allergies=tuple(body.allergies),
    )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_patient(session, pt=pt)
            await session.commit()
    return {"id": str(pt.id), "household_id": str(pt.household_id), "full_name": pt.full_name}


@router.post("/subscriptions")
async def create_subscription(
    body: CreateSubscriptionRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    h = await _load_household(request, tid, body.household_id)
    if h.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Household not found")
    if h.payer_user_id != ctx.user_id and not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Not authorized for this household")
    try:
        # Compute 48-hour Visit #1 credit strictly server-side (never client-supplied)
        v1_fee_p, v1_comp_at = seva.visits.find_eligible_visit1_for_credit(
            tenant_id=tid, household_id=body.household_id
        )
        sub = seva.subscriptions.create_subscription(
            tenant_id=tid,
            household_id=body.household_id,
            tier=body.tier,
            is_couple=body.is_couple,
            billing_cycle=body.billing_cycle,
            actor_user_id=ctx.user_id,
            visit1_fee_paise=v1_fee_p,
            visit1_completed_at=v1_comp_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.insert_subscription(session, sub=sub)
            await session.commit()
    return {
        "id": str(sub.id),
        "tier": sub.tier.value,
        "billing_cycle": sub.billing_cycle.value,
        "billed_amount_paise": sub.billed_amount_paise,
        "billed_amount_display": sub.billed_amount_display,
        "visit1_credit_paise": sub.visit1_credit_paise,
    }


class UpdateSubscriptionStatusRequest(BaseModel):
    status: str = Field(pattern="^(active|paused|cancelled)$")
    reason: str | None = Field(default=None, max_length=240)


@router.get("/subscriptions")
async def list_subscriptions(
    request: Request,
    ctx: AuthDep,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    subs = [s for s in seva.subscriptions._subs.values() if s.tenant_id == tid]
    if not (set(ctx.roles) & _OPS_ROLES):
        allowed_hids = {
            h.id for h in seva._households.values() if h.payer_user_id == ctx.user_id
        }
        subs = [s for s in subs if s.household_id in allowed_hids]
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    page = subs[safe_offset : safe_offset + safe_limit]
    return {
        "total": len(subs),
        "limit": safe_limit,
        "offset": safe_offset,
        "items": [
            {
                "id": str(s.id),
                "household_id": str(s.household_id),
                "tier": s.tier.value,
                "is_couple": s.is_couple,
                "billing_cycle": s.billing_cycle.value,
                "billed_amount_paise": s.billed_amount_paise,
                "billed_amount_display": s.billed_amount_display,
                "remaining_visits": s.remaining_visits,
                "status": getattr(s, "status", "active"),
            }
            for s in page
        ],
    }


@router.patch("/subscriptions/{subscription_id}/status")
async def update_subscription_status(
    subscription_id: UUID,
    body: UpdateSubscriptionStatusRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    sub = await _load_subscription(request, tid, subscription_id)
    if sub.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Subscription not found")
    if not (set(ctx.roles) & _OPS_ROLES):
        h = await _load_household(request, sub.tenant_id, sub.household_id)
        if h.payer_user_id != ctx.user_id:
            raise HTTPException(
                status_code=403, detail="Not authorized to modify this subscription"
            )
    seva = _get_seva(request)
    from dataclasses import replace

    updated = replace(sub, status=body.status)
    seva.subscriptions._subs[sub.id] = updated
    return {
        "id": str(updated.id),
        "status": updated.status,
        "tier": updated.tier.value,
        "billing_cycle": updated.billing_cycle.value,
        "reason": body.reason,
    }


@router.get("/visits")
async def list_visits(
    request: Request,
    ctx: AuthDep,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    visits = [v for v in seva.visits._visits.values() if v.tenant_id == tid]
    if not (set(ctx.roles) & _OPS_ROLES):
        allowed_hids = {
            h.id for h in seva._households.values() if h.payer_user_id == ctx.user_id
        }
        visits = [
            v
            for v in visits
            if v.household_id in allowed_hids or v.assigned_practitioner_id == ctx.user_id
        ]
    visits.sort(
        key=lambda v: (
            0 if v.status.value in ("scheduled", "checked_in", "in_progress") else 1,
            str(v.id),
        )
    )
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    page = visits[safe_offset : safe_offset + safe_limit]
    return {
        "total": len(visits),
        "limit": safe_limit,
        "offset": safe_offset,
        "items": [
            {
                "id": str(v.id),
                "household_id": str(v.household_id),
                "service_code": v.service_code,
                "status": v.status.value,
                "assigned_practitioner_id": str(v.assigned_practitioner_id)
                if v.assigned_practitioner_id
                else None,
                "biowaste_photo_uploaded": bool(v.biowaste_photo_key),
                "payout_eligible": v.payout_eligible,
            }
            for v in page
        ],
    }


@router.get("/subscriptions/{subscription_id}")
async def get_subscription(
    subscription_id: UUID,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    sub = await _load_subscription(request, tid, subscription_id)
    if sub.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Subscription not found")
    if not (set(ctx.roles) & _OPS_ROLES):
        h = await _load_household(request, sub.tenant_id, sub.household_id)
        if h.payer_user_id != ctx.user_id:
            raise HTTPException(status_code=403, detail="Not authorized to view this subscription")
    return {
        "id": str(sub.id),
        "tier": sub.tier.value,
        "is_couple": sub.is_couple,
        "billing_cycle": sub.billing_cycle.value,
        "billed_amount_paise": sub.billed_amount_paise,
        "billed_amount_display": sub.billed_amount_display,
        "remaining_visits": sub.remaining_visits,
    }


@router.post("/visits")
async def schedule_visit(
    body: ScheduleVisitRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    h = await _load_household(request, tid, body.household_id)
    if h.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Household not found")
    if h.payer_user_id != ctx.user_id and not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Not authorized for this household")
    pt = await _load_patient(request, tid, body.patient_id)
    if pt.household_id != body.household_id:
        raise HTTPException(status_code=422, detail="Patient does not belong to household")
    if body.subscription_id is not None:
        sub = await _load_subscription(request, tid, body.subscription_id)
        if sub.tenant_id != tid or sub.household_id != body.household_id:
            raise HTTPException(
                status_code=403, detail="Subscription does not belong to this household"
            )
    for pid in (
        body.assigned_practitioner_id,
        body.backup_practitioner_id,
        h.primary_practitioner_id,
        h.backup_practitioner_id,
    ):
        if pid is not None:
            prac = await _load_practitioner(request, tid, pid)
            if prac.tenant_id != tid and "master_admin" not in ctx.roles:
                raise HTTPException(status_code=404, detail="Practitioner not found")
    try:
        v, otp = seva.visits.schedule_visit(
            tenant_id=tid,
            household=h,
            patient_id=body.patient_id,
            service_code=body.service_code,
            slot_start=body.slot_start,
            slot_end=body.slot_end,
            is_couple=body.is_couple,
            subscription_id=body.subscription_id,
            rx_doc_key=body.rx_doc_key,
            is_first_dose_iv_antibiotic=body.is_first_dose_iv_antibiotic,
            is_blood_transfusion=body.is_blood_transfusion,
            assigned_practitioner_id=body.assigned_practitioner_id,
            backup_practitioner_id=body.backup_practitioner_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ClinicalSafetyError, OnboardingComplianceError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_visit(
                session, v=v, patient_otp_hash=seva.visits.get_otp_hash(v.id)
            )
            await session.commit()
    dev_env = request.app.state.settings.app_env in ("local", "development", "test")
    return {
        "id": str(v.id),
        "service_code": v.service_code,
        "status": v.status.value,
        "price_paise": v.price_paise,
        "price_display": v.price_display,
        "patient_otp_issued": True,
        "patient_otp_dev": otp if dev_env else None,
    }


async def _require_visit_practitioner_or_ops(
    request: Request,
    tid: UUID,
    ctx: AuthContext,
    assigned_practitioner_id: UUID | None,
) -> None:
    if set(ctx.roles) & _OPS_ROLES:
        return
    if assigned_practitioner_id is not None:
        try:
            prac = await _load_practitioner(request, tid, assigned_practitioner_id)
            if prac.user_id == ctx.user_id:
                return
        except HTTPException:
            pass
    raise HTTPException(
        status_code=403,
        detail="Only the assigned practitioner or ops staff may perform this action",
    )


@router.post("/visits/{visit_id}/checkin")
async def checkin_visit(
    visit_id: UUID,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    """Pre-slot / arrival safety check-in starting the 20-minute safety timer."""
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    v = await _load_visit(request, tid, visit_id)
    if v.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Visit not found")
    await _require_visit_practitioner_or_ops(request, v.tenant_id, ctx, v.assigned_practitioner_id)
    updated = seva.visits.mark_arrived(visit_id=visit_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_visit(session, v=updated)
            await session.commit()
    return {
        "id": str(updated.id),
        "status": updated.status.value,
        "safety_checkin_started_at": (
            updated.safety_checkin_started_at.isoformat()
            if updated.safety_checkin_started_at
            else None
        ),
    }


@router.post("/visits/{visit_id}/sos")
async def trigger_visit_silent_sos(
    visit_id: UUID,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    """Nurse silent safety SOS: persisted in PG16 and audited immediately."""
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    v = await _load_visit(request, tid, visit_id)
    if v.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Visit not found")
    await _require_visit_practitioner_or_ops(request, v.tenant_id, ctx, v.assigned_practitioner_id)
    updated = seva.visits.trigger_silent_sos(visit_id=visit_id, actor_user_id=ctx.user_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_visit(session, v=updated)
            await session.commit()
    return {
        "id": str(updated.id),
        "silent_sos_triggered_at": (
            updated.silent_sos_triggered_at.isoformat() if updated.silent_sos_triggered_at else None
        ),
        "status": "sos_dispatched",
    }


@router.post("/visits/{visit_id}/start")
async def start_visit(
    visit_id: UUID,
    body: StartVisitRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    v = await _load_visit(request, tid, visit_id)
    if v.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Visit not found")
    await _require_visit_practitioner_or_ops(request, v.tenant_id, ctx, v.assigned_practitioner_id)
    try:
        updated = seva.visits.start_visit_with_otp(
            visit_id=visit_id,
            patient_otp=body.patient_otp,
            sterile_kit_id=body.sterile_kit_id,
        )
    except ClinicalSafetyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_visit(session, v=updated)
            await session.commit()
    return {"id": str(updated.id), "status": updated.status.value}


@router.post("/visits/{visit_id}/biowaste")
async def upload_biowaste(
    visit_id: UUID,
    body: UploadBiowasteRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    v = await _load_visit(request, tid, visit_id)
    if v.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Visit not found")
    await _require_visit_practitioner_or_ops(request, v.tenant_id, ctx, v.assigned_practitioner_id)
    updated = seva.visits.upload_biowaste_photo(
        visit_id=visit_id, biowaste_photo_key=body.biowaste_photo_key
    )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_visit(session, v=updated)
            await session.commit()
    return {"id": str(updated.id), "biowaste_photo_key": updated.biowaste_photo_key}


@router.post("/visits/{visit_id}/complete")
async def complete_visit(
    visit_id: UUID,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    v = await _load_visit(request, tid, visit_id)
    if v.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Visit not found")
    await _require_visit_practitioner_or_ops(request, v.tenant_id, ctx, v.assigned_practitioner_id)
    if v.assigned_practitioner_id is not None:
        await _load_practitioner(request, v.tenant_id, v.assigned_practitioner_id)
    try:
        updated = seva.visits.complete_visit(visit_id=visit_id, actor_user_id=ctx.user_id)
    except ClinicalSafetyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_visit(session, v=updated)
            if updated.assigned_practitioner_id is not None:
                prac = seva.onboarding.get_practitioner(updated.assigned_practitioner_id)
                await request.app.state.seva_repo.upsert_practitioner(session, prac=prac)
            await session.commit()
    return {
        "id": str(updated.id),
        "status": updated.status.value,
        "payout_eligible": updated.payout_eligible,
        "payout_paise": updated.payout_paise,
    }


@router.post("/emergency-escalations", status_code=201)
async def trigger_emergency_escalation(
    body: EmergencyEscalationRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    """Trigger hexagonal Dual-Vendor Emergency Transport Escalation (ADR-007, ADR-009)."""
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    h = await _load_household(request, tid, body.household_id)
    if h.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Household not found")
    if h.payer_user_id != ctx.user_id and not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Not authorized for this household")
    esc, breach = await seva.escalate_to_external_transport(
        tenant_id=h.tenant_id,
        household_id=h.id,
        patient_name=body.patient_name,
        drop_address=body.drop_address,
        drop_lat=body.drop_lat,
        drop_lng=body.drop_lng,
        clinical_summary=body.clinical_summary,
        visit_id=body.visit_id,
    )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_emergency_escalation(session, esc=esc)
            if breach is not None:
                await request.app.state.seva_repo.insert_sla_breach_audit(session, breach=breach)
            await session.commit()
    return {
        "id": str(esc.id),
        "household_id": str(esc.household_id),
        "patient_name": esc.patient_name,
        "routing_mode": esc.routing_mode.value,
        "status": esc.status.value,
        "primary_vendor_code": esc.primary_vendor_code,
        "assigned_vendor_code": esc.assigned_vendor_code,
        "partner_dispatch_ref": esc.partner_dispatch_ref,
        "channel_used": esc.channel_used.value if esc.channel_used else None,
        "reported_eta_minutes": esc.reported_eta_minutes,
        "live_tracking_url": esc.live_tracking_url,
        "failover_triggered": esc.failover_triggered,
        "sla_breach_reason": esc.sla_breach_reason,
        "family_notified": esc.family_notified,
        "emergency_helplines": list(esc.emergency_helplines),
        "created_at": esc.created_at.isoformat(),
    }


@router.post("/emergency-escalations/{escalation_id}/tracking")
async def ingest_emergency_tracking(
    escalation_id: UUID,
    body: TrackingIngestRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    if not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Operations or admin role required")
    tid = _effective_tenant(ctx)
    try:
        updated = await _get_seva(request).emergency.ingest_live_tracking(
            escalation_id=escalation_id,
            tenant_id=tid,
            live_tracking_url=body.live_tracking_url,
            eta_minutes=body.eta_minutes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_repo.upsert_emergency_escalation(session, esc=updated)
            await session.commit()
    return {
        "id": str(updated.id),
        "live_tracking_url": updated.live_tracking_url,
        "reported_eta_minutes": updated.reported_eta_minutes,
    }


@router.get("/emergency-escalations")
async def list_emergency_escalations(request: Request, ctx: AuthDep) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    seva = _get_seva(request)
    all_escs = seva.emergency.list_escalations(tenant_id=tid)
    if not all_escs and request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            all_escs = tuple(
                await request.app.state.seva_repo.list_emergency_escalations(session, tenant_id=tid)
            )
    if not (set(ctx.roles) & _OPS_ROLES):
        allowed_hids = {h.id for h in seva._households.values() if h.payer_user_id == ctx.user_id}
        all_escs = tuple(e for e in all_escs if e.household_id in allowed_hids)
    return {
        "total": len(all_escs),
        "items": [
            {
                "id": str(e.id),
                "household_id": str(e.household_id),
                "patient_name": e.patient_name,
                "routing_mode": e.routing_mode.value,
                "status": e.status.value,
                "assigned_vendor_code": e.assigned_vendor_code,
                "reported_eta_minutes": e.reported_eta_minutes,
                "live_tracking_url": e.live_tracking_url,
                "failover_triggered": e.failover_triggered,
                "sla_breach_reason": e.sla_breach_reason,
                "emergency_helplines": list(e.emergency_helplines),
                "created_at": e.created_at.isoformat(),
            }
            for e in all_escs
        ],
    }


@router.get("/sla-breaches")
async def list_sla_breaches(request: Request, ctx: AuthDep) -> dict[str, object]:
    if not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Operations or admin role required")
    tid = _effective_tenant(ctx)
    breaches = _get_seva(request).emergency.list_sla_breaches(tenant_id=tid)
    return {
        "total": len(breaches),
        "items": [
            {
                "id": str(b.id),
                "escalation_id": str(b.escalation_id),
                "vendor_code": b.vendor_code,
                "breach_reason": b.breach_reason,
                "elapsed_seconds": b.elapsed_seconds,
                "reported_eta_minutes": b.reported_eta_minutes,
                "occurred_at": b.occurred_at.isoformat(),
            }
            for b in breaches
        ],
    }


@router.get("/visits/{visit_id}")
async def get_visit(visit_id: UUID, request: Request, ctx: AuthDep) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    v = await _load_visit(request, tid, visit_id)
    if v.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=404, detail="Visit not found")
    if not (set(ctx.roles) & _OPS_ROLES):
        h = await _load_household(request, v.tenant_id, v.household_id)
        is_payer = h.payer_user_id == ctx.user_id
        is_prac = False
        if not is_payer and v.assigned_practitioner_id is not None:
            try:
                prac = await _load_practitioner(request, v.tenant_id, v.assigned_practitioner_id)
                is_prac = prac.user_id == ctx.user_id
            except HTTPException:
                is_prac = False
        if not is_payer and not is_prac:
            raise HTTPException(status_code=403, detail="Not authorized to view this visit")
    return {
        "id": str(v.id),
        "service_code": v.service_code,
        "status": v.status.value,
        "payout_eligible": v.payout_eligible,
        "biowaste_photo_key": v.biowaste_photo_key,
        "silent_sos_triggered_at": (
            v.silent_sos_triggered_at.isoformat() if v.silent_sos_triggered_at else None
        ),
    }
