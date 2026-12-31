"""Notifications service: multi-channel delivery strictly via hexagonal Ports (ADR-007)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID, uuid4

from app.modules.notifications.push import PushChannel
from app.modules.notifications.schemas import (
    NotificationChannel,
    NotificationLogDTO,
    NotificationsModuleStatus,
    NotificationStatus,
)
from app.modules.notifications.sms import SmsChannel
from app.ports.email import EmailMessage, EmailProviderPort
from app.ports.push import PushNotificationPort
from app.ports.sms import SmsProviderPort
from app.ports.whatsapp import WhatsAppMessage, WhatsAppProviderPort

_IST = timezone(timedelta(hours=5, minutes=30))
_EMERGENCY_TEMPLATE_KEYS = frozenset(
    {"emergency.escalated", "seva.visit_red_flag", "seva.sos_alert"}
)


def is_ist_quiet_hours(now: datetime | None = None) -> bool:
    """Return True during India DND quiet hours (21:00 to 08:00 IST)."""
    ist_now = (now or datetime.now(tz=UTC)).astimezone(_IST)
    return ist_now.hour >= 21 or ist_now.hour < 8


_TEMPLATES: dict[tuple[str, str], tuple[str, str]] = {
    ("seva.visit_scheduled", "en"): (
        "Care Visit Scheduled",
        "Your ShravnCare clinician visit has been confirmed.",
    ),
    ("seva.visit_scheduled", "hi"): (
        "होम विजिट निर्धारित",
        "श्रवण केयर की आपकी होम नर्सिंग विजिट पुष्टि हो गई है।",
    ),
    ("seva.visit_completed", "en"): (
        "Care Visit Completed",
        "Your parent's ShravnCare visit is complete and vitals have been shared.",
    ),
    ("seva.visit_completed", "hi"): (
        "होम विजिट पूर्ण",
        "श्रवण केयर की होम विजिट पूर्ण हो गई है और वाइटल्स साझा किए गए हैं।",
    ),
    ("emergency.escalated", "en"): (
        "Urgent Care Escalation",
        "Certified partner emergency transport has been requested with live tracking.",
    ),
    ("emergency.escalated", "hi"): (
        "आपातकालीन एस्केलेशन",
        "लाइव ट्रैकिंग के साथ प्रमाणित आपातकालीन परिवहन साझेदार को सूचित किया गया है।",
    ),
    ("growth.operator_referral_created", "en"): (
        "Partner with ShravnCare",
        "Families recommended your clinical home-care service on ShravnCare. Reply STOP.",
    ),
    ("growth.operator_referral_created", "hi"): (
        "श्रवण केयर के साथ जुड़ें",
        "परिवारों ने श्रवण केयर पर आपकी होम-केयर सेवा की सिफारिश की है। बंद करने हेतु STOP लिखें।",
    ),
}


class NotificationsService:
    """Idempotent multi-channel notification dispatcher using strictly typed Ports."""

    def __init__(
        self,
        *,
        sms_port: SmsProviderPort,
        push_port: PushNotificationPort,
        email_port: EmailProviderPort,
        whatsapp_port: WhatsAppProviderPort,
    ) -> None:
        self._sms = SmsChannel(sms_port)
        self._push = PushChannel(push_port)
        self._email = email_port
        self._whatsapp = whatsapp_port
        self._logs: list[NotificationLogDTO] = []
        self._dedup: set[tuple[UUID, str, UUID]] = set()

    def get_status(self) -> NotificationsModuleStatus:
        return NotificationsModuleStatus(module="notifications", implemented=True)

    def render_template(self, template_key: str, locale: str = "en") -> tuple[str, str]:
        loc = locale if locale in ("en", "hi") else "en"
        return _TEMPLATES.get((template_key, loc), ("ShravnCare Update", template_key))

    async def notify(
        self,
        *,
        source_event_id: UUID,
        user_id: UUID,
        tenant_id: UUID | None,
        template_key: str,
        channel: NotificationChannel,
        locale: str = "en",
        phone_e164: str | None = None,
        device_token: str | None = None,
        email_address: str | None = None,
        variables: dict[str, str] | None = None,
        now: datetime | None = None,
    ) -> NotificationLogDTO | None:
        dedup_key = (source_event_id, template_key, user_id)
        if dedup_key in self._dedup:
            return None  # Idempotent outbox consumption (SCHEMA.md §7)

        if (
            channel == NotificationChannel.WHATSAPP
            and template_key not in _EMERGENCY_TEMPLATE_KEYS
            and is_ist_quiet_hours(now)
        ):
            deferred = NotificationLogDTO(
                id=uuid4(),
                user_id=user_id,
                tenant_id=tenant_id,
                template_key=template_key,
                channel=channel,
                locale=locale,
                provider="ist_quiet_hours_deferred",
                status=NotificationStatus.QUEUED,
                source_event_id=source_event_id,
                created_at=now or datetime.now(tz=UTC),
            )
            self._logs.append(deferred)
            return deferred

        title, body = self.render_template(template_key, locale)
        provider = "unknown"
        accepted = False

        if channel == NotificationChannel.SMS and phone_e164:
            res = await self._sms.send(
                phone_e164=phone_e164, template_id=template_key, variables=dict(variables or {})
            )
            provider, accepted = res.provider, res.accepted
        elif channel == NotificationChannel.PUSH and device_token:
            res_p = await self._push.send(
                device_token=device_token, title=title, body=body, data=variables
            )
            provider, accepted = res_p.provider, res_p.accepted
        elif channel == NotificationChannel.EMAIL and email_address:
            res_e = await self._email.send_email(
                EmailMessage(to_address=email_address, subject=title, body_text=body)
            )
            provider, accepted = res_e.provider, res_e.accepted
        elif channel == NotificationChannel.WHATSAPP and phone_e164:
            res_w = await self._whatsapp.send_template(
                WhatsAppMessage(
                    phone_e164=phone_e164,
                    template_name=template_key,
                    locale=locale,
                    parameters=tuple((variables or {}).values()),
                )
            )
            provider, accepted = res_w.provider, res_w.accepted
        else:
            raise ValueError(f"Missing recipient address for channel {channel.value}")

        if accepted:
            self._dedup.add(dedup_key)
        log = NotificationLogDTO(
            id=uuid4(),
            user_id=user_id,
            tenant_id=tenant_id,
            template_key=template_key,
            channel=channel,
            locale=locale,
            provider=provider,
            status=NotificationStatus.SENT if accepted else NotificationStatus.FAILED,
            source_event_id=source_event_id,
            created_at=datetime.now(tz=UTC),
        )
        self._logs.append(log)
        return log

    def list_logs(self) -> tuple[NotificationLogDTO, ...]:
        return tuple(self._logs)
