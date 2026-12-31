"""Dependency-injection composition root wiring Ports -> Adapters (ADR-007, ADR-009)."""

from __future__ import annotations

from dataclasses import dataclass

from app.adapters.fake import (
    FakeEmailProviderAdapter,
    FakeGeoRoutingAdapter,
    FakeLlmProviderAdapter,
    FakeOAuthAdapter,
    FakeObjectStorageAdapter,
    FakePaymentGatewayAdapter,
    FakePushNotificationAdapter,
    FakeSecretsProviderAdapter,
    FakeSmsProviderAdapter,
    FakeTransportPartnerAdapter,
    FakeWhatsAppProviderAdapter,
)
from app.adapters.fcm import FcmPushAdapter
from app.adapters.google_maps import GoogleMapsGeoAdapter
from app.adapters.google_oauth import GoogleOAuthAdapter
from app.adapters.msg91 import Msg91SmsAdapter
from app.adapters.razorpay import RazorpayPaymentAdapter
from app.adapters.s3 import S3ObjectStorageAdapter
from app.adapters.secrets import AwsSecretsManagerAdapter
from app.adapters.ses import SesEmailAdapter
from app.adapters.transport_partner import HybridTransportPartnerAdapter
from app.adapters.whatsapp import WhatsAppCloudAdapter
from app.ports import (
    EmailProviderPort,
    ExternalTransportPartnerPort,
    GeoRoutingPort,
    LlmProviderPort,
    OAuthProviderPort,
    ObjectStoragePort,
    PaymentGatewayPort,
    PushNotificationPort,
    SecretsProviderPort,
    SmsProviderPort,
    WhatsAppProviderPort,
)
from app.settings import Settings


@dataclass(frozen=True, slots=True)
class PortsContainer:
    """Holds all wired hexagonal ports for injection into module services."""

    payment: PaymentGatewayPort
    sms: SmsProviderPort
    push: PushNotificationPort
    email: EmailProviderPort
    whatsapp: WhatsAppProviderPort
    geo: GeoRoutingPort
    transport_partner: ExternalTransportPartnerPort
    storage: ObjectStoragePort
    secrets: SecretsProviderPort
    llm: LlmProviderPort
    oauth: OAuthProviderPort


def build_container(settings: Settings) -> PortsContainer:
    """Wire concrete adapters according to settings.adapter_mode."""
    if settings.adapter_mode == "fake":
        return PortsContainer(
            payment=FakePaymentGatewayAdapter(),
            sms=FakeSmsProviderAdapter(),
            push=FakePushNotificationAdapter(),
            email=FakeEmailProviderAdapter(),
            whatsapp=FakeWhatsAppProviderAdapter(),
            geo=FakeGeoRoutingAdapter(),
            transport_partner=FakeTransportPartnerAdapter(),
            storage=FakeObjectStorageAdapter(),
            secrets=FakeSecretsProviderAdapter(initial={"JWT_SECRET": settings.jwt_secret}),
            llm=FakeLlmProviderAdapter(),
            oauth=FakeOAuthAdapter(),
        )
    sms = Msg91SmsAdapter(auth_key=settings.msg91_auth_key, sender_id=settings.msg91_sender_id)
    storage = S3ObjectStorageAdapter(
        bucket_name=settings.aws_s3_bucket_documents, region_name=settings.aws_region
    )
    push = FcmPushAdapter(
        project_id=settings.fcm_project_id, bearer_token=settings.fcm_bearer_token
    )
    email = SesEmailAdapter(sender_email=settings.ses_sender_email, region_name=settings.aws_region)
    whatsapp = WhatsAppCloudAdapter(
        phone_number_id=settings.whatsapp_phone_number_id,
        access_token=settings.whatsapp_access_token,
    )
    geo = GoogleMapsGeoAdapter(api_key=settings.google_maps_api_key)
    transport_partner = HybridTransportPartnerAdapter(
        whatsapp_port=whatsapp,
        sms_port=sms,
        api_key=settings.transport_partner_api_key,
    )
    payment = RazorpayPaymentAdapter(
        key_id=settings.razorpay_key_id,
        key_secret=settings.razorpay_key_secret,
    )
    oauth = GoogleOAuthAdapter(client_id=settings.google_oauth_client_id)
    secrets = AwsSecretsManagerAdapter(region_name=settings.aws_region)
    return PortsContainer(
        payment=payment,
        sms=sms,
        push=push,
        email=email,
        whatsapp=whatsapp,
        geo=geo,
        transport_partner=transport_partner,
        storage=storage,
        secrets=secrets,
        llm=FakeLlmProviderAdapter(),
        oauth=oauth,
    )
