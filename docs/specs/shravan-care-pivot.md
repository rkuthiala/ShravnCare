# ShravnCare Pivot: Hard-Detach `vahan` & Pure Home/Elderly Care Platform (Platinum-95)

**Status:** Approved & In Execution  
**Date:** 2026-12-30  
**Archive Anchor:** Branch & annotated tag `archive/aarogyavahan-v1` at commit `3cd8201`  
**Related ADRs:** ADR-001, ADR-002, ADR-007, ADR-008, ADR-009

---

## 1. Problem & Goal
Live 2025–2026 Indian market data and our 4-agent CXO + Skeptic Panel confirmed that:
- India Home Healthcare (\$6.4B–\$12B+, 9.4%–13.2% CAGR) is 2–4x larger and 2x faster-growing than Ambulance EMS (\$1.7B–\$5.5B, 5%–6.3% CAGR).
- Operating a live ambulance fleet/dispatch business alongside homecare adds ₹80L–₹1.1 Cr/yr in 24/7 dispatchers, fleet KYC, AIS-140 hardware compliance, and thin 10–15% take rates.
- **Goal:** Hard-detach all `vahan` / ambulance-aggregator modules, routes, tables, UI screens, and copy from the active codebase (preserving 100% history in `archive/aarogyavahan-v1`), and upgrade **ShravnCare** into a pure, Platinum-95 Home & Elderly Care platform with:
  1. A focused **6-Pillar Clinical Catalog** (4 Live V1 + 2 Partner-Escalated Phase 2, zero V1 HRT).
  2. Pure Hexagonal **`ExternalTransportPartnerPort`** (ADR-007) with Hybrid REST/Webhook + WhatsApp/Phone fallback, DB-persisted **Dual-Vendor Auto-Failover** (3-min confirm timeout / >15-min ETA), immutable SLA breach audit log, and **Daytime Clinical Desk (07:00–19:00 IST)** vs **After-Hours (19:00–07:00 IST) Automated Escalation**.
  3. **NMC-Compliant Dual Ledger Architecture** (DB-persisted, integer `*_paise BIGINT`):
     - **Freelancer / Gig Medical Professional Service-Fee Ledger** (verifiable `clinical_artifact_id`, TDS Sec 194J / GST metadata, T+0 payout eligibility hook, hardcoded NMC doctor referral-commission block).
     - **B2B Institutional & Transport Partner Attribution + Day-7 Payout Ledger** (analytics-only doctor order attribution with zero doctor commission; automated GST-backed payouts exclusively for B2B Institutions & Transport Agencies gated on Day-7 paid retention).

## 2. Stack & Architecture Gate
- **Architecture:** Modular Monolith + Pure Hexagonal Ports & Adapters (FastAPI + SQLAlchemy 2 Async + PostgreSQL 16 FORCE RLS + Redis 7 + React 18/Vite/Tailwind/TanStack Query + Flutter mobile).
- **Deterministic vs. Runtime AI Allocation:**
  - **Tier 0–3 Deterministic Logic: 100% of critical clinical, escalation, failover, NMC compliance, and financial ledger paths** (0% runtime LLM in emergency routing, billing, TDS/GST, NMC guards, or Day-7 payout gates).
  - **Runtime AI:** 0% in V1 core paths (purely optional future assistive summaries behind `LlmPort`, never in decision loops).

## 3. In Scope / Out of Scope
- **In Scope:**
  - Archive branch + annotated tag `archive/aarogyavahan-v1`.
  - Complete removal of `modules/fleet`, `modules/booking`, `modules/dispatch`, `adapters/ais140`, `verticals/registry.py` dual-mode `ENABLED_MODULES` branching, ambulance UI consoles (`dispatch`, `fleet`), ambulance landing sections, ambulance mobile screens, and dead ambulance DB schema.
  - Clean PostgreSQL 16 migration (`0001_shravan_care_core.py`) with zero dead ambulance-fleet tables, `ENABLE + FORCE ROW LEVEL SECURITY` on all tenant tables, append-only triggers on immutable ledgers/audit/SLA-breach logs.
  - 6-Pillar Clinical Catalog (4 Live V1 + 2 Partner-Escalated Phase 2, zero HRT).
  - `ExternalTransportPartnerPort` + Hybrid adapters (REST/Webhook + WhatsApp/Phone fallback) + Dual-Vendor Auto-Failover state machine + Daytime/After-Hours IST routing + Calm Family "Emergency Escalation" UI view.
  - NMC-Compliant Freelancer Gig Service-Fee Ledger + B2B Institutional/Transport Attribution & Day-7 Payout Ledger.
  - Platinum-95 gates: ≥95% real line coverage (backend + frontend, 0 ignore pragmas), 3 planted-bug mutation proofs (`block-verification`), `sloplint` 0/0/0, 0 em/en dashes, 0 engineering jargon, `ux-review` 12/12 + Blind Visual Jury `>= 9.0/10`, 100% 40-char SHA-pinned CI workflows, `security-audit`, `diff-security-scan`, `system-completeness-matrix`, and live Colab PostgreSQL 16 E2E.
- **Out of Scope:**
  - Any ambulance fleet management, AIS-140 hardware ingestion, driver shift/offer dispatch, or "Uber for Ambulances" features.
  - Any Menopause MHT, Male TRT, or IVF HRT services in V1.
  - Medicine delivery (permanently excluded per ADR-008).

## 4. Business-Logic Invariants (Hardcoded & Mutation-Tested)
1. **Zero V1 HRT Invariant:** Clinical catalog rejects or excludes any `hrt` / `mht` / `trt` / `ivf_hormone` service code; only the 4 Live V1 pillars allow self-serve checkout, while Pillars 5–6 (`step_down_icu`, `oncology_palliative`) reject self-serve checkout and route strictly to clinical escalation/inquiry.
2. **Dual-Vendor Auto-Failover Invariant:** An escalation starts with Vendor A (`primary`). If dispatch confirmation is not received within **180 seconds (3 minutes)** OR Vendor A's reported ETA exceeds **15 minutes**, the state machine transitions atomically to Vendor B (`secondary`), records an immutable `sla_breach_audit_logs` row (UPDATE/DELETE blocked by DB trigger), and notifies the family/NRI payer.
3. **IST Operating-Hours Routing Invariant:** Between `07:00` and `19:00` IST (`Asia/Kolkata`), escalations route through `daytime_clinical_desk`; between `19:00` and `07:00` IST, escalations route through `after_hours_automated_dual_vendor` with immediate family/NRI alert and digital clinical summary handoff.
4. **NMC Doctor Referral Commission Block:** The Freelancer Gig Service-Fee Ledger MUST raise `NmcComplianceViolationError` (HTTP 422) on any attempt to record a referral commission, per-patient finder's fee, or fee-split for a registered doctor (`l4_mbbs` / `doctor`). Every valid gig payout MUST reference a non-empty verifiable `clinical_artifact_id` (`care_plan`, `consult_note`, `vitals_rpm_review`, `escalation_supervision`, `geofenced_visit_biowaste`), compute integer-paise TDS Sec 194J (10% = 1000 bp) and GST metadata, and gate T+0 payout eligibility on artifact verification.
5. **B2B Attribution & Day-7 Retention Payout Gate:** Doctor clinical orders are recorded strictly as `analytics_only` (`payout_eligible = False`, `payout_paise = 0`). Automated payouts are permitted ONLY for formal `b2b_institution` or `transport_agency` partner accounts with a valid 15-char GSTIN, and ONLY when `paid_retention_days >= 7` (rejecting Day 0–6 payouts with `RetentionGateError` / HTTP 422). Zero upfront cash or off-book EMT UPI payouts.
6. **Hexagonal Purity & Money-as-Paise:** Zero `app.adapters` or third-party vendor SDK imports in `app.modules/**` or `app.ports/**` (enforced by `.importlinter`). Zero `float` or `Decimal` in financial/ledger/pricing modules (integer `*_paise BIGINT`, `*_bp` basis points only).

## 5. Ordered Task Plan
- **Checkpoint 1:** Archive `archive/aarogyavahan-v1` (branch + annotated tag), lock ADR-009 & spec.
- **Checkpoint 2:** Hard-detach `vahan` across `apps/api`, `apps/web`, `apps/landing`, `apps/mobile`, `.importlinter`, `scripts/check-phase-gate.py`, and DB migrations (`0001_shravan_care_core.py`).
- **Checkpoint 3:** Implement 6-Pillar Clinical Catalog, Hexagonal `ExternalTransportPartnerPort` + Hybrid Adapters + Dual-Vendor Failover State Machine + IST Routing, and NMC-Compliant Dual Ledgers (DB-persisted in PG16 with FORCE RLS + append-only triggers).
- **Checkpoint 4:** Export OpenAPI, regenerate `apps/web/src/api/generated.ts`, rebuild pure ShravnCare Web Console + Landing Page + Mobile app (zero AarogyaVahan copy, zero em/en dashes, zero engineering jargon).
- **Checkpoint 5:** Drive real coverage ≥95% on BOTH `apps/api` (`--cov-fail-under=95`) and `apps/web` (`thresholds: { lines: 95 }`) with 0 ignore pragmas + 3 `block-verification` planted-bug mutation proofs.
- **Checkpoint 6:** Run `sloplint` (0/0/0), `ux-review` (12/12 + Blind Visual Jury `>= 9.0/10`), CI SHA-pinning & security scans (`security-audit`, `diff-security-scan`), `system-completeness-matrix`, and unmocked live Colab PG16 E2E (`colab.exe stop --all` + empty sessions proof).
