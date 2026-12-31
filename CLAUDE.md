# AarogyaVahan — Claude Code Context

This file is read automatically by Claude Code at the start of every session.

---

## What This Project Is

AarogyaVahan is a **B2B2C SaaS marketplace for patient transport / ambulance management in India** — like Uber for ambulances. Institutions (NGOs, companies running ambulance fleets) and individual owner-operators supply ambulances; patients book via a white-labelled Flutter app; dispatchers manage operations via a React web console.

**Write code only in:** `c:\Users\rohit\Documents\Projects\AI\Patient_Transport\AarogyaVahanMaster`  
**Read-only forensic reference (never modify):** `c:\Users\rohit\Documents\Projects\AI\Patient_Transport\_archive\mvp-reference`

---

## Tech Stack

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic |
| Database | PostgreSQL 16, Redis 7 |
| Background jobs | Celery + Redis broker (`apps/api/app/worker/`; EventBridge/SQS reserved as future scale-out option) |
| Mobile | Flutter 3.x — single binary, role-based navigation |
| Web console | React 18, TypeScript (strict) |
| Infra | AWS ap-south-1: Fargate, RDS Multi-AZ, ElastiCache, S3, SQS, Secrets Manager |
| Payments | Razorpay (trip payments + onboarding fee), UPI AutoPay mandate (subscriptions) |
| OTP | MSG91 primary + secondary failover |
| GPS | Dual-stream: driver phone (primary) + AIS-140 hardware (fallback at 15s silence) |

---

## Repository Layout

```
apps/api/       FastAPI backend (modules/, ports/, adapters/, worker/)
apps/web/       React web console
apps/mobile/    Flutter app
apps/landing/   Public marketing & onboarding landing page (Phase 5)
docs/           All planning, build specs, ADRs, schema, and governance docs
infra/          Terraform + Dockerfiles
scripts/        Dev & phase-gate utility scripts
```

Key docs to read before touching any module:
- `docs/architecture/ARCHITECTURE.md` — module map, boundaries, cross-cutting concerns
- `docs/schema/SCHEMA.md` — full database schema with invariants
- `docs/billing/08-payment-architecture.md` — payment flows overview
- `docs/billing/10-subscription-architecture.md` — subscription lifecycle

---

## Common Commands

```bash
make dev          # Start all services
make migrate      # Run pending migrations
make test         # Full test suite
make lint         # Lint all code
make openapi      # Regenerate API clients from OpenAPI spec
```

---

## Hard Rules — Never Break These

### Money
- ALL money stored as **`BIGINT` in paise** (₹1 = 100 paise). Never `DECIMAL`, never `FLOAT`.
- All API responses include both raw paise AND formatted display: `{"fare_paise": 124000, "fare_display": "₹1,240"}`
- Column names always end in `_paise`. Never `_inr`, `_usd`, or bare `amount`.
- Use `format_inr()` utility — never format currency inline.

### Security
- No secrets in source code. All from AWS Secrets Manager (prod) or `.env` (local only).
- JWT secret minimum 64 hex characters. App refuses to start if shorter.
- Razorpay webhook: HMAC-SHA256 constant-time comparison, mandatory. Never skip.
- Wildcard CORS (`*`) is never allowed in production.
- Never log OTP values. Log only last 4 digits of phone number in dev.

### Database
- All tables have RLS enabled, keyed to `app.tenant_context`.
- Append-only tables (ledger, audit log, operator_promotions, trip_events) — never `UPDATE` or `DELETE` existing rows.
- Partial unique indexes enforce business invariants (one active shift per vehicle, one live trip per vehicle) — do not remove or bypass.
- Every schema change: migration tested both `upgrade` and `downgrade`.

### Payments
- All trip payments flow through AarogyaVahan's single Razorpay account — never per-institution keys.
- Cash trip "Cash Collected" tap: requires driver GPS within 500m of destination.
- Settlement is never negative — shortfall goes to a separate invoice.

### API
- All mutating endpoints require idempotency keys (persisted + response replay).
- API versioned under `/v1/` — never break existing endpoints; version instead.
- OpenAPI spec is the single source of truth — TypeScript and Dart clients are generated from it.

---

## Business Logic to Know

### Actor Hierarchy
- **Platform (us)**: Master Admin, Approvals, Finance, Ops, RM
- **Institution**: multi-ambulance tenant (hospital, NGO, company) — pays platform subscription + onboarding fee
- **Owner-Operator**: single-ambulance tenant — same billing model at solo rates; promoting to institution when 2nd ambulance activated
- **Driver**: belongs to institution or operator; can also be the owner-driver (dual role)
- **Paramedic/Medical Staff**: registered on platform with own login; BLS/ALS require staff alongside driver
- **Patient**: any registered user (no institution affiliation required); can be a member of multiple institutions; has one default institution for branding + trip attribution

### Dispatch
- **Offer-based** (not driver-pull): platform ranks eligible on-shift drivers → sends TTL'd offer to best match → first valid accept under `SELECT … FOR UPDATE` wins
- Auto-dispatch by default; manual dispatch per-institution (Master Admin toggle)

### Subscription Billing
- Per ambulance per month, by type (`ptv`, `bls`, `als`, `body_basic`, `body_ac`, `body_deep_freeze` — UI may group the 3 `body_*` types under one Hearse/Body tab)
- One-time per-ambulance-type onboarding fee paid at vehicle registration submission (7-day refund window on withdrawal)
- Prorated daily for mid-cycle fleet changes
- 3 grace periods per year maximum; freeze blocks dispatch pool
- Optional & configurable free trial: global `trial_enabled` + `default_trial_days` (`>= 0`, default `14`, `0` = no trial, Master Admin editable) + per-signup nullable `trial_days_override` (`>= 0`, audited in `audit_logs`)
- Two modes: Standard (immediate charge) and Try & Buy (₹1 mandate, configurable trial days)

### Modular Ecosystem & Hexagonal Boundaries (ADR-006 & ADR-007)
- **Layer 1 Shared Platform Core:** `core`, `identity`, `billing`, `notifications`, `audit`, `reporting`.
- **Layer 2 Vertical-Aware Domain Layer:** `fleet`, `booking`, `dispatch` + future vertical plugins (`vahan | seva | doot | homecare`), gated by `ENABLED_MODULES` (default `vahan` for Tricity Pilot) and `tenant_vertical_entitlements`.
- **Hexagonal Ports & Adapters:** Every 3rd-party provider (Razorpay, MSG91, FCM, SES, WhatsApp, Maps, AIS-140, S3, Secrets Manager, LLM) is accessed ONLY via typed `Protocol` ports in `apps/api/app/ports/` with adapters in `apps/api/app/adapters/<provider>/` wired in `apps/api/app/container.py`. Direct vendor SDK imports inside `apps/api/app/modules/**` fail CI.

### Fare
- GOI-mandated base slab (first 25km) + per-km rate by ambulance type and state
- Patient selects payment method at booking; payment collected after trip completes
- Surge pricing: toggle by Master Admin, configurable by state/city/institution

### White-Label App
- Single Flutter binary; institution branding loaded at runtime from tenant code
- Member's default institution controls both app branding and booking attribution
- Fulfilled by any ambulance on the network; fulfilling institution transparently shown

---

## Module Boundaries (import-linter enforced)

No module may import from a module below it in this list:

1. `core` (tenancy, config, security)
2. `identity` (auth, users, roles)
3. `fleet` (vehicles, drivers, shifts, GPS)
4. `booking` (trip requests, trip lifecycle)
5. `dispatch` (offer engine, assignment)
6. `billing` (fares, ledger, settlements, subscriptions)
7. `notifications` (OTP, push, SMS)
8. `audit` (compliance, DPDP, breach log)
9. `reporting` (analytics, dashboards)

Cross-module communication via outbox events — never direct function calls across boundaries.

---

## Session Protocol — Read This Before Writing Any Code

Every coding session must follow this protocol. Skipping steps causes hallucination and drift.

### Step 1 — Orient
1. Read `docs/build/BUILD-TRACKER.md` — find the current phase, find the first ⬜ item
2. Read the relevant phase doc (`docs/build/phase-0N.md`) — understand what's in and out of scope
3. If a module's `CLAUDE.md` exists, read it before touching that module's code

### Step 2 — Anchor to the schema
Before writing any SQLAlchemy model, migration, or DB query:
- Read the relevant section of `docs/schema/SCHEMA.md`
- Verify every column name against SCHEMA.md — do not invent column names
- If a column isn't in SCHEMA.md, stop and clarify — do not assume

### Step 3 — Migration first
Every new table: write the migration before writing any model or service code.
Run `alembic upgrade head` AND `alembic downgrade -1` before moving on.

---

## No-Shortcut Rules — Enforced in Every Session

These are not preferences. Violating them invalidates the work.

| Rule | What it means |
|---|---|
| Migration first | No model until its migration runs clean in both directions |
| Test first for business math | Fare, proration, dunning, GPS distance — write the test before the function |
| No `Any` types | All types explicit. `Any` = ruff lint failure |
| No hardcoded values | All config from `settings.py` or DB config rows |
| RLS on every new table | Every migration with `CREATE TABLE` must include RLS |
| Append-only means append-only | `trip_events`, `ledger_entries`, `audit_logs`, `outbox_events` — never UPDATE or DELETE |
| `NotImplementedError` for unbuilt paths | Never return `None`, `{}`, or `[]` for unimplemented code |
| No speculative code | Only build what the current phase requires |
| Downgrade tested | Every migration PR shows `alembic downgrade -1` output |
| Column names from SCHEMA.md | Never invent a column name — look it up |

---

## Hallucination Prevention

Claude can confidently generate plausible-but-wrong code. These guardrails prevent it:

1. **Schema anchoring** — every DB interaction starts with reading SCHEMA.md for the relevant tables
2. **Test-first for math** — known-input/known-output tests pin the correct behaviour before implementation
3. **Module CLAUDE.md files** — each module gets its own `CLAUDE.md` after it's built, documenting the actual (not planned) public interface
4. **No gap-filling** — if a requirement is unclear, stop and ask. Do not fill gaps with "reasonable" defaults

---

## Build Governance

The build is tracked in `docs/build/BUILD-TRACKER.md`. A phase does not close until its gate checklist is 100% ticked and `scripts/check-phase-gate.py phase-0N` exits 0.

Governance playbooks (run at phase gates):
- `docs/governance/anti-goals.md` — things the system must never do
- `docs/governance/adversarial-sweep.md` — security test pass per phase
- `docs/governance/red-team.md` — product logic attack scenarios
- `docs/governance/economic-constraints.md` — billing math assertions (Phase 3)
- `docs/governance/token-drain.md` — resource leak tests (Phase 3)
- `docs/governance/telemetry-baseline.md` — SLOs and measurements
- `docs/governance/sunset-protocol.md` — API deprecation test (Phase 4)
- `docs/governance/mobile-feedback.md` — mobile triage (Phase 5)
- `docs/governance/roi-retention.md` — post-launch business metrics (Month 2)

Architecture decisions: `docs/decisions/ADR-001` through `ADR-007`. New decisions get a new ADR before code is written.

---

## Global Skills & Automated Quality Gates

Our global skills complement (and never duplicate) the governance playbooks above. Execute each skill at its assigned phase gate:

| Phase Scope | Global Skills Required | Purpose / Verification |
|---|---|---|
| **All Phases (Every PR / Commit)** | `senior-eng-discipline`, `diff-security-scan` | Prevent over-engineering, enforce surgical diffs, scan git diffs for secrets/CVEs/auth regressions |
| **Phases 1–3 (Backend, DB, Billing)** | `block-verification`, `db-mcp-toolbox`, `security-audit` (Phases 2 & 3) | 6 properties + planted-bug proof + independent review on auth/RLS, dispatch state machine, billing/ledger/proration/dunning, and hexagonal port contracts; safe Postgres/RLS patterns; OWASP/ASVS audit |
| **Phases 3 & 5 (Scale & Sizing)** | `colab-operator` | Run k6 surge, concurrency/pressure benchmarks, and server sizing via headless Colab CLI — **always run `colab.exe stop --all` and verify `colab.exe sessions` is empty immediately after** |
| **Phase 4 (Web Consoles)** | `design-first-mockups` (interactive MCQ before coding new UI), `stitch-design-to-code`, `anti-slop-web-polish-library`, `frontend-review-rulepacks`, `ux-review` | `DESIGN.md` + 3 mockups before new UI; token fidelity; `sloplint.mjs` on every UI edit; React/TS diff-routed review; Visual Jury `≥ 9/10` (or 3 rounds max) |
| **Phase 5 (Mobile, Landing & Tricity Go-Live)** | `anti-slop-web-polish-library`, `ux-review`, `production-hardening` (Stages 1 → 2 → 3), `security-audit`, `website-launch-checklist`, `launch-and-postlaunch-ops` | Pre-ship polish & Visual Jury; 3-stage founder go-live hardening; full OWASP/ASVS audit; 20+10 point launch checklist (`apps/landing` + web); launch-day smoke, live billing test, rollback plan, and 24h/7d/30d ops runbook |

---

## Pre-Build Analysis (Historical Reference)

`docs/forensics/` contains the forensic autopsy of the failed MVP codebase. Key findings relevant to decisions made:
- `01-recon.md` — MVP inventory; what was and wasn't built
- `04-autopsy.md` — Root causes of failure; 5 REUSE items salvaged from MVP
- `05-premortem.md` — 10 binding design invariants (PM-1 through PM-10) that this codebase must uphold
