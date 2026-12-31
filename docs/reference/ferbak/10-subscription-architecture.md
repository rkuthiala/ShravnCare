# Subscription Architecture

## Overview
FerBak operates as a SaaS platform where bakeries (tenants) subscribe to use the conversational AI order management system. This document specifies the complete subscription lifecycle, billing engine, usage tracking, and enforcement mechanisms.

---

## Table of Contents
1. [Subscription Plans](#subscription-plans)
2. [Trial System (Try & Buy)](#trial-system-try--buy)
3. [UPI Mandate Integration](#upi-mandate-integration)
4. [Subscription Lifecycle](#subscription-lifecycle)
5. [Usage Tracking & Credits](#usage-tracking--credits)
6. [Overage Handling](#overage-handling)
7. [Human Agents System](#human-agents-system)
8. [Billing Engine](#billing-engine)
9. [Payment Failure & Retry Logic](#payment-failure--retry-logic)
10. [Freeze & Grace Period](#freeze--grace-period)
11. [Database Schema](#database-schema)
12. [Background Jobs](#background-jobs)
13. [Security & Compliance](#security--compliance)

---

## 1. Subscription Plans

### Plan Tiers (Configurable)
All plan parameters are **stored in database** and can be modified by FerBak admins without code deployment.

| Parameter | Starter | Pro | Enterprise |
|-----------|---------|-----|------------|
| **Monthly Price** | ₹999 | ₹2,499 | ₹4,999 |
| **Conversation Credits** | 200/month | 500/month | Unlimited |
| **Catalog Items** | 50 items | 200 items | Unlimited |
| **Human Agents** | Baker + 1 staff | Baker + 3 staff | Baker + 10 staff |
| **Custom Branding** | ❌ No | ✅ Yes | ✅ Yes |
| **Priority Support** | ❌ No | ❌ No | ✅ Yes |

**Implementation Notes:**
- "1 agent" means **Baker + 1 additional staff** (2 total user accounts)
- "3 agents" means **Baker + 3 additional staff** (4 total user accounts)
- Trial duration, grace period, overage limits are also configurable per plan

### Plan Configuration Schema
```json
{
  "plan_id": "starter",
  "display_name": "Starter Plan",
  "monthly_price_inr": 999,
  "limits": {
    "conversations_per_month": 200,
    "catalog_items": 50,
    "additional_agents": 1,
    "custom_branding": false,
    "priority_support": false
  },
  "trial_config": {
    "enabled": true,
    "duration_days": 14,
    "trial_activation_fee_inr": 1.00
  },
  "overage_config": {
    "conversations": {
      "type": "soft_block",
      "grace_conversations": 5,
      "grace_days": 3,
      "overage_price_per_unit_inr": 5.00
    },
    "catalog_items": {
      "type": "hard_block",
      "grace_items": 0
    }
  },
  "billing_cycle": {
    "reminder_days_before": 3,
    "grace_period_days": 7,
    "auto_debit_day_of_month": 30
  }
}
```

---

## 2. Trial System (Try & Buy)

### Purpose
Allows bakeries to test the platform risk-free before committing to paid subscription.

### Key Rules
1. **System-Wide Toggle**: Trials can be enabled/disabled globally by FerBak admins via `system_config.try_and_buy_enabled`
2. **One Trial Per 365 Days**: A baker cannot activate another trial before 365 days from previous trial start date
3. **Tracking Method**: 
   - **Primary**: Track by GSTIN (mandatory during baker signup)
   - **Secondary**: Track by UPI VPA (bank account linked to UPI ID)
   - If same GSTIN attempts trial within 365 days → Block with message: "Trial already used. Next trial available on [date]"
4. **Trial Duration**: Configurable (default 14 days)

### Trial Activation Flow

#### Step 1: Baker Signup
```
Baker visits signup page:
1. Enters business details (bakery name, email, phone)
2. Enters GSTIN (mandatory - validates format: 22AAAAA0000A1Z5)
3. Selects plan: Starter (₹999/mo) | Pro (₹2,499/mo) | Enterprise (₹4,999/mo)
4. If Try & Buy enabled → sees "14-day trial for ₹1 (refunded within 1 hour)"
5. Clicks "Start Trial"
```

#### Step 2: Trial Eligibility Check
```python
# Backend validates:
1. Check if GSTIN has any trial in last 365 days
   SELECT trial_start_date FROM subscriptions 
   WHERE gstin = {baker_gstin} 
   AND trial_activated = true
   AND trial_start_date > NOW() - INTERVAL '365 days'

2. If found → Block:
   {
     "error": "Trial already used",
     "next_trial_available": "2027-03-15",
     "message": "You can start a new trial after 365 days"
   }

3. If not found → Proceed to UPI mandate setup
```

#### Step 3: UPI Mandate Creation (Trial)
Baker selected **Starter Plan (₹999/month)**, so mandate is created for full amount with ₹1 first transaction:

```
upi://mandate?pa=ferbak@axisbank&pn=FerBak&am=999.00&amrule=MAX&recur=MONTHLY&validitystart=11062026&validityend=11062027&tr=TXN{random}&tid=FERBAK{id}&purpose=14&is_first_txn_amount=1.00
```

**Key Parameters:**
- `am=999.00` → Full plan price (mandate authorization amount)
- `is_first_txn_amount=1.00` → Only ₹1 charged immediately (not ₹999)
- `recur=MONTHLY` → Recurring mandate
- `purpose=14` → Subscription payment (NPCI code)

**What Happens:**
1. Baker enters UPI PIN **once**
2. ₹1 is **deducted immediately** (trial activation fee)
3. **Mandate created** with UMN (Unique Mandate Number) for ₹999 recurring monthly
4. ₹1 is **refunded within 1 hour** (automated refund job)

#### Step 4: Trial Period (Day 1 - Day 14)
- Subscription status: `trial`
- Baker has **full access** to all plan features (Starter: 200 conversations, 50 catalog items, 1 agent)
- Usage is tracked but **not enforced** (no overage blocks during trial)
- System sends reminder on **Day 12**: "Trial ends in 2 days. No action needed - payment will be auto-debited."

#### Step 5: Trial-to-Paid Conversion (Day 15)
**Automatic conversion** - no manual action required:

```
Day 15 00:00 AM (midnight):
1. Background job triggers: check_trial_expirations()
2. Identifies subscriptions where trial_end_date = TODAY
3. For each expired trial:
   a. Trigger UPI auto-debit using stored UMN
   b. Amount: ₹999 (full Starter plan price)
   c. If payment succeeds:
      - Update subscription.status = 'active'
      - Set subscription.next_billing_date = Day 45 (30 days later)
      - Send invoice via Email + WhatsApp + Dashboard
   d. If payment fails:
      - Enter payment failure retry logic (see section 9)
```

**Critical Implementation Detail:**
The mandate was already authorized for ₹999 on signup day. On Day 15, we simply **execute the mandate** (not create a new one):

```python
# Backend API call to sponsor bank
POST /api/v1/mandate/execute
{
  "umn": "UMN123456789012345",  # Stored during trial activation
  "amount": "999.00",
  "reference_id": "SUB_LOTUS_TRIAL_TO_PAID_20260625"
}
```

---

## 3. UPI Mandate Integration

### UPI AutoPay Mandate Overview
UPI AutoPay allows **recurring payments** to be auto-debited from baker's bank account without manual UPI PIN entry each month.

### Key Concepts
- **Mandate**: Pre-authorization for recurring payments (like a standing instruction)
- **UMN (Unique Mandate Number)**: 16-17 digit identifier for the mandate (example: `UMN123456789012345`)
- **Mandate Status**: `PENDING` → `ACTIVE` → `PAUSED` → `REVOKED`
- **Execution Window**: Auto-debits happen during NPCI-designated off-peak hours (typically 2 AM - 6 AM)

### Mandate Creation (First Payment)
When baker signs up (trial or direct paid), generate mandate deep link:

```
upi://mandate?pa=ferbak@axisbank&pn=FerBak&am=999.00&amrule=MAX&recur=MONTHLY&validitystart=11062026&validityend=11062027&tr=TXN987654321&tid=BANKID12345&purpose=14&is_first_txn_amount=1.00
```

**Parameter Breakdown:**
- `pa` = Payee Address (FerBak's VPA)
- `pn` = Payee Name
- `am` = Mandate amount (plan price, NOT ₹1)
- `amrule=MAX` = Maximum amount that can be debited
- `recur=MONTHLY` = Frequency
- `validitystart` / `validityend` = Mandate validity (1 year)
- `tr` = Transaction reference (unique per baker)
- `purpose=14` = Subscription payment (NPCI code 14)
- `is_first_txn_amount` = First transaction amount (₹1 for trial, full amount for direct paid)

### Webhook Response (Mandate Activation)
After baker enters UPI PIN, sponsor bank sends webhook:

```json
{
  "merchant_id": "M_FERBAK_01",
  "transaction_status": "SUCCESS",
  "payment_details": {
    "amount_deducted": "1.00",
    "npci_txn_id": "NPCI9988776655",
    "transaction_timestamp": "2026-06-11T14:32:00Z"
  },
  "mandate_details": {
    "umn": "UMN123456789012345",
    "mandate_status": "ACTIVE",
    "validity_start": "2026-06-11",
    "validity_end": "2027-06-11",
    "max_amount": "999.00",
    "recurrence": "MONTHLY"
  },
  "customer_details": {
    "upi_vpa": "lotusbakery@paytm",
    "mobile_number": "+919876543210"
  }
}
```

**Critical Fields:**
- `umn` → Store this in `subscriptions.payment_details.umn` (encrypted)
- `mandate_status` → Must be `ACTIVE` for future auto-debits
- `upi_vpa` → Store for 365-day trial restriction tracking

### Mandate Execution (Recurring Payments)
On Day 30 (billing cycle), trigger auto-debit:

```python
# API call to sponsor bank
POST /api/v1/mandate/execute
{
  "umn": "UMN123456789012345",
  "amount": "999.00",
  "reference_id": "INV_LOTUS_JUN2026",
  "merchant_id": "M_FERBAK_01",
  "execution_date": "2026-07-09"  # Day 30 of subscription
}

# Webhook response (async, within 2-4 hours)
{
  "execution_status": "SUCCESS",
  "npci_txn_id": "NPCI1122334455",
  "amount_deducted": "999.00",
  "execution_timestamp": "2026-07-09T03:15:00Z"
}
```

### Mandate Pause/Revoke
If baker cancels subscription or payment fails repeatedly:

```python
# Pause mandate (can be resumed later)
POST /api/v1/mandate/pause
{
  "umn": "UMN123456789012345",
  "reason": "Customer requested cancellation"
}

# Revoke mandate (permanent, cannot be resumed)
POST /api/v1/mandate/revoke
{
  "umn": "UMN123456789012345",
  "reason": "Payment failed 4 times, entering freeze state"
}
```

### Security: UMN Encryption
**CRITICAL**: UMN is the "golden token" for auto-debiting baker's bank account.

**Storage Requirements:**
1. **Encrypt at rest**: Use AES-256-GCM encryption
2. **Encrypt in transit**: HTTPS only
3. **Access control**: Only billing service can decrypt UMN
4. **Audit logging**: Log every UMN access with timestamp, service, and action

```python
# Example encryption wrapper
from cryptography.fernet import Fernet

def encrypt_umn(umn: str) -> str:
    key = os.getenv("UMN_ENCRYPTION_KEY")  # 32-byte key from env
    f = Fernet(key)
    encrypted = f.encrypt(umn.encode())
    return encrypted.decode()

def decrypt_umn(encrypted_umn: str) -> str:
    key = os.getenv("UMN_ENCRYPTION_KEY")
    f = Fernet(key)
    decrypted = f.decrypt(encrypted_umn.encode())
    return decrypted.decode()
```

---

## 4. Subscription Lifecycle

### State Machine
```
┌─────────┐
│ pending │ → Baker signed up, mandate creation in progress
└────┬────┘
     │ (mandate activated)
     ↓
┌───────┐
│ trial │ → 14-day trial (full access, no enforcement)
└───┬───┘
    │ (Day 15: payment succeeds)
    ↓
┌────────┐
│ active │ → Paid subscription (usage tracking + enforcement)
└───┬────┘
    │ (Day 30: payment fails)
    ↓
┌────────────────┐
│ payment_failed │ → Grace period starts (7 days, with retries)
└───┬────────────┘
    │ (payment succeeds during grace)
    ↓
┌────────┐
│ active │ → Resume normal operation
└────────┘
    │ (grace period expires, all retries failed)
    ↓
┌────────┐
│ frozen │ → Read-only access, polite rejection for new conversations
└───┬────┘
    │ (baker pays manually)
    ↓
┌────────┐
│ active │ → Resume normal operation
└────────┘
    │ (baker cancels subscription)
    ↓
┌───────────┐
│ cancelled │ → Mandate paused, no further charges
└───────────┘
```

### State Transitions

#### 1. `pending` → `trial`
- **Trigger**: Webhook confirms mandate activation with `umn`
- **Actions**:
  - Store `umn` (encrypted)
  - Set `trial_start_date = TODAY`
  - Set `trial_end_date = TODAY + 14 days`
  - Set `status = 'trial'`
  - Schedule refund job for ₹1 (within 1 hour)
  - Send welcome email with trial details

#### 2. `trial` → `active`
- **Trigger**: Day 15 arrives, auto-debit succeeds
- **Actions**:
  - Execute mandate for full plan price
  - Set `status = 'active'`
  - Set `current_period_start = Day 15`
  - Set `current_period_end = Day 45` (30 days later)
  - Set `next_billing_date = Day 45`
  - Reset usage counters (`conversations_used = 0`)
  - Send invoice (Email + WhatsApp + Dashboard)

#### 3. `active` → `payment_failed`
- **Trigger**: Auto-debit fails on billing date (Day 30)
- **Actions**:
  - Set `status = 'payment_failed'`
  - Set `grace_period_start = TODAY`
  - Set `grace_period_end = TODAY + 7 days`
  - Send immediate alert (Email + WhatsApp + SMS): "Payment failed. We'll retry automatically every 48 hours. Or pay manually now: [dashboard link]"
  - Schedule retry job (Day 32, 34, 36)

#### 4. `payment_failed` → `active`
- **Trigger**: Payment succeeds (auto-retry or manual payment)
- **Actions**:
  - Set `status = 'active'`
  - Clear grace period fields
  - Cancel remaining auto-retry jobs
  - Set `next_billing_date = TODAY + 30 days`
  - Reset usage counters
  - Send success notification

#### 5. `payment_failed` → `frozen`
- **Trigger**: Grace period expires (7 days), all 4 payment attempts failed
- **Actions**:
  - Set `status = 'frozen'`
  - Revoke mandate (permanent)
  - Send final notification: "Subscription frozen. Pay manually to reactivate: [dashboard link]"
  - Switch to read-only mode (details below)

#### 6. `frozen` → `active`
- **Trigger**: Baker pays manually via dashboard
- **Actions**:
  - Create new UPI mandate (requires baker's UPI PIN again)
  - Set `status = 'active'`
  - Set `next_billing_date = TODAY + 30 days`
  - Reset usage counters
  - Send reactivation confirmation

#### 7. `active` → `cancelled`
- **Trigger**: Baker clicks "Cancel Subscription" in dashboard
- **Actions**:
  - Pause mandate (can be resumed if baker returns)
  - Set `status = 'cancelled'`
  - Set `cancelled_at = NOW()`
  - Set `access_until = current_period_end` (baker retains access until paid period ends)
  - Send cancellation confirmation with feedback form

---

## 5. Usage Tracking & Credits

### Conversation Credits

#### Definition
**1 conversation credit = 1 customer session** that ends when the **FIRST** of these conditions is met:
1. **24 hours elapse** from session start
2. **Business milestone reached**: Order placed (checkout) OR order explicitly cancelled

#### Examples

**Example 1: Quick Order (Credit Consumed)**
```
2:00 PM - Customer: "I want a chocolate cake"
2:05 PM - Bot: "What size?"
2:07 PM - Customer: "1kg"
2:10 PM - Bot: "Delivery?"
2:12 PM - Customer: "Tomorrow 5pm"
2:15 PM - Bot: "Order confirmed. Pay ₹500"
2:16 PM - Customer pays
→ Session ends at 2:16 PM (checkout milestone)
→ 1 credit consumed (16 minutes elapsed)
```

**Example 2: Long Research (Credit Consumed)**
```
Day 1, 10:00 AM - Customer: "Do you make red velvet cakes?"
Day 1, 10:05 AM - Bot: "Yes! ₹600/kg"
Day 1, 11:30 AM - Customer: "What about gluten-free?"
... (multiple back-and-forth messages)
Day 2, 9:00 AM - Customer: "I'll order later"
Day 2, 9:01 AM - Bot: "No problem!"
→ Session ends at Day 2, 10:00 AM (24-hour limit from first message)
→ 1 credit consumed (no order placed, but 24h elapsed)
```

**Example 3: Explicit Cancellation (Credit Consumed)**
```
3:00 PM - Customer: "I need a cake for tomorrow"
3:05 PM - Bot: "What flavor?"
3:10 PM - Customer: "Actually, cancel this. Found a local shop"
→ Session ends at 3:10 PM (cancel milestone)
→ 1 credit consumed (10 minutes elapsed)
```

**Example 4: Multiple Orders in 24h (Multiple Credits)**
```
10:00 AM - Customer: "Order 1kg chocolate cake"
10:05 AM - Order 1 confirmed
→ Session 1 ends, 1 credit consumed

2:00 PM - Same customer: "Order brownies"
2:05 PM - Order 2 confirmed
→ Session 2 ends, 1 credit consumed

Total: 2 credits consumed (2 separate checkouts)
```

#### Implementation: Session Tracking
```python
# MongoDB: sessions collection
{
  "_id": ObjectId("..."),
  "tenant_id": "lotus-bakery",
  "wa_id": "+919876543210",
  "session_start": "2026-06-11T10:00:00Z",
  "session_end": null,  # null = session active
  "messages": [
    {"role": "customer", "text": "I want cake", "timestamp": "2026-06-11T10:00:00Z"},
    {"role": "bot", "text": "What flavor?", "timestamp": "2026-06-11T10:00:30Z"}
  ],
  "milestone_reached": null,  # null | "checkout" | "cancel"
  "conversation_credit_consumed": false,
  "expires_at": "2026-06-12T10:00:00Z"  # 24h from start (TTL index)
}

# When session ends (checkout/cancel/24h expiry):
1. Set session.session_end = NOW()
2. Set session.milestone_reached = "checkout" | "cancel" | "expired"
3. Set session.conversation_credit_consumed = true
4. Increment subscriptions.usage_tracking.conversations_used += 1
5. Check if usage_tracking.conversations_used >= plan.limits.conversations_per_month
   → If yes, trigger overage handling (see section 6)
```

#### Usage Counter Reset
```python
# Background job: reset_monthly_usage_counters()
# Runs on Day 1 of each billing cycle (e.g., Day 45, Day 75, etc.)

for subscription in subscriptions.find({"status": "active"}):
    if subscription.next_billing_date == TODAY:
        subscription.usage_tracking = {
            "conversations_used": 0,
            "conversations_limit": subscription.plan.limits.conversations_per_month,
            "catalog_items_used": subscription.catalog_items.count(),
            "catalog_items_limit": subscription.plan.limits.catalog_items,
            "reset_at": NOW()
        }
        subscription.save()
```

### Catalog Item Tracking
- **Definition**: Each product in `catalog_items` collection counts toward limit
- **Tracking**: Real-time count on every create/delete operation
- **Enforcement**: Hard block (cannot add more items beyond limit)

```python
# When baker adds new catalog item:
current_count = catalog_items.count_documents({"tenant_id": "lotus-bakery"})
plan_limit = subscription.plan.limits.catalog_items

if current_count >= plan_limit:
    raise HTTPException(
        status_code=403,
        detail=f"Catalog limit reached ({plan_limit} items). Upgrade plan to add more."
    )
```

---

## 6. Overage Handling

### Two Enforcement Strategies

#### 1. Soft Block (Conversations)
- **Grace Buffer**: 5 conversations OR 3 days (whichever comes FIRST)
- **During Grace**: Conversations continue with warnings
- **After Grace**: Charge overage OR hard block (configurable)

#### 2. Hard Block (Catalog Items)
- **No Grace**: Cannot exceed limit
- **Action Required**: Delete items OR upgrade plan

### Soft Block: Conversation Overage

#### Scenario: Starter Plan (200 conversation limit)

**At Conversation #200 (100% of limit):**
```
1. System detects: usage_tracking.conversations_used = 200
2. Set overage_tracking.grace_start = NOW()
3. Set overage_tracking.grace_conversations_remaining = 5
4. Set overage_tracking.grace_end_date = NOW() + 3 days
5. Send alert to baker (Email + Dashboard):
   "⚠️ You've used all 200 conversations this month.
   You have 5 more conversations OR 3 days grace period.
   After that: ₹5 per conversation OR upgrade to Pro plan."
6. Allow conversation to proceed
```

**Conversations #201-205 (Grace Period):**
```
For each conversation:
1. Decrement grace_conversations_remaining
2. Show alert to baker in dashboard:
   "⚠️ Grace conversation X/5 used"
3. Allow conversation to proceed
```

**At Conversation #206 (Grace Exhausted by Count):**
```
1. Check: grace_conversations_remaining = 0
2. Action (configurable per plan):
   Option A: Charge overage (₹5 per conversation)
   Option B: Hard block until next billing cycle
   
If overage charging enabled:
   - Allow conversation
   - Add ₹5 to next invoice (overage_charges)
   - Send notification: "₹5 charged for conversation #206"
   
If hard block:
   - Reject new conversation
   - Show message to customer: "Baker is at capacity. Try again tomorrow."
   - Send alert to baker: "Conversation blocked. Upgrade plan or wait for reset on [date]."
```

**Grace Expiry by Time (3 Days):**
```
Scenario: Baker uses 2 conversations during 3-day grace period

Day 200: Hit 200 limit
Day 201: 1 conversation (grace 4/5 remaining)
Day 202: 1 conversation (grace 3/5 remaining)
Day 203: Grace period expires (3 days elapsed)

→ From Day 203 onward: Apply overage charge or hard block (even though 3 grace conversations unused)
```

**Whichever Comes First Logic:**
```python
def is_grace_period_active(subscription):
    grace_start = subscription.overage_tracking.grace_start
    grace_conversations_remaining = subscription.overage_tracking.grace_conversations_remaining
    grace_end_date = subscription.overage_tracking.grace_end_date
    
    # Check if 3 days expired
    if datetime.now() > grace_end_date:
        return False  # Grace expired by time
    
    # Check if 5 conversations exhausted
    if grace_conversations_remaining <= 0:
        return False  # Grace expired by count
    
    return True  # Grace still active
```

### Hard Block: Catalog Item Overage

**Scenario: Starter Plan (50 catalog items limit)**

```python
# When baker tries to add 51st item:

current_count = 50
plan_limit = 50

if current_count >= plan_limit:
    # HARD BLOCK - no grace period
    return {
        "error": "Catalog limit reached",
        "message": "You have 50/50 items. Delete an item or upgrade to Pro plan (200 items).",
        "current_count": 50,
        "plan_limit": 50,
        "upgrade_url": "/dashboard/billing/upgrade"
    }
```

### Overage Pricing (Configurable)
```json
{
  "plan_id": "starter",
  "overage_pricing": {
    "conversations": {
      "enabled": true,
      "price_per_unit_inr": 5.00,
      "max_overage_per_month": 50  # Cap at 50 extra conversations
    },
    "catalog_items": {
      "enabled": false  # Hard block, no overage allowed
    }
  }
}
```

---

## 7. Human Agents System

### Purpose
Allow bakery staff to:
1. Monitor ongoing conversations (read-only)
2. Take over conversations (escalation)
3. Manually create orders (offline orders, phone orders)
4. View analytics and reports

### Agent User Accounts

#### Account Types
1. **Baker (Owner)**: Full admin access
2. **Staff Agent**: Limited access based on role

#### Plan Limits Interpretation
- **Starter (1 agent)**: Baker + 1 staff account = **2 total accounts**
- **Pro (3 agents)**: Baker + 3 staff accounts = **4 total accounts**
- **Enterprise (10 agents)**: Baker + 10 staff accounts = **11 total accounts**

### Agent Role Permissions

```json
{
  "role": "owner",
  "permissions": {
    "conversations": ["read", "write", "escalate", "delete"],
    "orders": ["read", "write", "cancel", "refund"],
    "catalog": ["read", "write", "delete"],
    "billing": ["read", "write"],  # Can upgrade plan, view invoices
    "agents": ["read", "write", "delete"],  # Can add/remove staff
    "settings": ["read", "write"]  # Can change bakery settings
  }
}

{
  "role": "staff",
  "permissions": {
    "conversations": ["read", "escalate"],  # Can view and take over
    "orders": ["read", "write"],  # Can create/edit orders
    "catalog": ["read"],  # View-only
    "billing": ["read"],  # View invoices only
    "agents": [],  # No agent management
    "settings": ["read"]  # View settings only
  }
}
```

### Agent Authentication
```python
# Agents login via separate dashboard (not WhatsApp)

# JWT token structure for agent
{
  "tenant_id": "lotus-bakery",
  "user_id": "agent-456",
  "role": "staff",  # "owner" or "staff"
  "email": "staff@lotusbakery.com",
  "exp": 1234567890
}

# Enforce agent limit at account creation
def create_agent_account(tenant_id, email, role):
    subscription = subscriptions.find_one({"tenant_id": tenant_id})
    current_agent_count = agents.count_documents({"tenant_id": tenant_id, "role": "staff"})
    plan_limit = subscription.plan.limits.additional_agents
    
    if current_agent_count >= plan_limit:
        raise HTTPException(
            status_code=403,
            detail=f"Agent limit reached ({plan_limit} staff accounts). Upgrade plan to add more."
        )
    
    # Create account
    agent = {
        "tenant_id": tenant_id,
        "email": email,
        "role": role,
        "created_at": datetime.now(),
        "is_active": True
    }
    agents.insert_one(agent)
```

### Escalation Workflow

#### When Customer Requests Human Agent
```
Customer: "I want to talk to a person"
Bot: "Let me connect you to our team. Please wait..."

System Actions:
1. Set session.escalated_to_human = true
2. Send real-time notification to all active agents (WebSocket)
3. Display in dashboard: "New escalation from +919876543210"
4. First agent to click "Accept" gets assigned
5. Bot stops responding, agent types in dashboard
6. Agent messages appear in WhatsApp as "from bakery"
```

#### Dashboard Real-Time Notification
```javascript
// WebSocket message to all logged-in agents
{
  "type": "escalation_request",
  "conversation_id": "conv_123",
  "customer_phone": "+919876543210",
  "customer_name": "Priya Sharma",
  "last_message": "I want to talk to a person",
  "timestamp": "2026-06-11T14:30:00Z"
}
```

---

## 8. Billing Engine

### Billing Cycle Overview

**Example**: Baker signs up on June 11 (Day 1)

| Day | Date | Event | Action |
|-----|------|-------|--------|
| 1 | Jun 11 | Signup | ₹1 charged (trial), mandate created |
| 1 | Jun 11 | Refund | ₹1 refunded within 1 hour |
| 15 | Jun 25 | Trial ends | Auto-debit ₹999, trial → active |
| 27 | Jul 7 | Reminder | "Payment due in 3 days" |
| 30 | Jul 9 | Billing date | Auto-debit ₹999 for next month |
| 32 | Jul 11 | Retry 1 | If payment failed (48h after first attempt) |
| 34 | Jul 13 | Retry 2 | If retry 1 failed (48h after retry 1) |
| 36 | Jul 15 | Retry 3 | If retry 2 failed (48h after retry 2) |
| 38 | Jul 17 | Freeze | If retry 3 failed (7-day grace exhausted) |

### Invoice Generation

#### Invoice Structure
```json
{
  "invoice_id": "INV_LOTUS_JUL2026",
  "tenant_id": "lotus-bakery",
  "invoice_date": "2026-07-09",
  "billing_period": {
    "start": "2026-06-11",
    "end": "2026-07-09"
  },
  "line_items": [
    {
      "description": "Starter Plan (1 month)",
      "quantity": 1,
      "unit_price_inr": 999.00,
      "subtotal_inr": 999.00
    },
    {
      "description": "Overage: 12 conversations beyond 200 limit",
      "quantity": 12,
      "unit_price_inr": 5.00,
      "subtotal_inr": 60.00
    }
  ],
  "subtotal_inr": 1059.00,
  "gst_18_percent_inr": 190.62,
  "total_inr": 1249.62,
  "payment_status": "paid",
  "payment_method": "UPI AutoPay",
  "umn": "UMN123456789012345",
  "npci_txn_id": "NPCI1122334455",
  "gstin": "22AAAAA0000A1Z5",
  "baker_details": {
    "business_name": "Lotus Bakery",
    "email": "owner@lotusbakery.com",
    "phone": "+919876543210",
    "address": "123 MG Road, Bangalore, KA 560001"
  }
}
```

#### Invoice Delivery
**Multi-channel delivery** (all channels triggered simultaneously):
1. **Email**: PDF attachment + HTML view
2. **WhatsApp**: PDF via Cloudflare R2 link + summary text
3. **Dashboard**: View/download anytime under "Billing > Invoices"

```python
def send_invoice(invoice):
    # Generate PDF
    pdf_bytes = generate_invoice_pdf(invoice)
    
    # Upload to Cloudflare R2
    pdf_url = r2_client.upload(
        bucket="ferbak-invoices",
        key=f"{invoice.tenant_id}/{invoice.invoice_id}.pdf",
        body=pdf_bytes,
        expires=7776000  # 90 days
    )
    
    # Email
    send_email(
        to=invoice.baker_details.email,
        subject=f"Invoice {invoice.invoice_id} - FerBak",
        body=f"Your invoice for {invoice.billing_period.start} to {invoice.billing_period.end}",
        attachment=pdf_bytes
    )
    
    # WhatsApp
    send_whatsapp(
        to=invoice.baker_details.phone,
        message=f"📄 Invoice {invoice.invoice_id}\nAmount: ₹{invoice.total_inr}\nDownload: {pdf_url}"
    )
    
    # Dashboard (stored in MongoDB)
    invoices_collection.insert_one(invoice)
```

### GST Compliance

#### Requirements
1. **GSTIN Mandatory**: Collected during baker signup (format validation: `\d{2}[A-Z]{5}\d{4}[A-Z]{1}\d{1}[A-Z]{1}\d{1}`)
2. **18% GST**: Applied on all subscription fees and overage charges
3. **Invoice Fields**: Must include GSTIN, HSN/SAC code (998314 - Online information services)
4. **GSTR-1 Filing**: FerBak must file monthly GSTR-1 with all invoices

```python
def calculate_invoice_total(plan_price, overage_charges):
    subtotal = plan_price + overage_charges
    gst_rate = 0.18
    gst_amount = subtotal * gst_rate
    total = subtotal + gst_amount
    
    return {
        "subtotal_inr": subtotal,
        "gst_18_percent_inr": round(gst_amount, 2),
        "total_inr": round(total, 2)
    }
```

---

## 9. Payment Failure & Retry Logic

### NPCI Retry Regulations
- **Max Attempts**: 4 total (1 original + 3 retries) per billing cycle
- **Min Gap Between Retries**: 48 hours (NPCI regulation to prevent bank system overload)
- **Total Retry Window**: 8 days maximum (48h × 3 retries = 6 days + 2-day buffer)

### Retry Timeline (Example)

**Day 30 (July 9)**: First Attempt Fails
```
03:00 AM - Auto-debit triggered via UMN
03:15 AM - Webhook received: "FAILED" (reason: Insufficient funds)

Immediate Actions:
1. Set subscription.status = 'payment_failed'
2. Set grace_period_start = July 9
3. Set grace_period_end = July 16 (7 days)
4. Schedule retry_1 = July 11 (48h later)
5. Send notification (Email + WhatsApp + SMS):
   "⚠️ Payment Failed: ₹1,249.62
   Reason: Insufficient funds
   We'll retry automatically on July 11.
   Or pay manually now: [dashboard link]"
```

**Day 32 (July 11)**: Retry 1 Fails
```
03:00 AM - Auto-retry 1 triggered
03:15 AM - Webhook: "FAILED" (reason: Insufficient funds)

Actions:
1. Schedule retry_2 = July 13 (48h later)
2. Send notification:
   "⚠️ Payment Retry 1 Failed
   We'll retry on July 13.
   Grace period ends July 16.
   Pay manually: [dashboard link]"
```

**Day 34 (July 13)**: Retry 2 Fails
```
03:00 AM - Auto-retry 2 triggered
03:15 AM - Webhook: "FAILED" (reason: Insufficient funds)

Actions:
1. Schedule retry_3 = July 15 (48h later) [FINAL RETRY]
2. Send urgent notification:
   "🚨 Payment Retry 2 Failed
   FINAL RETRY on July 15.
   After July 16: Subscription will be frozen.
   Pay manually: [dashboard link]"
```

**Day 36 (July 15)**: Retry 3 Fails (Final)
```
03:00 AM - Auto-retry 3 triggered (FINAL NPCI-allowed retry)
03:15 AM - Webhook: "FAILED" (reason: Insufficient funds)

Actions:
1. No more auto-retries allowed (NPCI cap reached)
2. Send critical notification:
   "🚨 FINAL RETRY FAILED
   Grace period ends July 16.
   Pay manually NOW to avoid freeze: [dashboard link]"
```

**Day 38 (July 17)**: Grace Period Expired → Freeze
```
00:00 AM - Background job: check_grace_period_expirations()

Actions:
1. Set subscription.status = 'frozen'
2. Revoke UPI mandate (permanent)
3. Send freeze notification:
   "❌ Subscription Frozen
   Your account is now read-only.
   Pending orders will be fulfilled.
   New conversations blocked.
   Pay manually to reactivate: [dashboard link]"
4. Switch to frozen mode (see section 10)
```

### Manual Payment During Grace Period

#### Scenario: Baker Pays Manually on July 10

```
July 9 - First attempt fails
July 10 - Baker clicks "Pay Now" in dashboard
  → New UPI intent generated (one-time, not mandate)
  → Baker enters UPI PIN
  → Payment succeeds (₹1,249.62)

System Actions:
1. Cancel retry_1, retry_2, retry_3 jobs (prevent double-debit)
2. Set subscription.status = 'active'
3. Set next_billing_date = August 9 (30 days later)
4. Clear grace_period_start and grace_period_end
5. Generate invoice and send (Email + WhatsApp + Dashboard)
6. Send success notification:
   "✅ Payment Received
   Your subscription is active.
   Next billing: August 9, 2026"
```

**Critical Implementation: Prevent Double-Debit**
```python
# When manual payment succeeds
def handle_manual_payment_success(subscription_id, payment_details):
    subscription = subscriptions.find_one({"_id": subscription_id})
    
    # CRITICAL: Cancel all scheduled auto-retries
    cancel_job(f"retry_1_{subscription_id}")
    cancel_job(f"retry_2_{subscription_id}")
    cancel_job(f"retry_3_{subscription_id}")
    
    # Update subscription
    subscription.status = 'active'
    subscription.grace_period_start = None
    subscription.grace_period_end = None
    subscription.next_billing_date = datetime.now() + timedelta(days=30)
    subscription.save()
    
    # Generate invoice
    create_invoice(subscription, payment_details)
```

### Hybrid Approach: Auto-Retry + Manual Payment

**Best Practice**: Run both systems simultaneously
1. **Auto-retries** handle 60-70% of temporary failures (baker topped up account between retries)
2. **Manual payment link** handles urgent cases (baker pays immediately after alert)
3. **Smart cancellation** prevents double-debit if manual payment succeeds

---

## 10. Freeze & Grace Period

### Grace Period (7 Days)

**Purpose**: Give baker time to resolve payment issues without service disruption

**Rules During Grace Period**:
- ✅ **Conversations continue**: No blocks on customer interactions
- ✅ **Dashboard access**: Full access to all features
- ✅ **Agent accounts**: All staff can login and work
- ⚠️ **Alerts**: Banner in dashboard: "Payment overdue. Grace period ends [date]. Pay now"
- ⚠️ **Email reminders**: Daily reminder with payment link

### Freeze State (After Grace Exhausted)

**Purpose**: Politely block new business while fulfilling existing commitments

#### What's Blocked
1. **New Conversations**: Customer gets polite rejection
2. **New Catalog Items**: Cannot add products
3. **New Agent Accounts**: Cannot add staff

#### What's Allowed (Read-Only)
1. **Fulfill Pending Orders**: If customer already paid, deliver the cake (ethical requirement)
2. **View Dashboard**: Baker can see orders, conversations, analytics (read-only)
3. **Manual Payment**: Baker can pay and reactivate anytime

#### Customer Experience in Frozen State

**Scenario**: Customer messages bakery whose subscription is frozen

```
Customer: "I want to order a cake"

Bot Response (Polite Rejection):
"Hi! 👋
We're currently unable to take new orders.
Please contact the bakery directly:
📞 +919876543210
Sorry for the inconvenience!"
```

**Implementation**:
```python
# Check subscription status before processing message
def handle_incoming_message(wa_id, message_text):
    tenant = get_tenant_from_wa_id(wa_id)
    subscription = subscriptions.find_one({"tenant_id": tenant.id})
    
    if subscription.status == 'frozen':
        # Check if this is an existing pending order
        pending_order = orders.find_one({
            "tenant_id": tenant.id,
            "customer_wa_id": wa_id,
            "status": {"$in": ["pending", "confirmed", "in_progress"]}
        })
        
        if pending_order:
            # Allow conversation for pending order fulfillment
            process_message_with_llm(wa_id, message_text)
        else:
            # Polite rejection for new conversations
            send_whatsapp_message(
                to=wa_id,
                message=(
                    "Hi! 👋\n"
                    "We're currently unable to take new orders.\n"
                    f"Please contact the bakery directly:\n"
                    f"📞 {tenant.phone}\n"
                    "Sorry for the inconvenience!"
                )
            )
            return  # Do not consume conversation credit
    
    # Normal flow if subscription is active
    process_message_with_llm(wa_id, message_text)
```

#### Baker Dashboard Experience in Frozen State

**Dashboard Banner**:
```
🚨 Subscription Frozen
Your account is currently frozen due to payment failure.
New orders are blocked, but pending orders will be fulfilled.
[Pay Now to Reactivate] [View Invoices]
```

**Navigation Restrictions**:
- ✅ View Orders (read-only)
- ✅ View Conversations (read-only)
- ✅ View Analytics (read-only)
- ✅ Billing Page (to make payment)
- ❌ Add Catalog Items (disabled)
- ❌ Add Staff Accounts (disabled)
- ❌ Edit Bakery Settings (disabled)

---

## 11. Database Schema

### PostgreSQL Tables

#### `subscriptions` Table
```sql
CREATE TABLE subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(50) UNIQUE NOT NULL,
    plan_id VARCHAR(50) NOT NULL,  -- 'starter' | 'pro' | 'enterprise'
    status VARCHAR(20) NOT NULL,  -- 'pending' | 'trial' | 'active' | 'payment_failed' | 'frozen' | 'cancelled'
    
    -- Trial tracking
    trial_activated BOOLEAN DEFAULT false,
    trial_start_date DATE,
    trial_end_date DATE,
    trial_used_at TIMESTAMP,  -- For 365-day restriction
    
    -- Billing cycle
    current_period_start DATE NOT NULL,
    current_period_end DATE NOT NULL,
    next_billing_date DATE NOT NULL,
    
    -- Grace period
    grace_period_start DATE,
    grace_period_end DATE,
    
    -- Payment details (UMN is encrypted)
    payment_details JSONB NOT NULL DEFAULT '{}',
    /*
    {
      "umn": "encrypted_umn_here",  -- AES-256-GCM encrypted
      "upi_vpa": "lotusbakery@paytm",
      "mandate_status": "ACTIVE",
      "last_payment_attempt": "2026-07-09T03:15:00Z",
      "retry_count": 2
    }
    */
    
    -- GSTIN (for 365-day trial restriction + GST compliance)
    gstin VARCHAR(15) NOT NULL,
    
    -- Overage tracking
    overage_tracking JSONB DEFAULT '{}',
    /*
    {
      "grace_start": "2026-07-15T10:00:00Z",
      "grace_conversations_remaining": 3,
      "grace_end_date": "2026-07-18",
      "overage_charges_inr": 25.00
    }
    */
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    cancelled_at TIMESTAMP,
    access_until DATE,  -- When cancelled, baker retains access until this date
    
    -- Foreign key
    CONSTRAINT fk_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

-- Indexes
CREATE INDEX idx_subscriptions_tenant_id ON subscriptions(tenant_id);
CREATE INDEX idx_subscriptions_status ON subscriptions(status);
CREATE INDEX idx_subscriptions_next_billing_date ON subscriptions(next_billing_date);
CREATE INDEX idx_subscriptions_gstin ON subscriptions(gstin);  -- For trial restriction check
```

#### `subscription_plans` Table (Configurable Plans)
```sql
CREATE TABLE subscription_plans (
    id VARCHAR(50) PRIMARY KEY,  -- 'starter' | 'pro' | 'enterprise'
    display_name VARCHAR(100) NOT NULL,
    monthly_price_inr DECIMAL(10, 2) NOT NULL,
    
    -- Plan limits
    limits JSONB NOT NULL,
    /*
    {
      "conversations_per_month": 200,
      "catalog_items": 50,
      "additional_agents": 1,
      "custom_branding": false,
      "priority_support": false
    }
    */
    
    -- Trial config
    trial_config JSONB NOT NULL,
    /*
    {
      "enabled": true,
      "duration_days": 14,
      "trial_activation_fee_inr": 1.00
    }
    */
    
    -- Overage config
    overage_config JSONB NOT NULL,
    /*
    {
      "conversations": {
        "type": "soft_block",
        "grace_conversations": 5,
        "grace_days": 3,
        "overage_price_per_unit_inr": 5.00,
        "max_overage_per_month": 50
      },
      "catalog_items": {
        "type": "hard_block"
      }
    }
    */
    
    -- Billing cycle config
    billing_cycle JSONB NOT NULL,
    /*
    {
      "reminder_days_before": 3,
      "grace_period_days": 7,
      "auto_debit_day_of_month": 30
    }
    */
    
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Insert default plans
INSERT INTO subscription_plans (id, display_name, monthly_price_inr, limits, trial_config, overage_config, billing_cycle) VALUES
('starter', 'Starter Plan', 999.00, 
 '{"conversations_per_month": 200, "catalog_items": 50, "additional_agents": 1, "custom_branding": false, "priority_support": false}',
 '{"enabled": true, "duration_days": 14, "trial_activation_fee_inr": 1.00}',
 '{"conversations": {"type": "soft_block", "grace_conversations": 5, "grace_days": 3, "overage_price_per_unit_inr": 5.00}, "catalog_items": {"type": "hard_block"}}',
 '{"reminder_days_before": 3, "grace_period_days": 7, "auto_debit_day_of_month": 30}');
```

#### `invoices` Table
```sql
CREATE TABLE invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_id VARCHAR(50) UNIQUE NOT NULL,  -- 'INV_LOTUS_JUL2026'
    tenant_id VARCHAR(50) NOT NULL,
    invoice_date DATE NOT NULL,
    
    -- Billing period
    billing_period_start DATE NOT NULL,
    billing_period_end DATE NOT NULL,
    
    -- Line items
    line_items JSONB NOT NULL,
    /*
    [
      {
        "description": "Starter Plan (1 month)",
        "quantity": 1,
        "unit_price_inr": 999.00,
        "subtotal_inr": 999.00
      },
      {
        "description": "Overage: 12 conversations",
        "quantity": 12,
        "unit_price_inr": 5.00,
        "subtotal_inr": 60.00
      }
    ]
    */
    
    -- Amounts
    subtotal_inr DECIMAL(10, 2) NOT NULL,
    gst_18_percent_inr DECIMAL(10, 2) NOT NULL,
    total_inr DECIMAL(10, 2) NOT NULL,
    
    -- Payment
    payment_status VARCHAR(20) NOT NULL,  -- 'paid' | 'pending' | 'failed'
    payment_method VARCHAR(50),  -- 'UPI AutoPay' | 'Manual UPI'
    npci_txn_id VARCHAR(50),
    paid_at TIMESTAMP,
    
    -- GST compliance
    gstin VARCHAR(15) NOT NULL,
    
    -- PDF storage
    pdf_url TEXT,  -- Cloudflare R2 URL
    
    created_at TIMESTAMP DEFAULT NOW(),
    
    CONSTRAINT fk_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

CREATE INDEX idx_invoices_tenant_id ON invoices(tenant_id);
CREATE INDEX idx_invoices_invoice_date ON invoices(invoice_date);
CREATE INDEX idx_invoices_payment_status ON invoices(payment_status);
```

#### `agents` Table (Human Agents)
```sql
CREATE TABLE agents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(50) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,  -- bcrypt hash
    role VARCHAR(20) NOT NULL,  -- 'owner' | 'staff'
    
    -- Profile
    full_name VARCHAR(100),
    phone VARCHAR(20),
    
    -- Permissions
    permissions JSONB NOT NULL,
    /*
    {
      "conversations": ["read", "escalate"],
      "orders": ["read", "write"],
      "catalog": ["read"],
      "billing": ["read"],
      "agents": [],
      "settings": ["read"]
    }
    */
    
    is_active BOOLEAN DEFAULT true,
    last_login_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    
    CONSTRAINT fk_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

CREATE INDEX idx_agents_tenant_id ON agents(tenant_id);
CREATE INDEX idx_agents_email ON agents(email);
```

### MongoDB Collections

#### `sessions` Collection
```javascript
{
  "_id": ObjectId("..."),
  "tenant_id": "lotus-bakery",
  "wa_id": "+919876543210",
  "session_start": ISODate("2026-06-11T10:00:00Z"),
  "session_end": null,  // null = active, set when session closes
  
  // Messages
  "messages": [
    {
      "role": "customer",
      "text": "I want a chocolate cake",
      "timestamp": ISODate("2026-06-11T10:00:00Z")
    },
    {
      "role": "bot",
      "text": "What size would you like?",
      "timestamp": ISODate("2026-06-11T10:00:30Z"),
      "llm_model": "claude-sonnet-4-5",
      "tokens_used": 150
    }
  ],
  
  // Session status
  "milestone_reached": null,  // null | "checkout" | "cancel" | "expired"
  "conversation_credit_consumed": false,
  "escalated_to_human": false,
  "assigned_agent_id": null,  // UUID if escalated
  
  // Expiry (24h TTL)
  "expires_at": ISODate("2026-06-12T10:00:00Z")
}

// Indexes
db.sessions.createIndex({ "tenant_id": 1, "wa_id": 1 });
db.sessions.createIndex({ "expires_at": 1 }, { expireAfterSeconds: 0 });  // TTL index
db.sessions.createIndex({ "tenant_id": 1, "session_end": 1 });
```

#### `usage_tracking` Collection
```javascript
{
  "_id": ObjectId("..."),
  "tenant_id": "lotus-bakery",
  "billing_period": {
    "start": ISODate("2026-06-11"),
    "end": ISODate("2026-07-11")
  },
  
  // Conversation usage
  "conversations": {
    "used": 187,
    "limit": 200,
    "percentage": 93.5,
    "reset_at": ISODate("2026-07-11T00:00:00Z")
  },
  
  // Catalog usage
  "catalog_items": {
    "used": 42,
    "limit": 50,
    "percentage": 84.0
  },
  
  // Daily breakdown
  "daily_usage": [
    {
      "date": ISODate("2026-06-11"),
      "conversations": 8,
      "new_catalog_items": 12
    },
    {
      "date": ISODate("2026-06-12"),
      "conversations": 15,
      "new_catalog_items": 3
    }
  ],
  
  "updated_at": ISODate("2026-06-25T18:30:00Z")
}

// Indexes
db.usage_tracking.createIndex({ "tenant_id": 1 });
db.usage_tracking.createIndex({ "billing_period.start": 1, "billing_period.end": 1 });
```

---

## 12. Background Jobs

### Job Scheduler
Use **Celery** with **Redis** as message broker.

```python
# celery_app.py
from celery import Celery
from celery.schedules import crontab

celery_app = Celery('ferbak', broker='redis://localhost:6379/0')

celery_app.conf.beat_schedule = {
    'check-trial-expirations': {
        'task': 'tasks.check_trial_expirations',
        'schedule': crontab(hour=0, minute=0),  # Daily at midnight
    },
    'trigger-billing-reminders': {
        'task': 'tasks.trigger_billing_reminders',
        'schedule': crontab(hour=9, minute=0),  # Daily at 9 AM
    },
    'trigger-auto-debits': {
        'task': 'tasks.trigger_auto_debits',
        'schedule': crontab(hour=3, minute=0),  # Daily at 3 AM
    },
    'check-grace-period-expirations': {
        'task': 'tasks.check_grace_period_expirations',
        'schedule': crontab(hour=1, minute=0),  # Daily at 1 AM
    },
    'reset-monthly-usage-counters': {
        'task': 'tasks.reset_monthly_usage_counters',
        'schedule': crontab(hour=0, minute=5),  # Daily at 12:05 AM
    },
}
```

### Job Definitions

#### 1. `check_trial_expirations()`
```python
@celery_app.task
def check_trial_expirations():
    """
    Runs daily at midnight.
    Finds subscriptions where trial_end_date = TODAY.
    Triggers auto-debit for full plan price.
    """
    today = datetime.now().date()
    expired_trials = subscriptions.find({
        "status": "trial",
        "trial_end_date": today
    })
    
    for sub in expired_trials:
        try:
            # Execute mandate for full plan price
            result = sponsor_bank_api.execute_mandate(
                umn=decrypt_umn(sub.payment_details['umn']),
                amount=sub.plan.monthly_price_inr,
                reference_id=f"TRIAL_TO_PAID_{sub.tenant_id}_{today}"
            )
            
            if result['status'] == 'SUCCESS':
                # Update subscription to active
                sub.status = 'active'
                sub.current_period_start = today
                sub.current_period_end = today + timedelta(days=30)
                sub.next_billing_date = today + timedelta(days=30)
                sub.save()
                
                # Generate invoice
                create_invoice(sub, result)
                
                # Send notifications
                send_email(sub.tenant.email, "Trial converted to paid subscription")
            else:
                # Payment failed, enter retry logic
                initiate_payment_retry_flow(sub)
        
        except Exception as e:
            logger.error(f"Trial expiration failed for {sub.tenant_id}: {e}")
```

#### 2. `trigger_billing_reminders()`
```python
@celery_app.task
def trigger_billing_reminders():
    """
    Runs daily at 9 AM.
    Sends reminders 3 days before billing date (Day 27).
    """
    today = datetime.now().date()
    reminder_date = today + timedelta(days=3)
    
    upcoming_billings = subscriptions.find({
        "status": "active",
        "next_billing_date": reminder_date
    })
    
    for sub in upcoming_billings:
        send_email(
            to=sub.tenant.email,
            subject=f"Payment Reminder - ₹{sub.plan.monthly_price_inr} due on {reminder_date}",
            body=f"Your next payment of ₹{sub.plan.monthly_price_inr} will be auto-debited on {reminder_date}. No action needed."
        )
        
        send_whatsapp(
            to=sub.tenant.phone,
            message=f"💳 Reminder: ₹{sub.plan.monthly_price_inr} will be auto-debited on {reminder_date}."
        )
```

#### 3. `trigger_auto_debits()`
```python
@celery_app.task
def trigger_auto_debits():
    """
    Runs daily at 3 AM (NPCI off-peak window).
    Executes auto-debits for subscriptions where next_billing_date = TODAY.
    """
    today = datetime.now().date()
    due_subscriptions = subscriptions.find({
        "status": "active",
        "next_billing_date": today
    })
    
    for sub in due_subscriptions:
        try:
            result = sponsor_bank_api.execute_mandate(
                umn=decrypt_umn(sub.payment_details['umn']),
                amount=calculate_total_with_overage(sub),
                reference_id=f"BILLING_{sub.tenant_id}_{today}"
            )
            
            if result['status'] == 'SUCCESS':
                # Payment successful
                sub.next_billing_date = today + timedelta(days=30)
                sub.current_period_start = today
                sub.current_period_end = today + timedelta(days=30)
                sub.save()
                
                # Reset usage counters
                reset_usage_counters(sub)
                
                # Generate invoice
                create_invoice(sub, result)
            else:
                # Payment failed, initiate retry flow
                initiate_payment_retry_flow(sub)
        
        except Exception as e:
            logger.error(f"Auto-debit failed for {sub.tenant_id}: {e}")
```

#### 4. `check_grace_period_expirations()`
```python
@celery_app.task
def check_grace_period_expirations():
    """
    Runs daily at 1 AM.
    Finds subscriptions where grace_period_end = TODAY.
    Freezes subscription if payment still failed.
    """
    today = datetime.now().date()
    expired_grace_periods = subscriptions.find({
        "status": "payment_failed",
        "grace_period_end": today
    })
    
    for sub in expired_grace_periods:
        # Freeze subscription
        sub.status = 'frozen'
        sub.save()
        
        # Revoke mandate
        sponsor_bank_api.revoke_mandate(
            umn=decrypt_umn(sub.payment_details['umn']),
            reason="Grace period expired, all payment retries failed"
        )
        
        # Send freeze notification
        send_email(
            to=sub.tenant.email,
            subject="Subscription Frozen - Payment Required",
            body=f"Your subscription is now frozen. Pay manually to reactivate: {DASHBOARD_URL}/billing/pay"
        )
```

#### 5. `reset_monthly_usage_counters()`
```python
@celery_app.task
def reset_monthly_usage_counters():
    """
    Runs daily at 12:05 AM.
    Resets usage counters for subscriptions starting new billing cycle today.
    """
    today = datetime.now().date()
    new_billing_cycles = subscriptions.find({
        "status": "active",
        "current_period_start": today
    })
    
    for sub in new_billing_cycles:
        # Reset conversation credits
        usage_tracking.update_one(
            {"tenant_id": sub.tenant_id},
            {
                "$set": {
                    "conversations.used": 0,
                    "conversations.percentage": 0.0,
                    "conversations.reset_at": today,
                    "overage_tracking": {}
                }
            }
        )
        
        logger.info(f"Reset usage counters for {sub.tenant_id}")
```

#### 6. `refund_trial_activation_fee()`
```python
@celery_app.task
def refund_trial_activation_fee(subscription_id):
    """
    Triggered 1 hour after trial activation.
    Refunds ₹1 trial activation fee.
    """
    sub = subscriptions.find_one({"_id": subscription_id})
    
    try:
        result = sponsor_bank_api.initiate_refund(
            original_txn_id=sub.payment_details['trial_txn_id'],
            amount=1.00,
            reason="Trial activation fee refund"
        )
        
        if result['status'] == 'SUCCESS':
            logger.info(f"Refunded ₹1 to {sub.tenant_id}")
            
            # Send notification
            send_whatsapp(
                to=sub.tenant.phone,
                message="✅ ₹1 trial fee refunded. Enjoy your 14-day trial!"
            )
        else:
            logger.error(f"Refund failed for {sub.tenant_id}: {result['message']}")
    
    except Exception as e:
        logger.error(f"Refund exception for {sub.tenant_id}: {e}")
```

---

## 13. Security & Compliance

### PCI-DSS Compliance (Payment Data)
1. **Never store CVV/PIN**: UPI PIN never reaches backend (processed by NPCI)
2. **UMN encryption**: AES-256-GCM encryption at rest
3. **TLS 1.3**: All API communication over HTTPS
4. **Audit logging**: Log every UMN access

### Data Retention
1. **Active subscriptions**: Unlimited retention
2. **Cancelled subscriptions**: 7 years (GST compliance)
3. **Invoices**: 7 years (tax audit requirement)
4. **Sessions**: 7 years (conversation history for disputes)
5. **Payment logs**: 7 years (financial audit)

### GDPR Compliance (Data Deletion)
If baker requests account deletion:
1. Anonymize personal data (name, email, phone → "DELETED_USER_123")
2. Retain financial records (invoices, payments) for 7 years (legal requirement)
3. Delete conversation data (can be requested via right to erasure)

### Rate Limiting
1. **API endpoints**: 100 requests/minute per tenant
2. **WhatsApp messages**: 10 messages/minute per customer (prevent spam)
3. **Failed login attempts**: 5 attempts → 15-minute lockout

### Secret Management
```python
# Environment variables (NEVER commit to git)
SECRET_KEY=                  # FastAPI JWT secret
UMN_ENCRYPTION_KEY=         # 32-byte AES-256 key
SPONSOR_BANK_API_KEY=       # Sponsor bank authentication
SPONSOR_BANK_WEBHOOK_SECRET= # Webhook signature verification
```

### Webhook Signature Verification
```python
def verify_webhook_signature(payload: bytes, signature: str) -> bool:
    """
    Verify that webhook came from sponsor bank.
    Prevents replay attacks and unauthorized access.
    """
    secret = os.getenv("SPONSOR_BANK_WEBHOOK_SECRET")
    computed_signature = hmac.new(
        secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(computed_signature, signature)
```

---

## Implementation Phases

This subscription architecture will be built in **Phase 2b** of the FerBak roadmap.

**Phase 2a (Core Backend)** should implement:
- Database connections
- Authentication framework
- Basic CRUD APIs

**Phase 2b (Subscriptions)** will implement:
- All subscription logic documented here
- UPI mandate integration (mocked initially, real integration before launch)
- Billing engine
- Background jobs
- Invoice generation

**Before Production Launch**:
- Replace mock sponsor bank with real integration (Razorpay UPI AutoPay or direct bank partner)
- Load test payment retry logic (simulate 1000+ failed payments)
- Security audit (penetration testing on UMN encryption, webhook verification)
- NPCI certification (required for UPI AutoPay)

---

## Summary

This document provides complete specifications for FerBak's subscription system:
- ✅ 3-tier configurable plans
- ✅ Try & Buy trial system (14 days, ₹1 activation fee)
- ✅ UPI mandate integration for auto-debit
- ✅ Conversation credit tracking (hybrid 24h/milestone model)
- ✅ Overage handling (soft block for conversations, hard block for catalog)
- ✅ Human agents system (configurable staff accounts)
- ✅ Billing engine (auto-debit + manual payment hybrid)
- ✅ Payment retry logic (4 attempts over 8 days, NPCI-compliant)
- ✅ Grace period & freeze states (polite rejection for customers)
- ✅ Complete database schema (PostgreSQL + MongoDB)
- ✅ Background jobs (Celery + Redis)
- ✅ Security & compliance (UMN encryption, GST invoicing, audit logging)

**All ambiguities resolved. Ready for Phase 2b implementation.** 🚀
