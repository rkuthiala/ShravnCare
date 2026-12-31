# AarogyaVahan — Payment Architecture

## Overview

AarogyaVahan operates as a **payment intermediary** (marketplace model, like Uber). All trip payments flow through AarogyaVahan's single master payment account before being settled to institutions and operators. No institution or operator holds their own payment gateway credentials for trip collections.

**Critical difference from FerBak**: In FerBak, money went customer → baker directly (FerBak never touched it). In AarogyaVahan, ALL trip money flows patient → AarogyaVahan → institution/operator.

---

## Payment Categories

| Category | Direction | Method | Who Receives |
|---|---|---|---|
| Onboarding Fee | Institution/Operator → Platform | UPI / Razorpay | AarogyaVahan |
| Monthly Subscription | Institution/Operator → Platform | UPI AutoPay mandate | AarogyaVahan |
| Trip Fare (digital) | Patient → Platform | UPI / Card / Netbanking | AarogyaVahan, then settled |
| Trip Fare (cash) | Patient → Driver (physical) | Cash | Driver collects; platform fee recovered via settlement |
| Settlement Payout | Platform → Institution/Operator | NEFT / IMPS / UPI | Institution / Operator |

---

## Trip Fare Payment Methods (Patient-Facing)

Patient **selects payment method before booking** (approximate fare shown based on pickup-drop distance calculation). Actual payment is collected **after the trip completes** and the final GPS-derived fare is confirmed.

**Mid-journey destination change**: if the patient requests a destination change mid-trip, the app shows a fare change warning with the revised estimate. The change is locked in the driver's app only after the patient confirms.

### Method 1: UPI

Patient pays directly to AarogyaVahan's UPI VPA.

**Flow:**
```
Trip completes → Final fare calculated from GPS telemetry
    ↓
Dynamic UPI QR generated per trip:
upi://pay?pa=aarogyavahan@axisbank&pn=AarogyaVahan
        &am=FINAL_FARE_IN_RUPEES&tr=TRIP_REF_ID
        &tn=AmbulanceTrip&cu=INR
    ↓
QR shown in patient app → Patient pays from any UPI app
(GPay / PhonePe / Paytm / BHIM / any bank UPI)
    ↓
UPI payment callback / webhook received by platform
Amount verified (must match TRIP_REF_ID's expected fare ± ₹0)
    ↓
Trip status → payment_captured
Ledger entries written (see below)
    ↓
Driver push notification: "Payment received ✓"
RRN (NPCI Reference Number) sent to driver and stored on trip record
```

**Security**: Before marking `payment_captured`, backend verifies:
- `tr` reference matches an open trip in `payment_pending` state for this patient
- Amount received matches the final fare exactly (no under/overpayment silently accepted)

### Method 2: Card / Netbanking / Wallet (via Razorpay)

Razorpay Flutter SDK opens checkout inside the patient's mobile app.

**Flow:**
```
Trip completes → Final fare passed to Razorpay order creation API
    ↓
Razorpay order created (amount in paise, AarogyaVahan's merchant account)
    ↓
Razorpay checkout sheet opens in Flutter app
Patient selects: Credit/Debit Card | Netbanking | Wallet | Razorpay UPI
    ↓
Payment processed → Razorpay webhook: payment.captured
Webhook signature verified (HMAC-SHA256, constant-time comparison)
    ↓
Trip status → payment_captured
Ledger entries written
    ↓
Driver push notification: "Payment received ✓"
Razorpay Payment ID stored on trip record
```

**Keys**: AarogyaVahan's single Razorpay Key ID and Key Secret (never per-institution). Loaded from AWS Secrets Manager at startup. Startup fails if absent.

### Method 3: Cash

No digital collection during or after trip. Platform fee is recovered from the institution's/operator's next settlement batch.

**Flow:**
```
Patient selected "Cash" at booking → no payment action during trip
    ↓
Trip completes → Final fare shown in driver app
    ↓
Driver collects cash from patient physically
    ↓
Driver taps "Cash Collected" in app
  [GPS guard: driver must be within 500m of final destination]
  [If GPS guard fails: flagged for ops review; driver cannot mark collected remotely]
    ↓
System records:
  cash_amount_paise        = final_fare_paise
  cash_collected_by        = driver_id
  cash_collected_at        = NOW()
  cash_gps_coords          = driver's GPS at time of tap
    ↓
Platform fee accrual:
  cash_platform_fee_paise = fare_paise × tenant_platform_fee_percent
  Added to tenant's cash_fee_pending_paise balance
    ↓
Daily cash collection report → institution admin (8 PM IST):
  Email + dashboard notification
  "Driver [Name] collected ₹X cash on [N] trips today"
    ↓
Monthly settlement:
  Cash fare total shown as informational (driver collected it)
  Platform fee for cash trips DEDUCTED from settlement payout
```

---

## Subscription & Onboarding Payments (Tenant-Facing)

### Onboarding Fee (One-Time, at Registration Submission)

```
Applicant fills registration form
Selects ambulance types + quantities
System calculates:
  onboarding_fee = Σ (count_by_type × onboarding_fee_paise_by_type)
    ↓
Payment screen displayed (BEFORE form can be submitted):
  Option 1: UPI QR (AarogyaVahan UPI VPA, amount pre-filled)
  Option 2: Razorpay (card / netbanking / UPI via Razorpay)
    ↓
Payment captured → Application submitted (status: pending_review)
    ↓
If vehicle withdrawn within 7 days → Full refund
If vehicle withdrawn after 7 days → No refund
```

**Toggle**: Master Admin can disable onboarding fees globally or per institution. When disabled, the payment screen is skipped entirely; form submits directly.

### Monthly Subscription (Recurring, UPI AutoPay Mandate)

Mandate is set up at the point of first subscription activation (post-approval):

```
UPI mandate deep link generated:
upi://mandate?pa=aarogyavahan@axisbank&pn=AarogyaVahan
             &am=TOTAL_MONTHLY_AMOUNT&amrule=MAX&recur=MONTHLY
             &validitystart=DDMMYYYY&validityend=DDMMYYYY
             &tr=TXN_REF&purpose=14
             &is_first_txn_amount=1.00   [only if trial enabled]
    ↓
Institution/Operator scans QR or clicks link → enters UPI PIN (once only)
    ↓
Mandate created; UMN (Unique Mandate Number) received via webhook
UMN encrypted (AES-256-GCM) and stored in subscriptions.payment_details
    ↓
Subsequent months: auto-debit via mandate (no UPI PIN required)
```

**UMN security**: only the billing service can decrypt UMN. Never logged. Every UMN access is audit-logged with timestamp, calling service, and action.

---

## Settlement Engine (AarogyaVahan → Institution/Operator)

**Settlement timing**: configurable by Master Admin. Default: monthly calendar (last day of month). Can be set per institution, per operator, or globally.

**Settlement amount calculation:**
```python
def calculate_settlement(tenant_id: UUID, period_start: date, period_end: date) -> Settlement:
    # 1. Digital trips: platform already collected, pay out operator share
    digital_trips = get_completed_trips(tenant_id, period_start, period_end, payment_method='digital')
    digital_operator_share_paise = sum(t.operator_share_paise for t in digital_trips)

    # 2. Cash trips: driver collected full fare physically
    #    Operator owes platform the platform fee; deduct from settlement
    cash_trips = get_completed_trips(tenant_id, period_start, period_end, payment_method='cash')
    cash_platform_fee_due_paise = sum(t.platform_fee_paise for t in cash_trips)

    # 3. Subscription deduction (only if enabled for this tenant)
    subscription_deduction_paise = 0
    if tenant_settings.subscription_deduction_from_settlement:
        subscription_deduction_paise = get_subscription_due_paise(tenant_id, period_start, period_end)

    settlement_amount_paise = (
        digital_operator_share_paise
        - cash_platform_fee_due_paise
        - subscription_deduction_paise
    )

    # Settlement is never negative (no auto-debit from operator for shortfall)
    # Shortfall is invoiced separately
    return Settlement(
        digital_operator_share_paise=digital_operator_share_paise,
        cash_platform_fee_deduction_paise=cash_platform_fee_due_paise,
        subscription_deduction_paise=subscription_deduction_paise,
        settlement_amount_paise=max(settlement_amount_paise, 0),
        shortfall_paise=max(-settlement_amount_paise, 0),  # invoiced if negative
    )
```

**Settlement is paid via NEFT/IMPS/UPI** to the institution's/operator's registered bank account.

---

## Architecture Diagram

```
ONBOARDING FEE (one-time):
Institution/Operator ──UPI or Razorpay──► AarogyaVahan Master Account

SUBSCRIPTION (monthly recurring):
Institution/Operator ──UPI AutoPay mandate──► AarogyaVahan Master Account

TRIP — DIGITAL (per trip):
Patient ──UPI/Card──► Razorpay or UPI ──► AarogyaVahan Master Account
                                               │
                                    ┌──────────┘
                                    │ Batched settlement
                                    ▼
                          Institution / Operator Bank Account
                          (fare − platform_fee − subscription_deduction if enabled)

TRIP — CASH (per trip):
Patient ──Cash──► Driver (physically collects)
                     │ "Cash Collected" tap in app
                     ▼
                AarogyaVahan Platform
                records: cash_amount, cash_platform_fee_pending
                     │
                     └── Deducted from next settlement batch

SETTLEMENT (configurable cadence):
AarogyaVahan ──NEFT/IMPS/UPI──► Institution / Operator Bank
```

---

## Configuration (Master Admin Panel)

### Global Settings
```json
{
  "payment_settings": {
    "aarogyavahan_upi_vpa": "aarogyavahan@axisbank",
    "razorpay_key_id": "rzp_live_...",
    "razorpay_webhook_secret": "...",
    "platform_fee_percent_default": 12,
    "settlement_default_cadence": "monthly_calendar",
    "subscription_deduction_from_settlement_default": false,
    "onboarding_fee_enabled": true,
    "trial_enabled": false,
    "trial_duration_days": 14
  }
}
```

All secrets above live in **AWS Secrets Manager**, never in source code or environment files committed to git. Application fails at startup if any required secret is absent.

### Per-Institution / Per-Operator Overrides
```json
{
  "tenant_id": "inst_abc123",
  "platform_fee_percent_override": 10,
  "settlement_cadence_override": "weekly",
  "subscription_deduction_from_settlement": true,
  "onboarding_fee_waived": false
}
```

---

## Double-Entry Ledger

Every money event produces ledger entries (append-only, no in-place edits):

```
Patient pays ₹1,200 via UPI for ALS trip:

DEBIT   patient_receivable          ₹1,200
CREDIT  platform_fee_earned           ₹144   (12%)
CREDIT  operator_payable            ₹1,056   (88%)

Cash trip (₹1,000 BLS):

DEBIT   cash_collected_by_driver    ₹1,000   (informational)
CREDIT  operator_trip_credit        ₹1,000
DEBIT   operator_payable              ₹120   (platform fee recovery)
CREDIT  platform_fee_earned           ₹120

Subscription auto-debit (₹9,000 PTV, 1 ambulance):

DEBIT   tenant_subscription_receivable  ₹9,000
CREDIT  subscription_revenue            ₹9,000
```

---

## Security Requirements

| Concern | Implementation |
|---|---|
| Razorpay webhook authenticity | HMAC-SHA256 constant-time comparison; reject if absent or invalid |
| UPI amount tampering | Verify received amount matches trip's `fare_paise` before marking captured |
| UMN protection | AES-256-GCM encryption; only billing service decrypts; every access audit-logged |
| Cash fraud (remote mark) | GPS guard: driver within 500m of destination when tapping "Cash Collected" |
| Double-debit prevention | Cancel all pending retry jobs before processing manual payment |
| Secrets in code | Zero tolerance — all keys from AWS Secrets Manager; startup fails if absent |
| Wildcard CORS | Disallowed in production; explicit origins only |

---

## Error Handling

| Error Scenario | Response |
|---|---|
| UPI payment amount mismatch | Reject silently; flag for ops review; patient sees "Payment verification failed, try again" |
| UPI QR expires (stale trip) | Regenerate QR; notify patient |
| Razorpay webhook missed | Reconciliation job (6 AM daily) cross-checks Razorpay dashboard vs our records |
| Cash marked GPS too far from destination | Auto-hold: flag on driver, ops notified, driver payout for that trip held pending review |
| Settlement bank transfer rejected | Retry next business day; alert ops after 2nd failure; institution admin notified |
| Subscription mandate payment fails | NPCI-compliant retry flow (4 attempts, 48h gap); grace period; then freeze dispatch |
| Settlement shortfall (settlement amount < 0) | Settlement paid as ₹0; shortfall invoiced separately as `invoice_type='shortfall'` |

---

## Reconciliation

A daily reconciliation job (6 AM IST) runs against Razorpay's settlement report:

```python
async def reconcile_razorpay_payments(report_date: date):
    razorpay_payments = fetch_razorpay_settlement_report(report_date)
    our_records = get_captured_trips_by_date(report_date, payment_method='razorpay')
    
    razorpay_ids = {p['id'] for p in razorpay_payments}
    our_ids = {t.razorpay_payment_id for t in our_records}
    
    missing_in_ours = razorpay_ids - our_ids  # Razorpay captured but we didn't record
    missing_in_razorpay = our_ids - razorpay_ids  # We recorded but Razorpay didn't settle
    
    for payment_id in missing_in_ours:
        # Apply idempotent payment captured event (late webhook recovery)
        apply_payment_captured(payment_id)
        alert_ops(f"Late webhook recovery: {payment_id}")
    
    for payment_id in missing_in_razorpay:
        alert_ops(f"Unmatched internal payment record: {payment_id} — manual review required")
```

---

**Adapted from FerBak/08_Payment_Architecture.md**  
**Key differences from FerBak**: Central collection (not per-baker); added cash flow; added settlement engine; Razorpay keys are platform-wide not per-tenant; UPI screenshot verification not used (webhook-confirmed instead).
