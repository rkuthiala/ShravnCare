# Module: `identity`

**Layer:** Layer 1 Shared Platform Core (above `core`).

## Public Interface
- `otp.py`: `OtpService` — 6-digit OTP via `SmsProviderPort`, salted SHA-256 hash, constant-time verify, 5-attempt lockout, uniform non-enumerating errors (`A2.1`/`A2.2`), never logs OTP digits (`A2.8`).
- `jwt.py`: `JwtService` — 15m HS256 access + 7d rotating refresh tokens with JTI denylist revocation (`A2.3`).
- `service.py`: `IdentityService` — `register_user` (auto-creates platform-default membership + DPDP consent), `grant_role`, `request_otp`, `verify_otp_and_login`, `verify_access_token`, `refresh_tokens`, `logout`.
- `router.py`: `/v1/auth/{send-otp,verify-otp,refresh,logout,me}` and `require_auth` FastAPI dependency (verifies active non-revoked JWT and binds RLS `app.tenant_context`).

## Invariants
- Revoked access/refresh JTIs are immediately rejected (`401`).
- Suspended/offboarded users cannot refresh or use existing access tokens.
- Provider SMS failures do not consume user send rate-limit budget (`PM-10`).
