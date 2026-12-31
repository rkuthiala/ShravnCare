"""PostgreSQL 16 AsyncSession repository for users, role_grants & dpdp_consents."""

from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_platform_bypass, set_tenant_context, set_user_context

_PURPOSE_MAP: dict[str, str] = {
    "marketing": "marketing",
    "analytics": "analytics_aggregate",
    "analytics_aggregate": "analytics_aggregate",
    "whatsapp_reports": "abdm_sharing",
    "non_statutory_telemetry": "analytics_aggregate",
    "core_transport_and_care": "emergency_dispatch",
    "emergency_dispatch": "emergency_dispatch",
    "billing": "billing",
    "abdm_sharing": "abdm_sharing",
}

_ACTION_MAP: dict[str, str] = {
    "granted": "granted",
    "revoked": "withdrawn",
    "withdrawn": "withdrawn",
}


class IdentityRepo:
    """Parameterized async Postgres repository for identity tables."""

    async def upsert_user(
        self,
        session: AsyncSession,
        *,
        user_id: UUID | None = None,
        phone: str | None = None,
        email: str | None = None,
        name: str = "ShravnCare User",
        google_sub: str | None = None,
        email_verified: bool = False,
    ) -> UUID:
        await set_platform_bypass(session, True)
        uid = user_id or uuid4()
        await session.execute(
            text(
                """
                INSERT INTO users (id, phone, email, name, google_sub, email_verified)
                VALUES (:id, :phone, :email, :name, :google_sub, :email_verified)
                ON CONFLICT (id) DO UPDATE SET
                    google_sub = COALESCE(EXCLUDED.google_sub, users.google_sub),
                    email_verified = users.email_verified OR EXCLUDED.email_verified
                """
            ),
            {
                "id": str(uid),
                "phone": phone,
                "email": email,
                "name": name,
                "google_sub": google_sub,
                "email_verified": email_verified,
            },
        )
        return uid

    async def get_user_id_by_phone(self, session: AsyncSession, *, phone: str) -> UUID | None:
        await set_platform_bypass(session, True)
        res = await session.execute(
            text("SELECT id FROM users WHERE phone = :phone"),
            {"phone": phone},
        )
        val = res.scalar_one_or_none()
        return UUID(str(val)) if val is not None else None

    async def get_user_roles(
        self, session: AsyncSession, *, user_id: UUID
    ) -> list[tuple[UUID | None, str]]:
        await set_platform_bypass(session, True)
        res = await session.execute(
            text("SELECT tenant_id, role::text AS role FROM user_roles WHERE user_id = :uid"),
            {"uid": str(user_id)},
        )
        return [
            (UUID(str(r["tenant_id"])) if r["tenant_id"] else None, str(r["role"]))
            for r in res.mappings().all()
        ]

    async def record_dpdp_consent(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
        tenant_id: UUID | None = None,
        purpose: str,
        action: str = "granted",
        policy_version: str = "2026-01",
    ) -> UUID:
        db_purpose = _PURPOSE_MAP.get(purpose, "marketing")
        db_action = _ACTION_MAP.get(action, "withdrawn")
        await set_platform_bypass(session, True)
        ct_res = await session.execute(
            text(
                """
                SELECT id FROM consent_texts
                WHERE version = :ver AND purpose = CAST(:purpose AS dpdp_purpose)
                LIMIT 1
                """
            ),
            {"ver": policy_version, "purpose": db_purpose},
        )
        ct_id = ct_res.scalar_one_or_none()
        if ct_id is None:
            ct_id = uuid4()
            await session.execute(
                text(
                    """
                    INSERT INTO consent_texts (id, version, locale, purpose, body, effective_from)
                    VALUES (:id, :ver, 'en', CAST(:purpose AS dpdp_purpose), :body, now())
                    """
                ),
                {
                    "id": str(ct_id),
                    "ver": policy_version,
                    "purpose": db_purpose,
                    "body": f"DPDP Act 2023/2025 consent for {db_purpose}",
                },
            )
        await set_user_context(session, user_id)
        if tenant_id is not None:
            await set_tenant_context(session, tenant_id)
        cid = uuid4()
        await session.execute(
            text(
                """
                INSERT INTO user_consents (
                    id, user_id, tenant_id, consent_text_id, action, purpose
                ) VALUES (
                    :id, :uid, :tid, :ctid,
                    CAST(:action AS consent_action),
                    CAST(:purpose AS dpdp_purpose)
                )
                """
            ),
            {
                "id": str(cid),
                "uid": str(user_id),
                "tid": str(tenant_id) if tenant_id else None,
                "ctid": str(ct_id),
                "action": db_action,
                "purpose": db_purpose,
            },
        )
        return cid

    async def list_dpdp_consents(
        self,
        session: AsyncSession,
        *,
        user_id: UUID,
    ) -> list[dict[str, object]]:
        await set_user_context(session, user_id)
        rows = (
            (
                await session.execute(
                    text(
                        """
                        SELECT uc.id, uc.purpose::text AS purpose, uc.action::text AS action,
                               ct.version AS policy_version, uc.created_at
                        FROM user_consents uc
                        JOIN consent_texts ct ON ct.id = uc.consent_text_id
                        WHERE uc.user_id = :uid
                        ORDER BY uc.created_at DESC
                        LIMIT 50
                        """
                    ),
                    {"uid": str(user_id)},
                )
            )
            .mappings()
            .all()
        )
        return [
            {
                "id": str(r["id"]),
                "purpose": str(r["purpose"]),
                "action": str(r["action"]),
                "policy_version": str(r["policy_version"]),
                "recorded_at": r["created_at"].isoformat(),
            }
            for r in rows
        ]
