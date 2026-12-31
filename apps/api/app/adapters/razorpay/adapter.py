"""Production Razorpay adapter implementing PaymentGatewayPort via httpx (ADR-004, ADR-007)."""

from __future__ import annotations

import hashlib
import hmac
import re

import httpx

from app.ports.payment import (
    GatewayPaymentRecord,
    PaymentOrderRequest,
    PaymentOrderResponse,
    RefundRequest,
    RefundResponse,
)

_PAYMENT_ID_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")


class RazorpayGatewayError(RuntimeError):
    """Sanitized gateway error; never exposes API key/secret or raw auth headers."""


def _validate_provider_payment_id(provider_payment_id: str) -> str:
    pid = provider_payment_id.strip()
    if not _PAYMENT_ID_RE.fullmatch(pid):
        raise ValueError("Invalid provider_payment_id format")
    return pid


class RazorpayPaymentAdapter:
    """HTTP adapter for Razorpay REST API v1 implementing PaymentGatewayPort."""

    def __init__(
        self,
        *,
        key_id: str,
        key_secret: str,
        base_url: str = "https://api.razorpay.com/v1",
        timeout_seconds: float = 10.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not key_id.strip() or not key_secret.strip():
            raise ValueError("Razorpay key_id and key_secret must be non-empty")
        normalized_url = base_url.rstrip("/")
        if not normalized_url.startswith("https://"):
            raise ValueError("Razorpay base_url must use https://")
        self._key_id = key_id
        self._key_secret = key_secret
        self._base_url = normalized_url
        self._timeout = timeout_seconds
        self._shared_client = http_client

    async def create_order(self, request: PaymentOrderRequest) -> PaymentOrderResponse:
        if request.amount_paise <= 0:
            raise ValueError("amount_paise must be positive")
        payload = {
            "amount": request.amount_paise,
            "currency": request.currency,
            "receipt": request.receipt_id[:40],
        }
        data = await self._post(
            "/orders",
            json_body=payload,
            idempotency_key=request.idempotency_key,
        )
        try:
            return PaymentOrderResponse(
                provider_order_id=str(data["id"]),
                amount_paise=int(str(data["amount"])),
                currency=str(data["currency"]),
                status=str(data["status"]),
            )
        except (KeyError, TypeError, ValueError):
            raise RazorpayGatewayError("Malformed Razorpay create_order response") from None

    async def create_refund(self, request: RefundRequest) -> RefundResponse:
        if request.amount_paise <= 0:
            raise ValueError("amount_paise must be positive")
        pid = _validate_provider_payment_id(request.provider_payment_id)
        payload = {
            "amount": request.amount_paise,
            "notes": {"reason": request.reason[:200]},
        }
        data = await self._post(
            f"/payments/{pid}/refund",
            json_body=payload,
            idempotency_key=request.idempotency_key,
        )
        try:
            return RefundResponse(
                provider_refund_id=str(data["id"]),
                amount_paise=int(str(data["amount"])),
                status=str(data["status"]),
            )
        except (KeyError, TypeError, ValueError):
            raise RazorpayGatewayError("Malformed Razorpay create_refund response") from None

    async def fetch_payment(self, provider_payment_id: str) -> GatewayPaymentRecord | None:
        pid = _validate_provider_payment_id(provider_payment_id)
        resp = await self._request("GET", f"/payments/{pid}")
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise RazorpayGatewayError(
                f"Razorpay fetch_payment failed with HTTP {resp.status_code}"
            )
        try:
            data = resp.json()
            return GatewayPaymentRecord(
                provider_payment_id=str(data["id"]),
                amount_paise=int(str(data["amount"])),
                currency=str(data.get("currency", "INR")),
                status=str(data["status"]),
            )
        except (KeyError, TypeError, ValueError):
            raise RazorpayGatewayError("Malformed Razorpay fetch_payment response") from None

    def verify_webhook_signature(self, raw_body: bytes, signature: str, secret: str) -> bool:
        if not signature or not secret:
            return False
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)

    async def _post(
        self,
        path: str,
        *,
        json_body: dict[str, object],
        idempotency_key: str,
    ) -> dict[str, object]:
        resp = await self._request(
            "POST",
            path,
            json_body=json_body,
            headers={"X-Idempotency-Key": idempotency_key},
        )
        if resp.status_code >= 400:
            raise RazorpayGatewayError(f"Razorpay POST {path} failed with HTTP {resp.status_code}")
        try:
            parsed = resp.json()
        except ValueError:
            raise RazorpayGatewayError(f"Non-JSON Razorpay response on POST {path}") from None
        if not isinstance(parsed, dict):
            raise RazorpayGatewayError(f"Unexpected Razorpay response payload on POST {path}")
        return parsed

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        url = f"{self._base_url}{path}"
        try:
            if self._shared_client is not None:
                return await self._shared_client.request(
                    method,
                    url,
                    json=json_body,
                    headers=headers,
                    auth=(self._key_id, self._key_secret),
                    timeout=self._timeout,
                )
            async with httpx.AsyncClient(
                auth=(self._key_id, self._key_secret),
                timeout=self._timeout,
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            ) as client:
                return await client.request(method, url, json=json_body, headers=headers)
        except httpx.HTTPError:
            raise RazorpayGatewayError(f"Razorpay network error on {method} {path}") from None
