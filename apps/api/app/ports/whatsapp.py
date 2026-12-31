"""WhatsApp messaging hexagonal port (ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class WhatsAppMessage:
    phone_e164: str
    template_name: str
    locale: str
    parameters: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class WhatsAppReceipt:
    provider: str
    message_id: str
    accepted: bool


@runtime_checkable
class WhatsAppProviderPort(Protocol):
    async def send_template(self, message: WhatsAppMessage) -> WhatsAppReceipt: ...
