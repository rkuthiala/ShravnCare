"""Deterministic in-memory fake adapters for RateLimiterPort, JtiDenylistPort, OtpStorePort."""

from __future__ import annotations

from collections import deque
from time import monotonic


class InMemoryRateLimiter:
    """Process-local sliding-window rate limiter for offline unit tests."""

    def __init__(self, max_buckets: int = 4096) -> None:
        self._max_buckets = max_buckets
        self._buckets: dict[str, deque[float]] = {}

    async def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        now = monotonic()
        if key not in self._buckets and len(self._buckets) >= self._max_buckets:
            self._buckets.clear()
        dq = self._buckets.setdefault(key, deque())
        while dq and now - dq[0] > float(window_seconds):
            dq.popleft()
        if len(dq) >= limit:
            return False
        dq.append(now)
        return True


class InMemoryJtiDenylist:
    """Process-local JTI revocation set for offline unit tests."""

    def __init__(self) -> None:
        self._revoked: dict[str, float] = {}

    async def revoke(self, jti: str, ttl_seconds: int) -> None:
        self._revoked[jti] = monotonic() + max(1, ttl_seconds)

    async def is_revoked(self, jti: str) -> bool:
        exp = self._revoked.get(jti)
        if exp is None:
            return False
        if monotonic() >= exp:
            self._revoked.pop(jti, None)
            return False
        return True


class InMemoryOtpStore:
    """Process-local TTL-backed OTP store for offline unit tests."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[str, float]] = {}
        self._sends: dict[str, deque[float]] = {}
        self._attempts: dict[str, tuple[int, float]] = {}

    async def save_challenge(self, phone_e164: str, payload_json: str, ttl_seconds: int) -> None:
        self._items[phone_e164] = (payload_json, monotonic() + max(1, ttl_seconds))

    async def get_challenge(self, phone_e164: str) -> str | None:
        row = self._items.get(phone_e164)
        if row is None:
            return None
        payload, exp = row
        if monotonic() >= exp:
            self._items.pop(phone_e164, None)
            return None
        return payload

    async def delete_challenge(self, phone_e164: str) -> None:
        self._items.pop(phone_e164, None)
        self._attempts.pop(phone_e164, None)

    async def check_and_record_send(
        self, phone_e164: str, max_sends: int, window_seconds: int
    ) -> bool:
        now = monotonic()
        dq = self._sends.setdefault(phone_e164, deque())
        while dq and now - dq[0] > float(window_seconds):
            dq.popleft()
        if len(dq) >= max_sends:
            return False
        dq.append(now)
        return True

    async def increment_failed_attempts(self, request_id: str, ttl_seconds: int) -> int:
        now = monotonic()
        count, exp = self._attempts.get(request_id, (0, now + max(1, ttl_seconds)))
        if now >= exp:
            count = 0
            exp = now + max(1, ttl_seconds)
        count += 1
        self._attempts[request_id] = (count, exp)
        return count

    async def get_failed_attempts(self, request_id: str) -> int:
        row = self._attempts.get(request_id)
        if row is None or monotonic() >= row[1]:
            self._attempts.pop(request_id, None)
            return 0
        return row[0]
