"""PostgreSQL 16 AsyncSession repository for append-only audit_logs (RLS enforced)."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_platform_bypass, set_tenant_context


class AuditRepo:
    """Parameterized async Postgres writer/reader for append-only audit_logs."""

    async def insert_audit_log(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID | None,
        actor_user_id: UUID,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: UUID,
        metadata: dict[str, str | int | bool | None],
    ) -> UUID:
        log_id = uuid4()
        if tenant_id is not None:
            await set_tenant_context(session, tenant_id)
        else:
            await set_platform_bypass(session, True)
        await session.execute(
            text(
                """
                INSERT INTO audit_logs (
                    id, tenant_id, actor_user_id, actor_role,
                    action, resource_type, resource_id, metadata
                ) VALUES (
                    :id, :tenant_id, :actor_user_id, CAST(:actor_role AS actor_role),
                    :action, :resource_type, :resource_id, CAST(:metadata AS jsonb)
                )
                """
            ),
            {
                "id": str(log_id),
                "tenant_id": str(tenant_id) if tenant_id is not None else None,
                "actor_user_id": str(actor_user_id),
                "actor_role": actor_role,
                "action": action,
                "resource_type": resource_type,
                "resource_id": str(resource_id),
                "metadata": json.dumps(metadata),
            },
        )
        return log_id

    async def count_for_tenant(self, session: AsyncSession, *, tenant_id: UUID) -> int:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text("SELECT count(*) FROM audit_logs WHERE tenant_id = :tid"),
            {"tid": str(tenant_id)},
        )
        return int(res.scalar_one())
