# Vertical Spec — `AarogyaSeva` & `ShravnCare` (`vertical_code = 'seva'`)

**Status:** Living Architecture & Schema Blueprint (Locked per `ADR-008`)
**Implementation Gate:** **DO NOT BUILD** until Tricity `AarogyaVahan` (`ENABLED_MODULES=vahan`) completes initial pilot launch.
**Deployment Mode:** `ENABLED_MODULES=vahan,seva` (bundled) or `ENABLED_MODULES=seva` (standalone) via `ADR-006`.
**Money & Security Rules:** All money strictly `BIGINT *_paise` (`ADR-002`, zero floats/Decimals); all third-party calls strictly via `app/ports/*` (`ADR-007`); `ENABLE + FORCE ROW LEVEL SECURITY` on every new tenant table.

---

## 1. Feature Scope Matrix — V1 vs. V1.1 vs. Permanently Cut

| Domain | **V1 (Tricity `seva` Launch)** | **V1.1 (Scale & Rapid-Response)** | **Permanently Cut / Deferred** |
|---|---|---|---|
| **Supply Sourcing & Tiers** | **L1 (DMLT/EMT)**, **L2 (GNM/B.Sc + 1yr)**, **L3 (ICU/ER Nurse + 3yr)**, **L4 (On-Call MBBS)** from private hospitals (independent practitioner contract, employer name hidden, no hospital uniform/badge, max 1–2 visits on duty days) + freelance/retired nurses. **Hard ban on regular full-time govt hospital staff** (PGIMER, GMCH-32, GMSH-16). | Corporate health quarterly camps, school campus screening, maternal/newborn post-delivery packages. | Unlicensed **Tier 1–2 lay volunteers** (`Raksha Setu` Recruit/Responder) — deferred to separate Section 8 Govt/CSR track. |
| **Background & Police Verification** | **2-Stage BNSS Sec 163 Flow:** Stage 1 (15-min digital: DigiLocker Aadhaar/PAN + IDfy/AuthBridge court/FIR + PNRC/HNC + private hospital ID → unlocks Day-1 daytime visits); Stage 2 (after 3rd visit: back-office files **Individual Citizen Character Certificate** on e-Saathi / Saanjh Kendra / HarSamay → unlocks Gold Verified Badge, solo senior visits & L3 procedures). | Automated annual police & PNRC/HNC license renewal sweeps via Celery Beat. | Filing "Domestic Servant / Employee Verification" (banned — would alert hospital HR). |
| **Scheduling & Commute Matching** | **3-Zone Commute Matching** (Near Home 2–3 km, Commute Corridor ±1.5 km, Near Hospital 2–3 km); **45-min post-shift buffer**; 60–90 min customer windows; **Fixed Primary + Fixed Backup Nurse** per household; 30-min pre-slot check-in with **10-min auto-flip to Backup Nurse (+₹50 bonus)**. | ML-assisted corridor batching for morning 6:30–8:00 AM fasting lab routes. | Exact-minute non-emergency arrival promises. |
| **Home Care Services & Bundles** | **Vitals & NABL Labs:** B1 Quick Vitals (`₹349`/Cpl `₹569`), B2 Senior Wellness + Pill-Box Audit (`₹499`/`₹799`), B3 12-Lead Home ECG (`₹649`/`₹1,049`), B4A Sample Draw (`₹249`/`₹399`), B4B Routine Chronic Panel (`₹1,299`/`₹2,299`), B4C Senior Full-Body + Vit D/B12 (`₹2,199`/`₹3,899`). **Procedures (all-inclusive with QR sterile kit):** B5 Injection (`₹449`), B6 Nebulization (`₹499`), B7 Normal Dressing (`₹649`), B8 Major/Bedsore (`₹899`), B9 Stitch/Staple Removal (`₹749`), B10 Maintenance IV (`₹899`), B11 Foley's Catheter (`₹999`), B12 Ryle's NG Tube (`₹949`), B13 Enema/Stoma (`₹749`). **Bundles:** Post-Surgery 5-Visit (`₹2,999`), 5-Day Injection (`₹1,999`). | Physiotherapy & speech-therapy partner add-ons. | **B2C Medicine Delivery**, Form 20/21 chemist billing, Schedule H/X fulfillment, Razorpay Route split-pay (permanently cut). |
| **ShravnCare Subscriptions (Non-Medicine Perks)** | **Monthly UPI AutoPay · Quarterly `-5%` · Annual `-10%`** (100% Visit #1 fee credit if upgraded within 48 hrs):<br>• **Essential (`₹1,999` 1P / `₹3,299` Cpl):** 2 visits/mo, monthly sugar+urine+creatinine + Qtr HbA1c/Lipid, pill-box organization audit, live WhatsApp family reports.<br>• **Gold (`₹3,299` / `₹5,499`):** 4 weekly visits/mo, monthly labs + Qtr Full Panel + Home 12-Lead ECG, weekly pill-organizer refill (from family's own medicines), Qtr MBBS phone review, priority `AarogyaVahan` dispatch.<br>• **Platinum (`₹4,999` / `₹8,299`):** 6 visits/mo + 1 free procedure/parent/mo, monthly CBC/KFT/Electrolytes + 6-mo 75-test panel + ECG every 6 wks, Dedicated WhatsApp Care Manager for NRI kids, priority `AarogyaVahan` ALS escalation. | NRI multi-currency card billing + family "Gift a Parent Checkup" referral credits. | Free monthly medicine delivery / 10% medicine MRP discounts (removed). |
| **Clinical & Nurse Safety Guardrails** | **7 AM–7 PM daytime default** for solo female nurses; patient Aadhaar KYC + family member present; **20-min safety check-in timer + 1-tap silent SOS**; **hard ban on first-dose IV antibiotics & blood transfusions**; uploaded doctor Rx + **4-digit patient OTP consent**; emergency allergy pouch + 15-min post-injection wait + Group Medical Indemnity Insurance; **automatic 30-min MBBS red-flag doctor call** on abnormal readings. | Automated AI anomaly flagging on vital trends (advisory for MBBS doctor only, never autonomous patient advice). | Autonomous AI protocol streaming to lay volunteers (`Raksha Setu` lay tiers). |
| **Kits, Bio-Waste & Lab Cold-Chain** | **B2B Surgical Wholesaler QR-coded sealed sterile kits** (scanned to unlock visit); **BMW Rules 2016 Closed-Loop Carry-Back** (puncture-proof sharps box + yellow zip pouches, **app blocks visit completion & nurse payout until sealed waste photo uploaded**, weekly drop at contracted CBWTF / NABL hub); bedside tube barcode scan + insulated gel-pack box + **90-min NABL lab drop SLA**. | Automated kit inventory restock triggers at hub lockers. | Pharmacy-counter bio-waste drop-offs tied to medicine retail. |
| **Clinical Rapid-Response & Cross-Vertical Bridge** | **1-Tap `Seva → Vahan` ALS Escalation** (with structured vitals/ECG handoff log) and **`Vahan → Seva` 48-hr post-discharge recovery upsell** via WhatsApp. | **Paid Clinical Rapid-Response Standby (`AarogyaDoot` Tiers 3–5):** Verified EMTs, ICU nurses, and doctors opt into paid rapid-response standby to stabilize cardiac/trauma patients while `AarogyaVahan` ALS is en route (co-dispatched, stipend/CSR-funded). | Nighttime women's safety escort dispatch (`Raksha Doot` — deferred to separate Govt/Nirbhaya Section 8 track). |

---

## 2. PostgreSQL 16 `Migration 0008` Relational Schema Blueprint

> **Implementation Notice:** This schema is a **blueprint** for future `0008_vertical_seva_shravan_care.py`. All 10 tables below MUST enforce `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` with tenant-scoped policies (`app.tenant_context` / `app.platform_bypass`), `BIGINT` paise columns (`ADR-002`), and `set_updated_at()` triggers where mutable.

### New Enums
- `practitioner_tier_enum`: `('l1_dmlt_emt', 'l2_registered_nurse', 'l3_senior_icu_nurse', 'l4_mbbs_doctor')`
- `police_verification_stage_enum`: `('unverified', 'stage1_digital_clear', 'stage2_police_cert_verified', 'suspended')`
- `care_visit_status_enum`: `('scheduled', 'primary_confirmed', 'flipped_to_backup', 'en_route', 'arrived', 'in_progress', 'completed', 'cancelled', 'escalated_to_vahan')`
- `shravan_plan_tier_enum`: `('essential', 'gold', 'platinum')`
- `shravan_billing_cycle_enum`: `('monthly', 'quarterly', 'annual')`
- `rapid_response_status_enum`: `('offering', 'accepted', 'on_site', 'handed_off_to_vahan', 'completed', 'cancelled')`

### Table Specifications (10 Tables)

1. **`care_practitioners`** *(RLS: tenant/platform scoped)*
   - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `user_id UUID NOT NULL UNIQUE FK → users(id)`, `vertical_code vertical_code NOT NULL DEFAULT 'seva'`
   - `tier practitioner_tier_enum NOT NULL`, `council_reg_number TEXT` *(PNRC/HNC/NMC)*, `years_experience INT NOT NULL CHECK (>= 0)`
   - `employment_type TEXT NOT NULL CHECK (employment_type IN ('private_hospital', 'freelance', 'retired', 'contract'))` *(hard DB check bans `'govt_regular'`)*
   - `employer_hospital_private TEXT` *(encrypted/internal only — NEVER serialized to consumer APIs)*
   - `police_stage police_verification_stage_enum NOT NULL DEFAULT 'unverified'`, `police_cert_doc_id UUID FK → documents(id)`
   - `home_lat DOUBLE PRECISION`, `home_lng DOUBLE PRECISION`, `work_lat DOUBLE PRECISION`, `work_lng DOUBLE PRECISION`
   - `rapid_response_opt_in BOOLEAN NOT NULL DEFAULT FALSE`, `female_daytime_only BOOLEAN NOT NULL DEFAULT TRUE`, `active BOOLEAN NOT NULL DEFAULT TRUE`
   - `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`

2. **`care_households`** *(RLS: `tenant_id`)*
   - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `payer_user_id UUID NOT NULL FK → users(id)` *(NRI / out-of-city child or self)*
   - `payer_whatsapp_e164 TEXT NOT NULL`, `address_line TEXT NOT NULL`, `city TEXT NOT NULL`, `pincode TEXT NOT NULL`, `lat DOUBLE PRECISION NOT NULL`, `lng DOUBLE PRECISION NOT NULL`
   - `primary_practitioner_id UUID FK → care_practitioners(id)`, `backup_practitioner_id UUID FK → care_practitioners(id)`
   - `household_kyc_verified BOOLEAN NOT NULL DEFAULT FALSE`, `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`

3. **`care_patients`** *(RLS: `tenant_id`)*
   - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `household_id UUID NOT NULL FK → care_households(id) ON DELETE CASCADE`
   - `full_name TEXT NOT NULL`, `phone_e164 TEXT`, `year_of_birth INT`, `gender TEXT`, `chronic_conditions JSONB NOT NULL DEFAULT '[]'`
   - `dpdp_consent_id UUID FK → user_consents(id)`, `active BOOLEAN NOT NULL DEFAULT TRUE`, `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`

4. **`care_service_catalog`** *(RLS: platform read-only / tenant override)*
   - `id UUID PK`, `code TEXT NOT NULL UNIQUE` *(`B1`..`B13`, `PACK_POST_SURG_5`, `PACK_INJ_5`)*, `name_en TEXT NOT NULL`, `name_hi TEXT NOT NULL`
   - `min_tier practitioner_tier_enum NOT NULL`, `requires_rx BOOLEAN NOT NULL DEFAULT FALSE`, `requires_otp_consent BOOLEAN NOT NULL DEFAULT FALSE`, `requires_sterile_kit BOOLEAN NOT NULL DEFAULT TRUE`
   - `single_price_paise BIGINT NOT NULL CHECK (>= 0)`, `couple_price_paise BIGINT CHECK (>= 0)`
   - `kit_cost_paise BIGINT NOT NULL DEFAULT 0 CHECK (>= 0)`, `practitioner_payout_paise BIGINT NOT NULL CHECK (>= 0)`, `couple_bonus_paise BIGINT NOT NULL DEFAULT 0 CHECK (>= 0)`
   - `duration_minutes INT NOT NULL CHECK (> 0)`, `active BOOLEAN NOT NULL DEFAULT TRUE`, `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`

5. **`shravan_subscriptions`** *(RLS: `tenant_id`)*
   - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `household_id UUID NOT NULL FK → care_households(id)`
   - `plan_tier shravan_plan_tier_enum NOT NULL`, `is_couple BOOLEAN NOT NULL DEFAULT FALSE`, `billing_cycle shravan_billing_cycle_enum NOT NULL DEFAULT 'monthly'`
   - `base_monthly_paise BIGINT NOT NULL CHECK (> 0)`, `discount_bp INT NOT NULL DEFAULT 0 CHECK (discount_bp BETWEEN 0 AND 1000)` *(0 = monthly, 500 = quarterly -5%, 1000 = annual -10%)*
   - `billed_amount_paise BIGINT NOT NULL CHECK (> 0)`, `visit1_credit_paise BIGINT NOT NULL DEFAULT 0 CHECK (>= 0)`
   - `razorpay_subscription_id TEXT UNIQUE`, `status TEXT NOT NULL`, `current_period_start TIMESTAMPTZ NOT NULL`, `current_period_end TIMESTAMPTZ NOT NULL`
   - `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`

6. **`care_visits`** *(RLS: `tenant_id`)*
   - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `household_id UUID NOT NULL FK → care_households(id)`, `patient_id UUID NOT NULL FK → care_patients(id)`
   - `subscription_id UUID FK → shravan_subscriptions(id)`, `service_code TEXT NOT NULL FK → care_service_catalog(code)`
   - `assigned_practitioner_id UUID FK → care_practitioners(id)`, `backup_practitioner_id UUID FK → care_practitioners(id)`, `flipped_to_backup BOOLEAN NOT NULL DEFAULT FALSE`, `backup_bonus_paise BIGINT NOT NULL DEFAULT 0`
   - `slot_start TIMESTAMPTZ NOT NULL`, `slot_end TIMESTAMPTZ NOT NULL` *(60–90 min window)*, `status care_visit_status_enum NOT NULL DEFAULT 'scheduled'`
   - `rx_document_id UUID FK → documents(id)`, `patient_otp_hash TEXT`, `patient_otp_verified_at TIMESTAMPTZ`
   - `sterile_kit_id UUID FK → care_sterile_kits(id)`, `biowaste_photo_doc_id UUID FK → documents(id)` *(DB check: `status <> 'completed' OR NOT requires_biowaste OR biowaste_photo_doc_id IS NOT NULL`)*
   - `vitals_snapshot JSONB`, `red_flag_triggered BOOLEAN NOT NULL DEFAULT FALSE`, `mbbs_review_called_at TIMESTAMPTZ`, `escalated_trip_id UUID FK → trips(id)` *(`Seva → Vahan` link)*
   - `price_paise BIGINT NOT NULL CHECK (>= 0)`, `payout_paise BIGINT NOT NULL CHECK (>= 0)`, `payout_released_at TIMESTAMPTZ`
   - `safety_timer_started_at TIMESTAMPTZ`, `safety_cleared_at TIMESTAMPTZ`, `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`

7. **`care_sterile_kits`** *(RLS: `tenant_id`)*
   - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `qr_code TEXT NOT NULL UNIQUE`, `kit_type TEXT NOT NULL`, `wholesaler_batch_no TEXT NOT NULL`
   - `wholesale_cost_paise BIGINT NOT NULL CHECK (>= 0)`, `assigned_practitioner_id UUID FK → care_practitioners(id)`
   - `scanned_visit_id UUID`, `expires_on DATE NOT NULL`, `status TEXT NOT NULL CHECK (status IN ('in_stock', 'issued_to_practitioner', 'consumed', 'expired'))`
   - `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`

8. **`care_biowaste_manifests`** *(RLS: `tenant_id`; append-only once `'handed_to_cbwtf'`)*
   - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `practitioner_id UUID NOT NULL FK → care_practitioners(id)`
   - `cbwtf_hub_name TEXT NOT NULL`, `sharps_box_count INT NOT NULL CHECK (>= 0)`, `yellow_pouch_count INT NOT NULL CHECK (>= 0)`
   - `manifest_receipt_doc_id UUID NOT NULL FK → documents(id)`, `dropped_at TIMESTAMPTZ NOT NULL`, `created_at TIMESTAMPTZ NOT NULL`

9. **`care_lab_samples`** *(RLS: `tenant_id`)*
   - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `visit_id UUID NOT NULL FK → care_visits(id)`, `patient_id UUID NOT NULL FK → care_patients(id)`
   - `tube_barcode TEXT NOT NULL UNIQUE`, `nabl_lab_partner TEXT NOT NULL`, `panel_code TEXT NOT NULL`
   - `collected_at TIMESTAMPTZ NOT NULL`, `lab_dropped_at TIMESTAMPTZ`, `sla_deadline_at TIMESTAMPTZ NOT NULL` *(`collected_at + 90 min`)*
   - `cold_box_verified BOOLEAN NOT NULL DEFAULT FALSE`, `b2b_lab_cost_paise BIGINT NOT NULL CHECK (>= 0)`, `report_doc_id UUID FK → documents(id)`, `created_at TIMESTAMPTZ NOT NULL`

10. **`rapid_response_dispatches`** *(RLS: `tenant_id`; V1.1 Paid Clinical Tiers 3–5 only)*
    - `id UUID PK`, `tenant_id UUID NOT NULL FK → tenants(id)`, `linked_trip_id UUID NOT NULL FK → trips(id)` *(ambulance always co-dispatched)*
    - `practitioner_id UUID FK → care_practitioners(id)` *(must hold `tier IN ('l1_dmlt_emt', 'l2_registered_nurse', 'l3_senior_icu_nurse', 'l4_mbbs_doctor')` and `police_stage = 'stage2_police_cert_verified'`)*
    - `status rapid_response_status_enum NOT NULL DEFAULT 'offering'`, `stipend_paise BIGINT NOT NULL DEFAULT 0 CHECK (>= 0)`
    - `dispatched_at TIMESTAMPTZ NOT NULL`, `on_site_at TIMESTAMPTZ`, `handed_off_at TIMESTAMPTZ`, `clinical_handoff_log JSONB`, `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`
