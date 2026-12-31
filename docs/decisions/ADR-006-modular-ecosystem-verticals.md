# ADR-006 — Modular Ecosystem & Pluggable Healthcare Verticals

**Date:** 2026-12-27
**Status:** Accepted
**Deciders:** Rohit Kuthiala (founder), CTO architecture review

---

## Context

AarogyaVahan launches first in the Tricity Pilot (Chandigarh, Mohali, Panchkula) as a B2B2C ambulance & patient-transport operating platform (`vahan`). However, the product roadmap (see `_docs/expansion-ventures/`) anticipates adjacent healthcare verticals built on the exact same multi-tenant identity, billing, ledger, notification, DPDP compliance, and dispatch infrastructure:
- **`vahan`** — Ambulance & patient transport (Tricity Pilot launch vertical)
- **`seva`** — Two-wheeler health workers (chronic monitoring, post-discharge visits, maternal/newborn, elderly checks)
- **`doot`** — Tiered emergency volunteer/responder mesh (Raksha Setu / AarogyaDoot)
- **`homecare`** — Scheduled hospital-nurse home care, medicine delivery facilitation, and ShravnCare senior subscriptions

Hardcoding ambulance-only assumptions into shared tables would force a rewrite when the second vertical launches; conversely, building all four verticals up front would recreate the MVP's breadth-first failure (`docs/forensics/04-autopsy.md` RC3).

## Decision

Partition the modular monolith (ADR-001) into two clean architectural layers:

1. **Layer 1 — Shared Platform Core (6 modules, vertical-agnostic):**
   - `core` (tenants, onboarding, offboarding, vertical entitlements)
   - `identity` (users, multi-role grants, OTP/JWT/JTI, memberships, consents)
   - `billing` (onboarding fees, subscriptions, proration, per-trip/service fees, double-entry ledger, settlements, dunning)
   - `notifications` (SMS, push, email, WhatsApp via typed ports)
   - `audit` (append-only `audit_logs`, DPDP consent/DSAR/retention/breach)
   - `reporting` (disposable `rm_*` read-model projections)

2. **Layer 2 — Vertical-Aware Domain Layer (`fleet`, `booking`, `dispatch` + future vertical plugins):**
   - Carry a `vertical_code` enum discriminator (`vahan | seva | doot | homecare`, default `'vahan'`) on vertical-scoped domain entities (`vehicles`, `trip_requests`, `trips`, `subscriptions`).
   - **Boot-time module registry (`ENABLED_MODULES` env var):** Controls which vertical routers, workers, and event consumers mount at startup.
     - Standalone Tricity Pilot deployment: `ENABLED_MODULES=vahan`
     - Bundled multi-vertical deployment: `ENABLED_MODULES=vahan,seva,doot,homecare`
   - **Tenant-level entitlements (`tenant_vertical_entitlements` table, RLS-enabled):** Governs which verticals each tenant can access at runtime, audited by platform/master admin.
   - **Vertical capability contracts:** Future vertical plugins (`seva`, `doot`, `homecare`) implement domain-specific asset, eligibility, and fulfillment contracts and emit standard outbox events consumed by Layer 1 (`billing`, `notifications`, `audit`, `reporting`) without modifying core billing, auth, or dispatch invariants.

## Consequences

**Easier:**
- Tricity Pilot ships strictly `vahan` (`ENABLED_MODULES=vahan`) with zero speculative code for future verticals.
- Adding `seva`, `doot`, or `homecare` later requires zero schema migrations on `users`, `role_grants`, `ledger_entries`, `invoices`, `audit_logs`, or `outbox_events`.
- Each vertical can run standalone or bundled from the same codebase and CI pipeline.

**Harder:**
- Every Layer 2 query and unique/eligibility check must remain aware of `vertical_code` so future verticals cannot collide with `vahan` records.
- Boot-time router and Celery beat registration must respect `ENABLED_MODULES`.

**Off the table:**
- Forking separate repositories or separate databases for `seva`, `doot`, or `homecare`.
- Building `seva`/`doot`/`homecare` UI or business logic before `vahan` Tricity Pilot closes Phase 5.

## Alternatives considered

| Alternative | Why considered | Why rejected |
|---|---|---|
| Separate repo + DB per vertical | Full isolation between products | Duplicates auth, billing, ledger, DPDP compliance, and ops overhead; breaks shared tenant/patient identity |
| Build all 4 verticals in Phase 1–5 | Unified launch story | Violates RC3 ("one booking end-to-end before any second surface") and delays Tricity Pilot |
