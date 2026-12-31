# `modules/billing`

Owns integer-paise fare calculation, Razorpay order/refund orchestration, webhook verification, append-only double-entry ledger, cash 500m GPS collection guard, per-ambulance subscriptions (with optional/editable free trials), NPCI dunning, and non-negative operator settlements.

## Hard Invariants
- **ADR-002 (Integer Paise Only):** Zero `float`, `Float`, `Decimal`, or `DECIMAL` anywhere in `modules/billing/**`. Store `*_paise BIGINT`, `*_bp` basis points, use integer floor division `//`, and return both raw paise and `format_inr()`.
- **ADR-004 (Single Razorpay Account):** Platform collects patient payments and computes periodic net operator payouts. `net_paise` is strictly `>= 0`; deficits emit a separate `InvoiceKind.SHORTFALL` invoice.
- **ADR-007 (Hexagonal Boundary):** Zero direct `razorpay` SDK imports in `modules/billing/**`; all gateway calls go through `PaymentGatewayPort` via `razorpay_client.py`.
- **Double-Entry Ledger:** `DoubleEntryLedger.post_journal()` enforces `SUM(debit_paise) == SUM(credit_paise)` atomically and never exposes update or delete.
- **Webhook Security (A3.1–A3.3):** Constant-time HMAC-SHA256 verification on raw body; invalid/missing signature returns HTTP `401`; duplicate `event_id` returns HTTP `200` with zero duplicate ledger entries.
- **Cash 500m Guard (A3.4):** Driver cash collection requires distance `<= 500m` from drop coordinates (via `GeoRoutingPort`).
- **Ownership & IDOR (MVP G1 Fix):** `POST /v1/billing/payments/orders` requires `trip.customer_user_id == ctx.user_id` and `trip.tenant_id == ctx.tenant_id`.
- **Optional/Editable Trials:** Controlled by global `trial_enabled` + `default_trial_days >= 0` plus audited per-signup `trial_days_override >= 0`.
- **NPCI Dunning (A3.9, ECO C7):** Retries at `T+0h, +48h, +96h, +144h`; freeze at `T+168h`; hard cap of 3 grace periods per rolling calendar year; manual payment revokes pending retries first.
