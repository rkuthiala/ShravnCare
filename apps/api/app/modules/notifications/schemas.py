"""Public DTOs for the notifications module (ADR-001, ADR-007, SCHEMA.md §7)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class NotificationChannel(StrEnum):
    SMS = "sms"
    PUSH = "push"
    EMAIL = "email"
    WHATSAPP = "whatsapp"


class NotificationStatus(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    SUPPRESSED = "suppressed"


@dataclass(frozen=True, slots=True)
class NotificationsModuleStatus:
    module: str = "notifications"
    implemented: bool = True


@dataclass(frozen=True, slots=True)
class NotificationLogDTO:
    id: UUID
    user_id: UUID
    tenant_id: UUID | None
    template_key: str
    channel: NotificationChannel
    locale: str
    provider: str
    status: NotificationStatus
    source_event_id: UUID
    created_at: datetime
