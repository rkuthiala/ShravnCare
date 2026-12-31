"""Idempotent daily Razorpay reconciliation job via PaymentGatewayPort (ADR-004, ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from uuid import UUID

from app.modules.core.schemas import AuditSink
from app.ports.payment import PaymentGatewayPort

RECONCILIATION_SYSTEM_ACTOR = UUID("00000000-0000-0000-0000-000000000002")


class DiscrepancyKind(StrEnum):
    MISSING_IN_GATEWAY = "missing_in_gateway"
    AMOUNT_MISMATCH = "amount_mismatch"
    STATUS_MISMATCH = "status_mismatch"
    GATEWAY_ERROR = "gateway_error"


@dataclass(frozen=True, slots=True)
class InternalPaymentExpectation:
    payment_id: UUID
    tenant_id: UUID
    provider_payment_id: str
    expected_amount_paise: int
    expected_status: str


@dataclass(frozen=True, slots=True)
class ReconciliationDiscrepancy:
    payment_id: UUID
    tenant_id: UUID
    provider_payment_id: str
    kind: DiscrepancyKind
    expected_amount_paise: int
    gateway_amount_paise: int | None
    expected_status: str
    gateway_status: str | None


@dataclass(frozen=True, slots=True)
class ReconciliationReport:
    run_date: date
    checked_count: int
    matched_count: int
    discrepancies: tuple[ReconciliationDiscrepancy, ...]
    duplicate_run: bool
    executed_at: datetime


class ReconciliationService:
    """Reconciles internal captured payments against PaymentGatewayPort without mutating ledger."""

    def __init__(
        self,
        *,
        payment_port: PaymentGatewayPort,
        audit_sink: AuditSink,
    ) -> None:
        self._payment = payment_port
        self._audit = audit_sink
        self._reports_by_date: dict[date, ReconciliationReport] = {}
        self._audited_keys: set[tuple[date, UUID]] = set()

    async def run_daily(
        self,
        *,
        run_date: date,
        expectations: tuple[InternalPaymentExpectation, ...],
        now: datetime | None = None,
    ) -> ReconciliationReport:
        """Idempotently reconcile payments for run_date; logs discrepancies to audit_logs only."""
        if run_date in self._reports_by_date:
            prev = self._reports_by_date[run_date]
            return ReconciliationReport(
                run_date=prev.run_date,
                checked_count=prev.checked_count,
                matched_count=prev.matched_count,
                discrepancies=prev.discrepancies,
                duplicate_run=True,
                executed_at=prev.executed_at,
            )

        discrepancies: list[ReconciliationDiscrepancy] = []
        matched = 0

        for item in expectations:
            if item.expected_amount_paise <= 0:
                raise ValueError("expected_amount_paise must be positive")
            try:
                gw = await self._payment.fetch_payment(item.provider_payment_id)
            except Exception:
                disc = ReconciliationDiscrepancy(
                    payment_id=item.payment_id,
                    tenant_id=item.tenant_id,
                    provider_payment_id=item.provider_payment_id,
                    kind=DiscrepancyKind.GATEWAY_ERROR,
                    expected_amount_paise=item.expected_amount_paise,
                    gateway_amount_paise=None,
                    expected_status=item.expected_status,
                    gateway_status=None,
                )
            else:
                if gw is None:
                    disc = ReconciliationDiscrepancy(
                        payment_id=item.payment_id,
                        tenant_id=item.tenant_id,
                        provider_payment_id=item.provider_payment_id,
                        kind=DiscrepancyKind.MISSING_IN_GATEWAY,
                        expected_amount_paise=item.expected_amount_paise,
                        gateway_amount_paise=None,
                        expected_status=item.expected_status,
                        gateway_status=None,
                    )
                elif gw.amount_paise != item.expected_amount_paise:
                    disc = ReconciliationDiscrepancy(
                        payment_id=item.payment_id,
                        tenant_id=item.tenant_id,
                        provider_payment_id=item.provider_payment_id,
                        kind=DiscrepancyKind.AMOUNT_MISMATCH,
                        expected_amount_paise=item.expected_amount_paise,
                        gateway_amount_paise=gw.amount_paise,
                        expected_status=item.expected_status,
                        gateway_status=gw.status,
                    )
                elif gw.status != item.expected_status:
                    disc = ReconciliationDiscrepancy(
                        payment_id=item.payment_id,
                        tenant_id=item.tenant_id,
                        provider_payment_id=item.provider_payment_id,
                        kind=DiscrepancyKind.STATUS_MISMATCH,
                        expected_amount_paise=item.expected_amount_paise,
                        gateway_amount_paise=gw.amount_paise,
                        expected_status=item.expected_status,
                        gateway_status=gw.status,
                    )
                else:
                    matched += 1
                    continue

            discrepancies.append(disc)
            audit_key = (run_date, item.payment_id)
            if audit_key not in self._audited_keys:
                self._audited_keys.add(audit_key)
                self._audit.record_audit(
                    tenant_id=item.tenant_id,
                    actor_user_id=RECONCILIATION_SYSTEM_ACTOR,
                    actor_role="system",
                    action="billing.reconciliation_discrepancy",
                    resource_type="payment",
                    resource_id=item.payment_id,
                    metadata={
                        "run_date": run_date.isoformat(),
                        "kind": disc.kind.value,
                        "provider_payment_id": disc.provider_payment_id,
                        "expected_amount_paise": disc.expected_amount_paise,
                        "gateway_amount_paise": disc.gateway_amount_paise,
                        "expected_status": disc.expected_status,
                        "gateway_status": disc.gateway_status,
                    },
                )

        report = ReconciliationReport(
            run_date=run_date,
            checked_count=len(expectations),
            matched_count=matched,
            discrepancies=tuple(discrepancies),
            duplicate_run=False,
            executed_at=now or datetime.now(tz=UTC),
        )
        self._reports_by_date[run_date] = report
        return report


def _register_celery_task() -> None:
    from app.worker.celery_app import celery_app

    @celery_app.task(
        name="app.worker.jobs.reconciliation.run_daily_reconciliation",
        max_retries=3,
        retry_backoff=True,
        retry_jitter=True,
    )
    def run_daily_reconciliation(run_date_iso: str | None = None) -> dict[str, str]:
        target_date = (
            date.fromisoformat(run_date_iso) if run_date_iso else datetime.now(tz=UTC).date()
        )
        return {"run_date": target_date.isoformat(), "status": "scheduled"}


_register_celery_task()
