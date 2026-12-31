# Unit Economics Tracking - Additional Module

**Context**: This is an ADD-ON to Phase 3. Implement this alongside the core LLM conversations & order management features.

**Purpose**: Track business metrics to understand profitability, growth, and customer lifetime value for FerBak's bakery SaaS.

---

## 📊 Metrics to Track

### 1. Revenue Metrics (PostgreSQL)

Create `analytics_revenue` table:
```sql
CREATE TABLE analytics_revenue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    date DATE NOT NULL,
    metric_type VARCHAR(50) NOT NULL,  -- 'mrr', 'arr', 'new_mrr', 'churned_mrr', 'expansion_mrr'
    amount_inr NUMERIC(10, 2) NOT NULL,
    tenant_count INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(date, metric_type)
);

CREATE INDEX idx_analytics_revenue_date ON analytics_revenue(date DESC);
CREATE INDEX idx_analytics_revenue_metric ON analytics_revenue(metric_type);
```

**Calculate Daily:**
- **MRR (Monthly Recurring Revenue)**: Sum of all active subscription `monthly_price_inr`
- **ARR (Annual Recurring Revenue)**: MRR × 12
- **New MRR**: MRR from new subscriptions today
- **Churned MRR**: Lost MRR from cancellations/expirations
- **Expansion MRR**: MRR increase from plan upgrades

**Formula:**
```python
# Net New MRR = New MRR + Expansion MRR - Churned MRR - Contraction MRR
# MRR Growth Rate = (Net New MRR / Previous MRR) × 100
```

---

### 2. Customer Metrics (PostgreSQL)

Create `analytics_customers` table:
```sql
CREATE TABLE analytics_customers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    date DATE NOT NULL,
    total_tenants INTEGER NOT NULL,
    active_paying INTEGER NOT NULL,
    trial_tenants INTEGER NOT NULL,
    churned_tenants INTEGER NOT NULL,
    new_signups INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(date)
);

CREATE INDEX idx_analytics_customers_date ON analytics_customers(date DESC);
```

**Track Daily:**
- Total tenants (all time)
- Active paying subscriptions
- Trial subscriptions
- Churned tenants (today)
- New signups (today)

**Calculate:**
- **Churn Rate**: (Churned this month / Active at start of month) × 100
- **Activation Rate**: (Trial → Paid conversions / Total trials) × 100

---

### 3. Lifetime Value (LTV) Calculation

Add `lifetime_value_inr` column to `tenants` table:
```sql
ALTER TABLE tenants ADD COLUMN lifetime_value_inr NUMERIC(10, 2) DEFAULT 0.00;
ALTER TABLE tenants ADD COLUMN first_payment_date DATE;
ALTER TABLE tenants ADD COLUMN last_payment_date DATE;
ALTER TABLE tenants ADD COLUMN total_payments_count INTEGER DEFAULT 0;
```

**Update LTV on every successful payment:**
```python
async def update_tenant_ltv(tenant_id: str, payment_amount: float):
    tenant.lifetime_value_inr += payment_amount
    tenant.total_payments_count += 1
    tenant.last_payment_date = datetime.utcnow().date()
    if not tenant.first_payment_date:
        tenant.first_payment_date = tenant.last_payment_date
```

**Calculate Average LTV:**
```python
# Average LTV = Total LTV of all customers / Total number of customers
# Average Customer Lifespan = Average of (last_payment_date - first_payment_date)
# LTV = Average Revenue Per Customer × Average Customer Lifespan (months)
```

---

### 4. Usage Analytics (MongoDB - Already Exists, Enhance)

**Current** `usage_tracking` collection tracks:
- Conversations used/limit
- Catalog items

**ADD to tracking document:**
```python
{
    "tenant_id": "bakery-123",
    "billing_period": {...},
    "conversations": {
        "used": 150,
        "limit": 200,
        "percentage": 75.0,
        # NEW FIELDS:
        "unique_customers": 45,  # Unique phone numbers this period
        "avg_messages_per_conversation": 8.5,
        "total_tokens_used": 125000,  # For cost tracking
    },
    "orders": {  # NEW section (from Phase 3)
        "total_created": 35,
        "completed": 30,
        "cancelled": 5,
        "total_order_value_inr": 45000.00,
        "avg_order_value_inr": 1285.71,
    },
    "updated_at": ISODate("2026-06-11T18:00:00Z")
}
```

---

### 5. Cost Metrics (Track Expenses)

Create `analytics_costs` table:
```sql
CREATE TABLE analytics_costs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    date DATE NOT NULL,
    cost_type VARCHAR(50) NOT NULL,  -- 'llm_api', 'infrastructure', 'payment_processing', 'support'
    amount_inr NUMERIC(10, 2) NOT NULL,
    units INTEGER,  -- e.g., API calls, transactions processed
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_analytics_costs_date ON analytics_costs(date DESC);
CREATE INDEX idx_analytics_costs_type ON analytics_costs(cost_type);
```

**Track:**
- **LLM API costs**: Claude API usage (tokens × rate)
- **Infrastructure**: Server, database, storage costs
- **Payment processing**: UPI mandate fees, transaction fees
- **Support**: Human agent costs (if applicable)

**Calculate:**
- **Cost Per Conversation**: Total LLM costs / Total conversations
- **Gross Margin**: (Revenue - Costs) / Revenue × 100
- **CAC (Customer Acquisition Cost)**: Marketing + Sales costs / New customers

---

## 🔧 Implementation Requirements

### API Endpoints

**1. GET `/analytics/dashboard`** (Super Admin only)
```json
{
  "period": "last_30_days",
  "revenue": {
    "mrr": 125000.00,
    "mrr_display": "₹1.25L",
    "arr": 1500000.00,
    "arr_display": "₹15L",
    "mrr_growth_rate_percent": 8.5
  },
  "customers": {
    "total_tenants": 42,
    "active_paying": 38,
    "trial": 4,
    "churn_rate_percent": 2.3,
    "new_signups_this_month": 6
  },
  "economics": {
    "avg_ltv_inr": 18500.00,
    "avg_ltv_display": "₹18.5K",
    "avg_lifespan_months": 14.2,
    "avg_monthly_revenue_per_customer": 3289.47,
    "avg_monthly_revenue_display": "₹3.29K"
  },
  "usage": {
    "total_conversations": 6800,
    "avg_conversations_per_tenant": 179,
    "total_orders": 1340,
    "total_order_value_inr": 1850000.00,
    "total_order_value_display": "₹18.5L"
  },
  "costs": {
    "total_costs_inr": 45000.00,
    "llm_api_cost_inr": 28000.00,
    "cost_per_conversation_inr": 4.12,
    "gross_margin_percent": 64.0
  }
}
```

**2. GET `/analytics/revenue-chart`** (Last 90 days)
```json
{
  "data": [
    {"date": "2026-03-01", "mrr": 95000.00, "new_mrr": 5000.00, "churned_mrr": 2000.00},
    {"date": "2026-04-01", "mrr": 110000.00, "new_mrr": 15000.00, "churned_mrr": 0},
    {"date": "2026-05-01", "mrr": 125000.00, "new_mrr": 18000.00, "churned_mrr": 3000.00}
  ]
}
```

**3. GET `/analytics/cohort-retention`** (Cohort analysis)
```json
{
  "cohorts": [
    {
      "cohort_month": "2026-03",
      "initial_customers": 12,
      "month_0": 12,  // 100%
      "month_1": 11,  // 91.7%
      "month_2": 10,  // 83.3%
      "month_3": 9    // 75%
    }
  ]
}
```

---

## 📝 Background Jobs (Celery)

### Job 1: Calculate Daily Metrics
```python
@celery_app.task
def calculate_daily_metrics():
    """
    Runs every day at 00:30 IST.
    Calculates and stores:
    - MRR, ARR, New MRR, Churned MRR
    - Customer counts
    - Updates LTV for active customers
    """
    asyncio.run(run_calculate_daily_metrics())

async def run_calculate_daily_metrics():
    today = datetime.utcnow().date()
    
    # Calculate MRR from active subscriptions
    active_subs = await get_active_subscriptions()
    mrr = sum(sub.plan.monthly_price_inr for sub in active_subs)
    
    # Store revenue metrics
    await store_revenue_metric(today, "mrr", mrr, len(active_subs))
    await store_revenue_metric(today, "arr", mrr * 12, len(active_subs))
    
    # Calculate customer metrics
    total_tenants = await get_total_tenant_count()
    trial_count = await get_trial_subscription_count()
    churned_today = await get_churned_count_today()
    new_signups_today = await get_new_signups_count_today()
    
    await store_customer_metrics(today, total_tenants, len(active_subs), trial_count, churned_today, new_signups_today)
```

**Cron Schedule:** `0 30 0 * * *` (00:30 IST daily)

### Job 2: Track LLM API Costs
```python
@celery_app.task
def track_llm_costs():
    """
    Runs every hour.
    Fetches conversation token usage from MongoDB and calculates costs.
    
    Claude API Pricing (as of 2026):
    - Input: $3 per million tokens
    - Output: $15 per million tokens
    """
    asyncio.run(run_track_llm_costs())

async def run_track_llm_costs():
    # Get hourly token usage from usage_tracking collection
    hourly_tokens = await get_hourly_token_usage()
    
    # Convert to INR (USD to INR rate: ~83)
    input_cost_inr = (hourly_tokens['input'] / 1_000_000) * 3 * 83
    output_cost_inr = (hourly_tokens['output'] / 1_000_000) * 15 * 83
    total_cost = input_cost_inr + output_cost_inr
    
    # Store cost metric
    await store_cost_metric(datetime.utcnow().date(), "llm_api", total_cost, hourly_tokens['total'])
```

**Cron Schedule:** `0 0 * * * *` (Every hour)

---

## 🎯 Currency Formatting Rules (CRITICAL)

**ALL amounts MUST use ₹ symbol, NOT "Rs" or "$"**

### 1. API Response Format
```python
# ALWAYS include both raw number and formatted display:
{
    "amount_inr": 999.00,           # Raw number for calculations
    "amount_display": "₹999.00"     # Formatted for UI display
}
```

### 2. Use the Currency Utility
```python
from app.utils.currency import format_inr, format_inr_compact

# Full format with decimals
amount_display = format_inr(999.00)  # "₹999.00"
amount_display = format_inr(1234.50) # "₹1,234.50"
amount_display = format_inr(250000)  # "₹2.5L" (lakhs)

# Compact format for dashboards
compact = format_inr_compact(999.00)    # "₹999"
compact = format_inr_compact(1500.00)   # "₹1.5K"
compact = format_inr_compact(250000.00) # "₹2.5L"
```

### 3. Response Model Example
```python
from pydantic import BaseModel, computed_field
from app.utils.currency import format_inr

class RevenueMetrics(BaseModel):
    mrr: float
    arr: float
    
    @computed_field
    @property
    def mrr_display(self) -> str:
        return format_inr(self.mrr)
    
    @computed_field
    @property
    def arr_display(self) -> str:
        return format_inr(self.arr)
```

### 4. Database Column Names
- ALWAYS use `_inr` suffix: `amount_inr`, `price_inr`, `fee_inr`, `total_inr`
- NEVER use `_usd`, `_dollar`, or generic `amount` without suffix

### 5. User-Facing Strings
```python
# ✅ CORRECT
"Trial activation fee: ₹1.00"
"Total amount: ₹999.00"
f"Invoice total: {format_inr(total)}"

# ❌ WRONG
"Trial activation fee: Rs 1.00"
"Total amount: $999.00"
"Invoice total: 999.00"
```

---

## ✅ Testing Requirements

### Unit Tests
```python
# test_analytics_revenue.py
async def test_calculate_daily_mrr():
    # Create 3 active subscriptions
    # Assert MRR calculation is correct
    # Verify stored in analytics_revenue table

# test_analytics_customers.py  
async def test_track_customer_metrics():
    # Create tenants with different statuses
    # Assert customer counts are accurate

# test_analytics_ltv.py
async def test_update_tenant_ltv():
    # Make 3 payments for a tenant
    # Assert LTV accumulates correctly
```

### Integration Tests
```python
async def test_analytics_dashboard_endpoint():
    # Call GET /analytics/dashboard
    # Assert all metrics present
    # Assert all amounts have _display fields with ₹ symbol
```

---

## 📦 Exit Criteria

- [ ] All 5 analytics tables created and indexed
- [ ] Daily metrics calculation job working
- [ ] LLM cost tracking job working
- [ ] LTV updates on every payment
- [ ] Dashboard endpoint returns all metrics
- [ ] Revenue chart endpoint working
- [ ] All amounts use ₹ symbol with `format_inr()`
- [ ] Test coverage ≥95% for analytics module
- [ ] No "Rs" or "$" anywhere in codebase

---

## 🚨 Important Notes

1. **Currency**: FerBak is India-only. ALL amounts MUST be in ₹ (INR)
2. **Privacy**: Analytics data is super-admin only (tenant isolation)
3. **Performance**: Use database aggregation for large datasets
4. **Caching**: Cache dashboard metrics for 1 hour
5. **Audit**: Log all analytics queries for compliance

---

**Timeline**: Add 2-3 days to Phase 3 estimate for this module.
**Priority**: Medium - Can be done in Phase 3 or deferred to Phase 6.
