"""OAuth identity verification hexagonal port (ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class OAuthVerificationError(ValueError):
    """Raised when an OAuth ID token is invalid, expired, wrong audience, or unverified."""


@dataclass(frozen=True, slots=True)
class OAuthIdentity:
    provider: str
    subject: str
    email: str
    email_verified: bool
    name: str
    picture_url: str | None = None


@runtime_checkable
class OAuthProviderPort(Protocol):
    async def verify_id_token(self, id_token: str) -> OAuthIdentity: ...
