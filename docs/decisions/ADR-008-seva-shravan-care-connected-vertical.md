# ADR-008 — Merged AarogyaSeva + ShravnCare Connected Vertical (`vertical_code = 'seva'`)

**Date:** 2026-12-27
**Status:** Accepted (Blueprint Locked — Implementation Gated Behind Tricity `vahan` Launch)
**Deciders:** Rohit Kuthiala (Founder / CEO), Management & 6-CXO Boardroom Review
**Related:** `ADR-001` (Modular Monolith), `ADR-002` (Integer Paise), `ADR-004` (Single Razorpay Account), `ADR-006` (Modular Ecosystem), `ADR-007` (Hexagonal Ports), `docs/specs/vertical-seva.md`

---

## Context

Following the completion of `AarogyaVahan` Phase 6 (`100% UNCONDITIONAL GO` for Tricity launch), Management and the 6-CXO team evaluated three expansion concepts in `_docs/expansion-ventures/`:
1. **Home Care & ShravnCare** (scheduled private-hospital nurse visits, NABL lab collection, and senior parent subscriptions for Tricity & NRI families),
2. **AarogyaSeva** (two-wheeler health workers serving chronic monitoring, post-discharge recovery, maternal/newborn, and lone-elder care), and
3. **AarogyaDoot / Raksha Setu** (5-tier emergency volunteer responder mesh + Phase 2 `Raksha Doot` women's safety escorts).

Operating these as separate platforms or including B2C medicine delivery would fragment supply, introduce Drugs & Cosmetics Act / Form 20/21 / Razorpay Route split-pay complexity, and expose the operating company to severe BNS Sec 106 / vicarious clinical liability from unlicensed lay volunteers.

## Decision

1. **Permanently Remove Medicine Delivery from Scope:**
   - B2C medicine home delivery is **permanently cut** (zero Form 20/21 chemist licensing, zero Schedule H/X prescription risk, zero Razorpay Route split-pay complexity).
   - The two Home Care operational dependencies previously served by a partner pharmacy are replaced directly:
     - **Sterile Procedure Kits:** Direct **B2B surgical/consumables wholesaler** supplying QR-coded sealed single-use kits (55–65% below MRP).
     - **Bio-Medical Waste (BMW Rules 2016):** Direct **CBWTF (Common Bio-Medical Waste Treatment Facility)** / NABL lab-hub drop-off contract with app-enforced photo-gated manifests.

2. **Merge Into ONE Connected Vertical (`vertical_code = 'seva'`):**
   - Merge **Home / ShravnCare** + **AarogyaSeva** + **Paid Clinical Rapid-Response (`AarogyaDoot` Clinical Tiers 3–5 only: verified EMTs, GNM/B.Sc/ICU nurses, and on-call MBBS doctors)** into a single vertical (`vertical_code = 'seva'`) inside `AarogyaVahanMaster`.
   - Controlled via `ENABLED_MODULES` (`ADR-006`):
     - **Tricity Launch (Now):** `ENABLED_MODULES=vahan` (zero `seva` runtime code or `Migration 0008` executed yet).
     - **Phase 2 Expansion:** `ENABLED_MODULES=vahan,seva` (or standalone `ENABLED_MODULES=seva`), gated per tenant via `tenant_vertical_entitlements`.

3. **Connected Platform Architecture (1 Core · 1 Partner App · 2 Consumer Front-Doors):**
   - **Shared Platform Core (Layer 1 — Already Built & PG16/Redis 7 Verified):**
     - Identity & Access (OTP, Google OAuth, JWT/JTI denylist), DPDP 2023 consent & audit logs, PostgreSQL 16 `FORCE ROW LEVEL SECURITY`, Redis 7 rate-limiting/PubSub, Integer-Paise Double-Entry Ledger (`ADR-002`), Single Razorpay Account + UPI AutoPay (`ADR-004`), Indian GST Tax Invoices, and Hexagonal Ports (`WhatsAppProviderPort`, `SmsProviderPort`, `PaymentGatewayPort`, `GeoRoutingPort`, `ObjectStoragePort`, `LlmProviderPort` per `ADR-007`).
   - **1 Unified Partner App (`Aarogya Partner`):**
     - Single Flutter partner experience for ambulance drivers/crew (`vahan`) and verified nurses/EMTs/DMLT phlebotomists (`seva`), enabling one verified clinical worker to earn predictable commute-matched Home/ShravnCare income while opting into paid Clinical Rapid-Response standby.
   - **2 Distinct Consumer Front-Doors (Zero Brand Confusion):**
     - **`Aarogya Vahan`** — Emergency & institutional patient transport (hospitals, fleets, solo owners, patients).
     - **`ShravnCare by Aarogya Seva`** — Phone-first senior parent care (zero app required for elderly parents; WhatsApp/web AutoPay + live health reports for NRI/out-of-city children).
   - **Bidirectional Cross-Vertical Bridges:**
     - **`Seva → Vahan` (1-Tap ALS Escalation):** A visiting nurse or rapid-response clinician detecting a red-flag vital/ECG escalates with 1 tap into `AarogyaVahan` dispatch, automatically attaching a structured clinical handoff packet (vitals, ECG PDF, timeline, medications).
     - **`Vahan → Seva` (48-Hr Post-Discharge Recovery Upsell):** Completed hospital-discharge / non-emergency transfers trigger an opt-in WhatsApp offer for a 5-Visit Post-Surgery Dressing Pack (`₹2,999`), 5-Day Injection Pack (`₹1,999`), or ShravnCare plan.

4. **Ring-Fence & Defer High-Liability / Grant-Dependent Tracks:**
   - **Deferred to a separate future Govt/CSR Section 8 (non-profit) entity:**
     - Unlicensed **Tier 1–2 lay-volunteer AI medical triage** (`Raksha Setu` Recruit/Responder tiers) due to BNS Section 106 (causing death by negligence) and vicarious clinical liability.
     - Nighttime **women's safety escort dispatch (`Raksha Doot`)** due to Nirbhaya Fund / state police integration timelines and nighttime physical-safety liability.

## Consequences

**Easier:**
- Tricity `AarogyaVahan` launch stays 100% focused with zero scope creep, while `seva` inherits production-hardened auth, RLS, billing, GST, UPI AutoPay, and WhatsApp infrastructure on Day 1.
- Single Razorpay account (`ADR-004`) handles all `seva` visits, bundles, and ShravnCare subscriptions without Razorpay Route split-pay or drug-licensing overhead.
- Clinical supply unit economics stay high (48–61% net margins) with legally defensible PNRC/HNC-licensed practitioners + Group Medical Indemnity Insurance.

**Harder:**
- Requires direct B2B surgical kit wholesale procurement and CBWTF bio-medical waste pickup agreements in Chandigarh, Mohali, and Panchkula before `seva` pilot launch.
- ShravnCare value proposition must emphasize **dedicated family nurse continuity, NABL labs, pill-box audits (organizing existing home medicines), 30-min MBBS red-flag calls, and priority `AarogyaVahan` ALS escalation** rather than discounted medicine delivery.

**Off the table:**
- Any B2C medicine retailing, chemist split-billing, or Schedule H/X prescription fulfillment.
- Onboarding full-time government hospital staff (PGIMER, GMCH-32, GMSH-16).
- Deploying unverified/lay volunteers for AI-guided clinical interventions under the commercial operating entity.
