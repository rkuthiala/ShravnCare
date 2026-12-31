# Pass B Spec: HITL Anti-Overload Consoles, Trust Flows, Public `/report/:token` & Flutter Mobile Scrub

**Branch:** `feat/shravan-platinum95-full-hardening` (local-only commit; no `git push`)
**Base SHA:** `9506c2a` (Pass A complete, PG16 + Redis 7 verified, 95.07% API coverage)

## 1. Backend API Additions (Strict ADR-001, ADR-002, ADR-007, >=95% Coverage)
- `GET /v1/seva/practitioners`, `GET /v1/seva/visits`, `GET /v1/seva/subscriptions` (paginated `limit`/`offset` + `total`, exception-first ordering).
- `PATCH /v1/seva/subscriptions/{subscription_id}/status` (self-service `active` / `paused` / `cancelled` with household-owner or ops RBAC + audit log).
- `POST /v1/seva/practitioners/bulk-verify-clean` (1-click bulk approve-all-clean with audit trail, skipping flagged/unattested clinicians).
- `POST /v1/billing/partner-ledger/attributions/{id}/release` computes `paid_retention_days` server-side from `created_at` when omitted (removes client-trusted `7`).
- `POST /v1/billing/partner-ledger/bulk-release-clean` (1-click bulk release all server-verified Day-7 clean B2B attributions).
- `GET /v1/seva/career/exceptions` (expiring <= 30d + paused-cert clinicians + forfeiture queue).
- `GET /v1/seva/home-audits/report/{token}` enriched with presigned photo URLs for hazard photos and retrofit `BEFORE`/`ANCHOR_BOLT_LOAD_TEST`/`AFTER` proofs.
- `GET /v1/core/tenants` (`master_admin` paginated organization list for `MasterAdminPage` trial override without raw UUID pasting).

## 2. Web HITL Anti-Overload Consoles (`apps/web/src/features/`)
- Shared `ConfirmDialog` / Undo banner + `QueuePagination` + `formatInr` helpers (zero raw paise in UI).
- Upgrade all 6 consoles (`SevaConsolePage`, `LedgersPage`, `HomeAuditRetrofitPage`, `CareerLadderPage`, `InstitutionConsolePage`, `MasterAdminPage`):
  - Replace raw UUID pasting with real pending queues + server pagination + total badges.
  - Exception-first triage + 1-click "Approve All Clean (N)" + confirmation/Undo on destructive/financial actions.
  - Remove every hardcoded/unsafe shortcut (`paidRetentionDays: 7`, raw paise, `biowasteVerified=true` default, synthetic `nri_pay_*`, hardcoded `329900`, `household_id`-as-`subscriptionId`, hardcoded Chandigarh coords).
  - Full Dispatch -> Photo Upload (`BEFORE`, `ANCHOR_BOLT_LOAD_TEST`, `AFTER`) -> Thumbnail Inspection -> `completeRetrofit` flow.
  - Wire `useI18n()` into `HomeAuditRetrofitPage`, `CareerLadderPage`, `LedgersPage`, `PublicReportPage`, `PrivacyCenterPage`.

## 3. Top 5 Trust Enhancements & Self-Service Flows (`apps/web` + `apps/landing`)
- Live unauthenticated `/report/:token` route (`PublicReportPage.tsx`): 0–100 Safety Score, CDC STEADI band, Red/Amber/Green breakdown, presigned hazard + retrofit photo gallery, Print / Save PDF.
- Self-service Subscription Pause/Cancel + Billing Cycle + GST Receipt Download.
- Self-service DPDP Privacy Center (`/privacy-center`): Data Export / Erasure Request / Consent Revocation wired to `/v1/privacy/*`.
- Replace `[Named Officer...]` / `[CIN...]` placeholders in `apps/landing/src/pages/LegalPages.tsx` with structured env-backed corporate config values.

## 4. Flutter Mobile (`apps/mobile`) Full Rebrand & Wiring
- Scrub 100% of `"AarogyaVahan"` / `"Book ambulance"` strings from `strings.dart` and all Dart screens/tests.
- `shravan_family_screen.dart`: live household/GPS state, 1-tap Emergency Escalation confirmation sheet + partner ETA/tracking link, self-service Subscription Pause/Cancel.
- `seva_partner_screen.dart`: live practitioner/visit state, real camera/file byte upload in `_uploadBiowaste()`, Career Ladder & TDS 194J Earnings Statement view.
- `flutter test --no-pub` 100% PASS + 0 legacy grep hits.

## 5. Platinum-95 Verification Gates
- `apps/api`: `pytest --cov=app --cov-fail-under=95` (0 pragmas), `ruff`, `ruff --select S`, `import-linter` 4/4 kept.
- `apps/web`: Vitest `>= 95%` real line coverage (0 ignore pragmas), `tsc --noEmit`, `eslint --max-warnings 0`, `vite build`, `sloplint.mjs` (0 FAIL / 0 REFLEX / 0 WARN).
- `apps/landing`: `tsc`, `eslint`, `vite build`, `sloplint.mjs` (0 FAIL / 0 REFLEX / 0 WARN).
- `apps/mobile`: `flutter test --no-pub` PASS, 0 legacy branding hits.
- Fresh Blind Visual Jury (`ux-review`): Desktop (`1440px`) + Mobile (`390px`) screenshots across `/report/:token`, `SevaConsolePage`, `LedgersPage`, `HomeAuditRetrofitPage`, `CareerLadderPage`, `PrivacyCenterPage` — 12/12 Pre-Ship Gate + `>= 9.0/10` across all 4 dimensions.
