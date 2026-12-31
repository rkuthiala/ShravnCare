"""Thin domain wrapper delegating strictly to PaymentGatewayPort (ADR-004, ADR-007)."""

from __future__ import annotations

from uuid import UUID

from app.ports.payment import (
    PaymentGatewayPort,
    PaymentOrderRequest,
    PaymentOrderResponse,
    RefundRequest,
    RefundResponse,
)


class RazorpayClient:
    """Billing-domain payment gateway facade; zero vendor SDK imports (ADR-007)."""

    def __init__(self, gateway: PaymentGatewayPort) -> None:
        self._gateway = gateway

    async def create_trip_order(
        self,
        *,
        trip_id: UUID,
        amount_paise: int,
        idempotency_key: str,
        currency: str = "INR",
    ) -> PaymentOrderResponse:
        if amount_paise <= 0:
            raise ValueError("amount_paise must be positive")
        if not idempotency_key.strip():
            raise ValueError("idempotency_key is required")
        return await self._gateway.create_order(
            PaymentOrderRequest(
                amount_paise=amount_paise,
                currency=currency,
                receipt_id=f"trip_{trip_id}",
                idempotency_key=idempotency_key,
            )
        )

    async def create_refund(
        self,
        *,
        provider_payment_id: str,
        amount_paise: int,
        reason: str,
        idempotency_key: str,
    ) -> RefundResponse:
        if amount_paise <= 0:
            raise ValueError("amount_paise must be positive")
        if not idempotency_key.strip():
            raise ValueError("idempotency_key is required")
        return await self._gateway.create_refund(
            RefundRequest(
                provider_payment_id=provider_payment_id,
                amount_paise=amount_paise,
                reason=reason,
                idempotency_key=idempotency_key,
            )
        )

    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        signature: str,
        secret: str,
    ) -> bool:
        if not signature or not secret:
            return False
        return self._gateway.verify_webhook_signature(raw_body, signature, secret)
