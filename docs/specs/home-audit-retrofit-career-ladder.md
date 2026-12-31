# ShravnCare Phase 2 Spec: Senior Home Safety Audit, Turnkey Retrofit Execution & 4-Tier Caregiver Career Ladder

> **Status:** Locked (`spec-conductor` + `operational-determinism-audit`)  
> **Branch:** `feat/shravan-home-audit-and-career-ladder`  
> **Architecture:** Pure Hexagonal Domain Cores (0% runtime AI, 0 framework/ORM/vendor imports in domain files), Integer `*_paise BIGINT` & `*_bp` math only, PostgreSQL 16 `ENABLE + FORCE ROW LEVEL SECURITY`.

---

## 1. Strategic & Operational Goals

1. **Negative-CAC NRI Entry Wedge (Senior Home Safety & Fall-Risk Audit):**
   - Fixed price: **₹999** (`99900` paise).
   - **100% Retainer Credit:** When the household subscribes to any Month-1 Elder Care Retainer within **30 days** of audit completion, deterministically apply a **₹999 (`99900` paise)** credit once (DB-enforced `UNIQUE (tenant_id, audit_id)` prevents double-crediting).
   - Dual Clinical Rubric:
     - **CDC STEADI (*Stay Independent* 12-Item Fall-Risk Screen):** 12 deterministic yes/no items (Items 1 & 2 weighted `2` points each per official CDC STEADI rubric, Items 3–12 weighted `1` point each, max `14`). Score `>= 4` deterministically flags `HIGH_FALL_RISK`.
     - **HSSAT India-Adapted 8-Domain Environmental Audit:**
       1. `BATHROOM` (wet marble/granite floors, Grade-304 SS grab bars, commode height)
       2. `BEDROOM` (bed height, assist rail, night path lighting)
       3. `HALLWAY_THRESHOLDS` (door sills, loose rugs/wires)
       4. `STAIRCASES_BALCONIES` (bilateral handrails, balcony grills)
       5. `KITCHEN_UTILITY` (safe reach height, gas/geyser shutoff)
       6. `LIVING_ROOM` (seating stability, glare, walkway clearance)
       7. `ENTRANCE_STRETCHER_ACCESS` (emergency stretcher clearance, ramp/lift access)
       8. `MEDICAL_POWER_BACKUP` (inverter/UPS backup for oxygen concentrator / BiPAP)
   - Generates a deterministic **0–100 Safety Score**, Red/Amber/Green room hazard cards, magic-byte validated private hazard photos (JPEG/PNG/WEBP, `<= 5 MB`, zero external URLs), and an **HMAC-SHA256 signed shareable NRI report token** (7-day TTL, anti-IDOR enforced).

2. **Turnkey Retrofit Execution Engine (Zero-Inventory Partner Model):**
   - 3 Standardized NRI Retrofit Packs (integer `*_paise` + 18% GST integer floor division):
     - `BATHROOM_FALL_PROOF`: ₹9,999–₹14,999 (default standard pack `1199900` paise = ₹11,999, configurable within `999900..1499900` paise)
     - `WHOLE_HOME_MOBILITY_NIGHT`: ₹16,999–₹24,999 (default standard pack `1999900` paise = ₹19,999, configurable within `1699900..2499900` paise)
     - `CUSTOM_OT_RETROFIT`: Itemized BOM generated deterministically from Red/Amber audit hazards.
   - Strict State Machine: `QUOTED -> APPROVED_PAID -> PARTNER_DISPATCHED -> COMPLETED_VERIFIED`.
   - **Hardcoded Clinical Liability Guard (`HTTP 422 ANCHOR_LOAD_TEST_PROOF_REQUIRED`):** Any retrofit containing grab bars or wall-mounted rails MUST reject transitioning to `COMPLETED_VERIFIED` unless BOTH:
     - At least one `BEFORE` and one `AFTER` photo are attached, AND
     - At least one `ANCHOR_BOLT_LOAD_TEST` (Concrete/Solid-Wall Anchor-Bolt & Load-Test Proof) photo is attached.

3. **Year-1 Hybrid Training Tie-Up & 4-Tier Caregiver Career Ladder:**
   - Asset-light accredited **HSSC / NSDC / INC / Private Hospital Academy** partner registry.
   - Practical SOP micro-certifications (`WOUND_CARE`, `DEMENTIA_CARE`, `CATHETER_RYLES`, `VITALS_RPM`, `GERIATRIC_FOUNDATION`, `RN_CLINICAL_LEAD`) with verified certificate numbers and expiry timestamps.
   - **Automated Certificate Expiry Gate:** Expired required certificates automatically pause tier-eligible dispatch (`dispatch_paused_cert_expiry = True`) until renewed.
   - **4-Tier Deterministic Ladder (Integer Basis-Point Pay Multipliers):**
     - `TIER_1_AIDE`: `10000` bp (`1.00×`, base)
     - `TIER_2_GERIATRIC_SPECIALIST`: `11500` bp (`+15%`, requires `>= 20` verified visits + `>= 2` active SOP micro-certs)
     - `TIER_3_SKILLED_RN`: `12500` bp (`+25%`, requires `>= 50` verified visits + active `RN_CLINICAL_LEAD` + `>= 3` active SOP certs)
     - `TIER_4_LEAD_COORDINATOR`: `14000` bp (`+40%`, requires `>= 100` verified visits + active `RN_CLINICAL_LEAD` + all 4 core SOP certs)
   - **Sponsored Upskilling Credit Ledger (Append-Only, Integer `*_paise`):**
     - Verified in-app visits accrue non-cash training credits (`5000` paise = ₹50/visit).
     - Redeemable **ONLY** toward an active accredited training partner (`PARTNER_REDEMPTION` requires valid `training_partner_id`; cash payout rejected).
     - Going off-platform (`OFF_PLATFORM_FORFEITURE`) zeros remaining accrued credits via append-only offsetting entry and resets pay multiplier to `10000` bp (`TIER_1_AIDE`).

---

## 2. Database Schema (`0002_home_audit_retrofit_ladder`)

10 new tenant-scoped tables, all with `ENABLE + FORCE ROW LEVEL SECURITY` and `tenant_isolation_*` policies:
- `home_safety_audits`
- `home_audit_hazards`
- `home_audit_photos`
- `home_audit_retainer_credits` (`UNIQUE (tenant_id, audit_id)`)
- `retrofit_orders`
- `retrofit_proof_photos`
- `training_partners`
- `caregiver_career_profiles` (`UNIQUE (tenant_id, practitioner_id)`)
- `caregiver_certifications`
- `upskilling_credit_ledger` (append-only DB trigger `prevent_append_only_mutation`)

---

## 3. API Surface (`/v1/seva/...`)

- `POST /v1/seva/home-audits` — Create & deterministically score CDC STEADI + HSSAT 8-domain audit (₹999 fee).
- `GET /v1/seva/home-audits` — List tenant audits.
- `GET /v1/seva/home-audits/{audit_id}` — Fetch full audit with hazards, photos, and credit status.
- `POST /v1/seva/home-audits/{audit_id}/photos` — Multipart hazard photo upload (magic-byte JPEG/PNG/WEBP, `<= 5 MB`, private storage key).
- `POST /v1/seva/home-audits/{audit_id}/share-token` — Issue HMAC-SHA256 signed NRI report token (7-day TTL).
- `GET /v1/seva/home-audits/report/{token}` — Public DPDP-safe NRI Home Readiness Report view (HMAC + expiry + anti-IDOR verified).
- `POST /v1/seva/home-audits/{audit_id}/apply-retainer-credit` — Apply single-use 30-day ₹999 credit to a Month-1 Elder Care Retainer subscription.
- `POST /v1/seva/retrofits` — Create turnkey retrofit quote (`BATHROOM_FALL_PROOF`, `WHOLE_HOME_MOBILITY_NIGHT`, or `CUSTOM_OT_RETROFIT`).
- `GET /v1/seva/retrofits` — List retrofit orders.
- `POST /v1/seva/retrofits/{order_id}/approve` — Transition `QUOTED -> APPROVED_PAID`.
- `POST /v1/seva/retrofits/{order_id}/dispatch` — Transition `APPROVED_PAID -> PARTNER_DISPATCHED`.
- `POST /v1/seva/retrofits/{order_id}/proof-photos` — Multipart upload (`BEFORE`, `AFTER`, `ANCHOR_BOLT_LOAD_TEST`, magic-byte validated).
- `POST /v1/seva/retrofits/{order_id}/complete` — Transition `PARTNER_DISPATCHED -> COMPLETED_VERIFIED` (enforces `HTTP 422 ANCHOR_LOAD_TEST_PROOF_REQUIRED`).
- `POST /v1/seva/career/partners` — Register accredited HSSC/NSDC training partner.
- `GET /v1/seva/career/partners` — List accredited training partners.
- `POST /v1/seva/career/practitioners/{practitioner_id}/certifications` — Record verified practical SOP certification.
- `POST /v1/seva/career/practitioners/{practitioner_id}/evaluate` — Deterministically evaluate tier, pay multiplier, and certificate expiry dispatch pause.
- `POST /v1/seva/career/practitioners/{practitioner_id}/credits/accrue` — Accrue non-cash upskilling credits for verified in-app visit.
- `POST /v1/seva/career/practitioners/{practitioner_id}/credits/redeem` — Redeem credits toward accredited training partner only.
- `POST /v1/seva/career/practitioners/{practitioner_id}/forfeit` — Off-platform forfeiture of credits and tier multiplier.
- `GET /v1/seva/career/practitioners/{practitioner_id}` — Fetch full caregiver career profile, certifications, expiry alerts, and credit balance.

---

## 4. Verification & Acceptance Criteria (Platinum-95)

- `import-linter`: 0 broken (including new pure-domain isolation contract for `home_audit.py`, `retrofit.py`, `career_ladder.py`).
- Backend & Web real line coverage: `>= 95%`, **0** ignore pragmas.
- 4 `block-verification` planted-bug mutation proofs passing cleanly.
- `operational-determinism-audit`: `>= 9.0/10` universal, `>= 9.5/10` on Safety, Money, and Privacy.
- `sloplint.mjs`: `0 FAIL / 0 REFLEX / 0 WARN`; 0 visible em/en dashes; 0 engineering jargon.
- Blind Visual Jury (`ux-review`): `>= 9.0/10` across all 4 dimensions at 1440px Desktop and 390px Mobile + 12/12 Pre-Ship Gate.
- Live Colab Postgres 16: `alembic upgrade head` (`0001 -> 0002`) -> `downgrade -1` -> `upgrade head`, `FORCE RLS` cross-tenant & fail-closed proof, append-only trigger proof, and E2E API verification.
