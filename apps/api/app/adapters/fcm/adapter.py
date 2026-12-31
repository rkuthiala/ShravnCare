"""FCM HTTP v1 Push production adapter implementing PushNotificationPort (ADR-007)."""

from __future__ import annotations

import httpx

from app.ports.push import PushMessage, PushReceipt


class FcmPushAdapter:
    """Production PushNotificationPort adapter using Firebase Cloud Messaging HTTP v1."""

    def __init__(
        self,
        *,
        project_id: str,
        bearer_token: str,
        timeout_seconds: float = 5.0,
    ) -> None:
        if not project_id or not bearer_token:
            raise ValueError("FCM project_id and bearer_token are required")
        self._url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
        self._bearer = bearer_token
        self._timeout = timeout_seconds

    async def send_push(self, message: PushMessage) -> PushReceipt:
        payload: dict[str, object] = {
            "message": {
                "token": message.device_token,
                "notification": {"title": message.title, "body": message.body},
                "data": message.data,
            }
        }
        headers = {
            "Authorization": f"Bearer {self._bearer}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(self._url, json=payload, headers=headers)
        except httpx.HTTPError:
            return PushReceipt(provider="fcm", message_id="", accepted=False)
        accepted = 200 <= resp.status_code < 300
        msg_id = ""
        if accepted:
            try:
                msg_id = str(resp.json().get("name", ""))
            except ValueError:
                msg_id = ""
        return PushReceipt(provider="fcm", message_id=msg_id, accepted=accepted)
