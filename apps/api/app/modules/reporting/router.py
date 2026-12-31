"""FastAPI router for ShravnCare read-only reporting endpoints."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.modules.identity.router import require_auth
from app.modules.identity.schemas import AuthContext
from app.modules.reporting.service import ReportingService

router = APIRouter(prefix="/v1/reporting", tags=["reporting"])
AuthDep = Annotated[AuthContext, Depends(require_auth)]
_OPS_ROLES = frozenset(
    {
        "master_admin",
        "platform_ops",
        "platform_finance",
        "institution_admin",
        "hospital_group_admin",
    }
)


def _get_reporting(request: Request) -> ReportingService:
    svc: ReportingService = request.app.state.reporting_service
    return svc


def _require_ops(ctx: AuthContext) -> UUID:
    if not (set(ctx.roles) & _OPS_ROLES):
        raise HTTPException(status_code=403, detail="Operations or admin role required")
    if ctx.tenant_id is None:
        raise HTTPException(status_code=403, detail="Tenant context required")
    return ctx.tenant_id


@router.get("/care-ops")
async def get_care_ops_summary(request: Request, ctx: AuthDep) -> dict[str, object]:
    tid = _require_ops(ctx)
    summary = _get_reporting(request).get_care_ops_summary(tenant_id=tid)
    return {
        "tenant_id": str(summary.tenant_id),
        "active_practitioners": summary.active_practitioners,
        "total_households": summary.total_households,
        "active_subscriptions": summary.active_subscriptions,
        "total_visits": summary.total_visits,
        "completed_visits": summary.completed_visits,
        "emergency_escalations": summary.emergency_escalations,
        "sla_breaches": summary.sla_breaches,
    }


@router.get("/financials")
async def get_financial_summary(request: Request, ctx: AuthDep) -> dict[str, object]:
    tid = _require_ops(ctx)
    fin = _get_reporting(request).get_financial_summary(tenant_id=tid)
    return {
        "total_ledger_entries": fin.total_ledger_entries,
        "ledger_net_balance_paise": fin.ledger_net_balance_paise,
        "gig_fee_entries_count": fin.gig_fee_entries_count,
        "gig_net_payable_paise": fin.gig_net_payable_paise,
        "gig_net_payable_display": fin.gig_net_payable_display,
        "b2b_attributions_count": fin.b2b_attributions_count,
        "b2b_released_payout_paise": fin.b2b_released_payout_paise,
        "b2b_released_payout_display": fin.b2b_released_payout_display,
    }


@router.get("/statements/{tenant_id}/export.csv", response_class=PlainTextResponse)
async def export_statement_csv(
    tenant_id: UUID,
    request: Request,
    ctx: AuthDep,
) -> PlainTextResponse:
    tid = _require_ops(ctx)
    if tenant_id != tid and "master_admin" not in ctx.roles:
        raise HTTPException(status_code=403, detail="Cross-tenant statement export forbidden")
    csv_text = _get_reporting(request).export_statement_csv(tenant_id=tenant_id)
    return PlainTextResponse(content=csv_text, media_type="text/csv")
