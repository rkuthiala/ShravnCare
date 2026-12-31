"""Push notification channel wrapper over PushNotificationPort (ADR-007)."""

from __future__ import annotations

from app.ports.push import PushMessage, PushNotificationPort, PushReceipt


class PushChannel:
    """Dispatches mobile push notifications exclusively through PushNotificationPort."""

    def __init__(self, push_port: PushNotificationPort) -> None:
        self._push = push_port

    async def send(
        self,
        *,
        device_token: str,
        title: str,
        body: str,
        data: dict[str, str] | None = None,
    ) -> PushReceipt:
        return await self._push.send_push(
            PushMessage(
                device_token=device_token,
                title=title,
                body=body,
                data=dict(data or {}),
            )
        )
