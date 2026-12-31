"""Deterministic in-memory fake adapters for offline & block-verification testing."""

from app.adapters.fake.adapters import (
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

__all__ = [
    "FakeEmailProviderAdapter",
    "FakeGeoRoutingAdapter",
    "FakeLlmProviderAdapter",
    "FakeOAuthAdapter",
    "FakeObjectStorageAdapter",
    "FakePaymentGatewayAdapter",
    "FakePushNotificationAdapter",
    "FakeSecretsProviderAdapter",
    "FakeSmsProviderAdapter",
    "FakeTransportPartnerAdapter",
    "FakeWhatsAppProviderAdapter",
]
