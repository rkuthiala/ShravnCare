# Phase 3 — Billing, Double-Entry Ledger, Worker Jobs & Scale Sizing

**Target:** Tricity Pilot (`ENABLED_MODULES=vahan`)
**Prerequisite:** Phase 2 Gate CLOSED.

---

## 1. Problem & Goal

Implement all three revenue streams (per-ambulance-type onboarding fee, daily-prorated per-ambulance subscriptions with optional/editable free trials, and per-trip platform fee), single-account Razorpay marketplace payments with webhook inbox + reconciliation, cash-trip 500m GPS guard, double-entry ledger (`SUM == 0`), non-negative settlements, and Celery + Redis background workers — validated by `[ECO]`, `[TOK]`, and `colab-operator` surge/sizing benchmarks.

## 2. In Scope / Out of Scope

- **In Scope:**
  - `billing` module (`apps/api/app/modules/billing/`): `fare.py`, `razorpay_client.py` (thin facade over `PaymentGatewayPort`), `webhooks.py` (`webhook_inbox`), `ledger.py` (double-entry), `cash.py` (500m GPS guard + `cash_fee_pending_paise`), `subscriptions.py` (Standard + optional Try & Buy with global `trial_enabled`, `default_trial_days >= 0`, and per-signup audited `trial_days_override`), `billing_run.py` (idempotent daily proration), `dunning.py` (NPCI 48h retry cadence, max 3 grace periods/year, freeze), `settlement.py` (non-negative + `shortfall` invoice), `onboarding_fee.py` (per-ambulance-type at vehicle registration, 7-day refund window), `router.py`.
  - `worker` (`apps/api/app/worker/`): `beat_schedule.py`, `jobs/reconciliation.py`, outbox relay, request/shift/contact-lost sweepers, daily unit-economics analytics jobs (`00:30` & `06:00` IST).
  - `reporting`: initial `rm_*` projections (`rm_dispatch_queue`, `rm_fleet_status`, `rm_platform_financials`, `rm_operator_earnings`).
- **Out of Scope:** Web console screens (Phase 4), Flutter mobile app (Phase 5), future verticals (`seva`/`doot`/`homecare`).

## 3. Hexagonal Ports & Adapters Checklist (ADR-007)

- Production + Fake adapters implemented and contract-tested for:
  - `PaymentGatewayPort` → `adapters/razorpay/` (orders, HMAC-SHA256 webhook verify, refunds, UPI AutoPay mandates)
  - `EmailProviderPort` → `adapters/ses/` (invoice & dunning emails)
- Zero `DECIMAL`/`FLOAT` in `apps/api/app/modules/billing/**`; zero direct `razorpay`/`boto3` imports in `apps/api/app/modules/**`.

## 4. Business-Logic Invariants

- All money is `BIGINT` paise (`*_paise`), integer floor division (`//`) only, `SUM(debits) == SUM(credits)` on every journal (`ADR-002`).
- Order creation enforces `payer_user_id == trip.customer_user_id` (closes MVP G1 IDOR).
- Cash collection tap enforces driver GPS within 500m of drop (configurable in `system_config`); failed guard flags `cash_location_disputed=true`.
- Settlements are never negative; negative net creates a separate `shortfall` invoice.
- Trial days resolve cleanly: if `trial_enabled=false` → 0 days (Standard); if `trial_enabled=true` → `COALESCE(trial_days_override, default_trial_days)` (`>= 0`, `0` = no trial); every `trial_days_override` writes an `audit_logs` entry.
- Dunning freeze removes vehicles from dispatch pool while allowing already-active trips to finish (`PM-4`).

## 5. Ordered Task Plan

1. `[M]` Migrations for all Billing & Reporting tables (`onboarding_fee_matrix`, `tenant_fee_overrides`, `subscription_plans` for all 6 `ambulance_type` values, `subscriptions` with `trial_days_override`, `subscription_line_items`, `billing_runs`, `invoices`/`invoice_lines`, `fare_policies`, `platform_fee_policies`, `cancellation_fee_policies`, `payments`, `payment_events`, `webhook_inbox`, `ledger_accounts`/`ledger_entries`, `settlement_batches`/`settlement_items`, `rm_*`).
2. `[L]` Test-first implementation of `fare.py`, `onboarding_fee.py`, `subscriptions.py`, `billing_run.py`, `dunning.py`, `settlement.py`, and `ledger.py`.
3. `[M]` Implement `PaymentGatewayPort` (`adapters/razorpay/` + fake), `webhooks.py`, `cash.py`, and `billing/router.py`.
4. `[M]` Implement Celery + Redis worker (`apps/api/app/worker/beat_schedule.py`, `jobs/reconciliation.py`, sweepers, outbox relay).
5. `[M]` Run `[ECO]` assertions, `[TOK]` leak tests, and `colab-operator` k6 concurrency/surge/sizing benchmark (shut down Colab VMs immediately after).

## Phase 3 Gate Checklist

- [x] All 11 billing module files + `apps/api/app/worker/{beat_schedule.py,jobs/reconciliation.py}` exist and pass `pytest` (37 passed, 84% total / 81–100% on billing, worker & reporting)
- [x] Zero `DECIMAL`/`FLOAT` in billing and zero direct vendor SDK imports in `app/modules/**`
- [x] Optional/editable free trial verified (`trial_enabled`, `default_trial_days`, per-signup audited `trial_days_override`, `0` = no trial)
- [x] `block-verification` (6 properties + planted-bug proof + independent review) passed on Fare, Ledger, Proration, Dunning, Settlement, and Reconciliation
- [x] `docs/governance/economic-constraints.md` (`C1–C9`) and `docs/governance/token-drain.md` (`T1–T7`) passed on live PG16 + Redis 7 Colab VM
- [x] `security-audit` (payment/webhook/IDOR/ledger/Razorpay SSRF) + `docs/governance/adversarial-sweep.md` (`A3.*`) passed (all 19 Phase 3A+3B findings remediated)
- [x] `colab-operator` pressure/sizing benchmark completed (1,000 read burst + 500 50× surge writes, 0 errors, 5.7ms post-burst health) and `colab.exe stop --all` + empty `colab.exe sessions` verified
- [x] `senior-eng-discipline` & `diff-security-scan` passed; `billing` and `reporting` module `CLAUDE.md` authored
- [x] `python scripts/check-phase-gate.py phase-03` exits `0`
