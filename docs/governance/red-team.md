# Product Red Team [RED]

A structured walkthrough of the product as a bad actor, an edge-case user, or a system under stress. Not a security test (that's Adversarial Sweep) — this is about finding product logic holes that real users will find.

Run at Phase 2, Phase 4, and Phase 5 gates.

---

## How to run

Use the real staging API and app. Each scenario lists: actor · action · expected outcome · actual outcome.

Record actual outcome. A phase gate does not close with any "blocked" or "wrong" result.

---

## Phase 2 — Booking Logic

### R2.1 Cancel after dispatch

**Actor:** Patient
**Action:** Trip is in `en_route` state. Patient calls `DELETE /v1/requests/{id}`.
**Expected:** Error — cannot cancel after driver is en route. Cancellation fee policy applies if within cancellation window.
**Why this matters:** MVP had no cancellation policy enforcement; drivers were dispatched with no recourse.

---

### R2.2 Duplicate accept

**Actor:** Two drivers simultaneously accept the same offer.
**Action:** Concurrent `POST /v1/offers/{id}/accept` — simulate with two parallel API calls.
**Expected:** One gets 200; the other gets 409 with message "Offer already claimed". No 500.
**Why this matters:** Race condition that caused silent data corruption in MVP.

---

### R2.3 Missing staff bypass — BLS vehicle

**Actor:** Fleet manager
**Action:** `POST /v1/shifts` for a BLS vehicle, omitting `staff_ids`.
**Expected:** 422 — "BLS ambulance requires at least one qualified medical staff on shift".
**Why this matters:** Regulatory requirement; sending an unequipped ambulance to a BLS case is a safety failure.

---

### R2.4 Offer TTL abuse

**Actor:** Driver
**Action:** Accept an offer whose Redis TTL has expired (simulate by waiting past TTL or manually expiring Redis key).
**Expected:** 422 — offer expired; cannot accept. No trip created.
**Why this matters:** Stale offers were a source of ghost assignments in the MVP.

---

### R2.5 Second vehicle threshold bypass

**Actor:** Solo operator
**Action:** Attempt to register and activate a 2nd vehicle without going through promotion case.
**Expected:** 409 — promotion case required before 2nd vehicle activation.
**Why this matters:** Business invariant; solo operators at institution rates is a billing hole.

---

### R2.6 Cross-tenant booking

**Actor:** Patient member of Institution A
**Action:** Submit trip request specifying Institution B's vehicle directly (if ID is guessable).
**Expected:** Request is created but dispatched to eligible vehicles network-wide; patient cannot specify a vehicle at booking time.
**Why this matters:** White-label app shows institution branding; patient should not bypass dispatching.

---

### R2.7 PIN brute force

**Actor:** Driver
**Action:** Call `POST /v1/trips/{id}/verify-pin` with 10 wrong PINs.
**Expected:** After N wrong attempts (from settings), trip moves to a `contact_lost` / disputed state; notifications sent to both patient and dispatcher.
**Why this matters:** PIN is a safety check; unlimited retries defeat it.

---

## Phase 4 — Web Console

### R4.1 Dispatcher assigns frozen tenant vehicle

**Actor:** Dispatcher
**Action:** Attempt to manually assign a vehicle belonging to a tenant with `dispatch_frozen = True`.
**Expected:** Web console shows "Tenant suspended — cannot dispatch" and blocks the action.

---

### R4.2 Admin approves fake documents

**Actor:** Onboarding admin
**Action:** Upload a clearly incorrect document (e.g., a blank PDF) as a vehicle registration certificate and attempt to approve it.
**Expected:** System allows approval (document content validation is human responsibility); but audit log records approver identity and timestamp.
**Why this matters:** Fraud vector — audit trail is the control here.

---

### R4.3 Reassign during active trip

**Actor:** Dispatcher
**Action:** Reassign a trip that is in `in_progress` state (driver and patient in the ambulance).
**Expected:** Error or warning — reassignment during active trip is a restricted action requiring escalated role or reason.

---

## Phase 5 — Mobile & End-to-End

### R5.1 Patient double-book

**Actor:** Patient
**Action:** Patient books a trip; before the first offer expires, submits another booking request.
**Expected:** Second request returns error — "You already have an active trip request". Or if allowed, it is a new independent request (policy decision — confirm before implementing).

---

### R5.2 Driver GPS coordinate teleport

**Actor:** Driver (or a compromised device)
**Action:** Send GPS heartbeats with coordinates that place the driver 100km away, then immediately at the destination.
**Expected:** Server detects impossible movement speed; marks heartbeats as `suspect: true`; does not update authoritative last-known position; dispatches alert to ops.

---

### R5.3 Cash collected tap from home

**Actor:** Driver
**Action:** Trip is active; driver is 10km from destination. Tap "Cash Collected".
**Expected:** Client shows warning ("You are too far from destination"). Server returns 422 regardless. Trip does not move to cash-collected state.

---

### R5.4 Offline booking attempt

**Actor:** Patient
**Action:** Patient opens app with no network connection; attempts to book.
**Expected:** Clear offline state indicator; booking form is disabled or shows "No connection" — not a crash.

---

### R5.5 Driver completes trip without patient

**Actor:** Driver
**Action:** Driver marks "Arrived" but patient doesn't show up. After X minutes, driver marks "No Show".
**Expected:** Trip moves to `no_show` state; patient notified; no-show fee policy applied; driver freed for next assignment.

---

## Record

| Phase gate | Date | Conductor | Items failed | Status |
|---|---|---|---|---|
| Phase 2 | — | — | — | ⬜ |
| Phase 4 | — | — | — | ⬜ |
| Phase 5 | — | — | — | ⬜ |
