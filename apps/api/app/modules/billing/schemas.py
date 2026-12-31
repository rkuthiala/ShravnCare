"""Public DTOs and integer-paise formatting for ShravnCare billing & dual ledgers (ADR-002)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


def _format_indian_int(rupees: int) -> str:
    s = str(rupees)
    if len(s) <= 3:
        return s
    last3 = s[-3:]
    rest = s[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return ",".join(groups) + "," + last3


def format_inr(amount_paise: int) -> str:
    """Format integer paise as Indian Rupee display string (ADR-002)."""
    if not isinstance(amount_paise, int) or isinstance(amount_paise, bool):
        raise TypeError("amount_paise must be an int")
    negative = amount_paise < 0
    abs_paise = -amount_paise if negative else amount_paise
    rupees = abs_paise // 100
    rem_paise = abs_paise % 100
    formatted = _format_indian_int(rupees)
    prefix = "-₹" if negative else "₹"
    if rem_paise == 0:
        return f"{prefix}{formatted}"
    return f"{prefix}{formatted}.{rem_paise:02d}"


class LedgerAccountKind(StrEnum):
    PLATFORM_ESCROW = "platform_escrow"
    PLATFORM_REVENUE = "platform_revenue"
    PRACTITIONER_PAYABLE = "practitioner_payable"
    B2B_PARTNER_PAYABLE = "b2b_partner_payable"
    TDS_194J_PAYABLE = "tds_194j_payable"
    GST_PAYABLE = "gst_payable"
    CUSTOMER_RECEIVABLE = "customer_receivable"


@dataclass(frozen=True, slots=True)
class JournalLeg:
    account: LedgerAccountKind
    tenant_id: UUID
    party_id: UUID | None = None
    debit_paise: int = 0
    credit_paise: int = 0


@dataclass(frozen=True, slots=True)
class LedgerEntryDTO:
    id: UUID
    journal_id: UUID
    tenant_id: UUID
    account: LedgerAccountKind
    party_id: UUID | None
    debit_paise: int
    credit_paise: int
    source_type: str
    source_id: UUID
    created_at: datetime


@dataclass(frozen=True, slots=True)
class BillingModuleStatus:
    module: str = "billing"
    implemented: bool = True


@dataclass(frozen=True, slots=True)
class WebhookProcessingResultDTO:
    event_id: str
    event_type: str
    duplicate: bool
    handled: bool
