"""Hexagonal port for External Emergency Transport Partners (ADR-007, ADR-009).

Zero vendor SDK, HTTP client, or framework imports permitted in app.ports.
Supports hybrid REST/Webhook API partners and WhatsApp/Phone-Call fallback for
local ALS fleets that lack real-time dispatch APIs.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID


class TransportDispatchChannel(StrEnum):
    REST_WEBHOOK = "rest_webhook"
    WHATSAPP_PHONE_FALLBACK = "whatsapp_phone_fallback"


@dataclass(frozen=True, slots=True)
class TransportPartnerConfig:
    vendor_code: str
    vendor_name: str
    tier: str  # "primary" | "secondary"
    channel: TransportDispatchChannel
    endpoint_url: str | None = None
    whatsapp_e164: str | None = None
    phone_e164: str | None = None


@dataclass(frozen=True, slots=True)
class TransportDispatchRequest:
    escalation_id: UUID
    tenant_id: UUID
    patient_name: str
    pickup_address: str
    pickup_lat: float
    pickup_lng: float
    drop_address: str
    drop_lat: float
    drop_lng: float
    clinical_summary: str
    family_whatsapp_e164: str
    routing_mode: str  # "daytime_clinical_desk" | "after_hours_automated_dual_vendor"


@dataclass(frozen=True, slots=True)
class TransportDispatchAck:
    vendor_code: str
    confirmed: bool
    partner_dispatch_ref: str | None
    reported_eta_minutes: int | None
    live_tracking_url: str | None
    channel_used: TransportDispatchChannel
    elapsed_seconds: int
    failure_reason: str | None = None


class ExternalTransportPartnerPort(Protocol):
    """Outbound hexagonal port for requesting ALS emergency transport from vetted vendors."""

    async def request_dispatch(
        self,
        *,
        partner: TransportPartnerConfig,
        req: TransportDispatchRequest,
    ) -> TransportDispatchAck: ...

    async def ingest_tracking_update(
        self,
        *,
        vendor_code: str,
        partner_dispatch_ref: str,
        live_tracking_url: str,
        eta_minutes: int | None = None,
    ) -> bool: ...
