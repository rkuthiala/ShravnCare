# Phase 2 — Golden Booking Loop (Identity, Fleet, Booking, Dispatch, Notifications)

**Target:** Tricity Pilot (`ENABLED_MODULES=vahan`)
**Prerequisite:** Phase 1 Gate CLOSED.

---

## 1. Problem & Goal

Deliver one complete, real, end-to-end patient ambulance booking loop through the live FastAPI API with seeded Tricity data — Customer OTP login → Booking Request → Ranked Offer Dispatch → Driver Accept → Arrived → Required PIN Verification → In-Progress → Complete → SMS & Push Notifications — upholding every pre-mortem invariant (`PM-1`, `PM-2`, `PM-5`, `PM-8`, `PM-9`, `PM-10`).

## 2. In Scope / Out of Scope

- **In Scope:**
  - `identity`: `otp.py` (Redis TTL/attempts, uniform errors, no OTP logging), `jwt.py` (15m access + 7d rotating refresh + Redis JTI denylist), `router.py`, multi-role `role_grants`, auto-created platform-default `customer_memberships`.
  - `core`: `documents.py` (presigned S3 via `ObjectStoragePort`), `router.py`, tenants, institutions, operators, `tenant_vertical_entitlements`, `operator_promotions`, onboarding applications.
  - `fleet`: `gps.py` (phone heartbeats 1–3s), `ais140.py` (hardware fallback at 15s silence, 45-day grace, argon2id key hash), `staff.py` (`medical_staff_profiles` + `shift_staff` for BLS/ALS), `router.py`, exclusive shifts (`UNIQUE WHERE status='active'`), 2nd-vehicle solo-operator promotion guard (`PM-5`), 6-value `ambulance_type` enum.
  - `booking`: `state_machine.py` (`assigned → en_route → arrived → patient_verified → in_progress → completed` + `contact_lost` + `assignment_epoch` fencing), `router.py`, `trip_events` append-only ledger, customer trip reads & cancellation.
  - `dispatch`: `ranking.py` (type + BLS/ALS staff + proximity + score), `router.py`, TTL `dispatch_offers`, `SELECT ... FOR UPDATE` claim + partial-unique backstop (`PM-1`), manual dispatcher override.
  - `notifications`: `sms.py` (MSG91 + secondary failover circuit breaker), `push.py` (FCM), `consumers.py` (outbox-driven bilingual `en`/`hi` templates).
  - `audit`: Append-only `audit_logs` middleware & DPDP `consent_texts`/`user_consents` baseline.
- **Out of Scope:** Billing/Razorpay/subscriptions (Phase 3), web console UI (Phase 4), mobile UI (Phase 5).

## 3. Hexagonal Ports & Adapters Checklist (ADR-007)

- Production + Fake adapters implemented and contract-tested for:
  - `SmsProviderPort` → `adapters/msg91/` + `adapters/sms_fallback/`
  - `PushNotificationPort` → `adapters/fcm/`
  - `ObjectStoragePort` → `adapters/s3/` (local fake/MinIO)
  - `TelematicsIngestPort` → `adapters/ais140/`
  - `GeoRoutingPort` → `adapters/google_maps/` (or `osrm/`)
- Zero direct vendor SDK imports in `apps/api/app/modules/**` (verified by `check-phase-gate.py`).

## 4. Business-Logic Invariants

- PIN verification is a mandatory state (`patient_verified`); `StartTrip` rejects any trip not in `patient_verified`.
- One active shift per driver & per vehicle; one live trip per driver & per vehicle; one accepted offer per request (DB partial unique indexes + `FOR UPDATE`).
- Solo owner-driver activating a 2nd vehicle is rejected (`PROMOTION_REQUIRED`) without an approved `operator_promotions` row.
- BLS/ALS vehicles cannot receive dispatch offers without verified `medical_staff` attached on-shift.
- Cross-tenant access is impossible via RLS + API tenant interceptor; customer endpoints additionally enforce `customer_user_id == sub`.

## 5. Ordered Task Plan

1. `[M]` Migrations + services + tests for `core` (`tenants`, `institutions`, `operators`, `tenant_vertical_entitlements`, `onboarding_applications`, `operator_promotions`) and `identity` (`users`, `role_grants`, `customer_memberships`, `user_consents`, `device_tokens`, OTP/JWT/JTI).
2. `[M]` Migrations + services + tests for `fleet` (`vehicles` with 6 lowercase `ambulance_type` values, `driver_profiles`, `medical_staff_profiles`, `shifts`, `shift_staff`, partitioned `driver_heartbeats`, dual GPS + AIS-140 switchover).
3. `[L]` Migrations + services + tests for `booking` (trip state machine, `patient_verified`, `assignment_epoch`, `trip_events`, telemetry distance) and `dispatch` (ranking, TTL offers, `FOR UPDATE` claim, manual override).
4. `[M]` Migrations + outbox consumers + hexagonal adapters for `notifications` (MSG91 failover + FCM push) and `audit` (`audit_logs` append-only).
5. `[S]` End-to-end API integration test proving the complete Tricity booking loop against real Postgres + Redis with fake external adapters.

## Phase 2 Gate Checklist

- [x] All Phase 2 module files (`identity`, `core`, `fleet`, `booking`, `dispatch`, `notifications`) exist and pass `pytest` (24 passed; 83% overall incl. offline prod adapters, 87–100% on core/fleet/identity/booking/dispatch domain logic)
- [x] Zero `Any` annotations in `app/modules/**` and zero direct vendor SDK imports (ADR-007; `import-linter` 3/3 kept)
- [x] Every migration (`0001`, `0002`, `0003`) includes RLS and passes both `upgrade head` (41 tables) and `downgrade base` (0 tables, 0 enums, 0 funcs) on live PostgreSQL 16.16
- [x] End-to-end golden booking loop + live PG16 cross-tenant RLS + 2-connection `SELECT ... FOR UPDATE` offer race + append-only triggers verified as `av_app_user` (`rolsuper=f|rolbypassrls=f`)
- [x] `block-verification` (6 properties + planted-bug proofs + independent review) passed on Auth/RLS, Fleet/AIS-140, Dispatch Claim, Trip State Machine, and Hexagonal Ports
- [x] `security-audit` (OWASP/ASVS) + `docs/governance/adversarial-sweep.md` (`A2.*`) + `docs/governance/red-team.md` (`R2.*`) passed (all 10+8 Must-Fix & 9+6 Should-Fix findings remediated)
- [x] `docs/governance/anti-goals.md` verified; `senior-eng-discipline` & `diff-security-scan` passed
- [x] Module `CLAUDE.md` files authored for all completed Phase 2 modules (`audit`, `core`, `identity`, `fleet`, `booking`, `dispatch`, `notifications`)
- [x] `python scripts/check-phase-gate.py phase-02` exits `0`
