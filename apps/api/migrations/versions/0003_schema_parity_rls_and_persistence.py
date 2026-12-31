"""Schema parity, FORCE RLS on user_roles/idempotency_keys, GST sequence & credit dedup.

Revision ID: 0003_schema_parity_rls_persist
Revises: 0002_home_audit_retrofit_ladder
Create Date: 2026-12-30
"""

from __future__ import annotations

from alembic import op

revision: str = "0003_schema_parity_rls_persist"
down_revision: str | None = "0002_home_audit_retrofit_ladder"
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


def upgrade() -> None:
    # 1. Align data_requests columns & enum with privacy_router.py (DPDP 2025)
    _exec_sql(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'data_request_kind') THEN
                CREATE TYPE data_request_kind AS ENUM ('access', 'correction', 'erasure', 'grievance');
            END IF;
        END $$;

        ALTER TABLE data_requests
            ALTER COLUMN request_type DROP NOT NULL;
        ALTER TABLE data_requests
            ADD COLUMN IF NOT EXISTS kind data_request_kind,
            ADD COLUMN IF NOT EXISTS due_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
            ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
        """
    )

    # 2. Align Seva enums with app.modules.seva.schemas
    _exec_sql(
        """
        ALTER TYPE seva_police_stage_enum ADD VALUE IF NOT EXISTS 'pending';
        ALTER TYPE seva_police_stage_enum ADD VALUE IF NOT EXISTS 'stage1_digital_verified';
        ALTER TYPE seva_police_stage_enum ADD VALUE IF NOT EXISTS 'stage2_character_cert_verified';
        ALTER TYPE seva_police_stage_enum ADD VALUE IF NOT EXISTS 'suspended';

        ALTER TYPE seva_availability_enum ADD VALUE IF NOT EXISTS 'scheduled_care';

        ALTER TYPE care_visit_status_enum ADD VALUE IF NOT EXISTS 'arrived';
        ALTER TYPE care_visit_status_enum ADD VALUE IF NOT EXISTS 'primary_confirmed';
        ALTER TYPE care_visit_status_enum ADD VALUE IF NOT EXISTS 'flipped_to_backup';
        ALTER TYPE care_visit_status_enum ADD VALUE IF NOT EXISTS 'escalated_to_vahan';
        """
    )

    # 3. Allow NULL assigned_vendor_code on UNFULFILLED_FALLBACK_108 escalations
    _exec_sql(
        """
        ALTER TABLE emergency_escalations
            ALTER COLUMN assigned_vendor_code DROP NOT NULL;
        """
    )

    # 4. Fix b2b_partner_attributions.month1_collected_paise CHECK (>= 0 for analytics_only)
    _exec_sql(
        """
        DO $$
        DECLARE
            cname TEXT;
        BEGIN
            SELECT conname INTO cname
            FROM pg_constraint
            WHERE conrelid = 'b2b_partner_attributions'::regclass
              AND contype = 'c'
              AND pg_get_constraintdef(oid) LIKE '%month1_collected_paise%';
            IF cname IS NOT NULL THEN
                EXECUTE format('ALTER TABLE b2b_partner_attributions DROP CONSTRAINT %I', cname);
            END IF;
        END $$;

        ALTER TABLE b2b_partner_attributions
            ADD CONSTRAINT ck_b2b_partner_month1_nonneg CHECK (month1_collected_paise >= 0);
        """
    )

    # 5. Monotonic PG16 sequence for GST invoices + unique visit_id dedup on upskilling credits
    _exec_sql(
        """
        CREATE SEQUENCE IF NOT EXISTS gst_invoice_seq START 1;

        CREATE UNIQUE INDEX IF NOT EXISTS uq_upskilling_credit_visit_accrual
            ON upskilling_credit_ledger (tenant_id, practitioner_id, reference_id)
            WHERE entry_kind = 'VISIT_ACCRUAL';
        """
    )

    # 6. Tenant-scope idempotency_keys + FORCE RLS on user_roles & idempotency_keys
    #    + allow same-tenant ops reads on support_tickets
    _exec_sql(
        """
        ALTER TABLE idempotency_keys
            ADD COLUMN IF NOT EXISTS tenant_id UUID REFERENCES tenants(id) ON DELETE CASCADE,
            ADD COLUMN IF NOT EXISTS response_body JSONB;

        ALTER TABLE user_roles ENABLE ROW LEVEL SECURITY;
        ALTER TABLE user_roles FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS pol_user_roles_tenant_isolation ON user_roles;
        CREATE POLICY pol_user_roles_tenant_isolation ON user_roles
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

        ALTER TABLE idempotency_keys ENABLE ROW LEVEL SECURITY;
        ALTER TABLE idempotency_keys FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS pol_idempotency_keys_tenant_isolation ON idempotency_keys;
        CREATE POLICY pol_idempotency_keys_tenant_isolation ON idempotency_keys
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

        DROP POLICY IF EXISTS pol_support_tickets_user_isolation ON support_tickets;
        CREATE POLICY pol_support_tickets_user_or_tenant ON support_tickets
            USING (
                current_setting('app.platform_bypass', true) = 'true'
                OR (
                    NULLIF(current_setting('app.user_context', true), '') IS NOT NULL
                    AND user_id = NULLIF(current_setting('app.user_context', true), '')::uuid
                )
                OR (
                    NULLIF(current_setting('app.tenant_context', true), '') IS NOT NULL
                    AND tenant_id = NULLIF(current_setting('app.tenant_context', true), '')::uuid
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
    _exec_sql(
        """
        DROP POLICY IF EXISTS pol_support_tickets_user_or_tenant ON support_tickets;
        CREATE POLICY pol_support_tickets_user_isolation ON support_tickets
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

        DROP POLICY IF EXISTS pol_idempotency_keys_tenant_isolation ON idempotency_keys;
        ALTER TABLE idempotency_keys NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE idempotency_keys DISABLE ROW LEVEL SECURITY;
        ALTER TABLE idempotency_keys
            DROP COLUMN IF EXISTS response_body,
            DROP COLUMN IF EXISTS tenant_id;

        DROP POLICY IF EXISTS pol_user_roles_tenant_isolation ON user_roles;
        ALTER TABLE user_roles NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE user_roles DISABLE ROW LEVEL SECURITY;

        DROP INDEX IF EXISTS uq_upskilling_credit_visit_accrual;
        DROP SEQUENCE IF EXISTS gst_invoice_seq;

        ALTER TABLE b2b_partner_attributions
            DROP CONSTRAINT IF EXISTS ck_b2b_partner_month1_nonneg;

        ALTER TABLE emergency_escalations
            ALTER COLUMN assigned_vendor_code SET NOT NULL;

        ALTER TABLE data_requests
            DROP COLUMN IF EXISTS updated_at,
            DROP COLUMN IF EXISTS evidence,
            DROP COLUMN IF EXISTS due_at,
            DROP COLUMN IF EXISTS kind;
        DROP TYPE IF EXISTS data_request_kind;
        """
    )
