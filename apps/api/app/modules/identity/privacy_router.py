"""DPDP Act 2023/2025 Self-Service Privacy & Erasure Router (/v1/privacy).

Strict user ownership enforced on every endpoint (zero cross-user IDOR).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.database import set_user_context
from app.modules.identity.router import require_auth
from app.modules.identity.schemas import AuthContext

privacy_router = APIRouter(prefix="/v1/privacy", tags=["privacy"])
AuthDep = Annotated[AuthContext, Depends(require_auth)]
_DPDP_SLA_DAYS = 90


@dataclass(frozen=True, slots=True)
class _StoredDataRequest:
    id: UUID
    user_id: UUID
    kind: Literal["access", "correction", "deletion"]
    status: str
    reason: str
    created_at: datetime


class ConsentRevokeRequest(BaseModel):
    purpose: Literal["marketing", "analytics", "whatsapp_reports", "non_statutory_telemetry"]
    reason: str = Field(default="User withdrew consent via Privacy Center", max_length=300)


class ConsentRevokeResponse(BaseModel):
    user_id: str
    purpose: str
    action: str
    revoked_at: str


class CreateDataRequestBody(BaseModel):
    kind: Literal["access", "correction", "deletion"]
    reason: str = Field(min_length=3, max_length=500)


class DataRequestResponse(BaseModel):
    id: str
    user_id: str
    kind: str
    status: str
    reason: str
    created_at: str


def _get_store(request: Request) -> dict[UUID, _StoredDataRequest]:
    store: dict[UUID, _StoredDataRequest] | None = getattr(
        request.app.state, "privacy_data_requests", None
    )
    if store is None:
        store = {}
        request.app.state.privacy_data_requests = store
    return store


def _extract_reason(evidence: object) -> str:
    if isinstance(evidence, dict):
        return str(evidence.get("reason", ""))
    if isinstance(evidence, str):
        try:
            parsed = json.loads(evidence)
            if isinstance(parsed, dict):
                return str(parsed.get("reason", ""))
        except ValueError:
            return evidence
    return ""


@privacy_router.post("/consents/revoke", response_model=ConsentRevokeResponse)
async def revoke_consent(
    body: ConsentRevokeRequest,
    request: Request,
    ctx: AuthDep,
) -> ConsentRevokeResponse:
    """Data Principal revokes non-statutory consent under DPDP Act 2023."""
    now = datetime.now(tz=UTC)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.identity_repo.record_dpdp_consent(
                session,
                user_id=ctx.user_id,
                tenant_id=ctx.tenant_id,
                purpose=body.purpose,
                action="revoked",
            )
            await session.commit()
    audit = getattr(request.app.state, "audit_service", None)
    if audit is not None:
        audit.record_audit(
            tenant_id=ctx.tenant_id,
            actor_user_id=ctx.user_id,
            actor_role=ctx.roles[0] if ctx.roles else "customer",
            action="dpdp.consent_revoked",
            resource_type="user_consent",
            resource_id=ctx.user_id,
            metadata={"purpose": body.purpose, "reason": body.reason},
        )
    return ConsentRevokeResponse(
        user_id=str(ctx.user_id),
        purpose=body.purpose,
        action="revoked",
        revoked_at=now.isoformat(),
    )


@privacy_router.post(
    "/data-requests",
    response_model=DataRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_data_request(
    body: CreateDataRequestBody,
    request: Request,
    ctx: AuthDep,
) -> DataRequestResponse:
    """Submit a DPDP access, correction, or erasure request bound strictly to ctx.user_id."""
    req_id = uuid4()
    now = datetime.now(tz=UTC)
    due_at = now + timedelta(days=_DPDP_SLA_DAYS)
    reason = body.reason.strip()
    record = _StoredDataRequest(
        id=req_id,
        user_id=ctx.user_id,
        kind=body.kind,
        status="open",
        reason=reason,
        created_at=now,
    )

    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await set_user_context(session, ctx.user_id)
            await session.execute(
                text(
                    """
                    INSERT INTO data_requests (id, user_id, kind, status, due_at, evidence)
                    VALUES (
                        :id, :uid, CAST(:kind AS data_request_kind),
                        'open', :due_at, CAST(:evidence AS jsonb)
                    )
                    """
                ),
                {
                    "id": str(req_id),
                    "uid": str(ctx.user_id),
                    "kind": body.kind,
                    "due_at": due_at,
                    "evidence": json.dumps({"reason": reason}),
                },
            )
            await session.commit()
    else:
        _get_store(request)[req_id] = record

    audit = getattr(request.app.state, "audit_service", None)
    if audit is not None:
        audit.record_audit(
            tenant_id=ctx.tenant_id,
            actor_user_id=ctx.user_id,
            actor_role=ctx.roles[0] if ctx.roles else "customer",
            action=f"dpdp.data_request_{body.kind}",
            resource_type="data_request",
            resource_id=req_id,
            metadata={"kind": body.kind},
        )

    return DataRequestResponse(
        id=str(record.id),
        user_id=str(record.user_id),
        kind=record.kind,
        status=record.status,
        reason=record.reason,
        created_at=record.created_at.isoformat(),
    )


@privacy_router.get("/data-requests", response_model=list[DataRequestResponse])
async def list_my_data_requests(
    request: Request,
    ctx: AuthDep,
) -> list[DataRequestResponse]:
    """List ONLY the authenticated user's own DPDP data requests."""
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await set_user_context(session, ctx.user_id)
            rows = (
                (
                    await session.execute(
                        text(
                            """
                        SELECT id, user_id, kind::text, status::text, evidence, created_at
                        FROM data_requests
                        WHERE user_id = :uid
                        ORDER BY created_at DESC
                        """
                        ),
                        {"uid": str(ctx.user_id)},
                    )
                )
                .mappings()
                .all()
            )
        return [
            DataRequestResponse(
                id=str(r["id"]),
                user_id=str(r["user_id"]),
                kind=str(r["kind"]),
                status=str(r["status"]),
                reason=_extract_reason(r["evidence"]),
                created_at=r["created_at"].isoformat(),
            )
            for r in rows
        ]

    store = _get_store(request)
    mine = [r for r in store.values() if r.user_id == ctx.user_id]
    mine.sort(key=lambda r: r.created_at, reverse=True)
    return [
        DataRequestResponse(
            id=str(r.id),
            user_id=str(r.user_id),
            kind=r.kind,
            status=r.status,
            reason=r.reason,
            created_at=r.created_at.isoformat(),
        )
        for r in mine
    ]


@privacy_router.get("/data-requests/{request_id}", response_model=DataRequestResponse)
async def get_my_data_request(
    request_id: UUID,
    request: Request,
    ctx: AuthDep,
) -> DataRequestResponse:
    """Fetch a single DPDP data request; returns 404 if owned by another user (anti-IDOR)."""
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await set_user_context(session, ctx.user_id)
            row = (
                (
                    await session.execute(
                        text(
                            """
                        SELECT id, user_id, kind::text, status::text, evidence, created_at
                        FROM data_requests
                        WHERE id = :id AND user_id = :uid
                        """
                        ),
                        {"id": str(request_id), "uid": str(ctx.user_id)},
                    )
                )
                .mappings()
                .first()
            )
        if row is None:
            raise HTTPException(status_code=404, detail="Data request not found")
        return DataRequestResponse(
            id=str(row["id"]),
            user_id=str(row["user_id"]),
            kind=str(row["kind"]),
            status=str(row["status"]),
            reason=_extract_reason(row["evidence"]),
            created_at=row["created_at"].isoformat(),
        )

    record = _get_store(request).get(request_id)
    if record is None or record.user_id != ctx.user_id:
        raise HTTPException(status_code=404, detail="Data request not found")
    return DataRequestResponse(
        id=str(record.id),
        user_id=str(record.user_id),
        kind=record.kind,
        status=record.status,
        reason=record.reason,
        created_at=record.created_at.isoformat(),
    )
