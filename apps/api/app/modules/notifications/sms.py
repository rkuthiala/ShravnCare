"""SMS notification channel wrapper over SmsProviderPort (ADR-007)."""

from __future__ import annotations

from app.ports.sms import SmsDeliveryReceipt, SmsMessage, SmsProviderPort


class SmsChannel:
    """Dispatches transactional SMS exclusively through SmsProviderPort."""

    def __init__(self, sms_port: SmsProviderPort) -> None:
        self._sms = sms_port

    async def send(
        self,
        *,
        phone_e164: str,
        template_id: str,
        variables: dict[str, str],
    ) -> SmsDeliveryReceipt:
        return await self._sms.send_sms(
            SmsMessage(
                phone_e164=phone_e164,
                template_id=template_id,
                variables=variables,
                is_otp=False,
            )
        )
