# Payment Flows

## Overview
FerBak handles **3 distinct payment flows** with different payers, payees, methods, and purposes. This document maps all payment scenarios to prevent confusion during implementation.

---

## Table of Contents
1. [Flow 1: FerBak → Baker (Subscription Fees)](#flow-1-ferbak--baker-subscription-fees)
2. [Flow 2: Customer → Baker (UPI QR Code - Primary)](#flow-2-customer--baker-upi-qr-code---primary)
3. [Flow 3: Customer → Baker (Razorpay Gateway - Optional)](#flow-3-customer--baker-razorpay-gateway---optional)
4. [Payment Method Comparison](#payment-method-comparison)
5. [Technical Implementation](#technical-implementation)

---

## Flow 1: FerBak → Baker (Subscription Fees)

### Purpose
Bakery pays FerBak monthly subscription fee to use the platform.

### Payment Details
- **Payer**: Baker (bakery owner)
- **Payee**: FerBak (SaaS platform)
- **Amount**: ₹999 (Starter) | ₹2,499 (Pro) | ₹4,999 (Enterprise) per month
- **Frequency**: Monthly recurring (auto-debit)
- **Method**: UPI AutoPay Mandate
- **Fees**: 0% (UPI AutoPay is free for recurring payments)
- **Invoice**: FerBak generates invoice for baker (18% GST applied)

### Payment Lifecycle

#### Step 1: Trial Signup (₹1 Charged)
```
Baker Action:
1. Visit ferbak.com/signup
2. Enter bakery details + GSTIN
3. Select plan: Starter (₹999/month)
4. Click "Start 14-Day Trial"

System Action:
1. Generate UPI mandate deep link:
   upi://mandate?pa=ferbak@axisbank&pn=FerBak&am=999.00&recur=MONTHLY&validitystart=11062026&validityend=11062027&purpose=14&is_first_txn_amount=1.00

2. Baker scans QR or clicks link
3. Baker enters UPI PIN (one time)
4. ₹1 deducted immediately (trial activation fee)
5. Mandate created with UMN (Unique Mandate Number)

Backend Webhook:
{
  "transaction_status": "SUCCESS",
  "payment_details": {
    "amount_deducted": "1.00",
    "npci_txn_id": "NPCI9988776655"
  },
  "mandate_details": {
    "umn": "UMN123456789012345",  # Store this (encrypted)
    "mandate_status": "ACTIVE",
    "max_amount": "999.00"
  }
}

System Action:
1. Store UMN (encrypted) in subscriptions table
2. Set subscription.status = 'trial'
3. Set trial_end_date = TODAY + 14 days
4. Schedule refund job for ₹1 (within 1 hour)
5. Send welcome email
```

#### Step 2: ₹1 Refund (Within 1 Hour)
```
Background Job: refund_trial_activation_fee()

API Call to Sponsor Bank:
POST /api/v1/refund
{
  "original_txn_id": "NPCI9988776655",
  "amount": "1.00",
  "reason": "Trial activation fee refund"
}

Response:
{
  "status": "SUCCESS",
  "refund_txn_id": "REFUND123456",
  "refund_timestamp": "2026-06-11T15:30:00Z"
}

Notification to Baker:
WhatsApp: "✅ ₹1 trial fee refunded. Enjoy your 14-day trial!"
```

#### Step 3: Trial-to-Paid Conversion (Day 15)
```
Background Job: check_trial_expirations() (runs daily at midnight)

Finds: subscriptions where trial_end_date = TODAY

API Call to Sponsor Bank:
POST /api/v1/mandate/execute
{
  "umn": "UMN123456789012345",
  "amount": "999.00",
  "reference_id": "INV_LOTUS_JUN2026"
}

Webhook Response (async, 2-4 hours later):
{
  "execution_status": "SUCCESS",
  "npci_txn_id": "NPCI2233445566",
  "amount_deducted": "999.00",
  "execution_timestamp": "2026-06-25T03:15:00Z"
}

System Action:
1. Set subscription.status = 'active'
2. Set next_billing_date = TODAY + 30 days
3. Reset usage_tracking.conversations_used = 0
4. Generate invoice (₹999 + 18% GST = ₹1,178.82)
5. Send invoice via Email + WhatsApp + Dashboard
```

#### Step 4: Monthly Auto-Debit (Day 30, 60, 90...)
```
Background Job: trigger_auto_debits() (runs daily at 3 AM)

Finds: subscriptions where next_billing_date = TODAY

API Call to Sponsor Bank:
POST /api/v1/mandate/execute
{
  "umn": "UMN123456789012345",
  "amount": "999.00",  # + overage charges if any
  "reference_id": "INV_LOTUS_JUL2026"
}

If Payment Succeeds:
1. Set next_billing_date = TODAY + 30 days
2. Reset usage counters
3. Generate invoice
4. Send notification: "✅ Payment successful. Next billing: [date]"

If Payment Fails:
1. Set subscription.status = 'payment_failed'
2. Set grace_period_start = TODAY
3. Set grace_period_end = TODAY + 7 days
4. Schedule retry jobs (Day 32, 34, 36)
5. Send alert: "⚠️ Payment failed. We'll retry automatically. Or pay manually: [dashboard link]"
```

#### Step 5: Payment Failure Retry Flow (NPCI-Compliant)
```
Day 30 (Jul 9): Attempt 1 fails
→ Schedule retry_1 = Jul 11 (48h later)
→ Send alert: "Payment failed. Auto-retry on Jul 11."

Day 32 (Jul 11): Retry 1 fails
→ Schedule retry_2 = Jul 13 (48h later)
→ Send alert: "Retry 1 failed. Next retry Jul 13."

Day 34 (Jul 13): Retry 2 fails
→ Schedule retry_3 = Jul 15 (48h later, FINAL RETRY)
→ Send urgent alert: "Retry 2 failed. FINAL retry Jul 15. Grace ends Jul 16."

Day 36 (Jul 15): Retry 3 fails (4th attempt total, NPCI cap)
→ No more auto-retries allowed
→ Send critical alert: "Final retry failed. Pay manually NOW: [link]"

Day 38 (Jul 17): Grace period expires
→ Set subscription.status = 'frozen'
→ Revoke mandate
→ Send freeze notification: "Subscription frozen. Pay manually to reactivate."
```

#### Step 6: Manual Payment (During Grace or After Freeze)
```
Baker clicks "Pay Now" in dashboard

System generates one-time UPI intent:
upi://pay?pa=ferbak@axisbank&pn=FerBak&am=999.00&tr=MANUAL_LOTUS_JUL2026&tid=FERBAK123

Baker enters UPI PIN

Webhook Response:
{
  "transaction_status": "SUCCESS",
  "amount_deducted": "999.00",
  "npci_txn_id": "NPCI3344556677"
}

System Action:
1. Cancel all scheduled retry jobs (prevent double-debit)
2. Set subscription.status = 'active'
3. Clear grace period fields
4. Set next_billing_date = TODAY + 30 days
5. Generate invoice
6. Send success notification: "✅ Payment received. Subscription reactivated."

If baker was frozen:
7. Create NEW mandate (requires UPI PIN again)
8. Resume full access
```

### Invoice Example (Flow 1: FerBak → Baker)
```
---------------------------------------------
INVOICE: INV_LOTUS_JUL2026
Invoice Date: July 9, 2026
Billing Period: June 11 - July 9, 2026
---------------------------------------------
From: FerBak Technologies Pvt Ltd
      GSTIN: 29AAAAA1234B1Z5
      HSN/SAC: 998314 (Online information services)

To:   Lotus Bakery
      GSTIN: 22AAAAA0000A1Z5
      Email: owner@lotusbakery.com
      Phone: +919876543210
---------------------------------------------
Description                     Amount (₹)
---------------------------------------------
Starter Plan (1 month)             999.00
Overage: 12 conversations           60.00
                          ----------------
Subtotal                         1,059.00
GST @ 18%                          190.62
                          ----------------
TOTAL                            1,249.62
---------------------------------------------
Payment Method: UPI AutoPay
UMN: UMN123456789012345
NPCI Txn ID: NPCI1122334455
Payment Status: PAID
---------------------------------------------
```

---

## Flow 2: Customer → Baker (UPI QR Code - Primary)

### Purpose
Customer pays baker for cake order. **This is the PRIMARY payment method** (0% fees).

### Payment Details
- **Payer**: Customer (end user ordering cake)
- **Payee**: Baker (bakery receiving payment)
- **Amount**: Order total (e.g., ₹500 for 1kg chocolate cake)
- **Frequency**: One-time per order
- **Method**: Direct UPI QR code (static or dynamic)
- **Fees**: 0% (UPI P2P transfers are free)
- **Verification**: Manual (baker uploads screenshot, system verifies)
- **FerBak's Role**: Generate QR, facilitate verification, no money touches FerBak

### Payment Lifecycle

#### Step 1: Order Confirmation
```
Customer WhatsApp Conversation:
Customer: "I want 1kg chocolate cake"
Bot: "What delivery date?"
Customer: "Tomorrow 5pm"
Bot: "Order confirmed! Total: ₹500
      Pay via UPI QR code 👇"

System Action:
1. Create order in database (status = 'pending_payment')
2. Generate dynamic UPI QR code OR use baker's static QR
3. Send QR image via WhatsApp
4. Include payment instructions
```

#### Step 2: QR Code Generation (Dynamic)
```python
# Generate dynamic UPI QR with order details
def generate_upi_qr(order):
    # UPI intent with order reference
    upi_string = (
        f"upi://pay?"
        f"pa={baker.upi_vpa}&"  # Example: lotusbakery@paytm
        f"pn={baker.business_name}&"
        f"am={order.total_amount}&"
        f"tr={order.order_ref}&"  # Order reference (e.g., ORD_LOTUS_20260611_001)
        f"tn=Order {order.order_ref}"
    )
    
    # Generate QR code image
    qr_image = qrcode.make(upi_string)
    
    # Upload to Cloudflare R2
    qr_url = r2_client.upload(
        bucket="ferbak-qr-codes",
        key=f"{baker.tenant_id}/{order.order_ref}.png",
        body=qr_image.tobytes(),
        expires=86400  # 24 hours
    )
    
    return qr_url

# OR use baker's static QR (configured in settings)
def get_static_qr(baker):
    return baker.settings.static_upi_qr_url
```

#### Step 3: Customer Pays & Takes Screenshot
```
Customer Action:
1. Opens any UPI app (Google Pay, PhonePe, Paytm, BHIM)
2. Scans QR code from WhatsApp
3. Confirms payment (₹500)
4. Takes screenshot of success page
5. Uploads screenshot to WhatsApp chat

WhatsApp Message:
Customer: [Screenshot attached]
Bot: "Verifying payment... Please wait."
```

#### Step 4: Screenshot Verification (Automated)
```python
# Use OCR + pattern matching to verify payment screenshot
def verify_payment_screenshot(image_bytes, order):
    # Option 1: Claude Vision API (multimodal LLM)
    claude_response = anthropic_client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=500,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": base64.b64encode(image_bytes).decode()
                    }
                },
                {
                    "type": "text",
                    "text": (
                        f"Is this a valid UPI payment screenshot?\n"
                        f"Expected amount: ₹{order.total_amount}\n"
                        f"Expected payee: {order.baker.business_name} or {order.baker.upi_vpa}\n"
                        f"Extract: amount, payee name, transaction ID, status.\n"
                        f"Return JSON: {{\"valid\": true/false, \"amount\": \"500.00\", \"txn_id\": \"123456\", \"reason\": \"...\"}}"
                    )
                }
            ]
        }]
    )
    
    extracted_data = json.loads(claude_response.content[0].text)
    
    if extracted_data['valid'] and float(extracted_data['amount']) == order.total_amount:
        # Payment verified
        order.status = 'confirmed'
        order.payment_verified_at = datetime.now()
        order.payment_txn_id = extracted_data['txn_id']
        order.save()
        
        return {
            "verified": True,
            "message": "✅ Payment verified! Your order is confirmed."
        }
    else:
        # Payment not verified
        return {
            "verified": False,
            "message": f"❌ Payment verification failed. {extracted_data['reason']}. Please contact bakery."
        }
```

#### Step 5: Fallback - Manual Verification
```
If automated verification fails or customer doesn't upload screenshot:

System Action:
1. Send notification to baker dashboard (real-time alert)
2. Baker views screenshot manually
3. Baker clicks "Verify Payment" or "Reject"

Dashboard Notification:
"🔔 New order awaiting payment verification
Order: ORD_LOTUS_20260611_001
Amount: ₹500
Customer: Priya Sharma (+919876543210)
Screenshot: [View Image]
[✅ Verify Payment] [❌ Reject]"

Baker clicks "Verify Payment":
1. Order status → 'confirmed'
2. Customer receives WhatsApp: "✅ Payment verified by bakery. Order confirmed!"
```

#### Step 6: Order Fulfillment
```
Once payment verified:
1. Order status = 'confirmed'
2. Customer receives order confirmation WhatsApp
3. Baker dashboard shows order in "Pending Fulfillment" queue
4. Baker prepares cake
5. Baker marks order as "Ready for Delivery"
6. Delivery happens
7. Baker marks order as "Completed"
```

### Cost Comparison: UPI QR vs Razorpay

**Scenario**: 100 orders/month, average ₹500 per order

| Method | Transaction Fee | Monthly Cost | Annual Cost |
|--------|-----------------|--------------|-------------|
| **UPI QR (Primary)** | 0% | ₹0 | ₹0 |
| **Razorpay** | 2% | ₹1,000 | ₹12,000 |

**Savings with UPI QR**: ₹12,000/year (100% savings on payment processing)

**Why UPI QR is Primary:**
- ✅ Zero fees (UPI P2P is free)
- ✅ Instant settlement (money goes directly to baker's bank)
- ✅ No middleman (Razorpay/Stripe not involved)
- ✅ Familiar to all Indian customers (Google Pay, PhonePe ubiquitous)
- ✅ No PCI-DSS compliance burden (customer never enters card/UPI PIN on our platform)

---

## Flow 3: Customer → Baker (Razorpay Gateway - Optional)

### Purpose
**Optional backup** payment method for customers who:
1. Cannot use UPI (rare, but possible for international customers)
2. Prefer card payment (credit/debit card EMI)
3. Want instant automated verification (no screenshot upload)

### Payment Details
- **Payer**: Customer (end user ordering cake)
- **Payee**: Baker (bakery receiving payment)
- **Amount**: Order total (e.g., ₹500 for 1kg chocolate cake)
- **Frequency**: One-time per order
- **Method**: Razorpay Payment Gateway (UPI, cards, net banking, wallets)
- **Fees**: 2% (charged to baker, deducted from settlement)
- **Verification**: Automatic (Razorpay webhook confirms payment)
- **Settlement**: T+1 to T+3 days (Razorpay transfers to baker's bank account)
- **FerBak's Role**: Facilitate payment link, no money touches FerBak (goes directly baker's Razorpay account → baker's bank)

### Payment Lifecycle

#### Step 1: Order Confirmation (Razorpay Option)
```
Customer WhatsApp Conversation:
Customer: "I want 1kg chocolate cake"
Bot: "What delivery date?"
Customer: "Tomorrow 5pm"
Bot: "Order confirmed! Total: ₹500

      💳 Payment Options:
      1️⃣ UPI QR Code (No fees) 👈 Recommended
      2️⃣ Pay Online (2% fee, ₹10 extra)
      
      Reply: '1' for UPI QR | '2' for online payment"

Customer: "2"

Bot: "Opening payment page... 🔗 [Razorpay Payment Link]"
```

#### Step 2: Razorpay Payment Link Generation
```python
# Generate Razorpay payment link
def create_razorpay_payment_link(order):
    razorpay_client = razorpay.Client(
        auth=(baker.razorpay_key_id, baker.razorpay_key_secret)  # Baker's Razorpay account
    )
    
    # Calculate amount with 2% convenience fee
    subtotal = order.total_amount  # ₹500
    razorpay_fee = subtotal * 0.02  # ₹10
    total = subtotal + razorpay_fee  # ₹510
    
    payment_link = razorpay_client.payment_link.create({
        "amount": int(total * 100),  # Razorpay uses paise (₹510 = 51000 paise)
        "currency": "INR",
        "accept_partial": False,
        "description": f"Order {order.order_ref} - {baker.business_name}",
        "customer": {
            "name": order.customer_name,
            "contact": order.customer_phone,
        },
        "notify": {
            "sms": False,
            "email": False,
            "whatsapp": False  # We'll send via our WhatsApp
        },
        "reminder_enable": False,
        "callback_url": f"{BACKEND_URL}/api/v1/payments/razorpay/callback",
        "callback_method": "get",
        "reference_id": order.order_ref
    })
    
    return payment_link['short_url']  # Example: https://rzp.io/i/abc123
```

#### Step 3: Customer Pays via Razorpay
```
Customer Action:
1. Clicks payment link in WhatsApp
2. Razorpay payment page opens
3. Customer selects payment method:
   - UPI (via Razorpay, not direct)
   - Credit/Debit Card
   - Net Banking
   - Wallets (Paytm, PhonePe Money)
4. Completes payment
5. Razorpay shows success page

Customer is redirected to:
https://ferbak.com/payment-success?order_ref=ORD_LOTUS_20260611_001
```

#### Step 4: Razorpay Webhook (Instant Verification)
```python
# Razorpay webhook endpoint
@app.post("/api/v1/payments/razorpay/webhook")
async def razorpay_webhook(request: Request):
    payload = await request.body()
    signature = request.headers.get("X-Razorpay-Signature")
    
    # Verify webhook signature (prevent fake webhooks)
    razorpay_client.utility.verify_webhook_signature(
        payload,
        signature,
        baker.razorpay_webhook_secret
    )
    
    event = await request.json()
    
    if event['event'] == 'payment_link.paid':
        payment_link_id = event['payload']['payment_link']['entity']['id']
        payment_id = event['payload']['payment']['entity']['id']
        order_ref = event['payload']['payment_link']['entity']['reference_id']
        
        # Update order
        order = orders.find_one({"order_ref": order_ref})
        order.status = 'confirmed'
        order.payment_method = 'razorpay'
        order.payment_verified_at = datetime.now()
        order.razorpay_payment_id = payment_id
        order.save()
        
        # Send WhatsApp confirmation
        send_whatsapp(
            to=order.customer_phone,
            message=f"✅ Payment received! Order {order.order_ref} confirmed. Delivery: {order.delivery_date}"
        )
        
        return {"status": "ok"}
```

#### Step 5: Settlement (T+1 to T+3 Days)
```
Razorpay Settlement Timeline:
Day 0: Customer pays ₹510 (₹500 order + ₹10 fee)
Day 1-3: Razorpay processes settlement

Razorpay transfers to baker's bank account:
₹500 (order amount)
- ₹10 (2% Razorpay fee)
= ₹490 net received by baker

Note: ₹10 convenience fee charged to customer covers ₹10 Razorpay fee,
      so baker receives full ₹500 order value - ₹10 fee = ₹490 net.

Razorpay Settlement Dashboard shows:
Order: ORD_LOTUS_20260611_001
Gross: ₹510
Fee: ₹10.20 (2% of ₹510)
Tax on fee: ₹0 (GST on payment gateway fee)
Net: ₹499.80 (transferred to baker's bank)
```

### When to Show Razorpay Option

**Default Strategy**: Always show UPI QR first, Razorpay as secondary option

```python
def generate_payment_options_message(order):
    upi_qr_url = generate_upi_qr(order)
    razorpay_link = create_razorpay_payment_link(order)
    
    message = (
        f"💰 Total: ₹{order.total_amount}\n\n"
        f"1️⃣ UPI QR Code (Recommended)\n"
        f"   • No extra fees\n"
        f"   • Instant transfer to bakery\n"
        f"   📸 Scan & upload screenshot\n\n"
        f"2️⃣ Pay Online\n"
        f"   • ₹{order.total_amount * 0.02:.0f} convenience fee (2%)\n"
        f"   • Credit/Debit Cards, UPI, Net Banking\n"
        f"   • Auto-verified\n\n"
        f"Reply:\n"
        f"'1' for UPI QR | '2' for Online Payment"
    )
    
    return message
```

**Configuration**: Baker can disable Razorpay entirely in dashboard settings
```json
{
  "tenant_id": "lotus-bakery",
  "payment_settings": {
    "upi_qr_enabled": true,
    "razorpay_enabled": false,  # Baker disabled Razorpay (wants 0% fees only)
    "upi_vpa": "lotusbakery@paytm",
    "static_qr_url": "https://r2.ferbak.com/lotus/static-qr.png"
  }
}
```

---

## Payment Method Comparison

### Feature Comparison

| Feature | Flow 1: FerBak → Baker | Flow 2: UPI QR (Primary) | Flow 3: Razorpay (Optional) |
|---------|------------------------|--------------------------|------------------------------|
| **Purpose** | Subscription fees | Customer orders (primary) | Customer orders (backup) |
| **Payer** | Baker | Customer | Customer |
| **Payee** | FerBak | Baker | Baker |
| **Transaction Fee** | 0% (UPI AutoPay free) | 0% (UPI P2P free) | 2% (Razorpay fee) |
| **Verification** | Automatic (webhook) | Manual (screenshot OCR) | Automatic (webhook) |
| **Settlement** | Instant (to FerBak) | Instant (to baker) | T+1 to T+3 (to baker) |
| **Recurring** | Yes (monthly mandate) | No (one-time) | No (one-time) |
| **FerBak's Cut** | 100% (subscription revenue) | 0% (money goes directly to baker) | 0% (money goes directly to baker) |
| **Implementation Complexity** | High (mandate integration) | Medium (OCR verification) | Low (Razorpay SDK) |

### Cost Analysis for Baker (100 Orders/Month)

**Scenario 1: 100% UPI QR**
```
Orders: 100
Average: ₹500/order
Gross Revenue: ₹50,000
Payment Fees: ₹0
Net Revenue: ₹50,000
```

**Scenario 2: 100% Razorpay**
```
Orders: 100
Average: ₹500/order
Gross Revenue: ₹50,000
Payment Fees: ₹1,000 (2% × ₹50,000)
Net Revenue: ₹49,000
```

**Scenario 3: 80% UPI QR + 20% Razorpay (Realistic)**
```
UPI QR Orders: 80 × ₹500 = ₹40,000 (0% fee = ₹0)
Razorpay Orders: 20 × ₹500 = ₹10,000 (2% fee = ₹200)
Gross Revenue: ₹50,000
Payment Fees: ₹200
Net Revenue: ₹49,800

Annual Savings vs 100% Razorpay: ₹9,600
```

**Why This Matters**: Small bakeries operate on thin margins (15-25% profit). Saving ₹9,600/year on payment fees = ~20 extra cakes sold for free.

---

## Technical Implementation

### Payment Flow State Machine

```mermaid
stateDiagram-v2
    [*] --> OrderCreated: Customer places order
    OrderCreated --> AwaitingPayment: Show payment options
    
    AwaitingPayment --> UPIQRGenerated: Customer selects UPI QR
    AwaitingPayment --> RazorpayLinkGenerated: Customer selects Razorpay
    
    UPIQRGenerated --> ScreenshotUploaded: Customer uploads screenshot
    ScreenshotUploaded --> VerifyingPayment: OCR + Claude Vision
    VerifyingPayment --> PaymentVerified: Automated verification success
    VerifyingPayment --> ManualVerificationPending: Automated verification failed
    ManualVerificationPending --> PaymentVerified: Baker manually verifies
    ManualVerificationPending --> PaymentRejected: Baker rejects
    
    RazorpayLinkGenerated --> RazorpayProcessing: Customer pays on Razorpay
    RazorpayProcessing --> PaymentVerified: Webhook confirms payment
    RazorpayProcessing --> PaymentFailed: Payment declined
    
    PaymentVerified --> OrderConfirmed: Order ready for fulfillment
    PaymentRejected --> AwaitingPayment: Request payment again
    PaymentFailed --> AwaitingPayment: Request payment again
    
    OrderConfirmed --> [*]: Order completed
```

### Database Schema (Orders Table)

```sql
CREATE TABLE orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(50) NOT NULL,
    order_ref VARCHAR(50) UNIQUE NOT NULL,  -- ORD_LOTUS_20260611_001
    
    -- Customer details
    customer_wa_id VARCHAR(20) NOT NULL,
    customer_name VARCHAR(100),
    
    -- Order details
    items JSONB NOT NULL,
    subtotal_inr DECIMAL(10, 2) NOT NULL,
    tax_inr DECIMAL(10, 2) DEFAULT 0,
    total_amount_inr DECIMAL(10, 2) NOT NULL,
    
    -- Payment details
    payment_method VARCHAR(20),  -- 'upi_qr' | 'razorpay' | null
    payment_status VARCHAR(20) DEFAULT 'pending',  -- 'pending' | 'verified' | 'failed'
    payment_verified_at TIMESTAMP,
    payment_screenshot_url TEXT,  -- Cloudflare R2 URL
    payment_txn_id VARCHAR(100),  -- UPI txn ID or Razorpay payment ID
    razorpay_payment_id VARCHAR(50),
    razorpay_order_id VARCHAR(50),
    
    -- Order status
    status VARCHAR(20) DEFAULT 'pending_payment',
    -- 'pending_payment' | 'awaiting_verification' | 'confirmed' | 'in_progress' | 'ready' | 'completed' | 'cancelled'
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    confirmed_at TIMESTAMP,
    delivery_date TIMESTAMP,
    completed_at TIMESTAMP,
    
    CONSTRAINT fk_tenant FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE
);

CREATE INDEX idx_orders_tenant_id ON orders(tenant_id);
CREATE INDEX idx_orders_customer_wa_id ON orders(customer_wa_id);
CREATE INDEX idx_orders_payment_status ON orders(payment_status);
CREATE INDEX idx_orders_status ON orders(status);
```

### API Endpoints

#### 1. Generate UPI QR Code
```python
@app.post("/api/v1/orders/{order_id}/payment/upi-qr")
async def generate_upi_qr(order_id: str, tenant: Tenant = Depends(get_current_tenant)):
    order = orders_service.get_order(order_id, tenant.id)
    
    if order.payment_status == 'verified':
        raise HTTPException(status_code=400, detail="Order already paid")
    
    # Generate dynamic UPI QR
    upi_string = (
        f"upi://pay?"
        f"pa={tenant.upi_vpa}&"
        f"pn={tenant.business_name}&"
        f"am={order.total_amount_inr}&"
        f"tr={order.order_ref}&"
        f"tn=Order {order.order_ref}"
    )
    
    qr_image = qrcode.make(upi_string)
    qr_bytes = BytesIO()
    qr_image.save(qr_bytes, format='PNG')
    
    # Upload to R2
    qr_url = r2_client.upload(
        bucket="ferbak-qr-codes",
        key=f"{tenant.id}/{order.order_ref}.png",
        body=qr_bytes.getvalue(),
        content_type="image/png",
        expires=86400
    )
    
    # Update order
    order.payment_method = 'upi_qr'
    order.status = 'awaiting_verification'
    order.save()
    
    return {
        "qr_url": qr_url,
        "upi_string": upi_string,
        "instructions": "Scan QR with any UPI app, pay, and upload screenshot"
    }
```

#### 2. Verify Payment Screenshot
```python
@app.post("/api/v1/orders/{order_id}/payment/verify-screenshot")
async def verify_payment_screenshot(
    order_id: str,
    screenshot: UploadFile,
    tenant: Tenant = Depends(get_current_tenant)
):
    order = orders_service.get_order(order_id, tenant.id)
    
    # Upload screenshot to R2
    screenshot_bytes = await screenshot.read()
    screenshot_url = r2_client.upload(
        bucket="ferbak-payment-screenshots",
        key=f"{tenant.id}/{order.order_ref}.png",
        body=screenshot_bytes,
        content_type="image/png"
    )
    
    # Verify using Claude Vision
    verification_result = await verify_with_claude_vision(
        screenshot_bytes,
        expected_amount=order.total_amount_inr,
        expected_payee=tenant.business_name
    )
    
    if verification_result['verified']:
        order.payment_status = 'verified'
        order.payment_verified_at = datetime.now()
        order.payment_txn_id = verification_result.get('txn_id')
        order.payment_screenshot_url = screenshot_url
        order.status = 'confirmed'
        order.confirmed_at = datetime.now()
        order.save()
        
        # Send confirmation to customer
        await send_whatsapp_notification(
            to=order.customer_wa_id,
            message=f"✅ Payment verified! Order {order.order_ref} confirmed."
        )
        
        return {
            "verified": True,
            "message": "Payment verified successfully",
            "order_status": "confirmed"
        }
    else:
        # Send to manual verification queue
        order.status = 'awaiting_manual_verification'
        order.payment_screenshot_url = screenshot_url
        order.save()
        
        # Notify baker
        await notify_baker_dashboard(
            tenant_id=tenant.id,
            message=f"Order {order.order_ref} needs manual payment verification"
        )
        
        return {
            "verified": False,
            "message": "Automated verification failed. Baker will verify manually.",
            "reason": verification_result.get('reason')
        }
```

#### 3. Create Razorpay Payment Link
```python
@app.post("/api/v1/orders/{order_id}/payment/razorpay")
async def create_razorpay_payment_link(
    order_id: str,
    tenant: Tenant = Depends(get_current_tenant)
):
    order = orders_service.get_order(order_id, tenant.id)
    
    if not tenant.razorpay_enabled:
        raise HTTPException(status_code=400, detail="Razorpay not enabled for this bakery")
    
    # Calculate amount with 2% convenience fee
    subtotal = order.total_amount_inr
    convenience_fee = subtotal * 0.02
    total = subtotal + convenience_fee
    
    # Create Razorpay payment link
    razorpay_client = razorpay.Client(
        auth=(tenant.razorpay_key_id, tenant.razorpay_key_secret)
    )
    
    payment_link = razorpay_client.payment_link.create({
        "amount": int(total * 100),
        "currency": "INR",
        "description": f"Order {order.order_ref}",
        "customer": {
            "name": order.customer_name,
            "contact": order.customer_wa_id,
        },
        "reference_id": order.order_ref,
        "callback_url": f"{BACKEND_URL}/api/v1/payments/razorpay/callback",
    })
    
    # Update order
    order.payment_method = 'razorpay'
    order.razorpay_order_id = payment_link['id']
    order.status = 'awaiting_payment'
    order.save()
    
    return {
        "payment_link": payment_link['short_url'],
        "amount": total,
        "convenience_fee": convenience_fee,
        "expires_at": payment_link['expire_by']
    }
```

#### 4. Razorpay Webhook Handler
```python
@app.post("/api/v1/payments/razorpay/webhook")
async def razorpay_webhook(request: Request):
    payload = await request.body()
    signature = request.headers.get("X-Razorpay-Signature")
    
    # Verify signature
    razorpay.utility.verify_webhook_signature(
        payload.decode(),
        signature,
        RAZORPAY_WEBHOOK_SECRET
    )
    
    event = await request.json()
    
    if event['event'] == 'payment_link.paid':
        order_ref = event['payload']['payment_link']['entity']['reference_id']
        payment_id = event['payload']['payment']['entity']['id']
        
        order = orders_service.get_order_by_ref(order_ref)
        
        order.payment_status = 'verified'
        order.payment_verified_at = datetime.now()
        order.razorpay_payment_id = payment_id
        order.status = 'confirmed'
        order.confirmed_at = datetime.now()
        order.save()
        
        # Notify customer
        await send_whatsapp_notification(
            to=order.customer_wa_id,
            message=f"✅ Payment received! Order {order.order_ref} confirmed."
        )
        
    return {"status": "ok"}
```

---

## Summary

FerBak handles **3 distinct payment flows**:

### Flow 1: FerBak → Baker (Subscription)
- **Purpose**: Baker pays for platform access
- **Method**: UPI AutoPay mandate (recurring)
- **Fees**: 0%
- **Amount**: ₹999 - ₹4,999/month
- **Who gets money**: FerBak

### Flow 2: Customer → Baker (UPI QR - Primary)
- **Purpose**: Customer pays for cake order
- **Method**: Direct UPI QR code
- **Fees**: 0%
- **Verification**: Screenshot OCR + manual fallback
- **Who gets money**: Baker (directly)

### Flow 3: Customer → Baker (Razorpay - Optional)
- **Purpose**: Customer pays for cake order (backup method)
- **Method**: Razorpay Payment Gateway
- **Fees**: 2% (₹10 on ₹500 order)
- **Verification**: Automatic webhook
- **Who gets money**: Baker (via Razorpay settlement)

**Key Insight**: FerBak is NOT a marketplace. Money flows directly from customer to baker. FerBak only earns from subscription fees (Flow 1). This simplifies compliance, avoids escrow requirements, and reduces transaction costs for bakers.

**Implementation Priority**:
1. Phase 2b: Flow 1 (UPI mandate for subscriptions) - CRITICAL for business model
2. Phase 3: Flow 2 (UPI QR for customer orders) - PRIMARY payment method
3. Phase 4: Flow 3 (Razorpay for customer orders) - OPTIONAL fallback

---

**All payment flows documented. Ready for Phase 2b implementation.** 🚀
