"""Hexagonal Ports for distributed shared state (Rate Limiter, JTI Denylist, OTP Store)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class RateLimiterPort(Protocol):
    """Distributed per-IP / per-key rate limiter."""

    async def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        """Return True if request is within limit, False if rate limit exceeded."""
        ...


@runtime_checkable
class JtiDenylistPort(Protocol):
    """Distributed JWT JTI revocation denylist with TTL."""

    async def revoke(self, jti: str, ttl_seconds: int) -> None:
        """Mark a JWT JTI as revoked for ttl_seconds."""
        ...

    async def is_revoked(self, jti: str) -> bool:
        """Return True if the JWT JTI has been revoked."""
        ...


@runtime_checkable
class OtpStorePort(Protocol):
    """Distributed TTL-backed OTP challenge store with atomic send-rate & attempt lockout."""

    async def save_challenge(
        self, phone_e164: str, payload_json: str, ttl_seconds: int
    ) -> None: ...

    async def get_challenge(self, phone_e164: str) -> str | None: ...

    async def delete_challenge(self, phone_e164: str) -> None: ...

    async def check_and_record_send(
        self, phone_e164: str, max_sends: int, window_seconds: int
    ) -> bool:
        """Atomically check & increment per-phone OTP send budget across workers."""
        ...

    async def increment_failed_attempts(self, request_id: str, ttl_seconds: int) -> int:
        """Atomically increment failed verification attempts for a challenge across workers."""
        ...

    async def get_failed_attempts(self, request_id: str) -> int:
        """Return current failed verification attempts for a challenge."""
        ...
