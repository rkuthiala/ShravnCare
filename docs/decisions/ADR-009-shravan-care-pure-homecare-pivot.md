# ADR-009: Strategic Pivot to Pure ShravnCare Home & Elderly Care Platform (Hard-Detach `vahan`)

**Status:** Accepted  
**Date:** 2026-12-30  
**Deciders:** CEO / Founder, 4-Agent Fresh CXO + Skeptic Panel  
**Supersedes:** Dual-vertical active deployment in ADR-006/ADR-008 (preserves `archive/aarogyavahan-v1`)

## Context
Live 2025–2026 Indian healthcare market research and two independent 4-agent CXO + Skeptic boardroom reviews established:
1. India Home Healthcare (\$6.4B–\$12B+, 9.4%–13.2% CAGR) is 2–4x larger with 2–3x higher gross margins (25–40%) and recurring LTV than Ambulance EMS (\$1.7B–\$5.5B, 5–6% CAGR, 10–15% take rate).
2. Operating a live ambulance dispatch/fleet business alongside homecare doubles Year-1 burn (₹1.4–1.8 Cr vs ₹55–75L) due to 24/7 dispatchers, fleet KYC, AIS-140 compliance, and hospital receivable cycles.
3. Upstream homecare acquisition is owned by Hospital Discharge Desks and Treating Doctors (24–48h pre-discharge), not ambulance crews. Downstream emergency transport is best handled as a **paid multi-vendor SLA utility** behind a hexagonal port rather than an in-house fleet.

## Decision
1. **Archive First:** Preserve the complete verified AarogyaVahan v1 codebase at branch and annotated tag `archive/aarogyavahan-v1` (commit `3cd8201`).
2. **Hard-Detach `vahan`:** Remove all ambulance fleet, booking, dispatch, AIS-140, driver/EMT modules, routes, UI consoles, landing sections, mobile driver/ambulance screens, and dead ambulance DB schema from the active repository.
3. **Pure ShravnCare Core:** Refocus the entire platform on **ShravnCare**:
   - **6-Pillar Clinical Catalog** (4 Live V1: Skilled Nursing, Long-Term Elder & Neuro-Geriatric Care, Post-Surgical & Neuro Physiotherapy, Home Diagnostics & Point-of-Care Monitoring; 2 Partner-Escalated Phase 2: Step-Down ICU-at-Home, Oncology Palliative & High-Acuity Chronic Care; hard exclusion of V1 HRT).
   - **Hexagonal `ExternalTransportPartnerPort` (ADR-007):** Hybrid REST/Webhook + WhatsApp/Phone fallback adapters, DB-persisted Dual-Vendor Auto-Failover (3-min confirm timeout / >15-min ETA → Vendor B + immutable SLA breach log), Daytime Clinical Desk (07:00–19:00 IST) vs After-Hours (19:00–07:00 IST) automated escalation.
   - **NMC-Compliant Dual Ledgers:** Separate Freelancer/Gig Medical Professional Service-Fee Ledger (verifiable clinical artifact required, TDS 194J/GST metadata, T+0 hook, hardcoded NMC doctor referral-commission block) and B2B Institutional/Transport Partner Attribution + Day-7 Retention Payout Ledger (doctor orders analytics-only; GST-verified B2B payouts strictly after Day-7 paid retention).

## Consequences
- **Positive:** 55–60% lower Year-1 OpEx, 100% engineering & GTM focus on high-LTV home/elderly care, clean Postgres 16 schema with zero dead fleet tables, strict NMC and DPDP 2025 compliance by construction.
- **Reversible Safety Net:** All AarogyaVahan v1 code remains permanently accessible at `archive/aarogyavahan-v1`.
