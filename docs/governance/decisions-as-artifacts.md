# Decisions as Artifacts

Every non-obvious architectural or product decision is recorded as an ADR (Architecture Decision Record) in `docs/decisions/`.

---

## The rule

A decision must become an ADR when:

1. It closes off a viable alternative (choosing X means not choosing Y)
2. Future developers would reasonably question why this was done
3. It has money, security, or compliance implications
4. It contradicts common practice and the reason is non-obvious

A decision does NOT need an ADR for:
- Following established conventions (pydantic models, async SQLAlchemy patterns)
- Implementation details within a module that don't affect other modules
- Things that are self-evident from the code

---

## ADR format

Use `docs/decisions/ADR-000-template.md` as the base. Required fields:

```markdown
# ADR-NNN — Title

**Date:** YYYY-MM-DD
**Status:** Proposed | Accepted | Superseded by ADR-NNN
**Deciders:** [who was involved]

## Context
What is the problem? What forces are at play?

## Decision
What was decided?

## Consequences
What becomes easier? What becomes harder? What is now off the table?

## Alternatives considered
What else was evaluated and why it was rejected?
```

---

## When to write an ADR

**Before writing code** for a non-obvious decision. Not after.

The purpose is to capture the reasoning while it is fresh. An ADR written after the fact captures what was done but not why — which is the only thing that matters to future readers.

---

## ADR Index

Maintained in `BUILD-TRACKER.md §ADR Index`. Each ADR is one row.

Current founding ADRs (already decided, written at project start):

| # | Title |
|---|---|
| ADR-001 | Modular monolith over microservices |
| ADR-002 | All money as BIGINT paise |
| ADR-003 | Offer-based dispatch over driver-pull FIFO |
| ADR-004 | Single Razorpay account (marketplace model) |
| ADR-005 | Dual GPS streams: phone primary, AIS-140 fallback |

---

## Decisions that will likely need ADRs during the build

These are anticipated decision points — not pre-decided. An ADR is required at the point the decision is made:

- Choice of Redis data structure for dispatch offer queue (string vs sorted set vs stream)
- How to handle the realtime WebSocket channel token (short-lived JWT vs signed cookie)
- How to implement the background GPS service in Flutter (background_service vs Workmanager vs platform channel)
- UPI mandate provider choice (Razorpay vs direct NPCI partner)
- Landing page technology (Next.js vs plain HTML vs Astro)
- Whether to allow patients without OTP (future: email/social login)
- Ambulance GPS source of truth during disputes (AIS-140 vs phone — which wins?)
