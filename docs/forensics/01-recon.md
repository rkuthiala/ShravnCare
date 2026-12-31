# STEP 1 — Repository Reconnaissance

**Subject:** `C:\Users\rohit\Documents\Projects\Patient_Transport\AarogyaVahanMVP` (read-only)
**Date of examination:** 2026-06-11
**Scope of this report:** facts only — inventory, wiring, configuration, dead zones, test posture. No business-logic analysis (that is Step 3).

All paths below are relative to the MVP root unless stated otherwise. Tags: `[DOES]` = verified by reading the cited file; `[MEANT]` = inferred intent; `[SHOULD]` = rebuild recommendation (kept minimal in this step).

---

## 1. Top-level layout

The MVP root contains exactly three sub-projects and one git repository:

```
AarogyaVahanMVP\
├── .git\                      single repo for all three apps (see §9)
├── AaryogyaVahan\             React web app  ("frontend" — all roles incl. consoles)
├── AaryogyaVahan-Backend\     FastAPI + PostgreSQL + Redis backend
└── AaryogyaVahan-Mobile\      Flutter mobile app (customer / driver / owner)
```

- `[DOES]` Note the spelling drift: the product is "AarogyaVahan" but all three folders are spelled "A-a-r-y-o-g-y-a". Cosmetic, but it propagates into workspace files (`AaryogyaVahan/AaryogyaVahan.code-workspace`).
- `[DOES]` Sibling folders `AaryogyaVahan`, `AaryogyaVahan-Backend`, `AaryogyaVahan-Mobile` also exist at `Patient_Transport\` root (outside the MVP folder). They were **not examined** — the brief fixes the subject as `AarogyaVahanMVP`, which is self-contained.

---

## 2. Tech stack (from manifests/lockfiles, not guesses)

### 2.1 Web frontend — `AaryogyaVahan\`
Source: `AaryogyaVahan/package.json:1-73`

| Layer | Choice | Version (manifest) |
|---|---|---|
| Language | JavaScript (JSX) — **no TypeScript** | — |
| Framework | React | ^19.2.5 |
| Build | Vite | ^8.0.10 |
| Routing | react-router-dom | ^7.14.2 |
| HTTP | axios | ^1.16.1 |
| Styling | TailwindCSS | ^3.4.19 |
| Animation | framer-motion | ^12.38.0 |
| i18n | i18next + react-i18next (en/hi locales) | ^26.3.0 / ^17.0.8 |
| Maps | @react-google-maps/api | ^2.20.8 |
| PWA | vite-plugin-pwa | ^1.3.0 |
| Unit tests | Vitest + Testing Library | ^4.1.7 |
| E2E | Playwright (`e2e/` — 3 specs) | config at `playwright.config.js` |
| Tooling | ESLint 9, Prettier, Husky, commitlint, lint-staged | — |

State management: **no Redux/Zustand/RTK** — three React contexts only (`src/store/AuthContext.jsx`, `src/store/DemoContext.jsx`, `src/store/ShiftContext.jsx`).

### 2.2 Backend — `AaryogyaVahan-Backend\`
Source: `AaryogyaVahan-Backend/requirements.txt:1-20`, `pyproject.toml:9-13`, `docker-compose.yml:1-47`

| Layer | Choice | Version (pinned) |
|---|---|---|
| Language | Python | 3.12 (`pyproject.toml:10`) |
| Framework | FastAPI | 0.115.6 |
| Server | uvicorn[standard] | 0.32.1 |
| ORM | SQLAlchemy 2.0 (async) | 2.0.36 |
| DB driver | asyncpg | 0.30.0 |
| Migrations | Alembic | 1.14.0 |
| Database | PostgreSQL | 16-alpine (`docker-compose.yml:5`) |
| Cache/OTP | Redis | 7-alpine (`docker-compose.yml:21`), redis-py 5.2.1 |
| Auth | PyJWT[crypto] ≥2.8.0 (replaced python-jose per comment `requirements.txt:9`) | — |
| Rate limiting | slowapi | 0.1.9 |
| Realtime | firebase-admin (Firestore) | 6.6.0 |
| Payments | Razorpay via raw REST (httpx) — **no SDK** (`app/services/razorpay_client.py:1-4`) | httpx 0.28.1 |
| SMS/OTP | MSG91 via raw REST (`app/services/msg91.py:7`) | — |
| Observability | sentry-sdk[fastapi] | 2.19.2 |
| Tests | pytest + pytest-asyncio + fakeredis | 8.3.4 |

### 2.3 Mobile — `AaryogyaVahan-Mobile\`
Source: `AaryogyaVahan-Mobile/pubspec.yaml:1-57`, `netlify.toml:7`

| Layer | Choice | Version |
|---|---|---|
| Framework | Flutter (Dart SDK ^3.11.5) | Flutter 3.41.9 (Netlify build env, `netlify.toml:7`) |
| State | flutter_riverpod | ^2.6.1 |
| Routing | go_router | ^14.6.3 |
| HTTP | dio | ^5.7.0 |
| Secure storage | flutter_secure_storage | ^9.2.4 |
| Location | geolocator | ^13.0.3 |
| Push | firebase_messaging + firebase_core | ^15.1.5 / ^3.8.3 |
| Tests | flutter_test, mocktail, integration_test | — |

`[DOES]` Oddity: a **mobile app deployed to Netlify** as a Flutter-web build (`AaryogyaVahan-Mobile/netlify.toml:1-14`, publishes `build/web`, SPA redirect for GoRouter). A compiled `build/web` artifact exists in the tree.

### 2.4 Dependency-health notes
- `[DOES]` All backend pins are coherent, recent, and mutually compatible; security-conscious substitutions are documented inline (PyJWT for python-jose, `requirements.txt:9`).
- `[DOES]` No `node_modules`, no Python venv anywhere in the MVP — **nothing is installed; nothing runs today without full setup** (verified by directory listing).
- Not examined: whether every npm version in `package-lock.json` (436 KB) resolves; lockfile exists and matches `package.json` by name.

---

## 3. Directory tree (depth 3, annotated, `[DOES]`-verified)

```
AaryogyaVahan\                          React app — ALL personas (customer, driver,
│                                       dispatcher, fleet, owner, institution, master,
│                                       sales) in one SPA
├── .claude\ .github\ .husky\           AI-assistant config, CI, git hooks
├── dist\                               BUILT OUTPUT COMMITTED (174 files)
├── docs\                               phase2-db-schema.md, phase2-incident-response.md
├── e2e\                                3 Playwright specs (customer-booking, driver-journey,
│                                       payment-flow)
├── src\
│   ├── api\                            2nd API layer: consent/patient-rights/sales —
│   │                                   fetch + cookies, "Express server" (sales.api.js:5)
│   ├── components\ (18)                Shared UI incl. FaceScanner.jsx (16 KB),
│   │                                   AshaButton/AshaPanel (voice-assistant UI)
│   ├── config\                         env.js (typed env wrapper), api.js (axios client)
│   ├── contexts\ data\ hooks\          LanguageContext; mockData.js (43 KB!), demo scripts;
│   │                                   useVoiceAssistant.js (249 b stub)
│   ├── layouts\                        MobileFrame (phone chrome), WebConsoleFrame (15 KB)
│   ├── locales\                        en.json (22 KB), hi.json (37 KB)
│   ├── navigation\routes.jsx           26 KB — all role routes
│   ├── screens\                        14 role folders, 100 screens total
│   │   ├── admin\        EMPTY DIR
│   │   ├── onboarding\   EMPTY DIR
│   │   ├── customer\(18) driver\(15) dispatcher\(6) fleet\(6)
│   │   ├── institution\(6) master\(11) owner\(10) sales\(3)
│   │   ├── demo\(2: DemoPage, WhatsAppDemo) preview\(JourneyPreview 47 KB)
│   │   ├── auth\(ConsoleLogin) landing\(LandingPage)
│   ├── services\                       1st API layer: auth/trip/institution/owner —
│   │                                   axios + Bearer token
│   ├── store\                          AuthContext, DemoContext, ShiftContext
│   ├── tests\ (12)                     Vitest unit tests
│   └── utils\                          demoState, mapsConfig, previewMode
├── vite.config.js                      16 KB — contains source-rewriting "import guard" (§8.3)
├── eslint-warnings.json                46 KB of committed lint warnings
└── *.md                                9 spec/process docs (API_SPEC, DATA_MODEL_SPEC,
                                        GAP_ANALYSIS, DEVELOPMENT_FRAMEWORK, CLAUDE_*)

AaryogyaVahan-Backend\
├── alembic\versions\                   0001_initial_schema, 0002_trip_flow,
│                                       0003_add_preferred_language
├── app\
│   ├── api\routes\                     auth, chat, driver, health, payments, shifts,
│   │                                   trips, vehicles  (8 routers)
│   ├── api\deps.py                     JWT bearer decode + role-gate dependencies
│   ├── core\                           config (pydantic-settings), database, limiter, security
│   ├── models\ (13)                    institution, operator, platform_user, customer, driver,
│   │                                   vehicle, shift, trip_request, trip, trip_event,
│   │                                   payment, audit_log, analytics_event
│   ├── schemas\                        auth, payment, trip, vehicle (4 only)
│   └── services\                       analytics, audit, auth, fare, firestore, msg91, otp,
│                                       payment, razorpay_client, trip
├── tests\ (14 files)                   per-route + per-service pytest suites
├── docker-compose.yml                  postgres:16 + redis:7 + api (uvicorn --reload)
├── Dockerfile  firestore.rules  alembic.ini  .env.example
└── README.md                           13.6 KB — architecture claims (§8.1)

AaryogyaVahan-Mobile\
├── lib\
│   ├── components\                     3 bottom-nav bars (customer/driver/owner)
│   ├── config\app_config.dart          compile-time env via --dart-define-from-file
│   ├── data\                           mock_data.dart (10.5 KB), models.dart (10 KB)
│   ├── navigation\routes.dart          GoRouter — all roles
│   ├── screens\                        customer\(12) driver\(11) owner\(7)
│   ├── services\                       api_client (dio), api_models, auth, driver, payment,
│   │                                   shift, trip, vehicle services
│   ├── store\                          auth_provider, trip_provider (Riverpod)
│   └── tokens\                         colors, radius, text styles
├── build\web\                          COMPILED FLUTTER-WEB BUILD COMMITTED
├── netlify.toml                        deploys the mobile app as a website
├── scripts\ test\ web\ assets\
└── env.json.example  CLAUDE.md  README.md (22.7 KB)
```

---

## 4. Entry points & runability

| App | Start command | Verified at | Runs today? |
|---|---|---|---|
| Web frontend | `npm run dev` (Vite) | `AaryogyaVahan/package.json:7` | `[DOES]` No `node_modules` installed; would need `npm install`. Build also triggers the source-rewriting guard (§8.3). |
| Backend | `docker-compose up -d db redis` → `alembic upgrade head` → `uvicorn app.main:app --reload`; or full `docker-compose up --build` | `AaryogyaVahan-Backend/README.md:29-67`, `docker-compose.yml:30-43` | `[DOES]` No venv, no `.env` present (`.env.example` only). In `development` env it deliberately skips the DB health check (`app/main.py:75-82`), so the API would boot without a DB and fail on first query. |
| Mobile | `flutter run --dart-define-from-file=env.json` | `lib/config/app_config.dart:3-10` | `[DOES]` **Hard-crashes at startup without env.json**: `main.dart:10` calls `AppConfig.assertConfigured()`, which throws `StateError` when `API_BASE_URL` etc. are missing (`app_config.dart:74-91`). No `env.json` exists in the tree (only `env.json.example`, all values empty). |

`[DOES]` Production startup validation in the backend is genuinely strict — refuses to boot in `production` without strong JWT secrets, Sentry DSN, Razorpay webhook secret, MSG91 keys, non-wildcard CORS (`app/main.py:39-73`).

---

## 5. Repos-within-repo & inter-app wiring

### 5.1 Boundaries
- One git repo at MVP root covers all three apps (`.git` at root only; verified — no nested `.git`).
- Frontend ↔ Backend: REST over axios (`src/config/api.js:14-20`), Bearer token from `localStorage` (`api.js:29-31`).
- Mobile ↔ Backend: REST over dio (`lib/services/api_client.dart`), token in `flutter_secure_storage` (per `pubspec.yaml:19-20`).
- Realtime: backend writes Firestore snapshots after Postgres commits; clients are read-only subscribers (`app/services/firestore.py:1-8`, rules in `firestore.rules`).
- No shared code packages between the three apps — API shapes are duplicated by hand in each client (`src/services/*.js`, `lib/services/api_models.dart`).

### 5.2 The wiring is broken in at least four independent places

This is the central recon finding: **the three apps do not agree on where the API lives or what its paths are.**

1. **Port mismatch** — `[DOES]` Frontend dev env points at `http://localhost:4000/api` (`AaryogyaVahan/.env.development:2`); the backend serves on **port 8000** (`docker-compose.yml:33`, `README.md:58`). Nothing in the backend listens on 4000.
2. **Path-prefix mismatch** — `[DOES]` Backend routers mount at bare prefixes: `/auth`, `/trips`, `/payments`, `/vehicles`, `/shifts`, `/driver` (`app/api/routes/*.py`, e.g. `trips.py:18`, `auth.py:19`); only `chat.py:6` uses `/v1`. Frontend services call `apiClient.post("/api/v1/trips/requests")` (`src/services/tripService.js:38`) on top of a base URL that already ends in `/api` (`.env.development:2`) or `/v1` (`src/config/env.js:23` default). **No combination of these resolves to a real backend route.**
3. **Two competing frontend API layers** — `[DOES]` `src/services/*.js` uses axios + `Authorization: Bearer` (`src/config/api.js:27-40`); `src/api/*.js` uses raw `fetch` + `credentials: "include"` cookies and says it targets a "real Express server" (`src/api/sales.api.js:5,19`). The backend is FastAPI, issues JWTs, and has **no** `/sales`, `/consent`, or patient-rights routes (router list: `app/main.py:135-142`).
4. **Backend env-name mismatch (internal)** — `[DOES]` `Settings` defines both `app_env` and `env` (`app/core/config.py:7,44`); frontend reads `VITE_ENV` (`src/config/env.js:27`) but `.env.development:1` sets `VITE_APP_ENV` — so dev mode evaluates `envName` to its `"staging"` fallback.

### 5.3 Mock-data dominance
- `[DOES]` **54 of ~100 frontend screen files import `mockData` directly** (grep across `src/`; e.g. `screens/dispatcher/DispatcherAssign.jsx`, `screens/master/MasterFinancials.jsx`). Only 4 service files reference the real API client.
- `[DOES]` `src/data/mockData.js` is 43 KB — the de-facto "database" of the web app.
- `[DOES]` Every function in `src/services/tripService.js` short-circuits to fabricated responses when `env.isDemo` (`tripService.js:23-35,51-67,83-93,...`), including a hardcoded driver "Rajesh Kumar", vehicle "DL 01 AB 1234".
- `[DOES]` Mobile mirrors this: 20+ screens read `MockData.*` (`lib/screens/customer/active_trip.dart:9,27`, `lib/screens/owner/dashboard.dart:18`, etc.) even though real service classes exist in `lib/services/`.

---

## 6. Configuration & secrets

### 6.1 Hardcoded credentials found
- `[DOES]` `postgresql+asyncpg://aarogyavahan:devpassword@localhost:5432/aarogyavahan` as code default — `app/core/config.py:12-13`; repeated in `docker-compose.yml:9`, `.env.example:9-11`, `tests/conftest.py:8`. Dev-only password, but it is the **default in code**, with a startup check that only blocks it in `production` (`app/main.py:43-44`).
- `[DOES]` Secret scan (Razorpay live/test keys, Google API keys, AWS keys, PEM blocks) across the whole MVP found **no real leaked secrets** — only placeholders (`rzp_test_dev_mode` in `app/services/payment.py:168`, `lib/services/payment_service.dart:49`) and a doc example (`API_SPEC.md:1041`).
- `[DOES]` No `.env`, `env.json`, or `firebase-credentials.json` present anywhere — templates only. The committed history is a 2-commit snapshot (§9), so no secret archaeology is possible.

### 6.2 Local-machine / environment assumptions (input for Step 6 cloud-mapping)
| Assumption | Where |
|---|---|
| Postgres on `localhost:5432`, password `devpassword` | `app/core/config.py:12`, `docker-compose.yml:11` |
| Redis on `localhost:6379` | `app/core/config.py:16`, `docker-compose.yml:23` |
| API on `localhost:8000` (compose) vs `localhost:4000` (frontend dev env) | `docker-compose.yml:33` vs `.env.development:2` |
| Firebase service-account **file on disk** (`firebase-credentials.json`) | `app/core/config.py:36`, `.env.example:45` |
| OTP fallback prints to stdout in dev | `app/services/msg91.py:17-21` |
| Frontend deploy: Netlify static (`dist`) | `AaryogyaVahan/netlify.toml:1-5` |
| Mobile "deploy": Netlify static Flutter-web (`build/web`) | `AaryogyaVahan-Mobile/netlify.toml:1-14` |
| Mobile API URL baked at **compile time** via dart-define | `lib/config/app_config.dart:54-57` |
| Domain names asserted but unverified: `api.aarogyavahan.in`, `api-staging.aarogyavahan.in` | `.env.production:2`, `.env.staging:2`, `src/config/env.js:23` |

### 6.3 Security posture (as implemented)
- `[DOES]` JWT access (15 min) + refresh (7 d), separate secrets, role claim + `institution_id`/`operator_id` claims (`app/core/config.py:21-25`, `app/api/deps.py:20-48`).
- `[DOES]` Role gates exist as prebuilt dependencies for 8+ roles: customer, driver, owner, dispatcher, fleet_manager, institution_admin, master_admin, platform staff roles (`app/api/deps.py:71-81`). Per-route enforcement quality is Step 2 scope.
- `[DOES]` Frontend stores the JWT in `localStorage` with an acknowledged XSS warning and an unfinished httpOnly-cookie migration plan (`src/config/api.js:4-7,29`).
- `[DOES]` CORS denies all origins when unset (`app/core/config.py:53-57`) — secure but means a fresh local setup gets CORS-blocked silently; `.env.example:50` says "leave empty in development — all origins are allowed", **which contradicts the code**.

---

## 7. Database & schema-as-code

- Engine: PostgreSQL 16 (async SQLAlchemy). Redis for OTP/rate-limit state. Firestore as derived realtime cache (backend-only writer, `app/services/firestore.py:2-4`).
- Schema lives in two places: 13 ORM models (`app/models/*.py`) **and** hand-written Alembic migrations (`alembic/versions/0001-0003`).
- `[DOES]` **Models ≠ migrations.** Migrations create 11 tables: institutions, operators, platform_users, customers, drivers (0001), vehicles, shifts, trip_requests, trips, trip_events, payments (0002). The models `AuditLog` (`app/models/audit_log.py:23`) and `AnalyticsEvent` (`app/models/analytics_event.py:26`) have **no migration** — yet `app/services/audit.py` and `app/services/analytics.py` write to them and dedicated tests exist (`tests/test_audit.py`, `tests/test_analytics.py`). On any DB created via `alembic upgrade head`, every audit/analytics write would raise `UndefinedTableError`.
- `[DOES]` Model conventions are otherwise good: UUID PKs (`default=uuid.uuid4`), `TimestampMixin` with timezone-aware `created_at`/`updated_at` (`app/models/base_mixin.py:7-16`), soft-delete `deleted_at` on most entities, money as integer paise (`app/models/payment.py:24`), explicit FKs and indexes.
- `[DOES]` Status fields are **plain strings with comment-documented enums**, not DB enums or check constraints (e.g. `trip.py:35-36` "dispatched → driver_arrived → in_progress → completed | cancelled"; `trip_request.py:33-35`; `payment.py:28-29`). Nothing prevents an invalid state at the DB layer.
- `[DOES]` Revenue-model coverage in schema: **one** `commission_rate` Numeric(4,2) default 12.00 on `operators` (`app/models/operator.py:30-32`) and a free-text `subscription_status` on `institutions` (`institution.py:23`). **No tables for onboarding-fee matrix, subscriptions, invoices, billing runs, or platform-fee capture.** (Full revenue forensics in Step 3.)
- `[DOES]` A *second, divergent* schema exists as documentation: `AaryogyaVahan/docs/phase2-db-schema.md` (13.5 KB) and `AaryogyaVahan/DATA_MODEL_SPEC.md` (34.7 KB) — frontend-repo documents describing a backend schema. Not examined line-by-line yet; flagged for the Step 4 contradiction log.

---

## 8. Dead zones, duplicates, and fiction

### 8.1 Documentation that contradicts the code
- `[DOES]` `AaryogyaVahan-Backend/README.md:10-21` claims the architecture includes **MongoDB, Gemini API (NLP), Claude API (fare reasoning), and a WhatsApp Cloud API webhook**. Grep over `app/` for `mongo|gemini|whatsapp|anthropic`: **zero matches**. None are in `requirements.txt`. The README describes a system that was never built.
- `[DOES]` The "dispatch chat endpoint" is an echo server: `POST /v1/chat` returns `{"reply": body.message}` verbatim (`app/api/routes/chat.py:17-23`). `[MEANT]` This was the stub for the WhatsApp/NLP flow above.
- `[DOES]` `src/api/sales.api.js:5` says "calls real Express server" — no Express server exists anywhere in the MVP.

### 8.2 Unreferenced / vestigial files
- `[DOES]` Two empty screen directories: `src/screens/admin\`, `src/screens/onboarding\` (zero files).
- `[DOES]` `src/hooks/` contains a stray duplicate `AaryogyaVahan.code-workspace` (138 b) and `useVoiceAssistant.js` (249 b — near-empty stub backing the elaborate Asha voice-assistant UI components `AshaButton.jsx` 11 KB / `AshaPanel.jsx` 6.7 KB).
- `[DOES]` Committed build artifacts: `AaryogyaVahan/dist\` (174 files) and `AaryogyaVahan-Mobile/build\web\`.
- `[DOES]` `eslint-warnings.json` — 46 KB of lint output committed to the repo.
- `[DOES]` Demo/sales theater shipped inside the product: `screens/demo/DemoPage.jsx`, `screens/demo/WhatsAppDemo.jsx` (26 KB — a *simulated* WhatsApp conversation), `screens/preview/JourneyPreview.jsx` (48 KB), `src/data/demoScript.js`, `ashaScript.js`.
- `[DOES]` 9 process/spec markdown files at frontend root (CLAUDE.md, CLAUDE_AUDIT.md, CLAUDE_CONTEXT.md, CLAUDE_TESTING.md, CLAUDE_IGNORE_TIERS.md, DEVELOPMENT_FRAMEWORK.md 52 KB, API_SPEC.md 23 KB, DATA_MODEL_SPEC.md 34 KB, GAP_ANALYSIS.md 19 KB) — AI-assistant scaffolding outweighing some of the code it governs.

### 8.3 The vite.config.js source-rewriting guard
- `[DOES]` `vite.config.js` (16 KB) runs a custom "comprehensive import guard" on **every dev/build**: it regex-scans every `src/screens/**/*.jsx`, injects import statements it thinks are missing, and **writes the modified source files back to disk** (`vite.config.js:8-27`: "Writes all restored files with clean LF line endings"). Its own comments explain why: an AI coding workflow ("Cowork/Claude Code") kept overwriting screen files and losing imports (`vite.config.js:12-17`).
- `[MEANT]` A self-healing band-aid for AI-generated file corruption.
- This is the single most telling artifact in the repo: the build system was taught to repair the source code because the development process kept breaking it.

### 8.4 Duplicate implementations of the same feature
| Feature | Implementation A | Implementation B |
|---|---|---|
| Customer/driver/owner UX | React `src/screens/{customer,driver,owner}` (43 screens) | Flutter `lib/screens/{customer,driver,owner}` (30 screens) — `[MEANT]` web demo vs native app, but both fully built, both mock-driven |
| Frontend API access | `src/services/*` (axios, Bearer JWT) | `src/api/*` (fetch, cookies, phantom Express backend) |
| Mock universes | `src/data/mockData.js` (43 KB, web) | `lib/data/mock_data.dart` (10.5 KB, mobile) — independent fake datasets |
| Schema definitions | `app/models/*.py` (13 models) | Alembic migrations (11 tables) + `DATA_MODEL_SPEC.md` + `docs/phase2-db-schema.md` |
| Trip state enums | Backend `trip.py:35` comment enum | Frontend mock statuses (`tripService.js:57,164,194` use `accepted`, `in_progress`, `completed`) — backend has no `accepted` trip status (it's a *request* status) |

---

## 9. Git history

- `[DOES]` Exactly **2 commits**, both 2026-06-04 (02:47 and 03:01 IST): "Initial commit: AarogyaVahan patient transport system" and "Add AaryogyaVahan src folder". The repo is a snapshot dump, not a development history. No branches of interest, no archaeology possible (bugfix patterns, authorship, sequencing are all unrecoverable).

---

## 10. Test situation

| Suite | Exists? | Reflects real behavior? | Runnable today? |
|---|---|---|---|
| Backend pytest (14 files, ~129 KB) | Yes — per-route + per-service: auth, otp, trips, trip_service, vehicles, shifts, payments, chat, firestore, audit, analytics, health | Partially — they exercise the real FastAPI app via `httpx.ASGITransport` (`tests/conftest.py:20-23`), with fakeredis for OTP. But `conftest.py:6-9` expects a live Postgres at `localhost:5432/aarogyavahan_test`; and audit/analytics tests target tables **no migration creates** (§7). | No (no venv, no DB running). `[MEANT]` Runnable after full local setup, except where the schema gap bites. |
| Frontend Vitest (12 files) | Yes — components (Button, TopBar, BottomNav, ProtectedRoute), contexts, services | Service tests test the axios layer that nothing else uses (§5.3); component tests are genuine | No (`node_modules` absent) |
| Frontend Playwright (3 specs) | Yes — customer-booking, driver-journey, payment-flow | Not yet examined in detail | No (browsers/deps not installed) |
| Mobile (`test/`, mocktail, integration_test) | Folder + deps declared | Not yet examined in detail | No (Flutter toolchain state unknown) |

`[DOES]` Notable: there are **zero tests for dispatch/booking end-to-end across apps**, and no CI config was found in the backend (frontend has `.github/` — contents not yet examined).

---

## Recon Verdict

1. **This is a demo that was dressed as a product.** The web and mobile apps render ~130 screens from hardcoded mock data (54 web screens + 20+ mobile screens import mocks directly); the real API client is wired into only 4 web service files, and even those point at URLs the backend never served (port 4000 vs 8000, `/api/v1/*` vs `/trips/*`). End-to-end, no booking can ever have flowed through this system as committed.

2. **The backend is the healthiest organ — and it's incomplete.** FastAPI + SQLAlchemy code quality is genuinely decent (typed models, UUID PKs, paise-integer money, JWT+role deps, strict production boot checks, signature-verified webhooks), but it has no billing/subscription/onboarding-fee schema at all, its migrations are missing 2 of 13 modeled tables (audit, analytics), and its README describes MongoDB/Gemini/Claude/WhatsApp components that exist nowhere.

3. **Contradiction is structural, not incidental.** Three apps, one repo, no shared contracts: every API shape is hand-duplicated, two incompatible frontend API layers coexist (axios/Bearer vs fetch/cookie-to-a-phantom-Express-server), status enums live only in comments, and the schema is defined in four diverging places (models, migrations, two spec documents).

4. **The development process itself is visible in the wreckage.** A 2-commit git history (snapshot, June 2026), 46 KB of committed lint warnings, committed build outputs, five CLAUDE_*.md process files, and — the centerpiece — a 16 KB vite.config.js that rewrites source files on every build to repair damage the AI-assisted workflow kept inflicting. The tooling was fighting the process instead of building the product.

5. **Salvage outlook (preview, full verdicts in Step 4):** backend models/migrations/auth/payment-webhook code and the validated constants (ambulance types PTV/BLS/ALS/BODY, fare table, role taxonomy, en/hi locale files) are REFERENCE-grade; the mock datasets encode real domain thinking; nearly everything UI-side is screen-deep with no wiring worth porting.

**Single biggest structural smell:** the system has **no agreed contract anywhere** — between frontend and backend (paths, ports, auth style), between models and migrations, between README and code, between demo mode and real mode. Every layer was built against an imagined counterpart rather than the real one, which is exactly why a system this large (three apps, ~130 screens, 14 test files) never completed a single real booking.
