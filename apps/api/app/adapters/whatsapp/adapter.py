"""WhatsApp Cloud API production adapter implementing WhatsAppProviderPort (ADR-007)."""

from __future__ import annotations

import httpx

from app.ports.whatsapp import WhatsAppMessage, WhatsAppReceipt


class WhatsAppCloudAdapter:
    """Production WhatsAppProviderPort adapter using Meta Cloud API."""

    def __init__(
        self,
        *,
        phone_number_id: str,
        access_token: str,
        timeout_seconds: float = 5.0,
    ) -> None:
        if not phone_number_id or not access_token:
            raise ValueError("WhatsApp phone_number_id and access_token are required")
        self._url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
        self._token = access_token
        self._timeout = timeout_seconds

    async def send_template(self, message: WhatsAppMessage) -> WhatsAppReceipt:
        raw_params = message.parameters
        ordered_values = (
            [str(v) for v in raw_params.values()]
            if isinstance(raw_params, dict)
            else [str(p) for p in raw_params]
        )
        payload: dict[str, object] = {
            "messaging_product": "whatsapp",
            "to": message.phone_e164.lstrip("+"),
            "type": "template",
            "template": {
                "name": message.template_name,
                "language": {"code": message.locale},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": v} for v in ordered_values],
                    }
                ],
            },
        }
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(self._url, json=payload, headers=headers)
        except httpx.HTTPError:
            return WhatsAppReceipt(provider="whatsapp_cloud", message_id="", accepted=False)
        accepted = 200 <= resp.status_code < 300
        msg_id = ""
        if accepted:
            try:
                msgs = resp.json().get("messages", [])
                if isinstance(msgs, list) and msgs:
                    msg_id = str(msgs[0].get("id", ""))
            except ValueError:
                msg_id = ""
        return WhatsAppReceipt(provider="whatsapp_cloud", message_id=msg_id, accepted=accepted)
