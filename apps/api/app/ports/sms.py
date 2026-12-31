"""SMS / OTP delivery hexagonal port (ADR-007, PM-10)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class SmsMessage:
    phone_e164: str
    template_id: str
    variables: dict[str, str]
    is_otp: bool = False


@dataclass(frozen=True, slots=True)
class SmsDeliveryReceipt:
    provider: str
    provider_message_id: str
    accepted: bool


@runtime_checkable
class SmsProviderPort(Protocol):
    async def send_sms(self, message: SmsMessage) -> SmsDeliveryReceipt: ...
