# ADR-005 — Dual GPS Streams: Phone Primary, AIS-140 Fallback

**Date:** 2026-06-01
**Status:** Accepted
**Deciders:** Rohit Kuthiala (founder), architecture review

---

## Context

Ambulance GPS tracking serves two purposes:
1. **Operational:** Real-time vehicle location for dispatching, patient tracking, distance-for-fare computation
2. **Regulatory:** Government of India AIS-140 mandate requires all commercial/emergency vehicles to have a hardware GPS device (Vehicle Location Tracking device) installed and transmitting

The cheapest and fastest implementation is driver-phone GPS: no hardware cost, higher update frequency (1–3s), available immediately at launch. But phone GPS has failure modes: phone battery dies, driver turns off location, phone GPS accuracy degrades indoors.

AIS-140 hardware is a separate GPS device physically installed in the vehicle. It transmits at 10–30s intervals and is independent of the driver's phone. It is mandatory for compliance but cannot be used as the primary stream due to lower update frequency.

The predecessor tracked GPS via phone only and had no AIS-140 integration.

## Decision

Implement **two GPS input streams** with a priority switchover:

1. **Phone GPS (primary):** Driver's mobile app sends GPS heartbeats every 1–3 seconds to `POST /v1/gps/heartbeat` with `source=phone`
2. **AIS-140 hardware (fallback):** Hardware device transmits to a separate ingestion endpoint at 10–30s intervals with `source=ais140`

Switchover logic (server-side):
- If last phone heartbeat is < 15 seconds old → use phone GPS as authoritative position
- If phone has been silent for ≥ 15 seconds AND AIS-140 heartbeat is recent → switch to AIS-140 as authoritative source
- Both streams write to the same `driver_heartbeats` table with a `source` column

Compliance:
- New vehicles have a 45-day grace period to integrate AIS-140 hardware (from vehicle activation date)
- After 45 days without AIS-140 heartbeats: vehicle flagged `ais140_compliance_blocked`; soft block (vehicle can still be dispatched, but compliance warning raised for operator and platform ops)

## Consequences

**Easier:**
- Launch is not blocked by AIS-140 hardware procurement/installation (phone GPS suffices operationally)
- Higher update frequency (1–3s) for patient-facing tracking and distance computation
- AIS-140 compliance path is built but not a day-1 blocker

**Harder:**
- Two ingest endpoints to maintain
- Switchover logic must be correct (15s threshold is a judgment call; must be configurable in settings)
- AIS-140 integration varies by hardware vendor — ingestion endpoint must be flexible about payload format

**Off the table:**
- Phone-only GPS (no compliance path) — fails GOI AIS-140 mandate as fleet scales
- AIS-140-only GPS — insufficient update frequency for real-time patient tracking and fare calculation

## Alternatives considered

| Alternative | Why considered | Why rejected |
|---|---|---|
| Phone only | Zero hardware cost; available immediately | No compliance path for AIS-140 mandate; single point of failure (phone battery / location off) |
| AIS-140 only | Compliance-first | 10–30s update frequency is too slow for real-time tracking and accurate fare distance; requires hardware before any vehicle can operate |
| Third-party fleet tracking SaaS | Managed GPS solution | Vendor dependency; data residency concerns (DPDP Act); cost scales with fleet; less control over real-time WebSocket feed |
