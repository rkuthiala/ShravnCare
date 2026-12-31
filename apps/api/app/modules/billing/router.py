"""FastAPI router for ShravnCare Billing, GST, and NMC-Compliant Dual Ledgers."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.modules.billing.gig_ledger import (
    ClinicalArtifactRequiredError,
    GigRole,
    GigWorkType,
    NmcComplianceViolationError,
)
from app.modules.billing.partner_ledger import (
    AttributionChannel,
    PartnerGstinRequiredError,
    RetentionGateError,
)
from app.modules.billing.service import BillingService
from app.modules.billing.webhooks import WebhookPayloadError, WebhookSignatureError
from app.modules.identity.router import require_auth
from app.modules.identity.schemas import AuthContext

router = APIRouter(prefix="/v1", tags=["billing"])
AuthDep = Annotated[AuthContext, Depends(require_auth)]
_FINANCE_ROLES = frozenset(
    {"master_admin", "platform_finance", "institution_admin", "platform_ops"}
)


def _get_billing(request: Request) -> BillingService:
    svc: BillingService = request.app.state.billing_service
    return svc


def _require_finance(ctx: AuthContext) -> UUID:
    if not (set(ctx.roles) & _FINANCE_ROLES):
        raise HTTPException(status_code=403, detail="Finance or admin role required")
    if ctx.tenant_id is None:
        raise HTTPException(status_code=403, detail="Tenant context required")
    return ctx.tenant_id


class RecordGigFeeRequest(BaseModel):
    practitioner_id: UUID
    practitioner_role: GigRole
    work_type: GigWorkType
    clinical_artifact_id: str = Field(min_length=1, max_length=120)
    clinical_artifact_type: str = Field(min_length=1, max_length=60)
    gross_fee_paise: int = Field(gt=0)
    geofence_verified: bool = True
    requires_biowaste_proof: bool = False
    biowaste_proof_verified: bool = False
    practitioner_gstin: str | None = None


class RecordPartnerAttributionRequest(BaseModel):
    channel: AttributionChannel
    partner_org_name: str = Field(min_length=2, max_length=160)
    household_id: UUID
    month1_collected_paise: int = Field(ge=0)
    partner_gstin: str | None = None
    payout_bp: int = Field(default=700, ge=0, le=2000)


class ReleasePartnerPayoutRequest(BaseModel):
    paid_retention_days: int | None = Field(default=None, ge=0)
    customer_subscription_active: bool = True


class IssueGstInvoiceRequest(BaseModel):
    tenant_id: UUID
    taxable_paise: int = Field(gt=0)
    cgst_bp: int = Field(default=900, ge=0, le=2800)
    sgst_bp: int = Field(default=900, ge=0, le=2800)
    igst_bp: int = Field(default=0, ge=0, le=2800)
    recipient_gstin: str | None = None
    sac_code: str = Field(default="999312", min_length=4, max_length=12)


@router.post("/billing/gig-ledger/entries", status_code=201)
async def record_gig_service_fee(
    body: RecordGigFeeRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _require_finance(ctx)
    svc = _get_billing(request)
    try:
        entry = svc.gig_ledger.record_service_fee(
            tenant_id=tid,
            practitioner_id=body.practitioner_id,
            practitioner_role=body.practitioner_role,
            work_type=body.work_type,
            clinical_artifact_id=body.clinical_artifact_id,
            clinical_artifact_type=body.clinical_artifact_type,
            gross_fee_paise=body.gross_fee_paise,
            geofence_verified=body.geofence_verified,
            requires_biowaste_proof=body.requires_biowaste_proof,
            biowaste_proof_verified=body.biowaste_proof_verified,
            practitioner_gstin=body.practitioner_gstin,
        )
    except (NmcComplianceViolationError, ClinicalArtifactRequiredError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.billing_repo.insert_gig_service_fee(session, entry=entry)
            await session.commit()
    return {
        "id": str(entry.id),
        "practitioner_id": str(entry.practitioner_id),
        "practitioner_role": entry.practitioner_role.value,
        "work_type": entry.work_type.value,
        "clinical_artifact_id": entry.clinical_artifact_id,
        "gross_fee_paise": entry.gross_fee_paise,
        "gross_fee_display": entry.gross_fee_display,
        "tds_paise": entry.tds_paise,
        "gst_paise": entry.gst_paise,
        "net_payable_paise": entry.net_payable_paise,
        "net_payable_display": entry.net_payable_display,
        "t0_payout_eligible": entry.t0_payout_eligible,
        "recorded_at": entry.recorded_at.isoformat(),
    }


@router.get("/billing/gig-ledger/entries")
async def list_gig_service_fees(
    request: Request,
    ctx: AuthDep,
    practitioner_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, object]:
    tid = _require_finance(ctx)
    entries = _get_billing(request).gig_ledger.list_entries(
        tenant_id=tid, practitioner_id=practitioner_id
    )
    if not entries and request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            loaded = await request.app.state.billing_repo.list_gig_service_fees(
                session, tenant_id=tid
            )
        entries = tuple(
            e for e in loaded if practitioner_id is None or e.practitioner_id == practitioner_id
        )
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    page = entries[safe_offset : safe_offset + safe_limit]
    return {
        "total": len(entries),
        "limit": safe_limit,
        "offset": safe_offset,
        "items": [
            {
                "id": str(e.id),
                "practitioner_id": str(e.practitioner_id),
                "practitioner_role": e.practitioner_role.value,
                "work_type": e.work_type.value,
                "clinical_artifact_id": e.clinical_artifact_id,
                "gross_fee_paise": e.gross_fee_paise,
                "gross_fee_display": e.gross_fee_display,
                "tds_paise": e.tds_paise,
                "gst_paise": e.gst_paise,
                "net_payable_paise": e.net_payable_paise,
                "net_payable_display": e.net_payable_display,
                "t0_payout_eligible": e.t0_payout_eligible,
                "recorded_at": e.recorded_at.isoformat(),
            }
            for e in page
        ],
    }


@router.post("/billing/partner-ledger/attributions", status_code=201)
async def record_partner_attribution(
    body: RecordPartnerAttributionRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _require_finance(ctx)
    svc = _get_billing(request)
    try:
        rec = svc.partner_ledger.record_attribution(
            tenant_id=tid,
            channel=body.channel,
            partner_org_name=body.partner_org_name,
            household_id=body.household_id,
            month1_collected_paise=body.month1_collected_paise,
            partner_gstin=body.partner_gstin,
            payout_bp=body.payout_bp,
        )
    except (PartnerGstinRequiredError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.billing_repo.upsert_partner_attribution(session, rec=rec)
            await session.commit()
    return {
        "id": str(rec.id),
        "channel": rec.channel.value,
        "partner_org_name": rec.partner_org_name,
        "partner_gstin": rec.partner_gstin,
        "household_id": str(rec.household_id),
        "payout_eligible": rec.payout_eligible,
        "payout_paise": rec.payout_paise,
        "payout_display": rec.payout_display,
        "status": rec.status.value,
    }


@router.post("/billing/partner-ledger/attributions/{attribution_id}/release")
async def release_partner_payout(
    attribution_id: UUID,
    body: ReleasePartnerPayoutRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _require_finance(ctx)
    svc = _get_billing(request)
    if (
        attribution_id not in svc.partner_ledger._records
        and request.app.state.settings.persistence_mode == "postgres"
    ):
        async with request.app.state.session_factory() as session:
            loaded = await request.app.state.billing_repo.get_partner_attribution(
                session, tenant_id=tid, attribution_id=attribution_id
            )
        if loaded is not None:
            svc.partner_ledger._records[loaded.id] = loaded
    existing_rec = svc.partner_ledger._records.get(attribution_id)
    effective_days = body.paid_retention_days
    if effective_days is None:
        if existing_rec is None:
            raise HTTPException(status_code=404, detail="Attribution not found")
        from datetime import UTC, datetime

        effective_days = max(0, (datetime.now(tz=UTC) - existing_rec.created_at).days)
    try:
        rec = svc.partner_ledger.evaluate_and_release_payout(
            attribution_id=attribution_id,
            tenant_id=tid,
            paid_retention_days=effective_days,
            customer_subscription_active=body.customer_subscription_active,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (NmcComplianceViolationError, RetentionGateError) as exc:
        # Persist forfeited_churn state to PG16 BEFORE returning 422!
        updated_rec = svc.partner_ledger._records.get(attribution_id)
        if updated_rec is not None and request.app.state.settings.persistence_mode == "postgres":
            async with request.app.state.session_factory() as session:
                await request.app.state.billing_repo.upsert_partner_attribution(
                    session, rec=updated_rec
                )
                await session.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.billing_repo.upsert_partner_attribution(session, rec=rec)
            await session.commit()
    return {
        "id": str(rec.id),
        "status": rec.status.value,
        "payout_paise": rec.payout_paise,
        "payout_display": rec.payout_display,
        "paid_retention_days": rec.paid_retention_days,
        "released_at": rec.released_at.isoformat() if rec.released_at else None,
    }


@router.post("/billing/partner-ledger/bulk-release-clean")
async def bulk_release_clean_partner_payouts(
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    """1-click bulk release for all server-verified Day-7 clean B2B partner attributions."""
    from datetime import UTC, datetime

    tid = _require_finance(ctx)
    svc = _get_billing(request)
    items = svc.partner_ledger.list_attributions(tenant_id=tid)
    if not items and request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            loaded = await request.app.state.billing_repo.list_partner_attributions(
                session, tenant_id=tid
            )
        for rec in loaded:
            svc.partner_ledger._records[rec.id] = rec
        items = loaded
    now = datetime.now(tz=UTC)
    released_ids: list[str] = []
    skipped_ids: list[str] = []
    for r in items:
        if r.status.value != "pending_day7_retention":
            continue
        days_elapsed = max(0, (now - r.created_at).days)
        if days_elapsed < 7 or not r.partner_gstin:
            skipped_ids.append(str(r.id))
            continue
        try:
            updated = svc.partner_ledger.evaluate_and_release_payout(
                attribution_id=r.id,
                tenant_id=tid,
                paid_retention_days=days_elapsed,
                customer_subscription_active=True,
                now=now,
            )
            if request.app.state.settings.persistence_mode == "postgres":
                async with request.app.state.session_factory() as session:
                    await request.app.state.billing_repo.upsert_partner_attribution(
                        session, rec=updated
                    )
                    await session.commit()
            released_ids.append(str(updated.id))
        except (NmcComplianceViolationError, RetentionGateError, KeyError):
            skipped_ids.append(str(r.id))
    return {
        "released_count": len(released_ids),
        "skipped_count": len(skipped_ids),
        "released_ids": released_ids,
        "skipped_ids": skipped_ids,
    }


@router.get("/billing/partner-ledger/attributions")
async def list_partner_attributions(
    request: Request,
    ctx: AuthDep,
    channel: AttributionChannel | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, object]:
    from datetime import UTC, datetime

    tid = _require_finance(ctx)
    items = _get_billing(request).partner_ledger.list_attributions(tenant_id=tid, channel=channel)
    if not items and request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            loaded = await request.app.state.billing_repo.list_partner_attributions(
                session, tenant_id=tid
            )
        items = tuple(r for r in loaded if channel is None or r.channel == channel)
    now = datetime.now(tz=UTC)
    ordered = sorted(
        items,
        key=lambda r: (
            0 if r.status.value == "pending_day7_retention" else 1,
            -r.created_at.timestamp(),
        ),
    )
    safe_limit = max(1, min(limit, 200))
    safe_offset = max(0, offset)
    page = ordered[safe_offset : safe_offset + safe_limit]
    return {
        "total": len(ordered),
        "limit": safe_limit,
        "offset": safe_offset,
        "items": [
            {
                "id": str(r.id),
                "channel": r.channel.value,
                "partner_org_name": r.partner_org_name,
                "partner_gstin": r.partner_gstin,
                "household_id": str(r.household_id),
                "month1_collected_paise": r.month1_collected_paise,
                "payout_eligible": r.payout_eligible,
                "payout_paise": r.payout_paise,
                "payout_display": r.payout_display,
                "paid_retention_days": max(r.paid_retention_days, (now - r.created_at).days),
                "day7_ready": (
                    r.status.value == "pending_day7_retention"
                    and (now - r.created_at).days >= 7
                    and bool(r.partner_gstin)
                ),
                "status": r.status.value,
            }
            for r in page
        ],
    }


@router.post("/billing/invoices/gst", status_code=201)
async def issue_gst_invoice(
    body: IssueGstInvoiceRequest,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _require_finance(ctx)
    if body.tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=403, detail="Cross-tenant invoice issuance forbidden")
    svc = _get_billing(request)
    seq_override: int | None = None
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            seq_override = await request.app.state.billing_repo.next_gst_invoice_seq(session)
    try:
        inv = svc.gst.issue_tax_invoice(
            tenant_id=body.tenant_id,
            taxable_paise=body.taxable_paise,
            cgst_bp=body.cgst_bp,
            sgst_bp=body.sgst_bp,
            igst_bp=body.igst_bp,
            recipient_gstin=body.recipient_gstin,
            sac_code=body.sac_code,
            seq_override=seq_override,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.billing_repo.insert_gst_invoice(session, inv=inv)
            await session.commit()
    return {
        "invoice_id": str(inv.invoice_id),
        "tenant_id": str(inv.tenant_id),
        "gst_invoice_number": inv.gst_invoice_number,
        "supplier_gstin": inv.supplier_gstin,
        "recipient_gstin": inv.recipient_gstin,
        "sac_code": inv.sac_code,
        "taxable_paise": inv.taxable_paise,
        "taxable_display": inv.taxable_display,
        "cgst_paise": inv.cgst_paise,
        "sgst_paise": inv.sgst_paise,
        "igst_paise": inv.igst_paise,
        "total_paise": inv.total_paise,
        "total_display": inv.total_display,
        "issued_at": inv.issued_at.isoformat(),
    }


@router.get("/billing/invoices/{invoice_id}/tax-invoice")
async def get_gst_tax_invoice(
    invoice_id: UUID,
    request: Request,
    ctx: AuthDep,
) -> dict[str, object]:
    tid = _require_finance(ctx)
    try:
        inv = _get_billing(request).get_gst_invoice(invoice_id, tenant_id=tid)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "invoice_id": str(inv.invoice_id),
        "tenant_id": str(inv.tenant_id),
        "gst_invoice_number": inv.gst_invoice_number,
        "supplier_gstin": inv.supplier_gstin,
        "recipient_gstin": inv.recipient_gstin,
        "sac_code": inv.sac_code,
        "taxable_paise": inv.taxable_paise,
        "taxable_display": inv.taxable_display,
        "cgst_paise": inv.cgst_paise,
        "sgst_paise": inv.sgst_paise,
        "igst_paise": inv.igst_paise,
        "total_paise": inv.total_paise,
        "total_display": inv.total_display,
        "issued_at": inv.issued_at.isoformat(),
    }


@router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    x_razorpay_event_id: str | None = Header(default=None),
) -> dict[str, object]:
    raw_body = await request.body()
    try:
        res = _get_billing(request).webhooks.process_webhook(
            raw_body=raw_body,
            signature=x_razorpay_signature,
            header_event_id=x_razorpay_event_id,
        )
    except WebhookSignatureError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except WebhookPayloadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not res.duplicate and request.app.state.settings.persistence_mode == "postgres":
        default_tid = next(iter(request.app.state.core_service._tenants.keys()))
        async with request.app.state.session_factory() as session:
            await request.app.state.billing_repo.record_webhook_event_if_new(
                session, tenant_id=default_tid, event_id=res.event_id, event_type=res.event_type
            )
            await session.commit()
    return {
        "event_id": res.event_id,
        "event_type": res.event_type,
        "duplicate": res.duplicate,
        "handled": res.handled,
    }
