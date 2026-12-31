# AarogyaVahan — ARCHITECTURE

**Status:** Founding document for the ground-up rebuild. The predecessor codebase is dead; its forensic record lives in `docs/forensics/01–05`. Where this document constrains a decision because of a predecessor failure, it cites the pre-mortem requirement (PM-1 … PM-10, `docs/forensics/05-premortem.md`) or autopsy root cause (RC1 … RC5, `docs/forensics/04-autopsy.md`).

**Product:** B2B2C SaaS for patient transport and ambulance management in India. Institutions (hospitals, clinics, diagnostic centres) contract the platform; patients book; ambulance owners supply vehicles; operators/dispatchers manage; drivers run trips. Revenue: (1) per-ambulance-type one-time onboarding fee paid at vehicle registration submission, (2) per-ambulance per-month subscription, (3) per-trip platform fee. Structural rule: an owner-driver operating more than one ambulance must be promoted to institution status — enforced in data and logic (see Billing module and `SCHEMA.md §operator_promotions`).

**Ecosystem & Boundary Extensions:**
- **Modular Ecosystem (`docs/decisions/ADR-006-modular-ecosystem-verticals.md`):** Layer 1 Shared Platform Core (`core`, `identity`, `billing`, `notifications`, `audit`, `reporting`) + Layer 2 Vertical-Aware Domain Layer (`fleet`, `booking`, `dispatch` + future vertical plugins) gated by `vertical_code` (`vahan | seva | doot | homecare`), `ENABLED_MODULES`, and `tenant_vertical_entitlements`.
- **Hexagonal 3rd-Party Ports & Adapters (`docs/decisions/ADR-007-hexagonal-third-party-ports-adapters.md`):** All external/3rd-party integrations live behind typed `Protocol` ports (`apps/api/app/ports/`) and provider adapters (`apps/api/app/adapters/<provider>/`), wired via `apps/api/app/container.py`. Direct vendor SDK imports inside `apps/api/app/modules/**` are banned in CI.
- **Merged `AarogyaSeva` + `ShravnCare` Connected Vertical (`docs/decisions/ADR-008-seva-shravan-care-connected-vertical.md` & `docs/specs/vertical-seva.md`):** Locks the post-launch expansion blueprint merging Home/ShravnCare, AarogyaSeva, and Paid Clinical Rapid-Response (Tiers 3–5) under `vertical_code = 'seva'` (medicine delivery permanently cut; lay-volunteer triage & Raksha Doot ring-fenced for a separate future Section 8 track).

---

## 1. Topology: modular monolith with service-ready seams

**Decision:** one deployable backend (Python 3.12 / FastAPI / PostgreSQL 16 / Redis), structured as nine internal modules with enforced boundaries, plus a separate worker process (same codebase, different entrypoint) for jobs and the outbox relay, and a thin realtime gateway.

**Why not microservices now:**
- The predecessor died of *integration debt with zero integration* (RC2): three imagined backends, no contracts. The corrective is fewer moving parts and one enforced contract — not a service mesh.
- Team size and stage: a monolith with transactional consistency lets PM-1/PM-3 invariants (DB constraints, transaction-local outbox) be *simple*. Distributed sagas everywhere would reintroduce, at higher cost, exactly the consistency failures of `_forensics/05 F3/F8`.
- Emergency-grade latency favors in-process module calls over network hops for the dispatch path.

**Why the seams must be real anyway:**
- Dispatch (latency-critical, surge-scaled — PM-6) and Billing (batch, correctness-critical, PCI-adjacent) have opposite scaling profiles and are the first extraction candidates.
- Seam mechanics, enforced from day one:
  1. Each module is a Python package `app/modules/<name>/` exposing **only** `service.py` (commands/queries), `events.py` (published event types), and `schemas.py` (DTOs). Internals (`models.py`, `repo.py`, `logic/`) are private.
  2. **import-linter** in CI forbids cross-module imports except `modules.<x>.service|events|schemas` (the predecessor relied on discipline; discipline slipped where money moved — `_forensics/02 §4.2`).
  3. Modules never share ORM objects across the boundary — DTOs only — and never touch another module's tables (schema ownership in `SCHEMA.md`).
  4. Inter-module *reactions* go through domain events on the outbox, even in-process (PM-3). Synchronous cross-module calls are allowed only for queries and same-transaction command composition explicitly listed in each module's interface.
  5. One **OpenAPI document generated from code** is the only client contract; TypeScript and Dart clients are generated in CI; a contract-drift check fails the build. (Kills RC2/C1–C5 permanently.)

**Deployables:**

| Process | Contents | Scaling |
|---|---|---|
| `api` | FastAPI app, all module routers | horizontal, per-region cells (PM-6) |
| `worker` | Celery + Redis worker & beat (`apps/api/app/worker/beat_schedule.py`, `jobs/reconciliation.py`): outbox relay, sweepers, billing runs, reconciliation, dunning, notification senders *(EventBridge + SQS is a future scale-out option)* | queue-depth scaled |
| `realtime-gw` | WebSocket fan-out fed by Redis pub/sub (which is fed by the outbox relay) | per-region |
| `web` (React) / `mobile` (Flutter) | generated API clients only; **no mock layer in production builds** (RC1) | static / stores |

**Golden rule inherited from the autopsy:** *one booking end-to-end before any second surface.* Build order: Identity → Core/Tenancy (minimal) → Fleet (minimal) → Booking → Dispatch → Notifications (one channel) → Billing → consoles. Every milestone is demonstrated through the real API with seeded data — demo mode as a build flag is banned (RC1).

---

## 2. Module map

Each module: **Responsibility · Owned entities (see SCHEMA.md) · Public interface · Must never reach into.**

### 2.1 Core / Tenancy
- **Responsibility:** tenant lifecycle (institutions and solo-operator micro-tenants), onboarding applications and document verification, operator aggregates, the **owner-driver→institution promotion** state machine, offboarding sagas (PM-7).
- **Owns:** `tenants`, `institutions`, `operators`, `operator_promotions`, `onboarding_applications`, `application_documents`, `offboarding_cases`, `offboarding_steps`.
- **Public interface:** commands `SubmitApplication`, `ReviewApplication(approve|clarify|reject)`, `ActivateTenant`, `OpenPromotionCase`, `ApprovePromotion`, `StartOffboarding`, `AdvanceOffboardingStep`; queries `GetTenant`, `GetOperator`, `ListApplications`; events `TenantActivated`, `OperatorPromoted`, `TenantOffboardingStarted/Completed`, `ApplicationApproved`.
- **Never reaches into:** trip/dispatch tables (drain steps *call* Booking's public drain command); billing internals (emits events; Billing reacts — e.g. `ApplicationApproved` → onboarding invoice).

### 2.2 Identity & Access
- **Responsibility:** persons, role grants (multi-role per person — fixes the predecessor's single-role token blocking owner-drivers, `_forensics/02 §5`), phone-OTP and console credentials, JWT issuance with rotation + JTI revocation (predecessor TODO F13, PM-7/F7), customer↔tenant memberships incl. approval, consent records.
- **Owns:** `users`, `role_grants`, `customer_memberships`, `user_consents`, `device_tokens` (registration only; sending is Notifications), `console_credentials`. OTP/attempt state and JTI denylist live in Redis (salvaged design — see §6).
- **Public interface:** commands `SendOtp`, `VerifyOtp`, `Refresh`, `RevokeSessions`, `GrantRole`, `RevokeRole`, `RequestMembership`, `ApproveMembership`, `RecordConsent`; queries `GetUser`, `ResolveAccessContext(jwt)`; events `UserCreated`, `MembershipApproved`, `RoleGranted/Revoked`, `ConsentRecorded/Withdrawn`.
- **Never reaches into:** any domain table to "check business state" at login beyond standing flags it owns; never reads trips/payments.

### 2.3 Fleet
- **Responsibility:** vehicles and their lifecycle (`draft→verified→in_service↔maintenance/blocked→retired`), driver profiles and documents, document-expiry enforcement (auto-block + notify — predecessor stored expiries and never read them, `_forensics/03 §1.6`), shifts with **DB-enforced exclusivity** (PM-1), maintenance cases, **the fleet-size threshold guard** (activation of a 2nd vehicle for a solo operator requires a promotion case — PM-5).
- **Owns:** `vehicles`, `vehicle_documents`, `driver_profiles`, `driver_documents`, `maintenance_cases`, `shifts`, `driver_heartbeats`.
- **Public interface:** commands `RegisterVehicle`, `ActivateVehicle` (threshold guard inside), `BlockVehicle`, `RetireVehicle`, `StartShift`, `EndShift`, `RecordHeartbeat`; queries `GetDispatchEligibility(vehicle|shift)` (the source-of-truth check Dispatch re-validates against, PM-8), `ListFleet(tenant)`; events `VehicleActivated/Blocked/Retired`, `ShiftStarted/Ended/Abandoned`, `DriverContactLost`.
- **Never reaches into:** dispatch offers or trips (Dispatch queries Fleet, not vice versa); billing tables (emits `VehicleActivated/Retired`; Billing builds line items from events — PM-4).

### 2.4 Booking / Trips
- **Responsibility:** trip requests and trips; the trip state machine (`_forensics/03 §1.2 [SHOULD]`): request `pending→offered→assigned | cancelled_by_customer | expired | unserviceable`; trip `assigned→en_route→arrived→patient_verified→in_progress→completed→settled`, with `cancelled(by, stage, reason)`, `no_show`, and visible `contact_lost` (PM-2). PIN verification is a **required state**, not a skippable call. Customer-facing reads (own trips, status, history) — the predecessor's biggest absence. Idempotent transition ledger with assignment-epoch fencing (PM-2).
- **Owns:** `trip_requests`, `trips`, `trip_events`, `trip_feedback`, `post_trip_reports`.
- **Public interface:** commands `CreateRequest`, `CancelRequest`, `AttachAssignment` (called by Dispatch in the claim transaction), `MarkEnRoute/Arrived`, `VerifyPin`, `StartTrip`, `CompleteTrip(distance from telemetry, driver claim recorded for dispute)`, `CancelTrip`, `MarkNoShow`, `DrainTenantTrips` (offboarding); queries `GetTripForCustomer/Driver/Console`, `ListByTenant`; events `RequestCreated/Expired/Cancelled`, `TripAssigned`, every transition, `TripCompleted(fare_snapshot)`.
- **Never reaches into:** payment/ledger tables (Billing reacts to `TripCompleted`); dispatch ranking internals; Fleet writes.

### 2.5 Dispatch
- **Responsibility:** matching and assignment. Offer-based model (replaces predecessor's driver-pull FIFO, `_forensics/03 §3`): request → ranked eligible shifts (type-compatible, in-service, proximate, on-shift) → TTL'd **offers** → first valid accept claims under `SELECT…FOR UPDATE` + partial-unique backstop (PM-1) → `AttachAssignment`. Records rejections/timeouts (feeds driver scoring). Dispatcher manual assign/override/reassign in the same claim path with audit + epoch increment (PM-2). Surge mode policy (PM-6).
- **Owns:** `dispatch_offers`, `dispatch_policies`, `surge_states`.
- **Public interface:** commands `RequestDispatch` (reacts to `RequestCreated`), `AcceptOffer`, `RejectOffer`, `ManualAssign`, `Reassign`, `ActivateSurgeMode`; queries `GetQueue(tenant)`, `GetOfferForDriver`; events `OfferIssued/Accepted/Rejected/TimedOut`, `AssignmentClaimed`, `DispatchUnserviceable`.
- **Never reaches into:** trip state transitions beyond `AttachAssignment`; billing; notification channels (emits events).

### 2.6 Billing & Revenue
- **Responsibility:** all three streams plus enforcement of the threshold rule's financial consequences.
  - **Stream 1 — onboarding fee matrix:** per-ambulance-type one-time onboarding fee paid at vehicle registration submission (7-day refund window on withdrawal; toggleable globally via `onboarding_fee_enabled` or waived via per-tenant overrides), with the matrix row **snapshotted** into the invoice (PM-4/PM-5).
  - **Stream 2 — per-ambulance subscription:** event-derived `subscription_line_items` from `VehicleActivated/Retired` with `active_from/active_to`; **daily proration**; idempotent `billing_runs` (unique invoice per tenant+period); dunning `due→grace(n/limit)→overdue→suspension_pending→suspended_billing` where suspension never silently kills emergency dispatch (PM-4). Seed constants from the recovered shadow spec: ₹9,000/vehicle/мonth candidate rate, 3 grace periods/year (`_forensics/04 §5.1`) — to be ratified by the business.
  - **Stream 3 — per-trip platform fee:** rate resolution `operator override → tenant override → platform default` (basis points), computed and **snapshotted onto the trip's financial record at completion**; captured payments split into balanced `ledger_entries` (operator payable / platform revenue / taxes); settlement batches pay operators.
  - Payments: Razorpay orders, webhook inbox + idempotent processing + reconciliation job (PM-3); refunds; cancellation-fee policy rows (₹150/₹350 candidates from shadow spec).
- **Owns:** `onboarding_fee_matrix`, `tenant_fee_overrides`, `subscriptions`, `subscription_line_items`, `billing_runs`, `invoices`, `invoice_lines`, `fare_policies`, `platform_fee_policies`, `cancellation_fee_policies`, `payments`, `payment_events`, `webhook_inbox`, `ledger_accounts`, `ledger_entries`, `settlement_batches`, `settlement_items`.
- **Public interface:** commands `CreatePaymentOrder` (scoped to the trip's own customer — closes predecessor G1), `ProcessWebhook`, `RunBilling(period)`, `RecordAdjustment`, `CreateSettlement`; queries `GetInvoice`, `GetTenantBillingStatus`, `GetOperatorEarnings`, `ResolveFare(type, tenant)`; events `InvoiceIssued`, `PaymentCaptured/Failed/Refunded`, `TenantEnteredGrace/Overdue`, `SettlementPaid`.
- **Never reaches into:** trip state (reads `TripCompleted` events + Booking queries); fleet writes; dispatch.

### 2.7 Notifications
- **Responsibility:** the delivery layer the predecessor never had (`_forensics/03 §5`). Channel ports with failover: SMS (MSG91 primary + secondary provider, circuit breaker — PM-10), FCM push, email (SES), future WhatsApp. Template registry (en/hi — salvaged locale corpus). Consumes domain events from the outbox; per-user channel preferences; delivery tracking with retries.
- **Owns:** `notification_templates`, `notifications` (outbound log), channel provider configs.
- **Public interface:** command `SendDirect` (rare, e.g. OTP path); event subscriptions (TripAssigned → customer push+SMS, etc.); query `GetDeliveryStatus`.
- **Never reaches into:** any domain table — payloads come from events; it may call public queries for rendering data.

### 2.8 Audit / Compliance
- **Responsibility:** append-only, tenant-stamped audit trail of sensitive actions (predecessor had the model but no table in migrations — C13); DPDP Act 2023 obligations using the recovered design (`purpose`, `retainedUntil`, consent texts/records, deletion/DSAR workflow, breach log — `_forensics/04 §5.6`); retention enforcement jobs; offboarded-tenant read-only retention (PM-7).
- **Owns:** `audit_logs`, `consent_texts`, `data_requests`, `retention_policies`, `breach_log`.
- **Public interface:** command `RecordAudit` (also auto-captured via middleware for privileged routes), `OpenDataRequest`, `FulfilDataRequest`; queries scoped to compliance roles.
- **Never reaches into:** nothing writes here except through the audit API; nothing else reads its tables except Reporting projections with compliance-role gates.

### 2.9 Reporting
- **Responsibility:** read models / projections only — dispatcher queue view, fleet status board, institution dashboards, platform financials, driver earnings. Fed exclusively by outbox events with per-entity versioning, anti-entropy sweep, and visible staleness (PM-8). No writes to domain tables, ever.
- **Owns:** `rm_*` projection tables (disposable, rebuildable from events + source queries).
- **Public interface:** queries only; `RebuildProjection` ops command.
- **Never reaches into:** domain writes; business decisions (Dispatch must not *decide* from projections — PM-8).

**Module dependency direction (queries/commands):** Reporting → all (read-only); Notifications → none (events in); Billing → Booking/Fleet/Core queries; Dispatch → Fleet + Booking (AttachAssignment); Booking → Identity (membership checks); Fleet → Core (operator/tenant); everything → Identity for access context. Cycles are a CI failure.

---

## 3. Local-dev → cloud mapping

Every local-machine assumption found in the predecessor (`_forensics/01 §6.2`) mapped to its production equivalent. **Region: AWS ap-south-1 (Mumbai), DR/read in ap-south-2 (Hyderabad)** — DPDP data-residency posture and the predecessor's own AWS-Mumbai intent (`docs/phase2-db-schema.md:3`).

| Local-dev (docker-compose) | Production (ap-south-1) | Notes |
|---|---|---|
| Postgres 16 container, `devpassword`, localhost:5432 | **Amazon RDS for PostgreSQL 16, Multi-AZ**, IAM auth + Secrets Manager rotation; ap-south-2 read replica | RLS enabled both envs (parity); `devpassword` blocked by startup validation (salvaged pattern) |
| Redis 7 container localhost:6379 | **ElastiCache for Redis (cluster mode)**, AUTH + TLS | OTP state, JTI denylist, rate limits, pub/sub for realtime-gw |
| `uvicorn --reload`, port 8000 | **ECS Fargate** services (`api`, `worker`, `realtime-gw`) behind **ALB**; per-region cells as scale demands (PM-6) | one container image, three entrypoints |
| `.env` files / pydantic-settings | **AWS Secrets Manager** (secrets) + **SSM Parameter Store** (config), injected at task launch | same Settings class; fail-fast production validation retained |
| `firebase-credentials.json` on disk + Firestore realtime | **Retired.** Realtime = `realtime-gw` WebSockets ← Redis pub/sub ← outbox relay; auth via short-lived signed channel tokens minted by Identity (the keystone the predecessor never built — G10). FCM kept *only* for push, server key in Secrets Manager | removes the dead Firestore dependency entirely |
| Celery + Redis worker/beat (`apps/api/app/worker/`) | **Celery + Redis** on ECS Fargate (`worker` + `beat`, ElastiCache broker) for request-expiry sweeper, shift auto-closer, contact-lost detector, billing runs, dunning, reconciliation, retention, anti-entropy *(EventBridge Scheduler + SQS reserved as future scale-out option)* | retires the "immortal pending request" class (PM-2/F2, `docs/forensics/03 §1.1`) |
| Outbox relay (Celery task locally) | `worker` consuming `outbox_events` → Redis/Celery consumers (+ Redis pub/sub for realtime) with DLQ *(SQS fan-out is future scale-out option)* | PM-3 |
| MSG91 with stdout fallback | MSG91 primary + secondary SMS provider behind `OtpSender`/`SmsSender` ports, **circuit breaker**; **SES** for email | PM-10; dev keeps stdout fallback |
| Razorpay test keys in env | Razorpay live; **webhook inbox** table + reconciliation job against Razorpay APIs | PM-3 |
| Netlify static hosting (web + flutter-web "mobile") | Web console: **S3 + CloudFront**. Mobile: real store builds (Play/App Store); Flutter-web build retired as a deploy target | predecessor's Netlify-hosted "mobile app" was a demo artifact (RC1) |
| `env.json` dart-define at developer's machine | CI-injected `--dart-define-from-file` per flavor (staging/prod) from CI secrets; fail-fast `assertConfigured` retained (salvaged) | |
| Local file uploads (none existed; documents were mocked) | **S3** (ap-south-1) with presigned URLs, lifecycle policies per retention rules | onboarding/vehicle/driver documents |
| `docker-compose up` as the only environment | **Terraform** IaC; separate AWS accounts for staging/prod; one-command local stack kept (salvaged compose as baseline) | staging mirrors prod topology minus scale |
| Logging to stdout, Sentry optional | **CloudWatch Logs** (structured JSON) + **Sentry** (errors) + **OpenTelemetry → X-Ray** traces; Sentry DSN required by prod boot validation | §6 Observability |
| No load testing | k6 surge profile (50× single-city, 3 h) as a release gate | PM-6 |

---

## 4. Cross-cutting decisions

### 4.1 Auth
- Phone OTP (all field roles) and email+password+TOTP (console staff) → **JWT access (15 min) + rotating refresh tokens with JTI**; denylist in Redis checked on refresh *and* on privileged access; logout and offboarding actually revoke (predecessor G9/F7).
- Token carries: `sub`, `role_set` (multiple grants — owner-driver holds `driver`+`operator_owner` simultaneously), `tenant_id`, `operator_id?`, `acting_on_tenant?` (platform staff, always audited).
- Web console: tokens in httpOnly+Secure+SameSite cookies (the predecessor's own acknowledged-but-unshipped F4 fix). Mobile: secure storage (salvaged pattern).
- OTP subsystem: salvaged Redis TTL/attempt design (`_forensics/04 §4` REUSE), uniform error responses to kill enumeration (G2), provider-failure sends don't consume user budget (PM-10).

### 4.2 Multi-tenancy enforcement (two layers, neither optional)
1. **Postgres RLS** on every tenant-stamped table, keyed to `app.tenant_context` set per-request/per-job from the verified token. Developer error can narrow results, never widen (predecessor's per-handler discipline slipped exactly once — where money moved, G1).
2. **API tenancy interceptor**: token tenant must match path/resource tenant; platform-staff cross-tenant access only via explicit, logged `acting_on_tenant`. Customer-scoped endpoints additionally filter `user_id = sub` in the handler (RLS gives tenant; handler gives self).
- Solo owner-drivers are real micro-tenants (`tenants.kind='solo_operator'`), so promotion to institution is a tenant-kind transition + billing event, not a data migration (PM-5).

### 4.3 Events / outbox
- Single pattern: domain write + `outbox_events` row in one transaction (PM-3, invariant #1). Relay publishes to SQS consumers (Notifications, Reporting, Billing reactions) and Redis (realtime). At-least-once delivery; every consumer idempotent via event id.
- Event envelope: `event_id (uuid)`, `event_type`, `entity_type/id`, `entity_version` (PM-8 ordering), `tenant_id`, `occurred_at`, `payload jsonb`, `schema_version`.
- **Idempotency middleware** on all mutating endpoints: `Idempotency-Key` header persisted with response replay (PM-9, invariant #2).

### 4.4 Observability baseline
- Structured JSON logs with `request_id`, `tenant_id`, `user_id`, `idempotency_key`; PII-free (OTP-style hygiene from predecessor F22).
- OTel traces across api→worker→providers; RED metrics per endpoint; domain SLOs with alerts: dispatch offer-to-accept p99, request-to-assignment p95, **read-model staleness** (PM-8), outbox lag, queue depth (surge trigger, PM-6), webhook-inbox unprocessed age, billing-run duration, OTP delivery success by provider.
- Sentry for exceptions (sampled traces), CloudWatch dashboards per module. Audit module is *not* the place for ops logs — separation maintained.

### 4.5 API versioning & contracts
- URI versioning `/v1/...` from day one (the predecessor promised `/v1` in spec and never mounted it — C1).
- FastAPI-generated OpenAPI is the **single contract artifact**; TS (web) and Dart (mobile) clients generated in CI; PR fails on uncommitted contract drift. Breaking changes require `/v2` route + deprecation window; additive changes preferred.
- Error envelope standardized (`{"error": {code, message, detail}}` — salvaged convention); pagination wrapper (`items/total/page/limit`) actually implemented (C18).

### 4.6 Security threat model seeds
The predecessor's F3–F24 register (`_forensics/04 §5.7`) is the rebuild's starting threat checklist: XSS token theft, distance-fraud (fare from server-side telemetry with driver-claim dispute lane — G3), APK credential extraction, cross-tenant GPS leakage, CORS, SMS bombing/OTP brute force, token revocation, PIN integrity (PIN-verified as a required state — C16), webhook forgery, dependency CVEs.

---

## 5. Salvage imports (from `_forensics/04 §4`)

| Salvaged item | Verdict | Lands in |
|---|---|---|
| OTP service (Redis TTL/attempts) + MSG91 client (retry/backoff, no-log hygiene) | REUSE | Identity & Access (`SendOtp/VerifyOtp` internals) + Notifications SMS port |
| Razorpay REST client + webhook HMAC verify + idempotent capture pattern | REUSE | Billing & Revenue (payments) — behind the new webhook-inbox |
| Production startup validation (fail-fast secret/config checks) | REUSE | App shell (`api`/`worker` boot) |
| en/hi i18n catalogs (58 KB, incl. Hindi medical vocabulary) | REUSE | Web + mobile clients; Notifications templates |
| Flutter dart-define config pattern with `assertConfigured` | REUSE | Mobile app shell |
| docker-compose dev stack (pg16 + redis7 + healthchecks) | REUSE | Local dev environment |
| Trip-service transition-guard + append-only `trip_events` pattern | REFERENCE | Booking/Trips state machine |
| `FOR UPDATE` accept flow | REFERENCE | Dispatch `claim_assignment` (now with partial-unique backstop) |
| "Postgres authoritative, realtime is cache" doctrine | REFERENCE | Reporting/realtime layer (now outbox-fed, versioned) |
| Model conventions (UUID PK, paise ints, tz timestamps, soft delete) | REFERENCE | SCHEMA.md global conventions |
| Role taxonomy (11 roles incl. platform-staff split) | REFERENCE | Identity role catalog (`_forensics/02 §5` least-privilege map) |
| Ambulance taxonomy `ptv`/`bls`/`als`/`body_basic`/`body_ac`/`body_deep_freeze` + brand colors | REFERENCE | Fleet enums; design system |
| Shadow-spec constants (₹9k/vehicle, 12% fee, ₹150/₹350 cancel fees, grace 3/yr, shift 9–12 h, rejection thresholds, sales commission bands) | REFERENCE | Billing/Dispatch policy **seed rows** — pending business ratification; both legacy fare tables preserved as candidates (C10) |
| Onboarding document checklist + per-doc verification states | REFERENCE | Core/Tenancy application workflow |
| DPDP design (purpose, retainedUntil, consent/deletion/breach structures) | REFERENCE | Audit/Compliance schema |
| F3–F24 security register | REFERENCE | §4.6 threat model |
| Playwright golden-path journeys + demo scripts | REFERENCE | E2E acceptance suites (run against real API + seed data) |
| `api_models.dart` DTO field lists | REFERENCE | Contract seed for generated clients |
| Pg/FastAPI-over-Mongo/Node decision rationale | REFERENCE | This document's §1 |

Everything else from the predecessor: **discarded** (notably: all screen JSX/Dart as code, mock data layer as runtime artifact, vite import-guard, Express-style api layer, Firestore stack, CLAUDE_* process files).

---

## 6. What this architecture refuses to repeat

1. No demo mode in production code paths; sales demos run on a seeded staging environment through the real API (RC1).
2. No client built against an imagined backend: generated clients or nothing (RC2).
3. No second persona surface until the customer↔driver↔payment loop closes end-to-end in staging with notifications firing (RC3).
4. No unverifiable claims in docs: README describes only what CI proves (RC4) — architecture docs carry ADR numbers and dates.
5. No silent statuses: every state is reachable by code and exits by action or sweeper (RC5, invariant #5).
