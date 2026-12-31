# Module: `audit`

**Layer:** Layer 1 Shared Platform Core (above `notifications`, below `reporting`).

## Public Interface
- `service.py`: `AuditService` — `record_audit(...)` (append-only, never exposes update/delete), `list_for_tenant(tenant_id)`, `record_dpdp_consent(...)`, `has_active_consent(...)`.
- `schemas.py`: `AuditRecord`, `ConsentRecord`, `ConsentAction`, `DpdpPurpose`, `AuditModuleStatus`.
- `events.py`: `AuditDomainEvent`.

## Invariants
- `audit_logs`, `user_consents`, and `breach_log` are append-only (enforced by Postgres trigger `prevent_immutable_row_mutation`).
- Lower modules (`core`, `identity`, `fleet`) never import `app.modules.audit`; they receive `AuditService` via the `AuditSink` Protocol injected at composition time (`app/main.py`).
