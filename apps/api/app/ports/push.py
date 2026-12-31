"""Push notification hexagonal port (ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class PushMessage:
    device_token: str
    title: str
    body: str
    data: dict[str, str]


@dataclass(frozen=True, slots=True)
class PushReceipt:
    provider: str
    message_id: str
    accepted: bool


@runtime_checkable
class PushNotificationPort(Protocol):
    async def send_push(self, message: PushMessage) -> PushReceipt: ...
