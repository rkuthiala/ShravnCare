"""Pure integer-paise Indian GST tax-invoice engine (ADR-002 — zero floats/Decimals)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.modules.billing.schemas import format_inr


@dataclass(frozen=True, slots=True)
class GstTaxInvoiceDTO:
    invoice_id: UUID
    tenant_id: UUID
    gst_invoice_number: str
    supplier_gstin: str
    recipient_gstin: str | None
    sac_code: str
    taxable_paise: int
    taxable_display: str
    cgst_bp: int
    sgst_bp: int
    igst_bp: int
    cgst_paise: int
    cgst_display: str
    sgst_paise: int
    sgst_display: str
    igst_paise: int
    igst_display: str
    total_paise: int
    total_display: str
    issued_at: datetime


def resolve_gst_split_bp(
    *,
    supplier_gstin: str,
    recipient_gstin: str | None,
    total_gst_bp: int = 1800,
) -> tuple[int, int, int]:
    """Auto-split GST into intra-state (CGST+SGST) vs inter-state (IGST) by GSTIN state code."""
    if not recipient_gstin or len(recipient_gstin.strip()) < 2 or len(supplier_gstin.strip()) < 2:
        half = total_gst_bp // 2
        return (half, total_gst_bp - half, 0)
    sup_state = supplier_gstin.strip()[:2]
    rec_state = recipient_gstin.strip()[:2]
    if sup_state == rec_state:
        half = total_gst_bp // 2
        return (half, total_gst_bp - half, 0)
    return (0, 0, total_gst_bp)


def calculate_gst_paise(
    *,
    taxable_paise: int,
    cgst_bp: int = 0,
    sgst_bp: int = 0,
    igst_bp: int = 0,
) -> tuple[int, int, int, int]:
    """Compute exact integer-paise CGST/SGST/IGST using floor division only (ADR-002)."""
    if taxable_paise < 0:
        raise ValueError("taxable_paise must be >= 0")
    if any(bp < 0 or bp > 10_000 for bp in (cgst_bp, sgst_bp, igst_bp)):
        raise ValueError("GST basis points must be between 0 and 10000")
    if igst_bp > 0 and (cgst_bp > 0 or sgst_bp > 0):
        raise ValueError("Specify either IGST or CGST+SGST, not both")

    cgst_paise = (taxable_paise * cgst_bp) // 10_000
    sgst_paise = (taxable_paise * sgst_bp) // 10_000
    igst_paise = (taxable_paise * igst_bp) // 10_000
    total_paise = taxable_paise + cgst_paise + sgst_paise + igst_paise
    return cgst_paise, sgst_paise, igst_paise, total_paise


class GstInvoiceService:
    """Issues sequential GST-compliant tax invoices in exact integer paise."""

    def __init__(self, *, supplier_gstin: str = "04AAACA0000A1Z5") -> None:
        self._supplier_gstin = supplier_gstin
        self._seq = 0
        self._invoices: dict[UUID, GstTaxInvoiceDTO] = {}

    def issue_tax_invoice(
        self,
        *,
        tenant_id: UUID,
        taxable_paise: int,
        cgst_bp: int | None = None,
        sgst_bp: int | None = None,
        igst_bp: int | None = None,
        recipient_gstin: str | None = None,
        sac_code: str = "999312",
        invoice_id: UUID | None = None,
        seq_override: int | None = None,
        now: datetime | None = None,
    ) -> GstTaxInvoiceDTO:
        if cgst_bp is None and sgst_bp is None and igst_bp is None:
            r_cgst, r_sgst, r_igst = resolve_gst_split_bp(
                supplier_gstin=self._supplier_gstin,
                recipient_gstin=recipient_gstin,
            )
        else:
            r_cgst = cgst_bp or 0
            r_sgst = sgst_bp or 0
            r_igst = igst_bp or 0
        cgst_p, sgst_p, igst_p, total_p = calculate_gst_paise(
            taxable_paise=taxable_paise,
            cgst_bp=r_cgst,
            sgst_bp=r_sgst,
            igst_bp=r_igst,
        )
        if seq_override is not None:
            seq_val = seq_override
            self._seq = max(self._seq, seq_val)
        else:
            self._seq += 1
            seq_val = self._seq
        ts = now or datetime.now(tz=UTC)
        fy_start = ts.year if ts.month >= 4 else ts.year - 1
        inv_num = f"SC-FY{fy_start % 100:02d}{(fy_start + 1) % 100:02d}-{seq_val:06d}"
        inv = GstTaxInvoiceDTO(
            invoice_id=invoice_id or uuid4(),
            tenant_id=tenant_id,
            gst_invoice_number=inv_num,
            supplier_gstin=self._supplier_gstin,
            recipient_gstin=recipient_gstin.strip().upper() if recipient_gstin else None,
            sac_code=sac_code,
            taxable_paise=taxable_paise,
            taxable_display=format_inr(taxable_paise),
            cgst_bp=r_cgst,
            sgst_bp=r_sgst,
            igst_bp=r_igst,
            cgst_paise=cgst_p,
            cgst_display=format_inr(cgst_p),
            sgst_paise=sgst_p,
            sgst_display=format_inr(sgst_p),
            igst_paise=igst_p,
            igst_display=format_inr(igst_p),
            total_paise=total_p,
            total_display=format_inr(total_p),
            issued_at=ts,
        )
        self._invoices[inv.invoice_id] = inv
        return inv

    def get_invoice(self, invoice_id: UUID, *, tenant_id: UUID | None = None) -> GstTaxInvoiceDTO:
        return self.get_tax_invoice(invoice_id=invoice_id, tenant_id=tenant_id)

    def get_tax_invoice(
        self, *, invoice_id: UUID, tenant_id: UUID | None = None
    ) -> GstTaxInvoiceDTO:
        inv = self._invoices.get(invoice_id)
        if inv is None:
            raise KeyError(f"Tax invoice not found: {invoice_id}")
        if tenant_id is not None and inv.tenant_id != tenant_id:
            raise KeyError(f"Tax invoice not found for tenant: {invoice_id}")
        return inv

    def list_tenant_invoices(self, tenant_id: UUID) -> tuple[GstTaxInvoiceDTO, ...]:
        return tuple(i for i in self._invoices.values() if i.tenant_id == tenant_id)
