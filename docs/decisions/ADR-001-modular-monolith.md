# ADR-001 — Modular Monolith over Microservices

**Date:** 2026-06-01
**Status:** Accepted
**Deciders:** Rohit Kuthiala (founder), architecture review

---

## Context

AarogyaVahan is being rebuilt after a failed MVP. The MVP died partly because of imagined service boundaries with no integration contracts — three conceptual backends, no actual working API (Root Cause RC2 in `docs/forensics/04-autopsy.md`).

The system has 9 logical modules with clearly different scaling profiles: Dispatch (latency-critical, needs to scale with trip volume) and Billing (batch, correctness-critical, PCI-adjacent) are the most extreme. The initial team is small (1–3 engineers). The market is unproven — the system may need to be restructured significantly based on what actually gets used.

Emergency-grade latency (ambulance dispatch) favours in-process calls over network hops for the dispatch hot path.

## Decision

Build a **modular monolith**: one deployable backend service structured as 9 internal modules with hard import boundaries enforced by import-linter in CI. Cross-module communication in the same process uses defined service interfaces; reactions use the outbox event pattern.

Dispatch and Billing are the extraction candidates when (not if) scale demands it — the seams are designed to be real from day one.

## Consequences

**Easier:**
- Single deployment unit means no service mesh, no distributed tracing required to understand a single request, no network-level contract testing between modules
- Transactional consistency: a booking state change + outbox event in one DB transaction, not a distributed saga
- Debugging: one log stream, one process to attach to

**Harder:**
- Dispatch and Billing cannot scale independently until extracted — this is the first extraction point when traffic data shows the need
- A bug in any module can crash the entire API process (mitigated by health checks + ECS auto-recovery)

**Off the table:**
- Per-module independent deployment (requires extraction)
- Per-module technology choice (all modules are Python/FastAPI)

## Alternatives considered

| Alternative | Why considered | Why rejected |
|---|---|---|
| Full microservices from day one | Industry norm for "scalable" systems; Dispatch and Billing have different scaling profiles | Team size doesn't support the operational overhead; the MVP died of integration debt — adding more service boundaries would repeat the root cause; no traffic data to justify pre-emptive splitting |
| Serverless (Lambda per module) | Low ops overhead for a small team | Cold starts are incompatible with emergency-grade dispatch latency; local development complexity high; no advantage over Fargate at current scale |
