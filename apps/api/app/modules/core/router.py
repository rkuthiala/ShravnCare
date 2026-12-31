"""Core tenancy FastAPI router (/v1/core)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.modules.core.beneficiaries import (
    InstitutionalPricingService,
    InstitutionPricingMode,
)
from app.modules.core.documents import DocumentService
from app.modules.core.expansion import ExpansionService, OperatorReferralStatus
from app.modules.core.org_groups import OrgGroupService
from app.modules.core.schemas import TenantKind
from app.modules.core.service import CoreService

router = APIRouter(prefix="/v1/core", tags=["core"])
growth_router = APIRouter(prefix="/v1/growth", tags=["growth"])

_GROWTH_SALES_ROLES = frozenset({"sales_executive", "master_admin"})


class AutoOutreachToggleRequest(BaseModel):
    enabled: bool
    audit_note: str = Field(min_length=5, max_length=300)


class AutoOutreachConfigResponse(BaseModel):
    auto_outreach_enabled: bool


class UnservicedDemandRequest(BaseModel):
    vertical_code: str = Field(default="seva")
    service_pillar: str | None = None
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    city: str = Field(min_length=1, max_length=120)
    pincode: str = Field(min_length=3, max_length=16)


class UnservicedDemandResponse(BaseModel):
    event_id: str
    vertical_code: str
    city: str
    pincode: str
    message_en: str
    message_hi: str
    emergency_helplines: list[str]


class OperatorReferralRequest(BaseModel):
    operator_name: str = Field(min_length=1, max_length=200)
    operator_phone: str = Field(min_length=8, max_length=24)
    city: str = Field(min_length=1, max_length=120)
    pincode: str = Field(min_length=3, max_length=16)
    vertical_code: str = Field(default="seva")
    notes: str | None = Field(default=None, max_length=500)


class OperatorReferralResponse(BaseModel):
    id: str
    vertical_code: str
    operator_name: str
    operator_phone: str
    city: str
    pincode: str
    referral_count: int
    status: str
    outreach_queued: bool
    suppression_reason: str | None


class OutreachOptOutRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=24)
    reason: str | None = Field(default="STOP", max_length=200)


class OutreachOptOutResponse(BaseModel):
    id: str
    phone: str
    reason: str | None
    opted_out_at: str


class UpdateReferralStatusRequest(BaseModel):
    status: OperatorReferralStatus


class UpdateReferralStatusResponse(BaseModel):
    id: str
    status: str
    updated_at: str


def _get_expansion_service(request: Request) -> ExpansionService:
    svc: ExpansionService = request.app.state.expansion_service
    return svc


class CreateTenantRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: TenantKind
    region_code: str = Field(default="tricity", min_length=2, max_length=32)


class VerticalEntitlementRequest(BaseModel):
    vertical_code: str
    is_enabled: bool


class TrialOverrideRequest(BaseModel):
    trial_days_override: int | None = Field(default=None, ge=0)


class PresignDocRequest(BaseModel):
    category: str
    filename: str
    content_type: str


def _get_core_service(request: Request) -> CoreService:
    svc: CoreService = request.app.state.core_service
    return svc


def _get_doc_service(request: Request) -> DocumentService:
    svc: DocumentService = request.app.state.document_service
    return svc


@router.get("/tenants")
async def list_tenants(
    request: Request, limit: int = 50, offset: int = 0
) -> dict[str, object]:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or "master_admin" not in auth.roles:
        raise HTTPException(status_code=403, detail="master_admin role required")
    tenants = list(_get_core_service(request)._tenants.values())
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    page = tenants[safe_offset : safe_offset + safe_limit]
    return {
        "total": len(tenants),
        "limit": safe_limit,
        "offset": safe_offset,
        "items": [
            {
                "id": str(t.id),
                "name": t.name,
                "kind": t.kind.value,
                "status": t.status.value,
                "region_code": t.region_code,
                "trial_days_override": t.trial_days_override,
            }
            for t in page
        ],
    }


@router.post("/tenants")
async def create_tenant(body: CreateTenantRequest, request: Request) -> dict[str, str | int | None]:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or "master_admin" not in auth.roles:
        raise HTTPException(status_code=403, detail="master_admin role required")
    tenant = _get_core_service(request).create_tenant(
        name=body.name,
        kind=body.kind,
        region_code=body.region_code,
        actor_user_id=auth.user_id,
        actor_role="master_admin",
    )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.core_repo.upsert_tenant(session, tenant=tenant)
            await session.commit()
    return {
        "id": str(tenant.id),
        "name": tenant.name,
        "kind": tenant.kind.value,
        "status": tenant.status.value,
        "region_code": tenant.region_code,
        "trial_days_override": tenant.trial_days_override,
    }


@router.patch("/tenants/{tenant_id}/verticals")
async def set_vertical_entitlement(
    tenant_id: UUID,
    body: VerticalEntitlementRequest,
    request: Request,
) -> dict[str, str | bool]:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or "master_admin" not in auth.roles:
        raise HTTPException(status_code=403, detail="master_admin role required")
    try:
        ent = _get_core_service(request).set_vertical_entitlement(
            tenant_id=tenant_id,
            vertical_code=body.vertical_code,
            is_enabled=body.is_enabled,
            actor_user_id=auth.user_id,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.core_repo.upsert_vertical_entitlement(
                session,
                tenant_id=tenant_id,
                vertical_code=ent.vertical_code,
                is_enabled=ent.is_enabled,
            )
            await session.commit()
    return {
        "tenant_id": str(ent.tenant_id),
        "vertical_code": ent.vertical_code,
        "is_enabled": ent.is_enabled,
    }


@router.patch("/tenants/{tenant_id}/trial-override")
async def set_trial_override(
    tenant_id: UUID,
    body: TrialOverrideRequest,
    request: Request,
) -> dict[str, str | int | None]:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or "master_admin" not in auth.roles:
        raise HTTPException(status_code=403, detail="master_admin role required")
    try:
        tenant = _get_core_service(request).set_trial_days_override(
            tenant_id=tenant_id,
            trial_days_override=body.trial_days_override,
            actor_user_id=auth.user_id,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        import json

        async with request.app.state.session_factory() as session:
            await request.app.state.core_repo.set_system_config_value(
                session,
                key=f"tenant_trial_override:{tenant_id}",
                value=json.dumps(tenant.trial_days_override),
                description="Per-tenant trial days override",
                updated_by=auth.user_id,
            )
            await session.commit()
    return {
        "tenant_id": str(tenant.id),
        "trial_days_override": tenant.trial_days_override,
    }


@router.post("/documents/presign")
async def presign_document(body: PresignDocRequest, request: Request) -> dict[str, str | int]:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or auth.tenant_id is None:
        raise HTTPException(status_code=401, detail="Authenticated tenant context required")
    try:
        upload = await _get_doc_service(request).request_upload_url(
            tenant_id=auth.tenant_id,
            category=body.category,
            filename=body.filename,
            content_type=body.content_type,
        )
    except ValueError as exc:
        msg = str(exc)
        if "Unsupported" in msg and "content_type" in msg:
            raise HTTPException(status_code=415, detail=msg) from exc
        raise HTTPException(status_code=422, detail=msg) from exc
    return {
        "object_key": upload.object_key,
        "upload_url": upload.upload_url,
        "expires_in_seconds": upload.expires_in_seconds,
    }


@router.get("/platform-config/auto-outreach", response_model=AutoOutreachConfigResponse)
async def get_auto_outreach_config(request: Request) -> AutoOutreachConfigResponse:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or "master_admin" not in auth.roles:
        raise HTTPException(status_code=403, detail="master_admin role required")
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            enabled = await request.app.state.core_repo.get_system_config_bool(
                session, key="auto_outreach_enabled", default=False
            )
        return AutoOutreachConfigResponse(auto_outreach_enabled=enabled)
    return AutoOutreachConfigResponse(
        auto_outreach_enabled=_get_expansion_service(request).auto_outreach_enabled
    )


@router.patch("/platform-config/auto-outreach", response_model=AutoOutreachConfigResponse)
async def toggle_auto_outreach(
    body: AutoOutreachToggleRequest,
    request: Request,
) -> AutoOutreachConfigResponse:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or "master_admin" not in auth.roles:
        raise HTTPException(status_code=403, detail="master_admin role required")
    try:
        enabled = _get_expansion_service(request).set_auto_outreach_enabled(
            enabled=body.enabled,
            actor_user_id=auth.user_id,
            audit_note=body.audit_note,
            tenant_id=auth.tenant_id,
        )
    except ValueError as exc:
        msg = str(exc)
        if "Unsupported" in msg and "content_type" in msg:
            raise HTTPException(status_code=415, detail=msg) from exc
        raise HTTPException(status_code=422, detail=msg) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.core_repo.set_system_config_value(
                session,
                key="auto_outreach_enabled",
                value="true" if enabled else "false",
                description="Master switch for automated operator outreach",
                updated_by=auth.user_id,
            )
            await session.commit()
    return AutoOutreachConfigResponse(auto_outreach_enabled=enabled)


@growth_router.post("/unserviced-demand", response_model=UnservicedDemandResponse)
async def log_unserviced_demand(
    body: UnservicedDemandRequest,
    request: Request,
) -> UnservicedDemandResponse:
    auth = getattr(request.state, "auth_context", None)
    try:
        result = _get_expansion_service(request).record_unserviced_demand(
            vertical_code=body.vertical_code,
            service_pillar=body.service_pillar,
            lat=body.lat,
            lng=body.lng,
            city=body.city,
            pincode=body.pincode,
            user_id=auth.user_id if auth is not None else None,
        )
    except ValueError as exc:
        msg = str(exc)
        if "Unsupported" in msg and "content_type" in msg:
            raise HTTPException(status_code=415, detail=msg) from exc
        raise HTTPException(status_code=422, detail=msg) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.core_repo.insert_unserviced_demand(
                session,
                event_id=result.event.id,
                vertical_code=result.event.vertical_code,
                service_pillar=result.event.service_pillar,
                lat=result.event.lat,
                lng=result.event.lng,
                city=result.event.city,
                pincode=result.event.pincode,
                user_id=None,
            )
            await session.commit()
    return UnservicedDemandResponse(
        event_id=str(result.event.id),
        vertical_code=result.event.vertical_code,
        city=result.event.city,
        pincode=result.event.pincode,
        message_en=result.message_en,
        message_hi=result.message_hi,
        emergency_helplines=list(result.emergency_helplines),
    )


@growth_router.post("/operator-referrals", response_model=OperatorReferralResponse)
async def submit_operator_referral(
    body: OperatorReferralRequest,
    request: Request,
) -> OperatorReferralResponse:
    auth = getattr(request.state, "auth_context", None)
    try:
        result = _get_expansion_service(request).submit_operator_referral(
            operator_name=body.operator_name,
            operator_phone=body.operator_phone,
            city=body.city,
            pincode=body.pincode,
            vertical_code=body.vertical_code,
            notes=body.notes,
            recommended_by_user_id=auth.user_id if auth is not None else None,
        )
    except ValueError as exc:
        msg = str(exc)
        if "Unsupported" in msg and "content_type" in msg:
            raise HTTPException(status_code=415, detail=msg) from exc
        raise HTTPException(status_code=422, detail=msg) from exc
    ref = result.referral
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            ref = await request.app.state.core_repo.upsert_operator_referral(
                session,
                vertical_code=ref.vertical_code,
                operator_name=ref.operator_name,
                operator_phone=ref.operator_phone,
                city=ref.city,
                pincode=ref.pincode,
                notes=ref.notes,
                recommended_by_user_id=None,
            )
            await session.commit()
    is_privileged = auth is not None and bool(set(auth.roles) & _GROWTH_SALES_ROLES)
    return OperatorReferralResponse(
        id=str(ref.id),
        vertical_code=ref.vertical_code,
        operator_name=ref.operator_name if is_privileged else body.operator_name.strip(),
        operator_phone=ref.operator_phone,
        city=ref.city if is_privileged else body.city.strip(),
        pincode=ref.pincode if is_privileged else body.pincode.strip(),
        referral_count=ref.referral_count if is_privileged else 1,
        status=ref.status.value if is_privileged else "RECEIVED",
        outreach_queued=result.outreach_queued if is_privileged else False,
        suppression_reason=result.suppression_reason if is_privileged else None,
    )


@growth_router.post("/outreach-opt-out", response_model=OutreachOptOutResponse)
async def record_outreach_opt_out(
    body: OutreachOptOutRequest,
    request: Request,
) -> OutreachOptOutResponse:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or not (set(auth.roles) & (_GROWTH_SALES_ROLES | {"system"})):
        raise HTTPException(
            status_code=403,
            detail="sales_executive, master_admin, or system role required for opt-out",
        )
    actor_role = "master_admin" if "master_admin" in auth.roles else auth.roles[0]
    try:
        rec = _get_expansion_service(request).record_outreach_opt_out(
            phone=body.phone,
            reason=body.reason,
            actor_user_id=auth.user_id,
            actor_role=actor_role,
        )
    except ValueError as exc:
        msg = str(exc)
        if "Unsupported" in msg and "content_type" in msg:
            raise HTTPException(status_code=415, detail=msg) from exc
        raise HTTPException(status_code=422, detail=msg) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.core_repo.upsert_outreach_opt_out(
                session, opt_out_id=rec.id, phone=rec.phone, reason=rec.reason
            )
            await session.commit()
    return OutreachOptOutResponse(
        id=str(rec.id),
        phone=rec.phone,
        reason=rec.reason,
        opted_out_at=rec.opted_out_at.isoformat(),
    )


@growth_router.patch(
    "/operator-referrals/{referral_id}/status",
    response_model=UpdateReferralStatusResponse,
)
async def update_operator_referral_status(
    referral_id: UUID,
    body: UpdateReferralStatusRequest,
    request: Request,
) -> UpdateReferralStatusResponse:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or not (set(auth.roles) & _GROWTH_SALES_ROLES):
        raise HTTPException(status_code=403, detail="sales_executive or master_admin role required")
    actor_role = "master_admin" if "master_admin" in auth.roles else "sales_executive"
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            db_updated = await request.app.state.core_repo.update_referral_status(
                session, referral_id=referral_id, new_status=body.status
            )
            await session.commit()
        if db_updated is None:
            raise HTTPException(status_code=404, detail=f"Referral not found: {referral_id}")
        return UpdateReferralStatusResponse(
            id=str(db_updated.id),
            status=db_updated.status.value,
            updated_at=db_updated.updated_at.isoformat(),
        )
    try:
        updated = _get_expansion_service(request).update_referral_status(
            referral_id=referral_id,
            new_status=body.status,
            actor_user_id=auth.user_id,
            actor_role=actor_role,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        msg = str(exc)
        if "Unsupported" in msg and "content_type" in msg:
            raise HTTPException(status_code=415, detail=msg) from exc
        raise HTTPException(status_code=422, detail=msg) from exc
    return UpdateReferralStatusResponse(
        id=str(updated.id),
        status=updated.status.value,
        updated_at=updated.updated_at.isoformat(),
    )


class PricingModeRequest(BaseModel):
    pricing_mode: InstitutionPricingMode


class PricingModeResponse(BaseModel):
    tenant_id: str
    pricing_mode: InstitutionPricingMode


class BeneficiaryRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=24)
    member_id: str | None = Field(default=None, max_length=64)
    label: str | None = Field(default=None, max_length=120)
    valid_until: datetime | None = None


class BeneficiaryResponse(BaseModel):
    id: str
    tenant_id: str
    phone: str
    member_id: str | None
    label: str | None
    active: bool
    valid_until: str | None


class BeneficiaryListResponse(BaseModel):
    tenant_id: str
    total: int
    items: list[BeneficiaryResponse]


class BulkBeneficiaryCsvRequest(BaseModel):
    csv_text: str = Field(min_length=5, max_length=500_000)


class BulkBeneficiaryCsvResponse(BaseModel):
    imported_count: int
    skipped_count: int
    errors: list[str]


def _get_pricing_service(request: Request) -> InstitutionalPricingService:
    svc: InstitutionalPricingService = request.app.state.institutional_pricing_service
    return svc


def _require_tenant_admin(request: Request, tenant_id: UUID) -> tuple[UUID, str]:
    auth = getattr(request.state, "auth_context", None)
    if auth is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    if "master_admin" in auth.roles:
        return auth.user_id, "master_admin"
    if "institution_admin" in auth.roles and auth.tenant_id == tenant_id:
        return auth.user_id, "institution_admin"
    raise HTTPException(
        status_code=403,
        detail="master_admin or matching-tenant institution_admin role required",
    )


@router.get("/tenants/{tenant_id}/pricing-mode", response_model=PricingModeResponse)
async def get_tenant_pricing_mode(tenant_id: UUID, request: Request) -> PricingModeResponse:
    _require_tenant_admin(request, tenant_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            mode = await request.app.state.core_repo.get_pricing_mode(session, tenant_id=tenant_id)
    else:
        mode = _get_pricing_service(request).get_pricing_mode(tenant_id)
    return PricingModeResponse(tenant_id=str(tenant_id), pricing_mode=mode)


@router.patch("/tenants/{tenant_id}/pricing-mode", response_model=PricingModeResponse)
async def set_tenant_pricing_mode(
    tenant_id: UUID,
    body: PricingModeRequest,
    request: Request,
) -> PricingModeResponse:
    actor_id, actor_role = _require_tenant_admin(request, tenant_id)
    mode = _get_pricing_service(request).set_pricing_mode(
        tenant_id=tenant_id,
        mode=body.pricing_mode,
        actor_user_id=actor_id,
        actor_role=actor_role,
    )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.core_repo.set_pricing_mode(
                session, tenant_id=tenant_id, mode=mode
            )
            await session.commit()
    return PricingModeResponse(tenant_id=str(tenant_id), pricing_mode=mode)


@router.get("/tenants/{tenant_id}/beneficiaries", response_model=BeneficiaryListResponse)
async def list_tenant_beneficiaries(tenant_id: UUID, request: Request) -> BeneficiaryListResponse:
    _require_tenant_admin(request, tenant_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            items = await request.app.state.core_repo.list_beneficiaries(
                session, tenant_id=tenant_id
            )
    else:
        items = _get_pricing_service(request).list_beneficiaries(tenant_id)
    return BeneficiaryListResponse(
        tenant_id=str(tenant_id),
        total=len(items),
        items=[
            BeneficiaryResponse(
                id=str(b.id),
                tenant_id=str(b.tenant_id),
                phone=b.phone,
                member_id=b.member_id,
                label=b.label,
                active=b.active,
                valid_until=b.valid_until.isoformat() if b.valid_until else None,
            )
            for b in items
        ],
    )


@router.post("/tenants/{tenant_id}/beneficiaries", response_model=BeneficiaryResponse)
async def add_tenant_beneficiary(
    tenant_id: UUID,
    body: BeneficiaryRequest,
    request: Request,
) -> BeneficiaryResponse:
    actor_id, actor_role = _require_tenant_admin(request, tenant_id)
    try:
        rec = _get_pricing_service(request).add_beneficiary(
            tenant_id=tenant_id,
            phone=body.phone,
            member_id=body.member_id,
            label=body.label,
            valid_until=body.valid_until,
            actor_user_id=actor_id,
            actor_role=actor_role,
        )
    except ValueError as exc:
        msg = str(exc)
        if "Unsupported" in msg and "content_type" in msg:
            raise HTTPException(status_code=415, detail=msg) from exc
        raise HTTPException(status_code=422, detail=msg) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            rec = await request.app.state.core_repo.upsert_beneficiary(
                session,
                tenant_id=tenant_id,
                phone=rec.phone,
                member_id=rec.member_id,
                label=rec.label,
                valid_until=rec.valid_until,
                created_by=None,
            )
            await session.commit()
    return BeneficiaryResponse(
        id=str(rec.id),
        tenant_id=str(rec.tenant_id),
        phone=rec.phone,
        member_id=rec.member_id,
        label=rec.label,
        active=rec.active,
        valid_until=rec.valid_until.isoformat() if rec.valid_until else None,
    )


@router.post(
    "/tenants/{tenant_id}/beneficiaries/bulk-csv",
    response_model=BulkBeneficiaryCsvResponse,
)
async def bulk_import_beneficiaries_csv(
    tenant_id: UUID,
    body: BulkBeneficiaryCsvRequest,
    request: Request,
) -> BulkBeneficiaryCsvResponse:
    actor_id, actor_role = _require_tenant_admin(request, tenant_id)
    res = _get_pricing_service(request).bulk_import_csv(
        tenant_id=tenant_id,
        csv_text=body.csv_text,
        actor_user_id=actor_id,
        actor_role=actor_role,
    )
    if request.app.state.settings.persistence_mode == "postgres" and res.imported_count > 0:
        all_items = _get_pricing_service(request).list_beneficiaries(tenant_id)
        async with request.app.state.session_factory() as session:
            for item in all_items:
                await request.app.state.core_repo.upsert_beneficiary(
                    session,
                    tenant_id=tenant_id,
                    phone=item.phone,
                    member_id=item.member_id,
                    label=item.label,
                    valid_until=item.valid_until,
                    created_by=None,
                )
            await session.commit()
    return BulkBeneficiaryCsvResponse(
        imported_count=res.imported_count,
        skipped_count=res.skipped_count,
        errors=list(res.errors),
    )


@router.delete(
    "/tenants/{tenant_id}/beneficiaries/{beneficiary_id}",
    response_model=BeneficiaryResponse,
)
async def delete_tenant_beneficiary(
    tenant_id: UUID,
    beneficiary_id: UUID,
    request: Request,
) -> BeneficiaryResponse:
    actor_id, actor_role = _require_tenant_admin(request, tenant_id)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            db_rec = await request.app.state.core_repo.deactivate_beneficiary(
                session, tenant_id=tenant_id, beneficiary_id=beneficiary_id
            )
            await session.commit()
        if db_rec is None:
            raise HTTPException(status_code=404, detail=f"Beneficiary not found: {beneficiary_id}")
        return BeneficiaryResponse(
            id=str(db_rec.id),
            tenant_id=str(db_rec.tenant_id),
            phone=db_rec.phone,
            member_id=db_rec.member_id,
            label=db_rec.label,
            active=db_rec.active,
            valid_until=db_rec.valid_until.isoformat() if db_rec.valid_until else None,
        )
    try:
        rec = _get_pricing_service(request).remove_beneficiary(
            tenant_id=tenant_id,
            beneficiary_id=beneficiary_id,
            actor_user_id=actor_id,
            actor_role=actor_role,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return BeneficiaryResponse(
        id=str(rec.id),
        tenant_id=str(rec.tenant_id),
        phone=rec.phone,
        member_id=rec.member_id,
        label=rec.label,
        active=rec.active,
        valid_until=rec.valid_until.isoformat() if rec.valid_until else None,
    )


# ── Public Partner Inquiry (Anti-Spam Honeypot + PG16 Persistence) ────────────
public_growth_router = APIRouter(prefix="/v1/growth", tags=["growth"])
support_router = APIRouter(prefix="/v1/support", tags=["support"])


class PartnerInquiryRequest(BaseModel):
    org_name: str = Field(min_length=2, max_length=160)
    role_type: Literal[
        "hospital_discharge_desk",
        "transport_partner",
        "shravan_family",
        "clinic_institution",
    ]
    phone: str = Field(min_length=10, max_length=20)
    city: str = Field(min_length=2, max_length=80)
    notes: str | None = Field(default=None, max_length=500)
    # Silent anti-spam honeypot: humans leave empty; bots fill it
    website: str = Field(default="", max_length=200)


class PartnerInquiryResponse(BaseModel):
    id: str
    status: str
    message: str


@public_growth_router.post("/partner-inquiry", response_model=PartnerInquiryResponse)
async def submit_partner_inquiry(
    body: PartnerInquiryRequest,
    request: Request,
) -> PartnerInquiryResponse:
    """Public landing partner inquiry endpoint with silent honeypot spam defense."""
    from uuid import uuid4

    from sqlalchemy import text

    from app.database import set_platform_bypass

    inquiry_id = uuid4()
    # Honeypot trap: silently accept without storing if bot filled hidden 'website' field
    if body.website.strip():
        return PartnerInquiryResponse(
            id=str(inquiry_id),
            status="received",
            message="Inquiry received.",
        )

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await set_platform_bypass(session)
            await session.execute(
                text(
                    """
                    INSERT INTO partner_inquiries (
                        id, org_name, role_type, phone, city, notes, status
                    )
                    VALUES (:id, :org, :role, :phone, :city, :notes, 'new')
                    """
                ),
                {
                    "id": str(inquiry_id),
                    "org": body.org_name.strip(),
                    "role": body.role_type,
                    "phone": body.phone.strip(),
                    "city": body.city.strip(),
                    "notes": body.notes.strip() if body.notes else None,
                },
            )
            await session.commit()
    else:
        store: list[dict[str, str | None]] = getattr(request.app.state, "partner_inquiries", [])
        if not hasattr(request.app.state, "partner_inquiries"):
            request.app.state.partner_inquiries = store
        store.append(
            {
                "id": str(inquiry_id),
                "org_name": body.org_name.strip(),
                "role_type": body.role_type,
                "phone": body.phone.strip(),
                "city": body.city.strip(),
                "notes": body.notes.strip() if body.notes else None,
                "status": "new",
            }
        )

    return PartnerInquiryResponse(
        id=str(inquiry_id),
        status="new",
        message="Onboarding inquiry recorded. Our team will reach out within 1 business day.",
    )


class SupportTicketRequest(BaseModel):
    category: Literal["bug", "billing", "clinical", "emergency_escalation", "privacy", "other"] = (
        "bug"
    )
    message: str = Field(min_length=5, max_length=1000)
    route_path: str = Field(min_length=1, max_length=200)
    app_version: str = Field(default="0.1.0", max_length=40)
    client_request_id: str | None = Field(default=None, max_length=128)


class SupportTicketResponse(BaseModel):
    id: str
    status: str
    request_id: str | None


@support_router.post("/tickets", response_model=SupportTicketResponse)
async def create_support_ticket(
    body: SupportTicketRequest,
    request: Request,
) -> SupportTicketResponse:
    """In-app Help / Report Issue capture auto-attaching route, app version & X-Request-ID."""
    from uuid import uuid4

    from sqlalchemy import text

    from app.database import set_user_context

    auth = getattr(request.state, "auth_context", None)
    if auth is None:
        raise HTTPException(status_code=401, detail="Authentication required")

    ticket_id = uuid4()
    corr_id = body.client_request_id or getattr(request.state, "request_id", None)

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await set_user_context(session, auth.user_id)
            await session.execute(
                text(
                    """
                    INSERT INTO support_tickets (
                        id, tenant_id, user_id, category, message,
                        route_path, app_version, request_id, status
                    ) VALUES (
                        :id, :tid, :uid, :cat, :msg,
                        :route, :ver, :rid, 'open'
                    )
                    """
                ),
                {
                    "id": str(ticket_id),
                    "tid": str(auth.tenant_id) if auth.tenant_id else None,
                    "uid": str(auth.user_id),
                    "cat": body.category,
                    "msg": body.message.strip(),
                    "route": body.route_path.strip(),
                    "ver": body.app_version.strip(),
                    "rid": corr_id,
                },
            )
            await session.commit()
    else:
        tickets: list[dict[str, str | None]] = getattr(request.app.state, "support_tickets", [])
        if not hasattr(request.app.state, "support_tickets"):
            request.app.state.support_tickets = tickets
        tickets.append(
            {
                "id": str(ticket_id),
                "user_id": str(auth.user_id),
                "tenant_id": str(auth.tenant_id) if auth.tenant_id else None,
                "category": body.category,
                "message": body.message.strip(),
                "route_path": body.route_path.strip(),
                "app_version": body.app_version.strip(),
                "request_id": corr_id,
                "status": "open",
            }
        )

    audit = getattr(request.app.state, "audit_service", None)
    if audit is not None:
        audit.record_audit(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            actor_role=auth.roles[0] if auth.roles else "user",
            action="support.ticket_created",
            resource_type="support_ticket",
            resource_id=ticket_id,
            metadata={"category": body.category, "route_path": body.route_path},
        )

    return SupportTicketResponse(id=str(ticket_id), status="open", request_id=corr_id)


# ── Multi-Branch Hospital Chain Org Groups (Layer 3 P2) ───────────────────────


class CreateOrgGroupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    code: str = Field(min_length=2, max_length=64)


class OrgGroupResponse(BaseModel):
    id: str
    name: str
    code: str


class BranchMetricsItem(BaseModel):
    tenant_id: str
    total_bookings: int
    completed_bookings: int
    active_sanitization_holds: int
    seva_enrollments: int


class OrgGroupRollupResponse(BaseModel):
    org_group_id: str
    org_group_name: str
    branch_count: int
    total_bookings: int
    completed_bookings: int
    sla_compliance_pct: int
    active_sanitization_holds: int
    seva_enrollments: int
    branches: list[BranchMetricsItem]


def _get_org_group_service(request: Request) -> OrgGroupService:
    svc: OrgGroupService = request.app.state.org_group_service
    return svc


@router.post("/org-groups", response_model=OrgGroupResponse, status_code=201)
async def create_org_group(
    body: CreateOrgGroupRequest,
    request: Request,
) -> OrgGroupResponse:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or "master_admin" not in auth.roles:
        raise HTTPException(status_code=403, detail="master_admin role required")
    try:
        grp = _get_org_group_service(request).create_group(name=body.name, code=body.code)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.core_repo.insert_org_group(
                session, group_id=grp.id, name=grp.name, code=grp.code
            )
            await session.commit()
    return OrgGroupResponse(id=str(grp.id), name=grp.name, code=grp.code)


@router.post("/org-groups/{group_id}/branches/{tenant_id}")
async def attach_branch_to_org_group(
    group_id: UUID,
    tenant_id: UUID,
    request: Request,
) -> dict[str, str]:
    auth = getattr(request.state, "auth_context", None)
    if auth is None or "master_admin" not in auth.roles:
        raise HTTPException(status_code=403, detail="master_admin role required")
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            attached = await request.app.state.core_repo.attach_branch_to_org_group(
                session, group_id=group_id, tenant_id=tenant_id
            )
            await session.commit()
        if not attached:
            raise HTTPException(status_code=404, detail="Org group or tenant not found")
        try:
            _get_org_group_service(request).attach_branch(group_id=group_id, tenant_id=tenant_id)
        except KeyError:
            pass
        return {"org_group_id": str(group_id), "tenant_id": str(tenant_id), "status": "linked"}
    try:
        _get_org_group_service(request).attach_branch(group_id=group_id, tenant_id=tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"org_group_id": str(group_id), "tenant_id": str(tenant_id), "status": "linked"}


@router.get("/org-groups/{group_id}/rollup", response_model=OrgGroupRollupResponse)
async def get_org_group_rollup(
    group_id: UUID,
    request: Request,
) -> OrgGroupRollupResponse:
    """Cross-branch hospital chain rollup; strictly forbidden (403) for branch-level admins."""
    auth = getattr(request.state, "auth_context", None)
    if auth is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    is_master = "master_admin" in auth.roles
    is_group_admin = "hospital_group_admin" in auth.roles
    if not (is_master or is_group_admin):
        raise HTTPException(
            status_code=403,
            detail="hospital_group_admin or master_admin role required for cross-branch rollup",
        )
    if is_group_admin and not is_master and auth.org_group_id != group_id:
        raise HTTPException(
            status_code=403,
            detail="Cross-group access forbidden: token is bound to a different org_group_id",
        )
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            db_rollup = await request.app.state.core_repo.compute_org_group_rollup(
                session, group_id=group_id
            )
        if db_rollup is None:
            raise HTTPException(status_code=404, detail=f"Org group not found: {group_id}")
        rollup = db_rollup
    else:
        try:
            rollup = _get_org_group_service(request).compute_rollup(group_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return OrgGroupRollupResponse(
        org_group_id=str(rollup.org_group_id),
        org_group_name=rollup.org_group_name,
        branch_count=rollup.branch_count,
        total_bookings=rollup.total_bookings,
        completed_bookings=rollup.completed_bookings,
        sla_compliance_pct=rollup.sla_compliance_pct,
        active_sanitization_holds=rollup.active_sanitization_holds,
        seva_enrollments=rollup.seva_enrollments,
        branches=[
            BranchMetricsItem(
                tenant_id=str(b.tenant_id),
                total_bookings=b.total_bookings,
                completed_bookings=b.completed_bookings,
                active_sanitization_holds=b.active_sanitization_holds,
                seva_enrollments=b.seva_enrollments,
            )
            for b in rollup.branches
        ],
    )
