# STEP 5 — Pre-Mortem & High-Scale Edge Cases

**Premise:** the rebuilt AarogyaVahan is live across India — thousands of institutions, tens of thousands of ambulances, emergency-grade latency expectations — and has just suffered catastrophic failure. We work backwards from each plausible catastrophe: trigger → propagation → blast radius → concrete architectural mitigation. Where the MVP already exhibited the failure in miniature, the evidence is cited (paths relative to `AarogyaVahanMVP`).

Tags: `[MINIATURE]` = the old code already demonstrates this failure mode; `[MITIGATION]` = named pattern the rebuild must adopt (these feed directly into Step 6's ARCHITECTURE.md / SCHEMA.md as binding requirements, referenced as **PM-x**).

---

## F1 — Concurrent dispatch race: one ambulance, two emergencies

**Trigger.** Two dispatchers (or auto-dispatch + a dispatcher override) assign the same on-shift ambulance to two simultaneous emergencies; or two drivers sharing a vehicle record both go on shift and both accept.

**Propagation.** Both assignments confirm to both customers → two families are told "ambulance en route" → one is silently unserved → discovered only when the vehicle doesn't arrive → re-dispatch starts 10+ minutes late, during the clinical golden hour.

**Blast radius.** Single-patient harm (potentially fatal), institutional trust loss, legal exposure. At scale, every duplicate assignment also poisons fleet-availability counts, causing cascading mis-dispatch in the same city.

**`[MINIATURE]`** The MVP hit the *request-side* version and fixed it: "RACE CONDITION FIX: Uses SELECT … FOR UPDATE … Prevents two drivers from accepting the same request simultaneously (TOCTOU bug)" (`app/services/trip.py:129-141`) — proof this class of bug already occurred. But the *vehicle-side* race is wide open: `start_shift` checks only that the **driver** has no active shift, never that the **vehicle** is free (`app/api/routes/shifts.py:34-59`), and there is no DB constraint (`alembic/versions/0002_trip_flow.py:49-70`). Two drivers can hold simultaneous active shifts on one ambulance today, and `accept_request` will happily create trips against both shifts (`trip.py:151-176`).

**`[MITIGATION]` PM-1**
- **Exclusivity as DB invariants, not application checks:** partial unique indexes — `UNIQUE (vehicle_id) WHERE status='active'` on shifts; `UNIQUE (vehicle_id) WHERE status IN (active trip states)` on trips/assignments. The database, not handler discipline, makes double-assignment unrepresentable.
- **Single claim point with pessimistic lock:** all assignment paths (auto-dispatch, dispatcher manual, driver accept) converge on one `claim_assignment()` operation: `SELECT … FOR UPDATE` on the dispatch offer + insert of the assignment row; the partial unique index is the backstop if any path bypasses the lock.
- **Optimistic version column (`lock_version`) on trips/shifts** for the longer-running mutations (dispatcher reassign vs driver state advance), with 409-on-stale-version surfaced to the console.
- **Idempotency keys on every assignment-creating call** so dispatcher double-clicks and client retries can't create siblings (see F9).

---

## F2 — Driver app offline mid-trip (network partition during multi-step mutation)

**Trigger.** Driver enters a connectivity dead zone (basement ER bay, rural highway) between `arrived` and `completed`. App-side state advances locally; server state is stale. On reconnect, the app replays actions — possibly twice, possibly out of order — or the driver finished the trip entirely offline.

**Propagation.** Server believes trip is `driver_arrived` for 45 minutes → dispatcher sees a stuck trip and reassigns or cancels → driver meanwhile transported the patient → on reconnect, replayed `start`/`complete` hit a cancelled trip → fare lost, trip record contradicts reality, customer charged late or never.

**Blast radius.** Per-trip data corruption; at fleet scale (tens of thousands of vehicles, Indian network conditions) this is a *constant background process*, not an edge case — hundreds of trips/day in degraded states, support queue explosion, revenue leakage.

**`[MINIATURE]`** The MVP has no offline story at all: every transition is a synchronous REST call with client-side retry (`lib/services/api_client.dart` retry, `src/config/api.js:100-131`), and `withRetry` re-POSTs non-idempotent mutations on "Server error" — `completeTrip` is wrapped in it (`src/services/tripService.js:200-206`), so a timeout-then-success already produces double-complete attempts. The state machine rejects them only by accident (status guard), returning errors the UI can't reconcile.

**`[MITIGATION]` PM-2**
- **Client-side durable command queue:** each lifecycle action recorded locally (SQLite/secure storage) with a client-generated **idempotency key** (`trip_id + transition + monotonic seq`) and device timestamp; replayed in order on reconnect.
- **Server-side idempotent transition ledger:** transitions append to `trip_events` with the idempotency key `UNIQUE`; replay of an applied transition returns the recorded result (200, not 409). Out-of-order replays resolved by the state machine: stale transitions acknowledged-and-ignored with explicit `superseded` response.
- **Fencing via assignment epoch:** every assignment carries an `assignment_epoch`; reassignment increments it; replayed driver actions carry their epoch and are rejected (with care instructions) if fenced out — this is what makes "dispatcher reassigned while driver kept driving" safe.
- **Offline grace policy as code:** trips in `in_progress` with no driver heartbeat for N minutes enter `contact_lost` (visible state, not silent staleness) via the sweeper; dispatcher console gets an action set (call driver, hold, reassign) instead of guessing from stale data.

---

## F3 — Payment captured, trip state lost (cross-system consistency failure)

**Trigger.** Razorpay captures the customer's money; the corresponding platform-side write fails — webhook delivery fails repeatedly, or the service crashes between webhook receipt and commit, or the payment row's trip linkage was never created because the order was made from a different replica/path.

**Propagation.** Customer's bank statement says paid; platform says `pending` → dunning/SMS asks them to pay again → double payment or support escalation → operator's settlement misses the trip → operator disputes platform statements → trust in the *ledger* (the heart of stream 3 revenue) collapses.

**Blast radius.** Financial: every affected trip is a dispute. Regulatory: payment-reconciliation failures at scale attract RBI/PA-PG scrutiny for the payment-aggregator relationship. Reputational with both sides of the marketplace.

**`[MINIATURE]`** `_handle_captured` for an unknown `order_id` logs a warning and **drops the event** (`app/services/payment.py:122-126`) — captured money with no platform record, silently discarded. And the realtime mirror is fire-and-forget *after* commit with "log and continue" on failure (`app/services/firestore.py:58-66`) — the dual-write anti-pattern: Postgres and the dispatch view can diverge permanently with no repair mechanism.

**`[MITIGATION]` PM-3**
- **Transactional outbox everywhere a commit must have side effects:** state change + outbox row in one Postgres transaction; a relay (with retries + dead-letter) delivers to the realtime channel, notification senders, and ledger projections. No direct post-commit pushes — this single pattern retires the `firestore.py` failure class.
- **Webhook inbox with replay:** every received webhook persisted raw (`webhook_inbox`: payload, signature, received_at, processing_status) *before* processing; processing is idempotent off the inbox; unknown order_ids park in `unmatched` for the reconciliation job instead of being dropped.
- **Daily (and on-demand) reconciliation job** diffing Razorpay's settlement/payment API against the local payments table — both directions (captured-but-unrecorded, recorded-but-uncaptured) — producing actionable exceptions, not logs.
- **Money as append-only double-entry ledger** (`ledger_entries`), never in-place status flips alone: a capture writes balanced entries (customer→platform escrow; platform fee; operator payable). State and money can then be audited independently and repaired forward (compensating entries), never edited.

---

## F4 — Subscription billing run collides with mid-month fleet changes

**Trigger.** The monthly billing run executes while institutions are adding/retiring ambulances; an institution moves from 4→5 vehicles on the 17th (also crossing an onboarding-matrix tier boundary); a retry of a crashed billing run re-bills institutions already invoiced.

**Propagation.** Invoice disputes ("you billed 5 vehicles for the full month") → finance manually adjusts → manual adjustments diverge from system state → next run compounds the error → institutions in `grace` for disputed (not delinquent) invoices → wrongful suspension of an active hospital's dispatch.

**Blast radius.** Revenue stream 2 (per-ambulance subscription) and stream 1 (matrix tiers) simultaneously; the wrongful-suspension path turns a billing bug into a patient-safety incident (suspension must never silently disable emergency dispatch — see F7).

**`[MINIATURE]`** The mock billing history shows the exact unsolved question: fleet 4→5 mid-period billed a flat 36,000→45,000 step with **no proration concept anywhere** (`src/data/mockData.js:1184-1187`); the backend has no billing code at all to even disagree with (Step 3 §4.2). The grace-tracking idea exists only as `graceUsed: 1, graceLimit: 3` mock fields.

**`[MITIGATION]` PM-4**
- **Event-derived billing, not point-in-time counts:** vehicle activation/retirement events produce `subscription_line_items` with `active_from/active_to`; the run prices day-prorated line items. Mid-month changes are then arithmetic, not ambiguity.
- **Idempotent billing runs:** `billing_runs(run_id, period, status)` with per-institution `invoice UNIQUE (institution_id, period, run_kind)`; a re-run can only no-op or resume, never double-invoice. Run executes per-institution in independent transactions (one bad tenant doesn't abort the fleet).
- **Snapshot pricing inputs onto the invoice:** the per-vehicle rate, matrix tier, and fleet-size evidence are copied into invoice lines at generation (immutable against later config edits — same rule as fare snapshotting).
- **Tier evaluation at billing boundary with explicit effective-dating:** matrix tier changes (fleet crossing a band) take effect from the *next* period unless the contract says otherwise — encoded as policy in code, with the decision logged on the invoice.
- **Dunning as a state machine with human gates:** `due → grace(n of limit) → overdue → suspension_pending → suspended(billing) `— and `suspended(billing)` degrades *new* non-emergency bookings only; active trips and emergency dispatch remain serviceable until a human confirms full offboarding (links to F7).

---

## F5 — Owner-driver crosses the >1 ambulance threshold mid-billing-cycle

**Trigger.** A solo owner-driver activates a second ambulance on day 12 of the cycle. Per business rule, they must now be an institution: different onboarding-fee tier, institution-grade subscription, possibly different commission terms.

**Propagation (if mishandled).** Billing doesn't notice → they pay solo rates for an institution-sized operation (stream 1+2 leakage at scale: thousands of operators discover the loophole). Or billing notices abruptly → mid-cycle retroactive invoice + forced re-registration → the operator's vehicles are blocked mid-trip → supply-side churn and a reputation for billing ambushes.

**Blast radius.** Systematic revenue leakage or systematic supply churn, depending on which way it's mishandled; data-model chaos if "promotion" is implemented as destructive row migration (orphaned trips/payments pointing at a deleted operator).

**`[MINIATURE]`** The entire threshold rule is one orphan boolean nothing reads (`app/models/driver.py:30`; Step 2 §3); `create_vehicle` inserts unconditionally with no count check (`app/api/routes/vehicles.py:29-43`); there is no institution-creation path to promote into, and no history table to record a transition. The MVP would have allowed unlimited silent threshold crossings.

**`[MITIGATION]` PM-5**
- **Enforce at the state change, not by audit:** second-vehicle *activation* (not creation — drafts are fine) requires an open/approved `operator_promotion` case. The check is a DB-backed guard (count of active vehicles per operator) inside the activation transaction, race-safe under the same lock discipline as F1.
- **Promotion as recorded event with effective date:** `operator_promotions(operator_id, from_kind, to_kind, trigger, fleet_size_at_trigger, effective_at, approved_by)` — append-only. Identity is *not* migrated: the operator aggregate persists; its `kind` and its billing profile change. All FKs survive.
- **Billing integration by effective-dating:** the promotion's `effective_at` splits the cycle's line items (solo rate before, institution rate after — same proration machinery as PM-4); onboarding-fee delta invoiced as its own line with the matrix snapshot.
- **Grace-window policy encoded:** activation of vehicle #2 can be allowed immediately with promotion obligations starting `effective_at = activation date`, while paperwork completes within N days; failure path = vehicle #2 (only) auto-deactivates — never the in-service vehicle #1, never mid-trip.

---

## F6 — Mass-casualty event: 50× demand spike in one city for 3 hours

**Trigger.** Industrial accident / rail incident / stampede. One city's request volume goes 50× for 3 hours; every institution's dispatchers, every driver app, every anxious-family status screen polls at maximum rate simultaneously.

**Propagation.** Request-creation writes + status polling saturate the API → p99 latency climbs → mobile clients retry (the MVP's exponential backoff starts at 1 s and retries 3× — effectively a 4× amplification under timeout, `api.js:100-131`) → connection pool exhaustion → *nationwide* outage from one city's surge → drivers can't update trip states anywhere in India → dispatch fully blind during a disaster.

**Blast radius.** The worst possible: total platform failure during the exact event the platform exists for, with national scope from a city-local cause.

**`[MINIATURE]`** No backpressure exists anywhere: the pending-request feed is an unbounded institution-wide query (`trips.py:91-98`, no LIMIT); polling is the only update mechanism (realtime layer dead — Step 2 G10); retry amplification is built into both clients (`api.js`, `api_client.dart`); rate limits exist only on OTP and the echo endpoint (`auth.py:23,54`, `chat.py:18`). The lazy-expiry design means the disaster's unserved requests *never terminalize*, leaving a permanent pending mountain (`trip.py:146-149`, Step 3 §1.1).

**`[MITIGATION]` PM-6**
- **Cell isolation by region:** city/region as a deployment + data partitioning cell (at minimum: per-region rate budgets and connection-pool partitions; at maturity: regional read replicas and queue shards). One city's surge consumes its own budget, not Mumbai's.
- **Queue + backpressure at the write edge:** request creation accepts fast (202 + request id) into a durable queue; dispatch matching consumes at sustainable rate; explicit load-shedding tiers (shed analytics first, then non-emergency scheduled bookings, never live-trip transitions) — priority lanes by endpoint class enforced at the gateway.
- **Push, don't poll:** status fan-out via the realtime channel (outbox-fed) and push notifications; client polling only as degraded fallback **with server-controlled `Retry-After`** honored by the client SDK (retire blind exponential retry; cap retries on mutations to idempotent replays only — PM-2).
- **Surge mode as an explicit operational state:** per-city flag that relaxes matching (wider radius, institution-pooling agreements), enables batch assignment for dispatchers, freezes non-essential background jobs, and pre-scales workers. Activated by ops or auto-triggered on queue-depth SLO breach.
- **Disaster drill in CI:** load test profile = 50× single-city for 3 h is a release gate, not an aspiration.

---

## F7 — Institution offboarding with active trips and unpaid invoices

**Trigger.** A hospital exits (contract dispute, closure, acquisition) while 6 trips are in progress, 40 customers have future scheduled bookings, ₹1.4 L invoices are unpaid, and 22 drivers + 9 vehicles are attached.

**Propagation (if mishandled).** Hard-disable on offboard → drivers' tokens/locks fail mid-patient-transport → trips stranded in non-terminal states forever → payments for completed-during-offboarding trips unattributable → unpaid invoices lose their enforcement lever once data access is cut → customers with the institution's app affiliation can't see history (DPDP data-access obligations breached).

**Blast radius.** Patient safety (mid-trip lockout), legal/regulatory (data retention + access), revenue (uncollectable AR), and data integrity (permanently non-terminal records polluting every report).

**`[MINIATURE]`** The MVP's *only* offboarding mechanism is a login block: `offboarded` operators/drivers simply can't authenticate (`app/services/auth.py:15,27,71,91`) — which, combined with 15-min access tokens, is precisely the "driver locked out mid-trip" failure. Nothing drains trips, nothing handles the institution side at all (`subscription_status` never written — Step 3 §1.8), and refresh tokens live 7 days with no revocation (G9, `auth.py:136-142`) — so the *opposite* failure also exists: offboarded staff retain working tokens for up to a week.

**`[MITIGATION]` PM-7**
- **Offboarding as a saga, not a status:** `offboarding_cases` with ordered, compensable steps: freeze new bookings → drain active trips to terminal states (with SLA + dispatcher tooling) → settle payments/ledger → final invoice + AR handover → revoke access (token denylist via JTI — the MVP's own TODO F13) → archive with retention clock. Each step idempotent, resumable, audited.
- **Terminal-state guarantee:** a trip may never be stranded — `cancelled(reason=institution_offboarded)` with customer notification + (policy) re-dispatch assistance is the forced fallback after drain SLA.
- **Access revocation ≠ data deletion:** post-offboard, institution data enters read-only retention (DPDP `retainedUntil` discipline from the abandoned Mongo schema, `docs/phase2-db-schema.md:5-7`); customers retain access to *their own* trip history independent of institution status (tenancy model must make customer-owned views survivable — Step 6).
- **AR decoupled from access:** invoices and the dunning ledger live on after offboarding; collection workflows don't depend on the tenant being "active."

---

## F8 — Eventual-consistency failure: dispatch view vs fleet reality

**Trigger.** The dispatcher console (read model / realtime cache) shows ambulance AV-07 available at City Hospital; in reality it went to maintenance 20 minutes ago / its driver ended shift / it's mid-trip — the sync event was lost.

**Propagation.** Dispatcher assigns AV-07 → assignment fails late or, worse, succeeds against the stale record → emergency waits on a phantom vehicle → meanwhile genuinely-available vehicles sit idle because *their* updates were also lost → dispatchers stop trusting the console and revert to phone calls → the platform's core value (coordinated dispatch) is dead even though every service is "up."

**Blast radius.** Silent, cumulative, city-wide degradation — the most insidious failure here because no alarm fires: the system lies confidently.

**`[MINIATURE]`** This is the MVP's realtime design failing three ways at once: snapshots pushed fire-and-forget post-commit with failures logged-and-forgotten (`firestore.py:58-66`) — lost updates by design; the shifts snapshot omits the field its own security rule filters on, so even delivered updates are unreadable (`firestore.py:108-120` vs `firestore.rules:52-55`); and clients can't authenticate to the channel at all (G10). The committed system's dispatch view wasn't eventually consistent — it was *never* consistent.

**`[MITIGATION]` PM-8**
- **Outbox-fed projections with ordering and versioning:** every fleet/trip/shift change emits a versioned event (entity version = the `lock_version` from PM-1) through the outbox; the read model stores `last_applied_version` per entity and rejects regressions; the relay retries until ack.
- **Self-healing reads:** consumers detect gaps (version skips) and request entity re-sync; a periodic **anti-entropy sweep** diffs read model vs Postgres (sampled continuously, full nightly) and emits repair metrics — "read-model staleness" is a first-class SLO with alerting.
- **Assignment validates against the source of truth, never the view:** the console may *suggest* from the read model, but `claim_assignment()` re-checks eligibility (shift active, vehicle in_service, no active trip — the PM-1 invariants) inside the locking transaction. Stale views then cost one rejected suggestion, never a phantom dispatch.
- **Staleness made visible:** every console tile carries its data age; beyond threshold it renders as degraded (grey, "verifying…") rather than confidently wrong — the UI contract for trust.

---

## F9 — Client retry storm creates duplicate bookings (cross-cutting idempotency failure)

**Trigger.** A panicking family member's booking POST times out at the gateway but commits server-side; the app retries; three trip requests for one patient now exist; auto-dispatch sends three ambulances.

**Propagation.** Duplicate dispatches burn scarce supply (catastrophic under F6 surge, when timeouts are *common*); duplicate payment orders confuse capture matching (F3); duplicate cancellations/completions corrupt the ledger.

**`[MINIATURE]`** Both shipped clients wrap **non-idempotent POSTs** in blind retry: `withRetry` re-fires on "Network error"/"Server error" for `createTripRequest`, `completeTrip`, `acceptTripRequest` (`src/services/tripService.js:37-40,95-98,200-205`; `lib/services/trip_service.dart:41-45`) with no idempotency key anywhere in the API surface (no header, no body field — `app/schemas/*.py`).

**`[MITIGATION]` PM-9**
- **Idempotency-Key header mandatory on every mutating endpoint**, persisted (`idempotency_keys`: key, endpoint, request hash, response, expiry) — replays return the stored response. Enforced by middleware; a mutation without a key is a 400 in non-legacy clients.
- **Natural-key backstops in schema:** e.g. at most one open trip request per (customer, ambulance_type) within a time window — partial unique index — so even a key-less duplicate cannot fan out to dispatch.
- **Retry budget in the client SDK:** retries only with the same idempotency key, capped, jittered, honoring `Retry-After` (ties into PM-6).

---

## F10 — Auth/OTP dependency outage at the worst moment

**Trigger.** MSG91 (or the SMS route to a specific telco) goes down regionally for 2 hours — exactly when F6-style demand means thousands of *new* users try to log in.

**Propagation.** No OTP → no login → no booking, for every new/re-authenticating user; existing sessions survive only until access-token expiry (15 min in MVP) if refresh also depends on a healthy auth path. Support channels flood; emergency callers are locked out of an emergency service.

**`[MINIATURE]`** Single SMS provider, hard dependency: `send_otp_sms` fails → HTTP 503 → login impossible (`app/api/routes/auth.py:40-48`); no fallback channel, no provider abstraction (`msg91.py` is the only sender). The 3-sends-per-10-min rate limit (`otp.py:13`) compounds during retries: users who request thrice during the outage are then locked out for the recovery window too.

**`[MITIGATION]` PM-10**
- **Multi-provider OTP with circuit breaker + failover** (MSG91 → secondary SMS gateway → WhatsApp OTP/voice call), behind one `OtpSender` port; provider health drives routing.
- **Session continuity decoupled from OTP:** refresh tokens validated locally (signature + denylist check) — an SMS outage must never log out existing users; refresh-token lifetime and rotation designed so an OTP outage degrades only *new* logins.
- **Rate-limit awareness of provider failures:** failed *sends* (provider 5xx) don't consume the user's send budget.
- **Break-glass emergency booking lane (policy decision to take):** unauthenticated emergency request with phone callback verification, heavily rate-limited and fraud-monitored — decide deliberately at design time, not during the outage.

---

## Cross-cutting mitigation matrix

| Pattern | Scenarios it serves | Step 6 artifact |
|---|---|---|
| Transactional outbox + relay (no dual writes) | F3, F6, F8 | Architecture: event backbone; Schema: `outbox_events` |
| Idempotency keys (client header + server store) | F1, F2, F3, F9 | Schema: `idempotency_keys`; API convention |
| Partial unique indexes as business invariants | F1, F5, F9 | Schema: shifts/trips/requests constraints |
| Pessimistic claim + optimistic `lock_version` | F1, F2, F8 | Schema: version columns; Dispatch module contract |
| Append-only ledgers (money, trip events, promotions) | F3, F4, F5, F7 | Schema: `ledger_entries`, `trip_events`, `operator_promotions` |
| Saga with compensation (offboarding, promotion, settlement) | F5, F7 | Architecture: workflow runner |
| Sweepers / scheduled actors (expiry, contact-lost, anti-entropy, reconciliation, dunning) | F2, F3, F4, F6, F8 | Architecture: job substrate (absent in MVP — Step 2 §2.11) |
| Queue + backpressure + load-shedding tiers + cell isolation | F6, F9, F10 | Architecture: gateway & capacity policy |
| Versioned read-model projections + anti-entropy + visible staleness | F6, F8 | Architecture: realtime/read-model layer |
| Effective-dated pricing snapshots + prorated line items | F4, F5 | Schema: billing module |
| Token revocation (JTI denylist) + offboarding access saga | F7 | Architecture: identity module |
| Provider abstraction + circuit breakers (SMS, payments, push) | F3, F10 | Architecture: integration ports |

## Design invariants for Step 6 (binding)

1. **No state change without a transaction-local outbox event** (PM-3).
2. **No mutating endpoint without an idempotency key** (PM-9).
3. **No business exclusivity enforced only in application code** — every "at most one" gets a DB constraint (PM-1).
4. **No money movement without balanced ledger entries; no in-place edits to financial rows** (PM-3, PM-4).
5. **No status that cannot be reached by code, and no terminal-state gaps** — every entity reaches a terminal state by user action *or* sweeper, never "stranded by inattention" (PM-2, PM-7; anti-pattern: MVP's immortal `pending` requests).
6. **Assignment decisions re-validate against source of truth inside the claiming transaction** — read models advise, Postgres decides (PM-8).
7. **Pricing/fee inputs are snapshotted onto the financial artifact they produce** (PM-4, PM-5).
8. **Degradation is explicit and visible** — surge mode, contact_lost, data-age indicators, suspension that never silently kills emergency dispatch (PM-2, PM-4, PM-6, PM-8).
9. **Every third-party dependency has a stated failure behavior** — failover, queue, or declared hard-down — decided at design time (PM-10).
10. **Access revocation is a step in a drain saga, never an instant kill mid-trip** (PM-7).
