# Module: `core`

**Layer:** Layer 1 Shared Platform Core (bottom layer; imports nothing from sibling modules).

## Public Interface
- `service.py`: `CoreService` — `create_tenant`, `get_tenant`, `set_vertical_entitlement`, `is_vertical_enabled`, `set_trial_days_override` (audited, `>= 0` or `None`), `submit_application`, `review_application`.
- `documents.py`: `DocumentService` — tenant-scoped presigned upload/download URLs via `ObjectStoragePort` (ADR-007).
- `router.py`: `/v1/core/tenants`, `/v1/core/tenants/{tenant_id}/verticals`, `/v1/core/tenants/{tenant_id}/trial-override`, `/v1/core/documents/presign`.
- `schemas.py`: `AuditSink`, `TenantDTO`, `TenantKind`, `TenantStatus`, `VerticalEntitlementDTO`, `OnboardingApplicationDTO`.

## Invariants
- Every new tenant defaults to `vahan` vertical entitlement (ADR-006).
- Cross-tenant document download keys are rejected with `PermissionError`.
- Every `trial_days_override` and vertical entitlement change is recorded via `AuditSink`.
