"""Transactional email hexagonal port (ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to_address: str
    subject: str
    body_text: str
    body_html: str | None = None


@dataclass(frozen=True, slots=True)
class EmailReceipt:
    provider: str
    message_id: str
    accepted: bool


@runtime_checkable
class EmailProviderPort(Protocol):
    async def send_email(self, message: EmailMessage) -> EmailReceipt: ...
