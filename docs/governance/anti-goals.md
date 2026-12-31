# Operational Anti-Goals [ANT]

These are things the system must **never** do. Each item has a detection method and a CI/runtime enforcement mechanism where possible.

Reviewed at: every phase gate.
Owner: confirmed by platform architect before Phase 1 closes.

---

## Money

| # | Anti-Goal | Detection | Enforcement |
|---|---|---|---|
| M1 | Store any money amount as DECIMAL or FLOAT | `grep -r "DECIMAL\|FLOAT\|float(" apps/api/app/modules/` | ruff rule + CI grep gate |
| M2 | Produce a negative settlement payout | Settlement function returns negative net | Explicit guard + test: `assert net >= 0` |
| M3 | Charge a tenant twice for the same billing period | Duplicate billing run | Unique constraint on `(tenant_id, period_start, period_end)` in `billing_runs` |
| M4 | Process a Razorpay webhook without HMAC verification | Any code path that processes payload before verifying signature | Code review + integration test: missing HMAC → 401 |
| M5 | Log any OTP value | `grep -r "otp\|one.time" apps/api/app/` in log statements | ruff log-hygiene lint rule; grep in CI |
| M6 | Allow a client-submitted fare to affect the ledger | Trip fare coming from request body | Server always computes and snapshots fare; body value ignored |

## Security

| # | Anti-Goal | Detection | Enforcement |
|---|---|---|---|
| S1 | Allow wildcard CORS in any environment | `CORS(allow_origins=["*"])` | ruff rule + CI grep; startup validation in production |
| S2 | Commit a secret, API key, or password to source code | Any high-entropy string or known-format key pattern | git-secrets pre-commit hook; truffleHog in CI |
| S3 | Issue a JWT with a secret shorter than 64 hex chars | Short `JWT_SECRET` at startup | Startup validation; refuses to boot |
| S4 | Allow cross-tenant data access without explicit platform-staff grant | RLS bypass or missing tenant filter | RLS on all tenant tables; integration test: tenant A cannot access tenant B data |
| S5 | Expose driver GPS position to a user who is not party to the active trip | GPS endpoint without trip ownership check | Route-level ownership validation; test: unrelated patient cannot call `/v1/ws/gps/{trip_id}` |
| S6 | Allow OTP brute force beyond the attempt limit | More than `OTP_MAX_ATTEMPTS` verify calls succeed | Redis attempt counter + lockout; test: 6th attempt always locked |

## Dispatch

| # | Anti-Goal | Detection | Enforcement |
|---|---|---|---|
| D1 | Dispatch a vehicle belonging to a frozen/suspended tenant | Vehicle dispatched while `tenant.dispatch_frozen = True` | `GetDispatchEligibility` checks freeze flag; integration test |
| D2 | Assign the same vehicle to two simultaneous trips | Two trips in active state for one vehicle | Partial unique index on `trips(vehicle_id) WHERE status NOT IN (terminal states)` |
| D3 | Start a BLS or ALS shift without qualified medical staff | Shift starts without staff record | Fleet `StartShift` validates staff; test: BLS shift without staff returns 422 |
| D4 | Skip PIN verification in the trip state machine | Trip transitions from `arrived` to `in_progress` without `patient_verified` | State machine guard; test: `StartTrip` without `VerifyPin` returns 422 |
| D5 | Allow the trip distance used for fare to come from the client | Client submits `distance_m` that affects fare | Server reads distance from `driver_heartbeats` telemetry; client value stored separately as driver claim only |

## Data

| # | Anti-Goal | Detection | Enforcement |
|---|---|---|---|
| DA1 | UPDATE or DELETE rows in an append-only table | Any write to `trip_events`, `ledger_entries`, `audit_logs`, `outbox_events`, `operator_promotions` | Migration-level: `REVOKE UPDATE, DELETE ON <table> FROM app_user`; integration test |
| DA2 | Run a schema migration without testing downgrade | Migration merged without downgrade evidence | PR checklist item; CI runs both upgrade and downgrade in `api` job |
| DA3 | Create a new tenant-stamped table without RLS | Migration without `ALTER TABLE x ENABLE ROW LEVEL SECURITY` | Migration review checklist; `check-phase-gate.py` scans migration files |

## System

| # | Anti-Goal | Detection | Enforcement |
|---|---|---|---|
| SY1 | Use demo/mock data in any production code path | Mock layer imported in non-test code | import-linter: test-only modules cannot be imported in app modules |
| SY2 | Return HTTP 200 for an unimplemented endpoint | Stub returns `{}` or empty list | All stubs raise `NotImplementedError`; monitored in staging by 500-rate alert |
| SY3 | Deploy to production without Sentry DSN configured | App boots in production without `SENTRY_DSN` | Startup validation: `APP_ENV=production` requires `SENTRY_DSN` |
| SY4 | Process outbox events out of order for the same entity | Two events for same entity processed with wrong `entity_version` ordering | Outbox relay orders by `entity_version ASC` per entity |

---

## Anti-Goals Review Record

| Phase | Reviewer | Date | Outcome |
|---|---|---|---|
| Phase 1 gate | — | — | — |
| Phase 2 gate | — | — | — |
| Phase 3 gate | — | — | — |
| Phase 4 gate | — | — | — |
| Phase 5 gate | — | — | — |
