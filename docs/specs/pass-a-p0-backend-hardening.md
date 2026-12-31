# ShravnCare Pass A Spec: P0 Backend Hardening, PG16 Parity, FORCE RLS & Workers

> **Branch:** `feat/shravan-platinum95-full-hardening` (local-only, off `main @ 387107e`)  
> **Target:** Lift all 11 backend operational workflows to `>= 9.5/10` (or `>= 9.0/10` standard), 0 unprotected tenant/user tables, 100% restart survival across Worker #1 -> Worker #2, `>= 95%` real coverage (0 pragmas), 5/5 planted-bug mutation proofs, and live Colab PG16 verification.

## Workstreams & Acceptance Criteria
1. **Migration `0003_schema_parity_rls_and_persistence.py` (Reversible):**
   - Align `data_requests` columns/enum (`kind data_request_kind`, `due_at`, `evidence`, `updated_at`) with `privacy_router.py`.
   - Align `seva_police_stage_enum`, `seva_availability_enum`, and `care_visit_status_enum`.
   - Make `emergency_escalations.assigned_vendor_code` nullable (`UNFULFILLED_FALLBACK_108`).
   - Fix `b2b_partner_attributions.month1_collected_paise` check (`>= 0`) and persist `forfeited_churn` before returning 422.
   - Add `gst_invoice_seq` monotonic sequence and `uq_upskilling_credit_visit_accrual` partial unique index.
   - Add `ENABLE + FORCE ROW LEVEL SECURITY` on `user_roles` and tenant-scoped `idempotency_keys`; extend `support_tickets` RLS to allow same-tenant ops reads while staying fail-closed.
2. **Eliminate In-Memory Split-Brain & Real Storage:**
   - Full PG16 `SELECT` read-throughs in `phase2_repo.py`, `billing/repo.py`, `seva/repo.py` (escalations/SLA breaches), and `identity/repo.py` (users/roles).
   - Wire `Idempotency-Key` middleware to Postgres `idempotency_keys` (real dedup/replay).
   - Fail-closed `SecretsProvider` in `adapter_mode="real"` (raise `RuntimeError` / `AwsSecretsManagerAdapter` instead of `FakeSecretsProviderAdapter`).
   - Persist uploaded audit & retrofit photo bytes via `ObjectStoragePort.put_object()` and expose presigned download URLs via `create_presigned_download()`.
3. **Clinical Safety, Anti-IDOR & Auto-Ledger Wiring:**
   - Wire `dispatch_paused_cert_expiry` check into `seva/visits.py` dispatch & backup-flip.
   - Fix `seva/visits.py:331` 15-min post-injection timer to match `P1_SKILLED_NURSING`.
   - Auto-link `complete_visit` to apply Career Ladder tier multiplier, auto-post TDS 194J gig fee, and auto-accrue deduplicated ₹50 upskilling credit.
   - Enforce household-owner / practitioner-owner anti-IDOR (`403`) across `phase2_router.py`.
   - Server-derived `retainer_month1_paise` on `apply-retainer-credit`; verified payment check on `approve_retrofit`; `dpdp_family_consent_id` on `AddPatientRequest`.
4. **India Statutory Payments, Notifications & Real Celery Workers:**
   - Razorpay webhook handlers for `payment.captured`, `subscription.authenticated`, `subscription.charged`, `subscription.halted`, `subscription.cancelled`, `payment.failed`, `refund.processed` with PG16 dedup.
   - GST monotonic PG16 sequence + automatic intra-state (CGST 9% + SGST 9%) vs. inter-state (IGST 18%) state-code split.
   - Fix `whatsapp/adapter.py` dict-param values bug; scrub legacy `AarogyaVahan` templates from `notifications/service.py`; add IST quiet-hours (`21:00-08:00`) deferral for non-emergency digests.
   - Replace all 6 no-op stubs in `app/worker/jobs/tasks.py` with real, tested service calls.
