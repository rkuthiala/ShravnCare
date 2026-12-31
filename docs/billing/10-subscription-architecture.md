# AarogyaVahan — Subscription Architecture

## Overview

AarogyaVahan charges institutions and owner-operators a **monthly subscription fee per active ambulance, priced by ambulance type**. There are no feature-tier plans (Starter/Pro/Enterprise). Pricing is driven entirely by fleet composition. All rates are configurable by Master Admin without code deployment.

The system supports two onboarding modes (with or without trial) and covers the full subscription lifecycle: registration → mandate setup → trial/billing → grace periods → freeze → settlement integration.

---

## 1. Subscription Pricing Model

### Per-Ambulance, Per-Type

An institution with a mixed fleet pays the **sum** of each active ambulance's monthly rate:

```
Example: City Ambulance Services
  3 × PTV  @ ₹9,000/mo  = ₹27,000
  2 × BLS  @ ₹12,000/mo = ₹24,000
  1 × ALS  @ ₹18,000/mo = ₹18,000
  ─────────────────────────────────
  Monthly Subscription        ₹69,000
```

### `subscription_plans` Table (Master Admin editable)

```sql
CREATE TABLE subscription_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ambulance_type VARCHAR(30) NOT NULL,
    -- 'ptv', 'bls', 'als', 'body_basic', 'body_ac', 'body_deep_freeze'
    display_name VARCHAR(100) NOT NULL,

    -- Fees (stored in paise — never decimals)
    onboarding_fee_paise BIGINT NOT NULL DEFAULT 0,
    monthly_subscription_paise BIGINT NOT NULL,

    -- Trial (optional & configurable: global default in system_config + per-signup override on subscriptions/vehicles)
    default_trial_days INTEGER NOT NULL DEFAULT 14 CHECK (default_trial_days >= 0),
    trial_activation_fee_paise BIGINT NOT NULL DEFAULT 100,  -- ₹1

    -- Billing config
    grace_period_days INTEGER NOT NULL DEFAULT 7,
    max_grace_periods_per_year INTEGER NOT NULL DEFAULT 3,
    reminder_days_before_billing INTEGER NOT NULL DEFAULT 3,

    is_active BOOLEAN NOT NULL DEFAULT true,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    updated_by UUID REFERENCES users(id),   -- audit: which admin changed rates

    UNIQUE(ambulance_type)
);

-- Seed data (placeholder rates — to be ratified before launch)
INSERT INTO subscription_plans
    (ambulance_type, display_name, onboarding_fee_paise, monthly_subscription_paise)
VALUES
    ('ptv',               'Patient Transport Vehicle',    500000,   900000),
    ('bls',               'Basic Life Support',           750000,  1200000),
    ('als',               'Advanced Life Support',       1000000,  1800000),
    ('body_basic',        'Body Transport — Basic',       500000,   700000),
    ('body_ac',           'Body Transport — AC',          600000,   900000),
    ('body_deep_freeze',  'Body Transport — Deep Freeze', 750000,  1100000);
```

**Rate change rules:**
- Changes take effect from the **next billing cycle** — never retroactively
- Every rate change is audit-logged: `updated_by` (admin ID) + `updated_at` timestamp
- Historical rates are preserved in `subscription_line_items.monthly_rate_paise` (the rate at the time of activation), so billing is always reproducible even after rates change

### Global Toggles (Master Admin only)

```sql
CREATE TABLE system_config (
    key VARCHAR(60) PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    updated_by UUID REFERENCES users(id)
);

-- Relevant entries:
-- 'trial_enabled'               → 'true' | 'false'   (Master Admin toggle)
-- 'default_trial_days'          → '14'               (integer >= 0; 0 = no trial; editable in Master Admin)
-- 'onboarding_fee_enabled'      → 'true' | 'false'
-- 'platform_fee_percent_default'→ '12'
-- 'surge_pricing_enabled'       → 'false'
-- Note: Individual tenant/operator/vehicle signups may set nullable `trial_days_override` (integer >= 0)
-- to override `default_trial_days` for that signup; every override is logged in `audit_logs`.
```

---

## 2. Onboarding Fee

- Charged per ambulance at **registration submission** (not at approval)
- Application is not recorded until payment clears
- Two payment options: UPI (AarogyaVahan VPA) + Razorpay
- 7-day full refund window on vehicle withdrawal; no refund after 7 days
- **Toggle**: `system_config['onboarding_fee_enabled']` — Master Admin can disable globally. Can also be waived per institution via tenant settings override.
- If trial is enabled, onboarding fee is still charged as a **separate, independent transaction** (two distinct payments: onboarding at submission + ₹1 mandate at approval)

---

## 3. Subscription Lifecycle State Machine

```
┌────────────┐
│  pending   │  Application submitted + onboarding fee paid
└─────┬──────┘  Admin review in progress
      │ (Admin approves)
      ↓
┌─────────────────────────┐   ┌──────────────────────────────┐
│   STANDARD MODE          │   │   TRY & BUY MODE             │
│   trial_enabled = false  │   │   trial_enabled = true       │
│                          │   │                              │
│   Full month mandate     │   │   ₹1 mandate (refunded 1h)   │
│   charged immediately    │   │   Trial period: X days       │
│   30-day cycle begins    │   │   Last day: 1st month charged│
└──────────┬───────────────┘   └─────────────┬────────────────┘
           │                                 │
           └────────────┬────────────────────┘
                        ↓
                  ┌───────────────┐
                  │    trial      │  (only in Try & Buy mode)
                  └──────┬────────┘
                         │ (trial period ends, payment succeeds)
                         │ OR
                         │ (standard mode: mandate charged at approval)
                         ↓
                  ┌────────────┐
                  │   active   │  Dispatch enabled; ambulances in pool
                  └──────┬─────┘
                         │ (billing date, payment fails)
                         ↓
                  ┌──────────────────┐
                  │  payment_failed  │  Grace period starts (≤3/year)
                  └──────┬───────────┘
                 ┌────────┴──────────────┐
    payment succeeds             all retries fail + grace expires
         ↓                              ↓
    ┌────────┐                    ┌──────────┐
    │ active │                    │  frozen  │  Dispatch blocked
    └────────┘                    └─────┬────┘
                                        │ (manual payment)
                                        ↓
                                   ┌────────┐
                                   │ active │
                                   └────────┘
```

---

## 4. Trial System (When `trial_enabled = true`)

**Restriction**: One trial per GSTIN per 365 days (tracked by `subscriptions.gstin + trial_used_at`).

### Activation Flow

**At Admin Approval:**

```
1. Check GSTIN trial restriction:
   SELECT trial_used_at FROM subscriptions
   WHERE gstin = {applicant_gstin}
   AND trial_used_at > NOW() - INTERVAL '365 days'

   → If found: block with "Trial already used. Next trial available after [date]"
   → If not found: proceed

2. Generate UPI mandate deep link:
   upi://mandate?pa=aarogyavahan@axisbank&pn=AarogyaVahan
                &am={TOTAL_MONTHLY_RATE}&amrule=MAX&recur=MONTHLY
                &validitystart={TODAY_DDMMYYYY}&validityend={TODAY+365_DDMMYYYY}
                &tr={UNIQUE_TXN_REF}&purpose=14
                &is_first_txn_amount=1.00

3. Institution/Operator enters UPI PIN (once only)
4. ₹1 charged; UMN received via webhook

5. Backend actions:
   - Store UMN (AES-256-GCM encrypted)
   - subscription.status = 'trial'
   - subscription.trial_start_date = TODAY
   - subscription.trial_end_date = TODAY + trial_duration_days
   - subscription.trial_used_at = NOW()
   - Schedule: refund_trial_fee(₹1) — runs within 1 hour
   - Send welcome notification: "Trial active until [date]. All features enabled."

6. Day (X−2): Send reminder:
   "Your trial ends in 2 days. Monthly subscription of ₹XX,XXX
   will be auto-charged on [date]. No action needed."
```

**Last Day of Trial:**

```
Background job: check_trial_expirations() — runs midnight IST

For each subscription where trial_end_date = TODAY:
  Execute mandate for full first month:
    POST /mandate/execute { umn, amount: total_monthly_rate_paise, reference: "TRIAL_TO_PAID_{tenant}_{date}" }

  If webhook: SUCCESS
    → subscription.status = 'active'
    → subscription.current_period_start = TODAY
    → subscription.current_period_end = TODAY + 30 days
    → subscription.next_billing_date = TODAY + 30 days
    → Reset usage counters
    → Generate and send invoice

  If webhook: FAILED
    → Enter payment failure retry flow (see Section 6)
```

---

## 5. Billing Cycle

- **Clock starts**: Date of admin approval (not registration date)
- **Duration**: 30 days
- **Proration**: Daily. Fleet changes mid-cycle generate a prorated line item on the next invoice.

### Proration Calculation

```python
def calculate_proration(
    vehicle_id: UUID,
    event: Literal['activation', 'retirement'],
    event_date: date,
    period_start: date,
    period_end: date,
    monthly_rate_paise: int
) -> int:
    """Returns prorated amount in paise."""
    period_days = (period_end - period_start).days  # typically 30

    if event == 'activation':
        remaining_days = (period_end - event_date).days
        return (remaining_days * monthly_rate_paise) // period_days

    elif event == 'retirement':
        # Credit for unused days (post 7-day refund window)
        unused_days = (period_end - event_date).days
        return -((unused_days * monthly_rate_paise) // period_days)
```

---

## 6. Grace Periods

- **Maximum 3 grace periods per tenant per year** (12-month rolling window from first activation date)
- After the 3rd grace period is exhausted: next payment failure → immediate freeze (no grace)
- **Duration**: 7 days each
- **During grace**: Dispatch continues uninterrupted; dashboard shows payment alert banner; daily email reminders with manual payment link

### NPCI-Compliant Retry Schedule

```
Day 0  — Billing date: auto-debit FAILS
         → status: payment_failed
         → grace_period_start = TODAY
         → grace_period_end = TODAY + 7 days
         → Schedule retry 1 on Day 2 (NPCI minimum: 48h between attempts)
         → Alert: "Payment of ₹XX,XXX failed. Auto-retry on [Day+2]."

Day 2  — Retry 1 FAILS
         → Schedule retry 2 on Day 4
         → Alert: "Retry 1 failed. Next retry [Day+4]. Grace ends [Day+7]."

Day 4  — Retry 2 FAILS
         → Schedule retry 3 on Day 6 [FINAL]
         → Alert: "Retry 2 failed. FINAL retry [Day+6]. Pay manually to avoid freeze."

Day 6  — Retry 3 FAILS (4 total attempts reached — NPCI cap)
         → No more auto-retries
         → Alert: "All retries exhausted. Pay manually before [Day+7]."

Day 7  — Grace period expires
         → status: frozen
         → Mandate revoked (permanent; new mandate required to reactivate)
         → Ambulances removed from dispatch pool
         → Alert: "Account frozen. Pay manually to reactivate."
```

### Manual Payment During Grace

```python
def handle_manual_subscription_payment(subscription_id: UUID, payment_ref: str):
    # CRITICAL: cancel retry jobs FIRST to prevent double-debit
    cancel_pending_retry_jobs(subscription_id)

    sub.status = 'active'
    sub.grace_period_start = None
    sub.grace_period_end = None
    # grace_periods_used_this_year is NOT incremented — manual payment ≠ using a grace period
    sub.next_billing_date = date.today() + timedelta(days=30)

    create_invoice(sub, payment_ref)
    notify_tenant("Payment received. Subscription active. Next billing: [date]")
```

### Grace Period Counter Reset

```python
def get_grace_periods_remaining(subscription_id: UUID) -> int:
    sub = get_subscription(subscription_id)
    year_start = sub.approved_at.replace(month=sub.approved_at.month, day=sub.approved_at.day)
    # Rolling 12-month window from approval anniversary
    used_this_year = count_grace_periods_since(subscription_id, year_start)
    return max(0, sub.plan_max_grace_periods - used_this_year)  # default max: 3
```

---

## 7. Freeze State

When frozen, all of this tenant's ambulances are **removed from the dispatch pool**. The dispatch engine will not offer trips to drivers of a frozen tenant.

### What is blocked
- New trip requests dispatched to this tenant's drivers
- New ambulance registrations under this tenant
- New driver/staff onboarding under this tenant
- Any write operation in the dashboard (read-only)

### What continues
- Any trip already accepted before freeze → runs to completion (driver + patient are not disrupted)
- Dashboard read access (history, invoices, settlements)
- Manual payment link to reactivate

### Dispatch Engine Behaviour
When a frozen tenant's ambulance is the top-ranked dispatch candidate:
- System skips it silently; patient never sees it was skipped
- Next eligible ambulance in the ranking is offered

### Tenant Experience
```
Dashboard banner (frozen state):
  ┌────────────────────────────────────────────────────────────┐
  │ ❌ Account Frozen — New dispatch requests are paused.      │
  │    Existing active trips will complete normally.           │
  │    [Pay Now to Reactivate] [View Invoice]                  │
  └────────────────────────────────────────────────────────────┘

Navigation in frozen state:
  ✅ View Trips (read-only)
  ✅ View Invoices and Settlements (read-only)
  ✅ Pay Now (billing page fully accessible)
  ❌ Register vehicles
  ❌ Onboard drivers / staff
  ❌ Edit settings
```

---

## 8. Settlement-Subscription Deduction (Optional)

Master Admin can configure, per tenant, that monthly subscription fees are deducted from trip settlement **instead of** being charged via UPI mandate:

```python
# When subscription_deduction_from_settlement = True:
#   - No UPI mandate is set up for subscription
#   - Subscription amount is deducted from settlement batch
#   - Invoice still generated for audit trail

# Settlement calculation (see 09_Payment_Flows.md Flow 5):
settlement_paise = (
    digital_operator_share_paise
    - cash_platform_fee_paise
    - subscription_due_paise         # ← deducted here
)

# Shortfall (settlement < subscription):
if settlement_paise < 0:
    shortfall_invoice = create_shortfall_invoice(-settlement_paise)
    settlement_paise = 0
```

This can be enabled/disabled per tenant by Master Admin at any time. Change takes effect from the next settlement cycle.

---

## 9. Database Schema

### `subscriptions` Table

```sql
CREATE TABLE subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id),
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    -- 'pending' | 'trial' | 'active' | 'payment_failed' | 'frozen' | 'cancelled'

    -- Billing cycle
    approved_at DATE NOT NULL,              -- billing clock starts here
    current_period_start DATE NOT NULL,
    current_period_end DATE NOT NULL,
    next_billing_date DATE NOT NULL,

    -- Trial
    trial_start_date DATE,
    trial_end_date DATE,
    trial_activated BOOLEAN DEFAULT false,
    trial_used_at TIMESTAMPTZ,              -- for 365-day restriction

    -- Grace tracking
    grace_period_start DATE,
    grace_period_end DATE,
    grace_periods_used_this_year INTEGER NOT NULL DEFAULT 0,
    grace_year_anchor DATE,                 -- anniversary date for annual reset

    -- UPI mandate (AES-256-GCM encrypted UMN)
    payment_details JSONB NOT NULL DEFAULT '{}',
    /*
    {
      "umn": "<encrypted>",
      "mandate_status": "ACTIVE",   -- ACTIVE | PAUSED | REVOKED
      "upi_vpa": "tenant@paytm",    -- for 365-day trial restriction (secondary check)
      "last_attempt_at": "2026-07-09T03:15:00Z",
      "retry_count": 0
    }
    */

    -- Settlement deduction toggle
    subscription_deduction_from_settlement BOOLEAN NOT NULL DEFAULT false,

    -- GST compliance
    gstin VARCHAR(15) NOT NULL,

    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    cancelled_at TIMESTAMPTZ,
    access_until DATE,                      -- on cancellation: access until period end

    CONSTRAINT unique_tenant_subscription UNIQUE(tenant_id)
);

CREATE INDEX idx_subscriptions_status ON subscriptions(status);
CREATE INDEX idx_subscriptions_next_billing_date ON subscriptions(next_billing_date);
CREATE INDEX idx_subscriptions_gstin ON subscriptions(gstin);
```

### `subscription_line_items` Table (Append-Only)

```sql
-- Records billing history per ambulance. NEVER UPDATE existing rows.
-- A new row is inserted for every: vehicle activation, vehicle retirement, rate change.

CREATE TABLE subscription_line_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subscription_id UUID NOT NULL REFERENCES subscriptions(id),
    vehicle_id UUID NOT NULL REFERENCES vehicles(id),
    ambulance_type VARCHAR(30) NOT NULL,

    active_from DATE NOT NULL,              -- billing starts
    active_to DATE,                         -- NULL = currently active; set on retirement

    monthly_rate_paise BIGINT NOT NULL,     -- rate at activation time (immutable)
    proration_factor NUMERIC(5, 4),         -- e.g. 0.5000 = 15/30 days; NULL = full month
    billed_amount_paise BIGINT,             -- NULL until invoiced; set when invoice generated

    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_sli_subscription_id ON subscription_line_items(subscription_id);
CREATE INDEX idx_sli_vehicle_id ON subscription_line_items(vehicle_id);
CREATE INDEX idx_sli_active_to_null ON subscription_line_items(subscription_id) WHERE active_to IS NULL;
```

### `invoices` Table

```sql
CREATE TABLE invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_ref VARCHAR(60) UNIQUE NOT NULL,    -- 'INV-INST-abc123-JUL2026'
    tenant_id UUID NOT NULL REFERENCES tenants(id),
    invoice_type VARCHAR(20) NOT NULL,
    -- 'onboarding' | 'subscription' | 'shortfall' | 'trial_activation'

    invoice_date DATE NOT NULL,
    billing_period_start DATE NOT NULL,
    billing_period_end DATE NOT NULL,

    line_items JSONB NOT NULL,
    /*
    [
      {
        "description": "BLS KA-01-CD-5678 — 30 days",
        "ambulance_type": "bls",
        "quantity_days": 30,
        "monthly_rate_paise": 1200000,
        "proration_factor": 1.0,
        "amount_paise": 1200000
      },
      {
        "description": "ALS KA-02-EF-9012 — prorated 15 days",
        "ambulance_type": "als",
        "quantity_days": 15,
        "monthly_rate_paise": 1800000,
        "proration_factor": 0.5,
        "amount_paise": 900000
      }
    ]
    */

    subtotal_paise BIGINT NOT NULL,
    gst_paise BIGINT NOT NULL,              -- 18% GST
    total_paise BIGINT NOT NULL,

    payment_status VARCHAR(20) NOT NULL DEFAULT 'pending',
    -- 'pending' | 'paid' | 'failed' | 'waived'
    payment_method VARCHAR(50),
    -- 'upi_mandate' | 'manual_upi' | 'razorpay' | 'settlement_deduction'
    npci_txn_id VARCHAR(100),
    razorpay_payment_id VARCHAR(100),
    paid_at TIMESTAMPTZ,

    gstin VARCHAR(15) NOT NULL,
    pdf_s3_url TEXT,                        -- AWS S3 URL (7-year retention)

    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_invoices_tenant_id ON invoices(tenant_id);
CREATE INDEX idx_invoices_invoice_date ON invoices(invoice_date DESC);
CREATE INDEX idx_invoices_payment_status ON invoices(payment_status);
CREATE INDEX idx_invoices_type ON invoices(invoice_type);
```

---

## 10. Background Jobs (Celery + Redis)

```python
celery_app.conf.beat_schedule = {
    # Midnight IST: convert trials to paid
    'check-trial-expirations': {
        'task': 'tasks.billing.check_trial_expirations',
        'schedule': crontab(hour=0, minute=0),
    },
    # 12:05 AM IST: reset proration accumulators for new billing cycles
    'reset-billing-cycle-accumulators': {
        'task': 'tasks.billing.reset_billing_cycle_accumulators',
        'schedule': crontab(hour=0, minute=5),
    },
    # 1 AM IST: freeze subscriptions where grace has expired
    'check-grace-period-expirations': {
        'task': 'tasks.billing.check_grace_period_expirations',
        'schedule': crontab(hour=1, minute=0),
    },
    # 2 AM IST: run settlement payouts for tenants whose cadence is due today
    'run-settlement-batches': {
        'task': 'tasks.billing.run_settlement_batches',
        'schedule': crontab(hour=2, minute=0),
    },
    # 3 AM IST: trigger auto-debits (NPCI off-peak window)
    'trigger-auto-debits': {
        'task': 'tasks.billing.trigger_auto_debits',
        'schedule': crontab(hour=3, minute=0),
    },
    # 6 AM IST: Razorpay reconciliation
    'reconcile-razorpay-payments': {
        'task': 'tasks.billing.reconcile_razorpay_payments',
        'schedule': crontab(hour=6, minute=0),
    },
    # 9 AM IST: 3-day-ahead billing reminders
    'trigger-billing-reminders': {
        'task': 'tasks.billing.trigger_billing_reminders',
        'schedule': crontab(hour=9, minute=0),
    },
    # 8 PM IST: daily cash collection report to institution admins
    'send-cash-collection-reports': {
        'task': 'tasks.billing.send_cash_collection_reports',
        'schedule': crontab(hour=20, minute=0),
    },
}
```

### Key Job: `trigger_auto_debits`

```python
@celery_app.task
def trigger_auto_debits():
    """
    Runs at 3 AM IST — NPCI off-peak window.
    Executes mandates for subscriptions where next_billing_date = TODAY.
    """
    today = date.today()
    due_subscriptions = get_subscriptions_due(today)

    for sub in due_subscriptions:
        try:
            monthly_total_paise = calculate_monthly_total(sub.tenant_id)
            overage_paise = get_overage_charges(sub)  # prorated additions from mid-cycle changes

            result = sponsor_bank_api.execute_mandate(
                umn=decrypt_umn(sub.payment_details['umn']),
                amount_paise=monthly_total_paise + overage_paise,
                reference_id=f"SUBSCRIPTION_{sub.tenant_id}_{today.isoformat()}"
            )

            if result['status'] == 'SUCCESS':
                advance_billing_cycle(sub, today)
                reset_proration_accumulators(sub.tenant_id)
                generate_and_send_invoice(sub, result)
            else:
                initiate_payment_retry_flow(sub, result['failure_reason'])

        except Exception as e:
            logger.error(f"Auto-debit failed for tenant {sub.tenant_id}: {e}")
            alert_ops(sub.tenant_id, str(e))
```

### Key Job: `check_grace_period_expirations`

```python
@celery_app.task
def check_grace_period_expirations():
    """
    Runs at 1 AM IST.
    Freezes subscriptions where grace_period_end = TODAY and payment still failed.
    """
    today = date.today()
    expired = get_subscriptions_with_expired_grace(today)

    for sub in expired:
        # Check if they still have grace periods remaining for this year
        remaining_grace = get_grace_periods_remaining(sub.id)

        if remaining_grace > 0:
            # Extend: this counts as one grace period used
            sub.grace_periods_used_this_year += 1
            # Note: normally grace expires on day 7 — this job only runs when grace IS expired
            # If somehow a further grace is warranted, that is a manual admin action
            pass

        # Grace exhausted or no grace remaining — freeze
        sub.status = 'frozen'
        revoke_mandate(sub.payment_details['umn'])
        remove_from_dispatch_pool(sub.tenant_id)

        send_notification(
            tenant_id=sub.tenant_id,
            channel=['email', 'dashboard'],
            template='subscription_frozen',
            data={'manual_pay_url': f"{DASHBOARD_URL}/billing/pay"}
        )
```

---

## 11. Security & Compliance

| Concern | Implementation |
|---|---|
| UMN protection | AES-256-GCM encryption; only billing service decrypts; every access audit-logged |
| Rate change abuse | Every `subscription_plans` update logged with `updated_by` (admin ID) + `updated_at` |
| NPCI compliance | Max 4 auto-debit attempts per cycle; minimum 48h between retries |
| Double-debit | Cancel pending retry jobs before processing manual payment |
| GST compliance | 18% GST on all subscription and onboarding invoices; HSN/SAC 998314 |
| GSTIN validation | Regex validated at submission: `\d{2}[A-Z]{5}\d{4}[A-Z]{1}\d{1}[A-Z]{1}\d{1}` |
| Invoice retention | PDF stored in AWS S3 with 7-year lifecycle policy (GST audit requirement) |
| Trial abuse prevention | One trial per GSTIN per 365 days; secondary check: UPI VPA |
| Webhook authenticity | HMAC-SHA256 constant-time comparison; reject if absent or invalid |

---

## 12. Implementation Phases

### Phase 1 — Registration & Onboarding Fee
- `subscription_plans` table with seed data (rates configurable from day one)
- Onboarding fee collection (Razorpay initially; UPI QR added in Phase 2)
- Application submission gated on payment clearance

### Phase 2 — Subscription Engine
- UPI AutoPay mandate integration (mocked sponsor bank to start)
- `subscriptions` + `subscription_line_items` tables
- Auto-debit background jobs
- Grace period and freeze logic
- Invoice generation (PDF) + delivery (email + dashboard)
- Trial system (when `trial_enabled` toggle is activated)

### Phase 3 — Settlement Engine
- Settlement calculation with cash trip fee deduction
- Settlement-subscription deduction toggle
- Per-tenant settlement cadence configuration
- Settlement statement delivery

### Before Production Launch
- Replace mock sponsor bank with NPCI-certified partner (Razorpay UPI AutoPay or direct bank)
- Load test: 500+ simultaneous mandate executions; 1,000+ payment failures in grace retry logic
- Security audit: UMN encryption, webhook verification, replay attack testing
- NPCI certification for UPI AutoPay (required for live mandates)
- GSTIN validation against GST API (not just format check)

---

**Adapted from FerBak/10_Subscription_Architecture.md**  
**Key differences**: Pricing is per ambulance type (not feature tier); ambulance fleet changes trigger daily proration; grace periods are annual-capped (3/year); freeze blocks dispatch pool (not conversation access); settlement deduction is an optional alternative to mandate; no LLM/conversation/catalog concepts.
