# ShravnCare Tricity Pilot — Launch & Post-Launch Operations Runbook

**Deployment Region:** AWS Mumbai (`ap-south-1`), DR Hyderabad (`ap-south-2`)
**Active Vertical:** `ENABLED_MODULES=seva` (Chandigarh, Mohali, Panchkula)

---

## Part A — Launch-Day Release, Smoke & 5-Minute Rollback Gate

### 1. DNS, TLS & Messaging Deliverability Gate
- Verify apex (`shravncare.in`), `app.shravncare.in` (Web Consoles), and `api.shravncare.in` (ALB HTTPS TLS 1.3) DNS records and ACM certificates.
- Verify **SPF, DKIM, and DMARC** records in AWS SES (`ap-south-1`) and confirm a real test email lands in Gmail & Outlook Inbox (not Spam).
- Confirm **MSG91 TRAI DLT** entity & template IDs are approved before setting `APP_ENV=production`.
- Keep `auto_outreach_enabled = false` in `system_config` until Meta WhatsApp Business templates and DLT outreach templates are approved; flip ON via Master Admin with 2-step confirmation + audit note.

### 2. Live-Mode ₹1 Billing & Webhook Smoke Test
1. Create a live ₹1 UPI AutoPay verification mandate (`Try & Buy`) or ₹1 onboarding test order using live Razorpay credentials in AWS Secrets Manager.
2. Confirm Razorpay webhook `POST /v1/webhooks/razorpay` passes constant-time HMAC-SHA256 verification, records `payment_events` idempotently, and writes balanced double-entry journals (`SUM == 0`).
3. Refund the ₹1 test payment and confirm the reversal ledger journal balances to `0`.

### 3. First 5-Minute Post-Deploy Smoke Test
- `GET /healthz` → `200 OK` + security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Strict-Transport-Security`).
- `GET /readyz` → `200 OK` with `"enabled_modules": ["seva"]`.
- Complete 1 end-to-end Tricity staging/prod care workflow: Household Enroll → Visit Start (4-digit OTP) → Bio-Waste Seal Photo → Visit Complete + `/report/<token>` (verify zero unredacted PII on `/report/<token>`).
- Verify CloudWatch alarms (`api-5xx-high`, `api-p95-latency`, `rds-cpu-high`, `ecs-memory-high`, `monthly-cost-cap`) are in `OK` state with active SNS email subscription.

### 3B. Phase 2 Scale & NFR Targets (Home Safety Audits, Retrofits & Career Exceptions)
- **Target Row Volume:** `>= 10,000` `home_safety_audits` and `>= 10,000` `retrofit_orders` per region without linear query growth.
- **Query Budget:** `GET /v1/seva/home-audits` (`<= 4` batched SQL queries via `ANY(CAST(:ids AS uuid[]))`) and `GET /v1/seva/retrofits` (`<= 2` batched SQL queries) with SQL `LIMIT`/`OFFSET`.
- **Latency & Concurrency SLO:** `< 400ms` p95 at `c = 10` (Day-1 pilot) and `< 500ms` p95 at `c = 25` on `2x ECS Fargate (0.5 vCPU / 1 GB)` + RDS `db.t4g.medium`.

### 4. 5-Minute Rollback Plan
1. **API / Worker / Beat Rollback:** Update ECS service task definition revision back to the prior immutable git-SHA image tag (`aws ecs update-service --force-new-deployment`) — completes in `< 3 minutes`.
2. **Database Safety:** Migrations `0001`–`0007` are expand-only / forward-compatible with verified `downgrade()` paths and `lock_timeout = 5000ms` in RDS parameter group.
3. **Kill Switches:**
   - Automated operator outreach: flip `PATCH /v1/core/platform-config/auto-outreach` → `false`.
   - Surge mode: toggle off via Dispatcher Console.
   - Free-ride / pricing mode: switch back via Institution / Master Admin Console.

---

## Part B — Post-Launch Tracking Cadence (24h → 7d → 30d)

- **First 24–72 Hours:** Watch Sentry (API + Flutter Mobile crash rate `< 0.1%`, cold start `< 3s`), CloudWatch 5xx/p95 (`< 400ms`), MSG91 SMS spend, and Razorpay reconciliation job (`00:30 IST` daily).
- **Day 7:** Review `GET /v1/reporting/expansion-heatmap` and `GET /v1/reporting/operator-referrals` with Tricity Sales; audit first weekly non-negative settlement batch (`02:00 IST`) and GST tax invoices (`SAC 996411`).
- **Day 30:** Run monthly backup-restore drill on RDS PG16 snapshot into staging, run `pip-audit` / `npm audit`, review AWS Budgets actual vs. `$350/mo` cap, and verify Google Search Console / Bing Webmaster indexing.

---

## Part C — Incident Response SOP (5-Line Blameless Postmortem)

1. **Stabilize First:** Roll back ECS task revision or flip feature kill-switch immediately.
2. **Capture Evidence:** Export CloudWatch logs, Sentry trace IDs, and `audit_logs` rows.
3. **Fix + Regression Test:** Ship minimal fix with a reproducing unit/integration test (`block-verification`).
4. **5-Line Postmortem:** Record (1) Impact & duration, (2) Root cause, (3) Detection gap, (4) Fix shipped, (5) Permanent guardrail added.
