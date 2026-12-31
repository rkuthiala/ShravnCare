"""PostgreSQL 16 AsyncSession repository for core tenancy, beneficiaries & growth tables."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_platform_bypass, set_tenant_context
from app.modules.core.beneficiaries import InstitutionPricingMode, TenantBeneficiaryDTO
from app.modules.core.expansion import OperatorReferralDTO, OperatorReferralStatus
from app.modules.core.org_groups import BranchMetricsSnapshot, OrgGroupRollupDTO
from app.modules.core.schemas import TenantDTO, TenantKind, TenantStatus


class CoreRepo:
    """Parameterized async Postgres repository for tenants, beneficiaries, and growth."""

    async def upsert_tenant(
        self,
        session: AsyncSession,
        *,
        tenant: TenantDTO,
        pricing_mode: InstitutionPricingMode = InstitutionPricingMode.GOVT_MANDATED_ALL,
    ) -> TenantDTO:
        await set_platform_bypass(session, True)
        await session.execute(
            text(
                """
                INSERT INTO tenants (id, kind, name, status, region_code, pricing_mode)
                VALUES (
                    :id,
                    CAST(:kind AS tenant_kind),
                    :name,
                    CAST(:status AS tenant_status),
                    :region_code,
                    CAST(:pricing_mode AS institution_pricing_mode_enum)
                )
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    pricing_mode = EXCLUDED.pricing_mode
                """
            ),
            {
                "id": str(tenant.id),
                "kind": tenant.kind.value,
                "name": tenant.name,
                "status": tenant.status.value,
                "region_code": tenant.region_code,
                "pricing_mode": pricing_mode.value,
            },
        )
        return tenant

    async def get_tenant(self, session: AsyncSession, *, tenant_id: UUID) -> TenantDTO | None:
        await set_platform_bypass(session, True)
        res = await session.execute(
            text("SELECT id, kind, name, status, region_code FROM tenants WHERE id = :id"),
            {"id": str(tenant_id)},
        )
        row = res.mappings().first()
        if row is None:
            return None
        return TenantDTO(
            id=UUID(str(row["id"])),
            kind=TenantKind(str(row["kind"])),
            name=str(row["name"]),
            status=TenantStatus(str(row["status"])),
            region_code=str(row["region_code"]),
        )

    async def set_pricing_mode(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        mode: InstitutionPricingMode,
    ) -> InstitutionPricingMode:
        await set_platform_bypass(session, True)
        await session.execute(
            text(
                """
                UPDATE tenants
                SET pricing_mode = CAST(:mode AS institution_pricing_mode_enum)
                WHERE id = :id
                """
            ),
            {"id": str(tenant_id), "mode": mode.value},
        )
        return mode

    async def get_pricing_mode(
        self, session: AsyncSession, *, tenant_id: UUID
    ) -> InstitutionPricingMode:
        await set_platform_bypass(session, True)
        res = await session.execute(
            text("SELECT pricing_mode FROM tenants WHERE id = :id"),
            {"id": str(tenant_id)},
        )
        val = res.scalar_one_or_none()
        return InstitutionPricingMode(str(val)) if val else InstitutionPricingMode.GOVT_MANDATED_ALL

    async def upsert_beneficiary(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        phone: str,
        member_id: str | None,
        label: str | None,
        valid_until: datetime | None,
        created_by: UUID | None,
    ) -> TenantBeneficiaryDTO:
        await set_tenant_context(session, tenant_id)
        bid = uuid4()
        res = await session.execute(
            text(
                """
                INSERT INTO tenant_free_beneficiaries (
                    id, tenant_id, phone, member_id, label, active, valid_until, created_by
                ) VALUES (
                    :id, :tenant_id, :phone, :member_id, :label, true, :valid_until, :created_by
                )
                ON CONFLICT (tenant_id, phone) DO UPDATE SET
                    member_id = COALESCE(EXCLUDED.member_id, tenant_free_beneficiaries.member_id),
                    label = COALESCE(EXCLUDED.label, tenant_free_beneficiaries.label),
                    active = true,
                    valid_until = EXCLUDED.valid_until
                RETURNING id, tenant_id, phone, member_id, label, active,
                          valid_until, created_by, created_at, updated_at
                """
            ),
            {
                "id": str(bid),
                "tenant_id": str(tenant_id),
                "phone": phone,
                "member_id": member_id,
                "label": label,
                "valid_until": valid_until,
                "created_by": str(created_by) if created_by is not None else None,
            },
        )
        r = res.mappings().one()
        return TenantBeneficiaryDTO(
            id=UUID(str(r["id"])),
            tenant_id=UUID(str(r["tenant_id"])),
            phone=str(r["phone"]),
            member_id=str(r["member_id"]) if r["member_id"] is not None else None,
            label=str(r["label"]) if r["label"] is not None else None,
            active=bool(r["active"]),
            valid_until=r["valid_until"],
            created_by=UUID(str(r["created_by"])) if r["created_by"] is not None else None,
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    async def list_beneficiaries(
        self, session: AsyncSession, *, tenant_id: UUID
    ) -> tuple[TenantBeneficiaryDTO, ...]:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                """
                SELECT id, tenant_id, phone, member_id, label, active,
                       valid_until, created_by, created_at, updated_at
                FROM tenant_free_beneficiaries
                WHERE tenant_id = :tid AND active = true
                ORDER BY created_at DESC
                """
            ),
            {"tid": str(tenant_id)},
        )
        return tuple(
            TenantBeneficiaryDTO(
                id=UUID(str(r["id"])),
                tenant_id=UUID(str(r["tenant_id"])),
                phone=str(r["phone"]),
                member_id=str(r["member_id"]) if r["member_id"] is not None else None,
                label=str(r["label"]) if r["label"] is not None else None,
                active=bool(r["active"]),
                valid_until=r["valid_until"],
                created_by=UUID(str(r["created_by"])) if r["created_by"] is not None else None,
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in res.mappings().all()
        )

    async def deactivate_beneficiary(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        beneficiary_id: UUID,
    ) -> TenantBeneficiaryDTO | None:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                """
                UPDATE tenant_free_beneficiaries
                SET active = false
                WHERE id = :bid AND tenant_id = :tid
                RETURNING id, tenant_id, phone, member_id, label, active,
                          valid_until, created_by, created_at, updated_at
                """
            ),
            {"bid": str(beneficiary_id), "tid": str(tenant_id)},
        )
        r = res.mappings().first()
        if r is None:
            return None
        return TenantBeneficiaryDTO(
            id=UUID(str(r["id"])),
            tenant_id=UUID(str(r["tenant_id"])),
            phone=str(r["phone"]),
            member_id=str(r["member_id"]) if r["member_id"] is not None else None,
            label=str(r["label"]) if r["label"] is not None else None,
            active=bool(r["active"]),
            valid_until=r["valid_until"],
            created_by=UUID(str(r["created_by"])) if r["created_by"] is not None else None,
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    async def update_referral_status(
        self,
        session: AsyncSession,
        *,
        referral_id: UUID,
        new_status: OperatorReferralStatus,
    ) -> OperatorReferralDTO | None:
        await set_platform_bypass(session, True)
        res = await session.execute(
            text(
                """
                UPDATE operator_referrals
                SET status = :status
                WHERE id = :rid
                RETURNING id, vertical_code, operator_name, operator_phone, city, pincode,
                          notes, referral_count, recommended_by_user_id, status,
                          last_invited_at, created_at, updated_at
                """
            ),
            {"rid": str(referral_id), "status": new_status.value},
        )
        r = res.mappings().first()
        if r is None:
            return None
        return OperatorReferralDTO(
            id=UUID(str(r["id"])),
            vertical_code=str(r["vertical_code"]),
            operator_name=str(r["operator_name"]),
            operator_phone=str(r["operator_phone"]),
            city=str(r["city"]),
            pincode=str(r["pincode"]),
            notes=str(r["notes"]) if r["notes"] is not None else None,
            referral_count=int(r["referral_count"]),
            recommended_by_user_id=(
                UUID(str(r["recommended_by_user_id"]))
                if r["recommended_by_user_id"] is not None
                else None
            ),
            status=OperatorReferralStatus(str(r["status"])),
            last_invited_at=r["last_invited_at"],
            created_at=r["created_at"] or datetime.now(tz=UTC),
            updated_at=r["updated_at"] or datetime.now(tz=UTC),
        )

    async def insert_unserviced_demand(
        self,
        session: AsyncSession,
        *,
        event_id: UUID | None = None,
        vertical_code: str,
        service_pillar: str | None,
        lat: float,
        lng: float,
        city: str,
        pincode: str,
        user_id: UUID | None,
    ) -> UUID:
        await set_platform_bypass(session, True)
        eid = event_id or uuid4()
        await session.execute(
            text(
                """
                INSERT INTO unserviced_demand_events (
                    id, vertical_code, service_pillar, lat, lng, city, pincode, user_id
                ) VALUES (
                    :id, :vc, :sp, :lat, :lng, :city, :pincode, :user_id
                )
                """
            ),
            {
                "id": str(eid),
                "vc": vertical_code,
                "sp": service_pillar,
                "lat": lat,
                "lng": lng,
                "city": city,
                "pincode": pincode,
                "user_id": str(user_id) if user_id is not None else None,
            },
        )
        return eid

    async def upsert_operator_referral(
        self,
        session: AsyncSession,
        *,
        vertical_code: str,
        operator_name: str,
        operator_phone: str,
        city: str,
        pincode: str,
        notes: str | None,
        recommended_by_user_id: UUID | None,
    ) -> OperatorReferralDTO:
        await set_platform_bypass(session, True)
        rid = uuid4()
        res = await session.execute(
            text(
                """
                INSERT INTO operator_referrals (
                    id, vertical_code, operator_name, operator_phone,
                    city, pincode, notes, referral_count, recommended_by_user_id, status
                ) VALUES (
                    :id, :vc, :name, :phone,
                    :city, :pincode, :notes, 1, :rec_by, 'NEW'
                )
                ON CONFLICT (operator_phone, vertical_code) DO UPDATE SET
                    referral_count = operator_referrals.referral_count + 1,
                    notes = COALESCE(operator_referrals.notes, EXCLUDED.notes)
                RETURNING id, vertical_code, operator_name, operator_phone, city, pincode,
                          notes, referral_count, recommended_by_user_id, status,
                          last_invited_at, created_at, updated_at
                """
            ),
            {
                "id": str(rid),
                "vc": vertical_code,
                "name": operator_name,
                "phone": operator_phone,
                "city": city,
                "pincode": pincode,
                "notes": notes,
                "rec_by": (
                    str(recommended_by_user_id) if recommended_by_user_id is not None else None
                ),
            },
        )
        r = res.mappings().one()
        return OperatorReferralDTO(
            id=UUID(str(r["id"])),
            vertical_code=str(r["vertical_code"]),
            operator_name=str(r["operator_name"]),
            operator_phone=str(r["operator_phone"]),
            city=str(r["city"]),
            pincode=str(r["pincode"]),
            notes=str(r["notes"]) if r["notes"] is not None else None,
            referral_count=int(r["referral_count"]),
            recommended_by_user_id=(
                UUID(str(r["recommended_by_user_id"]))
                if r["recommended_by_user_id"] is not None
                else None
            ),
            status=OperatorReferralStatus(str(r["status"])),
            last_invited_at=r["last_invited_at"],
            created_at=r["created_at"] or datetime.now(tz=UTC),
            updated_at=r["updated_at"] or datetime.now(tz=UTC),
        )

    async def upsert_vertical_entitlement(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        vertical_code: str,
        is_enabled: bool,
    ) -> None:
        await set_tenant_context(session, tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO tenant_vertical_entitlements (
                    id, tenant_id, vertical_code, is_enabled, enabled_at, disabled_at
                ) VALUES (
                    :id, :tid, CAST(:vc AS vertical_code), :en,
                    CASE WHEN :en THEN now() ELSE NULL END,
                    CASE WHEN :en THEN NULL ELSE now() END
                )
                ON CONFLICT (tenant_id, vertical_code) DO UPDATE SET
                    is_enabled = EXCLUDED.is_enabled,
                    enabled_at = CASE WHEN EXCLUDED.is_enabled
                        THEN now() ELSE tenant_vertical_entitlements.enabled_at END,
                    disabled_at = CASE WHEN EXCLUDED.is_enabled THEN NULL ELSE now() END
                """
            ),
            {"id": str(uuid4()), "tid": str(tenant_id), "vc": vertical_code, "en": is_enabled},
        )

    async def set_system_config_value(
        self,
        session: AsyncSession,
        *,
        key: str,
        value: str,
        description: str,
        updated_by: UUID,
    ) -> None:
        await set_platform_bypass(session, True)
        await session.execute(
            text(
                """
                INSERT INTO system_config (key, value, description, updated_by)
                VALUES (:k, CAST(:v AS jsonb), :d, :ub)
                ON CONFLICT (key) DO UPDATE SET
                    value = EXCLUDED.value,
                    updated_by = EXCLUDED.updated_by
                """
            ),
            {"k": key, "v": value, "d": description, "ub": str(updated_by)},
        )

    async def get_system_config_bool(
        self, session: AsyncSession, *, key: str, default: bool = False
    ) -> bool:
        await set_platform_bypass(session, True)
        res = await session.execute(
            text("SELECT value FROM system_config WHERE key = :k"),
            {"k": key},
        )
        val = res.scalar_one_or_none()
        if val is None:
            return default
        if isinstance(val, bool):
            return val
        return str(val).lower() == "true"

    async def upsert_outreach_opt_out(
        self, session: AsyncSession, *, opt_out_id: UUID, phone: str, reason: str | None
    ) -> None:
        await set_platform_bypass(session, True)
        await session.execute(
            text(
                """
                INSERT INTO outreach_opt_outs (id, phone, reason)
                VALUES (:id, :phone, :reason)
                ON CONFLICT (phone) DO UPDATE SET reason = EXCLUDED.reason
                """
            ),
            {"id": str(opt_out_id), "phone": phone, "reason": reason},
        )

    async def insert_org_group(
        self, session: AsyncSession, *, group_id: UUID, name: str, code: str
    ) -> None:
        await set_platform_bypass(session, True)
        await session.execute(
            text(
                """
                INSERT INTO org_groups (id, name, code)
                VALUES (:id, :name, :code)
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {"id": str(group_id), "name": name, "code": code},
        )

    async def attach_branch_to_org_group(
        self, session: AsyncSession, *, group_id: UUID, tenant_id: UUID
    ) -> bool:
        await set_platform_bypass(session, True)
        res = await session.execute(
            text("UPDATE tenants SET org_group_id = :gid WHERE id = :tid"),
            {"gid": str(group_id), "tid": str(tenant_id)},
        )
        return int(res.rowcount or 0) > 0

    async def compute_org_group_rollup(
        self, session: AsyncSession, *, group_id: UUID
    ) -> OrgGroupRollupDTO | None:
        await set_platform_bypass(session, True)
        grp_row = (
            (
                await session.execute(
                    text("SELECT id, name FROM org_groups WHERE id = :gid"),
                    {"gid": str(group_id)},
                )
            )
            .mappings()
            .first()
        )
        if grp_row is None:
            return None
        tenant_rows = (
            (
                await session.execute(
                    text(
                        "SELECT id FROM tenants WHERE org_group_id = :gid ORDER BY created_at ASC"
                    ),
                    {"gid": str(group_id)},
                )
            )
            .mappings()
            .all()
        )
        branches: list[BranchMetricsSnapshot] = []
        tot_b = 0
        comp_b = 0
        holds = 0
        seva_e = 0
        for tr in tenant_rows:
            tid = UUID(str(tr["id"]))
            b_cnt = int(
                (
                    await session.execute(
                        text("SELECT COUNT(*) FROM care_visits WHERE tenant_id = :tid"),
                        {"tid": str(tid)},
                    )
                ).scalar_one()
            )
            c_cnt = int(
                (
                    await session.execute(
                        text(
                            "SELECT COUNT(*) FROM care_visits "
                            "WHERE tenant_id = :tid AND status = 'completed'"
                        ),
                        {"tid": str(tid)},
                    )
                ).scalar_one()
            )
            h_cnt = int(
                (
                    await session.execute(
                        text(
                            "SELECT COUNT(*) FROM emergency_escalations "
                            "WHERE tenant_id = :tid AND status != 'completed'"
                        ),
                        {"tid": str(tid)},
                    )
                ).scalar_one()
            )
            s_cnt = int(
                (
                    await session.execute(
                        text(
                            "SELECT COUNT(*) FROM shravan_subscriptions "
                            "WHERE tenant_id = :tid AND status = 'active'"
                        ),
                        {"tid": str(tid)},
                    )
                ).scalar_one()
            )
            branches.append(
                BranchMetricsSnapshot(
                    tenant_id=tid,
                    total_bookings=b_cnt,
                    completed_bookings=c_cnt,
                    active_sanitization_holds=h_cnt,
                    seva_enrollments=s_cnt,
                )
            )
            tot_b += b_cnt
            comp_b += c_cnt
            holds += h_cnt
            seva_e += s_cnt
        sla_pct = (comp_b * 100) // tot_b if tot_b > 0 else 100
        return OrgGroupRollupDTO(
            org_group_id=group_id,
            org_group_name=str(grp_row["name"]),
            branch_count=len(branches),
            total_bookings=tot_b,
            completed_bookings=comp_b,
            sla_compliance_pct=sla_pct,
            active_sanitization_holds=holds,
            seva_enrollments=seva_e,
            branches=tuple(branches),
        )
