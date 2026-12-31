# AarogyaVahan — Unit Economics

**Purpose**: Track business metrics for profitability, growth, and tenant lifetime value across all three revenue streams.

---

## Revenue Streams

AarogyaVahan earns from three distinct, independently tracked streams:

| Stream | Trigger | Payer | Frequency |
|---|---|---|---|
| **Onboarding Fee** | Vehicle registration submission | Institution / Operator | One-time per ambulance |
| **Subscription MRR** | Per active ambulance per month, by type | Institution / Operator | Monthly recurring |
| **Per-Trip Platform Fee** | Each completed trip fare | Deducted from trip proceeds | Per trip |

---

## 1. Revenue Metrics (PostgreSQL)

```sql
CREATE TABLE analytics_revenue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    date DATE NOT NULL,
    metric_type VARCHAR(60) NOT NULL,
    -- 'mrr', 'arr', 'new_mrr', 'churned_mrr', 'expansion_mrr',
    -- 'onboarding_fee_revenue', 'trip_fee_digital', 'trip_fee_cash_accrued'
    amount_paise BIGINT NOT NULL,   -- ALL money stored as paise (₹1 = 100 paise)
    tenant_count INTEGER,
    ambulance_count INTEGER,
    trip_count INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(date, metric_type)
);

CREATE INDEX idx_analytics_revenue_date ON analytics_revenue(date DESC);
CREATE INDEX idx_analytics_revenue_metric ON analytics_revenue(metric_type);
```

**MRR Calculation:**
```python
def calculate_mrr() -> int:
    """Returns MRR in paise."""
    rates = get_subscription_rates()           # from subscription_plans table
    active_counts = get_active_ambulance_counts_by_type()
    
    mrr_paise = 0
    for ambulance_type, count in active_counts.items():
        mrr_paise += count * rates[ambulance_type]['monthly_subscription_paise']
    
    return mrr_paise
```

**Daily metrics to store:**
- `mrr` — sum of all active ambulance subscriptions in paise
- `arr` — MRR × 12
- `new_mrr` — MRR from ambulances activated today
- `churned_mrr` — MRR lost from ambulances retired/frozen today
- `expansion_mrr` — MRR delta from ambulance type upgrades (e.g., PTV → BLS)
- `onboarding_fee_revenue` — total onboarding fees cleared today
- `trip_fee_digital` — platform fee from digital-payment trips completed today (collected)
- `trip_fee_cash_accrued` — platform fee from cash trips today (accrued, recovered via settlement deduction)

---

## 2. Tenant Metrics (PostgreSQL)

```sql
CREATE TABLE analytics_tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    date DATE NOT NULL,
    total_institutions INTEGER NOT NULL,         -- multi-ambulance tenants
    total_operators INTEGER NOT NULL,            -- single-ambulance tenants
    active_paying_institutions INTEGER NOT NULL,
    active_paying_operators INTEGER NOT NULL,
    trial_tenants INTEGER NOT NULL,
    frozen_tenants INTEGER NOT NULL,
    new_signups_today INTEGER NOT NULL,
    churned_today INTEGER NOT NULL,
    total_active_ambulances INTEGER NOT NULL,
    active_ambulances_by_type JSONB NOT NULL,
    -- {"ptv": 42, "bls": 28, "als": 15, "body_basic": 2, "body_ac": 1, "body_deep_freeze": 1}
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(date)
);

CREATE INDEX idx_analytics_tenants_date ON analytics_tenants(date DESC);
```

**Track Daily:**
- Institution count vs operator count (separate — they have different billing rates and settlement cadences)
- Active paying (mandate current) vs trial vs frozen
- Ambulance count by type (this is what drives MRR — the most important fleet number)

**Calculate:**
```python
# Churn Rate (monthly)
churn_rate = (tenants_cancelled_this_month / active_at_start_of_month) * 100

# Ambulance Growth Rate (monthly)
ambulance_growth = (new_ambulances_activated / total_at_start_of_month) * 100

# Activation Rate (trial → paid)
activation_rate = (trial_to_paid_conversions / total_trials_started) * 100
```

---

## 3. Trip Metrics (PostgreSQL)

```sql
CREATE TABLE analytics_trips (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    date DATE NOT NULL,
    total_trips_completed INTEGER NOT NULL,
    trips_by_type JSONB NOT NULL,
    -- {"ptv": 12, "bls": 8, "als": 3, "body_basic": 0, "body_ac": 1, "body_deep_freeze": 0}
    trips_by_payment_method JSONB NOT NULL,
    -- {"upi": 15, "card": 5, "netbanking": 1, "cash": 3}
    member_trips INTEGER NOT NULL,              -- trips by institution-affiliated members
    public_trips INTEGER NOT NULL,              -- trips by general public (no institution affiliation)
    total_fare_paise BIGINT NOT NULL,
    total_platform_fee_paise BIGINT NOT NULL,
    total_operator_share_paise BIGINT NOT NULL,
    avg_fare_paise BIGINT NOT NULL,
    avg_distance_km NUMERIC(8,2),
    cancelled_trips INTEGER NOT NULL,
    cancellation_fee_collected_paise BIGINT NOT NULL,
    cash_trips_platform_fee_accrued_paise BIGINT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(date)
);

CREATE INDEX idx_analytics_trips_date ON analytics_trips(date DESC);
```

**Key bifurcation**: `member_trips` vs `public_trips` is tracked separately because institutions need to see how many of their own members were served vs. the general pool. Both are billed the same way (trip fare + platform fee), but the reporting is split.

---

## 4. Tenant Lifetime Value (on `tenants` table)

```sql
ALTER TABLE tenants ADD COLUMN lifetime_value_paise BIGINT NOT NULL DEFAULT 0;
ALTER TABLE tenants ADD COLUMN first_payment_date DATE;
ALTER TABLE tenants ADD COLUMN last_payment_date DATE;
ALTER TABLE tenants ADD COLUMN total_payments_count INTEGER NOT NULL DEFAULT 0;
```

**Update on every successful payment (onboarding, subscription, platform fee settlement):**
```python
async def update_tenant_ltv(tenant_id: UUID, payment_amount_paise: int):
    tenant.lifetime_value_paise += payment_amount_paise
    tenant.total_payments_count += 1
    tenant.last_payment_date = date.today()
    if not tenant.first_payment_date:
        tenant.first_payment_date = date.today()
```

**Calculate:**
```python
# Average LTV (all tenants)
avg_ltv_paise = sum(t.lifetime_value_paise for t in tenants) / len(tenants)

# Average Customer Lifespan
avg_lifespan_months = mean(
    (t.last_payment_date - t.first_payment_date).days / 30
    for t in tenants if t.first_payment_date
)
```

---

## 5. Cost Metrics (PostgreSQL)

```sql
CREATE TABLE analytics_costs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    date DATE NOT NULL,
    cost_type VARCHAR(60) NOT NULL,
    -- 'aws_rds', 'aws_fargate', 'aws_elasticache', 'aws_s3', 'aws_eventbridge_sqs',
    -- 'razorpay_fees', 'msg91_otp', 'gps_hardware_ingestion', 'support'
    amount_paise BIGINT NOT NULL,
    units INTEGER,    -- transactions, OTPs sent, task-hours, GB-months
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_analytics_costs_date ON analytics_costs(date DESC);
CREATE INDEX idx_analytics_costs_type ON analytics_costs(cost_type);
```

**Cost categories:**
- **AWS RDS Multi-AZ**: monthly instance cost, pro-rated daily
- **AWS Fargate**: container compute (task hours × instance rate)
- **AWS ElastiCache**: Redis cluster for JTI denylist + pub/sub
- **AWS S3**: GPS telemetry storage, invoice PDFs, GPS hardware data archives
- **Razorpay fees**: 2% on all digital trip payments (not on UPI AutoPay mandate, which is ₹0)
- **MSG91 OTP**: per-OTP cost × OTPs sent (login, driver verification, booking confirmation)
- **GPS hardware ingestion**: AIS-140 telemetry normalization cost (compute + bandwidth)

**Calculate:**
```python
# Razorpay fee (auto-calculated in integer paise via basis points — ADR-002)
razorpay_fee_today = (digital_trip_fare_total_paise * 200) // 10000

# Cost Per Trip (integer paise floor division)
cost_per_trip_paise = total_daily_costs_paise // trips_completed_today

# Gross Margin (basis points; divide by 100 for display percentage)
gross_margin_bp = (
    ((total_revenue_paise - total_direct_costs_paise) * 10000) // total_revenue_paise
)
```

---

## API Endpoints (Master Admin only)

### GET `/analytics/dashboard`
```json
{
  "period": "last_30_days",
  "revenue": {
    "mrr_paise": 45000000,
    "mrr_display": "₹4.5L",
    "arr_paise": 540000000,
    "arr_display": "₹54L",
    "mrr_growth_rate_percent": 11.2,
    "onboarding_fee_mtd_paise": 500000,
    "onboarding_fee_mtd_display": "₹5K",
    "trip_fee_mtd_paise": 1200000,
    "trip_fee_mtd_display": "₹12K"
  },
  "tenants": {
    "total_institutions": 18,
    "total_operators": 34,
    "active_paying": 47,
    "trial": 5,
    "frozen": 0,
    "churn_rate_percent": 1.8,
    "activation_rate_percent": 72.0
  },
  "fleet": {
    "total_active_ambulances": 89,
    "by_type": {"ptv": 42, "bls": 28, "als": 15, "body_basic": 2, "body_ac": 1, "body_deep_freeze": 1}
  },
  "trips": {
    "total_completed_mtd": 1240,
    "by_payment_method": {"upi": 820, "card": 290, "netbanking": 0, "cash": 130},
    "member_vs_public": {"member": 890, "public": 350},
    "avg_fare_paise": 124000,
    "avg_fare_display": "₹1,240",
    "total_platform_fee_mtd_display": "₹1.49L"
  },
  "costs": {
    "total_costs_paise": 4200000,
    "total_costs_display": "₹42K",
    "razorpay_fees_paise": 2640000,
    "razorpay_fees_display": "₹26.4K",
    "msg91_otp_paise": 120000,
    "gross_margin_percent": 67.2
  }
}
```

### GET `/analytics/fleet-revenue` — MRR by ambulance type, last 90 days
### GET `/analytics/trip-revenue` — Daily trip fee revenue, last 90 days (digital vs cash)
### GET `/analytics/member-vs-public` — Monthly bifurcation per institution
### GET `/analytics/cohort-retention` — Tenant cohort retention by signup month
### GET `/analytics/settlement-summary` — Payouts vs retained per period

---

## Background Jobs

### Job 1: Calculate Daily Metrics (`calculate_daily_metrics`)
**Schedule**: `0 30 0 * * *` — 00:30 IST daily

```python
@celery_app.task
def calculate_daily_metrics():
    today = date.today() - timedelta(days=1)  # yesterday's completed data
    
    mrr = calculate_mrr()
    active_counts = get_active_ambulance_counts_by_type()
    trip_stats = aggregate_trip_stats(today)
    tenant_stats = aggregate_tenant_stats(today)
    
    store_revenue_metric(today, 'mrr', mrr)
    store_revenue_metric(today, 'arr', mrr * 12)
    store_revenue_metric(today, 'trip_fee_digital', trip_stats['digital_platform_fee_paise'])
    store_revenue_metric(today, 'trip_fee_cash_accrued', trip_stats['cash_platform_fee_paise'])
    store_tenant_metrics(today, tenant_stats)
    store_trip_metrics(today, trip_stats)
```

### Job 2: Track Platform Costs (`track_platform_costs`)
**Schedule**: `0 0 6 * * *` — 06:00 IST daily

Fetches AWS Cost Explorer API + Razorpay fee reports + MSG91 usage. Stores in `analytics_costs`.

---

## Currency Rules (CRITICAL)

- **ALL amounts stored as `BIGINT` in paise**. Never use `DECIMAL` or `FLOAT` for money.
- **All API responses** include both raw paise and formatted display string:

```python
from app.utils.currency import format_inr

# ✅ CORRECT
{"fare_paise": 124000, "fare_display": "₹1,240"}

# ❌ WRONG
{"fare_inr": 1240.00}
{"fare": "₹1240"}
```

```python
from app.utils.currency import format_inr, format_inr_compact

format_inr(124000)          # "₹1,240.00"   (paise input)
format_inr_compact(124000)  # "₹1.24K"
format_inr_compact(45000000) # "₹4.5L"
```

- **Column naming**: always `_paise` suffix — `fare_paise`, `platform_fee_paise`, `settlement_amount_paise`
- **Never use**: `_inr`, `_usd`, `_dollar`, or bare `amount`
- **Display symbol**: always `₹` — never `Rs`, `Rs.`, or `INR`

---

## Notes

1. `member_trips` vs `public_trips` split is critical for institution-level reporting — institutions pay the same rates but need visibility into how many of their members were served vs. general public via the open marketplace.
2. Cash trip platform fee is `accrued`, not `collected` — it appears in the `trip_fee_cash_accrued` metric but is only recovered in the next settlement run.
3. MRR from AarogyaVahan is fleet-driven, not feature-tier-driven. The primary growth lever is ambulance count × type distribution, not plan upgrades.

**Priority**: Medium — build alongside billing engine in Phase 2.  
**Timeline**: Add 3–4 days to billing module estimate.
