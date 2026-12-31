"""Outbox event consumers for ShravnCare notifications (ADR-001, ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.modules.notifications.schemas import NotificationChannel
from app.modules.notifications.service import NotificationsService


@dataclass(frozen=True, slots=True)
class OutboxRecordDTO:
    id: UUID
    tenant_id: UUID | None
    event_type: str
    payload: dict[str, object]
    created_at: datetime


class NotificationOutboxConsumer:
    """Routes ShravnCare outbox events to SMS/Push/WhatsApp notification ports."""

    def __init__(self, *, notifications_service: NotificationsService) -> None:
        self._notifications = notifications_service
        self.processed_event_ids: list[UUID] = []

    async def handle_event(self, event: OutboxRecordDTO) -> bool:
        if event.id in self.processed_event_ids:
            return False
        phone = event.payload.get("phone_e164")
        if isinstance(phone, str) and phone:
            await self._notifications.notify(
                source_event_id=event.id,
                user_id=event.tenant_id or event.id,
                tenant_id=event.tenant_id,
                template_key=event.event_type,
                channel=NotificationChannel.SMS,
                phone_e164=phone,
                variables={
                    k: str(v)
                    for k, v in event.payload.items()
                    if k != "phone_e164" and v is not None
                },
            )
        self.processed_event_ids.append(event.id)
        return True
