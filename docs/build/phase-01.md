# Phase 1 — Foundation, Database Spine & Hexagonal Scaffold

**Target:** Tricity Pilot (`ENABLED_MODULES=vahan`)
**Prerequisite:** Phase 0B CTO sign-off.

---

## 1. Problem & Goal

Establish a clean, CI-verified FastAPI modular monolith (`apps/api/`) with strict `import-linter` boundaries, Postgres 16 + RLS plumbing, Alembic migrations starting with `outbox_events`, typed Hexagonal Ports (`apps/api/app/ports/`) + DI container (`apps/api/app/container.py`), and fail-fast production startup validation — with zero speculative business logic.

## 2. In Scope / Out of Scope

- **In Scope:**
  - `apps/api/pyproject.toml`, `apps/api/alembic.ini`, `apps/api/.importlinter`
  - `apps/api/app/{main.py,settings.py,database.py,container.py}` + `/v1/health`
  - 9 module package stubs under `apps/api/app/modules/<name>/{service.py,events.py,schemas.py}` (raising `NotImplementedError` for unbuilt methods)
  - Boot-time `ENABLED_MODULES` vertical registry (`ADR-006`)
  - Hexagonal `Protocol` port definitions under `apps/api/app/ports/` + fake adapters for local/test (`ADR-007`)
  - Migration `0001_outbox_events.py` (with `outbox_events`, `idempotency_keys`, `system_config`, RLS enabled, tested `upgrade head` and `downgrade -1`)
  - Local `docker-compose up` parity (`postgres:16-alpine`, `redis:7-alpine`, `api`)
- **Out of Scope:** Auth/OTP endpoints, trip/dispatch logic, billing, Celery beat schedules, web/mobile UI.

## 3. Hexagonal Ports & Adapters Checklist (ADR-007)

- Define `Protocol` interfaces in `apps/api/app/ports/`: `secrets.py` (`SecretsProviderPort`), `storage.py` (`ObjectStoragePort`), `sms.py` (`SmsProviderPort`), `push.py` (`PushNotificationPort`), `email.py` (`EmailProviderPort`), `payment.py` (`PaymentGatewayPort`), `geo.py` (`GeoRoutingPort`), `telematics.py` (`TelematicsIngestPort`), `whatsapp.py` (`WhatsAppProviderPort`), `llm.py` (`LlmProviderPort`).
- Implement `apps/api/app/adapters/env_secrets/` (local `.env`) + `apps/api/app/adapters/fakes/` in-memory fakes for all ports.
- Wire composition root in `apps/api/app/container.py`.
- Add `.importlinter` contract forbidding `app.modules.*` from importing `app.adapters.*` or vendor SDKs.

## 4. Business-Logic Invariants

- App refuses to boot in `production` if `JWT_SECRET < 64` chars, `ALLOWED_ORIGINS` contains `*`, `DATABASE_URL` uses `devpassword`, or required secrets are missing.
- Every `CREATE TABLE` migration includes `ENABLE ROW LEVEL SECURITY` and passes both `alembic upgrade head` and `alembic downgrade -1`.
- `import-linter` enforces strict one-way module layering (`core` → `identity` → `fleet` → `booking` → `dispatch` → `billing` → `notifications` → `audit` → `reporting`) and zero direct vendor SDK imports in `app/modules/**`.

## 5. Ordered Task Plan

1. `[S]` Scaffold `apps/api/pyproject.toml`, `alembic.ini`, `.importlinter`, and `infra/docker/api.Dockerfile`.
2. `[S]` Implement `app/settings.py` (including `ENABLED_MODULES`, fail-fast prod checks) and `app/database.py` (async SQLAlchemy + `app.tenant_context` RLS session helper).
3. `[M]` Author Alembic `0001_outbox_events.py` (`outbox_events`, `idempotency_keys`, `system_config` + RLS + partial index `WHERE published_at IS NULL`); test `upgrade` & `downgrade`.
4. `[M]` Create all 9 module stubs (`service.py`, `events.py`, `schemas.py`), typed `app/ports/*.py`, `app/adapters/fakes/`, and `app/container.py`.
5. `[S]` Wire `app/main.py` (`/v1/health`, `/v1/openapi.json`, error envelope) and verify `ruff`, `import-linter`, and `pytest` (≥90% coverage).

## Phase 1 Gate Checklist

- [x] All 9 module stubs (`service.py`, `events.py`, `schemas.py`) exist and pass `import-linter`
- [x] All 10 hexagonal `Protocol` ports exist under `apps/api/app/ports/` with in-memory fakes and `app/container.py`
- [x] Migration `0001_outbox_events.py` includes RLS and passes both `alembic upgrade head` and `alembic downgrade -1` *(verified live on PostgreSQL 16.16 via Colab: upgrade → downgrade -1 [0 tables, 0 enums, 0 funcs] → upgrade)*
- [x] Production fail-fast startup validation tested (`JWT_SECRET < 64`, wildcard CORS, `devpassword`, `ADAPTER_MODE=fake`)
- [x] `block-verification` completed on RLS session context, `Idempotency-Key` middleware, `VerticalRegistry`, and Hexagonal container (planted-bug proofs + independent review)
- [x] `db-mcp-toolbox` / RLS isolation verified with cross-tenant negative test *(verified live on PostgreSQL 16.16 as `av_app_user` `rolsuper=f|rolbypassrls=f`: fail-closed 0 rows, cross-tenant SELECT/UPDATE/DELETE=0 & INSERT blocked, `idempotency_keys` user RLS, platform read-only RLS, append-only trigger, NULL-tenant outbox isolation, `set_updated_at` trigger)*
- [x] `docs/governance/anti-goals.md` and `docs/governance/adversarial-sweep.md` (Phase 1 vectors `A1.*`) passed
- [x] `senior-eng-discipline` & `diff-security-scan` passed with zero critical findings
- [x] `python scripts/check-phase-gate.py phase-01` exits `0`
