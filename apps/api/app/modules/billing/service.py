"""ShravnCare Billing Service orchestrating Double-Entry Ledger, GST & NMC Dual Ledgers."""

from __future__ import annotations

from uuid import UUID

from app.modules.billing.gig_ledger import FreelancerGigLedgerService
from app.modules.billing.gst import GstInvoiceService, GstTaxInvoiceDTO
from app.modules.billing.ledger import DoubleEntryLedger
from app.modules.billing.partner_ledger import B2BPartnerAttributionLedgerService
from app.modules.billing.razorpay_client import RazorpayClient
from app.modules.billing.schemas import BillingModuleStatus
from app.modules.billing.webhooks import WebhookProcessor
from app.modules.core.schemas import AuditSink


class BillingService:
    """Facade for ShravnCare billing, GST invoicing, and NMC-compliant dual ledgers."""

    def __init__(
        self,
        *,
        ledger: DoubleEntryLedger,
        razorpay_client: RazorpayClient,
        webhook_processor: WebhookProcessor,
        gst_invoice_service: GstInvoiceService | None = None,
        gig_ledger: FreelancerGigLedgerService | None = None,
        partner_ledger: B2BPartnerAttributionLedgerService | None = None,
        audit_sink: AuditSink | None = None,
    ) -> None:
        self.ledger = ledger
        self.razorpay = razorpay_client
        self.webhooks = webhook_processor
        self.gst = gst_invoice_service or GstInvoiceService()
        self.gig_ledger = gig_ledger or FreelancerGigLedgerService()
        self.partner_ledger = partner_ledger or B2BPartnerAttributionLedgerService()
        self.audit_sink = audit_sink

    def status(self) -> BillingModuleStatus:
        return BillingModuleStatus(implemented=True)

    def get_gst_invoice(self, invoice_id: UUID, *, tenant_id: UUID) -> GstTaxInvoiceDTO:
        return self.gst.get_invoice(invoice_id, tenant_id=tenant_id)
