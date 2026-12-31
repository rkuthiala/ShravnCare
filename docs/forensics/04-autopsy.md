# STEP 4 — Failure Autopsy & Salvage Verdict

**Subject:** `AarogyaVahanMVP` (read-only). Paths relative to MVP root.
**Inputs:** Steps 1–3 (recon, actors, business logic). This step explains *why* the MVP failed, logs every internal contradiction, and issues per-module salvage verdicts for the rebuild.

---

## 1. Timeline reconstruction (from internal evidence — git history is a 2-commit snapshot)

| Date (internal) | Evidence | What it shows |
|---|---|---|
| ≤ 2026-05-27 | `GAP_ANALYSIS.md:8` — "Codebase state: React web console (frontend only, all mock data) + Flutter mobile (partial screens) + **no backend**" | Months of UI work (~130 screens, two clients, full i18n) happened **before any backend existed** |
| 2026-05-27 | `GAP_ANALYSIS.md:14-19` locks decisions (FastAPI, Postgres, MSG91→JWT, hierarchical tenancy); `API_SPEC.md:8` same date | Architecture chosen the same day the gap was admitted; spec documents written in one sitting |
| 2026-05-27 → 2026-06-04 | Entire FastAPI backend (13 models, 8 routers, 10 services, 14 test files, 3 migrations) exists in the 2026-06-04 snapshot | **The whole backend is ≤ 8 days old.** It was an AI-assisted sprint bolted onto a finished demo |
| within that window | 20+ "F-number" fix annotations (F3–F24) across backend and clients (e.g. `payment.py F24`, `trip.py F6/F14`, `api.js F4`, `msg91.py F22`) | A security audit/fix cycle ran over the fresh backend — fixes were applied to code that had never been integrated |
| 2026-06-04 | git: 2 commits, 14 minutes apart | The repo is an archive dump, not a development history |

`[DOES]` Corroborating detail: `authService.js:36` carries "F19: Corrected path — baseURL has no suffix, route is /auth/send-otp" — one service was *partially* re-pointed at the real backend during the fix cycle, while `tripService.js:38` still calls `/api/v1/trips/requests` and the env files still point at port 4000 (`.env.development:2`). Integration was started, touched one file, and stopped.

---

## 2. Root-cause analysis — ranked

### RC1 — The demo was institutionalized as the product (highest-order cause; conceptually wrong)
`[DOES]` The team's own audit checklist **mandates disconnection**: a screen passes review only if "All data imported from `../../data/mockData`" and there are "No `fetch()`, `axios`, or API calls anywhere in the screen" (`CLAUDE_AUDIT.md:39-43`). 54 web screens and 20+ mobile screens comply (Step 1 §5.3). Demo mode, preview mode (`utils/previewMode.js`, audit rule `CLAUDE_AUDIT.md:26-30`), scripted WhatsApp/voice theater, and `JourneyPreview.jsx` (48 KB) are first-class engineering investments. The mock layer grew into a 43 KB shadow product (`mockData.js`) that encodes business rules the backend never received (Step 3 §4). **Building the demo wasn't the mistake; codifying demo constraints as permanent quality gates was** — the process actively prevented the product from ever connecting to reality.

### RC2 — Three backends, zero contracts (conceptually wrong at the integration layer)
`[DOES]` The repo contains remnants of three irreconcilable architectures:
1. **MongoDB + Node/Express + cookies + AWS Mumbai** — `docs/phase2-db-schema.md:1-3` ("Stack (confirmed): MongoDB (native driver) · Node/Express"), consumed by `src/api/*.js` (`sales.api.js:5` "calls real Express server", `credentials: "include"`).
2. **FastAPI + Postgres + JWT** — the built backend.
3. **FastAPI + MongoDB + Gemini + Claude + WhatsApp** — `AaryogyaVahan-Backend/README.md:10-21`, never built.

No machine-checkable contract ties any client to any backend: paths diverge (`/api/v1/*` vs `/trips/*`), ports diverge (4000 vs 8000), response shapes diverge (frontend expects `{request:…}`, backend returns arrays — Step 3 §2 hop 5; `API_SPEC.md:44-52` promises a pagination wrapper no endpoint implements), auth styles diverge (cookies vs Bearer), role names diverge (`fleet` vs `fleet_manager`, G12). Each layer was developed against an imagined counterpart. **This is the proximate technical reason nothing ever worked end-to-end.**

### RC3 — Breadth-first scope, inverted priorities (conceptually wrong)
`[DOES]` Investment went to a sales CRM (52 KB MasterSalesTeam + 3 screens + finance mock), a voice assistant UI, a WhatsApp simulation, 11 master-admin screens, shift-roster UIs (3 screens > 85 KB combined) — while the system lacks: a way to create any user (G8), a way for a customer to see their trip (Step 3 §2 hop 7), any revenue mechanism (Step 3 §4), any notification (Step 3 §5). The width of 14 role surfaces × 0 integration depth is the signature of demo-driven development optimizing for投资or-walkthrough coverage, not a working loop. (Even the GAP_ANALYSIS scores itself honestly: "3 of 13 parts complete", `GAP_ANALYSIS.md:46`.)

### RC4 — AI-assisted generation outran verification (process cause; visible in the code)
`[DOES]` Artifacts: a 16 KB vite.config.js that rewrites sources on every build because "a bash `cat >` or Python script overwrites a screen file and loses its local component imports" (`vite.config.js:12-17`); 46 KB of committed lint warnings (`eslint-warnings.json`); five CLAUDE_*.md process files (52 KB DEVELOPMENT_FRAMEWORK.md) governing the AI; committed `dist/` and `build/web/`; a README describing components that don't exist; tests that pass against the wrong reality (frontend service tests exercise an axios layer no screen uses — Step 1 §10; backend audit/analytics tests target tables no migration creates — Step 1 §7). The tooling fought the generation process instead of validating the product. **Notably, the same process also produced the highest-quality code in the repo (the backend) — generation quality wasn't the problem; absence of an integration/verification loop was.**

### RC5 — No operational substrate (badly executed, conceptually right intentions)
`[DOES]` No background execution exists (lazy expiry only — Step 2 §2.11); migrations diverge from models (audit/analytics tables missing — Step 1 §7); zero seed data, so even the backend's own statuses are unreachable (`pending_approval` customers can never become `active` — Step 3 §1.7); no `.env` was ever committed-adjacent, no dependencies installed; Firestore realtime designed plausibly (backend-only writer, rules) but the client-auth keystone (`create_custom_token`) never written (G10). Each item is a "last 10%" omission; together they guarantee a system that cannot be stood up.

### Classification summary

| Conceptually right, badly/incompletely executed | Conceptually wrong |
|---|---|
| FastAPI/Postgres/Redis domain backend (typed models, paise money, UUID PKs, row-lock on accept, webhook HMAC, strict prod boot checks) | Demo-mode-as-process (RC1) |
| Firestore as backend-written realtime cache with security rules | Driver-pull FIFO dispatch with no offer/match model for an *emergency* platform (Step 3 §3) |
| MSG91→JWT custom auth (portable, role claims) | localStorage JWT in web client (self-acknowledged, `api.js:4-7`) |
| Trip event log (append-only `trip_events`) | Trusting driver-reported distance for fare (G3) |
| GAP_ANALYSIS/API_SPEC discipline (writing specs) | Maintaining three parallel client/backend universes without retiring any (RC2) |
| Hierarchical tenancy intent (institution_id everywhere) | Per-handler hand-rolled tenancy with no enforcement layer (Step 2 §4) |

---

## 3. Contradiction log

Every located instance of the codebase disagreeing with itself. (C = contradiction)

| # | Concept | Side A | Side B | Citations |
|---|---|---|---|---|
| C1 | API base URL | Frontend dev: `localhost:4000/api`; staging/prod: `…/api`; env.js default `…/v1` | Backend serves port 8000, prefixes `/auth`,`/trips`,… (no `/api`, no `/v1` except chat); API_SPEC promises `…/v1` | `.env.development:2`, `env.js:23`, `docker-compose.yml:33`, `routes/*.py`, `API_SPEC.md:5` |
| C2 | API paths | Web+mobile call `/api/v1/trips/requests`, `/trips/customer/:id`, `/trips/:id/feedback`, `/post-trip-report` | Backend: `/trips/requests` exists; the other three don't exist at all | `tripService.js:38,70,142,254`, `trip_service.dart:43`, `trips.py` |
| C3 | Pending-requests shape | Web expects `{request: {...}|null}` | Backend returns `list[TripRequestResponse]` | `tripService.js:117-120` vs `trips.py:84-98` |
| C4 | Trip status vocabulary | `accepted` used by web mocks and by backend's own active-trips query | Trips are born `dispatched`; `accepted` is a *request* status; no Trip is ever `accepted` | `trips.py:211` vs `trip.py:175`; `tripService.js:57` |
| C5 | Auth transport | `src/api/*`: fetch + cookies to Express | `src/services/*`: axios + Bearer JWT to FastAPI | `sales.api.js:5,19` vs `api.js:27-40` |
| C6 | Backend architecture | README: FastAPI+MongoDB+Gemini+Claude+WhatsApp | Code: FastAPI+Postgres+Redis only | `README.md:10-21` vs `requirements.txt` |
| C7 | Database engine | `docs/phase2-db-schema.md`: "Stack (confirmed): MongoDB · Node/Express · AWS" | Built backend: PostgreSQL+SQLAlchemy | `phase2-db-schema.md:3` vs `app/models/` |
| C8 | Role names | Frontend: `fleet`, `institution`, `master`, `sales_executive` | Backend: `fleet_manager`, `institution_admin`, `master_admin`; no sales role | `AuthContext.jsx:9-17`, `routes.jsx:689` vs `deps.py:71-81` |
| C9 | Console auth | Frontend calls `/auth/console-login`, `/forgot-password`, `/signup-otp`, `/verify-password-reset` | None exist; backend auth is OTP-only | `authService.js:175-267` vs `auth.py` |
| C10 | Fare table | Backend: PTV ₹500+15/km, BLS ₹800+20, ALS ₹1500+30, BODY ₹600+15, cap ₹5,000 | Mock platform config: PTV ₹200+12, BLS ₹500+18, ALS ₹1200+28, BODY ₹800+15, no cap | `fare.py:6-21` vs `mockData.js:1305-1310` |
| C11 | Fare configurability | `fare.py:3`: "configurable per institution in Phase P5" | No config table, no per-institution anything | `fare.py` |
| C12 | CORS in development | `.env.example:50`: "Leave empty in development — all origins are allowed" | Code: empty ⇒ deny **all** | `.env.example:49-51` vs `config.py:53-57` |
| C13 | Models vs migrations | 13 models incl. `audit_logs`, `analytics_events` (with services + tests) | Migrations create 11 tables; those two missing | `models/__init__.py` vs `alembic/versions/*` |
| C14 | Firestore shifts | Rule filters on `resource.data.institution_id` | Snapshot writer omits `institution_id` | `firestore.rules:52-55` vs `firestore.py:108-120` |
| C15 | Firestore client auth | Rules require Firebase auth via backend-minted custom tokens | No `create_custom_token` call exists in code | `firestore.rules:6-7` vs grep (0 hits) |
| C16 | PIN ceremony | `verify-pin` endpoint + 4-digit secure PIN (F14) | `start_trip` doesn't require verification to have happened | `trip.py:209-216` vs `219-229` |
| C17 | Env var names | Frontend reads `VITE_ENV` | `.env.development` sets `VITE_APP_ENV` | `env.js:27` vs `.env.development:1` |
| C18 | Pagination | API_SPEC: `{items,total,page,limit,pages}` wrapper, max 100 | Endpoints return bare arrays; `/requests/my` hard-caps 20, others unbounded | `API_SPEC.md:44-52` vs `trips.py:77,98` |
| C19 | Mock universes | Web mock: driver "Rajesh Kumar", DL plates, Delhi hospitals | Mobile mock: separate dataset, Punjab/Chandigarh geography | `tripService.js:61-63` vs `lib/data/mock_data.dart` |
| C20 | Subscription status casing | Mock: `"Active"`, `"Due"`, `"Paid — Late"` (display-cased) | Backend column default `pending` (machine-cased), never updated | `mockData.js:1014,1179` vs `institution.py:23` |
| C21 | OTP error affordance | Backend OTP send returns `expires_in_seconds: 300` (5 min) | MSG91 payload sets `otp_expiry: 5` (minutes) — consistent — but mobile mock hardcodes its own 3-attempt/1-min lockout logic client-side, diverging from server's 3-attempt/TTL rules | `auth.py:50`, `msg91.py:28` vs `auth_service.dart:80-90` |
| C22 | Spelling | Product "AarogyaVahan" | All folders/workspaces "AaryogyaVahan" | tree (Step 1 §1) |

---

## 4. Salvage verdict — per module

Verdicts: **REUSE** (port with minor changes — rare, justified hard), **REFERENCE-ONLY** (intent/logic valuable, implementation not), **DISCARD** (nothing of value).

| Module | Verdict | Evidence | What specifically to extract |
|---|---|---|---|
| Backend: SQLAlchemy models (13) | **REFERENCE-ONLY** | Clean conventions (UUID PK, paise ints, tz-aware timestamps, soft delete) but schema misses billing entirely, statuses are unconstrained strings, tenancy is advisory (Steps 1 §7, 2 §4) | Column inventories & naming conventions; `TimestampMixin` pattern; paise-integer rule; index choices |
| Backend: trip service state machine | **REFERENCE-ONLY** | Right shape (service owns transitions, event log, row lock) but wrong dispatch model, PIN hole, self-reported distance (Step 3 §1.2, §3) | Transition-guard pattern (`_get_trip` expected-status); `FOR UPDATE` accept; `trip_events` append-only design; PIN generation (`secrets`) |
| Backend: OTP service + MSG91 client | **REUSE** (qualified) | Self-contained, correct Redis TTL/attempt logic, retry/backoff, no-log-OTP hygiene (`otp.py`, `msg91.py`); survives any architecture | Both files near-verbatim; replace global settings import; keep fakeredis tests (`test_otp_service.py`) |
| Backend: Razorpay client + webhook handling | **REUSE** (qualified) | Minimal, correct: HMAC constant-time verify, idempotent capture/fail, async httpx (`razorpay_client.py`, `payment.py:105-149`) | `razorpay_client.py` verbatim; webhook idempotency pattern; **not** `create_order`'s G1 scoping |
| Backend: JWT/security + deps role-gating | **REFERENCE-ONLY** | Sound PyJWT dual-secret pattern, but single-role tokens block dual-role owners, no revocation, no tenancy enforcement layer (Step 2 §5, G9) | Claim structure as starting point; `require_role` factory pattern |
| Backend: config + startup validation | **REUSE** (qualified) | `main.py:39-82` production-boot blockers are genuinely good ops hygiene | The validation-block pattern + checklist of required secrets |
| Backend: Firestore sync service | **REFERENCE-ONLY** | Fire-and-forget, thread-dispatched, never breaks main txn (`firestore.py:58-66`) — right instincts, dead ecosystem (G10) | The "Postgres authoritative, realtime is cache" doctrine; snapshot field lists |
| Backend: Alembic migrations | **REFERENCE-ONLY** | Hand-written, readable, but incomplete (C13) and will be regenerated for new schema | Table/index DDL as a checklist |
| Backend: pytest suite (14 files) | **REFERENCE-ONLY** | Tests the right seams (ASGI transport, fakeredis) but encodes current flawed behavior and a schema that drifts from migrations | Test harness pattern (`conftest.py`); OTP/webhook test cases as spec |
| Backend: chat route | **DISCARD** | Echo stub (`chat.py:17-23`) | — |
| Frontend: screens (all 100) | **REFERENCE-ONLY** | Mock-mandated, no API wiring, but they encode complete UX flows for 9 personas, bilingual | Screen inventory & flow maps as UX spec; not the JSX |
| Frontend: mockData.js | **REFERENCE-ONLY** (high value) | The de-facto product spec: billing shapes, onboarding pipeline, platform config, shift rules (Step 3 §4) | Every constant table → §5 hidden assets |
| Frontend: api layer (`src/api/*` Express-style) | **DISCARD** | Targets a backend that never existed (C5, C7) | — (consent/patient-rights *field lists* noted in §5 first) |
| Frontend: services layer (`src/services/*`) | **DISCARD** | Wrong paths, demo gates, localStorage tokens; pattern itself trivial to rewrite | — |
| Frontend: vite.config import guard | **DISCARD** | Band-aid for a process defect that won't be replicated (RC4) | — (keep as cautionary tale) |
| Frontend: i18n locales (en/hi, 58 KB) | **REUSE** | Complete bilingual string catalog incl. Hindi medical/transport vocabulary — expensive to recreate, framework-agnostic | `locales/en.json`, `hi.json` files; key naming scheme |
| Frontend: tokens/design system + layouts | **REFERENCE-ONLY** | Coherent palette incl. ambulance-type colors (audit-enforced, `CLAUDE_AUDIT.md:37`) | Color/type/radius values; MobileFrame/WebConsoleFrame concept |
| Frontend: e2e Playwright specs (3) | **REFERENCE-ONLY** | Scripts of golden-path journeys (booking, driver, payment) | Journey definitions as acceptance criteria |
| Mobile: screens + nav + tokens | **REFERENCE-ONLY** | Same mock discipline; Riverpod/GoRouter structure is clean but thin | Screen flow inventory; route map |
| Mobile: services + api_models | **REFERENCE-ONLY** | The *only* client layer matching real backend shapes (`api_models.dart`, `trip_provider.dart`) — but mock-gated and one phantom path (C2) | DTO field lists as contract seed; error-code enum (`api_result.dart`) |
| Mobile: app_config dart-define pattern | **REUSE** | Correct compile-time config with fail-fast validation (`app_config.dart:74-91`) | Pattern + key inventory |
| Docs: API_SPEC, DATA_MODEL_SPEC, GAP_ANALYSIS | **REFERENCE-ONLY** | Specs diverge from code (C1, C18) but record decisions & rationale (FastAPI-vs-Node, Postgres-vs-Mongo argued well, `GAP_ANALYSIS.md:52-71`) | Decision rationale; DPDP/consent field design from phase2 docs |
| Docs: CLAUDE_* process files | **DISCARD** | Process that produced RC1/RC4; superseded | — |
| firestore.rules | **REFERENCE-ONLY** | Per-collection isolation thinking is right; ecosystem dead | Rule intents → new realtime ACL spec |
| docker-compose / Dockerfile | **REUSE** (qualified) | Standard pg16+redis7+api dev stack, healthchecks | As local-dev baseline for the rebuild |

**REUSE total: 5 qualified items** (OTP+MSG91, Razorpay client/webhook pattern, startup validation, i18n catalogs, dart-define config, dev docker-compose) — everything else is reference or discard. This matches expectation: the durable value is in *validated decisions and constants*, not code.

---

## 5. Hidden assets (non-code keepers)

1. **The mock-layer business constants** (the shadow spec): per-vehicle subscription ₹9,000/mo with fleet-size stepping and 3-grace-period dunning (`mockData.js:1174-1188`); platform commission 12% default (`:1320`, `operator.py:31`); cancellation fees ₹150/after-30s, ₹350/after-arrival (`:1311-1312`); rejection thresholds 3-flag/8-daily (`:1313-1314`); shift bounds 9–12 h (`:1317-1318`); support SLA 4 h (`:1319`); sales commission 3–5% for 4–6 months (`:1547-1573`); onboarding source split sales/direct (`:1417`).
2. **Two fare tables to reconcile with the business** (C10) plus the ₹5,000 cap question (Step 3 §4.3) — a pricing decision the rebuild must force, with both candidate tables preserved.
3. **Ambulance-type taxonomy**: `PTV | BLS | ALS | BODY` with brand colors (PTV=#D97706, BLS=#1565C0, ALS=#D32F2F, BODY=#334155 — `CLAUDE_AUDIT.md:37`) — consistent across all three apps; clearly validated vocabulary.
4. **Role taxonomy** (11 roles incl. the platform-staff split: ops/RM/approvals/finance — `deps.py:78-80`, `masterAdminUsers` mock `mockData.js:1277-1302`) — org design knowledge.
5. **Onboarding document checklist** by institution type: Registration Certificate, GST Certificate, Owner PAN, Facility Accreditation / Clinic License, with per-doc states `Uploaded/Pending/Verified/Mismatch` and clarification-note flow (`mockData.js:1208-1275`).
6. **DPDP Act 2023 compliance design** in the abandoned Mongo schema: per-document `purpose` + `retainedUntil`, consent_texts/consent_records/deletion_requests/data_breach_log collections, purpose enum incl. `abdm_sharing` (`docs/phase2-db-schema.md:5-40`) — regulatory homework that must inform the new schema.
7. **The F3–F24 security fix register** — a learned-edge-case list embedded in comments: XSS-vulnerable token storage (F4), distance-fraud vector + GPS cross-check design (F6, `trip.py:237-248`), mobile credential extraction (F7, `app_config.dart:33-37`), cross-institution GPS leak (F9), CORS wildcard (F10), SMS bombing + OTP brute force (F11), token revocation need (F13), insecure PIN generation (F14), python-jose CVE (F16), client identification header (F21), OTP logging hygiene (F22), webhook forgery (F24). Each is a requirement for the rebuild's threat model.
8. **Hindi locale corpus** (`hi.json`, 37 KB) — full translated UX vocabulary for medical transport.
9. **Architecture decision rationale** worth re-adopting deliberately: Postgres-over-Mongo argument, custom-JWT-over-Firebase-Auth portability argument (`GAP_ANALYSIS.md:52-77`).
10. **Razorpay/MSG91 integration quirks already solved**: MSG91 expects digits-without-`+` (`msg91.py:26`), don't-retry-4xx/retry-5xx policy; Razorpay sync-SDK avoidance via raw REST (`razorpay_client.py:1-4`); webhook event names and entity paths (`payments.py:91-92`).
11. **Validated UX golden paths** in the Playwright specs and the demo scripts (`demoScript.js`, `ashaScript.js`) — narrative walkthroughs of the intended product.
12. **Punjab/Chandigarh launch-geography signal** consistently in mobile mocks and onboarding queue cities (Ludhiana, Amritsar, Patiala, Chandigarh — `mockData.js:1213-1265`) — market intent evidence.

**Explicitly absent assets** (searched, not found): real third-party credentials (none committed — good), seed data (none exists), user research/LOIs (`GAP_ANALYSIS.md:27`), unit-economics math (`:32`), the onboarding fee matrix itself (Step 3 §4.1 — must come from the business documents outside the repo).

---

## 6. Autopsy verdict

Cause of death: **process, not talent.** The MVP died of institutionalized demo-mode (RC1) compounded by contract anarchy across three imagined backends (RC2). The genuinely competent FastAPI backend arrived in the final week (≤ 8 days old at snapshot), was security-hardened in isolation, and was never given the two things that would have made it real: an enforced client↔server contract and one end-to-end integration test. The rebuild inherits a strong decision record, a rich constant set, a complete bilingual UX spec rendered as ~130 mock screens, five genuinely reusable code fragments — and an unambiguous mandate: **wire one booking end-to-end before building any second surface.** Step 5 will pressure-test the rebuild design against scale failures; Step 6 will encode these lessons as architecture.
