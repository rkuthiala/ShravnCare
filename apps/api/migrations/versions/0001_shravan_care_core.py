"""Pure Shravan Care PostgreSQL 16 core schema (zero ambulance-fleet tables, FORCE RLS).

Revision ID: 0001_shravan_care_core
Revises:
Create Date: 2026-12-30
"""

from __future__ import annotations

from alembic import op

revision: str = "0001_shravan_care_core"
down_revision: str | None = None
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def _exec_sql(sql: str) -> None:
    """Execute one or more SQL statements safely under asyncpg (respects $$ blocks)."""
    stmts: list[str] = []
    buf: list[str] = []
    in_dollar = False
    i = 0
    n = len(sql)
    while i < n:
        if sql[i : i + 2] == "$$":
            in_dollar = not in_dollar
            buf.append("$$")
            i += 2
            continue
        ch = sql[i]
        if ch == ";" and not in_dollar:
            stmt = "".join(buf).strip()
            if stmt:
                stmts.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    for stmt in stmts:
        op.execute(stmt)

_TENANT_RLS_TABLES: tuple[str, ...] = (
    "tenant_vertical_entitlements",
    "tenant_free_beneficiaries",
    "audit_logs",
    "outbox_events",
    "notifications",
    "care_practitioners",
    "care_households",
    "care_patients",
    "shravan_subscriptions",
    "care_visits",
    "care_lab_samples",
    "emergency_escalations",
    "sla_breach_audit_logs",
    "ledger_entries",
    "gst_invoices",
    "gig_service_fee_entries",
    "b2b_partner_attributions",
)

_APPEND_ONLY_TABLES: tuple[str, ...] = (
    "audit_logs",
    "ledger_entries",
    "gig_service_fee_entries",
    "sla_breach_audit_logs",
)


def upgrade() -> None:
    # 1. Core enums (pure Shravan Care; zero ambulance-fleet enums)
    _exec_sql(
        """
        CREATE TYPE tenant_kind AS ENUM (
            'platform', 'hospital', 'clinic', 'institution', 'homecare_partner'
        );
        CREATE TYPE tenant_status AS ENUM ('pending', 'active', 'suspended', 'offboarded');
        CREATE TYPE institution_pricing_mode_enum AS ENUM (
            'govt_mandated_all', 'free_all', 'subcommunity_free_public_paid'
        );
        CREATE TYPE actor_role AS ENUM (
            'system', 'master_admin', 'hospital_group_admin', 'institution_admin',
            'care_coordinator', 'sales_executive', 'practitioner', 'customer', 'user'
        );
        CREATE TYPE dpdp_purpose AS ENUM (
            'marketing', 'analytics_aggregate', 'emergency_dispatch', 'billing', 'abdm_sharing'
        );
        CREATE TYPE consent_action AS ENUM ('granted', 'withdrawn');
        CREATE TYPE notification_channel AS ENUM ('sms', 'push', 'email', 'whatsapp');
        CREATE TYPE notification_status AS ENUM ('queued', 'sent', 'failed', 'suppressed');
        CREATE TYPE seva_skill_level_enum AS ENUM (
            'l1_dmlt_emt', 'l2_gnm_bsc', 'l3_icu_er', 'l4_mbbs'
        );
        CREATE TYPE seva_police_stage_enum AS ENUM (
            'stage1_self_decl', 'stage2_pending', 'stage2_verified', 'rejected'
        );
        CREATE TYPE seva_availability_enum AS ENUM (
            'scheduled_only', 'rapid_response_standby', 'both', 'offline'
        );
        CREATE TYPE shravan_tier_enum AS ENUM ('essential', 'gold', 'platinum');
        CREATE TYPE shravan_cycle_enum AS ENUM ('monthly', 'quarterly', 'annual');
        CREATE TYPE care_visit_status_enum AS ENUM (
            'scheduled', 'en_route', 'in_progress', 'completed', 'cancelled', 'escalated'
        );
        """
    )

    # 2. Helper trigger functions
    _exec_sql(
        """
        CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE OR REPLACE FUNCTION prevent_row_mutation() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'Table % is append-only; UPDATE and DELETE are forbidden.', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql;

        CREATE OR REPLACE FUNCTION prevent_outbox_mutation() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'outbox_events is append-only; DELETE is forbidden.';
            END IF;
            IF TG_OP = 'UPDATE' THEN
                IF OLD.published_at IS NOT NULL OR NEW.published_at IS NULL THEN
                    RAISE EXCEPTION 'outbox_events may only transition published_at from NULL to a timestamp.';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # 3. Core tenancy, org groups, identity, DPDP & growth tables
    _exec_sql(
        """
        CREATE TABLE org_groups (
            id UUID PRIMARY KEY,
            name TEXT NOT NULL,
            code TEXT NOT NULL UNIQUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE tenants (
            id UUID PRIMARY KEY,
            org_group_id UUID REFERENCES org_groups(id) ON DELETE SET NULL,
            kind tenant_kind NOT NULL,
            name TEXT NOT NULL,
            status tenant_status NOT NULL DEFAULT 'active',
            region_code TEXT NOT NULL DEFAULT 'tricity',
            pricing_mode institution_pricing_mode_enum NOT NULL DEFAULT 'govt_mandated_all',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE tenant_vertical_entitlements (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            vertical_code TEXT NOT NULL DEFAULT 'seva',
            is_enabled BOOLEAN NOT NULL DEFAULT true,
            enabled_at TIMESTAMPTZ,
            disabled_at TIMESTAMPTZ,
            UNIQUE (tenant_id, vertical_code)
        );

        CREATE TABLE users (
            id UUID PRIMARY KEY,
            phone TEXT UNIQUE,
            email TEXT UNIQUE,
            name TEXT NOT NULL DEFAULT 'Shravan Care User',
            google_sub TEXT,
            email_verified BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE UNIQUE INDEX uq_users_google_sub ON users (google_sub) WHERE google_sub IS NOT NULL;

        CREATE TABLE user_roles (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE,
            role actor_role NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE system_config (
            key TEXT PRIMARY KEY,
            value JSONB NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE consent_texts (
            id UUID PRIMARY KEY,
            version TEXT NOT NULL,
            locale TEXT NOT NULL DEFAULT 'en',
            purpose dpdp_purpose NOT NULL,
            body TEXT NOT NULL,
            effective_from TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE user_consents (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            tenant_id UUID REFERENCES tenants(id) ON DELETE SET NULL,
            consent_text_id UUID NOT NULL REFERENCES consent_texts(id) ON DELETE RESTRICT,
            action consent_action NOT NULL,
            purpose dpdp_purpose NOT NULL,
            recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE data_requests (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            request_type TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            resolved_at TIMESTAMPTZ
        );

        CREATE TABLE idempotency_keys (
            key TEXT PRIMARY KEY,
            request_hash TEXT NOT NULL,
            response_status INT NOT NULL,
            response_body JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE audit_logs (
            id UUID PRIMARY KEY,
            tenant_id UUID REFERENCES tenants(id) ON DELETE SET NULL,
            actor_user_id UUID NOT NULL,
            actor_role actor_role NOT NULL,
            action TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id UUID NOT NULL,
            metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE outbox_events (
            id UUID PRIMARY KEY,
            tenant_id UUID REFERENCES tenants(id) ON DELETE SET NULL,
            event_type TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id UUID NOT NULL,
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            published_at TIMESTAMPTZ
        );

        CREATE TABLE notifications (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL,
            tenant_id UUID REFERENCES tenants(id) ON DELETE SET NULL,
            template_key TEXT NOT NULL,
            channel notification_channel NOT NULL,
            locale TEXT NOT NULL DEFAULT 'en',
            provider TEXT NOT NULL,
            status notification_status NOT NULL,
            source_event_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (source_event_id, channel, user_id)
        );

        CREATE TABLE tenant_free_beneficiaries (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            phone TEXT NOT NULL,
            member_id TEXT,
            label TEXT,
            active BOOLEAN NOT NULL DEFAULT true,
            valid_until TIMESTAMPTZ,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (tenant_id, phone)
        );

        CREATE TABLE unserviced_demand_events (
            id UUID PRIMARY KEY,
            vertical_code TEXT NOT NULL DEFAULT 'seva',
            service_pillar TEXT,
            lat DOUBLE PRECISION NOT NULL,
            lng DOUBLE PRECISION NOT NULL,
            city TEXT NOT NULL,
            pincode TEXT NOT NULL,
            user_id UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE operator_referrals (
            id UUID PRIMARY KEY,
            vertical_code TEXT NOT NULL DEFAULT 'seva',
            operator_name TEXT NOT NULL,
            operator_phone TEXT NOT NULL,
            city TEXT NOT NULL,
            pincode TEXT NOT NULL,
            notes TEXT,
            referral_count INT NOT NULL DEFAULT 1 CHECK (referral_count >= 1),
            recommended_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
            status TEXT NOT NULL DEFAULT 'NEW',
            last_invited_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (operator_phone, vertical_code)
        );

        CREATE TABLE outreach_opt_outs (
            id UUID PRIMARY KEY,
            phone TEXT NOT NULL UNIQUE,
            reason TEXT,
            opted_out_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE partner_inquiries (
            id UUID PRIMARY KEY,
            org_name TEXT NOT NULL,
            role_type TEXT NOT NULL,
            phone TEXT NOT NULL,
            city TEXT NOT NULL,
            notes TEXT,
            status TEXT NOT NULL DEFAULT 'new',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE support_tickets (
            id UUID PRIMARY KEY,
            tenant_id UUID REFERENCES tenants(id) ON DELETE SET NULL,
            user_id UUID NOT NULL,
            category TEXT NOT NULL,
            message TEXT NOT NULL,
            route_path TEXT NOT NULL,
            app_version TEXT NOT NULL,
            request_id TEXT,
            status TEXT NOT NULL DEFAULT 'open',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )

    # 4. Shravan Care clinical & 6-pillar tables + Dual-Vendor Emergency Escalations
    _exec_sql(
        """
        CREATE TABLE care_practitioners (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL,
            vertical_code TEXT NOT NULL DEFAULT 'seva',
            skill_level seva_skill_level_enum NOT NULL,
            council_reg_number TEXT NOT NULL,
            years_experience INT NOT NULL DEFAULT 0,
            employment_type TEXT NOT NULL,
            govt_employee_ban_attested BOOLEAN NOT NULL,
            police_stage seva_police_stage_enum NOT NULL DEFAULT 'stage1_self_decl',
            completed_visits_count INT NOT NULL DEFAULT 0,
            home_lat DOUBLE PRECISION,
            home_lng DOUBLE PRECISION,
            work_lat DOUBLE PRECISION,
            work_lng DOUBLE PRECISION,
            commute_corridor_radius_m INT NOT NULL DEFAULT 3000,
            shift_end_buffer_min INT NOT NULL DEFAULT 20,
            gender TEXT NOT NULL DEFAULT 'female',
            night_rapid_response_eligible BOOLEAN NOT NULL DEFAULT false,
            availability_mode seva_availability_enum NOT NULL DEFAULT 'scheduled_only',
            indemnity_policy_active BOOLEAN NOT NULL DEFAULT true,
            allergy_kit_issued BOOLEAN NOT NULL DEFAULT false,
            active BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE care_households (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            payer_user_id UUID NOT NULL,
            payer_whatsapp_e164 TEXT NOT NULL,
            whatsapp_report_opt_in BOOLEAN NOT NULL DEFAULT true,
            address_line TEXT NOT NULL,
            city TEXT NOT NULL,
            pincode TEXT NOT NULL,
            lat DOUBLE PRECISION NOT NULL,
            lng DOUBLE PRECISION NOT NULL,
            primary_practitioner_id UUID REFERENCES care_practitioners(id) ON DELETE SET NULL,
            backup_practitioner_id UUID REFERENCES care_practitioners(id) ON DELETE SET NULL,
            household_kyc_verified BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE care_patients (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            household_id UUID NOT NULL REFERENCES care_households(id) ON DELETE CASCADE,
            full_name TEXT NOT NULL,
            phone_e164 TEXT,
            year_of_birth INT,
            gender TEXT,
            aadhaar_kyc_verified BOOLEAN NOT NULL DEFAULT false,
            dpdp_family_consent_id UUID,
            chronic_conditions JSONB NOT NULL DEFAULT '[]'::jsonb,
            allergies JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE shravan_subscriptions (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            household_id UUID NOT NULL REFERENCES care_households(id) ON DELETE CASCADE,
            tier shravan_tier_enum NOT NULL,
            is_couple BOOLEAN NOT NULL DEFAULT false,
            billing_cycle shravan_cycle_enum NOT NULL DEFAULT 'monthly',
            base_monthly_paise BIGINT NOT NULL CHECK (base_monthly_paise >= 0),
            discount_bp INT NOT NULL DEFAULT 0,
            visit1_credit_paise BIGINT NOT NULL DEFAULT 0,
            billed_amount_paise BIGINT NOT NULL CHECK (billed_amount_paise >= 0),
            remaining_visits INT NOT NULL DEFAULT 0,
            remaining_lab_credits INT NOT NULL DEFAULT 0,
            remaining_ecg_credits INT NOT NULL DEFAULT 0,
            remaining_mbbs_reviews INT NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            current_period_start TIMESTAMPTZ NOT NULL,
            current_period_end TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE care_visits (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            household_id UUID NOT NULL REFERENCES care_households(id) ON DELETE CASCADE,
            patient_id UUID NOT NULL REFERENCES care_patients(id) ON DELETE CASCADE,
            subscription_id UUID REFERENCES shravan_subscriptions(id) ON DELETE SET NULL,
            service_code TEXT NOT NULL,
            assigned_practitioner_id UUID REFERENCES care_practitioners(id) ON DELETE SET NULL,
            backup_practitioner_id UUID REFERENCES care_practitioners(id) ON DELETE SET NULL,
            flipped_to_backup BOOLEAN NOT NULL DEFAULT false,
            backup_bonus_paise BIGINT NOT NULL DEFAULT 0,
            slot_start TIMESTAMPTZ NOT NULL,
            slot_end TIMESTAMPTZ NOT NULL,
            status care_visit_status_enum NOT NULL DEFAULT 'scheduled',
            rx_doc_key TEXT,
            patient_otp_hash TEXT,
            patient_otp_verified_at TIMESTAMPTZ,
            sterile_kit_id UUID,
            safety_checkin_started_at TIMESTAMPTZ,
            safety_cleared_at TIMESTAMPTZ,
            silent_sos_triggered_at TIMESTAMPTZ,
            post_injection_wait_until TIMESTAMPTZ,
            vitals_json JSONB,
            red_flag_detected BOOLEAN NOT NULL DEFAULT false,
            mbbs_review_called_at TIMESTAMPTZ,
            escalated_trip_id UUID,
            generates_biowaste BOOLEAN NOT NULL DEFAULT false,
            biowaste_photo_key TEXT,
            price_paise BIGINT NOT NULL DEFAULT 0 CHECK (price_paise >= 0),
            payout_paise BIGINT NOT NULL DEFAULT 0 CHECK (payout_paise >= 0),
            payout_eligible BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE care_lab_samples (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            visit_id UUID NOT NULL REFERENCES care_visits(id) ON DELETE CASCADE,
            collected_at TIMESTAMPTZ NOT NULL,
            nabl_dropoff_at TIMESTAMPTZ,
            sla_breached BOOLEAN NOT NULL DEFAULT false
        );

        CREATE TABLE emergency_escalations (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            visit_id UUID REFERENCES care_visits(id) ON DELETE SET NULL,
            household_id UUID REFERENCES care_households(id) ON DELETE SET NULL,
            patient_name TEXT NOT NULL,
            routing_mode TEXT NOT NULL,
            status TEXT NOT NULL,
            primary_vendor_code TEXT NOT NULL,
            assigned_vendor_code TEXT NOT NULL,
            partner_dispatch_ref TEXT,
            channel_used TEXT,
            reported_eta_minutes INT,
            live_tracking_url TEXT,
            failover_triggered BOOLEAN NOT NULL DEFAULT false,
            sla_breach_reason TEXT,
            family_notified BOOLEAN NOT NULL DEFAULT false,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE sla_breach_audit_logs (
            id UUID PRIMARY KEY,
            escalation_id UUID NOT NULL REFERENCES emergency_escalations(id) ON DELETE CASCADE,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            vendor_code TEXT NOT NULL,
            breach_reason TEXT NOT NULL,
            elapsed_seconds INT NOT NULL,
            reported_eta_minutes INT,
            occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )

    # 5. Billing, GST & NMC-Compliant Dual Ledgers (integer *_paise BIGINT only)
    _exec_sql(
        """
        CREATE TABLE ledger_entries (
            id UUID PRIMARY KEY,
            journal_id UUID NOT NULL,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            account_kind TEXT NOT NULL,
            party_id UUID,
            debit_paise BIGINT NOT NULL DEFAULT 0 CHECK (debit_paise >= 0),
            credit_paise BIGINT NOT NULL DEFAULT 0 CHECK (credit_paise >= 0),
            source_type TEXT NOT NULL,
            source_id UUID NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (debit_paise > 0 OR credit_paise > 0)
        );

        CREATE TABLE gst_invoices (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            gst_invoice_number TEXT NOT NULL UNIQUE,
            supplier_gstin TEXT NOT NULL,
            recipient_gstin TEXT,
            sac_code TEXT NOT NULL DEFAULT '999312',
            taxable_paise BIGINT NOT NULL CHECK (taxable_paise >= 0),
            cgst_bp INT NOT NULL DEFAULT 0,
            sgst_bp INT NOT NULL DEFAULT 0,
            igst_bp INT NOT NULL DEFAULT 0,
            cgst_paise BIGINT NOT NULL DEFAULT 0,
            sgst_paise BIGINT NOT NULL DEFAULT 0,
            igst_paise BIGINT NOT NULL DEFAULT 0,
            total_paise BIGINT NOT NULL CHECK (total_paise >= 0),
            issued_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE gig_service_fee_entries (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            practitioner_id UUID NOT NULL,
            practitioner_role TEXT NOT NULL,
            work_type TEXT NOT NULL,
            clinical_artifact_id TEXT NOT NULL,
            clinical_artifact_type TEXT NOT NULL,
            biowaste_proof_verified BOOLEAN NOT NULL DEFAULT false,
            gross_fee_paise BIGINT NOT NULL CHECK (gross_fee_paise > 0),
            tds_sec_194j_bp INT NOT NULL CHECK (tds_sec_194j_bp >= 0),
            tds_paise BIGINT NOT NULL CHECK (tds_paise >= 0),
            gst_bp INT NOT NULL CHECK (gst_bp >= 0),
            gst_paise BIGINT NOT NULL CHECK (gst_paise >= 0),
            net_payable_paise BIGINT NOT NULL CHECK (net_payable_paise >= 0),
            practitioner_gstin TEXT,
            t0_payout_eligible BOOLEAN NOT NULL DEFAULT true,
            recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE b2b_partner_attributions (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            channel TEXT NOT NULL,
            partner_org_name TEXT NOT NULL,
            partner_gstin TEXT,
            household_id UUID NOT NULL,
            month1_collected_paise BIGINT NOT NULL CHECK (month1_collected_paise > 0),
            payout_eligible BOOLEAN NOT NULL DEFAULT false,
            payout_paise BIGINT NOT NULL DEFAULT 0 CHECK (payout_paise >= 0),
            paid_retention_days INT NOT NULL DEFAULT 0 CHECK (paid_retention_days >= 0),
            status TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            released_at TIMESTAMPTZ
        );
        """
    )

    # 6. Append-only triggers & updated_at triggers
    _exec_sql(
        """
        CREATE TRIGGER trg_outbox_events_append_only
            BEFORE UPDATE OR DELETE ON outbox_events
            FOR EACH ROW EXECUTE FUNCTION prevent_outbox_mutation();
        """
    )
    for tbl in _APPEND_ONLY_TABLES:
        _exec_sql(
            f"""
            CREATE TRIGGER trg_{tbl}_append_only
                BEFORE UPDATE OR DELETE ON {tbl}
                FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();
            """
        )

    for tbl in (
        "tenants",
        "users",
        "tenant_free_beneficiaries",
        "operator_referrals",
        "care_practitioners",
        "care_households",
        "care_visits",
        "emergency_escalations",
    ):
        _exec_sql(
            f"""
            CREATE TRIGGER trg_{tbl}_updated_at
                BEFORE UPDATE ON {tbl}
                FOR EACH ROW EXECUTE FUNCTION set_updated_at();
            """
        )

    # 7. ENABLE + FORCE ROW LEVEL SECURITY on all tenant-scoped tables (fail-closed)
    for tbl in _TENANT_RLS_TABLES:
        _exec_sql(
            f"""
            ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;
            CREATE POLICY pol_{tbl}_tenant_isolation ON {tbl}
                USING (
                    current_setting('app.platform_bypass', true) = 'true'
                    OR (
                        NULLIF(current_setting('app.tenant_context', true), '') IS NOT NULL
                        AND tenant_id = NULLIF(current_setting('app.tenant_context', true), '')::uuid
                    )
                )
                WITH CHECK (
                    current_setting('app.platform_bypass', true) = 'true'
                    OR (
                        NULLIF(current_setting('app.tenant_context', true), '') IS NOT NULL
                        AND tenant_id = NULLIF(current_setting('app.tenant_context', true), '')::uuid
                    )
                );
            """
        )

    # User-scoped RLS for DPDP user_consents & data_requests & support_tickets
    for tbl in ("user_consents", "data_requests", "support_tickets"):
        _exec_sql(
            f"""
            ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;
            CREATE POLICY pol_{tbl}_user_isolation ON {tbl}
                USING (
                    current_setting('app.platform_bypass', true) = 'true'
                    OR (
                        NULLIF(current_setting('app.user_context', true), '') IS NOT NULL
                        AND user_id = NULLIF(current_setting('app.user_context', true), '')::uuid
                    )
                )
                WITH CHECK (
                    current_setting('app.platform_bypass', true) = 'true'
                    OR (
                        NULLIF(current_setting('app.user_context', true), '') IS NOT NULL
                        AND user_id = NULLIF(current_setting('app.user_context', true), '')::uuid
                    )
                );
            """
        )


def downgrade() -> None:
    for tbl in (
        "b2b_partner_attributions",
        "gig_service_fee_entries",
        "gst_invoices",
        "ledger_entries",
        "sla_breach_audit_logs",
        "emergency_escalations",
        "care_lab_samples",
        "care_visits",
        "shravan_subscriptions",
        "care_patients",
        "care_households",
        "care_practitioners",
        "support_tickets",
        "partner_inquiries",
        "outreach_opt_outs",
        "operator_referrals",
        "unserviced_demand_events",
        "tenant_free_beneficiaries",
        "notifications",
        "outbox_events",
        "audit_logs",
        "idempotency_keys",
        "data_requests",
        "user_consents",
        "consent_texts",
        "system_config",
        "user_roles",
        "users",
        "tenant_vertical_entitlements",
        "tenants",
        "org_groups",
    ):
        _exec_sql(f"DROP TABLE IF EXISTS {tbl} CASCADE;")

    _exec_sql(
        """
        DROP FUNCTION IF EXISTS prevent_outbox_mutation() CASCADE;
        DROP FUNCTION IF EXISTS prevent_row_mutation() CASCADE;
        DROP FUNCTION IF EXISTS set_updated_at() CASCADE;
        """
    )

    for enum_name in (
        "care_visit_status_enum",
        "shravan_cycle_enum",
        "shravan_tier_enum",
        "seva_availability_enum",
        "seva_police_stage_enum",
        "seva_skill_level_enum",
        "notification_status",
        "notification_channel",
        "consent_action",
        "dpdp_purpose",
        "actor_role",
        "institution_pricing_mode_enum",
        "tenant_status",
        "tenant_kind",
    ):
        _exec_sql(f"DROP TYPE IF EXISTS {enum_name} CASCADE;")
