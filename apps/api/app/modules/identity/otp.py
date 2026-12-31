"""OTP generation, hashing, rate limiting, and constant-time verification via SmsProviderPort."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.modules.identity.schemas import OtpChallengeResult
from app.ports.shared_state import OtpStorePort
from app.ports.sms import SmsMessage, SmsProviderPort

logger = logging.getLogger(__name__)

# Uniform error message prevents phone/lockout enumeration (adversarial-sweep A2.1, A2.2)
UNIFORM_OTP_ERROR = "Invalid or expired OTP verification attempt"


class OtpVerificationError(ValueError):
    """Raised on any OTP failure with a uniform non-enumerating message."""


class OtpRateLimitError(ValueError):
    """Raised when SMS send rate limit is exceeded."""


@dataclass
class _StoredChallenge:
    request_id: str
    phone_e164: str
    otp_hash: str
    salt: str
    expires_at: datetime
    failed_attempts: int = 0
    consumed: bool = False


def mask_phone_last4(phone_e164: str) -> str:
    """Return masked phone showing only last 4 digits (A2.8 log hygiene)."""
    digits = "".join(ch for ch in phone_e164 if ch.isdigit())
    return f"****{digits[-4:]}" if len(digits) >= 4 else "****"


def _hash_otp(otp: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{otp}".encode()).hexdigest()


class OtpService:
    """OTP challenge lifecycle using SmsProviderPort (ADR-007, PM-10, A2.1/A2.2/A2.8)."""

    def __init__(
        self,
        sms_port: SmsProviderPort,
        *,
        otp_store: OtpStorePort | None = None,
        ttl_seconds: int = 300,
        max_attempts: int = 5,
        max_sends_per_window: int = 3,
        send_window_seconds: int = 600,
    ) -> None:
        self._sms = sms_port
        self._otp_store = otp_store
        self._ttl_seconds = ttl_seconds
        self._max_attempts = max_attempts
        self._max_sends_per_window = max_sends_per_window
        self._send_window_seconds = send_window_seconds
        self._challenges: dict[str, _StoredChallenge] = {}
        self._send_history: dict[str, list[datetime]] = {}

    async def send_otp(
        self,
        phone_e164: str,
        *,
        now: datetime | None = None,
    ) -> OtpChallengeResult:
        current = now or datetime.now(tz=UTC)
        if self._otp_store is not None and now is None:
            allowed = await self._otp_store.check_and_record_send(
                phone_e164, self._max_sends_per_window, self._send_window_seconds
            )
            if not allowed:
                raise OtpRateLimitError("OTP send rate limit exceeded; please retry later")
            recent: list[datetime] = []
        else:
            window_start = current - timedelta(seconds=self._send_window_seconds)
            recent = [ts for ts in self._send_history.get(phone_e164, []) if ts >= window_start]
            if len(recent) >= self._max_sends_per_window:
                raise OtpRateLimitError("OTP send rate limit exceeded; please retry later")

        otp_code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(16)
        request_id = str(uuid4())

        # Deliver via SmsProviderPort; provider failure does NOT consume send budget (PM-10)
        receipt = await self._sms.send_sms(
            SmsMessage(
                phone_e164=phone_e164,
                template_id="av_login_otp",
                variables={"otp": otp_code},
                is_otp=True,
            )
        )
        if not receipt.accepted:
            raise RuntimeError("SMS provider did not accept OTP message")

        stored = _StoredChallenge(
            request_id=request_id,
            phone_e164=phone_e164,
            otp_hash=_hash_otp(otp_code, salt),
            salt=salt,
            expires_at=current + timedelta(seconds=self._ttl_seconds),
        )
        if self._otp_store is not None:
            payload = json.dumps(
                {
                    "request_id": stored.request_id,
                    "phone_e164": stored.phone_e164,
                    "otp_hash": stored.otp_hash,
                    "salt": stored.salt,
                    "expires_at": stored.expires_at.isoformat(),
                    "failed_attempts": stored.failed_attempts,
                    "consumed": stored.consumed,
                }
            )
            await self._otp_store.save_challenge(request_id, payload, self._ttl_seconds)
        else:
            recent.append(current)
            self._send_history[phone_e164] = recent
            self._challenges[request_id] = stored
        masked = mask_phone_last4(phone_e164)
        # Never log OTP digits (A2.8)
        logger.info("OTP dispatched to %s (request_id=%s)", masked, request_id)
        return OtpChallengeResult(
            request_id=request_id,
            expires_in_seconds=self._ttl_seconds,
            masked_phone=masked,
        )

    def verify_otp(
        self,
        *,
        phone_e164: str,
        request_id: str,
        otp: str,
        now: datetime | None = None,
    ) -> bool:
        current = now or datetime.now(tz=UTC)
        # Prune expired challenges to bound memory
        expired_ids = [rid for rid, ch in self._challenges.items() if current >= ch.expires_at]
        for rid in expired_ids:
            self._challenges.pop(rid, None)

        challenge = self._challenges.get(request_id)
        salt = challenge.salt if challenge is not None else "0" * 32
        expected = challenge.otp_hash if challenge is not None else "1" * 64
        candidate_hash = _hash_otp(otp.strip(), salt)
        digest_ok = hmac.compare_digest(candidate_hash, expected)

        if (
            challenge is None
            or challenge.phone_e164 != phone_e164
            or challenge.consumed
            or current >= challenge.expires_at
            or challenge.failed_attempts >= self._max_attempts
        ):
            raise OtpVerificationError(UNIFORM_OTP_ERROR)

        if not digest_ok:
            challenge.failed_attempts += 1
            raise OtpVerificationError(UNIFORM_OTP_ERROR)

        challenge.consumed = True
        return True

    async def verify_otp_async(
        self,
        *,
        phone_e164: str,
        request_id: str,
        otp: str,
        now: datetime | None = None,
    ) -> bool:
        """Async OTP verification backed by OtpStorePort (Redis 7 in multi-worker prod)."""
        if self._otp_store is None:
            return self.verify_otp(phone_e164=phone_e164, request_id=request_id, otp=otp, now=now)
        current = now or datetime.now(tz=UTC)
        raw = await self._otp_store.get_challenge(request_id)
        challenge: _StoredChallenge | None = None
        if raw is not None:
            try:
                data = json.loads(raw)
                challenge = _StoredChallenge(
                    request_id=str(data["request_id"]),
                    phone_e164=str(data["phone_e164"]),
                    otp_hash=str(data["otp_hash"]),
                    salt=str(data["salt"]),
                    expires_at=datetime.fromisoformat(str(data["expires_at"])),
                    failed_attempts=int(data.get("failed_attempts", 0)),
                    consumed=bool(data.get("consumed", False)),
                )
            except (ValueError, KeyError, TypeError):
                challenge = None
        salt = challenge.salt if challenge is not None else "0" * 32
        expected = challenge.otp_hash if challenge is not None else "1" * 64
        candidate_hash = _hash_otp(otp.strip(), salt)
        digest_ok = hmac.compare_digest(candidate_hash, expected)
        atomic_attempts = await self._otp_store.get_failed_attempts(request_id)
        if (
            challenge is None
            or challenge.phone_e164 != phone_e164
            or challenge.consumed
            or current >= challenge.expires_at
            or max(challenge.failed_attempts, atomic_attempts) >= self._max_attempts
        ):
            raise OtpVerificationError(UNIFORM_OTP_ERROR)
        if not digest_ok:
            remaining_ttl = max(1, int((challenge.expires_at - current).total_seconds()))
            await self._otp_store.increment_failed_attempts(request_id, remaining_ttl)
            raise OtpVerificationError(UNIFORM_OTP_ERROR)
        await self._otp_store.delete_challenge(request_id)
        return True
