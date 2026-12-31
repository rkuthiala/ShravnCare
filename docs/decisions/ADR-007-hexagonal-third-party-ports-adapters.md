# ADR-007 — Hexagonal 3rd-Party Ports & Adapters

**Date:** 2026-12-27
**Status:** Accepted
**Deciders:** Rohit Kuthiala (founder), CTO architecture review

---

## Context

AarogyaVahan depends on multiple external providers for payments, OTP/SMS, push notifications, email, WhatsApp, maps/routing, AIS-140 hardware telematics, object storage, secrets, and future AI triage. In the predecessor MVP, vendor SDKs and HTTP calls were mixed directly into service logic, causing tight vendor lock-in, untestable business logic, and fragile failover behavior (PM-10).

## Decision

Enforce a **strict Hexagonal (Ports & Adapters) boundary** for every external / 3rd-party touchpoint:

1. **Typed Ports (`apps/api/app/ports/*.py`):** Every external capability is defined as a Python `typing.Protocol` with explicit, vendor-neutral request/response DTOs (zero `Any` types).
2. **Isolated Adapters (`apps/api/app/adapters/<provider>/`):** Concrete provider implementations live exclusively under `apps/api/app/adapters/<provider>/`. Every port MUST have both:
   - A **Production Adapter** (real provider integration), and
   - A **Fake / In-Memory Test Adapter** (`apps/api/app/adapters/fakes/`) used in unit and integration tests without network calls.
3. **Composition Root (`apps/api/app/container.py`):** Adapters are instantiated and injected into module services at application startup based on environment settings.

### Mandatory Ports Inventory

| Port (`apps/api/app/ports/`) | Production Adapter (`apps/api/app/adapters/`) | Swappable Target / Notes |
|---|---|---|
| `PaymentGatewayPort` | `razorpay/` | Swappable to Cashfree / PayU; handles orders, webhook HMAC verification, refunds, mandates |
| `SmsProviderPort` | `msg91/` + secondary failover adapter | Circuit-breaker failover (PM-10); never logs OTPs |
| `PushNotificationPort` | `fcm/` | Firebase Cloud Messaging push only (Firestore retired) |
| `EmailProviderPort` | `ses/` | AWS SES transactional email & invoices |
| `WhatsAppProviderPort` | `whatsapp/` | Meta Cloud API / BSP adapter (Phase 2+ / future) |
| `GeoRoutingPort` | `google_maps/` (or `mapmyindia/` / `osrm/`) | Distance matrix, ETA, geocoding |
| `TelematicsIngestPort` | `ais140/` | Hardware GPS payload normalization & argon2id device auth (ADR-005) |
| `ObjectStoragePort` | `s3/` (local: `minio/` or filesystem fake) | Presigned URLs for KYC docs, invoices, telemetry archives |
| `SecretsProviderPort` | `aws_secrets/` (local: `env_secrets/`) | Production Secrets Manager vs local `.env` |
| `LlmProviderPort` | `llm/` (future) | Future Asha voice assistant / Raksha Setu triage |

### Automated Enforcement

1. **`import-linter` contract (`.importlinter`):** Forbids `apps/api/app/modules/**` from importing `apps/api/app/adapters/**` or third-party vendor SDKs.
2. **`scripts/check-phase-gate.py` (Phase 2+):** AST import check fails CI if any module under `apps/api/app/modules/**` directly imports `razorpay`, `boto3`, `botocore`, `firebase_admin`, `googlemaps`, `twilio`, or `sentry_sdk` (observability/Sentry is bootstrapped exclusively in `app/main.py` / `app/telemetry.py`).

## Consequences

**Easier:**
- Provider swaps (e.g., Razorpay → Cashfree, MSG91 → secondary SMS, Google Maps → MapMyIndia) require writing one new adapter and changing one wiring line in `container.py`, with zero changes to domain logic.
- Business logic tests run fast, offline, and deterministically against in-memory fake adapters.
- Failover, circuit breakers, and retry policies sit cleanly at the adapter boundary.

**Harder:**
- Small upfront boilerplate per external integration (Protocol + DTO + prod adapter + fake adapter).
- Developers must resist importing `boto3` or `firebase_admin` inside a quick service helper.

**Off the table:**
- Direct vendor SDK imports inside `apps/api/app/modules/**`.
- Provider-specific exception types leaking past a Port interface (adapters translate vendor errors into domain port errors).

## Alternatives considered

| Alternative | Why considered | Why rejected |
|---|---|---|
| Direct SDK imports inside modules | Faster initial prototyping | Vendor lock-in, brittle monkey-patching in tests, repeats MVP coupling and breaks PM-10 failover |
| Generic untyped `dict` wrappers | Less DTO boilerplate | Violates zero-`Any` rule and hides contract drift until runtime |
