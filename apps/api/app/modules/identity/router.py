"""Identity FastAPI router (/v1/auth) & active-JWT + RLS tenant-context dependency."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.database import set_tenant_context, set_user_context
from app.modules.identity.jwt import TokenValidationError
from app.modules.identity.otp import OtpRateLimitError, OtpVerificationError
from app.modules.identity.schemas import AuthContext
from app.modules.identity.service import GoogleAuthDeniedError, IdentityService
from app.ports.oauth import OAuthVerificationError

router = APIRouter(prefix="/v1/auth", tags=["identity"])


class SendOtpRequest(BaseModel):
    phone_e164: str = Field(min_length=10, max_length=20)


class VerifyOtpRequest(BaseModel):
    phone_e164: str = Field(min_length=10, max_length=20)
    request_id: str
    otp: str = Field(min_length=6, max_length=6)
    dpdp_consent_accepted: bool = False
    policy_version: str = Field(default="2026-01", min_length=3, max_length=32)


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class GoogleLoginRequest(BaseModel):
    id_token: str = Field(min_length=10, max_length=4096)
    surface: Literal["console", "customer"] = "console"
    dpdp_consent_accepted: bool = False


class GoogleLoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in_seconds: int
    user_id: str
    tenant_id: str | None
    roles: list[str]


def _get_identity_service(request: Request) -> IdentityService:
    svc: IdentityService = request.app.state.identity_service
    return svc


def _extract_bearer(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    return auth_header.removeprefix("Bearer ").strip()


async def require_auth(request: Request) -> AuthContext:
    """FastAPI dependency: verifies non-revoked JWT and binds RLS `app.tenant_context`."""
    token = _extract_bearer(request)
    svc = _get_identity_service(request)
    try:
        ctx = svc.verify_access_token(token)
    except TokenValidationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    denylist = getattr(request.app.state, "jti_denylist", None)
    if denylist is not None and await denylist.is_revoked(ctx.jti):
        raise HTTPException(status_code=401, detail="Token has been revoked")

    request.state.auth_context = ctx
    db_session = getattr(request.state, "db_session", None)
    if db_session is not None:
        await set_user_context(db_session, ctx.user_id)
        if ctx.tenant_id is not None:
            await set_tenant_context(db_session, ctx.tenant_id)
    return ctx


@router.post("/send-otp")
async def send_otp(body: SendOtpRequest, request: Request) -> dict[str, str | int]:
    try:
        res = await _get_identity_service(request).request_otp(body.phone_e164)
    except OtpRateLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    return {
        "request_id": res.request_id,
        "expires_in_seconds": res.expires_in_seconds,
        "masked_phone": res.masked_phone,
    }


@router.post("/verify-otp")
async def verify_otp(
    body: VerifyOtpRequest, request: Request
) -> dict[str, str | int | list[str] | None]:
    svc = _get_identity_service(request)
    try:
        pair = await svc.verify_otp_and_login_async(
            phone_e164=body.phone_e164,
            request_id=body.request_id,
            otp=body.otp,
        )
    except OtpVerificationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    ctx = svc.verify_access_token(pair.access_token)
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.identity_repo.upsert_user(
                session,
                user_id=ctx.user_id,
                phone=body.phone_e164.strip(),
            )
            if body.dpdp_consent_accepted:
                await request.app.state.identity_repo.record_dpdp_consent(
                    session,
                    user_id=ctx.user_id,
                    tenant_id=ctx.tenant_id,
                    purpose="core_transport_and_care",
                    action="granted",
                    policy_version=body.policy_version,
                )
            await session.commit()
    elif body.dpdp_consent_accepted:
        from app.modules.identity.privacy_router import record_in_memory_consent

        record_in_memory_consent(
            request,
            user_id=ctx.user_id,
            purpose="core_transport_and_care",
            action="granted",
            policy_version=body.policy_version,
        )
    return {
        "access_token": pair.access_token,
        "refresh_token": pair.refresh_token,
        "token_type": pair.token_type,
        "expires_in_seconds": pair.expires_in_seconds,
        "user_id": str(ctx.user_id),
        "tenant_id": str(ctx.tenant_id) if ctx.tenant_id is not None else None,
        "roles": list(ctx.roles),
    }


@router.post("/google", response_model=GoogleLoginResponse)
async def google_login(body: GoogleLoginRequest, request: Request) -> GoogleLoginResponse:
    try:
        pair, user, roles, tenant_id = await _get_identity_service(request).verify_google_and_login(
            id_token=body.id_token,
            surface=body.surface,
            dpdp_consent_accepted=body.dpdp_consent_accepted,
        )
    except OAuthVerificationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except GoogleAuthDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if request.app.state.settings.persistence_mode == "postgres":
        async with request.app.state.session_factory() as session:
            await request.app.state.identity_repo.upsert_user(
                session,
                user_id=user.id,
                phone=user.phone,
                email=user.email,
                name=user.name or "ShravnCare User",
                google_sub=user.google_sub,
                email_verified=user.email_verified,
            )
            if body.dpdp_consent_accepted:
                await request.app.state.identity_repo.record_dpdp_consent(
                    session,
                    user_id=user.id,
                    tenant_id=tenant_id,
                    purpose="core_transport_and_care",
                    action="granted",
                )
            await session.commit()
    elif body.dpdp_consent_accepted:
        from app.modules.identity.privacy_router import record_in_memory_consent

        record_in_memory_consent(
            request,
            user_id=user.id,
            purpose="core_transport_and_care",
            action="granted",
        )
    return GoogleLoginResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        token_type=pair.token_type,
        expires_in_seconds=pair.expires_in_seconds,
        user_id=str(user.id),
        tenant_id=str(tenant_id) if tenant_id is not None else None,
        roles=list(roles),
    )


@router.post("/refresh")
async def refresh_tokens(body: RefreshRequest, request: Request) -> dict[str, str | int]:
    svc = _get_identity_service(request)
    denylist = getattr(request.app.state, "jti_denylist", None)
    cfg = request.app.state.settings
    try:
        r_ctx = svc.verify_refresh_token(body.refresh_token)
    except TokenValidationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    if denylist is not None and await denylist.is_revoked(r_ctx.jti):
        raise HTTPException(status_code=401, detail="Refresh token has been revoked")
    try:
        pair = svc.refresh_tokens(body.refresh_token)
    except TokenValidationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    if denylist is not None:
        await denylist.revoke(r_ctx.jti, ttl_seconds=cfg.jwt_refresh_token_expire_days * 86400)
    return {
        "access_token": pair.access_token,
        "refresh_token": pair.refresh_token,
        "token_type": pair.token_type,
        "expires_in_seconds": pair.expires_in_seconds,
    }


@router.post("/logout", status_code=204, response_class=Response)
async def logout(
    request: Request,
    body: LogoutRequest | None = None,
    _ctx: AuthContext = Depends(require_auth),  # noqa: B008
) -> Response:
    token = _extract_bearer(request)
    svc = _get_identity_service(request)
    cfg = request.app.state.settings
    verified_refresh_jti: str | None = None
    if body is not None and body.refresh_token:
        try:
            r_ctx = svc.verify_refresh_token(body.refresh_token)
            if r_ctx.user_id == _ctx.user_id:
                verified_refresh_jti = r_ctx.jti
        except TokenValidationError:
            pass
    svc.logout(
        token,
        refresh_token=body.refresh_token if body is not None else None,
    )
    denylist = getattr(request.app.state, "jti_denylist", None)
    if denylist is not None:
        await denylist.revoke(_ctx.jti, ttl_seconds=cfg.jwt_access_token_expire_minutes * 60)
        if verified_refresh_jti is not None:
            await denylist.revoke(
                verified_refresh_jti,
                ttl_seconds=cfg.jwt_refresh_token_expire_days * 86400,
            )
    return Response(status_code=204)


@router.get("/me")
async def me(ctx: AuthContext = Depends(require_auth)) -> dict[str, str | list[str] | None]:  # noqa: B008
    return {
        "user_id": str(ctx.user_id),
        "roles": list(ctx.roles),
        "tenant_id": str(ctx.tenant_id) if ctx.tenant_id is not None else None,
        "operator_id": str(ctx.operator_id) if ctx.operator_id is not None else None,
    }
