"""Dual HS256 JWT issuance, refresh rotation, and JTI denylist revocation (A2.3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt

from app.modules.identity.schemas import AuthContext, TokenPair


class TokenValidationError(ValueError):
    """Raised when a JWT is invalid, expired, wrong type, or JTI-revoked."""


class JwtService:
    """Issues 15-minute access JWTs + rotating 7-day refresh JWTs with JTI revocation."""

    def __init__(
        self,
        *,
        secret: str,
        access_expire_minutes: int = 15,
        refresh_expire_days: int = 7,
    ) -> None:
        if len(secret) < 64:
            raise ValueError("JWT secret must be at least 64 characters")
        self._secret = secret
        self._access_expire_minutes = access_expire_minutes
        self._refresh_expire_days = refresh_expire_days
        self._revoked_jtis: dict[str, datetime] = {}

    def issue_token_pair(
        self,
        *,
        user_id: UUID,
        roles: tuple[str, ...],
        tenant_id: UUID | None,
        operator_id: UUID | None = None,
        acting_on_tenant: UUID | None = None,
        org_group_id: UUID | None = None,
        now: datetime | None = None,
    ) -> TokenPair:
        current = now or datetime.now(tz=UTC)
        access_jti = str(uuid4())
        refresh_jti = str(uuid4())
        access_exp = current + timedelta(minutes=self._access_expire_minutes)
        refresh_exp = current + timedelta(days=self._refresh_expire_days)

        common_claims: dict[str, object] = {
            "sub": str(user_id),
            "roles": list(roles),
            "tenant_id": str(tenant_id) if tenant_id is not None else None,
            "operator_id": str(operator_id) if operator_id is not None else None,
            "acting_on_tenant": str(acting_on_tenant) if acting_on_tenant is not None else None,
            "org_group_id": str(org_group_id) if org_group_id is not None else None,
            "iat": int(current.timestamp()),
        }
        access_payload = {
            **common_claims,
            "jti": access_jti,
            "type": "access",
            "exp": int(access_exp.timestamp()),
        }
        refresh_payload = {
            **common_claims,
            "jti": refresh_jti,
            "type": "refresh",
            "exp": int(refresh_exp.timestamp()),
        }
        access_token = jwt.encode(access_payload, self._secret, algorithm="HS256")
        refresh_token = jwt.encode(refresh_payload, self._secret, algorithm="HS256")
        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",  # noqa: S106
            expires_in_seconds=self._access_expire_minutes * 60,
            access_jti=access_jti,
            refresh_jti=refresh_jti,
        )

    def revoke_jti(self, jti: str, expires_at: datetime | None = None) -> None:
        now = datetime.now(tz=UTC)
        expired = [k for k, v in self._revoked_jtis.items() if v <= now]
        for k in expired:
            self._revoked_jtis.pop(k, None)
        exp = expires_at or (now + timedelta(days=self._refresh_expire_days))
        self._revoked_jtis[jti] = exp

    def is_revoked(self, jti: str) -> bool:
        return jti in self._revoked_jtis

    def extract_jti(self, token: str) -> str | None:
        """Extract JTI from an already-verified HS256 JWT."""
        try:
            payload = jwt.decode(token, self._secret, algorithms=["HS256"])
        except jwt.PyJWTError:
            return None
        val = payload.get("jti")
        return str(val) if val is not None else None

    def verify_token(self, token: str, *, expected_type: str = "access") -> AuthContext:
        try:
            payload = jwt.decode(token, self._secret, algorithms=["HS256"])
        except jwt.PyJWTError as exc:
            raise TokenValidationError("Invalid or expired token") from exc

        if payload.get("type") != expected_type:
            raise TokenValidationError(f"Expected {expected_type} token")

        jti = str(payload.get("jti", ""))
        if not jti or self.is_revoked(jti):
            raise TokenValidationError("Token has been revoked")

        raw_tenant = payload.get("tenant_id")
        raw_operator = payload.get("operator_id")
        raw_acting = payload.get("acting_on_tenant")
        raw_org_group = payload.get("org_group_id")
        raw_roles = payload.get("roles")
        if not isinstance(raw_roles, list) or not all(isinstance(r, str) for r in raw_roles):
            raise TokenValidationError("Malformed roles claim")

        return AuthContext(
            user_id=UUID(str(payload["sub"])),
            roles=tuple(raw_roles),
            tenant_id=UUID(str(raw_tenant)) if raw_tenant is not None else None,
            operator_id=UUID(str(raw_operator)) if raw_operator is not None else None,
            jti=jti,
            acting_on_tenant=UUID(str(raw_acting)) if raw_acting is not None else None,
            org_group_id=UUID(str(raw_org_group)) if raw_org_group is not None else None,
        )

    def rotate_refresh_token(self, refresh_token: str) -> TokenPair:
        ctx = self.verify_token(refresh_token, expected_type="refresh")
        # Immediately revoke the consumed refresh token (rotation prevents replay)
        self.revoke_jti(ctx.jti)
        return self.issue_token_pair(
            user_id=ctx.user_id,
            roles=ctx.roles,
            tenant_id=ctx.tenant_id,
            operator_id=ctx.operator_id,
            acting_on_tenant=ctx.acting_on_tenant,
        )
