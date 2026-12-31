"""PostgreSQL 16 AsyncSession repository for ShravnCare billing & NMC dual ledgers."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_tenant_context
from app.modules.billing.gig_ledger import GigServiceFeeEntryDTO
from app.modules.billing.gst import GstTaxInvoiceDTO
from app.modules.billing.partner_ledger import PartnerAttributionDTO
from app.modules.billing.schemas import LedgerEntryDTO


class BillingRepository:
    """Parameterized SQLAlchemy 2 AsyncSession repository enforcing PG16 FORCE RLS."""

    async def insert_ledger_entries(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        entries: tuple[LedgerEntryDTO, ...],
    ) -> None:
        await set_tenant_context(session, tenant_id)
        for e in entries:
            await session.execute(
                text(
                    "INSERT INTO ledger_entries "
                    "(id, journal_id, tenant_id, account_kind, party_id, debit_paise, "
                    "credit_paise, source_type, source_id, created_at) "
                    "VALUES (:id, :jid, :tid, :acc, :pid, :dr, :cr, :stype, :sid, :cat)"
                ),
                {
                    "id": e.id,
                    "jid": e.journal_id,
                    "tid": e.tenant_id,
                    "acc": e.account.value,
                    "pid": e.party_id,
                    "dr": e.debit_paise,
                    "cr": e.credit_paise,
                    "stype": e.source_type,
                    "sid": e.source_id,
                    "cat": e.created_at,
                },
            )

    async def insert_gst_invoice(self, session: AsyncSession, *, inv: GstTaxInvoiceDTO) -> None:
        await set_tenant_context(session, inv.tenant_id)
        await session.execute(
            text(
                "INSERT INTO gst_invoices "
                "(id, tenant_id, gst_invoice_number, supplier_gstin, recipient_gstin, "
                "sac_code, taxable_paise, cgst_bp, sgst_bp, igst_bp, "
                "cgst_paise, sgst_paise, igst_paise, total_paise, issued_at) "
                "VALUES (:id, :tid, :num, :sgst, :rgst, :sac, :tax, :cbp, :sbp, :ibp, "
                ":cp, :sp, :ip, :tot, :iat)"
            ),
            {
                "id": inv.invoice_id,
                "tid": inv.tenant_id,
                "num": inv.gst_invoice_number,
                "sgst": inv.supplier_gstin,
                "rgst": inv.recipient_gstin,
                "sac": inv.sac_code,
                "tax": inv.taxable_paise,
                "cbp": inv.cgst_bp,
                "sbp": inv.sgst_bp,
                "ibp": inv.igst_bp,
                "cp": inv.cgst_paise,
                "sp": inv.sgst_paise,
                "ip": inv.igst_paise,
                "tot": inv.total_paise,
                "iat": inv.issued_at,
            },
        )

    async def insert_gig_service_fee(
        self, session: AsyncSession, *, entry: GigServiceFeeEntryDTO
    ) -> None:
        await set_tenant_context(session, entry.tenant_id)
        await session.execute(
            text(
                "INSERT INTO gig_service_fee_entries "
                "(id, tenant_id, practitioner_id, practitioner_role, work_type, "
                "clinical_artifact_id, clinical_artifact_type, biowaste_proof_verified, "
                "gross_fee_paise, tds_sec_194j_bp, tds_paise, gst_bp, gst_paise, "
                "net_payable_paise, practitioner_gstin, t0_payout_eligible, recorded_at) "
                "VALUES (:id, :tid, :pid, :role, :wt, :aid, :atype, :bmw, :gross, "
                ":tbp, :tds, :gbp, :gst, :net, :gstin, :t0, :rat)"
            ),
            {
                "id": entry.id,
                "tid": entry.tenant_id,
                "pid": entry.practitioner_id,
                "role": entry.practitioner_role.value,
                "wt": entry.work_type.value,
                "aid": entry.clinical_artifact_id,
                "atype": entry.clinical_artifact_type,
                "bmw": entry.biowaste_proof_verified,
                "gross": entry.gross_fee_paise,
                "tbp": entry.tds_sec_194j_bp,
                "tds": entry.tds_paise,
                "gbp": entry.gst_bp,
                "gst": entry.gst_paise,
                "net": entry.net_payable_paise,
                "gstin": entry.practitioner_gstin,
                "t0": entry.t0_payout_eligible,
                "rat": entry.recorded_at,
            },
        )

    async def upsert_partner_attribution(
        self, session: AsyncSession, *, rec: PartnerAttributionDTO
    ) -> None:
        await set_tenant_context(session, rec.tenant_id)
        await session.execute(
            text(
                "INSERT INTO b2b_partner_attributions "
                "(id, tenant_id, channel, partner_org_name, partner_gstin, household_id, "
                "month1_collected_paise, payout_eligible, payout_paise, paid_retention_days, "
                "status, created_at, released_at) "
                "VALUES (:id, :tid, :ch, :org, :gstin, :hid, :m1, :elig, :pay, :days, "
                ":st, :cat, :rat) "
                "ON CONFLICT (id) DO UPDATE SET "
                "paid_retention_days = EXCLUDED.paid_retention_days, "
                "status = EXCLUDED.status, released_at = EXCLUDED.released_at"
            ),
            {
                "id": rec.id,
                "tid": rec.tenant_id,
                "ch": rec.channel.value,
                "org": rec.partner_org_name,
                "gstin": rec.partner_gstin,
                "hid": rec.household_id,
                "m1": rec.month1_collected_paise,
                "elig": rec.payout_eligible,
                "pay": rec.payout_paise,
                "days": rec.paid_retention_days,
                "st": rec.status.value,
                "cat": rec.created_at,
                "rat": rec.released_at,
            },
        )

    async def list_gig_service_fees(
        self, session: AsyncSession, *, tenant_id: UUID
    ) -> list[GigServiceFeeEntryDTO]:
        from app.modules.billing.gig_ledger import GigRole, GigWorkType

        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                "SELECT id, tenant_id, practitioner_id, practitioner_role, work_type, "
                "clinical_artifact_id, clinical_artifact_type, biowaste_proof_verified, "
                "gross_fee_paise, tds_sec_194j_bp, tds_paise, gst_bp, gst_paise, "
                "net_payable_paise, practitioner_gstin, t0_payout_eligible, recorded_at "
                "FROM gig_service_fee_entries WHERE tenant_id = :tid "
                "ORDER BY recorded_at DESC LIMIT 200"
            ),
            {"tid": str(tenant_id)},
        )
        return [
            GigServiceFeeEntryDTO(
                id=UUID(str(r["id"])),
                tenant_id=UUID(str(r["tenant_id"])),
                practitioner_id=UUID(str(r["practitioner_id"])),
                practitioner_role=GigRole(str(r["practitioner_role"])),
                work_type=GigWorkType(str(r["work_type"])),
                clinical_artifact_id=UUID(str(r["clinical_artifact_id"])),
                clinical_artifact_type=str(r["clinical_artifact_type"]),
                biowaste_proof_verified=bool(r["biowaste_proof_verified"]),
                gross_fee_paise=int(r["gross_fee_paise"]),
                tds_sec_194j_bp=int(r["tds_sec_194j_bp"]),
                tds_paise=int(r["tds_paise"]),
                gst_bp=int(r["gst_bp"]),
                gst_paise=int(r["gst_paise"]),
                net_payable_paise=int(r["net_payable_paise"]),
                practitioner_gstin=str(r["practitioner_gstin"])
                if r["practitioner_gstin"]
                else None,
                t0_payout_eligible=bool(r["t0_payout_eligible"]),
                recorded_at=r["recorded_at"],
            )
            for r in res.mappings().all()
        ]

    async def list_partner_attributions(
        self, session: AsyncSession, *, tenant_id: UUID
    ) -> list[PartnerAttributionDTO]:
        from app.modules.billing.partner_ledger import AttributionChannel, PartnerPayoutStatus

        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                "SELECT id, tenant_id, channel, partner_org_name, partner_gstin, household_id, "
                "month1_collected_paise, payout_eligible, payout_paise, paid_retention_days, "
                "status, created_at, released_at "
                "FROM b2b_partner_attributions WHERE tenant_id = :tid "
                "ORDER BY created_at DESC LIMIT 200"
            ),
            {"tid": str(tenant_id)},
        )
        return [
            PartnerAttributionDTO(
                id=UUID(str(r["id"])),
                tenant_id=UUID(str(r["tenant_id"])),
                channel=AttributionChannel(str(r["channel"])),
                partner_org_name=str(r["partner_org_name"]),
                partner_gstin=str(r["partner_gstin"]) if r["partner_gstin"] else None,
                household_id=UUID(str(r["household_id"])),
                month1_collected_paise=int(r["month1_collected_paise"]),
                payout_eligible=bool(r["payout_eligible"]),
                payout_paise=int(r["payout_paise"]),
                paid_retention_days=int(r["paid_retention_days"]),
                status=PartnerPayoutStatus(str(r["status"])),
                created_at=r["created_at"],
                released_at=r["released_at"],
            )
            for r in res.mappings().all()
        ]

    async def get_partner_attribution(
        self, session: AsyncSession, *, tenant_id: UUID, attribution_id: UUID
    ) -> PartnerAttributionDTO | None:
        items = await self.list_partner_attributions(session, tenant_id=tenant_id)
        for item in items:
            if item.id == attribution_id:
                return item
        return None

    async def next_gst_invoice_seq(self, session: AsyncSession) -> int:
        res = await session.execute(text("SELECT nextval('gst_invoice_seq')"))
        val = res.scalar_one()
        return int(val)

    async def record_webhook_event_if_new(
        self, session: AsyncSession, *, tenant_id: UUID, event_id: str, event_type: str
    ) -> bool:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                "INSERT INTO idempotency_keys (key, route, status_code, tenant_id, response_body) "
                "VALUES (:key, :route, 200, :tid, CAST(:body AS jsonb)) "
                "ON CONFLICT (key) DO NOTHING RETURNING key"
            ),
            {
                "key": f"rzp_wh:{event_id}",
                "route": f"webhook:{event_type}",
                "tid": str(tenant_id),
                "body": '{"accepted":true}',
            },
        )
        return res.scalar_one_or_none() is not None


BillingRepo = BillingRepository
