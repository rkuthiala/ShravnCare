"""Production Google OAuth ID-token verifier implementing OAuthProviderPort (ADR-007)."""

from __future__ import annotations

import time

import httpx

from app.ports.oauth import OAuthIdentity, OAuthVerificationError

_ALLOWED_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})


class GoogleOAuthAdapter:
    """Verifies Google ID tokens against Google tokeninfo with strict iss/aud/exp/email checks."""

    def __init__(
        self,
        *,
        client_id: str,
        tokeninfo_url: str = "https://oauth2.googleapis.com/tokeninfo",
        timeout_seconds: float = 8.0,
    ) -> None:
        if not client_id.strip():
            raise ValueError("GOOGLE_OAUTH_CLIENT_ID must be non-empty")
        if not tokeninfo_url.startswith("https://"):
            raise ValueError("Google tokeninfo_url must use https://")
        self._client_id = client_id.strip()
        self._tokeninfo_url = tokeninfo_url
        self._timeout = timeout_seconds

    async def verify_id_token(self, id_token: str) -> OAuthIdentity:
        token = id_token.strip()
        if not token or len(token) < 20:
            raise OAuthVerificationError("Invalid Google ID token")

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(self._tokeninfo_url, params={"id_token": token})
        except httpx.HTTPError:
            raise OAuthVerificationError("Google token verification service unavailable") from None

        if resp.status_code != 200:
            raise OAuthVerificationError("Google ID token rejected")

        try:
            data = resp.json()
        except ValueError:
            raise OAuthVerificationError("Malformed Google tokeninfo response") from None

        if not isinstance(data, dict):
            raise OAuthVerificationError("Unexpected Google tokeninfo payload")

        iss = str(data.get("iss", "")).strip()
        aud = str(data.get("aud", "")).strip()
        sub = str(data.get("sub", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        name = str(data.get("name", "")).strip() or email.split("@")[0]
        pic_raw = data.get("picture")
        picture_url = str(pic_raw).strip() if isinstance(pic_raw, str) and pic_raw.strip() else None

        if iss not in _ALLOWED_ISSUERS:
            raise OAuthVerificationError("Invalid Google token issuer")
        if aud != self._client_id:
            raise OAuthVerificationError("Google token audience mismatch")

        try:
            exp_ts = int(str(data.get("exp", "0")))
        except ValueError:
            raise OAuthVerificationError("Invalid Google token expiry") from None
        if exp_ts <= int(time.time()):
            raise OAuthVerificationError("Google ID token expired")

        raw_verified = data.get("email_verified")
        email_verified = raw_verified is True or str(raw_verified).lower() == "true"

        if not sub or not email:
            raise OAuthVerificationError("Google token missing subject or email")

        return OAuthIdentity(
            provider="google",
            subject=sub,
            email=email,
            email_verified=email_verified,
            name=name,
            picture_url=picture_url,
        )
