"""FastAPI router for Phase 2: Senior Home Safety Audit, Turnkey Retrofit & Career Ladder.

Hardened with:
- Full PG16 SELECT read-throughs (Worker #1 -> Worker #2 restart survival)
- Real ObjectStoragePort.put_object() byte persistence + presigned download URLs
- Strict household-owner / practitioner-owner anti-IDOR (HTTP 403)
- Server-derived retainer_month1_paise on ₹999 audit credit
- Verified payment_ref guard on approve_retrofit
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field

from app.modules.billing.schemas import format_inr
from app.modules.identity.router import require_auth
from app.modules.identity.schemas import AuthContext
from app.modules.seva.career_ladder import (
    AccreditationBody,
    SopModuleCode,
    UpskillingCreditError,
)
from app.modules.seva.home_audit import (
    AuditCreditError,
    HazardSeverity,
    HomeAuditHazardInput,
    HssatDomain,
    InvalidPhotoMagicBytesError,
    InvalidReportTokenError,
)
from app.modules.seva.phase2_service import (
    CaregiverCareerSummaryDTO,
    HomeSafetyAuditDTO,
    RetrofitOrderDTO,
    SevaPhase2Service,
)
from app.modules.seva.retrofit import (
    AnchorLoadTestProofRequiredError,
    RetrofitPackCode,
    RetrofitProofKind,
    RetrofitStateTransitionError,
)
from app.modules.seva.schemas import ShravanTier
from app.modules.seva.subscriptions import SHRAVAN_BASE_MONTHLY_PAISE

router = APIRouter(prefix="/v1/seva", tags=["seva-phase2"])

AuthDep = Annotated[AuthContext, Depends(require_auth)]
_OPS_ROLES = frozenset(
    {
        "master_admin",
        "institution_admin",
        "dispatcher",
        "fleet_manager",
        "care_coordinator",
        "platform_ops",
    }
)


def _get_phase2(request: Request) -> SevaPhase2Service:
    svc: SevaPhase2Service = request.app.state.seva_phase2_service
    return svc


def _effective_tenant(ctx: AuthContext) -> UUID:
    tid = ctx.acting_on_tenant or ctx.tenant_id
    if tid is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant context required")
    return tid


def _is_ops(ctx: AuthContext) -> bool:
    return bool(set(ctx.roles) & _OPS_ROLES)


def _require_ops(ctx: AuthContext) -> None:
    if not _is_ops(ctx):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Operations role required"
        )


async def _assert_household_access(request: Request, ctx: AuthContext, household_id: UUID) -> None:
    """Enforce household-owner anti-IDOR for non-ops users (HTTP 403)."""
    if _is_ops(ctx):
        return
    seva = request.app.state.seva_service
    household = seva._households.get(household_id)
    if household is None and request.app.state.settings.persistence_mode == "postgres":
        tid = _effective_tenant(ctx)
        async with request.app.state.session_factory() as session:
            household = await request.app.state.seva_repo.get_household(
                session, tenant_id=tid, household_id=household_id
            )
    if household is None or household.payer_user_id != ctx.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-household access denied",
        )


async def _assert_practitioner_access(
    request: Request, ctx: AuthContext, practitioner_id: UUID
) -> None:
    """Enforce practitioner-owner anti-IDOR for non-ops users (HTTP 403)."""
    if _is_ops(ctx):
        return
    seva = request.app.state.seva_service
    try:
        prac = seva.onboarding.get_practitioner(practitioner_id)
    except KeyError:
        prac = None
        if request.app.state.settings.persistence_mode == "postgres":
            tid = _effective_tenant(ctx)
            async with request.app.state.session_factory() as session:
                prac = await request.app.state.seva_repo.get_practitioner(
                    session, tenant_id=tid, practitioner_id=practitioner_id
                )
    if prac is None or prac.user_id != ctx.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-practitioner career access denied",
        )


async def _load_audit(request: Request, tid: UUID, audit_id: UUID) -> HomeSafetyAuditDTO:
    p2 = _get_phase2(request)
    try:
        return p2.get_audit(audit_id)
    except KeyError:
        if request.app.state.settings.persistence_mode == "postgres":
            async with request.app.state.session_factory() as session:
                dto = await request.app.state.seva_phase2_repo.get_home_audit(
                    session, tenant_id=tid, audit_id=audit_id
                )
            if dto is not None:
                p2.cache_audit(dto)
                return dto
        raise HTTPException(status_code=404, detail="Home safety audit not found") from None


async def _load_retrofit(request: Request, tid: UUID, order_id: UUID) -> RetrofitOrderDTO:
    p2 = _get_phase2(request)
    try:
        return p2.get_retrofit(order_id)
    except KeyError:
        if request.app.state.settings.persistence_mode == "postgres":
            async with request.app.state.session_factory() as session:
                dto = await request.app.state.seva_phase2_repo.get_retrofit_order(
                    session, tenant_id=tid, order_id=order_id
                )
            if dto is not None:
                p2.cache_retrofit(dto)
                return dto
        raise HTTPException(status_code=404, detail="Retrofit order not found") from None


async def _hydrate_career(request: Request, tid: UUID, practitioner_id: UUID) -> None:
    p2 = _get_phase2(request)
    if (
        request.app.state.settings.persistence_mode == "postgres"
        and practitioner_id not in p2._certs
    ):
        async with request.app.state.session_factory() as session:
            (
                certs,
                ledger,
                visits,
                forfeited,
            ) = await request.app.state.seva_phase2_repo.load_practitioner_career_state(
                session, tenant_id=tid, practitioner_id=practitioner_id
            )
            partners = await request.app.state.seva_phase2_repo.list_training_partners(
                session, tenant_id=tid
            )
        for tp in partners:
            p2.cache_training_partner(tp)
        p2.hydrate_practitioner_state(
            practitioner_id=practitioner_id,
            certs=certs,
            ledger=ledger,
            visits_count=visits,
            forfeited=forfeited,
        )


async def _serialize_audit(request: Request, audit: HomeSafetyAuditDTO) -> dict[str, object]:
    storage = request.app.state.storage_port
    photos_out: list[dict[str, object]] = []
    for p in audit.photos:
        presigned_url = await storage.create_presigned_download(
            p.storage_key, expires_in_seconds=900
        )
        photos_out.append(
            {
                "id": str(p.id),
                "hazard_id": str(p.hazard_id) if p.hazard_id else None,
                "domain": p.domain,
                "label": p.label,
                "storage_key": p.storage_key,
                "presigned_url": presigned_url,
                "content_type": p.content_type,
                "byte_size": p.byte_size,
                "sha256_hex": p.sha256_hex,
            }
        )
    return {
        "id": str(audit.id),
        "tenant_id": str(audit.tenant_id),
        "household_id": str(audit.household_id),
        "patient_id": str(audit.patient_id) if audit.patient_id else None,
        "audit_fee_paise": audit.audit_fee_paise,
        "audit_fee_inr": audit.audit_fee_inr,
        "steadi_score": audit.steadi_score,
        "steadi_risk_band": audit.steadi_risk_band.value,
        "hssat_domain_scores": audit.hssat_domain_scores,
        "safety_score": audit.safety_score,
        "red_hazard_count": audit.red_hazard_count,
        "amber_hazard_count": audit.amber_hazard_count,
        "green_domain_count": audit.green_domain_count,
        "retainer_credit_applied": audit.retainer_credit_applied,
        "retainer_credit_subscription_id": (
            str(audit.retainer_credit_subscription_id)
            if audit.retainer_credit_subscription_id
            else None
        ),
        "completed_at": audit.completed_at.isoformat(),
        "hazards": [
            {
                "id": str(h.id),
                "domain": h.domain.value,
                "room_label": h.room_label,
                "severity": h.severity.value,
                "hazard_code": h.hazard_code,
                "summary": h.summary,
                "recommended_fix": h.recommended_fix,
                "estimated_cost_paise": h.estimated_cost_paise,
                "estimated_cost_inr": format_inr(h.estimated_cost_paise),
                "requires_wall_anchor": h.requires_wall_anchor,
            }
            for h in audit.hazards
        ],
        "photos": photos_out,
    }


async def _serialize_retrofit(request: Request, order: RetrofitOrderDTO) -> dict[str, object]:
    storage = request.app.state.storage_port
    proofs_out: list[dict[str, object]] = []
    for p in order.proof_photos:
        presigned_url = await storage.create_presigned_download(
            p.storage_key, expires_in_seconds=900
        )
        proofs_out.append(
            {
                "id": str(p.id),
                "proof_kind": p.proof_kind.value,
                "storage_key": p.storage_key,
                "presigned_url": presigned_url,
                "content_type": p.content_type,
                "byte_size": p.byte_size,
                "caption": p.caption,
            }
        )
    return {
        "id": str(order.id),
        "tenant_id": str(order.tenant_id),
        "audit_id": str(order.audit_id),
        "household_id": str(order.household_id),
        "pack_code": order.pack_code.value,
        "status": order.status.value,
        "contains_wall_mounted_rails": order.contains_wall_mounted_rails,
        "subtotal_paise": order.subtotal_paise,
        "subtotal_inr": format_inr(order.subtotal_paise),
        "gst_paise": order.gst_paise,
        "gst_inr": format_inr(order.gst_paise),
        "total_paise": order.total_paise,
        "total_inr": order.total_inr,
        "partner_vendor_name": order.partner_vendor_name,
        "payment_ref": order.payment_ref,
        "line_items": [
            {
                "item_code": i.item_code,
                "label": i.label,
                "qty": i.qty,
                "unit_paise": i.unit_paise,
                "total_paise": i.total_paise,
                "total_inr": format_inr(i.total_paise),
                "requires_wall_anchor": i.requires_wall_anchor,
            }
            for i in order.line_items
        ],
        "proof_photos": proofs_out,
    }


def _serialize_career(summary: CaregiverCareerSummaryDTO) -> dict[str, object]:
    return {
        "practitioner_id": str(summary.practitioner_id),
        "current_tier": summary.current_tier.value,
        "pay_multiplier_bp": summary.pay_multiplier_bp,
        "verified_visits_count": summary.verified_visits_count,
        "dispatch_paused_cert_expiry": summary.dispatch_paused_cert_expiry,
        "off_platform_forfeited": summary.off_platform_forfeited,
        "active_modules": [m.value for m in summary.active_modules],
        "expired_modules": [m.value for m in summary.expired_modules],
        "next_tier": summary.next_tier.value if summary.next_tier else None,
        "visits_needed_for_next_tier": summary.visits_needed_for_next_tier,
        "missing_modules_for_next_tier": [m.value for m in summary.missing_modules_for_next_tier],
        "upskilling_credit_balance_paise": summary.upskilling_credit_balance_paise,
        "upskilling_credit_balance_inr": summary.upskilling_credit_balance_inr,
        "certifications": [
            {
                "id": str(c.id),
                "training_partner_id": str(c.training_partner_id),
                "module_code": c.module_code.value,
                "certificate_number": c.certificate_number,
                "issued_at": c.issued_at.isoformat(),
                "expires_at": c.expires_at.isoformat(),
                "verified": c.verified,
            }
            for c in summary.certifications
        ],
        "ledger": [
            {
                "id": str(e.id),
                "entry_kind": e.entry_kind.value,
                "amount_paise": e.amount_paise,
                "amount_inr": format_inr(abs(e.amount_paise)),
                "training_partner_id": (
                    str(e.training_partner_id) if e.training_partner_id else None
                ),
                "reference_id": e.reference_id,
                "note": e.note,
                "created_at": e.created_at.isoformat(),
            }
            for e in summary.ledger
        ],
    }


# ── Schemas ──────────────────────────────────────────────────────────────────


class HazardItemRequest(BaseModel):
    domain: HssatDomain
    room_label: str = Field(..., min_length=2, max_length=120)
    severity: HazardSeverity
    hazard_code: str = Field(..., min_length=2, max_length=64)
    summary: str = Field(..., min_length=3, max_length=300)
    recommended_fix: str = Field(..., min_length=3, max_length=300)
    estimated_cost_paise: int = Field(default=0, ge=0)
    requires_wall_anchor: bool = False


class CreateHomeAuditRequest(BaseModel):
    household_id: UUID
    patient_id: UUID | None = None
    steadi_answers: dict[str, bool]
    hazards: list[HazardItemRequest] = Field(default_factory=list)


class ShareTokenRequest(BaseModel):
    ttl_seconds: int = Field(default=7 * 24 * 3600, ge=60, le=7 * 24 * 3600)


class ApplyRetainerCreditRequest(BaseModel):
    subscription_id: UUID
    plan_tier: ShravanTier = ShravanTier.GOLD
    is_couple: bool = False


class CreateRetrofitRequest(BaseModel):
    audit_id: UUID
    pack_code: RetrofitPackCode


class ApproveRetrofitRequest(BaseModel):
    payment_ref: str = Field(..., min_length=3, max_length=128)


class DispatchRetrofitRequest(BaseModel):
    partner_vendor_name: str = Field(..., min_length=2, max_length=160)


class RegisterTrainingPartnerRequest(BaseModel):
    partner_name: str = Field(..., min_length=2, max_length=160)
    accreditation_body: AccreditationBody
    accreditation_code: str = Field(..., min_length=2, max_length=64)
    city: str = Field(..., min_length=2, max_length=80)


class AddCertificationRequest(BaseModel):
    training_partner_id: UUID
    module_code: SopModuleCode
    certificate_number: str = Field(..., min_length=3, max_length=80)
    issued_at: datetime
    expires_at: datetime


class AccrueVisitCreditRequest(BaseModel):
    visit_id: UUID


class RedeemCreditsRequest(BaseModel):
    training_partner_id: UUID | None = None
    amount_paise: int = Field(..., gt=0)
    enrollment_ref: str = Field(..., min_length=2, max_length=120)


class ForfeitOffPlatformRequest(BaseModel):
    incident_ref: str = Field(..., min_length=2, max_length=120)


# ── 1. Home Safety Audit Endpoints ───────────────────────────────────────────


@router.post("/home-audits", status_code=status.HTTP_201_CREATED)
async def create_home_audit(
    body: CreateHomeAuditRequest, request: Request, ctx: AuthDep
) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    p2 = _get_phase2(request)
    hazards = tuple(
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
        for h in body.hazards
    )
    try:
        audit = p2.create_home_audit(
            tenant_id=tid,
            household_id=body.household_id,
            patient_id=body.patient_id,
            auditor_user_id=ctx.user_id,
            steadi_answers=body.steadi_answers,
            hazards=hazards,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_home_audit(session, audit=audit)
            await session.commit()
    return await _serialize_audit(request, audit)


@router.get("/home-audits")
async def list_home_audits(
    request: Request, ctx: AuthDep, limit: int = 50, offset: int = 0
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    p2 = _get_phase2(request)
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    audits = p2.list_audits(tenant_id=tid)
    if not audits and request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            audits = await request.app.state.seva_phase2_repo.list_home_audits(
                session, tenant_id=tid, limit=safe_limit, offset=safe_offset
            )
        for a in audits:
            p2.cache_audit(a)
    if not _is_ops(ctx):
        seva = request.app.state.seva_service
        allowed_hids = {h.id for h in seva._households.values() if h.payer_user_id == ctx.user_id}
        audits = [a for a in audits if a.household_id in allowed_hids]
    ordered = sorted(
        audits,
        key=lambda a: (
            0 if a.steadi_risk_band.value == "HIGH_FALL_RISK" else 1,
            -a.red_hazard_count,
        ),
    )
    page = ordered[safe_offset : safe_offset + safe_limit]
    return {
        "total": len(ordered),
        "limit": safe_limit,
        "offset": safe_offset,
        "items": [await _serialize_audit(request, a) for a in page],
    }


@router.get("/home-audits/report/{token}")
async def get_public_nri_report(token: str, request: Request) -> dict[str, object]:
    """Public DPDP-safe NRI Home Readiness Report verified strictly via HMAC-SHA256 token."""
    p2 = _get_phase2(request)
    try:
        claims = p2.verify_report_share_token(token)
    except InvalidReportTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from None

    audit = await _load_audit(request, claims.tenant_id, claims.audit_id)
    if audit.tenant_id != claims.tenant_id or audit.household_id != claims.household_id:
        raise HTTPException(status_code=403, detail="Report token scope mismatch")

    retrofits = [o for o in p2.list_retrofits(tenant_id=audit.tenant_id) if o.audit_id == audit.id]
    if not retrofits and request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            all_r = await request.app.state.seva_phase2_repo.list_retrofit_orders(
                session, tenant_id=audit.tenant_id
            )
        retrofits = [o for o in all_r if o.audit_id == audit.id]
    return {
        "report": await _serialize_audit(request, audit),
        "retrofits": [await _serialize_retrofit(request, o) for o in retrofits],
        "token_expires_at": claims.expires_at.isoformat(),
    }


@router.get("/home-audits/{audit_id}")
async def get_home_audit(audit_id: UUID, request: Request, ctx: AuthDep) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    audit = await _load_audit(request, tid, audit_id)
    if audit.tenant_id != tid:
        raise HTTPException(status_code=403, detail="Cross-tenant home audit access denied")
    await _assert_household_access(request, ctx, audit.household_id)
    return await _serialize_audit(request, audit)


@router.post("/home-audits/{audit_id}/photos", status_code=status.HTTP_201_CREATED)
async def upload_home_audit_photo(
    audit_id: UUID,
    request: Request,
    ctx: AuthDep,
    domain: Annotated[str, Form()],
    label: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    hazard_id: Annotated[UUID | None, Form()] = None,
) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    await _load_audit(request, tid, audit_id)
    p2 = _get_phase2(request)
    raw = await file.read()
    try:
        _, photo = p2.attach_audit_photo(
            audit_id=audit_id,
            tenant_id=tid,
            uploaded_by=ctx.user_id,
            domain=domain,
            label=label,
            raw_bytes=raw,
            original_filename=file.filename or "",
            hazard_id=hazard_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except InvalidPhotoMagicBytesError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from None

    storage = request.app.state.storage_port
    await storage.put_object(photo.storage_key, raw, photo.content_type)
    presigned_url = await storage.create_presigned_download(
        photo.storage_key, expires_in_seconds=900
    )

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_audit_photo(
                session, tenant_id=tid, photo=photo
            )
            await session.commit()
    return {
        "id": str(photo.id),
        "storage_key": photo.storage_key,
        "presigned_url": presigned_url,
        "content_type": photo.content_type,
        "byte_size": photo.byte_size,
        "sha256_hex": photo.sha256_hex,
    }


@router.post("/home-audits/{audit_id}/share-token")
async def create_nri_share_token(
    audit_id: UUID, body: ShareTokenRequest, request: Request, ctx: AuthDep
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    audit = await _load_audit(request, tid, audit_id)
    if audit.tenant_id != tid:
        raise HTTPException(status_code=403, detail="Cross-tenant home audit access denied")
    await _assert_household_access(request, ctx, audit.household_id)
    token, expires_at = _get_phase2(request).issue_report_share_token(
        audit_id=audit_id, tenant_id=tid, ttl_seconds=body.ttl_seconds
    )
    return {
        "audit_id": str(audit_id),
        "share_token": token,
        "expires_at": expires_at.isoformat(),
    }


@router.post("/home-audits/{audit_id}/apply-retainer-credit")
async def apply_audit_retainer_credit(
    audit_id: UUID, body: ApplyRetainerCreditRequest, request: Request, ctx: AuthDep
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    audit = await _load_audit(request, tid, audit_id)
    if audit.tenant_id != tid:
        raise HTTPException(status_code=403, detail="Cross-tenant home audit access denied")
    await _assert_household_access(request, ctx, audit.household_id)

    # Server-derived retainer price (never trust client-supplied money amounts!)
    seva = request.app.state.seva_service
    sub = seva.subscriptions._subs.get(body.subscription_id)
    if sub is not None and sub.tenant_id == tid:
        server_month1_paise = sub.base_monthly_paise
    else:
        server_month1_paise = SHRAVAN_BASE_MONTHLY_PAISE[(body.plan_tier, body.is_couple)]

    try:
        updated_audit, credit_paise, net_paise = _get_phase2(request).redeem_audit_retainer_credit(
            audit_id=audit_id,
            tenant_id=tid,
            subscription_id=body.subscription_id,
            retainer_month1_paise=server_month1_paise,
        )
    except AuditCreditError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_retainer_credit(
                session,
                tenant_id=tid,
                audit_id=updated_audit.id,
                subscription_id=body.subscription_id,
                credit_paise=credit_paise,
            )
            await session.commit()
    return {
        "audit_id": str(updated_audit.id),
        "subscription_id": str(body.subscription_id),
        "server_month1_paise": server_month1_paise,
        "credit_paise": credit_paise,
        "credit_inr": format_inr(credit_paise),
        "net_month1_paise": net_paise,
        "net_month1_inr": format_inr(net_paise),
    }


# ── 2. Turnkey Retrofit Endpoints ────────────────────────────────────────────


@router.post("/retrofits", status_code=status.HTTP_201_CREATED)
async def create_retrofit(
    body: CreateRetrofitRequest, request: Request, ctx: AuthDep
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    audit = await _load_audit(request, tid, body.audit_id)
    if audit.tenant_id != tid:
        raise HTTPException(status_code=403, detail="Cross-tenant home audit access denied")
    await _assert_household_access(request, ctx, audit.household_id)
    try:
        order = _get_phase2(request).create_retrofit_order(
            tenant_id=tid, audit_id=body.audit_id, pack_code=body.pack_code
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.upsert_retrofit_order(session, order=order)
            await session.commit()
    return await _serialize_retrofit(request, order)


@router.get("/retrofits")
async def list_retrofits(request: Request, ctx: AuthDep) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    p2 = _get_phase2(request)
    orders = p2.list_retrofits(tenant_id=tid)
    if not orders and request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            orders = await request.app.state.seva_phase2_repo.list_retrofit_orders(
                session, tenant_id=tid
            )
        for o in orders:
            p2.cache_retrofit(o)
    if not _is_ops(ctx):
        seva = request.app.state.seva_service
        allowed_hids = {h.id for h in seva._households.values() if h.payer_user_id == ctx.user_id}
        orders = [o for o in orders if o.household_id in allowed_hids]
    return {"items": [await _serialize_retrofit(request, o) for o in orders]}


@router.post("/retrofits/{order_id}/approve")
async def approve_retrofit(
    order_id: UUID, body: ApproveRetrofitRequest, request: Request, ctx: AuthDep
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    existing = await _load_retrofit(request, tid, order_id)
    if existing.tenant_id != tid:
        raise HTTPException(status_code=403, detail="Cross-tenant retrofit access denied")
    await _assert_household_access(request, ctx, existing.household_id)
    if request.app.state.settings.adapter_mode == "real" and not body.payment_ref.startswith(
        "pay_"
    ):
        raise HTTPException(
            status_code=422,
            detail="Verified Razorpay payment reference (pay_*) required in production",
        )
    try:
        order = _get_phase2(request).approve_retrofit(
            order_id=order_id, tenant_id=tid, payment_ref=body.payment_ref
        )
    except RetrofitStateTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.upsert_retrofit_order(session, order=order)
            await session.commit()
    return await _serialize_retrofit(request, order)


@router.post("/retrofits/{order_id}/dispatch")
async def dispatch_retrofit(
    order_id: UUID, body: DispatchRetrofitRequest, request: Request, ctx: AuthDep
) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    await _load_retrofit(request, tid, order_id)
    try:
        order = _get_phase2(request).dispatch_retrofit(
            order_id=order_id, tenant_id=tid, partner_vendor_name=body.partner_vendor_name
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except RetrofitStateTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.upsert_retrofit_order(session, order=order)
            await session.commit()
    return await _serialize_retrofit(request, order)


@router.post("/retrofits/{order_id}/proof-photos", status_code=status.HTTP_201_CREATED)
async def upload_retrofit_proof(
    order_id: UUID,
    request: Request,
    ctx: AuthDep,
    proof_kind: Annotated[RetrofitProofKind, Form()],
    caption: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    await _load_retrofit(request, tid, order_id)
    raw = await file.read()
    try:
        _, proof = _get_phase2(request).attach_retrofit_proof(
            order_id=order_id,
            tenant_id=tid,
            uploaded_by=ctx.user_id,
            proof_kind=proof_kind,
            caption=caption,
            raw_bytes=raw,
            original_filename=file.filename or "",
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except InvalidPhotoMagicBytesError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from None

    storage = request.app.state.storage_port
    await storage.put_object(proof.storage_key, raw, proof.content_type)
    presigned_url = await storage.create_presigned_download(
        proof.storage_key, expires_in_seconds=900
    )

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_retrofit_proof(
                session, tenant_id=tid, proof=proof
            )
            await session.commit()
    return {
        "id": str(proof.id),
        "proof_kind": proof.proof_kind.value,
        "storage_key": proof.storage_key,
        "presigned_url": presigned_url,
        "content_type": proof.content_type,
        "byte_size": proof.byte_size,
    }


@router.post("/retrofits/{order_id}/complete")
async def complete_retrofit(order_id: UUID, request: Request, ctx: AuthDep) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    await _load_retrofit(request, tid, order_id)
    try:
        order = _get_phase2(request).complete_retrofit(order_id=order_id, tenant_id=tid)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except AnchorLoadTestProofRequiredError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": exc.code, "message": str(exc)},
        ) from None
    except RetrofitStateTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.upsert_retrofit_order(session, order=order)
            await session.commit()
    return await _serialize_retrofit(request, order)


# ── 3. Caregiver Career Ladder & Partner Academy Endpoints ───────────────────


@router.post("/career/partners", status_code=status.HTTP_201_CREATED)
async def register_training_partner(
    body: RegisterTrainingPartnerRequest, request: Request, ctx: AuthDep
) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    partner = _get_phase2(request).register_training_partner(
        tenant_id=tid,
        partner_name=body.partner_name,
        accreditation_body=body.accreditation_body,
        accreditation_code=body.accreditation_code,
        city=body.city,
    )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_training_partner(
                session, partner=partner
            )
            await session.commit()
    return {
        "id": str(partner.id),
        "partner_name": partner.partner_name,
        "accreditation_body": partner.accreditation_body.value,
        "accreditation_code": partner.accreditation_code,
        "city": partner.city,
        "active": partner.active,
    }


@router.get("/career/partners")
async def list_training_partners(request: Request, ctx: AuthDep) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    p2 = _get_phase2(request)
    partners = p2.list_training_partners(tenant_id=tid)
    if not partners and request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            partners = await request.app.state.seva_phase2_repo.list_training_partners(
                session, tenant_id=tid
            )
        for p in partners:
            p2.cache_training_partner(p)
    return {
        "items": [
            {
                "id": str(p.id),
                "partner_name": p.partner_name,
                "accreditation_body": p.accreditation_body.value,
                "accreditation_code": p.accreditation_code,
                "city": p.city,
                "active": p.active,
            }
            for p in partners
        ]
    }


@router.post(
    "/career/practitioners/{practitioner_id}/certifications",
    status_code=status.HTTP_201_CREATED,
)
async def add_practitioner_certification(
    practitioner_id: UUID,
    body: AddCertificationRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    await _hydrate_career(request, tid, practitioner_id)
    p2 = _get_phase2(request)
    try:
        cert = p2.add_certification(
            tenant_id=tid,
            practitioner_id=practitioner_id,
            training_partner_id=body.training_partner_id,
            module_code=body.module_code,
            certificate_number=body.certificate_number,
            issued_at=body.issued_at,
            expires_at=body.expires_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    summary = p2.evaluate_practitioner(tenant_id=tid, practitioner_id=practitioner_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_certification(session, cert=cert)
            await request.app.state.seva_phase2_repo.upsert_career_profile(session, summary=summary)
            await session.commit()
    return _serialize_career(summary)


@router.post("/career/practitioners/{practitioner_id}/credits/accrue")
async def accrue_practitioner_credit(
    practitioner_id: UUID,
    body: AccrueVisitCreditRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    await _hydrate_career(request, tid, practitioner_id)
    p2 = _get_phase2(request)
    try:
        entry = p2.accrue_visit_credit(
            tenant_id=tid, practitioner_id=practitioner_id, visit_id=body.visit_id
        )
    except UpskillingCreditError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None

    summary = p2.evaluate_practitioner(tenant_id=tid, practitioner_id=practitioner_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_upskilling_ledger_entry(
                session, entry=entry
            )
            await request.app.state.seva_phase2_repo.upsert_career_profile(session, summary=summary)
            await session.commit()
    return _serialize_career(summary)


@router.post("/career/practitioners/{practitioner_id}/credits/redeem")
async def redeem_practitioner_credits(
    practitioner_id: UUID,
    body: RedeemCreditsRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    await _assert_practitioner_access(request, ctx, practitioner_id)
    await _hydrate_career(request, tid, practitioner_id)
    p2 = _get_phase2(request)
    try:
        entry = p2.redeem_upskilling_credits(
            tenant_id=tid,
            practitioner_id=practitioner_id,
            training_partner_id=body.training_partner_id,
            amount_paise=body.amount_paise,
            enrollment_ref=body.enrollment_ref,
        )
    except UpskillingCreditError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    summary = p2.evaluate_practitioner(tenant_id=tid, practitioner_id=practitioner_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_upskilling_ledger_entry(
                session, entry=entry
            )
            await session.commit()
    return _serialize_career(summary)


@router.post("/career/practitioners/{practitioner_id}/forfeit")
async def forfeit_practitioner_off_platform(
    practitioner_id: UUID,
    body: ForfeitOffPlatformRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    await _hydrate_career(request, tid, practitioner_id)
    p2 = _get_phase2(request)
    entry = p2.forfeit_off_platform(
        tenant_id=tid, practitioner_id=practitioner_id, incident_ref=body.incident_ref
    )
    summary = p2.evaluate_practitioner(tenant_id=tid, practitioner_id=practitioner_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.seva_phase2_repo.insert_upskilling_ledger_entry(
                session, entry=entry
            )
            await request.app.state.seva_phase2_repo.upsert_career_profile(session, summary=summary)
            await session.commit()
    return _serialize_career(summary)


@router.get("/career/exceptions")
async def list_career_exceptions(request: Request, ctx: AuthDep) -> dict[str, object]:
    """Exception-first queue of clinicians with expired/expiring certs or forfeitures."""
    from datetime import UTC, datetime, timedelta

    _require_ops(ctx)
    tid = _effective_tenant(ctx)
    p2 = _get_phase2(request)
    now = datetime.now(tz=UTC)
    horizon = now + timedelta(days=30)
    prac_ids: set[UUID] = set()
    if request.app.state.settings.persistence_mode == "postgres":
        p2_repo = request.app.state.seva_phase2_repo
        async with request.app.state.session_factory() as session:
            pg_ids = await p2_repo.list_career_exception_practitioner_ids(
                session, tenant_id=tid, horizon=horizon
            )
        for pid in pg_ids:
            await _hydrate_career(request, tid, pid)
            prac_ids.add(pid)
    for pid, certs in p2._certs.items():
        if any(c.tenant_id == tid for c in certs):
            prac_ids.add(pid)
    for pid, entries in p2._ledger.items():
        if any(e.tenant_id == tid for e in entries):
            prac_ids.add(pid)
    exceptions: list[dict[str, object]] = []
    for pid in sorted(prac_ids, key=str):
        summary = p2.evaluate_practitioner(tenant_id=tid, practitioner_id=pid, now=now)
        expiring_soon = [
            c.module_code.value
            for c in p2._certs.get(pid, [])
            if c.tenant_id == tid and now < c.expires_at <= horizon
        ]
        forfeited_count = sum(
            1
            for e in p2._ledger.get(pid, [])
            if e.tenant_id == tid and e.entry_kind.value == "OFF_PLATFORM_FORFEITURE"
        )
        if summary.dispatch_paused_cert_expiry or expiring_soon or forfeited_count > 0:
            exceptions.append(
                {
                    "practitioner_id": str(pid),
                    "current_tier": summary.current_tier.value,
                    "dispatch_paused_cert_expiry": summary.dispatch_paused_cert_expiry,
                    "expired_modules": [m.value for m in summary.expired_modules],
                    "expiring_soon_modules": expiring_soon,
                    "forfeited_count": forfeited_count,
                    "upskilling_credit_balance_inr": summary.upskilling_credit_balance_inr,
                }
            )
    exceptions.sort(
        key=lambda x: (
            0 if x["dispatch_paused_cert_expiry"] else 1,
            -int(x["forfeited_count"]),
        )
    )
    return {"total": len(exceptions), "items": exceptions}


@router.get("/career/practitioners/{practitioner_id}")
async def get_practitioner_career(
    practitioner_id: UUID, request: Request, ctx: AuthDep
) -> dict[str, object]:
    tid = _effective_tenant(ctx)
    await _assert_practitioner_access(request, ctx, practitioner_id)
    await _hydrate_career(request, tid, practitioner_id)
    summary = _get_phase2(request).evaluate_practitioner(
        tenant_id=tid, practitioner_id=practitioner_id
    )
    return _serialize_career(summary)
