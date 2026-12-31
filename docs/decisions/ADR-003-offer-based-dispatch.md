# ADR-003 — Offer-Based Dispatch over Driver-Pull FIFO

**Date:** 2026-06-01
**Status:** Accepted
**Deciders:** Rohit Kuthiala (founder), architecture review

---

## Context

The predecessor used a driver-pull model: available drivers polled a queue and the first to claim a trip got it. This caused several failures documented in `docs/forensics/03-business-logic.md §3`:
- No ranking by proximity or type compatibility — patients got the nearest available driver, not the most appropriate one
- Drivers could cherry-pick trips (take only short/easy ones, ignore others)
- No timeout or expiry mechanism — trips sat in the queue indefinitely
- No audit trail for why a specific driver was matched to a specific trip

For an emergency service, the quality of the dispatch match matters. A BLS request must get a BLS vehicle with staff. The closest appropriate vehicle should be offered first, not the most aggressive clicker.

## Decision

Use an **offer-based (push) dispatch model**:
1. Platform ranks eligible drivers/vehicles for a request using explicit criteria (type compatibility, proximity, on-shift status, staff availability, acceptance rate, driver score)
2. A time-limited offer (TTL) is sent to the best match
3. If accepted within the TTL, the trip is claimed; if rejected or expired, the next-ranked driver is offered
4. First valid accept under `SELECT … FOR UPDATE` wins (prevents duplicate assignment)
5. Manual dispatch by a dispatcher overrides this flow but goes through the same claim path with audit

## Consequences

**Easier:**
- Platform controls dispatch quality (not driver self-selection)
- BLS/ALS staff requirement is enforced at ranking time
- Driver scoring and acceptance rate tracking is natural
- Audit trail per dispatch (who was offered, who accepted, what was the ranking)
- Surge pricing can be factored into ranking without changing the flow

**Harder:**
- More complex than a simple queue claim — requires TTL management, re-ranking on rejection
- Driver experience: driver cannot browse and choose trips; they accept or reject what's offered
- Latency: each rejection + re-rank adds latency to assignment time (mitigated by short TTLs and parallel offers in future)

**Off the table:**
- Driver-pull model — removes platform control over match quality; recreates the MVP failure
- Broadcast to all drivers — creates congestion and gaming; unsuitable for emergency services

## Alternatives considered

| Alternative | Why considered | Why rejected |
|---|---|---|
| Driver-pull FIFO | Simple; used by MVP | No quality control; drivers cherry-pick; no proximity ranking; recreates documented failures |
| Broadcast to all eligible drivers (first accept wins) | Maximum speed | Creates panic clicks; no ranking; drivers game by being fastest clicker; unsuitable for emergency |
| Fixed assignment (platform assigns with no driver confirmation) | Maximum control | Drivers may be unavailable or on a break; creates ghost assignments; no safety valve |
