# Phase 4 — Web Consoles, Realtime WebSockets & API Versioning

**Target:** Tricity Pilot (`ENABLED_MODULES=vahan`)
**Prerequisite:** Phase 3 Gate CLOSED.

---

## 1. Problem & Goal

Build the production React 18 + TypeScript (strict) operational web consoles (`apps/web/`) for Dispatcher, Fleet Manager, Institution Admin, and Master Admin — powered exclusively by the OpenAPI-generated TypeScript client and live WebSocket updates (`apps/api/app/routers/realtime.py`), with zero mock layers in production builds (`RC1`), strict design-token fidelity, and verified API deprecation support (`[SUN]`).

## 2. In Scope / Out of Scope

- **In Scope:**
  - `apps/api/app/routers/realtime.py` (WebSocket gateway fed by Redis pub/sub ← outbox relay, authenticated via short-lived signed channel tokens).
  - OpenAPI-to-TypeScript client generation pipeline (`apps/web/src/api/`) + CI contract-drift check.
  - Web Console features (`apps/web/src/features/`):
    - `auth` (email/password + TOTP, `httpOnly`+`Secure`+`SameSite` cookies — never `localStorage` tokens)
    - `dispatch` (live queue, manual override/reassign, surge toggle, staleness indicator `PM-8`)
    - `fleet` (vehicles across all 6 `ambulance_type` values grouped cleanly under PTV/BLS/ALS/Hearse, shifts, medical staff, maintenance/restock blocks, AIS-140 compliance status)
    - `institution` (onboarding docs, member approvals, trips, billing/invoices)
    - `master` (application approvals, global config incl. `trial_enabled`/`default_trial_days`/`onboarding_fee_enabled`, per-signup `trial_days_override`, settlements, audit/DPDP logs)
  - Bilingual `en`/`hi` support (salvaging vetted 58 KB i18n corpus where applicable).
  - API deprecation & sunset header verification (`docs/governance/sunset-protocol.md`).
- **Out of Scope:** Customer/Driver/Owner mobile app (Phase 5), public marketing site `apps/landing/` (Phase 5), demo-mode build flags (banned).

## 3. UI/UX & Frontend Quality Gates (Global Skills)

- **Before coding UI:** Pause and ask via MCQ to run `design-first-mockups` (research references, write `DESIGN.md`, review 3 mockups).
- **During build:** Use `stitch-design-to-code` for token fidelity; run `anti-slop-web-polish-library` (`sloplint.mjs`) on every UI change (0 `FAIL`, 0 unwaived `REFLEX`).
- **Before PR/Gate:** Run `frontend-review-rulepacks` (React/TS/a11y/perf) and `ux-review` (Visual Jury `≥ 9/10` across all 4 dimensions or 3 rounds max).

## 4. Business-Logic Invariants

- Zero hand-written `fetch`/`axios` calls in `apps/web/src/features/**/*.{ts,tsx}` — generated OpenAPI client only.
- Auth tokens live strictly in `httpOnly` cookies; zero tokens in `localStorage`/`sessionStorage`.
- Read-model views display `as_of` staleness clearly whenever projection lag exceeds SLO (`PM-8`).
- `apps/web` builds cleanly with zero TypeScript errors and zero demo-mode shortcuts; sales demos run against seeded staging.

## 5. Ordered Task Plan

1. `[S]` Run `design-first-mockups` (with founder sign-off) → lock `DESIGN.md`.
2. `[M]` Implement `apps/api/app/routers/realtime.py` (signed WS channel tokens + Redis pub/sub fan-out) and OpenAPI TS client generation + CI drift check.
3. `[L]` Build `apps/web` shell, `auth`, `dispatch`, and `fleet` features using `stitch-design-to-code` and generated client.
4. `[L]` Build `institution` and `master` console features (including Master Admin trial/pricing/settlement controls & DPDP audit views).
5. `[M]` Run Playwright E2E against live local/staging API, `[SUN]` deprecation test, `sloplint.mjs`, `frontend-review-rulepacks`, and `ux-review` Visual Jury.

## Phase 4 Gate Checklist

- [x] `apps/api/app/routers/realtime.py`, `apps/web/src/api/`, `apps/web/src/features/{auth,dispatch}` exist
- [x] Zero hand-written `fetch`/`axios` calls in `apps/web/src/features/**/*.{ts,tsx}`; OpenAPI contract-drift generator (`apps/web/scripts/generate-openapi-client.mjs` -> `src/api/generated.ts`) passes cleanly
- [x] `DESIGN.md` approved (Direction C — Warm Clinical Command locked); `anti-slop-web-polish-library` (`sloplint.mjs`) passes with `0 FAIL, 0 REFLEX, 0 WARN`
- [x] `frontend-review-rulepacks` (all 15 findings remediated) and `ux-review` Visual Jury Mode (`9.2 / 9.0 / 9.2 / 9.1` across all 4 dimensions, `0px` horizontal overflow at `1440px` & `390px`) passed
- [x] `docs/governance/sunset-protocol.md` (`[SUN]` `/v1/trips/{id}` Deprecation/Sunset/Link + `/v2/trips/{id}`), `adversarial-sweep.md` (`A4.*`), `red-team.md` (`R4.*`), and `anti-goals.md` passed
- [x] Vitest console journeys (`8/8` passed) + headless Chrome CDP `1440px`/`390px` verification passed with clean `tsc --noEmit`, `eslint --max-warnings 0`, and `vite build`
- [x] `senior-eng-discipline` & `diff-security-scan` passed (zero `localStorage` tokens, first-frame WS auth, RBAC route guards, TanStack Query cache clear on logout)
- [x] `python scripts/check-phase-gate.py phase-04` exits `0`
