# ADR-002 — All Money as BIGINT in Paise

**Date:** 2026-06-01
**Status:** Accepted
**Deciders:** Rohit Kuthiala (founder), architecture review

---

## Context

Financial calculations in the system include fare computation, subscription proration, platform fee splitting, settlement calculation, and ledger entries. These involve multiplication, division, and summation across many rows.

Floating-point arithmetic (IEEE 754) is unsuitable for money: `0.1 + 0.2 != 0.3` in binary floating point, which causes rounding errors that accumulate across many ledger entries and can produce settlement totals that are off by fractions of a rupee. At scale (thousands of trips per month), these errors become visible.

India's smallest currency unit in practice is ₹1 (paise are not in circulation), but Razorpay and other payment APIs use paise as their unit, and internal computation precision requires sub-rupee representation.

The predecessor codebase used inconsistent types and formats — some amounts were strings, some floats, some integers — which caused reconciliation failures.

## Decision

All monetary amounts throughout the system — in the database, in API responses, in internal calculations, and in Razorpay API calls — are stored and computed as **`BIGINT` in paise** (₹1 = 100 paise).

Rules:
1. Database column names always end in `_paise` (e.g., `fare_paise`, `amount_paise`, `subscription_rate_paise`)
2. Never `DECIMAL`, `FLOAT`, `NUMERIC`, or `DOUBLE` for money columns
3. Division in fare/proration calculations uses integer floor division (`//`), never `/`
4. API responses always include both raw paise and formatted display: `{"fare_paise": 124000, "fare_display": "₹1,240"}`
5. Formatting uses `format_inr()` utility — never inline string formatting
6. Razorpay amounts are in paise — our internal representation matches their API directly

## Consequences

**Easier:**
- Ledger integrity check `SUM(all entries) == 0` works exactly with integers
- No floating-point rounding errors in settlement calculations
- Razorpay API compatibility is natural (they use paise)
- grep for `DECIMAL\|FLOAT` catches violations mechanically

**Harder:**
- Division must be done carefully: `(15 × 900000) // 30` not `15/30 × 900000` (which would float)
- Display formatting requires a utility function, not inline arithmetic

**Off the table:**
- Storing rupees as DECIMAL(10,2) — ruled out to prevent accumulation errors and enforce a single canonical representation

## Alternatives considered

| Alternative | Why considered | Why rejected |
|---|---|---|
| `DECIMAL(12,2)` storing rupees | Standard SQL money type; human-readable in DB | Floating-point accumulation errors; inconsistent with Razorpay API (which uses paise); two different ways to express the same value |
| Store as strings | Avoids numeric precision issues | Requires parsing before every arithmetic operation; no DB-level integrity checks |
