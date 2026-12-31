# STEP 2 — Actors & Role-Responsibility Matrix

**Subject:** `AarogyaVahanMVP` (read-only). Citations relative to MVP root.
**Method:** every backend route's auth dependency read (`app/api/routes/*.py`), full auth stack read (`app/api/deps.py`, `app/core/security.py`, `app/services/auth.py`, `app/services/otp.py`), frontend auth (`src/store/AuthContext.jsx`, `src/components/ProtectedRoute.jsx`, `src/services/authService.js`, `src/navigation/routes.jsx`), mobile auth (`lib/services/auth_service.dart`), Firestore rules (`firestore.rules`).

---

## 0. Executive summary of the actor landscape

`[DOES]` The backend defines **11 role names** (`app/api/deps.py:71-81`) but only **4 are reachable**: every endpoint in the system is gated by `require_customer`, `require_driver`, `require_owner`, or (exactly once) `require_fleet_manager`. The gates for `dispatcher`, `institution_admin`, `master_admin`, `platform_ops`, `relationship_manager`, `approvals`, and `finance` are defined and **never attached to any route** (grep of `app/api/routes/`: zero usages). Those seven actors exist only as UI theater in the React console, rendered from mock data.

`[DOES]` There is **no endpoint anywhere that creates an actor**. No customer signup, no driver onboarding, no operator registration, no institution creation, no platform-user admin CRUD (router inventory: `app/main.py:135-142` → auth, chat, vehicles, shifts, trips, payments, driver-location, health). Every login path assumes the user row already exists (`app/services/auth.py:38-119`); `verify-otp` returns 404 `USER_NOT_FOUND` otherwise (`app/api/routes/auth.py:84-91`). The only self-service write of supply-side data is vehicle CRUD by owners. **The system as committed can authenticate nobody until someone hand-inserts rows into PostgreSQL.**

---

## 1. Actor inventory

| # | Actor | Kind | Backend role string | Reachable API? | UI? |
|---|---|---|---|---|---|
| 1 | Patient / Customer | human | `customer` | yes (trips, payments) | web 18 screens + mobile 12 |
| 2 | Driver | human | `driver` | yes (shifts, trips, location) | web 15 + mobile 11 |
| 3 | Ambulance owner (≈ Operator) | human | `owner` | yes (vehicles only) | web 10 + mobile 7 |
| 4 | Dispatcher | human | `dispatcher` | **no routes** | web 6 (mock) |
| 5 | Fleet manager | human | `fleet_manager` | 1 endpoint (GET vehicle) | web 6 (mock) |
| 6 | Institution admin | human | `institution_admin` | **no routes** (only via dispatcher/fleet alias) | web 6 (mock) |
| 7 | Master admin (platform owner) | human | `master_admin` | **no routes** | web 11 (mock) |
| 8 | Platform staff (ops/RM/approvals/finance) | human | 4 role strings | **no routes** | partially (Master screens) |
| 9 | Sales executive | human | — (frontend-only `sales_executive`) | **no backend at all** | web 3 + 52 KB MasterSalesTeam |
| 10 | ASHA / voice assistant ("Asha") | system persona | — | — | web AshaButton/AshaPanel + mobile asha.dart, stub hook |
| 11 | WhatsApp user | human (channel) | — | echo stub only | WhatsAppDemo.jsx (pure simulation) |
| 12 | Razorpay (webhook caller) | third-party system | — (HMAC, not JWT) | yes (`/payments/webhook`) | — |
| 13 | MSG91 | third-party | — | outbound only | — |
| 14 | Firebase/Firestore | third-party | — | outbound writes; client reads | — |
| 15 | Sentry, Google Maps, Netlify | third-party | — | passive | — |
| 16 | Background jobs / schedulers | automated | — | **none exist** | — |

---

## 2. Per-actor analysis

### 2.1 Patient / Customer

**Role & boundary**
- `[DOES]` Authenticates by phone+OTP, role `customer`; must be pre-provisioned, status `active`, scoped to exactly one institution (`app/services/auth.py:43-60`). JWT carries `institution_id` (`app/core/security.py:18-26`).
- `[DOES]` Can: create trip request (`trips.py:52-64`), list own requests (`trips.py:67-79`), create Razorpay order for a completed trip (`payments.py:17-50`), read a payment status (`payments.py:98-121`).
- `[DOES]` Cannot (endpoints absent): register, cancel a request or trip, see assigned trip/driver/PIN via REST, rate a trip, see fare before booking. The trip PIN reaches the customer **only** via Firestore `trips/{id}` reads (`firestore.rules:24-29`) — which require a Firebase custom token the backend never issues (see §4.3).
- `[MEANT]` Full booking→tracking→payment→feedback loop: web screens exist for OTP login, booking, searching, tracking, payment, feedback (`src/screens/customer/*`), and frontend services call `/trips/customer/:tripId`, `/trips/:id/feedback` (`src/services/tripService.js:50-73,132-148`) — **routes that do not exist in the backend**.
- `[SHOULD]` Self-registration with institution affiliation via invite/member-code; customer-scoped reads of own trips (`customer_id = jwt.sub`, not institution-wide); explicit cancel with reason; payment order creation restricted to the trip's own customer.

**Data ownership:** trip_requests, trips (as subject), payments, consent records (`consent_given_at`, `customers.py:31`). `[MEANT]` consent/data-rights APIs exist in frontend (`src/api/consent.api.js`, `patient-rights.api.js` — DPDP-style "my data" screens `CustomerMyData.jsx`) with **no backend counterpart**.

**Authorization gaps (cite-verified)**
- `[DOES]` **G1 — Payment order for any trip in the institution.** `create_order` filters `Trip.id == trip_id AND Trip.institution_id == jwt.institution_id` — never `Trip.customer_id == jwt.sub` (`app/services/payment.py:40-48`). Any customer of a hospital can create (and pay, or poison) payment orders for any other patient's trip there. Same flaw on status read: `get_payment_by_trip` (`payment.py:152-159`).
- `[DOES]` **G2 — Account enumeration.** `verify-otp` distinguishes `USER_NOT_FOUND` (404) from `USER_SUSPENDED` (403) after a valid OTP (`auth.py:84-99`) — a valid-OTP probe reveals whether a phone number is a registered patient of the platform and the account's status.

### 2.2 Driver

**Role & boundary**
- `[DOES]` Phone+OTP login; blocked if `suspended`/`offboarded` (`auth.py:62-79`). JWT carries both `institution_id` and `operator_id`.
- `[DOES]` Owns the entire trip lifecycle: poll institution-wide pending requests (`trips.py:84-98`), accept (row-locked, `app/services/trip.py:134-141`), arrived → verify customer PIN → start → complete (with self-reported `distance_km` driving the fare, `trip.py:232-268`) → cancel. Starts/ends shifts (`shifts.py:28-114`), pushes GPS to Firestore every ~5 s (`driver.py:41-58`).
- `[MEANT]` Reject/timeout flows: `drivers.rejection_count` exists in schema (`app/models/driver.py:32`) but **no code reads or writes it** (grep: definitions only). Driver app screens for incoming-request accept/reject exist (`lib/screens/driver/incoming.dart`) against mock data.
- `[SHOULD]` Driver must be dispatch-*recipient*, not dispatch-*chooser* (offer-based assignment with TTL); distance from server-side telemetry, not client claim; explicit rejection/timeout events feeding a driver-quality score.

**Authorization gaps**
- `[DOES]` **G3 — Fare is driver-controlled.** `complete_trip` accepts client-supplied `distance_km` with only a 0.5 km floor and ₹5,000 cap; GPS cross-check is a TODO (`app/services/trip.py:237-248`, `fare.py:24-33`).
- `[DOES]` **G4 — Shift does not lock the vehicle.** `start_shift` checks the *driver* has no active shift but never checks the *vehicle* is free; no DB unique constraint on active vehicle (`shifts.py:34-59`, migration `0002_trip_flow.py:49-70`). Two drivers can run simultaneous shifts on one ambulance.
- `[DOES]` **G5 — Vehicle/operator mismatch.** `start_shift` only requires the vehicle to be in the driver's *institution*, not their *operator* (`shifts.py:47-53`) — a driver can take any other owner's ambulance on shift, and `accept_request` then writes trips against it (`trip.py:162-176`).
- `[DOES]` **G6 — Driver sees all institution demand.** Pending-request poll returns every pending request in the institution regardless of vehicle type compatibility or proximity (`trips.py:91-98`); the driver's shift vehicle may be a PTV while the request needs ALS — `accept_request` never compares `req.ambulance_type` to the shift vehicle's type (`trip.py:151-176`).

### 2.3 Ambulance owner (Operator)

**Role & boundary**
- `[DOES]` Logs in by `owner_phone` on the **Operator** record — the "owner" is not a separate table; role `owner`, `operator_id = operator.id` (`auth.py:81-99`). Blocked only when `offboarded`; `pending` operators can log in and add vehicles (`auth.py:27,91-92`).
- `[DOES]` Full vehicle CRUD scoped to own `operator_id` (`vehicles.py:29-123`). That is the **entire** owner API surface. No earnings, no driver management, no documents, no payout endpoints — all those mobile/web owner screens read mocks (`lib/screens/owner/*` ← `MockData.*`; `src/screens/owner/OwnerEarnings.jsx` ← mockData).
- `[DOES]` `operators.commission_rate` (default 12.00) is written by migration default and **never read by any code** (grep: model + migration only).
- `[MEANT]` Owner hires/manages drivers for their vehicle(s) (`OwnerDrivers.jsx`, `lib/screens/owner/drivers.dart`), tracks earnings, manages documents.
- `[SHOULD]` Owner = first-class principal owning an Operator aggregate: driver invitations, payout accounts, document vault; earnings derived from settled trips; commission rate read by the billing engine (Step 6).

**Threshold rule — see §3 (the headline negative finding).**

### 2.4 Dispatcher

- `[DOES]` Role exists in token issuance (PlatformUser path, `auth.py:101-119`) and in the gate factory (`require_dispatcher = require_role("dispatcher", "institution_admin")`, `deps.py:74`) — **but no route imports it**. The dispatcher has zero reachable API. There is no assign endpoint, no override, no queue management anywhere in the backend.
- `[DOES]` The React dispatcher console (6 screens incl. `DispatcherAssign.jsx` 15 KB, `DispatcherLiveMap.jsx`) renders entirely from `mockData.js` (`fallbackQueue`, `availableVehicles`, `manualTripLog` — `mockData.js:689,767,810`).
- `[MEANT]` Manual assignment of vehicles to requests, live fleet map, shift administration — the screens describe a real ops console; Firestore rules even anticipate dispatchers reading `trip_requests` by institution (`firestore.rules:31-38`).
- `[SHOULD]` Dispatcher is the *primary* dispatch authority at institutions that staff one: assignment endpoint with optimistic-locked offer creation, override/reassign with audit event, queue dashboards fed by read models — all tenancy-scoped server-side.

### 2.5 Fleet manager

- `[DOES]` Exactly one reachable endpoint: `GET /vehicles/{id}` scoped by institution (`vehicles.py:60-76`). Cannot list vehicles (list is owner-only, `vehicles.py:46-57`) — the role can fetch a vehicle only if it already knows the UUID. The web fleet console (6 screens: maintenance, drivers, reports) is all mock.
- `[MEANT]` Vehicle/maintenance/document lifecycle management per institution.
- `[SHOULD]` Institution-scoped fleet module: list/filter vehicles, maintenance states (blocks dispatch eligibility), document expiry tracking with automated reminders.

### 2.6 Institution admin

- `[DOES]` No dedicated route; participates only as an alias inside `require_dispatcher`/`require_fleet_manager` gates (`deps.py:74-75`) — of which only the fleet one is mounted, so the admin's real-world capability is: read a single vehicle by UUID. Institution onboarding (76 KB `InstitutionOnboarding.jsx`!), members, billing, settings screens are mock.
- `[MEANT]` Manage institution profile, approve members (`memberList`, `mockData.js:1023`), view billing (`institutionBilling`, `mockData.js:1174`), configure settings.
- `[SHOULD]` Tenant-root role: member approval, role grants within tenant, billing visibility, institution settings — never cross-tenant.

### 2.7 Master admin & platform staff (ops / relationship manager / approvals / finance)

- `[DOES]` Gates defined (`deps.py:77-81`), zero routes. The 11 master screens (operator onboarding queue, platform config, financials, analytics, access log) all render mock data (`onboardingQueue`, `platformConfig`, `accessLog` — `mockData.js:1208,1304,1323`). `models.platform_user` rows would permit login (`auth.py:101-119`) into an API where they can do nothing.
- `[MEANT]` Platform governance: approve operators/institutions, set fees/commissions (`MasterConfig.jsx` shows platform fee config UI), financial reporting.
- `[SHOULD]` Split into scoped staff roles (see IAM table §5): approvals (onboarding state machine only), finance (billing read + adjustment write), ops (dispatch oversight), RM (account health read). All actions audit-logged.

### 2.8 Sales executive

- `[DOES]` Exists **only** in the frontend: routes gated `allowedRoles={["sales_executive"]}` (`src/navigation/routes.jsx:689-705`), three sales screens + `MasterSalesTeam.jsx` (52 KB), and `src/api/sales.api.js` which, when not mocked, calls a **nonexistent Express server** with cookie auth (`sales.api.js:5-13,19`). The backend has no such role string, no sales tables, no sales routes.
- `[MEANT]` Field-sales workflow: lead → account → commission tracking (`salesTeam`, `salesAccounts`, `salesFinance` — `mockData.js:1380-1546`).
- `[SHOULD]` Keep out of the core platform's trust domain initially; if built, it is a CRM-ish module with its own role, owning leads/accounts/commission ledgers, read-only on institutions.

### 2.9 "Asha" voice assistant

- `[DOES]` Elaborate UI (web `AshaButton.jsx` 11 KB, `AshaPanel.jsx`, scripted demo `src/data/ashaScript.js`; mobile `lib/screens/customer/asha.dart` 22 KB) backed by a 249-byte stub hook (`src/hooks/useVoiceAssistant.js`). No speech, NLP, or backend connectivity exists.
- `[MEANT]` Voice-guided booking for low-literacy users — an accessibility persona, likely named after ASHA community health workers.
- `[SHOULD]` Treat as a *client capability*, not an actor: any assistant flow must terminate in the same authenticated booking API as manual flows. No special privileges.

### 2.10 WhatsApp user

- `[DOES]` `POST /v1/chat` echoes the input back (`app/api/routes/chat.py:17-23`), rate-limited 20/min, **unauthenticated**. `WhatsAppDemo.jsx` (26 KB) is a scripted fake conversation. README claims a WhatsApp Cloud API webhook + Gemini/Claude NLP pipeline (`AaryogyaVahan-Backend/README.md:10-21`) — none of it exists (Step 1 §8.1).
- `[SHOULD]` If WhatsApp booking is wanted: dedicated channel adapter that maps a verified WhatsApp identity to a customer record and emits the same `CreateTripRequest` command — with its own rate limits and signature verification of Meta webhooks.

### 2.11 Automated actors

- `[DOES]` **There are none.** No cron, no Celery/queue worker, no background task anywhere in the backend. Consequences, verified:
  - Trip-request expiry is *lazy*: an expired request flips to `expired` only if a driver happens to call accept on it (`trip.py:146-149`); the pending list merely filters by `expires_at` (`trips.py:95`). Requests with no driver action stay `pending` in the DB forever; **nobody notifies the customer**.
  - No billing runs (nothing to run — no billing code), no document-expiry checks (`license_expiry`, `insurance_expiry`, `rc_expiry` are stored, never evaluated by any job), no stale-shift cleanup.
- `[SHOULD]` First-class scheduled actors with service identities: request-expiry sweeper, billing engine, document-expiry notifier, shift auto-closer, outbox relay (Step 6).

### 2.12 Third-party systems

| System | Direction | Authn between us and them | `[DOES]` citations |
|---|---|---|---|
| Razorpay | inbound webhook + outbound REST | HMAC-SHA256 sig verify (constant-time compare); enforced in prod/staging, optional in dev | `payments.py:53-95`, `razorpay_client.py:41-44` |
| MSG91 | outbound (OTP SMS) | authkey header; dev fallback prints to stdout | `msg91.py:10-66` |
| Firebase/Firestore | outbound writes (Admin SDK bypasses rules); client reads via rules | **broken** — see §4.3 | `firestore.py:25-47`, `firestore.rules:6-7` |
| Sentry | outbound errors | DSN | `main.py:26-31` |
| Google Maps | client-side | API keys via env | `env.js:20`, `app_config.dart:23-30` |
| Netlify | hosting | — | both `netlify.toml`s |

---

## 3. The owner-driver → institution threshold

**The structural rule the business depends on is not modeled.** Findings, exhaustively:

- `[DOES]` The complete trace of "owner-driver" in the codebase: a boolean column `drivers.is_owner_driver` (model `app/models/driver.py:30`, migration `0001_initial_schema.py:118`, spec `DATA_MODEL_SPEC.md:201`) and one frontend comment ("isOwnerDriver: false — Owner Mode is inaccessible", `src/screens/driver/DriverPortalLogin.jsx:10`). **No code reads or writes the flag.** Grep across all three apps: definitions only.
- `[DOES]` Nothing limits or even counts vehicles per operator. `create_vehicle` inserts unconditionally (`vehicles.py:29-43`). An owner-driver can register 50 ambulances and nothing in data model or logic notices.
- `[DOES]` There is no institution-creation pathway at all (§0), so "promotion to institution" *cannot* be implemented — there is nothing to promote into. The `operators` table requires `institution_id NOT NULL` (`operator.py:21-23`), meaning every operator already belongs to some institution — `[MEANT]` solo operators were probably to be parked under a platform-owned shell institution, but no such convention exists in code or seed data (there is no seed data).
- `[MEANT]` The dual-role concept existed: a driver who is also the owner logs into "Owner Mode" (mobile has owner and driver portals side by side; `auth.py:81-99` lets the same phone hold both `driver` and `owner` identities since lookups are per-role).
- `[SHOULD]` (for Steps 3/6 to elaborate)
  1. Make **Operator** the universal supply-side aggregate with `operator_kind: solo_owner_driver | fleet_operator | institution_owned`.
  2. Enforce the threshold where the state changes: vehicle activation (count of non-deleted, active vehicles per operator > 1 → block activation until `institution_registration` completes or auto-open a promotion case).
  3. Record the transition: `operator_promotions` history table (old kind, new kind, trigger, fleet size at trigger, effective billing date) — required because the onboarding-fee matrix and per-ambulance subscription change at that boundary.
  4. Same phone may hold driver + owner roles; promotion changes the operator's kind, never the person's identities.

---

## 4. Multi-tenancy as implemented

### 4.1 What exists
- `[DOES]` Single shared schema; almost every table carries `institution_id` (models: customer, driver, vehicle, shift, trip_request, trip, payment, operator, platform_user). The JWT carries `institution_id` and handlers filter manually per query (e.g. `trips.py:93`, `shifts.py:50`, `payment.py:42-43`).
- `[DOES]` Customers are institution-bound with `UniqueConstraint(phone, institution_id)` and a `multi_institution` flag (`customer.py:14-30`) — the flag, like `is_owner_driver`, is never read by logic.
- `[DOES]` Firestore isolation by `institution_id` claim in rules (`firestore.rules:34-37,43-48`).

### 4.2 Where it leaks or relies on discipline
- `[DOES]` Enforcement is **per-handler discipline**, not a layer: each route hand-writes the filter. Counter-example proving the risk: `_get_trip` scopes by `driver_id` only (correct for driver routes), but `get_payment_status` and `create_order` scope by institution only (G1, §2.1) — the discipline already slipped in the only place money moves.
- `[DOES]` `PlatformUser.institution_id` is nullable for platform-wide roles (`platform_user.py:21-24`); a platform-staff JWT then has `institution_id = None`, and *none* of the mounted routes would work for them (their gates aren't mounted) — there is no codepath for legitimate cross-tenant access at all.
- `[DOES]` No Postgres RLS, no tenancy middleware, no automatic session-scoped filter. The `audit_logs`/`analytics_events` tables (which have no migration — Step 1 §7) carry no `institution_id` column at all (`audit_log.py`, `analytics_event.py`) — cross-tenant audit queries would be unfilterable even if the tables existed.

### 4.3 Firestore tenancy is structurally broken
- `[DOES]` Rules require `request.auth.token.institution_id` (custom claim) and document fields like `resource.data.institution_id`. But (a) the backend **never issues Firebase custom tokens** — the only reference to `create_custom_token` in the entire MVP is the comment in `firestore.rules:6-7`; clients have no way to authenticate to Firestore; (b) `push_shift_snapshot` omits `institution_id` from the document (`firestore.py:108-120`) while the shifts rule matches on it (`firestore.rules:52-55`) — even with auth, every shift read would be denied. The "real-time layer" is unreachable by every client, by construction.

### 4.4 `[SHOULD]` Tenancy strategy for the rebuild
- Shared schema + **Postgres Row-Level Security** keyed on `app.current_tenant` (set per-request from the verified JWT), so isolation survives developer error; handlers may *narrow* further (customer → own rows) but can never *widen*.
- Tenancy interceptor at the API layer: rejects any request whose token tenant ≠ path tenant; platform-staff access via explicit `acting_on_tenant` grant that is itself audit-logged.
- Every table tenant-stamped, including audit/analytics. Solo owner-drivers get a real tenant row (their operator doubles as a micro-tenant) so the promotion to institution is a tenant-type change, not a data migration.
- Real-time layer (whatever replaces Firestore) authenticates with short-lived tokens minted by the backend carrying the tenant claim — the missing `create_custom_token` step made first-class and tested.

---

## 5. `[SHOULD]` Least-privilege role map for the rebuild (cloud-IAM-ready)

| Role | Scope | Core permissions | Explicitly denied |
|---|---|---|---|
| `customer` | self within one tenant | create/cancel own request; read own trips/payments; pay own trips; manage own profile/consent | any other customer's data; any supply-side data |
| `driver` | self within operator+tenant | respond to *offers addressed to them*; trip lifecycle on own trips; own shift on vehicles of own operator; push own GPS | choosing from open demand pool; fare inputs; other drivers' trips |
| `operator_owner` | own operator aggregate | vehicles, driver invites, payout account, earnings read, documents | other operators; dispatch; institution settings (unless also tenant admin) |
| `dispatcher` | one tenant | assign/reassign/cancel dispatch; queue + live map read; shift oversight | billing; member management; cross-tenant anything |
| `fleet_manager` | one tenant | vehicle/maintenance/document lifecycle; eligibility flags | dispatch decisions; billing |
| `institution_admin` | one tenant (root) | member approval & role grants in tenant; settings; billing read; reports | platform config; other tenants |
| `platform_approvals` | platform | onboarding state machines (operator/institution) | tenant data beyond applications; billing writes |
| `platform_finance` | platform | billing/invoice read-write, fee-matrix config, settlement runs | dispatch; PII beyond billing need |
| `platform_ops` | platform | service health, dispatch oversight dashboards, support impersonation *with audit* | fee config; deleting records |
| `master_admin` | platform | role grants for staff; break-glass with mandatory audit trail | routine data access (use scoped roles) |
| service identities (`billing-engine`, `expiry-sweeper`, `outbox-relay`, `notification-sender`) | platform, non-human | exactly their job's tables/queues | interactive endpoints |

Mapping notes: one IAM principal per human, roles as grants (a person may hold `driver`+`operator_owner`); JWTs carry `tenant_id`, `operator_id`, and a *role set*, replacing the MVP's single-role token (`security.py:18-26`) which structurally prevents dual-role owner-drivers from acting as both without re-login (`[DOES]` — the MVP token holds exactly one `role`).

---

## 6. Consolidated authorization-gap register

| ID | Gap | Evidence | Severity for a medical-transport platform |
|---|---|---|---|
| G1 | Customer can create/read payment orders for **any trip in their institution** (no `customer_id` check) | `app/services/payment.py:40-48,152-159` | High — money + PII |
| G2 | Phone-number account enumeration incl. suspension status via verify-otp error codes | `app/api/routes/auth.py:84-99` | Medium |
| G3 | Trip fare computed from driver-supplied distance; GPS cross-check is TODO | `app/services/trip.py:237-250` | High — revenue integrity |
| G4 | No vehicle lock on shift start → two drivers, one ambulance | `app/api/routes/shifts.py:34-59` | High — dispatch integrity |
| G5 | Driver may shift onto any vehicle in institution, not own operator's | `shifts.py:47-53` | Medium |
| G6 | Driver self-dispatch from full institution demand pool; no type/proximity match | `trips.py:84-98`, `trip.py:151-176` | High — this *is* the dispatch model |
| G7 | 7 of 11 roles have zero mounted endpoints (dispatcher, admins, staff) | grep `app/api/routes` vs `deps.py:71-81` | Structural |
| G8 | No actor-creation endpoints; platform cannot be populated via API | router list `main.py:135-142` | Structural |
| G9 | Logout is a no-op; access tokens irrevocable until expiry (JTI denylist is TODO F13) | `auth.py:136-142` | Medium |
| G10 | Firestore client auth never implemented + shifts doc missing the field its rule filters on → realtime layer dead and, if naively "fixed" by relaxing rules, an open PII/GPS feed | `firestore.rules:6-7,52-55` vs `firestore.py:108-120`; grep `create_custom_token` = 0 hits in code | High |
| G11 | `/v1/chat` unauthenticated echo endpoint exposed in prod router set | `chat.py:17-23`, `main.py:137` | Low (but pointless surface) |
| G12 | Frontend role names (`fleet`, `institution`, `master`) ≠ backend role strings (`fleet_manager`, `institution_admin`, `master_admin`); console "auth" = role string in sessionStorage + any non-empty `auth_token` | `AuthContext.jsx:9-17` vs `deps.py:71-81`; `ProtectedRoute.jsx:22-42` | Structural — console RBAC is cosmetic |
| G13 | Frontend calls 6+ phantom auth endpoints (console-login, forgot-password, signup-otp, password-reset) — email/password auth exists nowhere server-side | `authService.js:175-267` vs `auth.py` route list | Structural |

---

## 7. Verdict

The MVP implements **one real trust relationship** — driver/customer/owner phone-OTP against pre-seeded rows, with honest JWT plumbing — and **one real protected workflow** (driver-driven trip lifecycle). Everything that makes this a *B2B2C platform* — institutions as tenants with admins, dispatchers as assignment authority, platform staff as governors, owners as billable fleet operators, the owner-driver threshold — exists only as unreachable role strings, mock-fed consoles, or a single unread boolean column. The rebuild's actor model cannot be a hardening pass on this; per §5, it must be designed first, with tenancy enforcement (RLS + interceptor) and role-set tokens as the foundation other modules inherit.
