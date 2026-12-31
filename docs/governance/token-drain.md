# Token Drain Test [TOK]

"Token drain" = any resource that is acquired but not reliably released: DB connections, Redis keys, Celery tasks, S3 presigned URLs, open file handles, WebSocket connections.

Run at Phase 3 gate (when background jobs and payment processing are live).

---

## What we're testing

The system under moderate load should not accumulate:
- Unclosed DB connections (pool exhaustion under concurrency)
- Redis keys that grow unboundedly (orphaned OTP keys, stale JTI entries, uncleaned offer keys)
- Celery tasks that remain in `pending` or `started` indefinitely
- Outbox rows that are never processed
- `webhook_inbox` rows that are never processed
- Orphaned S3 files (uploaded but document record deleted)

---

## Test Protocol

### T1 — DB connection pool under concurrent billing runs

**Setup:** 100 concurrent billing run requests against staging
**Tool:** `locust` or `httpx` async concurrent requests
**Check:**
```sql
SELECT count(*) FROM pg_stat_activity WHERE state = 'idle in transaction';
```
**Pass condition:** 0 connections in `idle in transaction` after all requests complete
**Pass condition:** API responds to `/health` within 200ms after the load burst

---

### T2 — Redis key growth over 1 hour

**Setup:** Run 50 OTP flows, 50 trip bookings, 20 dispatch cycles in staging
**Before:** `redis-cli DBSIZE` → record baseline
**After 1 hour:** `redis-cli DBSIZE`
**Expected growth:** TTL'd keys (OTP, JTI, offer) should auto-expire; net growth should be 0 or near 0
**Check for specific leaks:**
```bash
redis-cli KEYS "otp:*" | wc -l    # should trend to 0 after 30 min lockout TTL
redis-cli KEYS "offer:*" | wc -l  # should trend to 0 after offer TTL
```

---

### T3 — Celery task accumulation

**Setup:** Run 20 billing runs, 20 dunning cycles, 20 notification sends
**Check:**
```bash
celery -A worker inspect active
celery -A worker inspect reserved
```
**Pass condition:** 0 tasks in `active` state 5 minutes after all jobs submitted
**Check for stuck tasks:**
```sql
SELECT COUNT(*) FROM celery_taskmeta WHERE status = 'PENDING' AND date_done < NOW() - INTERVAL '10 minutes';
```
**Pass condition:** 0 stuck tasks

---

### T4 — Outbox queue depth

**Setup:** Run 100 trip events (create, assign, complete)
**Check:**
```sql
SELECT COUNT(*) FROM outbox_events WHERE processed_at IS NULL;
```
**Check timing:** 60 seconds after last event, queue depth should be 0
**Pass condition:** All outbox events processed within 60s of creation

---

### T5 — Webhook inbox backlog

**Setup:** Send 50 test webhooks (Razorpay test mode)
**Check:**
```sql
SELECT COUNT(*) FROM webhook_inbox WHERE processed_at IS NULL AND created_at < NOW() - INTERVAL '5 minutes';
```
**Pass condition:** 0 unprocessed webhooks older than 5 minutes

---

### T6 — Orphaned S3 documents

**Setup:** Upload 10 documents via presigned URL; delete the associated `application_documents` DB records directly (simulating a failed transaction)
**Check:** S3 lifecycle policy exists for objects in `documents/` prefix older than 24h with no corresponding DB record
**Pass condition:** S3 lifecycle rule configured; orphaned objects cleaned within 24h

---

### T7 — WebSocket connection leak

**Setup:** Open 20 WebSocket connections to `/v1/ws/dispatch`; close the client-side connections abruptly (kill the browser tab)
**Check:**
```python
# In FastAPI: active_connections counter should return to 0
GET /health → body includes ws_connections: 0 (within 30s of client disconnect)
```
**Pass condition:** Server-side WebSocket count returns to 0 within 30s of all clients disconnecting

---

## Record

| Phase gate | Date | Run by | T1 | T2 | T3 | T4 | T5 | T6 | T7 | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| Phase 3 | — | — | — | — | — | — | — | — | — | ⬜ |
