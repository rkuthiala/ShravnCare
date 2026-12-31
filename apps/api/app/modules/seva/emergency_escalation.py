"""Hexagonal Emergency Transport Escalation & Dual-Vendor Failover State Machine (ADR-007, ADR-009).

Zero vendor SDK, HTTP, or framework imports permitted here.
Enforces:
- Daytime Clinical Desk (07:00-19:00 IST) vs After-Hours (19:00-07:00 IST) Dual-Vendor routing
- Vendor A -> Vendor B auto-failover if confirmation > 180s (3 min) OR ETA > 15 min
- Immutable SLA Breach Audit Log emitted on every primary SLA breach
- Live tracking URL ingestion surfaced to ShravnCare's calm Emergency Escalation family view
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum
from uuid import UUID, uuid4

from app.ports.transport_partner import (
    ExternalTransportPartnerPort,
    TransportDispatchChannel,
    TransportDispatchRequest,
    TransportPartnerConfig,
)
from app.ports.whatsapp import WhatsAppMessage, WhatsAppProviderPort

IST = timezone(timedelta(hours=5, minutes=30))
CONFIRM_TIMEOUT_SECONDS = 180  # 3 minutes hard SLA
MAX_ACCEPTABLE_ETA_MINUTES = 15  # 15 minutes hard SLA


class EscalationRoutingMode(StrEnum):
    DAYTIME_CLINICAL_DESK = "daytime_clinical_desk"
    AFTER_HOURS_AUTOMATED_DUAL_VENDOR = "after_hours_automated_dual_vendor"


class EscalationStatus(StrEnum):
    CONFIRMED_PRIMARY = "confirmed_primary"
    FAILED_OVER_SECONDARY = "failed_over_secondary"
    UNFULFILLED_FALLBACK_108 = "unfulfilled_fallback_108"


@dataclass(frozen=True, slots=True)
class SlaBreachAuditDTO:
    id: UUID
    escalation_id: UUID
    tenant_id: UUID
    vendor_code: str
    breach_reason: str
    elapsed_seconds: int
    reported_eta_minutes: int | None
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class EmergencyEscalationDTO:
    id: UUID
    tenant_id: UUID
    visit_id: UUID | None
    household_id: UUID
    patient_name: str
    routing_mode: EscalationRoutingMode
    status: EscalationStatus
    primary_vendor_code: str
    assigned_vendor_code: str | None
    partner_dispatch_ref: str | None
    channel_used: TransportDispatchChannel | None
    reported_eta_minutes: int | None
    live_tracking_url: str | None
    failover_triggered: bool
    sla_breach_reason: str | None
    family_notified: bool
    emergency_helplines: tuple[str, ...]
    created_at: datetime


def determine_ist_routing_mode(now: datetime | None = None) -> EscalationRoutingMode:
    """Route 07:00-19:00 IST to Daytime Clinical Desk; 19:00-07:00 IST to Automated Dual-Vendor."""
    current = now or datetime.now(tz=UTC)
    ist_dt = current.astimezone(IST)
    if 7 <= ist_dt.hour < 19:
        return EscalationRoutingMode.DAYTIME_CLINICAL_DESK
    return EscalationRoutingMode.AFTER_HOURS_AUTOMATED_DUAL_VENDOR


def evaluate_primary_sla_breach(
    *,
    confirmed: bool,
    elapsed_seconds: int,
    reported_eta_minutes: int | None,
    failure_reason: str | None = None,
) -> str | None:
    """Return breach reason if Vendor A violates 3-min confirm or 15-min ETA SLA, else None."""
    if not confirmed:
        return failure_reason or "primary_vendor_unconfirmed"
    if elapsed_seconds > CONFIRM_TIMEOUT_SECONDS:
        return f"confirm_timeout_exceeded_{elapsed_seconds}s"
    if reported_eta_minutes is not None and reported_eta_minutes > MAX_ACCEPTABLE_ETA_MINUTES:
        return f"eta_exceeded_{reported_eta_minutes}min"
    return None


class EmergencyEscalationService:
    """Pure hexagonal orchestration for dual-vendor emergency transport escalation."""

    def __init__(
        self,
        *,
        transport_port: ExternalTransportPartnerPort,
        whatsapp_port: WhatsAppProviderPort,
        primary_partner: TransportPartnerConfig,
        secondary_partner: TransportPartnerConfig,
    ) -> None:
        self._transport = transport_port
        self._whatsapp = whatsapp_port
        self._primary = primary_partner
        self._secondary = secondary_partner
        self._escalations: dict[UUID, EmergencyEscalationDTO] = {}
        self._sla_breaches: list[SlaBreachAuditDTO] = []

    @property
    def primary_partner(self) -> TransportPartnerConfig:
        return self._primary

    @property
    def secondary_partner(self) -> TransportPartnerConfig:
        return self._secondary

    async def trigger_escalation(
        self,
        *,
        tenant_id: UUID,
        household_id: UUID,
        patient_name: str,
        pickup_address: str,
        pickup_lat: float,
        pickup_lng: float,
        drop_address: str,
        drop_lat: float,
        drop_lng: float,
        clinical_summary: str,
        family_whatsapp_e164: str,
        visit_id: UUID | None = None,
        now: datetime | None = None,
    ) -> tuple[EmergencyEscalationDTO, SlaBreachAuditDTO | None]:
        current = now or datetime.now(tz=UTC)
        escalation_id = uuid4()
        routing_mode = determine_ist_routing_mode(current)
        dispatch_req = TransportDispatchRequest(
            escalation_id=escalation_id,
            tenant_id=tenant_id,
            patient_name=patient_name,
            pickup_address=pickup_address,
            pickup_lat=pickup_lat,
            pickup_lng=pickup_lng,
            drop_address=drop_address,
            drop_lat=drop_lat,
            drop_lng=drop_lng,
            clinical_summary=clinical_summary,
            family_whatsapp_e164=family_whatsapp_e164,
            routing_mode=routing_mode.value,
        )

        # Attempt Vendor A (primary)
        ack_a = await self._transport.request_dispatch(partner=self._primary, req=dispatch_req)
        breach_reason = evaluate_primary_sla_breach(
            confirmed=ack_a.confirmed,
            elapsed_seconds=ack_a.elapsed_seconds,
            reported_eta_minutes=ack_a.reported_eta_minutes,
            failure_reason=ack_a.failure_reason,
        )

        breach_log: SlaBreachAuditDTO | None = None
        if breach_reason is None:
            dto = EmergencyEscalationDTO(
                id=escalation_id,
                tenant_id=tenant_id,
                visit_id=visit_id,
                household_id=household_id,
                patient_name=patient_name,
                routing_mode=routing_mode,
                status=EscalationStatus.CONFIRMED_PRIMARY,
                primary_vendor_code=self._primary.vendor_code,
                assigned_vendor_code=self._primary.vendor_code,
                partner_dispatch_ref=ack_a.partner_dispatch_ref,
                channel_used=ack_a.channel_used,
                reported_eta_minutes=ack_a.reported_eta_minutes,
                live_tracking_url=ack_a.live_tracking_url,
                failover_triggered=False,
                sla_breach_reason=None,
                family_notified=True,
                emergency_helplines=("108", "112"),
                created_at=current,
            )
        else:
            # Record immutable SLA Breach Audit Log & immediately fail over to Vendor B
            breach_log = SlaBreachAuditDTO(
                id=uuid4(),
                escalation_id=escalation_id,
                tenant_id=tenant_id,
                vendor_code=self._primary.vendor_code,
                breach_reason=breach_reason,
                elapsed_seconds=ack_a.elapsed_seconds,
                reported_eta_minutes=ack_a.reported_eta_minutes,
                occurred_at=current,
            )
            self._sla_breaches.append(breach_log)
            ack_b = await self._transport.request_dispatch(
                partner=self._secondary, req=dispatch_req
            )
            if ack_b.confirmed:
                status = EscalationStatus.FAILED_OVER_SECONDARY
                assigned = self._secondary.vendor_code
                ref = ack_b.partner_dispatch_ref
                eta = ack_b.reported_eta_minutes
                url = ack_b.live_tracking_url
                ch = ack_b.channel_used
            else:
                status = EscalationStatus.UNFULFILLED_FALLBACK_108
                assigned = None
                ref = None
                eta = None
                url = None
                ch = ack_b.channel_used
            dto = EmergencyEscalationDTO(
                id=escalation_id,
                tenant_id=tenant_id,
                visit_id=visit_id,
                household_id=household_id,
                patient_name=patient_name,
                routing_mode=routing_mode,
                status=status,
                primary_vendor_code=self._primary.vendor_code,
                assigned_vendor_code=assigned,
                partner_dispatch_ref=ref,
                channel_used=ch,
                reported_eta_minutes=eta,
                live_tracking_url=url,
                failover_triggered=True,
                sla_breach_reason=breach_reason,
                family_notified=True,
                emergency_helplines=("108", "112"),
                created_at=current,
            )

        # Notify NRI/Family payer with calm status + tracking link + digital clinical handover
        await self._whatsapp.send_template(
            WhatsAppMessage(
                phone_e164=family_whatsapp_e164,
                template_name="shravan_family_emergency_update",
                locale="en",
                parameters={
                    "patient": patient_name,
                    "routing_mode": routing_mode.value,
                    "status": dto.status.value,
                    "tracking_url": dto.live_tracking_url or "108/112 emergency backup",
                    "summary": clinical_summary,
                },
            )
        )
        self._escalations[dto.id] = dto
        return dto, breach_log

    async def ingest_live_tracking(
        self,
        *,
        escalation_id: UUID,
        tenant_id: UUID,
        live_tracking_url: str,
        eta_minutes: int | None = None,
    ) -> EmergencyEscalationDTO:
        esc = self.get_escalation(escalation_id, tenant_id=tenant_id)
        ok = await self._transport.ingest_tracking_update(
            vendor_code=esc.assigned_vendor_code or esc.primary_vendor_code,
            partner_dispatch_ref=esc.partner_dispatch_ref or str(esc.id),
            live_tracking_url=live_tracking_url,
            eta_minutes=eta_minutes,
        )
        if not ok:
            raise ValueError("Live tracking URL must be a valid https:// or http:// link")
        updated = replace(
            esc,
            live_tracking_url=live_tracking_url,
            reported_eta_minutes=eta_minutes
            if eta_minutes is not None
            else esc.reported_eta_minutes,
        )
        self._escalations[esc.id] = updated
        return updated

    def get_escalation(self, escalation_id: UUID, *, tenant_id: UUID) -> EmergencyEscalationDTO:
        esc = self._escalations.get(escalation_id)
        if esc is None or esc.tenant_id != tenant_id:
            raise KeyError(f"Emergency escalation not found: {escalation_id}")
        return esc

    def list_escalations(self, *, tenant_id: UUID) -> tuple[EmergencyEscalationDTO, ...]:
        return tuple(e for e in self._escalations.values() if e.tenant_id == tenant_id)

    def list_sla_breaches(self, *, tenant_id: UUID) -> tuple[SlaBreachAuditDTO, ...]:
        return tuple(b for b in self._sla_breaches if b.tenant_id == tenant_id)
