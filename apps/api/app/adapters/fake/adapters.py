"""Deterministic in-memory fake adapters implementing all 10 ADR-007 ports."""

from __future__ import annotations

import hashlib
import hmac
import math

from app.ports.email import EmailMessage, EmailReceipt
from app.ports.geo import GeoPoint, RouteEstimate
from app.ports.llm import LlmCompletion, LlmPrompt
from app.ports.oauth import OAuthIdentity, OAuthVerificationError
from app.ports.payment import (
    GatewayPaymentRecord,
    PaymentOrderRequest,
    PaymentOrderResponse,
    RefundRequest,
    RefundResponse,
)
from app.ports.push import PushMessage, PushReceipt
from app.ports.sms import SmsDeliveryReceipt, SmsMessage
from app.ports.storage import PresignedUpload
from app.ports.transport_partner import (
    TransportDispatchAck,
    TransportDispatchRequest,
    TransportPartnerConfig,
)
from app.ports.whatsapp import WhatsAppMessage, WhatsAppReceipt


class FakePaymentGatewayAdapter:
    """In-memory deterministic payment gateway implementing PaymentGatewayPort."""

    def __init__(self) -> None:
        self.orders: dict[str, PaymentOrderResponse] = {}
        self.refunds: dict[str, RefundResponse] = {}
        self.payments: dict[str, GatewayPaymentRecord] = {}

    def seed_payment(self, record: GatewayPaymentRecord) -> None:
        self.payments[record.provider_payment_id] = record

    async def create_order(self, request: PaymentOrderRequest) -> PaymentOrderResponse:
        if request.amount_paise <= 0:
            raise ValueError("amount_paise must be positive")
        if request.idempotency_key in self.orders:
            cached = self.orders[request.idempotency_key]
            if cached.amount_paise != request.amount_paise or cached.currency != request.currency:
                raise ValueError("Idempotency key reused with mismatched order payload")
            return cached
        response = PaymentOrderResponse(
            provider_order_id=f"order_fake_{len(self.orders) + 1:06d}",
            amount_paise=request.amount_paise,
            currency=request.currency,
            status="created",
        )
        self.orders[request.idempotency_key] = response
        return response

    async def create_refund(self, request: RefundRequest) -> RefundResponse:
        if request.amount_paise <= 0:
            raise ValueError("amount_paise must be positive")
        if request.idempotency_key in self.refunds:
            cached = self.refunds[request.idempotency_key]
            if cached.amount_paise != request.amount_paise:
                raise ValueError("Idempotency key reused with mismatched refund payload")
            return cached
        response = RefundResponse(
            provider_refund_id=f"rfnd_fake_{len(self.refunds) + 1:06d}",
            amount_paise=request.amount_paise,
            status="processed",
        )
        self.refunds[request.idempotency_key] = response
        return response

    async def fetch_payment(self, provider_payment_id: str) -> GatewayPaymentRecord | None:
        return self.payments.get(provider_payment_id)

    def verify_webhook_signature(self, raw_body: bytes, signature: str, secret: str) -> bool:
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)


class FakeSmsProviderAdapter:
    """In-memory SMS adapter implementing SmsProviderPort."""

    def __init__(self) -> None:
        self.sent: list[SmsMessage] = []

    async def send_sms(self, message: SmsMessage) -> SmsDeliveryReceipt:
        self.sent.append(message)
        return SmsDeliveryReceipt(
            provider="fake_sms",
            provider_message_id=f"sms_fake_{len(self.sent):06d}",
            accepted=True,
        )


class FakePushNotificationAdapter:
    """In-memory Push adapter implementing PushNotificationPort."""

    def __init__(self) -> None:
        self.sent: list[PushMessage] = []

    async def send_push(self, message: PushMessage) -> PushReceipt:
        self.sent.append(message)
        return PushReceipt(
            provider="fake_fcm",
            message_id=f"push_fake_{len(self.sent):06d}",
            accepted=True,
        )


class FakeEmailProviderAdapter:
    """In-memory Email adapter implementing EmailProviderPort."""

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def send_email(self, message: EmailMessage) -> EmailReceipt:
        self.sent.append(message)
        return EmailReceipt(
            provider="fake_ses",
            message_id=f"email_fake_{len(self.sent):06d}",
            accepted=True,
        )


class FakeWhatsAppProviderAdapter:
    """In-memory WhatsApp adapter implementing WhatsAppProviderPort."""

    def __init__(self) -> None:
        self.sent: list[WhatsAppMessage] = []

    async def send_template(self, message: WhatsAppMessage) -> WhatsAppReceipt:
        self.sent.append(message)
        return WhatsAppReceipt(
            provider="fake_whatsapp",
            message_id=f"wa_fake_{len(self.sent):06d}",
            accepted=True,
        )


class FakeGeoRoutingAdapter:
    """Deterministic Haversine geo-routing adapter implementing GeoRoutingPort."""

    async def estimate_route(self, origin: GeoPoint, destination: GeoPoint) -> RouteEstimate:
        earth_radius_m = 6_371_000.0
        lat1, lat2 = math.radians(origin.lat), math.radians(destination.lat)
        dlat = math.radians(destination.lat - origin.lat)
        dlng = math.radians(destination.lng - origin.lng)
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
        distance_m = int(round(2 * earth_radius_m * math.asin(math.sqrt(a))))
        # Assume 36 km/h (10 m/s) average urban ambulance speed
        duration_s = max(60, distance_m // 10)
        return RouteEstimate(
            distance_meters=distance_m,
            duration_seconds=duration_s,
            provider="fake_geo",
        )


class FakeTransportPartnerAdapter:
    """Deterministic fake ExternalTransportPartnerPort adapter for failover & SLA tests."""

    def __init__(self) -> None:
        self.dispatches: list[tuple[TransportPartnerConfig, TransportDispatchRequest]] = []
        self.tracking_updates: list[tuple[str, str, str, int | None]] = []
        self.vendor_overrides: dict[str, dict[str, object]] = {}

    def configure_vendor(
        self,
        vendor_code: str,
        *,
        confirmed: bool = True,
        eta_minutes: int | None = 10,
        elapsed_seconds: int = 12,
        live_tracking_url: str | None = None,
        failure_reason: str | None = None,
    ) -> None:
        self.vendor_overrides[vendor_code] = {
            "confirmed": confirmed,
            "eta_minutes": eta_minutes,
            "elapsed_seconds": elapsed_seconds,
            "live_tracking_url": live_tracking_url,
            "failure_reason": failure_reason,
        }

    async def request_dispatch(
        self,
        *,
        partner: TransportPartnerConfig,
        req: TransportDispatchRequest,
    ) -> TransportDispatchAck:
        self.dispatches.append((partner, req))
        ov = self.vendor_overrides.get(partner.vendor_code, {})
        confirmed = bool(ov.get("confirmed", True))
        eta_raw = ov.get("eta_minutes", 10)
        eta = int(eta_raw) if isinstance(eta_raw, int) else None
        elapsed_raw = ov.get("elapsed_seconds", 12)
        elapsed = int(elapsed_raw) if isinstance(elapsed_raw, int) else 12
        ref = f"{partner.vendor_code}-{str(req.escalation_id)[:8]}" if confirmed else None
        url_raw = ov.get("live_tracking_url")
        url = (
            str(url_raw)
            if isinstance(url_raw, str)
            else (f"https://track.partner.local/{ref}" if confirmed else None)
        )
        fail_raw = ov.get("failure_reason")
        return TransportDispatchAck(
            vendor_code=partner.vendor_code,
            confirmed=confirmed,
            partner_dispatch_ref=ref,
            reported_eta_minutes=eta,
            live_tracking_url=url,
            channel_used=partner.channel,
            elapsed_seconds=elapsed,
            failure_reason=str(fail_raw) if isinstance(fail_raw, str) else None,
        )

    async def ingest_tracking_update(
        self,
        *,
        vendor_code: str,
        partner_dispatch_ref: str,
        live_tracking_url: str,
        eta_minutes: int | None = None,
    ) -> bool:
        if not live_tracking_url.startswith(("https://", "http://")):
            return False
        self.tracking_updates.append(
            (vendor_code, partner_dispatch_ref, live_tracking_url, eta_minutes)
        )
        return True


class FakeObjectStorageAdapter:
    """In-memory presigned URL & object byte store implementing ObjectStoragePort."""

    def __init__(self) -> None:
        self.uploads: list[PresignedUpload] = []
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put_object(
        self,
        object_key: str,
        data: bytes,
        content_type: str,
    ) -> None:
        self.objects[object_key] = (bytes(data), content_type)

    async def create_presigned_upload(
        self,
        object_key: str,
        content_type: str,
        expires_in_seconds: int = 300,
    ) -> PresignedUpload:
        upload = PresignedUpload(
            object_key=object_key,
            upload_url=f"https://fake-s3.local/upload/{object_key}?ct={content_type}",
            expires_in_seconds=expires_in_seconds,
        )
        self.uploads.append(upload)
        return upload

    async def create_presigned_download(
        self,
        object_key: str,
        expires_in_seconds: int = 300,
    ) -> str:
        return f"https://fake-s3.local/download/{object_key}?exp={expires_in_seconds}"


class FakeSecretsProviderAdapter:
    """In-memory secrets adapter implementing SecretsProviderPort."""

    def __init__(self, initial: dict[str, str] | None = None) -> None:
        self._store: dict[str, str] = dict(initial or {})

    def get_secret(self, name: str) -> str:
        if name not in self._store:
            raise KeyError(f"Secret not found: {name}")
        return self._store[name]


class FakeLlmProviderAdapter:
    """Deterministic LLM adapter implementing LlmProviderPort."""

    def __init__(self) -> None:
        self.prompts: list[LlmPrompt] = []

    async def complete(self, prompt: LlmPrompt) -> LlmCompletion:
        self.prompts.append(prompt)
        return LlmCompletion(
            provider="fake_llm",
            model="fake-v1",
            text=f"ack:{prompt.user_prompt[:64]}",
        )


class FakeOAuthAdapter:
    """Deterministic in-memory OAuth adapter implementing OAuthProviderPort."""

    def __init__(self, initial: dict[str, OAuthIdentity] | None = None) -> None:
        self._tokens: dict[str, OAuthIdentity] = dict(initial or {})

    def register_token(self, id_token: str, identity: OAuthIdentity) -> None:
        self._tokens[id_token] = identity

    async def verify_id_token(self, id_token: str) -> OAuthIdentity:
        token = id_token.strip()
        if token not in self._tokens:
            raise OAuthVerificationError("Invalid or unknown Google ID token")
        return self._tokens[token]
