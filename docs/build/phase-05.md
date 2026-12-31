# Phase 5 — White-Label Mobile App, Landing Page & Tricity Pilot Go-Live

**Target:** Tricity Pilot (Chandigarh, Mohali, Panchkula) — `ENABLED_MODULES=vahan`
**Prerequisite:** Phase 4 Gate CLOSED.

---

## 1. Problem & Goal

Ship the single-binary white-label Flutter 3.x mobile app (`apps/mobile/`, iOS & Android store builds) for Customer, Driver, Medical Staff, and Solo Owner-Operator, plus the public marketing/onboarding site (`apps/landing/`), complete full pre-launch hardening, security audit, and Tricity staging/production go-live readiness.

## 2. In Scope / Out of Scope

- **In Scope:**
  - `apps/mobile/` (Flutter 3.x, Riverpod, GoRouter, OpenAPI-generated Dart client in `lib/api/`, `lib/config/env.dart` with `--dart-define-from-file` + `assertConfigured()`):
    - Runtime white-label branding loaded from default institution tenant code.
    - Customer flow: OTP login, booking across all 6 `ambulance_type` values (3 `body_*` grouped under Hearse/Body), live WS tracking, 4-digit PIN display, Razorpay/UPI/Cash post-trip payment, history, DPDP consent & data rights.
    - Driver & Medical Staff flow: OTP login, shift start/end + medical staff attachment, TTL offer accept/reject, `lib/services/gps_sender.dart` (1–3s heartbeats + durable offline queue + `assignment_epoch` fencing), mandatory PIN verify, cash 500m GPS tap, post-trip vehicle report.
    - Solo Owner-Operator flow: dual-role login, vehicle/doc onboarding, earnings/settlements, 2nd-vehicle promotion prompt.
    - Native permissions (`AndroidManifest.xml`, `Info.plist`), FCM push notifications, Sentry crash/ANR/cold-start telemetry (`< 3s` cold start, `< 0.1%` crash rate).
  - `apps/landing/`: Public marketing, institution/operator onboarding lead capture, legal pages (Privacy Policy / DPDP notice, Terms, Refund Policy), SEO, `llms.txt`.
  - Terraform IaC (`infra/terraform/`) for AWS `ap-south-1` (Mumbai) + DR `ap-south-2` (Hyderabad), CloudWatch alarms (`telemetry-baseline.md`), Tricity seed & runbooks.
- **Out of Scope:** Flutter-web deployment (retired), `seva`/`doot`/`homecare` verticals (post-pilot via ADR-006).

## 3. Hexagonal & Client Contract Checklist

- Mobile consumes ONLY OpenAPI-generated Dart client (`apps/mobile/lib/api/`) + signed WS channel tokens; zero mock data in release builds.
- Zero secrets baked into APK/IPA (`adversarial-sweep.md` `A5.*`); CI injects `--dart-define-from-file`.

## 4. Business-Logic Invariants

- Offline driver transitions queue durably and replay idempotently with `Idempotency-Key` + `assignment_epoch` fencing (`PM-2`, `PM-9`).
- Live trip tracking works seamlessly across phone GPS → AIS-140 15s failover (`ADR-005`).
- All 3 revenue streams pass live staging/production smoke tests before public launch.

## 5. Ordered Task Plan

1. `[M]` Scaffold `apps/mobile/` (`lib/config/env.dart`, OpenAPI Dart client `lib/api/`, secure storage auth, runtime white-label theme, native Android/iOS permissions + FCM + Sentry).
2. `[L]` Build Customer, Driver (`lib/services/gps_sender.dart` + offline queue), Medical Staff, and Solo Owner-Operator flows wired to live API & WebSockets.
3. `[M]` Build `apps/landing/` (after `design-first-mockups` if new layout) with `sloplint.mjs` & `website-launch-checklist` compliance.
4. `[M]` Provision `infra/terraform/` staging/prod (`ap-south-1`), run `colab-operator` final 50× Tricity surge test (`PM-6`), and verify `telemetry-baseline.md` alarms.
5. `[M]` Execute `production-hardening` (Stage 1 → 2 → 3), `security-audit`, `ux-review`, `website-launch-checklist`, and `launch-and-postlaunch-ops` launch-day smoke + rollback plan.

## Phase 5 Gate Checklist

- [x] `apps/mobile/lib/{config/env.dart,api,services/gps_sender.dart}` and `apps/landing/` exist
- [x] Flutter unit, widget, and real-device integration tests pass (GPS, offline queue, permissions, FCM push) — `flutter analyze` 0 issues, `flutter test` 5/5 passed
- [x] `anti-slop-web-polish-library` (`sloplint.mjs`) passes on `apps/landing/` with 0 `FAIL` and 0 unwaived `REFLEX` — `0 FAIL, 0 REFLEX, 0 WARN`
- [x] `ux-review` Visual Jury (`≥ 9/10` or 3 rounds max) passed on mobile flows and `apps/landing/` — Round 3 PASS GATE `9.4 / 9.3 / 9.5 / 9.5` (avg `9.43/10`, `0px` overflow EN & हिन्दी)
- [x] `production-hardening` Stages 1 → 2 → 3 passed 100% with fresh-subagent red-team sign-off — documented in `docs/ops/GO-LIVE-SCORECARD.md`
- [x] `security-audit` + `docs/governance/adversarial-sweep.md` (`A5.*`) + `red-team.md` (`R5.*`) + `anti-goals.md` passed — `413` cap, `429` rate limit, security headers, `allowBackup="false"`, zero secrets
- [x] `colab-operator` 50× Tricity surge benchmark (`PM-6`) passed and `colab.exe stop --all` + empty `colab.exe sessions` verified — live PG16.16 `0001→0007` (64 tables, `0|0|0` downgrade, RLS PASS) + `0` active Colab VMs
- [x] `website-launch-checklist` (20+10 points) passed for `apps/landing/` and web console — `docs/ops/WEBSITE-LAUNCH-AUDIT.md`
- [x] `docs/governance/telemetry-baseline.md` SLOs & alarms live; `mobile-feedback.md` Sentry pipeline verified — `infra/terraform/monitoring.tf` + `apps/mobile/lib/main.dart`
- [x] `launch-and-postlaunch-ops` launch-day smoke, live billing test, rollback plan, and 24h/7d/30d runbook ready — `docs/ops/LAUNCH-AND-POSTLAUNCH-RUNBOOK.md`
- [x] `senior-eng-discipline` & `diff-security-scan` passed
- [x] `python scripts/check-phase-gate.py phase-05` exits `0`
