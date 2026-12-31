# Core Telemetry Metrics [TEL]

Defines the SLOs (Service Level Objectives) that the system must meet, and what to measure when. Baseline established at Phase 2; formally measured at Phase 5.

---

## SLOs

These are not aspirational — they are thresholds. If a phase gate measurement falls below an SLO, the gate does not close until the cause is investigated and either fixed or the SLO is explicitly revised with a documented reason.

| Metric | SLO | Measurement point |
|---|---|---|
| Dispatch offer issued after `RequestCreated` | p99 < 3s | Phase 2 gate |
| Trip request to driver assignment | p95 < 30s | Phase 2 gate |
| `GET /v1/trips/{id}` response time | p99 < 200ms | Phase 4 gate |
| Outbox relay lag (event created → processed) | p99 < 10s | Phase 2 gate |
| SMS OTP delivery success rate (primary provider) | > 95% | Phase 2 gate |
| Webhook processing lag (inbox → processed) | p99 < 60s | Phase 3 gate |
| Billing run duration (per tenant) | p99 < 30s | Phase 3 gate |
| Mobile crash rate (staging smoke run, 50 trips) | < 0.1% | Phase 5 gate |
| Flutter app cold start to OTP screen | < 3s (mid-range Android) | Phase 5 gate |

---

## What to measure and how

### Phase 2 — Dispatch latency

**Tool:** Structured logs + manual timing

After completing the booking loop demo (20 test bookings):
1. Extract log lines: `grep "RequestCreated\|OfferIssued" logs/api.log`
2. Compute: `offer_issued_at - request_created_at` for each trip
3. Sort; take p99
4. Record below

**Also measure:**
- `AssignmentClaimed_at - request_created_at` (request to assignment p95)
- Outbox lag: `processed_at - occurred_at` for each outbox event

### Phase 2 — OTP delivery

After 20 OTP sends in staging:
1. Check MSG91 delivery report API
2. Count successful deliveries
3. Record: `delivered / total`

### Phase 3 — Billing metrics

Time a billing run with 10 vehicles over a 30-day period:
- Start timer before `RunBilling()`
- Stop after invoice created and persisted
- Record duration in seconds

### Phase 5 — Mobile metrics

During 50-trip staging smoke run:
1. Use Sentry to count crashes/errors
2. Compute: `crashes / total_sessions`
3. Time cold start: from app launch to OTP screen rendered (average over 5 launches on a mid-range Android device)

---

## Baseline Record

| Metric | Phase 2 measured | Phase 3 measured | Phase 5 measured |
|---|---|---|---|
| Dispatch offer p99 | — | — | — |
| Request-to-assignment p95 | — | — | — |
| Outbox lag p99 | — | — | — |
| SMS delivery rate | — | — | — |
| Webhook processing p99 | — | — | — |
| Billing run p99 | — | — | — |
| Mobile crash rate | — | — | — |
| Flutter cold start | — | — | — |

---

## Alerting (wired in Phase 4)

Configure CloudWatch alarms for:
- Outbox events unprocessed > 5 minutes (PagerDuty / email)
- Webhook inbox unprocessed > 10 minutes
- API error rate > 1% over 5-minute window
- DB connection pool > 80% utilisation
- Dispatch queue depth > 50 unassigned requests

These alerts are not a gate requirement — they must be configured but do not need to fire during testing.
