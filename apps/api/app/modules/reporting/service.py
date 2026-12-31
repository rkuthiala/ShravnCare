"""Pure ShravnCare Read-Only Reporting Service (ADR-001, ADR-009)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from uuid import UUID

from app.modules.billing.schemas import format_inr
from app.modules.billing.service import BillingService
from app.modules.seva.service import SevaService


@dataclass(frozen=True, slots=True)
class ReportingModuleStatus:
    module: str = "reporting"
    implemented: bool = True


@dataclass(frozen=True, slots=True)
class CareOpsSummaryDTO:
    tenant_id: UUID
    active_practitioners: int
    total_households: int
    active_subscriptions: int
    total_visits: int
    completed_visits: int
    emergency_escalations: int
    sla_breaches: int


@dataclass(frozen=True, slots=True)
class FinancialSummaryDTO:
    total_ledger_entries: int
    ledger_net_balance_paise: int
    gig_fee_entries_count: int
    gig_net_payable_paise: int
    gig_net_payable_display: str
    b2b_attributions_count: int
    b2b_released_payout_paise: int
    b2b_released_payout_display: str


class ReportingService:
    """Strictly read-only projections for ShravnCare operations & dual-ledger finance."""

    def __init__(
        self,
        *,
        seva_service: SevaService,
        billing_service: BillingService,
    ) -> None:
        self._seva = seva_service
        self._billing = billing_service

    def get_status(self) -> ReportingModuleStatus:
        return ReportingModuleStatus(module="reporting", implemented=True)

    def get_care_ops_summary(self, *, tenant_id: UUID) -> CareOpsSummaryDTO:
        pracs = [
            p
            for p in self._seva.onboarding._practitioners.values()
            if p.tenant_id == tenant_id and p.active
        ]
        households = [h for h in self._seva._households.values() if h.tenant_id == tenant_id]
        subs = [
            s
            for s in self._seva.subscriptions._subs.values()
            if s.tenant_id == tenant_id and s.status == "active"
        ]
        visits = [v for v in self._seva.visits._visits.values() if v.tenant_id == tenant_id]
        completed = [v for v in visits if v.status.value == "completed"]
        escs = self._seva.emergency.list_escalations(tenant_id=tenant_id)
        breaches = self._seva.emergency.list_sla_breaches(tenant_id=tenant_id)
        return CareOpsSummaryDTO(
            tenant_id=tenant_id,
            active_practitioners=len(pracs),
            total_households=len(households),
            active_subscriptions=len(subs),
            total_visits=len(visits),
            completed_visits=len(completed),
            emergency_escalations=len(escs),
            sla_breaches=len(breaches),
        )

    def get_financial_summary(self, *, tenant_id: UUID) -> FinancialSummaryDTO:
        entries = self._billing.ledger.all_entries()
        gig = self._billing.gig_ledger.list_entries(tenant_id=tenant_id)
        gig_net = sum(e.net_payable_paise for e in gig)
        b2b = self._billing.partner_ledger.list_attributions(tenant_id=tenant_id)
        b2b_rel = sum(r.payout_paise for r in b2b if r.status.value == "released")
        return FinancialSummaryDTO(
            total_ledger_entries=len(entries),
            ledger_net_balance_paise=self._billing.ledger.net_balance_paise(),
            gig_fee_entries_count=len(gig),
            gig_net_payable_paise=gig_net,
            gig_net_payable_display=format_inr(gig_net),
            b2b_attributions_count=len(b2b),
            b2b_released_payout_paise=b2b_rel,
            b2b_released_payout_display=format_inr(b2b_rel),
        )

    def export_statement_csv(self, *, tenant_id: UUID) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "entry_type",
                "entry_id",
                "work_or_channel",
                "amount_paise",
                "amount_display",
                "status",
            ]
        )
        for e in self._billing.gig_ledger.list_entries(tenant_id=tenant_id):
            writer.writerow(
                [
                    "gig_service_fee",
                    str(e.id),
                    e.work_type.value,
                    e.net_payable_paise,
                    e.net_payable_display,
                    "t0_eligible" if e.t0_payout_eligible else "pending",
                ]
            )
        for r in self._billing.partner_ledger.list_attributions(tenant_id=tenant_id):
            writer.writerow(
                [
                    "b2b_partner_attribution",
                    str(r.id),
                    r.channel.value,
                    r.payout_paise,
                    r.payout_display,
                    r.status.value,
                ]
            )
        return buf.getvalue()
