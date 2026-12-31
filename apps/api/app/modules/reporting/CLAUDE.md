# `modules/reporting`

Read-only operational and financial projections for the Tricity Pilot (`fleet-readiness`, `trips`, `financials`, `operator-earnings`).

## Hard Invariants
- **Strictly Read-Only (ADR-001):** Zero domain writes, zero mutations to `fleet`, `booking`, or `billing` state.
- **Tenant Isolation & RBAC:** `/v1/reporting/fleet-readiness`, `/v1/reporting/trips`, and `/v1/reporting/operator-earnings/{operator_id}` are strictly scoped to `ctx.tenant_id`. `/v1/reporting/financials` requires `platform_finance` or `master_admin`.
- **Integer Paise Formatting (ADR-002):** Financial projections return both raw `*_paise` integers and `format_inr()` display strings.
