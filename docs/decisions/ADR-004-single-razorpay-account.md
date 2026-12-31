# ADR-004 — Single Razorpay Account (Marketplace Model)

**Date:** 2026-06-01
**Status:** Accepted
**Deciders:** Rohit Kuthiala (founder), architecture review

---

## Context

AarogyaVahan collects trip payments from patients and pays out to operators/institutions. There are two architectural models for this:

**Pass-through model:** Each institution has its own Razorpay account. Patient pays the institution directly. AarogyaVahan bills the institution separately (subscription, platform fee). AarogyaVahan never touches the money.

**Marketplace model:** AarogyaVahan has a single Razorpay account. Patient pays AarogyaVahan. AarogyaVahan settles the operator's share periodically (minus platform fee, subscription deduction if enabled, cash fee recovery). AarogyaVahan is the payment intermediary.

The predecessor attempted a pass-through model but never implemented per-institution Razorpay keys — so payments never actually worked (documented as Root Cause RC1-adjacent in forensics).

## Decision

Use the **marketplace model**: a single AarogyaVahan Razorpay account collects all trip payments. Operators are paid out via settlement batches at a configurable cadence.

This means:
- AarogyaVahan is the merchant of record for all trip payments
- The platform can deduct platform fees, cash fee recovery, and (optionally) subscription charges from settlement — net settlement is always non-negative
- One webhook endpoint handles all payment events
- Per-institution Razorpay keys are never issued or stored

## Consequences

**Easier:**
- One reconciliation job covers all payments
- Platform can enforce settlement rules (no negative payout, subscription deduction) without operator cooperation
- Cash trip platform fee recovery is mechanical (deduct from next settlement) — no separate invoice required in most cases
- Regulatory: AarogyaVahan is clearly the payment intermediary; GST and TDS obligations are centralised

**Harder:**
- AarogyaVahan holds float (collected payments pending settlement) — requires treasury/escrow compliance attention at scale
- Settlement payout infrastructure required (Razorpay payouts / NEFT / IMPS to operator bank accounts)
- Disputes: if a patient disputes a Razorpay payment, AarogyaVahan is the respondent — not the institution

**Off the table:**
- Per-institution Razorpay keys — rules out pass-through model; adds significant onboarding complexity; requires each institution to have a Razorpay account

## Alternatives considered

| Alternative | Why considered | Why rejected |
|---|---|---|
| Pass-through (per-institution keys) | Institution has full payment control; AarogyaVahan never holds money | Complex onboarding (institution must have Razorpay account); platform fee collection becomes a separate billing flow; never successfully implemented in MVP |
| Razorpay Route (marketplace with route feature) | Razorpay's built-in split payment to sub-merchants | Requires each operator to be onboarded as a Razorpay sub-merchant; does not eliminate the single-account choice; adds Razorpay dependency for settlements |
