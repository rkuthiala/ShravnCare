"""Public DTOs for the identity module (ADR-001, SCHEMA.md §2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class ActorRole(StrEnum):
    CUSTOMER = "customer"
    DRIVER = "driver"
    MEDICAL_STAFF = "medical_staff"
    OPERATOR_OWNER = "operator_owner"
    DISPATCHER = "dispatcher"
    FLEET_MANAGER = "fleet_manager"
    INSTITUTION_ADMIN = "institution_admin"
    HOSPITAL_GROUP_ADMIN = "hospital_group_admin"
    PLATFORM_APPROVALS = "platform_approvals"
    PLATFORM_FINANCE = "platform_finance"
    PLATFORM_OPS = "platform_ops"
    RELATIONSHIP_MANAGER = "relationship_manager"
    MASTER_ADMIN = "master_admin"
    SYSTEM = "system"


class UserStanding(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    OFFBOARDED = "offboarded"


@dataclass(frozen=True, slots=True)
class IdentityModuleStatus:
    module: str = "identity"
    implemented: bool = True


@dataclass(frozen=True, slots=True)
class UserDTO:
    id: UUID
    phone: str | None
    email: str | None
    name: str
    preferred_language: str = "en"
    standing: UserStanding = UserStanding.ACTIVE
    google_sub: str | None = None
    email_verified: bool = False


@dataclass(frozen=True, slots=True)
class AuthContext:
    user_id: UUID
    roles: tuple[str, ...]
    tenant_id: UUID | None
    operator_id: UUID | None
    jti: str
    acting_on_tenant: UUID | None = None
    org_group_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str
    token_type: str
    expires_in_seconds: int
    access_jti: str
    refresh_jti: str


@dataclass(frozen=True, slots=True)
class OtpChallengeResult:
    request_id: str
    expires_in_seconds: int
    masked_phone: str


@dataclass(frozen=True, slots=True)
class SignupConsentInput:
    consent_text_id: UUID
    purpose: str
    accepted: bool


@dataclass(frozen=True, slots=True)
class CustomerMembershipDTO:
    id: UUID
    user_id: UUID
    tenant_id: UUID
    is_platform_default: bool
    status: str
    created_at: datetime
