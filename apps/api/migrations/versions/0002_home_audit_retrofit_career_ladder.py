"""Home Safety Audit, Turnkey Retrofit Execution & 4-Tier Caregiver Career Ladder.

Revision ID: 0002_home_audit_retrofit_ladder
Revises: 0001_shravan_care_core
Create Date: 2026-12-30
"""

from __future__ import annotations

from alembic import op

revision: str = "0002_home_audit_retrofit_ladder"
down_revision: str | None = "0001_shravan_care_core"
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


_NEW_TENANT_RLS_TABLES: tuple[str, ...] = (
    "home_safety_audits",
    "home_audit_hazards",
    "home_audit_photos",
    "home_audit_retainer_credits",
    "retrofit_orders",
    "retrofit_proof_photos",
    "training_partners",
    "caregiver_career_profiles",
    "caregiver_certifications",
    "upskilling_credit_ledger",
)

_UPDATED_AT_TABLES: tuple[str, ...] = (
    "home_safety_audits",
    "retrofit_orders",
    "training_partners",
    "caregiver_career_profiles",
    "caregiver_certifications",
)


def upgrade() -> None:
    _exec_sql(
        """
        CREATE TABLE home_safety_audits (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            household_id UUID NOT NULL REFERENCES care_households(id) ON DELETE CASCADE,
            patient_id UUID REFERENCES care_patients(id) ON DELETE SET NULL,
            auditor_user_id UUID NOT NULL REFERENCES users(id),
            audit_fee_paise BIGINT NOT NULL DEFAULT 99900 CHECK (audit_fee_paise = 99900),
            steadi_answers JSONB NOT NULL,
            steadi_score SMALLINT NOT NULL CHECK (steadi_score >= 0 AND steadi_score <= 14),
            steadi_risk_band TEXT NOT NULL CHECK (steadi_risk_band IN ('LOW_FALL_RISK', 'HIGH_FALL_RISK')),
            hssat_domain_scores JSONB NOT NULL,
            safety_score SMALLINT NOT NULL CHECK (safety_score >= 0 AND safety_score <= 100),
            red_hazard_count SMALLINT NOT NULL DEFAULT 0 CHECK (red_hazard_count >= 0),
            amber_hazard_count SMALLINT NOT NULL DEFAULT 0 CHECK (amber_hazard_count >= 0),
            green_domain_count SMALLINT NOT NULL DEFAULT 0 CHECK (green_domain_count >= 0),
            status TEXT NOT NULL DEFAULT 'COMPLETED' CHECK (status IN ('DRAFT', 'COMPLETED')),
            completed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_home_safety_audits_tenant_household
            ON home_safety_audits (tenant_id, household_id, created_at DESC);

        CREATE TABLE home_audit_hazards (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            audit_id UUID NOT NULL REFERENCES home_safety_audits(id) ON DELETE CASCADE,
            domain TEXT NOT NULL CHECK (domain IN (
                'BATHROOM', 'BEDROOM', 'HALLWAY_THRESHOLDS', 'STAIRCASES_BALCONIES',
                'KITCHEN_UTILITY', 'LIVING_ROOM', 'ENTRANCE_STRETCHER_ACCESS', 'MEDICAL_POWER_BACKUP'
            )),
            room_label TEXT NOT NULL,
            severity TEXT NOT NULL CHECK (severity IN ('RED', 'AMBER', 'GREEN')),
            hazard_code TEXT NOT NULL,
            summary TEXT NOT NULL,
            recommended_fix TEXT NOT NULL,
            estimated_cost_paise BIGINT NOT NULL DEFAULT 0 CHECK (estimated_cost_paise >= 0),
            requires_wall_anchor BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_home_audit_hazards_audit
            ON home_audit_hazards (tenant_id, audit_id);

        CREATE TABLE home_audit_photos (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            audit_id UUID NOT NULL REFERENCES home_safety_audits(id) ON DELETE CASCADE,
            hazard_id UUID REFERENCES home_audit_hazards(id) ON DELETE SET NULL,
            domain TEXT NOT NULL,
            label TEXT NOT NULL,
            storage_key TEXT NOT NULL,
            content_type TEXT NOT NULL CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp')),
            byte_size INTEGER NOT NULL CHECK (byte_size > 0 AND byte_size <= 5242880),
            sha256_hex TEXT NOT NULL,
            uploaded_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_home_audit_photos_audit
            ON home_audit_photos (tenant_id, audit_id);

        CREATE TABLE home_audit_retainer_credits (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            audit_id UUID NOT NULL REFERENCES home_safety_audits(id) ON DELETE CASCADE,
            subscription_id UUID NOT NULL REFERENCES shravan_subscriptions(id) ON DELETE CASCADE,
            credit_paise BIGINT NOT NULL CHECK (credit_paise = 99900),
            applied_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_home_audit_retainer_credits_single_use UNIQUE (tenant_id, audit_id)
        );

        CREATE TABLE retrofit_orders (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            audit_id UUID NOT NULL REFERENCES home_safety_audits(id) ON DELETE CASCADE,
            household_id UUID NOT NULL REFERENCES care_households(id) ON DELETE CASCADE,
            pack_code TEXT NOT NULL CHECK (pack_code IN (
                'BATHROOM_FALL_PROOF', 'WHOLE_HOME_MOBILITY_NIGHT', 'CUSTOM_OT_RETROFIT'
            )),
            status TEXT NOT NULL DEFAULT 'QUOTED' CHECK (status IN (
                'QUOTED', 'APPROVED_PAID', 'PARTNER_DISPATCHED', 'COMPLETED_VERIFIED'
            )),
            contains_wall_mounted_rails BOOLEAN NOT NULL DEFAULT TRUE,
            line_items JSONB NOT NULL,
            subtotal_paise BIGINT NOT NULL CHECK (subtotal_paise > 0),
            gst_paise BIGINT NOT NULL DEFAULT 0 CHECK (gst_paise >= 0),
            total_paise BIGINT NOT NULL CHECK (total_paise > 0),
            partner_vendor_name TEXT,
            payment_ref TEXT,
            approved_at TIMESTAMPTZ,
            dispatched_at TIMESTAMPTZ,
            completed_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_retrofit_orders_tenant_audit
            ON retrofit_orders (tenant_id, audit_id, created_at DESC);

        CREATE TABLE retrofit_proof_photos (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            retrofit_order_id UUID NOT NULL REFERENCES retrofit_orders(id) ON DELETE CASCADE,
            proof_kind TEXT NOT NULL CHECK (proof_kind IN ('BEFORE', 'AFTER', 'ANCHOR_BOLT_LOAD_TEST')),
            storage_key TEXT NOT NULL,
            content_type TEXT NOT NULL CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp')),
            byte_size INTEGER NOT NULL CHECK (byte_size > 0 AND byte_size <= 5242880),
            sha256_hex TEXT NOT NULL,
            caption TEXT NOT NULL,
            uploaded_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_retrofit_proof_photos_order
            ON retrofit_proof_photos (tenant_id, retrofit_order_id);

        CREATE TABLE training_partners (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            partner_name TEXT NOT NULL,
            accreditation_body TEXT NOT NULL CHECK (accreditation_body IN (
                'HSSC', 'NSDC', 'INC_STATE_COUNCIL', 'PRIVATE_HOSPITAL_ACADEMY'
            )),
            accreditation_code TEXT NOT NULL,
            city TEXT NOT NULL,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_training_partners_tenant
            ON training_partners (tenant_id, active);

        CREATE TABLE caregiver_career_profiles (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            practitioner_id UUID NOT NULL REFERENCES care_practitioners(id) ON DELETE CASCADE,
            current_tier TEXT NOT NULL DEFAULT 'TIER_1_AIDE' CHECK (current_tier IN (
                'TIER_1_AIDE', 'TIER_2_GERIATRIC_SPECIALIST', 'TIER_3_SKILLED_RN', 'TIER_4_LEAD_COORDINATOR'
            )),
            pay_multiplier_bp INTEGER NOT NULL DEFAULT 10000 CHECK (pay_multiplier_bp IN (10000, 11500, 12500, 14000)),
            verified_visits_count INTEGER NOT NULL DEFAULT 0 CHECK (verified_visits_count >= 0),
            dispatch_paused_cert_expiry BOOLEAN NOT NULL DEFAULT FALSE,
            off_platform_forfeited BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_caregiver_career_profiles_practitioner UNIQUE (tenant_id, practitioner_id)
        );

        CREATE TABLE caregiver_certifications (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            practitioner_id UUID NOT NULL REFERENCES care_practitioners(id) ON DELETE CASCADE,
            training_partner_id UUID NOT NULL REFERENCES training_partners(id) ON DELETE RESTRICT,
            module_code TEXT NOT NULL CHECK (module_code IN (
                'WOUND_CARE', 'DEMENTIA_CARE', 'CATHETER_RYLES',
                'VITALS_RPM', 'GERIATRIC_FOUNDATION', 'RN_CLINICAL_LEAD'
            )),
            certificate_number TEXT NOT NULL,
            issued_at TIMESTAMPTZ NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            verified BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (expires_at > issued_at)
        );
        CREATE INDEX ix_caregiver_certifications_practitioner
            ON caregiver_certifications (tenant_id, practitioner_id, expires_at DESC);

        CREATE TABLE upskilling_credit_ledger (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            practitioner_id UUID NOT NULL REFERENCES care_practitioners(id) ON DELETE CASCADE,
            entry_kind TEXT NOT NULL CHECK (entry_kind IN (
                'VISIT_ACCRUAL', 'PARTNER_REDEMPTION', 'OFF_PLATFORM_FORFEITURE'
            )),
            amount_paise BIGINT NOT NULL,
            training_partner_id UUID REFERENCES training_partners(id) ON DELETE RESTRICT,
            reference_id TEXT NOT NULL,
            note TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (
                (entry_kind = 'VISIT_ACCRUAL' AND amount_paise > 0)
                OR (entry_kind = 'PARTNER_REDEMPTION' AND amount_paise < 0 AND training_partner_id IS NOT NULL)
                OR (entry_kind = 'OFF_PLATFORM_FORFEITURE' AND amount_paise <= 0)
            )
        );
        CREATE INDEX ix_upskilling_credit_ledger_practitioner
            ON upskilling_credit_ledger (tenant_id, practitioner_id, created_at ASC);
        """
    )

    for tbl in _UPDATED_AT_TABLES:
        _exec_sql(
            f"""
            CREATE TRIGGER trg_{tbl}_updated_at
                BEFORE UPDATE ON {tbl}
                FOR EACH ROW EXECUTE FUNCTION set_updated_at();
            """
        )

    _exec_sql(
        """
        CREATE TRIGGER trg_upskilling_credit_ledger_append_only
            BEFORE UPDATE OR DELETE ON upskilling_credit_ledger
            FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();
        """
    )

    for tbl in _NEW_TENANT_RLS_TABLES:
        _exec_sql(
            f"""
            ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;
            CREATE POLICY tenant_isolation_{tbl} ON {tbl}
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


def downgrade() -> None:
    for tbl in reversed(_NEW_TENANT_RLS_TABLES):
        _exec_sql(f"DROP TABLE IF EXISTS {tbl} CASCADE;")
