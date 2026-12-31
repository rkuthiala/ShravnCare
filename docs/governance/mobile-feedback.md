# Mobile Feedback & Purge [MOB]

Run after each mobile release. First run at Phase 5 gate (staging smoke run feedback).

Two parts: **collect** (gather all feedback and crash signals) and **purge** (close items that are noise or won't be actioned).

---

## Part 1 — Collect

### Crash signals

Source: Sentry mobile project (configured in Phase 5 via `sentry_flutter`)

1. Open Sentry → filter to mobile project → last 7 days
2. Export issue list: title, count, affected users, first seen, last seen
3. Tag each issue: `crash | anr | handled_error | warning`
4. Copy into the triage table below

### ANRs (Android Not Responding)

Source: Google Play Console → Android Vitals (if app is published); or local device logs for staging

### User-reported friction

Source: Any direct feedback channels (TestFlight feedback, internal testers, support tickets)

### Performance signals

Source: `telemetry-baseline.md` measurements

- Cold start time (Phase 5 SLO: < 3s)
- GPS sender battery drain (anecdotal from testers)
- Network error rate on weak 4G / 2G connections

---

## Part 2 — Triage

For each collected item, assign one of four dispositions:

| Disposition | Meaning |
|---|---|
| **Fix now** | Blocks a user from completing a core flow. Must be fixed before Phase 5 gate closes. |
| **Fix next** | Degrades experience; should be in the next release cycle. |
| **Monitor** | Intermittent; not enough signal yet. Watch in production. |
| **Purge** | Noise. Expected behaviour misread as a bug, test environment artifact, or won't-fix with documented reason. |

**Purge rule:** An item is purged when one of these is true:
- Reproducible only in a specific test environment condition that won't occur in production
- Expected behaviour that the user/tester misunderstood
- Known limitation that is documented and accepted (e.g., GPS accuracy on specific devices)
- Duplicate of an already-tracked item

Purged items are **not deleted** — they stay in the triage table with disposition `purge` and a reason. This prevents the same item being raised again.

---

## Triage Table (Phase 5)

| # | Source | Title | Count | Disposition | Owner | Resolution |
|---|---|---|---|---|---|---|
| — | — | — | — | — | — | — |

---

## Phase 5 Gate Requirement

The gate requires:
- [ ] Triage table populated with all Sentry issues from staging smoke run
- [ ] All `Fix now` items resolved before gate closes
- [ ] All `Purge` items have a documented reason
- [ ] Cold start time measured and recorded in `telemetry-baseline.md`

---

## Subsequent Releases

Repeat this protocol within 72 hours of each mobile release. The triage table is appended (not replaced) — historical items remain visible.
