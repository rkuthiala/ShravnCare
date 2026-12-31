"""Hexagonal port interfaces for all external touchpoints (ADR-007, ADR-009)."""

from app.ports.email import EmailMessage, EmailProviderPort, EmailReceipt
from app.ports.geo import GeoPoint, GeoRoutingPort, RouteEstimate
from app.ports.llm import LlmCompletion, LlmPrompt, LlmProviderPort
from app.ports.oauth import OAuthIdentity, OAuthProviderPort
from app.ports.payment import (
    PaymentGatewayPort,
    PaymentOrderRequest,
    PaymentOrderResponse,
    RefundRequest,
    RefundResponse,
)
from app.ports.push import PushMessage, PushNotificationPort, PushReceipt
from app.ports.secrets import SecretsProviderPort
from app.ports.shared_state import (
    JtiDenylistPort,
    OtpStorePort,
    RateLimiterPort,
)
from app.ports.sms import SmsDeliveryReceipt, SmsMessage, SmsProviderPort
from app.ports.storage import ObjectStoragePort, PresignedUpload
from app.ports.transport_partner import (
    ExternalTransportPartnerPort,
    TransportDispatchAck,
    TransportDispatchChannel,
    TransportDispatchRequest,
    TransportPartnerConfig,
)
from app.ports.whatsapp import WhatsAppMessage, WhatsAppProviderPort, WhatsAppReceipt

__all__ = [
    "EmailMessage",
    "EmailProviderPort",
    "EmailReceipt",
    "ExternalTransportPartnerPort",
    "GeoPoint",
    "GeoRoutingPort",
    "JtiDenylistPort",
    "LlmCompletion",
    "LlmPrompt",
    "LlmProviderPort",
    "OAuthIdentity",
    "OAuthProviderPort",
    "ObjectStoragePort",
    "OtpStorePort",
    "PaymentGatewayPort",
    "PaymentOrderRequest",
    "PaymentOrderResponse",
    "PresignedUpload",
    "PushMessage",
    "PushNotificationPort",
    "PushReceipt",
    "RateLimiterPort",
    "RefundRequest",
    "RefundResponse",
    "RouteEstimate",
    "SecretsProviderPort",
    "SmsDeliveryReceipt",
    "SmsMessage",
    "SmsProviderPort",
    "TransportDispatchAck",
    "TransportDispatchChannel",
    "TransportDispatchRequest",
    "TransportPartnerConfig",
    "WhatsAppMessage",
    "WhatsAppProviderPort",
    "WhatsAppReceipt",
]
