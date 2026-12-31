"""Read-only PostgreSQL 16 repository for ShravnCare reporting."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_tenant_context


class ReportingRepository:
    """Parameterized read-only SQL queries enforcing PG16 FORCE RLS."""

    async def get_care_ops_counts(
        self, session: AsyncSession, *, tenant_id: UUID
    ) -> dict[str, int]:
        await set_tenant_context(session, tenant_id)
        sql = (
            "SELECT "
            "(SELECT COUNT(*) FROM care_practitioners "
            "WHERE tenant_id = :tid AND active = true) AS active_practitioners, "
            "(SELECT COUNT(*) FROM care_households "
            "WHERE tenant_id = :tid) AS total_households, "
            "(SELECT COUNT(*) FROM shravan_subscriptions "
            "WHERE tenant_id = :tid AND status = 'active') AS active_subscriptions, "
            "(SELECT COUNT(*) FROM care_visits "
            "WHERE tenant_id = :tid) AS total_visits, "
            "(SELECT COUNT(*) FROM care_visits "
            "WHERE tenant_id = :tid AND status = 'completed') AS completed_visits, "
            "(SELECT COUNT(*) FROM emergency_escalations "
            "WHERE tenant_id = :tid) AS emergency_escalations, "
            "(SELECT COUNT(*) FROM sla_breach_audit_logs "
            "WHERE tenant_id = :tid) AS sla_breaches"
        )
        row = (await session.execute(text(sql), {"tid": str(tenant_id)})).mappings().one()
        return {k: int(row[k]) for k in row}


ReportingRepo = ReportingRepository
