"""Payment gateway hexagonal port (ADR-004, ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class PaymentOrderRequest:
    amount_paise: int
    currency: str
    receipt_id: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class PaymentOrderResponse:
    provider_order_id: str
    amount_paise: int
    currency: str
    status: str


@dataclass(frozen=True, slots=True)
class RefundRequest:
    provider_payment_id: str
    amount_paise: int
    reason: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class RefundResponse:
    provider_refund_id: str
    amount_paise: int
    status: str


@dataclass(frozen=True, slots=True)
class GatewayPaymentRecord:
    provider_payment_id: str
    amount_paise: int
    currency: str
    status: str


@runtime_checkable
class PaymentGatewayPort(Protocol):
    async def create_order(self, request: PaymentOrderRequest) -> PaymentOrderResponse: ...
    async def create_refund(self, request: RefundRequest) -> RefundResponse: ...
    async def fetch_payment(self, provider_payment_id: str) -> GatewayPaymentRecord | None: ...
    def verify_webhook_signature(self, raw_body: bytes, signature: str, secret: str) -> bool: ...
