# FerBak Payment Architecture

## Overview
FerBak uses a **dual payment strategy** optimized for Indian customers:

1. **PRIMARY**: Direct UPI QR Code (lowest fees, instant, most popular)
2. **SECONDARY**: Razorpay Gateway (cards, wallets, net banking, international)

---

## Payment Flow Decision Tree

```
Order Confirmed (₹800)
    ↓
┌─────────────────────────────────────┐
│ Show BOTH payment options:          │
│                                     │
│ 1. ⭐ Pay via UPI (Recommended)    │
│    [QR Code Image]                  │
│    Scan & pay from any UPI app     │
│                                     │
│ 2. Other Methods (Cards/Wallets)   │
│    [Razorpay Payment Link]          │
└─────────────────────────────────────┘
    ↓
Customer Chooses
    ↓
┌─────────────┬─────────────────────┐
│             │                     │
│  UPI QR     │   Razorpay Link     │
│  (80%)      │   (20%)             │
│             │                     │
↓             ↓                     ↓
Scan QR       Click Link           Razorpay
Pay in        Choose method        Checkout
GPay/PhonePe  (Card/Wallet)        Page
    ↓             ↓                     ↓
Upload        Razorpay             Payment
Screenshot    Webhook              Captured
    ↓             ↓                     ↓
Baker         Auto-Update          Order
Verifies      Order Status         Marked Paid
    ↓
Order
Marked Paid
```

---

## PRIMARY: UPI QR Code Payment

### Why Primary?
- **Lowest fees**: 0% (direct bank transfer) vs Razorpay 2%
- **Fastest**: Instant payment confirmation
- **Most popular**: 80%+ Indian customers use UPI
- **Simple**: No redirect, scan and pay
- **Works offline**: QR can be saved/shared

### Technical Implementation

#### Step 1: Generate UPI QR Code (After Order Confirmation)

**UPI String Format**:
```
upi://pay?pa=MERCHANT_VPA@bank&pn=MERCHANT_NAME&am=AMOUNT&tr=ORDER_REF&tn=ORDER_DESCRIPTION&cu=INR
```

**Example for ₹800 order**:
```
upi://pay?pa=ferbak@paytm&pn=Lotus%20Bakery&am=800.00&tr=CJ-A3F2B8D1&tn=Chocolate%20Truffle%201kg&cu=INR
```

**Parameters**:
- `pa`: Payee Address (merchant UPI ID) - from tenant settings
- `pn`: Payee Name (bakery name)
- `am`: Amount (fixed to 2 decimals)
- `tr`: Transaction Reference (order_ref)
- `tn`: Transaction Note (order description)
- `cu`: Currency (always INR)

**Generate QR Code**:
```python
import qrcode
from io import BytesIO

def generate_upi_qr(order: dict, tenant_settings: dict) -> bytes:
    """Generate UPI QR code for order payment."""
    
    # Build UPI string
    upi_string = (
        f"upi://pay?"
        f"pa={tenant_settings['upi_vpa']}&"  # e.g., "ferbak@paytm"
        f"pn={tenant_settings['business_name']}&"  # e.g., "Lotus Bakery"
        f"am={order['final_price']:.2f}&"
        f"tr={order['order_ref']}&"
        f"tn={order['item_description']}&"
        f"cu=INR"
    )
    
    # Generate QR code image
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(upi_string)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    # Convert to bytes
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    return buffer.getvalue()
```

**Upload to R2**:
```python
# Upload QR to Cloudflare R2
qr_bytes = generate_upi_qr(order, tenant_settings)
qr_url = await upload_to_r2(
    bucket="ferbak-payment-qrs",
    key=f"{tenant_id}/{order_ref}_qr.png",
    data=qr_bytes,
    content_type="image/png"
)

# Save to order
order['payment_qr_url'] = qr_url
order['payment_qr_expires_at'] = datetime.utcnow() + timedelta(hours=24)
```

#### Step 2: Send QR Code to Customer (WhatsApp)

**Message Template**:
```
✅ Order Confirmed!
Order ID: CJ-A3F2B8D1
Total: ₹800

💳 PAYMENT OPTIONS:

⭐ OPTION 1: Pay via UPI (Recommended)
Scan this QR code from any UPI app (GPay, PhonePe, Paytm, etc.)

[QR Code Image - Inline]

After paying, reply with:
"PAID" and upload payment screenshot

⏱️ QR valid for 24 hours

---

🔗 OPTION 2: Other Payment Methods
Click here for cards/wallets: https://rzp.io/i/abc123

Need help? Reply "HELP"
```

**WhatsApp Implementation**:
```python
# Send QR code as image
await whatsapp_client.send_image(
    to=customer_wa_id,
    image_url=order['payment_qr_url'],
    caption=(
        f"✅ Order Confirmed!\n"
        f"Order ID: {order['order_ref']}\n"
        f"Total: ₹{order['final_price']}\n\n"
        f"⭐ Pay via UPI: Scan this QR code\n"
        f"After paying, reply 'PAID' with screenshot"
    )
)

# Send Razorpay link as fallback
await whatsapp_client.send_text(
    to=customer_wa_id,
    text=(
        f"🔗 Or use other methods:\n"
        f"{order['razorpay_payment_link']}"
    )
)
```

#### Step 3: Customer Scans QR & Pays

**Customer Experience**:
1. Opens WhatsApp, sees QR code
2. Opens GPay/PhonePe/any UPI app
3. Scans QR code (or clicks if on mobile)
4. Reviews payment details:
   - Payee: Lotus Bakery
   - Amount: ₹800.00
   - Order: CJ-A3F2B8D1
5. Enters UPI PIN
6. Payment successful
7. Takes screenshot of success message
8. Returns to WhatsApp
9. Types "PAID" and uploads screenshot

#### Step 4: Customer Uploads Screenshot

**LLM Conversation Handler**:
```python
async def handle_payment_screenshot(message: dict, session: dict):
    """Handle customer uploading payment screenshot."""
    
    # Check if message contains image
    if message['type'] != 'image':
        return await send_text(
            session['wa_id'],
            "Please upload a screenshot of your payment confirmation."
        )
    
    # Download image from WhatsApp
    image_url = message['image']['url']
    image_bytes = await download_whatsapp_image(image_url)
    
    # Upload to R2 for baker verification
    screenshot_url = await upload_to_r2(
        bucket="ferbak-payment-screenshots",
        key=f"{session['tenant_id']}/{session['order_ref']}_screenshot.jpg",
        data=image_bytes,
        content_type="image/jpeg"
    )
    
    # Update order
    await orders_collection.update_one(
        {"order_ref": session['order_ref']},
        {
            "$set": {
                "payment_screenshot_url": screenshot_url,
                "payment_screenshot_uploaded_at": datetime.utcnow(),
                "payment_status": "pending_verification",
                "status": "awaiting_payment_verification"
            }
        }
    )
    
    # Notify customer
    await send_text(
        session['wa_id'],
        "✅ Screenshot received! Baker will verify your payment shortly.\n\n"
        "You'll get a confirmation within 15 minutes."
    )
    
    # Alert baker (background job)
    await send_baker_notification(
        tenant_id=session['tenant_id'],
        order_ref=session['order_ref'],
        message=f"New payment screenshot for {session['order_ref']}. Please verify."
    )
```

#### Step 5: Baker Verifies Payment

**Baker Dashboard Flow**:
1. Baker receives notification: "Payment screenshot uploaded for CJ-A3F2B8D1"
2. Opens order in dashboard
3. Sees screenshot with payment details
4. Manually verifies:
   - Amount matches (₹800)
   - Transaction ID visible
   - Payment successful status shown
5. Clicks "Approve Payment" button
6. Order status → `paid`

**API Endpoint**:
```python
@router.post("/v1/orders/{order_id}/verify-payment")
async def verify_upi_payment(
    order_id: str,
    verified: bool,
    current_user: User = Depends(get_current_baker)
):
    """Baker verifies UPI payment screenshot."""
    
    order = await get_order(order_id, current_user.tenant_id)
    
    if verified:
        # Mark as paid
        await orders_collection.update_one(
            {"_id": order_id},
            {
                "$set": {
                    "payment_status": "paid",
                    "status": "paid",
                    "payment_verified_at": datetime.utcnow(),
                    "payment_verified_by": current_user.user_id,
                    "payment_method": "upi_qr"
                }
            }
        )
        
        # Notify customer
        await whatsapp_client.send_text(
            to=order['wa_id'],
            text=(
                f"✅ Payment Verified!\n\n"
                f"Order {order['order_ref']} is now confirmed.\n"
                f"Your cake will be ready for {order['delivery_date']}.\n\n"
                f"Thank you for your order! 🎂"
            )
        )
    else:
        # Reject payment
        await orders_collection.update_one(
            {"_id": order_id},
            {
                "$set": {
                    "payment_status": "verification_failed",
                    "status": "payment_failed"
                }
            }
        )
        
        # Ask customer to retry
        await whatsapp_client.send_text(
            to=order['wa_id'],
            text=(
                f"❌ Payment verification failed.\n\n"
                f"Please upload a clear screenshot showing:\n"
                f"- Transaction ID\n"
                f"- Amount (₹{order['final_price']})\n"
                f"- Success status\n\n"
                f"Or use Razorpay link: {order['razorpay_payment_link']}"
            )
        )
    
    return {"success": True, "verified": verified}
```

---

## SECONDARY: Razorpay Gateway

### When to Use?
- Customer doesn't have UPI
- Customer prefers credit/debit card
- International payment
- UPI QR code expired
- Payment screenshot verification failed

### Technical Implementation

#### Same as Current Architecture
(Refer to existing Phase 4 Razorpay integration in roadmap)

**Flow**:
1. Generate Razorpay payment link
2. Send to customer
3. Customer clicks → Razorpay checkout
4. Customer selects method (card/wallet/netbanking/UPI via Razorpay)
5. Razorpay webhook → auto-update order status

---

## Database Schema Updates

### Orders Collection (MongoDB)

Add these fields to support dual payment:

```javascript
{
  // ... existing fields ...
  
  // UPI QR Payment Fields
  "payment_qr_url": "https://r2.ferbak.com/qrs/demo/CJ-A3F2B8D1_qr.png",
  "payment_qr_expires_at": ISODate("2026-06-11T10:00:00Z"),
  "payment_screenshot_url": "https://r2.ferbak.com/screenshots/demo/CJ-A3F2B8D1_screenshot.jpg",
  "payment_screenshot_uploaded_at": ISODate("2026-06-10T10:15:00Z"),
  "payment_verified_at": ISODate("2026-06-10T10:20:00Z"),
  "payment_verified_by": "baker-123",  // user_id of baker who verified
  
  // Razorpay Payment Fields (existing)
  "razorpay_payment_link_id": "plink_abc123",
  "razorpay_payment_link": "https://rzp.io/i/abc123",
  "razorpay_payment_id": "pay_xyz789",  // Only if paid via Razorpay
  
  // Payment Method (NEW)
  "payment_method": "upi_qr",  // Values: "upi_qr", "razorpay_upi", "razorpay_card", "razorpay_wallet", "razorpay_netbanking", "cod"
  
  // Payment Status (existing)
  "payment_status": "paid"  // pending_payment, pending_verification, paid, failed
}
```

### Bakery Settings (PostgreSQL)

Add UPI configuration:

```sql
ALTER TABLE bakery_settings 
ADD COLUMN upi_vpa VARCHAR(255);  -- e.g., "ferbak@paytm"

ALTER TABLE bakery_settings 
ADD COLUMN upi_enabled BOOLEAN DEFAULT TRUE;

ALTER TABLE bakery_settings
ADD COLUMN razorpay_enabled BOOLEAN DEFAULT TRUE;

-- Example data
UPDATE bakery_settings 
SET 
  upi_vpa = 'lotusbakery@paytm',
  upi_enabled = TRUE,
  razorpay_enabled = TRUE
WHERE tenant_id = 'lotus-bakery';
```

---

## State Machine Updates

### New States

**Order Status**:
- `awaiting_payment_verification` (NEW) - Screenshot uploaded, waiting for baker to verify

**Payment Status**:
- `pending_verification` (NEW) - UPI screenshot uploaded, not yet verified
- `verification_failed` (NEW) - Screenshot rejected by baker

### Transition Rules

```
confirmed (payment_status: pending_payment)
    ↓
    ├─→ [Customer uploads UPI screenshot]
    │   → awaiting_payment_verification (payment_status: pending_verification)
    │       ↓
    │       ├─→ [Baker approves] → paid (payment_status: paid)
    │       └─→ [Baker rejects] → confirmed (payment_status: verification_failed)
    │
    └─→ [Razorpay webhook received]
        → paid (payment_status: paid)
```

---

## Configuration per Tenant

### Bakery Settings Dashboard

Bakers can configure:

```javascript
{
  "payment_settings": {
    "upi_enabled": true,  // Show UPI QR option
    "upi_vpa": "lotusbakery@paytm",  // Merchant UPI ID
    "upi_payee_name": "Lotus Bakery",
    "razorpay_enabled": true,  // Show Razorpay link
    "razorpay_key_id": "rzp_live_...",
    "razorpay_key_secret": "encrypted...",
    "payment_verification_timeout_hours": 24,  // Auto-reject after 24h
    "auto_verify_screenshots": false  // Future: AI-based verification
  }
}
```

---

## Phase 4 Implementation Checklist

### Phase 4.1: UPI QR Code Payment (NEW - 3-4 days)
- [ ] Install `qrcode` library
- [ ] Implement UPI string generation
- [ ] Implement QR code generation
- [ ] Upload QR to Cloudflare R2
- [ ] Send QR via WhatsApp (inline image)
- [ ] Handle "PAID" keyword detection in LLM
- [ ] Handle screenshot upload
- [ ] Store screenshot in R2
- [ ] Update order status to `awaiting_payment_verification`
- [ ] Send baker notification (background job)
- [ ] API: `POST /v1/orders/{order_id}/verify-payment`
- [ ] Baker dashboard: Payment verification UI
- [ ] Update order status after verification
- [ ] Send customer confirmation message

### Phase 4.2: Razorpay Integration (Existing - 2-3 days)
- [ ] Generate Razorpay payment link
- [ ] Webhook: `payment.captured`
- [ ] Webhook signature verification
- [ ] Idempotency layer (event ID deduplication)
- [ ] Auto-update order status to `paid`

### Phase 4.3: Dual Payment UI (1 day)
- [ ] WhatsApp message template showing both options
- [ ] Highlight UPI QR as recommended
- [ ] Razorpay link as fallback
- [ ] Help message explaining both methods

---

## Cost Analysis

### UPI QR (Direct)
- **Transaction Fee**: ₹0 (bank-to-bank transfer)
- **QR Generation**: ₹0 (local generation)
- **R2 Storage**: ~₹0.01/month per QR (negligible)
- **Manual Verification**: 30 seconds per order (baker time)

**Total Cost per Transaction**: ~₹0

### Razorpay
- **Transaction Fee**: 2% (₹16 on ₹800 order)
- **Setup Fee**: ₹0
- **Webhook**: Free
- **Auto-Verification**: Yes (no manual work)

**Total Cost per Transaction**: ~₹16 (2%)

### Projected Savings
- 80% orders use UPI QR: ₹0 fees
- 20% orders use Razorpay: ₹16 fees
- **Average fee per order**: ₹3.20 (vs ₹16 with Razorpay-only)
- **Savings**: 80% reduction in payment fees

---

## User Experience Comparison

| Aspect | UPI QR (Primary) | Razorpay (Secondary) |
|--------|------------------|----------------------|
| Speed | 30 seconds (scan, pay, upload) | 2-3 minutes (redirect, select method, enter details) |
| Ease | Very easy (one app, familiar) | Medium (new interface, multiple steps) |
| Trust | High (direct bank transfer) | Medium (third-party gateway) |
| Fees | ₹0 | 2% |
| Verification | Manual (15 min delay) | Instant (webhook) |
| Success Rate | 95% (popular in India) | 90% (some card failures) |

---

## Error Handling

### UPI QR Failures
1. **Customer can't scan QR**: Send Razorpay link
2. **Screenshot unclear**: Ask for new screenshot
3. **Baker rejects payment**: Customer can retry or use Razorpay
4. **QR expired (24h)**: Generate new QR
5. **Wrong amount paid**: Baker contacts customer

### Razorpay Failures
1. **Payment fails**: Customer retries or uses UPI QR
2. **Webhook missed**: Manual reconciliation job
3. **Webhook timeout**: Idempotency prevents double-processing

---

## Future Enhancements

### Phase 6+: AI-Based Screenshot Verification
- OCR to extract transaction ID, amount, status
- Auto-verify if all details match
- Baker only verifies flagged cases
- Reduces verification time from 15 min to 30 seconds

### Phase 6+: UPI Intent Links
- Instead of QR, send UPI intent link
- Customer clicks → UPI app opens → auto-fills payment
- Better UX on mobile (no screenshot needed)
- Webhook confirmation via UPI API

---

## Security Considerations

### UPI QR
- ✅ QR contains order_ref (no sensitive data)
- ✅ QR expires after 24 hours
- ✅ Baker manually verifies payment
- ✅ Screenshots stored securely in R2 (private bucket)
- ⚠️ Manual verification risk: baker might approve fake screenshot
  - Mitigation: AI verification in Phase 6

### Razorpay
- ✅ Webhook signature verification (HMAC)
- ✅ Idempotency layer (prevents replay attacks)
- ✅ PCI-DSS compliant (cards)
- ✅ Auto-verification (no manual errors)

---

## Rollout Plan

### Week 1: Phase 4.1 (UPI QR)
- Backend: QR generation, screenshot handling
- WhatsApp: Send QR, handle uploads
- Baker Dashboard: Verification UI

### Week 2: Phase 4.2 (Razorpay)
- Razorpay integration
- Webhook handling
- Idempotency layer

### Week 3: Testing & Optimization
- Test both payment flows
- Optimize WhatsApp message templates
- Train bakers on verification process

### Week 4: Production Launch
- Deploy to production
- Monitor payment method distribution
- Collect user feedback

---

## Success Metrics

**Track in Analytics Dashboard**:
- Payment method distribution (UPI QR vs Razorpay)
- Average verification time (UPI QR)
- Payment success rate (both methods)
- Cost savings (transaction fees)
- Customer satisfaction (post-order survey)

**Target KPIs**:
- 80% orders use UPI QR
- <15 min average verification time
- 95% payment success rate
- 80% cost savings vs Razorpay-only

---

**Document Version**: 1.0  
**Last Updated**: 2026-06-10  
**Status**: Approved for Phase 4 implementation
