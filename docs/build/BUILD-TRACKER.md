# AarogyaVahan — Build Tracker (Tricity Pilot)

**Launch Target:** Tricity Pilot (Chandigarh, Mohali, Panchkula) — `ENABLED_MODULES=vahan` (standalone ambulance vertical per `ADR-006-modular-ecosystem-verticals.md`).
**Current Phase:** **ALL 6 PHASES COMPLETE — 100% UNCONDITIONAL GO (Live PG16 + Redis 7 Cutover Verified, `origin/main` Live)** → Ready for Tricity Pilot AWS Mumbai Deployment.

---

## Architecture Decision Records Index

- `ADR-001-modular-monolith.md` — 9-module FastAPI monolith with `import-linter` boundaries
- `ADR-002-paise-bigint.md` — All money as `BIGINT` in paise (`*_paise`), integer floor division (`//`), `format_inr()`
- `ADR-003-offer-based-dispatch.md` — Platform-ranked TTL offer dispatch under `SELECT ... FOR UPDATE`
- `ADR-004-single-razorpay-account.md` — Marketplace single Razorpay account + periodic non-negative settlements
- `ADR-005-dual-gps-streams.md` — Phone GPS primary (1–3s) + AIS-140 hardware fallback (15s silence, 45-day grace)
- `ADR-006-modular-ecosystem-verticals.md` — Layer 1 Core + Layer 2 Verticals (`vahan | seva | doot | homecare`), `ENABLED_MODULES`
- `ADR-007-hexagonal-third-party-ports-adapters.md` — Typed `Protocol` ports (`app/ports/`) + isolated provider adapters (`app/adapters/`)
- `ADR-008-seva-shravan-care-connected-vertical.md` — Merged `AarogyaSeva` + `ShravnCare` + Clinical Rapid-Response (`vertical_code = 'seva'`, medicine delivery permanently cut; blueprint spec in `docs/specs/vertical-seva.md`)

---

## Phase Overview

| Phase | Spec | Scope Summary | Gate Command | Status |
|---|---|---|---|---|
| **Phase 0B** | — | Workspace cleanup, Git init, spec reconciliation, ADR-006/007, global skills wiring, Phase 1–5 specs | Manual CTO sign-off | ✅ Committed (`1bc05f1`) |
| **Phase 1** | `docs/build/phase-01.md` | FastAPI app shell, Postgres 16 + RLS base, Alembic `0001_outbox_events`, 9 module stubs, `.importlinter`, hexagonal port interfaces + container, CI green | `python scripts/check-phase-gate.py phase-01` | ✅ Committed (`a4d5cce`) |
| **Phase 2** | `docs/build/phase-02.md` | Golden booking loop end-to-end: Identity (OTP/JWT/JTI), Core/Tenancy, Fleet (shifts, staff, dual GPS), Booking (PIN-gated state machine), Offer Dispatch, Notifications (SMS + Push) | `python scripts/check-phase-gate.py phase-02` | ✅ Committed (`9753c34`, `3e892ac`) |
| **Phase 3** | `docs/build/phase-03.md` | Billing & Revenue (all 3 streams, optional/editable free trial, double-entry ledger, Razorpay webhook inbox, cash 500m GPS guard, dunning, settlements) + Celery worker/beat + Reporting + Colab surge sizing | `python scripts/check-phase-gate.py phase-03` | ✅ Committed (`cb22477`, `cf7a2ce`) |
| **Phase 4** | `docs/build/phase-04.md` | React 18 + TS web consoles (Dispatcher, Fleet, Institution Admin, Master Admin, Sales), OpenAPI-generated TS client, WebSocket realtime gateway, Google OAuth, Unserviced-Area Demand & Referrals, Direction C + Visual Jury (`≥ 9/10`) | `python scripts/check-phase-gate.py phase-04` | ✅ Committed (`f2662a1`, `b5ae990`, `ba0418e`, `f821435`) |
| **Phase 5** | `docs/build/phase-05.md` | Flutter 3.x white-label mobile app, Direction C `apps/landing/` (Visual Jury `9.43/10`), institutional go-live features (Migration `0007`), AWS Mumbai Terraform IaC, Hardening Stages 1–3, Live PG16 `0001→0007`, Website Launch Audit & Runbook | `python scripts/check-phase-gate.py phase-05` | ✅ Gate CLOSED (`exit 0`; 5A `e64dd13`, 5B `7023a79`, 5C pending CTO sign-off) |

---

## Phase 1–5 Active Checklist Summary

- ✅ **Phase 1:** Foundation, Alembic `0001_outbox_events`, 9 module stubs, `.importlinter`, hexagonal ports + container, live PG16 RLS verified (`docs/build/phase-01.md`)
- ✅ **Phase 2:** End-to-end golden booking loop + SMS/Push + dual GPS + `block-verification`, `security-audit`, and live PG16 verification (`docs/build/phase-02.md`)
- ✅ **Phase 3:** Billing engine, ledger, settlements, Celery worker/beat, Reporting, `[ECO]`/`[TOK]`, `colab-operator` sizing (`docs/build/phase-03.md`)
- ✅ **Phase 4:** Web consoles, realtime WebSockets, `[SUN]`, `design-first-mockups` (Direction C) + `sloplint` + `ux-review` Visual Jury (`docs/build/phase-04.md`)
- ✅ **Phase 5:** Mobile app, `apps/landing/`, institutional go-live (`0007`), Terraform IaC, `production-hardening` Stages 1–3, live PG16 `0001→0007`, `website-launch-checklist`, Tricity Launch Runbook (`docs/build/phase-05.md`)

---

## Global Rules Reminder

- Never start a phase until the previous phase gate exits `0`.
- Run `senior-eng-discipline` and `diff-security-scan` on every non-trivial PR across all phases.
- Never commit `.env`, secrets, or demo-mode build flags into production paths.
