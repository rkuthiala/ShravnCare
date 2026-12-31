"""PostgreSQL 16 AsyncSession repository for idempotent notifications delivery logs."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_platform_bypass, set_tenant_context


class NotificationsRepo:
    """Parameterized async Postgres repository for notifications table."""

    async def insert_notification(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        tenant_id: UUID | None,
        template_key: str,
        channel: str,
        locale: str,
        provider: str,
        status: str,
        source_event_id: UUID,
    ) -> UUID:
        if tenant_id is not None:
            await set_tenant_context(session, tenant_id)
        else:
            await set_platform_bypass(session, True)
        nid = uuid4()
        await session.execute(
            text(
                """
                INSERT INTO notifications (
                    id, user_id, tenant_id, template_key, channel,
                    locale, provider, status, source_event_id
                ) VALUES (
                    :id, :uid, :tid, :tpl, CAST(:ch AS notification_channel),
                    :loc, :prov, CAST(:st AS notification_status), :ev_id
                )
                ON CONFLICT DO NOTHING
                """
            ),
            {
                "id": str(nid),
                "uid": str(user_id),
                "tid": str(tenant_id) if tenant_id is not None else None,
                "tpl": template_key,
                "ch": channel,
                "loc": locale,
                "prov": provider,
                "st": status,
                "ev_id": str(source_event_id),
            },
        )
        return nid
