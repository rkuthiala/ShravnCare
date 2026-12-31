"""Append-only double-entry ledger enforcing SUM(debits) == SUM(credits) atomically (ADR-002)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.modules.billing.schemas import JournalLeg, LedgerAccountKind, LedgerEntryDTO


class UnbalancedJournalError(ValueError):
    """Raised when a double-entry journal's debits do not equal credits."""


class DoubleEntryLedger:
    """Append-only double-entry ledger; never exposes update or delete."""

    def __init__(self) -> None:
        self._entries: list[LedgerEntryDTO] = []

    def post_journal(
        self,
        *,
        legs: tuple[JournalLeg, ...],
        source_type: str,
        source_id: UUID,
    ) -> tuple[LedgerEntryDTO, ...]:
        if len(legs) < 2:
            raise UnbalancedJournalError("Double-entry journal requires at least 2 legs")

        total_debits = 0
        total_credits = 0
        for leg in legs:
            if leg.debit_paise < 0 or leg.credit_paise < 0:
                raise UnbalancedJournalError("Ledger leg amounts must be non-negative")
            if leg.debit_paise > 0 and leg.credit_paise > 0:
                raise UnbalancedJournalError("A leg cannot have both debit and credit > 0")
            total_debits += leg.debit_paise
            total_credits += leg.credit_paise

        if total_debits <= 0 or total_debits != total_credits:
            raise UnbalancedJournalError(
                f"Unbalanced journal: debits={total_debits} != credits={total_credits}"
            )

        journal_id = uuid4()
        now = datetime.now(tz=UTC)
        posted: list[LedgerEntryDTO] = []
        for leg in legs:
            entry = LedgerEntryDTO(
                id=uuid4(),
                journal_id=journal_id,
                tenant_id=leg.tenant_id,
                account=leg.account,
                party_id=leg.party_id,
                debit_paise=leg.debit_paise,
                credit_paise=leg.credit_paise,
                source_type=source_type,
                source_id=source_id,
                created_at=now,
            )
            self._entries.append(entry)
            posted.append(entry)
        return tuple(posted)

    def net_balance_paise(self) -> int:
        return sum(e.debit_paise - e.credit_paise for e in self._entries)

    def account_balance_paise(self, *, tenant_id: UUID, account: LedgerAccountKind) -> int:
        return sum(
            e.credit_paise - e.debit_paise
            for e in self._entries
            if e.tenant_id == tenant_id and e.account == account
        )

    def all_entries(self) -> tuple[LedgerEntryDTO, ...]:
        return tuple(self._entries)
