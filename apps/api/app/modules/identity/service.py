"""Identity service: user registry, multi-role grants, OTP+JWT auth, DPDP consent."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from app.modules.core.schemas import AuditSink
from app.modules.identity.jwt import JwtService, TokenValidationError
from app.modules.identity.otp import UNIFORM_OTP_ERROR, OtpService, OtpVerificationError
from app.modules.identity.schemas import (
    ActorRole,
    AuthContext,
    CustomerMembershipDTO,
    IdentityModuleStatus,
    OtpChallengeResult,
    SignupConsentInput,
    TokenPair,
    UserDTO,
    UserStanding,
)
from app.ports.oauth import OAuthProviderPort, OAuthVerificationError


class GoogleAuthDeniedError(PermissionError):
    """Raised when a Google account lacks console staff authorization."""


_NON_STAFF_ROLES = frozenset({ActorRole.CUSTOMER, ActorRole.DRIVER, ActorRole.MEDICAL_STAFF})


class IdentityService:
    """Manages users, multi-role grants, OTP login, JWT rotation/revocation, and consents."""

    def __init__(
        self,
        *,
        otp_service: OtpService,
        jwt_service: JwtService,
        platform_tenant_id: UUID,
        audit_sink: AuditSink | None = None,
        oauth_port: OAuthProviderPort | None = None,
    ) -> None:
        self._otp = otp_service
        self._jwt = jwt_service
        self._platform_tenant_id = platform_tenant_id
        self._audit = audit_sink
        self._oauth = oauth_port
        self._users: dict[UUID, UserDTO] = {}
        self._phone_to_user: dict[str, UUID] = {}
        self._email_to_user: dict[str, UUID] = {}
        self._google_sub_to_user: dict[str, UUID] = {}
        self._role_grants: dict[UUID, list[tuple[ActorRole, UUID | None, UUID | None]]] = {}
        self._memberships: dict[UUID, list[CustomerMembershipDTO]] = {}
        self._consents: dict[UUID, list[SignupConsentInput]] = {}

    def get_status(self) -> IdentityModuleStatus:
        return IdentityModuleStatus(module="identity", implemented=True)

    def register_user(
        self,
        *,
        phone: str | None,
        name: str,
        email: str | None = None,
        preferred_language: str = "en",
        roles: tuple[ActorRole, ...] = (ActorRole.CUSTOMER,),
        tenant_id: UUID | None = None,
        operator_id: UUID | None = None,
        consents: tuple[SignupConsentInput, ...] = (),
        granted_by: UUID | None = None,
    ) -> UserDTO:
        if preferred_language not in ("en", "hi"):
            raise ValueError("preferred_language must be 'en' or 'hi'")
        if phone and phone in self._phone_to_user:
            raise ValueError("Phone already registered")
        if consents and not all(c.accepted for c in consents):
            raise ValueError("Required DPDP consent must be explicitly accepted")

        user = UserDTO(
            id=uuid4(),
            phone=phone,
            email=email,
            name=name.strip(),
            preferred_language=preferred_language,
            standing=UserStanding.ACTIVE,
        )
        self._users[user.id] = user
        if phone:
            self._phone_to_user[phone] = user.id
        if email:
            self._email_to_user[email.strip().lower()] = user.id

        # Auto-create platform-default customer membership (SCHEMA.md §2 G8 fix)
        default_membership = CustomerMembershipDTO(
            id=uuid4(),
            user_id=user.id,
            tenant_id=self._platform_tenant_id,
            is_platform_default=True,
            status="active",
            created_at=datetime.now(tz=UTC),
        )
        self._memberships[user.id] = [default_membership]
        self._consents[user.id] = list(consents)
        self._role_grants[user.id] = [
            (role, tenant_id or self._platform_tenant_id, operator_id) for role in roles
        ]

        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant_id or self._platform_tenant_id,
                actor_user_id=granted_by or user.id,
                actor_role=roles[0].value if roles else ActorRole.CUSTOMER.value,
                action="identity.user_registered",
                resource_type="user",
                resource_id=user.id,
                metadata={
                    "consent_count": len(consents),
                    "roles": ",".join(r.value for r in roles),
                },
            )
        return user

    def grant_role(
        self,
        *,
        user_id: UUID,
        role: ActorRole,
        tenant_id: UUID | None,
        operator_id: UUID | None = None,
    ) -> None:
        if user_id not in self._users:
            raise KeyError(f"User not found: {user_id}")
        grants = self._role_grants.setdefault(user_id, [])
        entry = (role, tenant_id, operator_id)
        if entry not in grants:
            grants.append(entry)

    def get_user_roles(self, user_id: UUID) -> tuple[str, ...]:
        return tuple(dict.fromkeys(r.value for r, _, _ in self._role_grants.get(user_id, [])))

    async def request_otp(self, phone_e164: str) -> OtpChallengeResult:
        return await self._otp.send_otp(phone_e164)

    def verify_otp_and_login(
        self,
        *,
        phone_e164: str,
        request_id: str,
        otp: str,
    ) -> TokenPair:
        # Always verify OTP first; if user unregistered or suspended, raise identical error (A2.2)
        self._otp.verify_otp(phone_e164=phone_e164, request_id=request_id, otp=otp)
        user_id = self._phone_to_user.get(phone_e164)
        if user_id is None:
            raise OtpVerificationError(UNIFORM_OTP_ERROR)
        user = self._users[user_id]
        if user.standing != UserStanding.ACTIVE:
            raise OtpVerificationError(UNIFORM_OTP_ERROR)

        grants = self._role_grants.get(user_id, [])
        roles = tuple(dict.fromkeys(r.value for r, _, _ in grants)) or (ActorRole.CUSTOMER.value,)
        primary_tenant = grants[0][1] if grants else self._platform_tenant_id
        primary_operator = grants[0][2] if grants else None

        return self._jwt.issue_token_pair(
            user_id=user.id,
            roles=roles,
            tenant_id=primary_tenant,
            operator_id=primary_operator,
        )

    async def verify_google_and_login(
        self,
        *,
        id_token: str,
        surface: Literal["console", "customer"] = "console",
        dpdp_consent_accepted: bool = False,
    ) -> tuple[TokenPair, UserDTO, tuple[str, ...], UUID | None]:
        """Verify Google ID token via OAuthProviderPort with strict anti-escalation rules."""
        if self._oauth is None:
            raise OAuthVerificationError("Google OAuth is not configured")

        identity = await self._oauth.verify_id_token(id_token)
        if not identity.email_verified:
            raise OAuthVerificationError("Google email address is not verified")

        normalized_email = identity.email.strip().lower()
        user_id = self._google_sub_to_user.get(identity.subject)
        if user_id is None:
            user_id = self._email_to_user.get(normalized_email)
            if user_id is not None:
                self._google_sub_to_user[identity.subject] = user_id

        if user_id is None:
            if surface == "console":
                raise GoogleAuthDeniedError(
                    "This Google account is not authorized for operations console access."
                )
            if not dpdp_consent_accepted:
                raise ValueError("DPDP consent must be explicitly accepted for new customer signup")
            user = self.register_user(
                phone=None,
                name=identity.name,
                email=normalized_email,
                roles=(ActorRole.CUSTOMER,),
                consents=(
                    SignupConsentInput(
                        consent_text_id=uuid4(),
                        purpose="emergency_dispatch",
                        accepted=True,
                    ),
                ),
            )
            user_id = user.id
            self._google_sub_to_user[identity.subject] = user_id

        user = self._users[user_id]
        if user.google_sub != identity.subject or not user.email_verified:
            from dataclasses import replace

            user = replace(
                user,
                google_sub=identity.subject,
                email_verified=bool(identity.email_verified),
            )
            self._users[user_id] = user
        if user.standing != UserStanding.ACTIVE:
            raise GoogleAuthDeniedError("User account is suspended or inactive")

        grants = self._role_grants.get(user_id, [])
        if surface == "console":
            has_staff_role = any(role not in _NON_STAFF_ROLES for role, _, _ in grants)
            if not has_staff_role:
                raise GoogleAuthDeniedError(
                    "This Google account does not hold an active console staff role."
                )

        roles = tuple(dict.fromkeys(r.value for r, _, _ in grants)) or (ActorRole.CUSTOMER.value,)
        primary_tenant = grants[0][1] if grants else self._platform_tenant_id
        primary_operator = grants[0][2] if grants else None

        pair = self._jwt.issue_token_pair(
            user_id=user.id,
            roles=roles,
            tenant_id=primary_tenant,
            operator_id=primary_operator,
        )
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=primary_tenant,
                actor_user_id=user.id,
                actor_role=roles[0],
                action="auth.google_login",
                resource_type="session",
                resource_id=user.id,
                metadata={"provider": "google", "surface": surface},
            )
        return pair, user, roles, primary_tenant

    async def verify_otp_and_login_async(
        self,
        *,
        phone_e164: str,
        request_id: str,
        otp: str,
    ) -> TokenPair:
        """Async OTP verification + login supporting distributed RedisOtpStore."""
        await self._otp.verify_otp_async(phone_e164=phone_e164, request_id=request_id, otp=otp)
        user_id = self._phone_to_user.get(phone_e164)
        if user_id is None:
            raise OtpVerificationError(UNIFORM_OTP_ERROR)
        user = self._users[user_id]
        if user.standing != UserStanding.ACTIVE:
            raise OtpVerificationError(UNIFORM_OTP_ERROR)
        grants = self._role_grants.get(user_id, [])
        roles = tuple(dict.fromkeys(r.value for r, _, _ in grants)) or (ActorRole.CUSTOMER.value,)
        primary_tenant = grants[0][1] if grants else self._platform_tenant_id
        primary_operator = grants[0][2] if grants else None
        return self._jwt.issue_token_pair(
            user_id=user.id,
            roles=roles,
            tenant_id=primary_tenant,
            operator_id=primary_operator,
        )

    def verify_refresh_token(self, refresh_token: str) -> AuthContext:
        return self._jwt.verify_token(refresh_token, expected_type="refresh")

    def verify_access_token(self, token: str) -> AuthContext:
        ctx = self._jwt.verify_token(token, expected_type="access")
        user = self._users.get(ctx.user_id)
        if user is not None and user.standing != UserStanding.ACTIVE:
            raise TokenValidationError("User account is not active")
        return ctx

    def refresh_tokens(self, refresh_token: str) -> TokenPair:
        ctx = self._jwt.verify_token(refresh_token, expected_type="refresh")
        user = self._users.get(ctx.user_id)
        if user is not None and user.standing != UserStanding.ACTIVE:
            raise TokenValidationError("User account is not active")
        # Recompute live role grants so revoked roles never survive refresh rotation
        grants = self._role_grants.get(ctx.user_id, [])
        live_roles = (
            tuple(dict.fromkeys(r.value for r, _, _ in grants))
            if grants
            else (ActorRole.CUSTOMER.value,)
        )
        primary_tenant = grants[0][1] if grants else ctx.tenant_id
        primary_operator = grants[0][2] if grants else ctx.operator_id
        self._jwt.revoke_jti(ctx.jti)
        return self._jwt.issue_token_pair(
            user_id=ctx.user_id,
            roles=live_roles,
            tenant_id=primary_tenant,
            operator_id=primary_operator,
            acting_on_tenant=ctx.acting_on_tenant,
        )

    def logout(self, access_token: str, refresh_token: str | None = None) -> None:
        ctx = self._jwt.verify_token(access_token, expected_type="access")
        self._jwt.revoke_jti(ctx.jti)
        if refresh_token:
            try:
                r_ctx = self._jwt.verify_token(refresh_token, expected_type="refresh")
                if r_ctx.user_id == ctx.user_id:
                    self._jwt.revoke_jti(r_ctx.jti)
            except TokenValidationError:
                pass
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=ctx.tenant_id,
                actor_user_id=ctx.user_id,
                actor_role=ctx.roles[0] if ctx.roles else ActorRole.CUSTOMER.value,
                action="identity.logout",
                resource_type="session",
                resource_id=ctx.user_id,
                metadata={"revoked_jti": ctx.jti},
            )
