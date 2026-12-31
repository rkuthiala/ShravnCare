# AarogyaVahan — SCHEMA

**Status:** founding schema for the rebuild. PostgreSQL 16. Companion to `docs/architecture/ARCHITECTURE.md`; failure-scenario references (PM-x) point to `docs/forensics/05-premortem.md`.

---

## 0. Global conventions (binding)

1. **Primary keys:** `id UUID PK DEFAULT gen_random_uuid()` (UUIDv4) on every table unless stated.
2. **Timestamps:** `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()` (trigger-maintained). Always UTC, always timezone-aware.
3. **Soft delete:** `deleted_at TIMESTAMPTZ NULL` on mutable business tables; queries filter `deleted_at IS NULL` via default ORM scope + RLS policy.
4. **Append-only tables** (marked ⛔️): no `updated_at`, no `deleted_at`, no UPDATE/DELETE grants — corrections are compensating rows. Applies to: `trip_events`, `payment_events`, `ledger_entries`, `audit_logs`, `operator_promotions`, `outbox_events`, `webhook_inbox` (processing columns excepted), `user_consents`, `breach_log`, `driver_heartbeats`.
5. **Foreign keys:** always explicit. Default `ON DELETE RESTRICT` (hard deletes are exceptional; soft delete is the norm). Exceptions stated per table.
6. **Money:** `*_paise BIGINT` — integer paise, never float/numeric for amounts. Percentages as basis points `*_bp INTEGER` (12% = 1200).
7. **Statuses:** Postgres `ENUM` types or `TEXT + CHECK` constraints — never free strings (predecessor lesson: comment-documented enums drifted, `_forensics/04 C4/C20`). State machines listed per table; transitions enforced in module services, vocabulary enforced in DB.
8. **Tenancy:** every tenant-scoped table carries `tenant_id UUID NOT NULL FK→tenants.id` with **RLS policy** `tenant_id = current_setting('app.tenant_context')::uuid` (platform roles use a separate policy with audited bypass). Includes audit/analytics tables (predecessor omitted tenant stamps there — `_forensics/02 §4.2`).
9. **Concurrency:** mutable operational entities carry `lock_version INTEGER NOT NULL DEFAULT 0` (optimistic); claim operations additionally use `SELECT … FOR UPDATE` (PM-1).
10. **Standard columns are not repeated in the tables below** — assume §0.1–0.3 unless a table is marked ⛔️ append-only.

Common enums:
`ambulance_type`: `ptv | bls | als | body_basic | body_ac | body_deep_freeze` (6 lowercase values; UI may group the 3 `body_*` types under one Hearse/Body tab).
`vertical_code`: `vahan | seva | doot | homecare` (modular ecosystem vertical discriminator — ADR-006; defaults to `'vahan'` for Tricity Pilot).
`actor_role`: `customer | driver | medical_staff | operator_owner | dispatcher | fleet_manager | institution_admin | platform_approvals | platform_finance | platform_ops | relationship_manager | master_admin | system`.

*`medical_staff` covers paramedics and ALS clinical staff who must be present on BLS/ALS shifts. They hold their own login and appear in shift rosters — G3 fix.*

---

## 1. Core / Tenancy

### tenants
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | tenant id (the value RLS keys on) |
| kind | enum | `institution \| solo_operator \| platform` NOT NULL | solo owner-drivers are real micro-tenants → promotion is a kind transition, not data migration (PM-5) |
| name | text | NOT NULL | display name |
| status | enum | `pending \| active \| grace \| overdue \| suspended_billing \| offboarding \| offboarded` NOT NULL DEFAULT 'pending' | account state machine (`_forensics/03 §1.8 [SHOULD]`); `suspended_billing` never blocks active trips (PM-4) |
| active_vehicle_count | int | NOT NULL DEFAULT 0 | **deliberate denormalization D5** — transactional counter for threshold + billing checks |
| cash_fee_pending_paise | bigint | NOT NULL DEFAULT 0 | **G13 fix** — running balance of platform fees accrued from cash trips not yet recovered through settlement; reset to 0 each settlement cycle; transactional counter (same pattern as active_vehicle_count) |
| region_code | text | NOT NULL | city/region cell for surge isolation (PM-6) |

### tenant_vertical_entitlements *(ADR-006)*
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| tenant_id | uuid | FK→tenants.id NOT NULL | RLS scope |
| vertical_code | vertical_code | NOT NULL | `vahan \| seva \| doot \| homecare` |
| is_enabled | bool | NOT NULL DEFAULT true | per-tenant vertical entitlement |
| enabled_at | timestamptz | NOT NULL DEFAULT now() | |
| disabled_at | timestamptz | NULL | |
| updated_by | uuid | FK→users.id NOT NULL | platform/master admin audit |
| | | UNIQUE(tenant_id, vertical_code) | one entitlement row per tenant + vertical |

### institutions
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| tenant_id | uuid | PK, FK→tenants.id | 1:1 extension of an institution-kind tenant |
| institution_type | enum | `hospital \| clinic \| diagnostic_centre \| nursing_home \| ngo \| other` NOT NULL | from onboarding checklist evidence |
| gstin | text | UNIQUE NULL | tax identity (onboarding docs) |
| registration_no | text | NULL | facility registration |
| city / state | text | NOT NULL | location |
| admin_user_id | uuid | FK→users.id NULL | primary admin |

### operators
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | operator aggregate (supply-side owner) |
| tenant_id | uuid | FK→tenants.id NOT NULL | owning tenant (own micro-tenant if solo; institution tenant if attached) |
| kind | enum | `solo_owner_driver \| fleet_operator \| institution_owned` NOT NULL | drives threshold + billing profile |
| owner_user_id | uuid | FK→users.id NOT NULL | the human owner (may also hold a driver role grant) |
| display_name | text | NOT NULL | business/owner name |
| onboarding_status | enum | `pending \| documents_submitted \| approved \| offboarded` NOT NULL | salvaged enum, now with real transitions |
| payout_account_ref | text | NULL | tokenized bank/UPI ref for settlements |
| platform_fee_bp_override | int | NULL CHECK (0–10000) | stream-3 override; NULL = inherit (replaces never-read `commission_rate`) |

### operator_promotions ⛔️
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| operator_id | uuid | FK→operators.id NOT NULL | who |
| from_kind / to_kind | enum | operator kind, NOT NULL | e.g. solo_owner_driver → fleet_operator/institution |
| from_tenant_id / to_tenant_id | uuid | FK→tenants.id NOT NULL | records the tenant-kind transition |
| trigger | enum | `second_vehicle_activation \| voluntary \| admin` NOT NULL | why (PM-5) |
| fleet_size_at_trigger | int | NOT NULL | evidence snapshot |
| effective_at | timestamptz | NOT NULL | billing boundary — splits subscription line items (PM-4/5) |
| approved_by | uuid | FK→users.id NOT NULL | accountability |
| created_at | timestamptz | NOT NULL DEFAULT now() | append-only history of the threshold rule |

### onboarding_applications
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| applicant_kind | enum | `institution \| solo_operator \| promotion` NOT NULL | promotion cases reuse the pipeline |
| tenant_id | uuid | FK→tenants.id NULL | set once tenant provisioned |
| operator_id | uuid | FK→operators.id NULL | for promotion cases |
| status | enum | `draft \| submitted \| under_review \| clarification_requested \| approved \| rejected` NOT NULL | recovered pipeline (`_forensics/03 §1.8`) |
| declared_fleet_size | int | NOT NULL | input to onboarding fee matrix (stream 1) |
| assigned_reviewer_id | uuid | FK→users.id NULL | approvals-staff workflow |
| clarification_note | text | NULL | reviewer ↔ applicant loop |
| decided_at | timestamptz | NULL | terminal timestamp |

### application_documents
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| application_id | uuid | FK→onboarding_applications.id NOT NULL ON DELETE CASCADE | pure child |
| doc_type | enum | `registration_certificate \| gst_certificate \| owner_pan \| facility_accreditation \| clinic_license \| other` | salvaged checklist |
| s3_key | text | NOT NULL | object storage pointer |
| status | enum | `uploaded \| pending \| verified \| mismatch` NOT NULL DEFAULT 'uploaded' | per-doc verification states (salvaged) |
| reviewed_by | uuid | FK→users.id NULL | |

### offboarding_cases / offboarding_steps
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (case) id | uuid | PK | saga root (PM-7) |
| tenant_id | uuid | FK→tenants.id NOT NULL | |
| reason | text | NOT NULL | |
| status | enum | `open \| draining \| settling \| revoking \| archived \| aborted` NOT NULL | saga phases |
| (step) id | uuid | PK | |
| case_id | uuid | FK→offboarding_cases.id NOT NULL ON DELETE CASCADE | |
| step_kind | enum | `freeze_bookings \| drain_trips \| settle_ledger \| final_invoice \| revoke_access \| archive` | ordered, compensable |
| seq | int | NOT NULL, UNIQUE(case_id, seq) | ordering |
| status | enum | `pending \| running \| done \| failed \| compensated` NOT NULL | resumable + idempotent |
| detail | jsonb | NULL | per-step evidence (e.g. drained trip ids) |

---

## 2. Identity & Access

### users
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | one row per human (or service identity) |
| phone | text | UNIQUE NULL (E.164) | OTP identity; null for console-only staff |
| email | text | UNIQUE NULL | console identity |
| name | text | NOT NULL | |
| preferred_language | text | NOT NULL DEFAULT 'en' CHECK in ('en','hi') | feeds Notifications templates |
| standing | enum | `active \| suspended \| offboarded` NOT NULL DEFAULT 'active' | admin-controlled standing (availability is *derived*, never stored — `_forensics/03 §1.5`) |
| is_service_identity | bool | NOT NULL DEFAULT false | billing-engine, sweepers etc. (least-privilege map) |

### role_grants
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| user_id | uuid | FK→users.id NOT NULL | |
| role | actor_role | NOT NULL | one of the role catalog |
| tenant_id | uuid | FK→tenants.id NULL | scope (NULL only for platform_* / master_admin) |
| operator_id | uuid | FK→operators.id NULL | scope for driver / operator_owner |
| granted_by | uuid | FK→users.id NOT NULL | accountability |
| revoked_at | timestamptz | NULL | revocation without row loss |
| | | UNIQUE(user_id, role, tenant_id, operator_id) WHERE revoked_at IS NULL | no duplicate live grants; **multi-role per person** fixes single-role tokens (`_forensics/02 §5`) |

### customer_memberships
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | customer ↔ tenant affiliation |
| user_id | uuid | FK→users.id NOT NULL | |
| tenant_id | uuid | FK→tenants.id NOT NULL | |
| member_code | text | NULL UNIQUE | institution's member id |
| is_platform_default | bool | NOT NULL DEFAULT false | **G8 fix** — true on the auto-created membership to the platform tenant; every registered user gets exactly one row with this flag; it is the fallback when no institution membership is active |
| status | enum | `invited \| pending_approval \| active \| suspended \| exited` NOT NULL | approval machine that the predecessor lacked an endpoint for (`_forensics/03 §1.7`); auto-created platform membership is inserted as `active` |
| approved_by | uuid | FK→users.id NULL | institution_admin action, audited; NULL for auto-created platform memberships |
| | | UNIQUE(user_id, tenant_id) | one membership per tenant; multi-tenant customers = multiple rows (replaces dead `multi_institution` flag) |
| | | UNIQUE(user_id) WHERE is_platform_default = true | exactly one platform-default membership per user |

*Registration invariant: `CreateUser` transaction inserts the user row AND a `customer_memberships` row pointing to the platform tenant (`is_platform_default=true`, `status='active'`). This keeps `trip_requests.membership_id NOT NULL` without nullable FK handling anywhere downstream.*

### user_consents ⛔️
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| user_id | uuid | FK→users.id NOT NULL | |
| tenant_id | uuid | FK→tenants.id NULL | scope of consent |
| consent_text_id | uuid | FK→consent_texts.id NOT NULL | exact text versioned (DPDP) |
| action | enum | `granted \| withdrawn` NOT NULL | event, not flag (replaces single `consent_given_at`) |
| purpose | enum | `emergency_dispatch \| billing \| analytics_aggregate \| abdm_sharing \| marketing` NOT NULL | salvaged DPDP purpose enum |
| recorded_at | timestamptz | NOT NULL DEFAULT now() | |

### console_credentials
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| user_id | uuid | PK, FK→users.id | 1:1 |
| password_hash | text | NOT NULL (argon2id) | console login (the auth path the predecessor's frontend called but never built — C9) |
| totp_secret_enc | text | NULL | staff 2FA |
| last_login_at | timestamptz | NULL | |

### device_tokens
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| user_id | uuid | FK→users.id NOT NULL | |
| platform | enum | `android \| ios \| web` NOT NULL | |
| fcm_token | text | NOT NULL UNIQUE | push delivery (the registration endpoint FCM never had — `_forensics/03 §5`) |
| last_seen_at | timestamptz | NOT NULL | pruning |

*(OTP state, attempt counters, JTI denylist, refresh-token rotation state: Redis, per salvaged design — deliberately not tables.)*

---

## 3. Fleet

### driver_profiles
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| user_id | uuid | PK, FK→users.id | 1:1 with the person |
| operator_id | uuid | FK→operators.id NOT NULL | employer |
| tenant_id | uuid | FK→tenants.id NOT NULL | RLS scope |
| license_number | text | NOT NULL UNIQUE | |
| license_expiry | date | NOT NULL | sweeper-enforced (predecessor stored, never read) |
| rating_avg | numeric(3,2) | NULL | maintained by feedback events |
| rating_count | int | NOT NULL DEFAULT 0 | |
| rejection_score | int | NOT NULL DEFAULT 0 | fed by `OfferRejected/TimedOut` (revives orphaned intent; thresholds in dispatch_policies) |
| face_photo_s3_key | text | NULL | identity verification |

### driver_documents / vehicle_documents
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| driver_user_id / vehicle_id | uuid | FK NOT NULL | owner row |
| tenant_id | uuid | FK→tenants.id NOT NULL | RLS |
| doc_type | enum | driver: `license \| id_proof \| medical_cert`; vehicle: `rc \| insurance \| fitness \| pollution \| permit` | |
| s3_key | text | NOT NULL | |
| expires_on | date | NULL | expiry sweeper → auto-block + notification |
| status | enum | `uploaded \| verified \| rejected \| expired` NOT NULL | |

### medical_staff_profiles *(G1 fix)*
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| user_id | uuid | PK, FK→users.id | 1:1 with the person; user holds `medical_staff` role grant |
| tenant_id | uuid | FK→tenants.id NOT NULL | RLS scope; staff may be employed by an institution or independently registered |
| qualification | enum | `bls_paramedic \| als_paramedic \| doctor \| nurse \| first_responder` NOT NULL | determines which ambulance types they can staff |
| certification_number | text | NOT NULL UNIQUE | regulatory credential id |
| certification_expiry | date | NOT NULL | expiry sweeper → auto-block from BLS/ALS shifts |
| certification_s3_key | text | NULL | scanned credential document |
| is_verified | bool | NOT NULL DEFAULT false | platform approvals staff sets true after document review |
| rating_avg | numeric(3,2) | NULL | maintained by feedback events |
| rating_count | int | NOT NULL DEFAULT 0 | |

### vehicles
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| operator_id | uuid | FK→operators.id NOT NULL | owner |
| tenant_id | uuid | FK→tenants.id NOT NULL | RLS scope |
| registration_number | text | NOT NULL UNIQUE | plate |
| vertical_code | vertical_code | NOT NULL DEFAULT 'vahan' | modular vertical discriminator (ADR-006) |
| ambulance_type | ambulance_type | NOT NULL | `ptv \| bls \| als \| body_basic \| body_ac \| body_deep_freeze` |
| make_model | text | NOT NULL | |
| year | int | NOT NULL CHECK (1990–2100) | |
| lifecycle | enum | `draft \| pending_verification \| verified \| in_service \| maintenance \| blocked \| retired` NOT NULL DEFAULT 'draft' | **G10 fix** — `pending_verification` is the state after documents uploaded but before platform approvals staff reviews them; vehicle cannot be dispatched until `verified`; admin document review queue works against this state |
| lock_version | int | NOT NULL DEFAULT 0 | reassign/maintenance races |
| activated_at / retired_at | timestamptz | NULL | feed subscription line items (PM-4) |
| ais140_device_id | text | UNIQUE NULL | **G16 fix** — hardware IMEI or device serial configured on the physical AIS-140 unit; used to look up the vehicle from hardware payload |
| ais140_api_key_hash | text | NULL | **G16 fix** — argon2id hash of the per-vehicle API key provisioned during hardware installation; hardware sends plaintext key in each heartbeat; server hashes and matches; NULL until hardware commissioned |
| ais140_integrated_at | timestamptz | NULL | **G5 fix** — timestamp of first AIS-140 heartbeat received; NULL means no hardware contact yet; 45-day grace starts from `activated_at` (ADR-005) |
| ais140_compliance_blocked | bool | NOT NULL DEFAULT false | **G5 fix** — set `true` after 45-day grace expires with no AIS-140 heartbeat; vehicle still dispatched (soft block) but compliance warning raised to operator and platform ops |

**Threshold guard (PM-5):** `ActivateVehicle` runs in one transaction: `SELECT … FOR UPDATE` on the operator row → if `operators.kind='solo_owner_driver'` and `tenants.active_vehicle_count >= 1` → require open approved promotion case, else reject `PROMOTION_REQUIRED`; on success increment `active_vehicle_count`.

### maintenance_cases
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| vehicle_id | uuid | FK→vehicles.id NOT NULL | |
| tenant_id | uuid | FK→tenants.id NOT NULL | |
| kind | enum | `scheduled \| breakdown \| restock \| document_block` | restock from post-trip reports |
| status | enum | `open \| in_progress \| resolved` NOT NULL | open case ⇒ vehicle not dispatch-eligible |
| notes | text | NULL | |

### shifts
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| driver_user_id | uuid | FK→users.id NOT NULL | |
| vehicle_id | uuid | FK→vehicles.id NOT NULL | must belong to driver's operator (service check) |
| operator_id | uuid | FK→operators.id NOT NULL | closes predecessor G5 |
| tenant_id | uuid | FK→tenants.id NOT NULL | |
| status | enum | `active \| ended \| abandoned` NOT NULL | `abandoned` set by sweeper (invariant #5) |
| started_at | timestamptz | NOT NULL | |
| ended_at | timestamptz | NULL | |
| lock_version | int | NOT NULL DEFAULT 0 | |
| | | **UNIQUE(driver_user_id) WHERE status='active'** | one shift per driver — now a DB invariant |
| | | **UNIQUE(vehicle_id) WHERE status='active'** | **D2** — one shift per vehicle (closes G4 / PM-1) |

### shift_staff *(G2 fix — junction table)*
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| shift_id | uuid | FK→shifts.id NOT NULL ON DELETE CASCADE | the shift this staff member is attached to |
| staff_user_id | uuid | FK→users.id NOT NULL | must have `medical_staff` role grant |
| tenant_id | uuid | FK→tenants.id NOT NULL | RLS |
| role_on_shift | enum | `paramedic \| als_paramedic \| doctor \| nurse` NOT NULL | what they're doing on this shift |
| joined_at | timestamptz | NOT NULL DEFAULT now() | |
| left_at | timestamptz | NULL | NULL = still on shift |
| | | UNIQUE(shift_id, staff_user_id) WHERE left_at IS NULL | one active attachment per person per shift |

*Dispatch eligibility: BLS shifts require ≥1 `bls_paramedic` or `paramedic` row with `left_at IS NULL`. ALS shifts require ≥1 `als_paramedic` or `doctor`. Checked by dispatch ranking before offer is created.*

### driver_heartbeats ⛔️ (partitioned by day)
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | bigserial | PK (within partition) | high-volume telemetry |
| shift_id | uuid | FK→shifts.id NOT NULL | |
| trip_id | uuid | FK→trips.id NULL | breadcrumb during trips → server-side distance (closes G3) |
| tenant_id | uuid | NOT NULL | RLS |
| lat / lng | numeric(10,7) | NOT NULL CHECK ranges | |
| accuracy_m | numeric(6,1) | NULL | |
| source | enum | `phone \| ais140` NOT NULL DEFAULT 'phone' | **G4 fix** — which GPS stream produced this heartbeat (ADR-005); switchover logic: if last phone heartbeat > 15s old and AIS-140 heartbeat is recent, AIS-140 becomes authoritative; threshold configurable via system_config |
| recorded_at | timestamptz | NOT NULL | BRIN-indexed; contact-lost sweeper input (PM-2); live position mirrored in Redis |

---

## 4. Booking / Trips

### trip_requests
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| tenant_id | uuid | FK→tenants.id NOT NULL | |
| customer_user_id | uuid | FK→users.id NOT NULL | |
| membership_id | uuid | FK→customer_memberships.id NOT NULL | affiliation evidence at booking time |
| pickup_lat/lng, drop_lat/lng | numeric(10,7) | NOT NULL CHECK ranges | |
| pickup_address / drop_address | text | NOT NULL | |
| vertical_code | vertical_code | NOT NULL DEFAULT 'vahan' | modular vertical discriminator (ADR-006) |
| ambulance_type | ambulance_type | NOT NULL | |
| priority | enum | `emergency \| scheduled \| transfer` NOT NULL DEFAULT 'emergency' | load-shedding classes (PM-6) |
| notes | text | NULL | |
| payment_method | enum | `online \| cash` NOT NULL | **G6 fix** — patient selects at booking; determines post-trip payment flow |
| fare_estimate_paise | bigint | NULL | **G6 fix** — pre-computed fare estimate shown to patient at booking (informational only; actual fare computed at completion from `distance_km_telemetry`) |
| status | enum | `pending \| offered \| assigned \| cancelled_by_customer \| expired \| unserviceable` NOT NULL DEFAULT 'pending' | [SHOULD] machine; `expired/unserviceable` set by sweeper/dispatch — no immortal pendings (invariant #5) |
| expires_at | timestamptz | NOT NULL | |
| cancel_reason | text | NULL | |
| lock_version | int | NOT NULL DEFAULT 0 | |
| | | **Partial unique: UNIQUE(customer_user_id) WHERE status IN ('pending','offered')** | **D3 backstop** — retry storms can't fan out duplicate dispatches (PM-9/F9) |

### trips
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| request_id | uuid | FK→trip_requests.id NOT NULL UNIQUE | 1:1 with accepted request |
| tenant_id | uuid | FK→tenants.id NOT NULL | **D1 denormalization** (also operator/vehicle/driver below) — survives offboarding + report queries without joins through mutable rows (F7/F8) |
| customer_user_id | uuid | FK→users.id NOT NULL | |
| driver_user_id | uuid | FK→users.id NOT NULL | |
| vehicle_id | uuid | FK→vehicles.id NOT NULL | |
| operator_id | uuid | FK→operators.id NOT NULL | settlement attribution |
| shift_id | uuid | FK→shifts.id NOT NULL | dispatch evidence |
| vertical_code | vertical_code | NOT NULL DEFAULT 'vahan' | modular vertical discriminator (ADR-006) |
| ambulance_type | ambulance_type | NOT NULL | snapshot (request may age) |
| status | enum | `assigned \| en_route \| arrived \| patient_verified \| in_progress \| contact_lost \| completed \| cancelled \| no_show \| settled` NOT NULL DEFAULT 'assigned' | Step 3 [SHOULD] machine; `patient_verified` required before `in_progress` (closes C16); `contact_lost` visible degraded state (PM-2) |
| assignment_epoch | int | NOT NULL DEFAULT 1 | fencing token — incremented on reassign; stale offline replays rejected (PM-2) |
| pin_hash | text | NOT NULL | 4–6 digit PIN, hashed (plaintext PIN never stored/synced — predecessor pushed it to Firestore) |
| distance_km_telemetry | numeric(8,2) | NULL | haversine over heartbeats — authoritative fare input (closes G3) |
| distance_km_driver_claim | numeric(8,2) | NULL | dispute lane |
| fare_paise | bigint | NULL | computed at completion |
| fare_policy_snapshot | jsonb | NULL | **D4** — base/per-km/caps used, frozen (PM-4 invariant #7) |
| platform_fee_bp | int | NULL | resolved rate snapshot (stream 3) |
| platform_fee_paise / operator_net_paise | bigint | NULL | the split, stored not derived |
| cancelled_by | actor_role | NULL | |
| cancel_stage | enum | `pre_en_route \| en_route \| after_arrival \| in_progress` NULL | feeds cancellation-fee policy |
| cancel_reason | text | NULL | |
| started_at / completed_at / cancelled_at / settled_at | timestamptz | NULL | |
| cash_amount_paise | bigint | NULL | **G9 fix** — explicit cash amount (equals `fare_paise` for cash trips; NULL for online trips); kept separate for reconciliation clarity |
| cash_collected_by_user_id | uuid | FK→users.id NULL | **G9 fix** — driver user id who recorded the cash collection tap |
| cash_collected_at | timestamptz | NULL | **G9 fix** — timestamp of "Cash Collected" tap |
| cash_gps_lat / cash_gps_lng | numeric(10,7) | NULL | **G9 fix** — GPS coordinates recorded at cash collection; must be within 500m of `drop_lat/lng` (GPS guard); stored for dispute resolution |
| cash_location_disputed | bool | NOT NULL DEFAULT false | **G9 fix** — set true by ops when GPS guard threshold fails but payment was manually overridden |
| lock_version | int | NOT NULL DEFAULT 0 | dispatcher-vs-driver races |
| | | **UNIQUE(vehicle_id) WHERE status IN ('assigned','en_route','arrived','patient_verified','in_progress')** | **D2** — one live trip per ambulance (PM-1) |
| | | same partial unique on driver_user_id | one live trip per driver |

### trip_events ⛔️
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| trip_id | uuid | FK→trips.id NOT NULL | |
| tenant_id | uuid | NOT NULL | RLS |
| event_type | text | NOT NULL | transition or significant event |
| actor_user_id | uuid | NULL | who |
| actor_role | actor_role | NOT NULL | incl. `system` (sweepers) |
| idempotency_key | text | NULL **UNIQUE** | transition replay dedup (PM-2/PM-9) |
| assignment_epoch | int | NOT NULL | fencing evidence |
| payload | jsonb | NULL | distance, fare, reasons |
| occurred_at | timestamptz | NOT NULL DEFAULT now() | salvaged append-only pattern |

### trip_feedback / post_trip_reports
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (feedback) trip_id | uuid | PK, FK→trips.id | one per trip |
| rating | int | NOT NULL CHECK 1–5 | feeds driver rating job |
| comment | text | NULL | |
| (report) trip_id | uuid | PK, FK→trips.id | driver vehicle report |
| vehicle_state | enum | `ready \| restock \| issue` NOT NULL | opens maintenance_cases |
| detail | jsonb | NULL | restock items / issue description |

---

## 5. Dispatch

### dispatch_offers
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| request_id | uuid | FK→trip_requests.id NOT NULL | |
| shift_id | uuid | FK→shifts.id NOT NULL | the candidate (driver+vehicle) |
| tenant_id | uuid | FK→tenants.id NOT NULL | |
| rank | int | NOT NULL | matcher ordering |
| status | enum | `pending \| accepted \| rejected \| timed_out \| withdrawn` NOT NULL DEFAULT 'pending' | offer machine (`_forensics/03 §3 [SHOULD]`) |
| expires_at | timestamptz | NOT NULL | TTL; sweeper times out |
| responded_at | timestamptz | NULL | |
| | | UNIQUE(request_id, shift_id) | no duplicate offers |
| | | **UNIQUE(request_id) WHERE status='accepted'** | exactly one winner per request — DB-level claim backstop (PM-1) |

**Claim protocol (PM-1):** `AcceptOffer` = one transaction: `FOR UPDATE` on offer + request rows → validate offer pending/unexpired, request `offered` → re-validate eligibility against Fleet source of truth (PM-8: shift active, vehicle in_service, no live trip) → set offer accepted, request `assigned`, insert trip (partial uniques as backstop) → outbox events. Manual dispatcher assignment enters the same function.

### dispatch_policies / surge_states
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (policy) id | uuid | PK | |
| tenant_id | uuid | FK→tenants.id NULL | NULL = platform default; tenant override row wins |
| offer_ttl_seconds | int | NOT NULL DEFAULT 30 | |
| max_parallel_offers | int | NOT NULL DEFAULT 1 | sequential vs broadcast |
| search_radius_km | numeric(5,1) | NOT NULL | widened in surge |
| rejection_flag_threshold / max_daily_rejections | int | NOT NULL DEFAULT 3 / 8 | salvaged shadow-spec constants |
| (surge) region_code | text | PK | city cell |
| level | enum | `normal \| elevated \| surge` NOT NULL | explicit operational state (PM-6) |
| activated_by | uuid | FK→users.id NULL | NULL = auto (queue-depth SLO) |
| activated_at / deactivated_at | timestamptz | | |

---

## 6. Billing & Revenue

### onboarding_fee_matrix (stream 1 — per-ambulance-type platform defaults)
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| ambulance_type | ambulance_type | NOT NULL | per-ambulance-type onboarding fee paid at vehicle registration submission |
| kind | enum | `solo_operator \| institution` NOT NULL | solo vs institution rate |
| fee_paise | bigint | NOT NULL | one-time onboarding fee in paise (7-day refund window on withdrawal) |
| effective_from | timestamptz | NOT NULL | versioned pricing |
| retired_at | timestamptz | NULL | never delete pricing history |
| | | UNIQUE(ambulance_type, kind) WHERE retired_at IS NULL | one live onboarding fee per type+kind |

### tenant_fee_overrides ("customizable per institution")
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| tenant_id | uuid | FK→tenants.id NOT NULL | |
| fee_kind | enum | `onboarding \| per_vehicle_subscription \| platform_fee_bp \| cancellation` NOT NULL | one override mechanism for all streams |
| amount_paise | bigint | NULL | for flat-amount kinds |
| rate_bp | int | NULL | for percentage kinds |
| negotiated_by | uuid | FK→users.id NOT NULL | accountability |
| effective_from / retired_at | timestamptz | NOT NULL / NULL | versioned |
| | | UNIQUE(tenant_id, fee_kind) WHERE retired_at IS NULL | one live override per kind |

### subscription_plans *(G7 fix — missing table)*
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| ambulance_type | ambulance_type | NOT NULL | `ptv \| bls \| als \| body_basic \| body_ac \| body_deep_freeze` — per-type pricing |
| kind | enum | `solo_operator \| institution` NOT NULL | solo operators pay different rates to institutions |
| onboarding_fee_paise | bigint | NOT NULL DEFAULT 0 | per-ambulance-type one-time onboarding fee paid at vehicle registration |
| monthly_rate_paise | bigint | NOT NULL | standard monthly rate per vehicle |
| trial_mandate_paise | bigint | NOT NULL DEFAULT 100 | Try & Buy mandate charge (typically ₹1 = 100 paise) |
| default_trial_days | int | NOT NULL DEFAULT 14 CHECK (default_trial_days >= 0) | optional default trial duration (`0` = no trial; editable in Master Admin) |
| effective_from | timestamptz | NOT NULL | versioned pricing |
| retired_at | timestamptz | NULL | never delete pricing history |
| | | UNIQUE(ambulance_type, kind) WHERE retired_at IS NULL | one live rate per type+kind |

### subscriptions *(G11 + G15 fix — reconciled with billing doc)*
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| tenant_id | uuid | FK→tenants.id NOT NULL UNIQUE | one active subscription per tenant |
| vertical_code | vertical_code | NOT NULL DEFAULT 'vahan' | modular vertical discriminator (ADR-006) |
| plan_id | uuid | FK→subscription_plans.id NOT NULL | which plan row was selected at subscription creation |
| mode | enum | `standard \| try_and_buy` NOT NULL | Standard = immediate charge; Try & Buy = ₹1 mandate then X-day trial |
| status | enum | `pending \| trial \| active \| payment_failed \| frozen \| cancelled` NOT NULL | **G15 fix** — replaces old `active \| paused \| terminated`; `frozen` = grace exhausted, dispatch blocked; `payment_failed` = NPCI retry in progress |
| billing_anchor_day | int | NOT NULL CHECK 1–28 | cycle start day; drives proration boundary |
| current_period_start / current_period_end | timestamptz | NOT NULL | active billing window |
| next_billing_date | timestamptz | NULL | NULL during trial; set when trial converts |
| trial_days_override | int | NULL CHECK (trial_days_override >= 0) | optional per-signup override of global `default_trial_days` (`0` = no trial); every override logged in `audit_logs` |
| trial_ends_at | timestamptz | NULL | Try & Buy only; full charge triggered on this date |
| trial_mandate_payment_id | text | NULL | Razorpay mandate payment id for the ₹1 charge |
| grace_limit_per_year | int | NOT NULL DEFAULT 3 | configurable per tenant (default 3, shadow-spec constant) |
| grace_periods_used_this_year | int | NOT NULL DEFAULT 0 | dunning state; reset each calendar year |
| grace_year | int | NOT NULL DEFAULT 0 | calendar year of the grace counter (reset trigger) |
| payment_details | jsonb | NULL | UPI AutoPay mandate reference, NPCI e-mandate id |
| subscription_deduction_from_settlement | bool | NOT NULL DEFAULT false | if true, subscription due is deducted from operator settlement instead of direct charge |
| approved_at | timestamptz | NULL | platform approvals staff activation timestamp |

### subscription_line_items (proration ledger)
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| subscription_id | uuid | FK→subscriptions.id NOT NULL | |
| vehicle_id | uuid | FK→vehicles.id NOT NULL | |
| period | daterange | NOT NULL | billing period |
| active_from / active_to | timestamptz | NOT NULL / NULL | from `VehicleActivated/Retired` events (PM-4) |
| billable_days / period_days | int | NOT NULL | proration arithmetic, stored |
| rate_paise_snapshot | bigint | NOT NULL | rate frozen at run time |
| amount_paise | bigint | NOT NULL | prorated result |
| invoice_line_id | uuid | FK→invoice_lines.id NULL | linkage once invoiced |
| | | UNIQUE(vehicle_id, period) | a vehicle-month is billed once |

### billing_runs
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK (run_id) | idempotent execution record (PM-4) |
| period | daterange | NOT NULL | |
| kind | enum | `subscription \| settlement \| dunning` NOT NULL | |
| status | enum | `running \| completed \| failed \| resumed` NOT NULL | resumable; per-tenant progress in detail |
| detail | jsonb | NULL | per-tenant outcomes |
| | | UNIQUE(period, kind) | one logical run per period |

### invoices / invoice_lines
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (invoice) id | uuid | PK | |
| tenant_id | uuid | FK→tenants.id NOT NULL | survives offboarding (AR decoupled — PM-7) |
| kind | enum | `onboarding \| subscription \| shortfall \| trial_activation \| adjustment \| offboarding_final` NOT NULL | **G12 fix** — `shortfall`: negative-settlement shortfall invoice; `trial_activation`: ₹1 Try & Buy mandate charge; `adjustment`: admin manual adjustment; `offboarding_final`: terminal invoice on offboarding |
| period | daterange | NULL | for subscription kind |
| status | enum | `draft \| issued \| due \| grace \| overdue \| paid \| written_off \| disputed` NOT NULL | dunning machine (PM-4) |
| total_paise | bigint | NOT NULL | sum of lines, checked |
| pricing_snapshot | jsonb | NOT NULL | **D4** — matrix row / rates / fleet evidence frozen at issue |
| due_at | timestamptz | NOT NULL | |
| billing_run_id | uuid | FK→billing_runs.id NULL | provenance |
| | | UNIQUE(tenant_id, period, kind) WHERE kind='subscription' | re-runs cannot double-invoice (PM-4) |
| (line) id | uuid | PK | |
| invoice_id | uuid | FK→invoices.id NOT NULL ON DELETE CASCADE | pure child of draft; immutable once issued |
| description | text | NOT NULL | |
| amount_paise | bigint | NOT NULL | |
| source_ref | jsonb | NULL | e.g. line-item ids, promotion id |

### fare_policies / platform_fee_policies / cancellation_fee_policies
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| tenant_id | uuid | FK→tenants.id NULL | NULL = platform default; resolution `operator override (operators table) → tenant row → platform row` (stream 3, `_forensics/03 §4.3 [SHOULD]`) |
| (fare) ambulance_type | ambulance_type | NOT NULL | |
| (fare) base_paise / per_km_paise / cap_paise | bigint | NOT NULL / NOT NULL / NULL | both legacy candidate tables seeded for business ratification (C10); cap nullable — the ₹5,000 flat cap bug must die |
| (platform fee) rate_bp | int | NOT NULL CHECK 0–10000 | default 1200 (=12%, shadow spec) |
| (cancellation) stage | enum | matches trips.cancel_stage | |
| (cancellation) fee_paise | bigint | NOT NULL | ₹150 / ₹350 candidates |
| effective_from / retired_at | timestamptz | NOT NULL / NULL | versioned pricing everywhere |

### payments
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| trip_id | uuid | FK→trips.id NULL | trip fares |
| invoice_id | uuid | FK→invoices.id NULL | subscriptions/onboarding paid online |
| | | CHECK (trip_id IS NOT NULL OR invoice_id IS NOT NULL) | payment always attributable |
| tenant_id | uuid | FK→tenants.id NOT NULL | |
| payer_user_id | uuid | FK→users.id NOT NULL | **order creation requires payer = trip's customer** (closes G1) |
| amount_paise | bigint | NOT NULL | |
| method | enum | `razorpay \| cash \| bank_transfer` NOT NULL | cash gets a recording flow (predecessor had none) |
| razorpay_order_id / payment_id | text | UNIQUE NULL / NULL | gateway refs |
| status | enum | `pending \| authorized \| captured \| settled \| refunded \| partially_refunded \| failed \| abandoned` NOT NULL | full machine (`_forensics/03 §1.3 [SHOULD]`); `abandoned` by TTL sweeper |
| | | UNIQUE(trip_id) WHERE status NOT IN ('failed','abandoned') | one live payment per trip |

### payment_events ⛔️ / webhook_inbox ⛔️
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (event) id | uuid | PK | every gateway/state event appended |
| payment_id | uuid | FK→payments.id NOT NULL | |
| event_type | text | NOT NULL | captured/failed/refund.initiated… |
| payload | jsonb | NOT NULL | raw entity |
| (inbox) id | uuid | PK | PM-3: persist before processing |
| provider | enum | `razorpay \| msg91 \| other` NOT NULL | |
| signature_valid | bool | NOT NULL | HMAC check result |
| raw_body | jsonb | NOT NULL | replayable |
| dedup_key | text | UNIQUE NOT NULL | provider event id — replay-safe |
| processing_status | enum | `received \| processed \| unmatched \| failed` NOT NULL DEFAULT 'received' | `unmatched` feeds reconciliation — never silently dropped (predecessor dropped unknown orders) |
| processed_at | timestamptz | NULL | |

### ledger_accounts / ledger_entries ⛔️ (double-entry)
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (account) id | uuid | PK | |
| kind | enum | `platform_revenue \| platform_escrow \| operator_payable \| tenant_receivable \| gateway_clearing \| tax_payable \| write_off` NOT NULL | chart of accounts |
| owner_tenant_id / owner_operator_id | uuid | FK NULL | per-party subaccounts |
| (entry) id | uuid | PK | |
| journal_id | uuid | NOT NULL | groups balanced legs |
| account_id | uuid | FK→ledger_accounts.id NOT NULL | |
| debit_paise / credit_paise | bigint | NOT NULL DEFAULT 0; CHECK (one of them > 0) | per-journal Σdebits = Σcredits enforced by service + nightly assert job |
| source_type / source_id | text / uuid | NOT NULL | payment, invoice, settlement, adjustment |
| occurred_at | timestamptz | NOT NULL | money is never edited, only compensated (invariant #4) |

### settlement_batches / settlement_items
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (batch) id | uuid | PK | operator payout run |
| period | daterange | NOT NULL | |
| status | enum | `draft \| approved \| paid \| failed` NOT NULL | finance-role gated |
| (item) id | uuid | PK | |
| batch_id | uuid | FK NOT NULL ON DELETE CASCADE (draft only) | |
| operator_id | uuid | FK→operators.id NOT NULL | |
| amount_paise | bigint | NOT NULL | Σ operator_net of settled trips − adjustments |
| trip_ids | uuid[] | NOT NULL | audit trail |
| payout_ref | text | NULL | bank/UPI transaction id |

---

## 7. Notifications

### notification_templates / notifications
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (template) id | uuid | PK | |
| key | text | UNIQUE NOT NULL | e.g. `trip_assigned_customer` |
| channel | enum | `sms \| push \| email \| whatsapp` NOT NULL | |
| locale | text | NOT NULL CHECK in ('en','hi') | salvaged bilingual corpus |
| body | text | NOT NULL | variables `{{ }}` |
| (notification) id | uuid | PK | outbound log |
| user_id | uuid | FK→users.id NOT NULL | |
| tenant_id | uuid | FK→tenants.id NULL | |
| template_key / channel / locale | text/enum/text | NOT NULL | what was sent |
| provider | text | NOT NULL | msg91/fcm/ses/secondary (PM-10 failover evidence) |
| status | enum | `queued \| sent \| delivered \| failed \| suppressed` NOT NULL | retries via worker |
| source_event_id | uuid | NOT NULL | outbox provenance; UNIQUE(source_event_id, template_key, user_id) — idempotent consumption |

---

## 8. Audit / Compliance

### audit_logs ⛔️
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK | |
| tenant_id | uuid | NULL (NULL = platform action) | **tenant-stamped** (predecessor's wasn't) |
| actor_user_id | uuid | NOT NULL | |
| actor_role | actor_role | NOT NULL | |
| acting_on_tenant | uuid | NULL | platform-staff cross-tenant access trail |
| action / resource_type / resource_id | text / text / uuid | NOT NULL / NOT NULL / NULL | what |
| ip_address / user_agent | inet / text | NULL | where |
| metadata | jsonb | NULL | context |
| occurred_at | timestamptz | NOT NULL DEFAULT now() | indexed |

### consent_texts / data_requests / retention_policies / breach_log ⛔️(breach)
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| (consent_texts) id, version, locale, purpose, body, effective_from | — | UNIQUE(purpose, version, locale) | exact consent wording history (DPDP) |
| (data_requests) id, user_id FK, kind enum `access \| correction \| deletion`, status enum `open \| verifying \| fulfilled \| rejected`, due_at, fulfilled_at, evidence jsonb | — | | DSAR workflow (salvaged DPDP design) |
| (retention) resource_type, purpose, retain_days, basis text | — | UNIQUE(resource_type, purpose) | drives retention sweeper; offboarded tenants → read-only until expiry (PM-7) |
| (breach_log) id, detected_at, scope jsonb, notified_at, report_ref | — | append-only | DPDP breach register |

---

## 9. Platform plumbing

### outbox_events ⛔️
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| id | uuid | PK (event_id) | |
| event_type | text | NOT NULL | |
| entity_type / entity_id | text / uuid | NOT NULL | |
| entity_version | int | NOT NULL | read-model ordering (PM-8) |
| tenant_id | uuid | NULL | |
| payload | jsonb | NOT NULL | |
| occurred_at | timestamptz | NOT NULL DEFAULT now() | |
| published_at | timestamptz | NULL | relay sets; **partial index WHERE published_at IS NULL** (D-index, see below) |
| schema_version | int | NOT NULL DEFAULT 1 | event evolution |

### idempotency_keys
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| key | text | PK (client-supplied) | PM-9 middleware store |
| user_id | uuid | NOT NULL | scope keys per principal |
| endpoint | text | NOT NULL | |
| request_hash | text | NOT NULL | reject same-key-different-body |
| response_status / response_body | int / jsonb | NULL | replayed on duplicate |
| expires_at | timestamptz | NOT NULL | TTL cleanup job |

### system_config *(G14 fix — missing table)*
| Column | Type | Constraints | Purpose |
|---|---|---|---|
| key | text | PK | config key e.g. `ais140_grace_days`, `gps_switchover_threshold_seconds`, `dispatch_offer_ttl_seconds`, `cash_gps_guard_radius_m` |
| value | jsonb | NOT NULL | typed value; application reads with explicit cast |
| description | text | NOT NULL | human-readable explanation of the parameter |
| updated_by | uuid | FK→users.id NOT NULL | accountability (platform_ops or master_admin only) |
| updated_at | timestamptz | NOT NULL DEFAULT now() | |

*All runtime thresholds that appear in ADRs (45-day AIS-140 grace, 15s GPS switchover, 500m GPS guard) are seeded here so they can be adjusted without redeployment. Application code reads via `settings.get_system_config(key)` which caches with 5-minute TTL.*

### Reporting projections (`rm_*`)
Disposable tables rebuilt from events + source queries; not part of the durable schema contract. Initial set: `rm_dispatch_queue`, `rm_fleet_status` (with `last_applied_version`, `as_of` — staleness surfaced to UI per PM-8), `rm_tenant_dashboard`, `rm_platform_financials`, `rm_operator_earnings`.

---

## 10. Five deliberate denormalizations / indexes (justified by the pre-mortem)

| # | Decision | Justification |
|---|---|---|
| **D1** | `trips` carries denormalized `tenant_id`, `operator_id`, `vehicle_id`, `driver_user_id`, `ambulance_type` (resolvable via request/shift joins) | F7 offboarding and settlement must attribute trips after operators/shifts/memberships mutate or close; F8 assignment re-validation and reporting hit one row, no join chain through mutable state. Write-once at assignment → no update anomaly. |
| **D2** | Partial unique indexes as business invariants: `shifts(vehicle_id) WHERE active`, `shifts(driver) WHERE active`, `trips(vehicle_id) WHERE live`, `trips(driver) WHERE live`, `dispatch_offers(request_id) WHERE accepted` | F1: double-assignment becomes *unrepresentable* even if every application check is bypassed — the predecessor proved application-level checks slip (`shifts.py` G4). |
| **D3** | `trip_requests(customer_user_id) WHERE status IN ('pending','offered')` unique + `idempotency_keys` table | F9 retry storms: a panicked double-tap or client retry cannot multiply ambulance dispatches even when the idempotency middleware is misconfigured. |
| **D4** | Financial snapshots stored, not derived: `trips.fare_policy_snapshot`, `platform_fee_bp/paise`, `operator_net_paise`; `invoices.pricing_snapshot`; `subscription_line_items.rate_paise_snapshot`; matrix/policy rows versioned with `effective_from/retired_at` instead of updated in place | F4/F5: billing disputes and re-runs must reproduce exactly what was charged and why, regardless of later pricing edits or promotions; reconciliations and audits read the artifact, not a moving config. |
| **D5** | `tenants.active_vehicle_count` transactional counter + `outbox_events` partial index `WHERE published_at IS NULL` + BRIN on `driver_heartbeats(recorded_at)` | PM-5 threshold guard and PM-4 billing sizing without `COUNT(*)` table scans under load; F6 surge keeps the outbox relay scanning a small hot set (lag SLO) and heartbeat ingestion cheap at tens of thousands of vehicles × 5-second pings. |

---

## 11. Seed obligations (day-one data, absent in the predecessor)

1. Platform tenant row (`kind='platform'`) + master_admin user + role grant. **The platform tenant must exist before any user can be registered** — `CreateUser` auto-creates a `customer_memberships` row pointing to this tenant (`is_platform_default=true`). Seed this row first.
2. `onboarding_fee_matrix` bands and `fare_policies` — **both legacy fare tables** (`_forensics/04 C10`) loaded as draft for business ratification; one activated before launch.
3. `platform_fee_policies` default 1200 bp; `cancellation_fee_policies` ₹150/₹350 candidates; `dispatch_policies` platform default row.
4. `notification_templates` en+hi for the golden path (request created, assigned, arrived, completed, payment, OTP).
5. `consent_texts` v1 (en/hi) per purpose; `retention_policies` initial set.
6. `subscription_plans` rows for all 6 ambulance types (`ptv`, `bls`, `als`, `body_basic`, `body_ac`, `body_deep_freeze`) × 2 tenant kinds (12 rows) — both solo_operator and institution rates.
7. `system_config` initial rows: `ais140_grace_days=45`, `gps_switchover_threshold_seconds=15`, `cash_gps_guard_radius_m=500`, `dispatch_offer_ttl_seconds=30`, `trial_enabled=false`, `default_trial_days=14`, `onboarding_fee_enabled=true`.
8. A staging seed pack (1 institution, 1 solo operator, vehicles, drivers, medical_staff, customers) — every demo runs through the real API against this seed (RC1's antidote).
