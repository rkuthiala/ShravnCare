"""MSG91 v5 SMS production adapter implementing SmsProviderPort (ADR-007, PM-10)."""

from __future__ import annotations

import asyncio
import logging

import httpx

from app.ports.sms import SmsDeliveryReceipt, SmsMessage

logger = logging.getLogger(__name__)


class Msg91SmsAdapter:
    """Production SMS adapter for MSG91 v5 API with exponential backoff and no-OTP-log hygiene."""

    def __init__(
        self,
        *,
        auth_key: str,
        sender_id: str = "AROGYA",
        base_url: str = "https://control.msg91.com/api/v5/flow/",
        max_retries: int = 3,
        timeout_seconds: float = 5.0,
    ) -> None:
        if not auth_key:
            raise ValueError("MSG91 auth_key is required")
        self._auth_key = auth_key
        self._sender_id = sender_id
        self._base_url = base_url
        self._max_retries = max_retries
        self._timeout = timeout_seconds

    async def send_sms(self, message: SmsMessage) -> SmsDeliveryReceipt:
        payload: dict[str, object] = {
            "template_id": message.template_id,
            "sender": self._sender_id,
            "short_url": "0",
            "recipients": [{"mobiles": message.phone_e164.lstrip("+"), **message.variables}],
        }
        headers = {"authkey": self._auth_key, "content-type": "application/json"}
        masked = f"****{message.phone_e164[-4:]}" if len(message.phone_e164) >= 4 else "****"

        last_exc: Exception | None = None
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            for attempt in range(self._max_retries):
                try:
                    resp = await client.post(self._base_url, json=payload, headers=headers)
                    if resp.status_code < 500:
                        accepted = 200 <= resp.status_code < 300
                        msg_id = ""
                        if accepted:
                            try:
                                msg_id = str(resp.json().get("request_id", ""))
                            except ValueError:
                                msg_id = ""
                        logger.info("MSG91 dispatch to %s accepted=%s", masked, accepted)
                        return SmsDeliveryReceipt(
                            provider="msg91",
                            provider_message_id=msg_id,
                            accepted=accepted,
                        )
                    last_exc = RuntimeError(f"MSG91 5xx status={resp.status_code}")
                except httpx.HTTPError as exc:
                    last_exc = exc
                if attempt + 1 < self._max_retries:
                    await asyncio.sleep(float(2**attempt))

        logger.error("MSG91 failed after %d retries for %s", self._max_retries, masked)
        raise RuntimeError("MSG91 delivery failed") from last_exc
