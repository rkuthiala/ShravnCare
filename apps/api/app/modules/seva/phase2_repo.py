"""PostgreSQL 16 AsyncSession repository for Phase 2 (Migration 0002, FORCE RLS)."""

from __future__ import annotations

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_tenant_context
from app.modules.seva.phase2_service import (
    CaregiverCareerSummaryDTO,
    CaregiverCertDTO,
    HomeAuditPhotoDTO,
    HomeSafetyAuditDTO,
    RetrofitOrderDTO,
    RetrofitProofPhotoDTO,
    TrainingPartnerDTO,
    UpskillingLedgerEntryDTO,
)


class SevaPhase2Repo:
    """Parameterized Postgres 16 repo enforcing tenant RLS on all 10 Phase 2 tables."""

    async def insert_home_audit(self, session: AsyncSession, *, audit: HomeSafetyAuditDTO) -> None:
        await set_tenant_context(session, audit.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO home_safety_audits (
                    id, tenant_id, household_id, patient_id, auditor_user_id,
                    audit_fee_paise, steadi_answers, steadi_score, steadi_risk_band,
                    hssat_domain_scores, safety_score, red_hazard_count,
                    amber_hazard_count, green_domain_count, status, completed_at
                ) VALUES (
                    :id, :tid, :hid, :pid, :uid,
                    :fee, CAST(:steadi AS jsonb), :sscore, :sband,
                    CAST(:hssat AS jsonb), :safety, :red, :amber, :green, 'COMPLETED', :comp
                )
                """
            ),
            {
                "id": str(audit.id),
                "tid": str(audit.tenant_id),
                "hid": str(audit.household_id),
                "pid": str(audit.patient_id) if audit.patient_id else None,
                "uid": str(audit.auditor_user_id),
                "fee": audit.audit_fee_paise,
                "steadi": json.dumps(audit.steadi_answers),
                "sscore": audit.steadi_score,
                "sband": audit.steadi_risk_band.value,
                "hssat": json.dumps(audit.hssat_domain_scores),
                "safety": audit.safety_score,
                "red": audit.red_hazard_count,
                "amber": audit.amber_hazard_count,
                "green": audit.green_domain_count,
                "comp": audit.completed_at,
            },
        )
        for hz in audit.hazards:
            await session.execute(
                text(
                    """
                    INSERT INTO home_audit_hazards (
                        id, tenant_id, audit_id, domain, room_label, severity,
                        hazard_code, summary, recommended_fix, estimated_cost_paise,
                        requires_wall_anchor
                    ) VALUES (
                        :id, :tid, :aid, :dom, :room, :sev,
                        :code, :summary, :fix, :cost, :anchor
                    )
                    """
                ),
                {
                    "id": str(hz.id),
                    "tid": str(audit.tenant_id),
                    "aid": str(audit.id),
                    "dom": hz.domain.value,
                    "room": hz.room_label,
                    "sev": hz.severity.value,
                    "code": hz.hazard_code,
                    "summary": hz.summary,
                    "fix": hz.recommended_fix,
                    "cost": hz.estimated_cost_paise,
                    "anchor": hz.requires_wall_anchor,
                },
            )

    async def insert_audit_photo(
        self, session: AsyncSession, *, tenant_id: UUID, photo: HomeAuditPhotoDTO
    ) -> None:
        await set_tenant_context(session, tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO home_audit_photos (
                    id, tenant_id, audit_id, hazard_id, domain, label,
                    storage_key, content_type, byte_size, sha256_hex, uploaded_by
                ) VALUES (
                    :id, :tid, :aid, :hzid, :dom, :lbl,
                    :key, :ctype, :sz, :sha, :uid
                )
                """
            ),
            {
                "id": str(photo.id),
                "tid": str(tenant_id),
                "aid": str(photo.audit_id),
                "hzid": str(photo.hazard_id) if photo.hazard_id else None,
                "dom": photo.domain,
                "lbl": photo.label,
                "key": photo.storage_key,
                "ctype": photo.content_type,
                "sz": photo.byte_size,
                "sha": photo.sha256_hex,
                "uid": str(photo.uploaded_by),
            },
        )

    async def insert_retainer_credit(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        audit_id: UUID,
        subscription_id: UUID,
        credit_paise: int,
    ) -> None:
        await set_tenant_context(session, tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO home_audit_retainer_credits (
                    tenant_id, audit_id, subscription_id, credit_paise
                ) VALUES (:tid, :aid, :sid, :cpaise)
                """
            ),
            {
                "tid": str(tenant_id),
                "aid": str(audit_id),
                "sid": str(subscription_id),
                "cpaise": credit_paise,
            },
        )

    async def upsert_retrofit_order(
        self, session: AsyncSession, *, order: RetrofitOrderDTO
    ) -> None:
        await set_tenant_context(session, order.tenant_id)
        line_items_json = json.dumps(
            [
                {
                    "item_code": i.item_code,
                    "label": i.label,
                    "qty": i.qty,
                    "unit_paise": i.unit_paise,
                    "total_paise": i.total_paise,
                    "requires_wall_anchor": i.requires_wall_anchor,
                }
                for i in order.line_items
            ]
        )
        await session.execute(
            text(
                """
                INSERT INTO retrofit_orders (
                    id, tenant_id, audit_id, household_id, pack_code, status,
                    contains_wall_mounted_rails, line_items, subtotal_paise,
                    gst_paise, total_paise, partner_vendor_name, payment_ref,
                    approved_at, dispatched_at, completed_at
                ) VALUES (
                    :id, :tid, :aid, :hid, :pack, :status,
                    :rails, CAST(:items AS jsonb), :sub, :gst, :tot,
                    :vendor, :pref, :app_at, :disp_at, :comp_at
                )
                ON CONFLICT (id) DO UPDATE SET
                    status = EXCLUDED.status,
                    partner_vendor_name = EXCLUDED.partner_vendor_name,
                    payment_ref = EXCLUDED.payment_ref,
                    approved_at = EXCLUDED.approved_at,
                    dispatched_at = EXCLUDED.dispatched_at,
                    completed_at = EXCLUDED.completed_at
                """
            ),
            {
                "id": str(order.id),
                "tid": str(order.tenant_id),
                "aid": str(order.audit_id),
                "hid": str(order.household_id),
                "pack": order.pack_code.value,
                "status": order.status.value,
                "rails": order.contains_wall_mounted_rails,
                "items": line_items_json,
                "sub": order.subtotal_paise,
                "gst": order.gst_paise,
                "tot": order.total_paise,
                "vendor": order.partner_vendor_name,
                "pref": order.payment_ref,
                "app_at": order.approved_at,
                "disp_at": order.dispatched_at,
                "comp_at": order.completed_at,
            },
        )

    async def insert_retrofit_proof(
        self, session: AsyncSession, *, tenant_id: UUID, proof: RetrofitProofPhotoDTO
    ) -> None:
        await set_tenant_context(session, tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO retrofit_proof_photos (
                    id, tenant_id, retrofit_order_id, proof_kind, storage_key,
                    content_type, byte_size, sha256_hex, caption, uploaded_by
                ) VALUES (
                    :id, :tid, :oid, :kind, :key,
                    :ctype, :sz, :sha, :cap, :uid
                )
                """
            ),
            {
                "id": str(proof.id),
                "tid": str(tenant_id),
                "oid": str(proof.retrofit_order_id),
                "kind": proof.proof_kind.value,
                "key": proof.storage_key,
                "ctype": proof.content_type,
                "sz": proof.byte_size,
                "sha": proof.sha256_hex,
                "cap": proof.caption,
                "uid": str(proof.uploaded_by),
            },
        )

    async def insert_training_partner(
        self, session: AsyncSession, *, partner: TrainingPartnerDTO
    ) -> None:
        await set_tenant_context(session, partner.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO training_partners (
                    id, tenant_id, partner_name, accreditation_body,
                    accreditation_code, city, active
                ) VALUES (:id, :tid, :name, :body, :code, :city, :active)
                """
            ),
            {
                "id": str(partner.id),
                "tid": str(partner.tenant_id),
                "name": partner.partner_name,
                "body": partner.accreditation_body.value,
                "code": partner.accreditation_code,
                "city": partner.city,
                "active": partner.active,
            },
        )

    async def insert_certification(self, session: AsyncSession, *, cert: CaregiverCertDTO) -> None:
        await set_tenant_context(session, cert.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO caregiver_certifications (
                    id, tenant_id, practitioner_id, training_partner_id,
                    module_code, certificate_number, issued_at, expires_at, verified
                ) VALUES (:id, :tid, :pid, :tpid, :mod, :cnum, :iss, :exp, :ver)
                """
            ),
            {
                "id": str(cert.id),
                "tid": str(cert.tenant_id),
                "pid": str(cert.practitioner_id),
                "tpid": str(cert.training_partner_id),
                "mod": cert.module_code.value,
                "cnum": cert.certificate_number,
                "iss": cert.issued_at,
                "exp": cert.expires_at,
                "ver": cert.verified,
            },
        )

    async def upsert_career_profile(
        self, session: AsyncSession, *, summary: CaregiverCareerSummaryDTO
    ) -> None:
        await set_tenant_context(session, summary.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO caregiver_career_profiles (
                    tenant_id, practitioner_id, current_tier, pay_multiplier_bp,
                    verified_visits_count, dispatch_paused_cert_expiry, off_platform_forfeited
                ) VALUES (:tid, :pid, :tier, :bp, :cnt, :paused, :forf)
                ON CONFLICT (tenant_id, practitioner_id) DO UPDATE SET
                    current_tier = EXCLUDED.current_tier,
                    pay_multiplier_bp = EXCLUDED.pay_multiplier_bp,
                    verified_visits_count = EXCLUDED.verified_visits_count,
                    dispatch_paused_cert_expiry = EXCLUDED.dispatch_paused_cert_expiry,
                    off_platform_forfeited = EXCLUDED.off_platform_forfeited
                """
            ),
            {
                "tid": str(summary.tenant_id),
                "pid": str(summary.practitioner_id),
                "tier": summary.current_tier.value,
                "bp": summary.pay_multiplier_bp,
                "cnt": summary.verified_visits_count,
                "paused": summary.dispatch_paused_cert_expiry,
                "forf": summary.off_platform_forfeited,
            },
        )

    async def insert_upskilling_ledger_entry(
        self, session: AsyncSession, *, entry: UpskillingLedgerEntryDTO
    ) -> None:
        await set_tenant_context(session, entry.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO upskilling_credit_ledger (
                    id, tenant_id, practitioner_id, entry_kind, amount_paise,
                    training_partner_id, reference_id, note
                ) VALUES (:id, :tid, :pid, :kind, :amt, :tpid, :ref, :note)
                """
            ),
            {
                "id": str(entry.id),
                "tid": str(entry.tenant_id),
                "pid": str(entry.practitioner_id),
                "kind": entry.entry_kind.value,
                "amt": entry.amount_paise,
                "tpid": str(entry.training_partner_id) if entry.training_partner_id else None,
                "ref": entry.reference_id,
                "note": entry.note,
            },
        )

    # ── PG16 SELECT Read-Throughs (Restart Survival) ─────────────────────────

    async def get_home_audit(
        self, session: AsyncSession, *, tenant_id: UUID, audit_id: UUID
    ) -> HomeSafetyAuditDTO | None:
        from app.modules.billing.schemas import format_inr
        from app.modules.seva.home_audit import HazardSeverity, HssatDomain, SteadiRiskBand
        from app.modules.seva.phase2_service import HomeAuditHazardDTO

        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                "SELECT id, tenant_id, household_id, patient_id, auditor_user_id, "
                "audit_fee_paise, steadi_answers, steadi_score, steadi_risk_band, "
                "hssat_domain_scores, safety_score, red_hazard_count, amber_hazard_count, "
                "green_domain_count, completed_at "
                "FROM home_safety_audits WHERE tenant_id = :tid AND id = :aid"
            ),
            {"tid": str(tenant_id), "aid": str(audit_id)},
        )
        row = res.mappings().first()
        if row is None:
            return None

        hz_res = await session.execute(
            text(
                "SELECT id, audit_id, domain, room_label, severity, hazard_code, "
                "summary, recommended_fix, estimated_cost_paise, requires_wall_anchor "
                "FROM home_audit_hazards WHERE tenant_id = :tid AND audit_id = :aid"
            ),
            {"tid": str(tenant_id), "aid": str(audit_id)},
        )
        hazards = tuple(
            HomeAuditHazardDTO(
                id=UUID(str(h["id"])),
                audit_id=UUID(str(h["audit_id"])),
                domain=HssatDomain(str(h["domain"])),
                room_label=str(h["room_label"]),
                severity=HazardSeverity(str(h["severity"])),
                hazard_code=str(h["hazard_code"]),
                summary=str(h["summary"]),
                recommended_fix=str(h["recommended_fix"]),
                estimated_cost_paise=int(h["estimated_cost_paise"]),
                requires_wall_anchor=bool(h["requires_wall_anchor"]),
            )
            for h in hz_res.mappings().all()
        )
        ph_res = await session.execute(
            text(
                "SELECT id, audit_id, hazard_id, domain, label, storage_key, "
                "content_type, byte_size, sha256_hex, uploaded_by, created_at "
                "FROM home_audit_photos WHERE tenant_id = :tid AND audit_id = :aid"
            ),
            {"tid": str(tenant_id), "aid": str(audit_id)},
        )
        photos = tuple(
            HomeAuditPhotoDTO(
                id=UUID(str(p["id"])),
                audit_id=UUID(str(p["audit_id"])),
                hazard_id=UUID(str(p["hazard_id"])) if p["hazard_id"] else None,
                domain=str(p["domain"]),
                label=str(p["label"]),
                storage_key=str(p["storage_key"]),
                content_type=str(p["content_type"]),
                byte_size=int(p["byte_size"]),
                sha256_hex=str(p["sha256_hex"]),
                uploaded_by=UUID(str(p["uploaded_by"])),
                created_at=p["created_at"],
            )
            for p in ph_res.mappings().all()
        )
        cr_res = await session.execute(
            text(
                "SELECT subscription_id FROM home_audit_retainer_credits "
                "WHERE tenant_id = :tid AND audit_id = :aid LIMIT 1"
            ),
            {"tid": str(tenant_id), "aid": str(audit_id)},
        )
        cr_sub = cr_res.scalar_one_or_none()
        steadi_ans = row["steadi_answers"]
        hssat_sc = row["hssat_domain_scores"]
        return HomeSafetyAuditDTO(
            id=UUID(str(row["id"])),
            tenant_id=UUID(str(row["tenant_id"])),
            household_id=UUID(str(row["household_id"])),
            patient_id=UUID(str(row["patient_id"])) if row["patient_id"] else None,
            auditor_user_id=UUID(str(row["auditor_user_id"])),
            audit_fee_paise=int(row["audit_fee_paise"]),
            audit_fee_inr=format_inr(int(row["audit_fee_paise"])),
            steadi_answers=dict(steadi_ans)
            if isinstance(steadi_ans, dict)
            else json.loads(steadi_ans),
            steadi_score=int(row["steadi_score"]),
            steadi_risk_band=SteadiRiskBand(str(row["steadi_risk_band"])),
            hssat_domain_scores=dict(hssat_sc)
            if isinstance(hssat_sc, dict)
            else json.loads(hssat_sc),
            safety_score=int(row["safety_score"]),
            red_hazard_count=int(row["red_hazard_count"]),
            amber_hazard_count=int(row["amber_hazard_count"]),
            green_domain_count=int(row["green_domain_count"]),
            hazards=hazards,
            photos=photos,
            retainer_credit_applied=cr_sub is not None,
            retainer_credit_subscription_id=UUID(str(cr_sub)) if cr_sub is not None else None,
            completed_at=row["completed_at"],
        )

    async def list_home_audits(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        limit: int = 200,
        offset: int = 0,
    ) -> list[HomeSafetyAuditDTO]:
        from app.modules.billing.schemas import format_inr
        from app.modules.seva.home_audit import HazardSeverity, HssatDomain, SteadiRiskBand
        from app.modules.seva.phase2_service import HomeAuditHazardDTO

        await set_tenant_context(session, tenant_id)
        safe_limit = max(1, min(limit, 200))
        safe_offset = max(0, offset)
        res = await session.execute(
            text(
                "SELECT id, tenant_id, household_id, patient_id, auditor_user_id, "
                "audit_fee_paise, steadi_answers, steadi_score, steadi_risk_band, "
                "hssat_domain_scores, safety_score, red_hazard_count, amber_hazard_count, "
                "green_domain_count, completed_at "
                "FROM home_safety_audits WHERE tenant_id = :tid "
                "ORDER BY CASE WHEN steadi_risk_band = 'HIGH_FALL_RISK' THEN 0 ELSE 1 END, "
                "red_hazard_count DESC, created_at DESC "
                "LIMIT :lim OFFSET :off"
            ),
            {"tid": str(tenant_id), "lim": safe_limit, "off": safe_offset},
        )
        audit_rows = res.mappings().all()
        if not audit_rows:
            return []

        audit_ids = [str(r["id"]) for r in audit_rows]
        hz_res = await session.execute(
            text(
                "SELECT id, audit_id, domain, room_label, severity, hazard_code, "
                "summary, recommended_fix, estimated_cost_paise, requires_wall_anchor "
                "FROM home_audit_hazards "
                "WHERE tenant_id = :tid AND audit_id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"tid": str(tenant_id), "ids": audit_ids},
        )
        hazards_by_audit: dict[str, list[HomeAuditHazardDTO]] = {}
        for h in hz_res.mappings().all():
            aid_str = str(h["audit_id"])
            hazards_by_audit.setdefault(aid_str, []).append(
                HomeAuditHazardDTO(
                    id=UUID(str(h["id"])),
                    audit_id=UUID(aid_str),
                    domain=HssatDomain(str(h["domain"])),
                    room_label=str(h["room_label"]),
                    severity=HazardSeverity(str(h["severity"])),
                    hazard_code=str(h["hazard_code"]),
                    summary=str(h["summary"]),
                    recommended_fix=str(h["recommended_fix"]),
                    estimated_cost_paise=int(h["estimated_cost_paise"]),
                    requires_wall_anchor=bool(h["requires_wall_anchor"]),
                )
            )

        ph_res = await session.execute(
            text(
                "SELECT id, audit_id, hazard_id, domain, label, storage_key, "
                "content_type, byte_size, sha256_hex, uploaded_by, created_at "
                "FROM home_audit_photos "
                "WHERE tenant_id = :tid AND audit_id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"tid": str(tenant_id), "ids": audit_ids},
        )
        photos_by_audit: dict[str, list[HomeAuditPhotoDTO]] = {}
        for p in ph_res.mappings().all():
            aid_str = str(p["audit_id"])
            photos_by_audit.setdefault(aid_str, []).append(
                HomeAuditPhotoDTO(
                    id=UUID(str(p["id"])),
                    audit_id=UUID(aid_str),
                    hazard_id=UUID(str(p["hazard_id"])) if p["hazard_id"] else None,
                    domain=str(p["domain"]),
                    label=str(p["label"]),
                    storage_key=str(p["storage_key"]),
                    content_type=str(p["content_type"]),
                    byte_size=int(p["byte_size"]),
                    sha256_hex=str(p["sha256_hex"]),
                    uploaded_by=UUID(str(p["uploaded_by"])),
                    created_at=p["created_at"],
                )
            )

        cr_res = await session.execute(
            text(
                "SELECT audit_id, subscription_id FROM home_audit_retainer_credits "
                "WHERE tenant_id = :tid AND audit_id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"tid": str(tenant_id), "ids": audit_ids},
        )
        credit_by_audit: dict[str, UUID] = {
            str(c["audit_id"]): UUID(str(c["subscription_id"])) for c in cr_res.mappings().all()
        }

        out: list[HomeSafetyAuditDTO] = []
        for row in audit_rows:
            aid_str = str(row["id"])
            steadi_ans = row["steadi_answers"]
            hssat_sc = row["hssat_domain_scores"]
            cr_sub = credit_by_audit.get(aid_str)
            out.append(
                HomeSafetyAuditDTO(
                    id=UUID(aid_str),
                    tenant_id=UUID(str(row["tenant_id"])),
                    household_id=UUID(str(row["household_id"])),
                    patient_id=UUID(str(row["patient_id"])) if row["patient_id"] else None,
                    auditor_user_id=UUID(str(row["auditor_user_id"])),
                    audit_fee_paise=int(row["audit_fee_paise"]),
                    audit_fee_inr=format_inr(int(row["audit_fee_paise"])),
                    steadi_answers=dict(steadi_ans)
                    if isinstance(steadi_ans, dict)
                    else json.loads(steadi_ans),
                    steadi_score=int(row["steadi_score"]),
                    steadi_risk_band=SteadiRiskBand(str(row["steadi_risk_band"])),
                    hssat_domain_scores=dict(hssat_sc)
                    if isinstance(hssat_sc, dict)
                    else json.loads(hssat_sc),
                    safety_score=int(row["safety_score"]),
                    red_hazard_count=int(row["red_hazard_count"]),
                    amber_hazard_count=int(row["amber_hazard_count"]),
                    green_domain_count=int(row["green_domain_count"]),
                    hazards=tuple(hazards_by_audit.get(aid_str, ())),
                    photos=tuple(photos_by_audit.get(aid_str, ())),
                    retainer_credit_applied=cr_sub is not None,
                    retainer_credit_subscription_id=cr_sub,
                    completed_at=row["completed_at"],
                )
            )
        return out

    async def get_retrofit_order(
        self, session: AsyncSession, *, tenant_id: UUID, order_id: UUID
    ) -> RetrofitOrderDTO | None:
        from app.modules.billing.schemas import format_inr
        from app.modules.seva.retrofit import (
            RetrofitLineItem,
            RetrofitPackCode,
            RetrofitProofKind,
            RetrofitStatus,
        )

        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                "SELECT id, tenant_id, audit_id, household_id, pack_code, status, "
                "contains_wall_mounted_rails, line_items, subtotal_paise, gst_paise, "
                "total_paise, partner_vendor_name, payment_ref, approved_at, "
                "dispatched_at, completed_at, created_at "
                "FROM retrofit_orders WHERE tenant_id = :tid AND id = :oid"
            ),
            {"tid": str(tenant_id), "oid": str(order_id)},
        )
        row = res.mappings().first()
        if row is None:
            return None
        ph_res = await session.execute(
            text(
                "SELECT id, retrofit_order_id, proof_kind, storage_key, content_type, "
                "byte_size, sha256_hex, caption, uploaded_by, created_at "
                "FROM retrofit_proof_photos WHERE tenant_id = :tid AND retrofit_order_id = :oid"
            ),
            {"tid": str(tenant_id), "oid": str(order_id)},
        )
        proofs = tuple(
            RetrofitProofPhotoDTO(
                id=UUID(str(p["id"])),
                retrofit_order_id=UUID(str(p["retrofit_order_id"])),
                proof_kind=RetrofitProofKind(str(p["proof_kind"])),
                storage_key=str(p["storage_key"]),
                content_type=str(p["content_type"]),
                byte_size=int(p["byte_size"]),
                sha256_hex=str(p["sha256_hex"]),
                caption=str(p["caption"]),
                uploaded_by=UUID(str(p["uploaded_by"])),
                created_at=p["created_at"],
            )
            for p in ph_res.mappings().all()
        )
        raw_items = row["line_items"]
        parsed_items = raw_items if isinstance(raw_items, list) else json.loads(raw_items)
        line_items = tuple(
            RetrofitLineItem(
                item_code=str(i["item_code"]),
                label=str(i["label"]),
                qty=int(i["qty"]),
                unit_paise=int(i["unit_paise"]),
                total_paise=int(i["total_paise"]),
                requires_wall_anchor=bool(i["requires_wall_anchor"]),
            )
            for i in parsed_items
        )
        return RetrofitOrderDTO(
            id=UUID(str(row["id"])),
            tenant_id=UUID(str(row["tenant_id"])),
            audit_id=UUID(str(row["audit_id"])),
            household_id=UUID(str(row["household_id"])),
            pack_code=RetrofitPackCode(str(row["pack_code"])),
            status=RetrofitStatus(str(row["status"])),
            contains_wall_mounted_rails=bool(row["contains_wall_mounted_rails"]),
            line_items=line_items,
            subtotal_paise=int(row["subtotal_paise"]),
            gst_paise=int(row["gst_paise"]),
            total_paise=int(row["total_paise"]),
            total_inr=format_inr(int(row["total_paise"])),
            partner_vendor_name=str(row["partner_vendor_name"])
            if row["partner_vendor_name"]
            else None,
            payment_ref=str(row["payment_ref"]) if row["payment_ref"] else None,
            proof_photos=proofs,
            approved_at=row["approved_at"],
            dispatched_at=row["dispatched_at"],
            completed_at=row["completed_at"],
            created_at=row["created_at"],
        )

    async def list_retrofit_orders(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        limit: int = 200,
        offset: int = 0,
    ) -> list[RetrofitOrderDTO]:
        from app.modules.billing.schemas import format_inr
        from app.modules.seva.retrofit import (
            RetrofitLineItem,
            RetrofitPackCode,
            RetrofitProofKind,
            RetrofitStatus,
        )

        await set_tenant_context(session, tenant_id)
        safe_limit = max(1, min(limit, 200))
        safe_offset = max(0, offset)
        res = await session.execute(
            text(
                "SELECT id, tenant_id, audit_id, household_id, pack_code, status, "
                "contains_wall_mounted_rails, line_items, subtotal_paise, gst_paise, "
                "total_paise, partner_vendor_name, payment_ref, approved_at, "
                "dispatched_at, completed_at, created_at "
                "FROM retrofit_orders WHERE tenant_id = :tid "
                "ORDER BY created_at DESC LIMIT :lim OFFSET :off"
            ),
            {"tid": str(tenant_id), "lim": safe_limit, "off": safe_offset},
        )
        order_rows = res.mappings().all()
        if not order_rows:
            return []

        order_ids = [str(r["id"]) for r in order_rows]
        ph_res = await session.execute(
            text(
                "SELECT id, retrofit_order_id, proof_kind, storage_key, content_type, "
                "byte_size, sha256_hex, caption, uploaded_by, created_at "
                "FROM retrofit_proof_photos "
                "WHERE tenant_id = :tid AND retrofit_order_id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"tid": str(tenant_id), "ids": order_ids},
        )
        proofs_by_order: dict[str, list[RetrofitProofPhotoDTO]] = {}
        for p in ph_res.mappings().all():
            oid_str = str(p["retrofit_order_id"])
            proofs_by_order.setdefault(oid_str, []).append(
                RetrofitProofPhotoDTO(
                    id=UUID(str(p["id"])),
                    retrofit_order_id=UUID(oid_str),
                    proof_kind=RetrofitProofKind(str(p["proof_kind"])),
                    storage_key=str(p["storage_key"]),
                    content_type=str(p["content_type"]),
                    byte_size=int(p["byte_size"]),
                    sha256_hex=str(p["sha256_hex"]),
                    caption=str(p["caption"]),
                    uploaded_by=UUID(str(p["uploaded_by"])),
                    created_at=p["created_at"],
                )
            )

        out: list[RetrofitOrderDTO] = []
        for row in order_rows:
            oid_str = str(row["id"])
            raw_items = row["line_items"]
            parsed_items = raw_items if isinstance(raw_items, list) else json.loads(raw_items)
            line_items = tuple(
                RetrofitLineItem(
                    item_code=str(i["item_code"]),
                    label=str(i["label"]),
                    qty=int(i["qty"]),
                    unit_paise=int(i["unit_paise"]),
                    total_paise=int(i["total_paise"]),
                    requires_wall_anchor=bool(i["requires_wall_anchor"]),
                )
                for i in parsed_items
            )
            out.append(
                RetrofitOrderDTO(
                    id=UUID(oid_str),
                    tenant_id=UUID(str(row["tenant_id"])),
                    audit_id=UUID(str(row["audit_id"])),
                    household_id=UUID(str(row["household_id"])),
                    pack_code=RetrofitPackCode(str(row["pack_code"])),
                    status=RetrofitStatus(str(row["status"])),
                    contains_wall_mounted_rails=bool(row["contains_wall_mounted_rails"]),
                    line_items=line_items,
                    subtotal_paise=int(row["subtotal_paise"]),
                    gst_paise=int(row["gst_paise"]),
                    total_paise=int(row["total_paise"]),
                    total_inr=format_inr(int(row["total_paise"])),
                    partner_vendor_name=str(row["partner_vendor_name"])
                    if row["partner_vendor_name"]
                    else None,
                    payment_ref=str(row["payment_ref"]) if row["payment_ref"] else None,
                    proof_photos=tuple(proofs_by_order.get(oid_str, ())),
                    approved_at=row["approved_at"],
                    dispatched_at=row["dispatched_at"],
                    completed_at=row["completed_at"],
                    created_at=row["created_at"],
                )
            )
        return out

    async def list_career_exception_practitioner_ids(
        self, session: AsyncSession, *, tenant_id: UUID, horizon: object
    ) -> list[UUID]:
        """Return practitioner IDs with expired/expiring certs or off-platform forfeitures."""
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                """
                SELECT DISTINCT practitioner_id FROM (
                    SELECT practitioner_id FROM caregiver_certifications
                    WHERE tenant_id = :tid AND expires_at <= :horizon
                    UNION
                    SELECT practitioner_id FROM upskilling_credit_ledger
                    WHERE tenant_id = :tid AND entry_kind = 'OFF_PLATFORM_FORFEITURE'
                    UNION
                    SELECT practitioner_id FROM caregiver_career_profiles
                    WHERE tenant_id = :tid
                      AND (dispatch_paused_cert_expiry = TRUE OR off_platform_forfeited = TRUE)
                ) exc
                ORDER BY practitioner_id ASC
                LIMIT 200
                """
            ),
            {"tid": str(tenant_id), "horizon": horizon},
        )
        return [UUID(str(pid)) for pid in res.scalars().all()]

    async def list_training_partners(
        self, session: AsyncSession, *, tenant_id: UUID
    ) -> list[TrainingPartnerDTO]:
        from app.modules.seva.career_ladder import AccreditationBody

        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                "SELECT id, tenant_id, partner_name, accreditation_body, "
                "accreditation_code, city, active FROM training_partners "
                "WHERE tenant_id = :tid ORDER BY partner_name ASC"
            ),
            {"tid": str(tenant_id)},
        )
        return [
            TrainingPartnerDTO(
                id=UUID(str(r["id"])),
                tenant_id=UUID(str(r["tenant_id"])),
                partner_name=str(r["partner_name"]),
                accreditation_body=AccreditationBody(str(r["accreditation_body"])),
                accreditation_code=str(r["accreditation_code"]),
                city=str(r["city"]),
                active=bool(r["active"]),
            )
            for r in res.mappings().all()
        ]

    async def load_practitioner_career_state(
        self, session: AsyncSession, *, tenant_id: UUID, practitioner_id: UUID
    ) -> tuple[list[CaregiverCertDTO], list[UpskillingLedgerEntryDTO], int, bool]:
        from app.modules.seva.career_ladder import CreditEntryKind, SopModuleCode

        await set_tenant_context(session, tenant_id)
        c_res = await session.execute(
            text(
                "SELECT id, tenant_id, practitioner_id, training_partner_id, module_code, "
                "certificate_number, issued_at, expires_at, verified "
                "FROM caregiver_certifications WHERE tenant_id = :tid AND practitioner_id = :pid"
            ),
            {"tid": str(tenant_id), "pid": str(practitioner_id)},
        )
        certs = [
            CaregiverCertDTO(
                id=UUID(str(r["id"])),
                tenant_id=UUID(str(r["tenant_id"])),
                practitioner_id=UUID(str(r["practitioner_id"])),
                training_partner_id=UUID(str(r["training_partner_id"])),
                module_code=SopModuleCode(str(r["module_code"])),
                certificate_number=str(r["certificate_number"]),
                issued_at=r["issued_at"],
                expires_at=r["expires_at"],
                verified=bool(r["verified"]),
            )
            for r in c_res.mappings().all()
        ]
        l_res = await session.execute(
            text(
                "SELECT id, tenant_id, practitioner_id, entry_kind, amount_paise, "
                "training_partner_id, reference_id, note, created_at "
                "FROM upskilling_credit_ledger WHERE tenant_id = :tid AND practitioner_id = :pid "
                "ORDER BY created_at ASC"
            ),
            {"tid": str(tenant_id), "pid": str(practitioner_id)},
        )
        ledger = [
            UpskillingLedgerEntryDTO(
                id=UUID(str(r["id"])),
                tenant_id=UUID(str(r["tenant_id"])),
                practitioner_id=UUID(str(r["practitioner_id"])),
                entry_kind=CreditEntryKind(str(r["entry_kind"])),
                amount_paise=int(r["amount_paise"]),
                training_partner_id=UUID(str(r["training_partner_id"]))
                if r["training_partner_id"]
                else None,
                reference_id=str(r["reference_id"]),
                note=str(r["note"]),
                created_at=r["created_at"],
            )
            for r in l_res.mappings().all()
        ]
        p_res = await session.execute(
            text(
                "SELECT verified_visits_count, off_platform_forfeited "
                "FROM caregiver_career_profiles WHERE tenant_id = :tid AND practitioner_id = :pid"
            ),
            {"tid": str(tenant_id), "pid": str(practitioner_id)},
        )
        prow = p_res.mappings().first()
        visits = (
            int(prow["verified_visits_count"])
            if prow
            else sum(1 for e in ledger if e.entry_kind == CreditEntryKind.VISIT_ACCRUAL)
        )
        forfeited = (
            bool(prow["off_platform_forfeited"])
            if prow
            else any(e.entry_kind == CreditEntryKind.OFF_PLATFORM_FORFEITURE for e in ledger)
        )
        return certs, ledger, visits, forfeited
