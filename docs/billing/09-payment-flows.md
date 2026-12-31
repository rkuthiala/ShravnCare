# AarogyaVahan — Payment Flows

## Overview

AarogyaVahan handles **5 distinct payment flows** across two directions:

| Flow | Direction | Type |
|---|---|---|
| Flow 1: Onboarding Fee | Institution/Operator → Platform | Inbound, one-time |
| Flow 2: Monthly Subscription | Institution/Operator → Platform | Inbound, recurring |
| Flow 3: Trip Fare — Digital | Patient → Platform | Inbound, per trip |
| Flow 4: Trip Fare — Cash | Patient → Driver (physical) | Side-channel; platform fee recovered via settlement |
| Flow 5: Settlement Payout | Platform → Institution/Operator | Outbound, configurable cadence |

---

## Flow 1: Onboarding Fee (Institution/Operator → AarogyaVahan)

### Purpose
One-time fee charged at the point of application submission, calculated per ambulance by type. Locks in commitment before admin review.

### Key Rules
- Charged at **submission** (not at approval)
- Application is not recorded until payment clears
- **7-day refund window** on vehicle withdrawal (full refund, no deduction)
- No refund for vehicle withdrawal after 7 days from registration
- Master Admin can toggle onboarding fees on/off globally or per institution
- If disabled, the payment screen is skipped and the form submits directly

### Flow Diagram
```
Applicant fills registration form
Select ambulance types + quantities
    ↓
System calculates:
  onboarding_fee_paise = Σ (vehicle_count_by_type × onboarding_fee_rate_by_type)
    ↓
Payment screen displayed (final step before form submission):
  ┌─────────────────────────────────────┐
  │ Onboarding Fee: ₹XX,XXX            │
  │                                     │
  │ [UPI QR Code — AarogyaVahan VPA]   │
  │  Scan & pay from any UPI app       │
  │                                     │
  │ [Pay via Card / Netbanking]        │
  │  (Razorpay checkout)               │
  └─────────────────────────────────────┘
    ↓
Payment captured (UPI webhook or Razorpay webhook)
    ↓
Application recorded (status: pending_review)
Admin review begins
    ↓
Admin approves → Subscription mandate setup
Admin rejects → Full refund of onboarding fee issued
```

### Refund Logic
```python
def process_vehicle_withdrawal_refund(vehicle_id: UUID) -> RefundResult:
    vehicle = get_vehicle(vehicle_id)
    days_since_registration = (date.today() - vehicle.registered_at.date()).days

    if days_since_registration <= 7:
        initiate_refund(
            original_payment_ref=vehicle.onboarding_payment_ref,
            amount_paise=vehicle.onboarding_fee_paid_paise,
            reason="Vehicle withdrawn within 7-day refund window"
        )
        return RefundResult.FULL_REFUND
    else:
        return RefundResult.NO_REFUND_POLICY_EXCEEDED
```

### Invoice (Flow 1)
```
RECEIPT: RCP-ONBOARD-abc123-20260612
Date: 2026-06-12

From: AarogyaVahan Technologies Pvt Ltd
      GSTIN: [AarogyaVahan GSTIN] | HSN/SAC: 998314
To:   City Ambulance Services
      GSTIN: [Tenant GSTIN]

Onboarding Fee Breakdown:
  2 × BLS ambulances @ ₹7,500 each = ₹15,000
  1 × ALS ambulance  @ ₹10,000     = ₹10,000
                              ───────────────
  Subtotal                          ₹25,000
  GST @ 18%                          ₹4,500
  TOTAL                             ₹29,500

Payment: UPI | RRN: NPCIXXXXXXXXXX | Status: PAID
```

---

## Flow 2: Monthly Subscription (Institution/Operator → AarogyaVahan)

### Purpose
Recurring monthly fee per active ambulance, billed by ambulance type. Billed 30 days from approval date, every 30 days thereafter. Prorated daily for mid-cycle fleet changes.

### Two Modes (Master Admin Toggle)

#### Standard Mode (trial disabled)
```
Admin approves application
    ↓
UPI AutoPay mandate setup (full first month amount)
Institution/Operator enters UPI PIN (once)
UMN received, encrypted, stored
    ↓
30-day billing cycle starts from approval date
Auto-debit on Day 30, Day 60, Day 90...
```

#### Try & Buy Mode (trial enabled, promo active)
```
Admin approves application
    ↓
UPI AutoPay mandate setup:
  upi://mandate?pa=aarogyavahan@axisbank&pn=AarogyaVahan
               &am=MONTHLY_TOTAL&amrule=MAX&recur=MONTHLY
               &purpose=14&is_first_txn_amount=1.00
    ↓
₹1 charged immediately (mandate confirmation)
₹1 refunded within 1 hour (automated background job)
UMN stored; subscription status → trial
    ↓
Trial period: X days (Master Admin configures X)
Full access during trial (dispatch available, ambulances visible to patients)
    ↓
Day X (last day of trial):
Background job executes mandate for full first month
If succeeds → status: active, 30-day cycle begins
If fails → enter payment failure retry flow
    ↓
30-day auto-debit continues
```

### Proration (Mid-Cycle Fleet Changes)

**Adding a vehicle mid-cycle:**
```
Example: BLS ambulance activated on Day 15 of 30-day cycle
BLS monthly rate = ₹12,000

Prorated charge = (15 remaining days / 30) × ₹12,000 = ₹6,000
Added as line item on next invoice:
  "BLS KA-01-CD-5678 — prorated 15 days: ₹6,000"
```

**Retiring a vehicle mid-cycle:**
```
Example: PTV ambulance retired on Day 20 (post 7-day no-refund window)
PTV monthly rate = ₹9,000

Subscription credit = (10 remaining days / 30) × ₹9,000 = ₹3,000
Applied as credit on next invoice:
  "PTV KA-01-AB-1234 — credit for 10 unused days: −₹3,000"
```

### Invoice (Flow 2)
```
INVOICE: INV-INST-abc123-JUL2026
Date: 2026-07-12
Period: 2026-06-12 to 2026-07-12

From: AarogyaVahan Technologies Pvt Ltd
To:   City Ambulance Services | GSTIN: [GSTIN]

Line Items:
  3 × PTV  @ ₹9,000/mo             ₹27,000
  2 × BLS  @ ₹12,000/mo            ₹24,000
  1 × ALS  @ ₹18,000/mo            ₹18,000
  1 × BLS added 27-Jun (prorated)   ₹6,000
                              ─────────────
  Subtotal                          ₹75,000
  GST @ 18%                         ₹13,500
  TOTAL                             ₹88,500

Payment: UPI AutoPay | UMN: [encrypted] | NPCI: NPCIXXXXXXXXXX
```

**Invoice delivery**: Email (PDF attachment) + Dashboard (download anytime) + Push notification to institution admin.

### Grace Periods & Freeze
See [10_Subscription_Architecture.md] for full retry timeline, grace period rules, and freeze behavior.

---

## Flow 3: Trip Fare — Digital Payment (Patient → AarogyaVahan)

### Purpose
Patient pays for an ambulance trip via UPI, card, netbanking, or wallet. All money collected centrally by AarogyaVahan; operator share settled in batch.

### When Payment Happens
- Patient selects payment **method** at booking time (approximate fare shown)
- Actual payment **collection** happens after trip completes and GPS-derived fare is finalised
- If destination changes mid-trip: patient sees fare change warning and must confirm before the new destination is locked

### Fare Structure (GOI-mandated, state-configurable by Master Admin)

| Ambulance Type | Base Fare (first 25 km) | Per Additional Km | Waiting Charge |
|---|---|---|---|
| PTV | ₹1,000 | ₹10/km | Configurable |
| BLS | ₹1,500 | ₹12/km | Configurable |
| ALS | ₹3,000 | ₹15/km | Configurable |
| Body — Basic | TBD | TBD | — |
| Body — AC | TBD | TBD | — |
| Body — Deep Freeze | TBD | TBD | — |

All rates configurable by Master Admin at: global / per-state / per-city / per-institution / or any combination. Surge/demand pricing: off by default; activatable by Master Admin with same configurability scope.

### Flow Diagram — UPI
```
Trip completes
GPS telemetry processed → final fare calculated
    ↓
Patient app shows: "Trip complete. Fare: ₹1,240"
    ↓
Dynamic UPI QR generated (per trip, tagged with TRIP_REF):
upi://pay?pa=aarogyavahan@axisbank&pn=AarogyaVahan
        &am=1240.00&tr=TRIP_REF&tn=AmbulanceTrip&cu=INR
    ↓
Patient scans QR → pays → UPI callback received
Backend verifies: received amount = expected fare for TRIP_REF
    ↓ (if match)
trip.payment_status → payment_captured
trip.payment_method → upi
trip.rrn → [NPCI RRN stored]
    ↓
Ledger entries written:
  DEBIT   patient_receivable        ₹1,240
  CREDIT  platform_fee_earned         ₹149  (12%)
  CREDIT  operator_payable          ₹1,091  (88%)
    ↓
Driver push: "Payment received ✓ — RRN: XXXX"
Patient confirmation in app
```

### Flow Diagram — Razorpay (Card / Netbanking / Wallet)
```
Trip completes → final fare determined
    ↓
Razorpay order created (AarogyaVahan's merchant account):
  amount_paise = 124000  (₹1,240)
  currency = "INR"
  receipt = TRIP_REF
    ↓
Flutter app: Razorpay checkout sheet opens
Patient selects payment method (card/netbanking/wallet/UPI via Razorpay)
    ↓
Payment processed → Razorpay webhook: payment.captured
HMAC-SHA256 signature verified (constant-time comparison)
    ↓
trip.payment_status → payment_captured
trip.payment_method → razorpay
trip.razorpay_payment_id → [stored]
    ↓
Ledger entries written (same as UPI above)
Driver push: "Payment received ✓"
```

---

## Flow 4: Trip Fare — Cash (Patient → Driver)

### Purpose
Patient pays driver physically. AarogyaVahan records the transaction and recovers its platform fee from the institution's/operator's next settlement batch.

### Key Rules
- **Platform fee is NOT waived** for cash trips — it is recovered via settlement deduction
- Driver must tap "Cash Collected" within the app before completing the trip
- GPS guard: driver's location at the time of tap must be within 500m of the final destination
- Daily cash collection report sent to institution admin at 8 PM IST
- Full cash trip detail included in monthly settlement statement

### Flow Diagram
```
Patient selected "Cash" at booking
    ↓
Trip runs normally (GPS tracked, driver follows lifecycle)
    ↓
Driver taps "Complete Trip"
Final fare calculated and shown to driver
    ↓
Driver collects cash from patient
    ↓
Driver taps "Cash Collected" [GPS guard active]
    ↓ (if GPS guard passes)
System records:
  trip.payment_method = 'cash'
  trip.cash_amount_paise = final_fare_paise
  trip.cash_collected_by = driver_id
  trip.cash_collected_at = NOW()
  trip.cash_gps_lat/lng = driver GPS coords
    ↓
Platform fee accrual on tenant account:
  cash_platform_fee_paise = fare_paise × tenant_platform_fee_pct
  tenant.cash_fee_pending_paise += cash_platform_fee_paise
    ↓
Ledger entries:
  DEBIT   cash_collected_by_driver   ₹1,000 (informational)
  CREDIT  operator_trip_credit       ₹1,000
  DEBIT   operator_payable            ₹120   (platform fee recovery, deferred)
  CREDIT  platform_fee_earned         ₹120
    ↓
8 PM IST: Daily cash collection report to institution admin:
  "2 cash trips today: Driver A — ₹800, Driver B — ₹1,000. Total: ₹1,800"
    ↓
Settlement run: cash_platform_fee_paise deducted from payout
```

### GPS Guard Failure
```
If driver taps "Cash Collected" while GPS shows > 500m from destination:
  → Tap rejected with message: "Please confirm cash collection at the destination"
  → If driver insists (appeals button):
    → Trip flagged for ops review
    → Ops team sees alert: "Driver [Name] cash collection location mismatch"
    → Driver's payout for this trip held pending review
    → Driver notified: "Cash collection under review"
```

---

## Flow 5: Settlement Payout (AarogyaVahan → Institution/Operator)

### Purpose
Periodic transfer of operator share of completed trip fares to institution/operator bank account. Net of platform fees, cash trip fee recovery, and optional subscription deduction.

### Timing
- **Default**: Monthly calendar (last working day of month)
- **Configurable**: Master Admin can set per-institution or per-operator (weekly, bi-weekly, monthly, or custom)
- Institutions and operators can have **different settlement cadences**

### Settlement Calculation
```
Settlement Period: June 2026

DIGITAL TRIPS (platform collected):
  Total trip fares collected              ₹1,04,400
  Platform fee (12%)                       ₹12,528
  ─────────────────────────────────────────────────
  Operator share (digital)                ₹91,872

CASH TRIPS (driver collected):
  Total cash fares                         ₹14,820
  Cash trips platform fee (12%)            ─₹1,778  [deducted from settlement]
  ─────────────────────────────────────────────────
  Net: driver already collected ₹14,820; platform recovers ₹1,778 from payout

SUBSCRIPTION DEDUCTION [if enabled for this tenant]:
  3 × PTV + 2 × BLS + 1 × ALS             ─₹27,000

─────────────────────────────────────────────────────
NET SETTLEMENT PAYOUT:
  ₹91,872 − ₹1,778 − ₹27,000            = ₹63,094
─────────────────────────────────────────────────────

Transfer: NEFT to A/C ending XX1234
UTR: XXXXXXXXXXXXXXXX
Date: 2026-07-01
```

### Shortfall Handling
If settlement amount goes negative (e.g., cash platform fees + subscription > digital trip operator share):
- Settlement payout = ₹0 (never a negative transfer)
- Shortfall amount raised as a separate invoice (`invoice_type = 'shortfall'`)
- Shortfall invoice follows the same UPI mandate / Razorpay payment process as subscription

### Statement Delivery
- Email to institution admin with PDF attachment
- Dashboard: downloadable under Billing > Settlements
- Breakdown always shows: digital trips, cash trips, platform fee deductions, subscription deduction (if any), net payout

---

## Payment Method Comparison

| Aspect | UPI (Trip) | Card/Razorpay (Trip) | Cash (Trip) | Subscription (Mandate) |
|---|---|---|---|---|
| **Payer** | Patient | Patient | Patient → Driver | Institution/Operator |
| **Payee** | AarogyaVahan | AarogyaVahan | Driver physically | AarogyaVahan |
| **Transaction fee** | ₹0 (UPI P2P) | 2% (Razorpay) | ₹0 (cash) | ₹0 (UPI AutoPay) |
| **Confirmation** | UPI webhook + RRN | Razorpay webhook | Driver tap + GPS guard | Mandate webhook |
| **Auto-verified** | Yes | Yes | Driver confirms | Yes |
| **Platform fee method** | Deducted from ledger | Deducted from ledger | Deducted from settlement | N/A |
| **Driver notified** | Yes (RRN) | Yes (payment ID) | After tap | N/A |
| **Reconciliation** | UPI webhook | Razorpay report | Daily cash report | Mandate webhook |

---

## Implementation Priority

| Phase | Flows |
|---|---|
| **Phase 1** | Flow 1 (Onboarding fee, Razorpay only); Flow 3 (Razorpay checkout only); Flow 4 (Cash) |
| **Phase 2** | Flow 2 (UPI mandate subscription; mocked sponsor bank first); Flow 3 add UPI direct |
| **Phase 3** | Flow 5 (Settlement engine, NEFT/IMPS payout); Subscription deduction toggle |
| **Pre-launch** | Replace mock sponsor bank with NPCI-certified partner; load test; security audit |

---

**Adapted from FerBak/09_Payment_Flows.md**  
**Key differences**: Platform is the payment intermediary (not pass-through); cash is a first-class payment method; settlement engine is new; no manual screenshot verification; single Razorpay account vs per-baker accounts.
