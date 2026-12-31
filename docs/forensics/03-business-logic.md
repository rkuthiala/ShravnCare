# STEP 3 — Business Logic & Value-Flow Forensics

**Subject:** `AarogyaVahanMVP` (read-only). Paths relative to MVP root.
**Inputs carried forward:** Step 1 (wiring breaks, schema gaps), Step 2 (role reachability, G1–G13).
**Method:** full read of `app/services/trip.py`, `payment.py`, `fare.py`, `otp.py`, all route files; grep of every `.status =` write in the backend (9 total — the complete set of state transitions in the system); mock-data revenue structures (`src/data/mockData.js:130-140, 1174-1321`); client state layers (`src/services/tripService.js`, `lib/store/trip_provider.dart`, `lib/services/trip_service.dart`, `payment_service.dart`); screen-level flow checks (`CustomerSearching.jsx`).

---

## 1. Entity state machines

`[DOES]` The backend contains exactly **9 status-mutation statements** (grep `\.status = "` over `app/`): 2 on TripRequest, 4 on Trip, 2 on Payment, 1 on Shift. Every other entity's status is a write-once column default. There is no state-machine framework, no transition table, no DB constraint on any status value (all are `String(30)`, Step 1 §7).

### 1.1 TripRequest

| State | Entered by | Guard | Citation | Tag |
|---|---|---|---|---|
| `pending` | customer creates request | pydantic shape only; `expires_at = now+10min` | `trip.py:98-99` | [DOES] |
| `accepted` | driver accept | row `FOR UPDATE` lock; status=pending; not expired; driver has active shift | `trip.py:134-165` | [DOES] |
| `expired` | driver accept on stale row (lazy) | `now > expires_at` | `trip.py:146-149` | [DOES] |
| `cancelled` | — | **no code path** — enum documented in `trip_request.py:33-34`, unreachable | — | [MEANT] |

- `[DOES]` **Expiry is lazy-only**: a request nobody touches stays `pending` forever; the pending list filters by `expires_at` (`trips.py:95`) so it disappears from drivers' view, but the customer is never told, and the row never terminalizes. No sweeper exists (Step 2 §2.11).
- `[MEANT]` Customer cancellation of a request (mock flows + `cancelled` enum) was intended; never implemented.
- `[SHOULD]` `pending → offered → accepted | cancelled_by_customer | expired | unserviceable`, with expiry enforced by a sweeper emitting a customer notification, and `offered` as the dispatch-offer state (see §4).

### 1.2 Trip

| State | Entered by | Guard | Citation | Tag |
|---|---|---|---|---|
| `dispatched` (initial) | created on accept | request lock chain above | `trip.py:166-176` | [DOES] |
| `driver_arrived` | driver | own trip + status==`dispatched` | `trip.py:199-206`, `_get_trip:295-309` | [DOES] |
| (pin verified — **not a state**) | driver | status==`driver_arrived`, pin match; logs `otp_verified` event, status unchanged | `trip.py:209-216` | [DOES] |
| `in_progress` | driver | status==`driver_arrived` — **PIN verification not required** | `trip.py:219-229` | [DOES] |
| `completed` | driver | status==`in_progress`; distance ≥ 0.5 km; fare = f(type, distance) capped ₹5,000 | `trip.py:232-268` | [DOES] |
| `cancelled` | driver only | any non-terminal state; reason free-text | `trip.py:271-292` | [DOES] |

Contradictions and holes, all verified:
- `[DOES]` **PIN is decorative.** `start_trip` only checks `driver_arrived`; nothing records or requires a successful `verify_pin` before start (`trip.py:219-221`). The patient-verification control exists as an endpoint but is bypassable by simply not calling it.
- `[DOES]` **Phantom `accepted` status.** `get_driver_trips` filters `status IN ("accepted","driver_arrived","in_progress")` (`trips.py:211`) but trips are *born* `dispatched` and no code ever writes `accepted` to a Trip. Net effect: a driver's freshly accepted trip **does not appear in their active-trips list** until they tap "arrived". The web mock layer uses `accepted` as a trip status too (`tripService.js:57`), so the fiction is shared by client and one backend query while the actual data says `dispatched`.
- `[DOES]` Customer-side cancel of a Trip: impossible (driver-gated route, `trips.py:176-187`; service filters `driver_id == actor.sub`, `trip.py:276-277`).
- `[DOES]` No customer read of a Trip at all (Step 2 §2.1) — states are invisible to the person inside the ambulance.
- `[MEANT]` Post-trip vehicle report (`ready/restock/issue`) — frontend calls `POST /trips/:id/post-trip-report` (`tripService.js:245-257`), screens exist (`DriverPostTrip.jsx`); no backend route.
- `[SHOULD]` `dispatched → en_route → arrived → patient_verified → in_progress → completed → settled`, plus `cancelled(by, reason, stage)` from any pre-`completed` state and `no_show`. `patient_verified` must be a real state so start requires it. Cancellation-stage capture feeds the cancellation-fee rules that exist today only as mock constants (`mockData.js:1311-1312`).

### 1.3 Payment

| State | Entered by | Guard | Citation | Tag |
|---|---|---|---|---|
| `pending` (initial) | customer creates order | trip exists in own institution (not own trip — G1), status==completed, fare set; idempotent on existing order | `payment.py:34-102` | [DOES] |
| `paid` | Razorpay webhook `payment.captured` | order_id lookup; idempotent if already paid | `payment.py:117-136` | [DOES] |
| `failed` | webhook `payment.failed` | skip if already paid/failed | `payment.py:139-149` | [DOES] |
| `refunded` | — | **no code path** — enum comment only (`payment.py` model `:28`) | — | [MEANT] |

- `[DOES]` Cash/`upi-offline` does not exist: the only way a Payment leaves `pending` is a Razorpay webhook. `[MEANT]` mock flows show cash collection (`CustomerPayment.jsx` renders method choices). No reconciliation, no settlement, no payout records anywhere.
- `[DOES]` The webhook matches on `razorpay_order_id` globally — no tenancy check (acceptable for HMAC-verified gateway calls, but worth noting the payment row's institution is trusted from creation time).
- `[SHOULD]` `pending → authorized → captured → settled | refunded(partial/full) | failed | abandoned(TTL)`, with a ledger (append-only `payment_events`) rather than in-place status flips, and a settlement object linking captured fares to operator payouts and platform fees (§5).

### 1.4 Shift

| State | Entered by | Guard | Citation | Tag |
|---|---|---|---|---|
| `active` (initial) | driver | driver has no other active shift (app-level check, no DB constraint); vehicle in driver's institution | `shifts.py:34-67` | [DOES] |
| `ended` | driver | own active shift | `shifts.py:90-111` | [DOES] |

- `[DOES]` No vehicle-exclusivity (G4), no operator check (G5), no max-duration enforcement; `[MEANT]` `shiftMinHours: 9, shiftMaxHours: 12` exist as mock platform config (`mockData.js:1317-1318`) and an entire 24 KB shift-scheduling UI (`DriverShiftStart.jsx` 57 KB, `OwnerShifts.jsx` 35 KB, `DispatcherShifts.jsx` 27 KB) with rostering, swaps, and audit trails (`shiftSchedule`, `shiftAuditLog`, `mockData.js:144-361`) — none of it server-side.
- `[SHOULD]` `scheduled → active → ended | abandoned(auto-closed by sweeper)`; vehicle gets exactly one active shift via partial unique index; shift links to roster entry when scheduling lands.

### 1.5 Driver

- `[DOES]` `status` column default `available`; **never updated by any code** (grep: only definition). Login blocks `suspended`/`offboarded` (`auth.py:62-72`) — statuses nothing can set. `rejection_count` never touched (Step 2 §2.2). `rating_avg`/`rating_count` never written (no feedback endpoint).
- `[MEANT]` `available/on_trip/off_duty/suspended/offboarded` lifecycle implied by model + mock (`drivers` in `mockData.js:494+` use duty states); rejection penalties (`rejectionFlagThreshold: 3, maxDailyRejections: 8`, `mockData.js:1313-1314`).
- `[SHOULD]` Split *availability* (derived: on active shift ∧ not on active trip) from *standing* (`active | suspended | offboarded`, admin-controlled, audited). Never store derivable availability.

### 1.6 Vehicle

- `[DOES]` `status` default `available`, never updated anywhere. Expiry dates (`insurance_expiry`, `rc_expiry`) stored, never evaluated.
- `[MEANT]` Maintenance/blocked/restocking lifecycle — rich mock structures (`blockedVehicles`, `restockingVehicles`, `vehicleDocumentExpiry`, `mockData.js:863-965`) and `FleetMaintenance.jsx` (19 KB).
- `[SHOULD]` `draft → verified → in_service ↔ maintenance/blocked → retired`; dispatch eligibility = `in_service` ∧ valid documents ∧ on active shift. Document expiry drives automatic `blocked` with notification.

### 1.7 Customer

- `[DOES]` `status` default `pending_approval`; login requires `active` (`auth.py:14,52`); **no approval endpoint exists** — a customer created by SQL insert in default state can never log in until a second manual UPDATE. `consent_given_at` never written by any code. `multi_institution` never read.
- `[MEANT]` Institution-membership approval queue (`memberList` with `Pending Approval` rows, `mockData.js:1023+`; `InstitutionMembers.jsx`), DPDP consent flows (`CustomerConsent.jsx` 14.5 KB, `consent.api.js` — phantom API).
- `[SHOULD]` `invited → pending_approval → active → suspended | exited`, approval by institution_admin with audit event; consent as first-class versioned records (granted/withdrawn events), not a single timestamp.

### 1.8 Institution / Operator onboarding

- `[DOES]` `institutions.subscription_status` default `pending`, never updated; `operators.onboarding_status` has a validation enum (`pending → documents_submitted → approved`, plus `offboarded`; `app/services/auth.py:18-27`) — **defined for login-blocking only; no transition code exists**. No institution or operator creation/approval endpoint (Step 2 §0).
- `[MEANT]` A real document-verification pipeline: `onboardingQueue` models `Pending Review → Clarification Requested → Approved` with per-document states `Uploaded/Pending/Verified/Mismatch` and reviewer assignment (`mockData.js:1208-1275`); 76 KB `InstitutionOnboarding.jsx` and `MasterOnboarding.jsx` implement the UI; `onboardingSource: "sales" | "direct"` ties to the sales module (`mockData.js:1417`).
- `[SHOULD]` Two state machines: **Application** (`draft → submitted → under_review → clarification_requested → approved | rejected`) and **Account** (`approved → active → payment_overdue → suspended → offboarded(with active-trip drain)`) — the latter integrating with billing (§5) and the offboarding scenario of Step 5.

### 1.9 Subscription

- `[DOES]` **No entity, no table, no code.** The word appears in the backend only as the never-updated `institutions.subscription_status` string.
- `[MEANT]` Mock shows the intended shape: plan name (`Enterprise`), status, renewal date (`mockData.js:135-139`); per-vehicle monthly invoice with fleet-size-driven amount (₹9,000 × 5 = ₹45,000), due dates, grace usage (1 of 3), late-payment flags in history — including a month where fleet grew 4→5 vehicles and the amount stepped 36,000→45,000 (`mockData.js:1174-1188`).
- `[SHOULD]` See §5.

---

## 2. Booking-to-completion: the end-to-end trace

The chain as the code actually executes it, with every break marked. Path A = web customer, Path B = mobile customer (both exist; neither completes).

| # | Hop | What the code does | Status |
|---|---|---|---|
| 1 | Customer logs in | Web: `verifyOtp` posts `/auth/verify-otp` on a base URL pointing to port 4000/`/api` (Step 1 §5.2) → network error in dev; in demo mode accepts any 6 digits and mints `demo-token-…` (`authService.js:55-72`). Mobile: pure mock, fabricates tokens locally (`auth_service.dart:36-100`). | **BROKEN** (real), **FAKE** (demo) |
| 2 | Customer books | Web `CustomerBook → CustomerConfirm` calls `createTripRequest` → demo mode fabricates `mock-trip-…` (`tripService.js:22-41`); real mode posts `/api/v1/trips/requests` — path exists nowhere (backend: `/trips/requests`, `trips.py:52`). Mobile: the **one real client call** posts `/api/v1/trips/requests` via dio (`trip_service.dart:40-51`) — same phantom path; and mock-gated on `env=='staging'` which is the compile-time **default** (`app_config.dart:65-68`), so default builds fake it anyway. | **BROKEN** both ways |
| 3 | Request lands in DB | *If* called correctly (e.g. via Swagger), `create_request` inserts `pending` with 10-min TTL and pushes a Firestore snapshot (`trip.py:74-118`). Firestore push silently no-ops without credentials (`firestore.py:30-32` — also disabled in dev by env check). | WORKS (API-direct only) |
| 4 | Customer waits | `CustomerSearching.jsx` is a pure animation: no polling, no subscription, no timeout — sole interactive exit is Cancel→home (`CustomerSearching.jsx:9-115`, grep: zero `setTimeout/setInterval`, one `navigate` on the X button). Firestore (the designed update channel) is unreachable by clients (Step 2 §4.3). **The customer has no mechanism, in any mode, to learn a driver accepted.** | **DEAD END** |
| 5 | Driver discovers demand | Backend: institution-wide pending list (`trips.py:84-98`). Web demo: `pollPendingTripRequests` returns `null` in demo mode and in real mode expects `{request: …}` while the backend returns a JSON **array** (`tripService.js:109-121` vs `trips.py:84-98` `response_model=list[…]`) — even a correctly-routed call would parse to garbage. Mobile: mock list. | **BROKEN** (shape mismatch) |
| 6 | Driver accepts | `accept_request`: `FOR UPDATE` lock, expiry check, active-shift check, Trip born `dispatched` with PIN, `driver_accepted` event, Firestore snapshot (`trip.py:121-196`). No ambulance-type match (G6), no offer model, vehicle possibly another operator's (G5). | WORKS (with G5/G6 flaws) |
| 7 | Customer learns driver/PIN | Only channel: Firestore `trips/{id}` (PIN intentionally in the doc, `firestore.rules:22-29`) — clients can't authenticate to Firestore (no custom-token issuance) → never delivered. No REST fallback (`/trips/customer/{tripId}` called by web, `tripService.js:70`, does not exist server-side). | **DEAD END** |
| 8 | Arrival + PIN + start | Backend transitions work (`trip.py:199-229`) but PIN check is skippable (§1.2). Driver app screens exist (`pin_verify.dart`, `active_trip.dart`) on mock data. | WORKS (flawed) |
| 9 | Complete + fare | Driver-supplied `distance_km` → fare (₹5,000 cap) (`trip.py:232-268`). `trip_completed` event logged. | WORKS (G3) |
| 10 | Payment | `POST /payments/orders` (G1 scope flaw) → real Razorpay order or dev-mock order (`payment.py:62-78`). Mobile PaymentService is all mock; **razorpay_flutter SDK is not in pubspec** (`payment_service.dart:6-21` instructions to add it) — no client can open checkout. Web `CustomerPayment.jsx` renders mock methods. | **BROKEN** client-side |
| 11 | Capture | Webhook flips `pending→paid`, idempotently (`payment.py:117-136`). Signature enforced prod/staging. | WORKS |
| 12 | Feedback / post-trip / receipt / earnings | `POST /trips/:id/feedback`, `post-trip-report` — phantom routes (`tripService.js:132-148,245-257`); `rating_*` never written; owner/driver earnings screens all mock. | **ABSENT** |

`[DOES]` Summary: hops 3, 6, 8, 9, 11 form a working *driver-and-webhook spine* if exercised directly against the API (matching the test suite, which does exactly that). Hops 1, 2, 4, 5, 7, 10, 12 — every hop that involves a real client or the customer's experience — is broken, fake, or absent. **No user-facing path from booking to payment has ever been executable.**

---

## 3. Dispatch logic forensics

- `[DOES]` **There is no dispatcher and no matching algorithm.** Dispatch = drivers polling an institution-wide FIFO list (`created_at ASC`, `trips.py:96`) and self-selecting. No proximity, no ambulance-type filter, no load balancing, no offer routing, no priority for emergency severity (the `situations` concept exists only in UI mock, `mockData.js:70-77`).
- `[DOES]` **Race protection exists at exactly one point and is real:** `SELECT … FOR UPDATE` on the request row prevents double-accept (`trip.py:133-141`); commentary says it fixed an observed TOCTOU bug ("RACE CONDITION FIX", `trip.py:129-132`) — evidence this failure already occurred in miniature (input for Step 5).
- `[DOES]` Unprotected races that remain: two shifts on one vehicle (G4); accept-vs-customer-cancel cannot race because customer cancel doesn't exist; accept-vs-expiry handled inside the lock (`trip.py:146-149`).
- `[DOES]` **Rejection/timeout: nothing.** No offer entity → no rejection event, no timeout redistribution, no escalation. `rejection_count` (model), `rejectionFlagThreshold`/`maxDailyRejections` (mock config) are orphaned artifacts of the intended design.
- `[MEANT]` The dispatcher console (`DispatcherAssign.jsx`: pick vehicle for a request from `availableVehicles`, manual assignment with conflict warnings; `fallbackQueue` for unserved requests) plus `DATA_MODEL_SPEC.md`/`docs/phase2-db-schema.md` describe an operator-mediated assignment model that the backend never grew.
- `[SHOULD]` Offer-based dispatch: request → ranked candidate shifts (type-compatible, in-service vehicle, proximity from live telemetry) → sequential/parallel **offers** with TTL → first accept wins under an idempotent, lock-protected claim; rejections/timeouts recorded and fed to scoring; dispatcher override lane with audit; all transitions through an outbox so the realtime channel and notifications can't desync from Postgres (Step 5/6 detail).

---

## 4. Revenue logic forensics — the three streams

### Stream 1: Customizable onboarding fee (matrix by fleet size)
- `[DOES]` **Absent at every layer.** Zero matches for any onboarding-fee concept in backend, frontend, mobile, or even mock data (grep `onboarding.?fee|setup.?fee|joining.?fee` across the web app: none). The onboarding *workflow* is mocked (document review, `mockData.js:1208-1275`) but carries no fee anywhere.
- `[MEANT]` Only the business documents outside the repos (not part of this codebase) carry this; the MVP never encoded it.
- `[SHOULD]` `onboarding_fee_matrix` (platform-default rows: fleet-size band → fee) + per-institution override table + a one-time `onboarding_invoice` generated at application approval, with the matrix row snapshotted into the invoice (immutability against later matrix edits). Fleet-size band must be re-evaluated at the owner-driver→institution promotion event (Step 2 §3).

### Stream 2: Per-ambulance per-month subscription
- `[DOES]` Backend: nothing (no table, no code; `subscription_status` never written). Frontend: a complete *rendering* of the intended product — `institutionBilling` mock: `perVehicleRate: 9000`, `vehicleCount: 5`, amount stepping with fleet growth, due dates, `graceUsed/graceLimit: 1/3`, late-paid history (`mockData.js:1174-1188`), displayed by `InstitutionBilling.jsx`; `mockInstitution.subscription` plan/status/renewal (`mockData.js:135-139`); grace constants in `platformConfig` (`gracePeriodDays: 3, gracePerYear: 3`, `mockData.js:1315-1316`).
- `[MEANT]` Monthly per-vehicle billing, amount = active fleet size × per-vehicle rate, grace-tracked dunning. The fleet-growth step in the mock history shows mid-cycle fleet change was *thought about* but the proration question was never answered (flat 45,000 the month count changed — no partial month).
- `[SHOULD]` `subscription` (institution, per_vehicle_rate_paise snapshot, billing_anchor_day, status) + `subscription_line_items` per vehicle-month with `active_from/active_to` for daily proration + `invoices`/`invoice_lines` + `billing_runs` (idempotent, keyed run_id) + dunning states (`due → grace → overdue → suspension_pending`). Vehicle activation/retirement events feed line items, making mid-month fleet changes exact (Step 5 scenario).

### Stream 3: Percentage of each transaction (per-trip platform fee)
- `[DOES]` The platform computes a **gross fare** (`fare.py:24-33`) and captures it via Razorpay into… nothing. `operators.commission_rate` (Numeric(4,2) default 12.00; `operator.py:30-32`) is **never read by any code** (grep: model+migration only). No fee split, no platform-revenue record, no operator payout, no ledger. 100% of every captured rupee sits undifferentiated in `payments.amount_paise`.
- `[DOES]` Two **conflicting fare tables** exist: backend `fare.py` (PTV ₹500+₹15/km, BLS ₹800+₹20/km, ALS ₹1500+₹30/km, BODY ₹600+₹15/km, cap ₹5,000) vs mock `platformConfig.fareRates` (PTV ₹200+₹12, BLS ₹500+₹18, ALS ₹1200+₹28, BODY ₹800+₹15 — note BODY is *cheaper base* in backend but *more expensive* in mock) (`fare.py:6-18` vs `mockData.js:1305-1310`). Neither is institution-configurable despite `fare.py:3` promising "configurable per institution in Phase P5".
- `[DOES]` The ₹5,000 hard cap (`fare.py:33`) makes any long inter-city ALS transfer (>~117 km) bill the same as 117 km — a silent revenue and viability bug for exactly the high-value trips.
- `[MEANT]` 12% platform commission per trip (mock `platformCommission: 12`, `defaultCommissionRate: 12`; per-operator rate in schema); cancellation fees (₹150 after 30 s, ₹350 after arrival — `mockData.js:1311-1312`) with no charging mechanism; sales commissions on institution revenue (3–5% for 4–6 months, `salesFinance`, `mockData.js:1547-1573`) — a *fourth* revenue-adjacent stream the backend has never heard of.
- `[SHOULD]` Rate resolution chain `trip → operator override → institution override → platform default` snapshotted onto the trip at completion (`platform_fee_paise`, `operator_net_paise` as stored integers); append-only `ledger_entries` double-booking each captured payment into operator-payable vs platform-revenue; settlement batches to operators. Cancellation-fee rules as configurable policy rows evaluated on the cancellation event (which must carry stage, §1.2).

---

## 5. Notifications / communications

| Channel | `[DOES]` | `[MEANT]` | Verdict |
|---|---|---|---|
| SMS OTP (MSG91) | Real REST integration with retry/backoff (`msg91.py:10-66`); dev fallback prints to stdout. **Used solely for login OTP** (`auth.py:40`). | Trip notifications via SMS nowhere indicated | **WIRED (auth only)** |
| Push (FCM) | Mobile declares `firebase_messaging` (`pubspec.yaml:40-41`); backend contains **zero** messaging/FCM code (grep `messaging|fcm|push|notification` over `app/`: only Firestore *snapshot* pushes). No token registration endpoint, no send path. | "FCM — push notifications (driver incoming alerts, customer updates)" (`app_config.dart:103`) | **FAKE** (dependency without sender) |
| Realtime (Firestore) | Backend writes snapshots fire-and-forget (`firestore.py:58-66`), disabled in dev (`:31`), client auth never implemented, shifts doc missing rule field (Step 2 G10) | Live trip status, dispatcher board, GPS tracking | **DEAD** (unreachable by clients) |
| WhatsApp | `/v1/chat` echo stub (`chat.py:17-23`); `WhatsAppDemo.jsx` is a 26 KB scripted fake; README claims a Cloud-API webhook + Gemini/Claude NLP (`README.md:10-21`) that doesn't exist | WhatsApp booking channel | **FICTION** |
| Email | Nothing anywhere (no SMTP/SES lib, no templates). Mock access-log mentions "sent welcome email" (`mockData.js:1362`) | Admin/billing email | **ABSENT** |
| Voice ("Asha") | 249-byte stub hook behind elaborate UI (Step 2 §2.9) | Voice-guided booking | **FAKE** |

`[DOES]` Net: the only message this platform can actually deliver to a human is a login OTP — and only with MSG91 credentials configured. **No customer can be informed of any trip event by any channel.**

---

## 6. Gap table — every `[MEANT]` feature vs implementation status

Statuses: **working** (executable as committed, possibly flawed) / **broken** (real code on both sides that cannot interoperate) / **stubbed** (placeholder code path exists) / **absent** (no backend reality).

| Feature | Status | Key evidence |
|---|---|---|
| Phone-OTP auth (customer/driver/owner) | working (API-direct; G2) | `auth.py`, `otp.py` |
| Console email/password auth + password reset + signup | absent | phantom endpoints, `authService.js:175-267` |
| Customer registration / member approval | absent | no route; `pending_approval` dead default (§1.7) |
| Trip request creation | broken (client paths) / working (API) | §2 hops 2–3 |
| Customer trip visibility (status/driver/PIN/track) | absent + dead realtime | §2 hops 4,7 |
| Customer cancel (request or trip) | absent | §1.1, §1.2 |
| Driver demand feed | broken (shape mismatch web; mock mobile) | §2 hop 5 |
| Driver accept w/ race protection | working (G5, G6) | `trip.py:121-196` |
| Trip lifecycle arrive/PIN/start/complete | working (PIN skippable, fare cap, self-reported distance) | §1.2 |
| Driver rejection / offer timeout / redistribution | absent | §3 |
| Dispatcher manual assignment / override | absent (UI mock only) | §3 |
| Live GPS tracking | broken (ingest works `driver.py:41-58`; egress dead) | G10 |
| Shift start/end | working (G4, G5) | `shifts.py` |
| Shift scheduling/roster/swaps/hour limits | absent (3 large mock UIs) | §1.4 |
| Razorpay order + capture webhook | working (G1; dev-mock lane) | `payment.py` |
| Client payment checkout | broken (no SDK in pubspec; mock screens) | §2 hop 10 |
| Refunds | absent (enum comment only) | §1.3 |
| Cash collection / reconciliation | absent | §1.3 |
| Trip feedback / driver ratings | absent (columns orphaned) | §2 hop 12 |
| Post-trip vehicle report | absent | `tripService.js:245-257` |
| Fleet maintenance lifecycle | absent (mock UI) | §1.6 |
| Vehicle/driver document expiry enforcement | absent (columns stored, never read) | §1.6 |
| Institution onboarding (application→approval) | absent (76 KB UI + mock queue) | §1.8 |
| Operator onboarding | absent (status enum used only to block login) | §1.8 |
| Owner-driver→institution threshold | absent (one orphan boolean) | Step 2 §3 |
| Onboarding fee matrix (revenue 1) | absent — not even mocked | §4.1 |
| Per-ambulance subscription billing (revenue 2) | absent (fully mocked UI/data) | §4.2 |
| Per-trip platform fee capture (revenue 3) | absent (`commission_rate` never read) | §4.3 |
| Cancellation fees | absent (mock constants) | §4.3 |
| Sales team / commissions | absent backend (frontend module + phantom Express API) | Step 2 §2.8 |
| Institution-configurable fares | absent (two conflicting hardcoded tables) | §4.3 |
| Push/SMS/email trip notifications | absent / fake | §5 |
| WhatsApp booking | fiction | §5 |
| Voice assistant | fake | §5 |
| Consent / DPDP data rights (export, audit view) | absent backend (web UIs + phantom APIs) | §1.7 |
| Audit logging | broken (service+tests exist; **no table migration**) | Step 1 §7 |
| Analytics events | broken (same) | Step 1 §7 |
| Platform config (fees, thresholds, SLAs) | absent (mock `platformConfig`) | §4 |
| Reporting (all consoles) | absent (mock) | Step 2 |

Count: **3 working-with-flaws clusters** (auth, driver trip spine, payment capture spine) against **30+ absent/broken/fake features** — and all three working clusters are reachable only by calling the API directly.

---

## 7. Verdict

The MVP's business logic is a thin, genuinely-engineered **driver spine** (request→accept→arrive→start→complete, with one real lock and one real webhook) walled off from every customer, every operator, every administrator, and every rupee of the actual business model. The three revenue streams score: **absent / mocked / half-a-column**. The most valuable business-logic artifacts to carry forward are not code: they are the *validated intent* embedded in the mock layer (per-vehicle ₹9,000 subscriptions with grace rules, 12% commission, cancellation fee tiers, rejection thresholds, shift hour bounds, document-verification pipeline, two fare tables awaiting reconciliation) — a de-facto product spec the backend never received. Step 4 will turn these into explicit salvage verdicts.
