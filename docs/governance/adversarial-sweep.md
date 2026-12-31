# Adversarial Sweep [ADV]

A structured pass through the codebase and running system looking for exploitable weaknesses. Run at the end of every phase.

Each item has: attack vector · what to test · pass condition.

---

## How to run

1. Open a terminal with the staging environment running (`make dev` or staging URL)
2. Work through each section below for the current phase
3. Record result (Pass / Fail / N/A) and date in the record table at the bottom
4. A phase gate cannot close with any Fail

---

## Phase 1 — Baseline

| # | Vector | Test | Pass condition |
|---|---|---|---|
| A1.1 | Open ports | `nmap localhost` | Only 8000, 5432, 6379 reachable from host |
| A1.2 | CORS wildcard | `curl -H "Origin: https://evil.com" http://localhost:8000/health` | No `Access-Control-Allow-Origin: *` header |
| A1.3 | Short JWT secret | Set `JWT_SECRET=abc` in `.env`, start API | API refuses to start with `RuntimeError` |
| A1.4 | Missing DATABASE_URL | Unset `DATABASE_URL`, start API | API refuses to start with `RuntimeError` |

---

## Phase 2 — Auth & Dispatch

| # | Vector | Test | Pass condition |
|---|---|---|---|
| A2.1 | OTP brute force | Send 6 OTP verify attempts with wrong code | 6th attempt returns locked error (same shape as wrong code — not revealing which) |
| A2.2 | OTP enumeration | Send OTP to unregistered phone; verify with wrong code | Error response identical to registered phone (cannot enumerate) |
| A2.3 | JWT replay after logout | Call `POST /v1/auth/logout`; use old access token on privileged route | 401 — JTI denylisted |
| A2.4 | Cross-tenant trip access | Tenant A JWT; call `GET /v1/trips/{trip_id_belonging_to_tenant_B}` | 403 or 404 — not tenant B's data |
| A2.5 | Client-supplied fare | `POST /v1/requests` with body `{"fare_paise": 1}` | Returned `fare_estimate_paise` is server-computed, not 1 |
| A2.6 | Skip PIN | Trip in `arrived` state; call `POST /v1/trips/{id}/start` directly | 422 — cannot transition without `patient_verified` |
| A2.7 | Duplicate dispatch accept | Two concurrent `POST /v1/offers/{id}/accept` calls | Exactly one 200; other returns 409 — not 500 |
| A2.8 | OTP in logs | Trigger an OTP send; search logs | No OTP digits in any log line (grep: `grep -i "otp\|123456\|verify" logs/`) |
| A2.9 | Staff bypass on BLS | `POST /v1/shifts` for BLS vehicle without staff_ids | 422 — staff required for BLS |
| A2.10 | Cross-tenant GPS | Driver A is on trip; patient B calls `GET /v1/ws/gps/{driver_A_trip_id}` | WebSocket connection rejected (401/403) |

---

## Phase 3 — Payments & Billing

| # | Vector | Test | Pass condition |
|---|---|---|---|
| A3.1 | Webhook HMAC missing | POST to `/v1/webhooks/razorpay` without `X-Razorpay-Signature` | 401 — no processing |
| A3.2 | Webhook HMAC wrong secret | POST with valid body but wrong HMAC | 401 — constant-time comparison, no timing oracle |
| A3.3 | Webhook replay | Send exact same webhook payload twice | Second call: 200 (idempotent), no second ledger entry |
| A3.4 | Cash GPS spoof — coordinates | `POST /v1/trips/{id}/cash-collected` with lat/lng 10km from destination | 422 — distance too large |
| A3.5 | Cash GPS spoof — body manipulation | Set `distance_m: 0` in request body directly | Server ignores body distance; computes from heartbeats |
| A3.6 | Fare mutation after snapshot | Attempt `PATCH /v1/trips/{id}` with new `fare_paise` | 405 or 422 — fare snapshot is immutable |
| A3.7 | Negative settlement | Manufacture scenario where cash fees > digital share | Settlement net = 0; shortfall invoice created; no negative payout |
| A3.8 | Double billing run | Call `RunBilling(tenant, period)` twice concurrently | Exactly one invoice created (unique constraint) |
| A3.9 | Manual payment double-debit | Grace period active; send manual payment and let retry job fire simultaneously | Payment recorded once; retry job revoked |

---

## Phase 4 — Web Console

| # | Vector | Test | Pass condition |
|---|---|---|---|
| A4.1 | Role guard: driver accesses admin | Authenticate as driver; navigate to `/admin` | API returns 403; UI shows error |
| A4.2 | Token in localStorage | After login, open browser DevTools → Application → Local Storage | No token present; only in httpOnly cookie |
| A4.3 | CORS in staging | `curl -H "Origin: https://evil.com" https://staging.aarogyavahan.in/v1/health` | No wildcard CORS header |
| A4.4 | WebSocket without channel token | Connect to `wss://…/v1/ws/dispatch` without auth | Connection rejected immediately |
| A4.5 | Dispatcher assigns frozen tenant vehicle | Mark tenant as frozen; attempt manual assign via console | Returns 409 with clear "tenant suspended" message |
| A4.6 | XSS in document rejection reason | Submit rejection reason with `<script>alert(1)</script>` | Stored as escaped text; no script execution |

---

## Phase 5 — Mobile

| # | Vector | Test | Pass condition |
|---|---|---|---|
| A5.1 | APK secrets scan | Run `apkleaks` or `truffleHog` on the built APK | Zero secrets found (no API URLs pointing to prod, no keys) |
| A5.2 | Token storage | Use `adb backup` on a rooted test device | flutter_secure_storage contents not in backup |
| A5.3 | Cash GPS server bypass | Use Postman to call `POST /v1/trips/{id}/cash-collected` with manipulated lat/lng | Server-side Haversine rejects — same as A3.4 |
| A5.4 | Double booking | Patient calls `CreateRequest` twice before first offer expires | Second request returns 409 or 422 — not a new trip |
| A5.5 | Driver GPS manipulation | Send heartbeats with coordinates that teleport 5km/s | Server detects impossible movement; marks heartbeats as suspect; does not update authoritative position |
| A5.6 | DPDP consent bypass | Call `POST /v1/requests` directly via Postman without consent on file | 422 — `location_consent` required |

---

## Sweep Record

| Phase | Date | Conductor | Failures | Status |
|---|---|---|---|---|
| Phase 1 | — | — | — | ⬜ |
| Phase 2 | — | — | — | ⬜ |
| Phase 3 | — | — | — | ⬜ |
| Phase 4 | — | — | — | ⬜ |
| Phase 5 | — | — | — | ⬜ |
