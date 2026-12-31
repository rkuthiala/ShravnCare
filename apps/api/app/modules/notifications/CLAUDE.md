# Module: `notifications`

**Layer:** Layer 1 Shared Platform Core (above `billing`, below `audit`).

## Public Interface
- `sms.py`: `SmsChannel` (wraps `SmsProviderPort`).
- `push.py`: `PushChannel` (wraps `PushNotificationPort`).
- `service.py`: `NotificationsService` — bilingual `en`/`hi` templates + idempotent `(source_event_id, template_key, user_id)` delivery across SMS, Push, Email, WhatsApp via typed ports.
- `consumers.py`: `OutboxNotificationConsumer` — consumes `OutboxRecordDTO` events (`trip.assigned`, `trip.arrived`, `trip.completed`, `dispatch.offer_issued`).

## Invariants
- Zero direct vendor SDK imports (`firebase_admin`, `boto3`, `httpx`, etc.) — strictly uses `app/ports/*` (ADR-007).
- Duplicate outbox events with the same `(source_event_id, template_key, user_id)` are silently deduplicated.
