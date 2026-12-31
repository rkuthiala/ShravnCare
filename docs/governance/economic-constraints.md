# Economic Constraints Model [ECO]

Run at Phase 3 gate. Validates that the billing math produces the correct outputs given known inputs. If any assertion fails, Phase 3 does not close.

This is not a unit test — it is a system-level verification run against the real staging DB with seeded data.

---

## Setup

Before running: seed the staging DB with the reference dataset below using `make seed`.

Reference dataset (all amounts in paise):

| Item | Value |
|---|---|
| PTV base fare | 100,000 paise (₹1,000) |
| PTV per-km rate | 1,000 paise/km (₹10/km) |
| BLS base fare | 150,000 paise (₹1,500) |
| ALS base fare | 300,000 paise (₹3,000) |
| Platform fee rate | 12% (1200 basis points) |
| PTV subscription rate | 900,000 paise/month (₹9,000) |
| BLS subscription rate | 1,200,000 paise/month (₹12,000) |
| Onboarding fee (1 ambulance) | 500,000 paise (₹5,000) — placeholder |
| Billing period | 30 days |
| Default trial period (`default_trial_days`) | 14 days (optional; `0` = no trial; per-signup `trial_days_override` supported) |

---

## Constraint Assertions

### C1 — Fare calculation

**Input:** PTV trip, 40km distance (25km base slab + 15km extra)
**Expected:**
```
base_fare_paise = 100,000
extra_km_paise = 15 × 1,000 = 15,000
total_fare_paise = 115,000
```
**Assert:** `trip.fare_snapshot_paise == 115000`
**Assert:** `type(trip.fare_snapshot_paise) == int` (not float)

---

### C2 — Platform fee split

**Input:** PTV trip completed; fare = 115,000 paise; platform fee = 12%
**Expected:**
```
platform_fee_paise = 115,000 × 12 // 100 = 13,800
operator_share_paise = 115,000 - 13,800 = 101,200
```
**Assert:** `ledger_entry(type=platform_revenue).amount_paise == 13800`
**Assert:** `ledger_entry(type=operator_payable).amount_paise == 101200`
**Assert:** `sum(all ledger_entries for this trip) == 0` (double-entry balance)

---

### C3 — Subscription proration (mid-cycle activation)

**Input:** Vehicle activated on Day 16 of a 30-day billing period; PTV monthly rate = 900,000 paise
**Expected:**
```
remaining_days = 30 - 16 + 1 = 15
prorated_paise = (15 × 900,000) // 30 = 450,000
```
**Assert:** `subscription_line_item.amount_paise == 450000`
**Assert:** `type(result) == int` — integer floor division, not float

---

### C4 — MRR calculation

**Input:** 3 active PTV vehicles + 2 active BLS vehicles (all full month, no proration)
**Expected:**
```
MRR_paise = (3 × 900,000) + (2 × 1,200,000)
          = 2,700,000 + 2,400,000
          = 5,100,000
MRR_display = "₹51,000"
```
**Assert:** analytics MRR endpoint returns `{"mrr_paise": 5100000, "mrr_display": "₹51,000"}`

---

### C5 — Settlement calculation

**Input:**
- Digital operator share for period: 500,000 paise
- Cash platform fees pending: 50,000 paise
- Subscription deduction enabled: 300,000 paise

**Expected:**
```
net_paise = 500,000 - 50,000 - 300,000 = 150,000
```
**Assert:** `settlement_batch.net_paise == 150000`
**Assert:** `settlement_batch.net_paise > 0`

---

### C6 — Settlement shortfall guard

**Input:**
- Digital operator share: 100,000 paise
- Cash platform fees + subscription: 150,000 paise

**Expected:**
```
net_paise = 0  (would be -50,000 but guarded)
shortfall_invoice.amount_paise = 50,000
```
**Assert:** `settlement_batch.net_paise == 0`
**Assert:** `shortfall_invoice.amount_paise == 50000`

---

### C7 — Dunning retry schedule timing

**Input:** Invoice created at T=0; all 4 auto-debits fail
**Expected task schedule:**
```
attempt_1: T+0
attempt_2: T+48h
attempt_3: T+96h
attempt_4: T+144h
freeze:     T+168h (7 days)
```
**Assert:** Celery task `eta` values match the above schedule (within 5 min tolerance)
**Assert:** `tenant.dispatch_frozen == True` after T+168h

---

### C8 — Onboarding fee with 7-day refund

**Input:** Vehicle withdrawn on Day 5 (within refund window)
**Expected:** Razorpay refund initiated; onboarding invoice status = `refunded`

**Input:** Vehicle withdrawn on Day 8 (outside refund window)
**Expected:** No refund; invoice status = `paid`; warning shown to admin

---

### C9 — format_inr() consistency

**Assert:** For every paise value in the reference dataset, `format_inr(amount_paise)` returns a string matching `₹X,XX,XXX` format (Indian comma grouping, no decimal places for round amounts)

---

## Record

| Phase gate | Date | Run by | Failures | Status |
|---|---|---|---|---|
| Phase 3 | — | — | — | ⬜ |
