"""Comprehensive behavior-verifying tests for all hexagonal production & shared-state adapters."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from unittest.mock import MagicMock

import httpx
import pytest

from app.adapters.transport_partner.adapter import HybridTransportPartnerAdapter
from app.ports.transport_partner import (
    TransportDispatchChannel,
    TransportDispatchRequest,
    TransportPartnerConfig,
)
from app.adapters.fake.shared_state import (
    InMemoryJtiDenylist,
    InMemoryOtpStore,
    InMemoryRateLimiter,
)
from app.adapters.fcm.adapter import FcmPushAdapter
from app.adapters.google_maps.adapter import GoogleMapsGeoAdapter
from app.adapters.google_oauth.adapter import GoogleOAuthAdapter
from app.adapters.msg91.adapter import Msg91SmsAdapter
from app.adapters.razorpay.adapter import RazorpayGatewayError, RazorpayPaymentAdapter
from app.adapters.redis import adapters as redis_mod
from app.adapters.s3.adapter import S3ObjectStorageAdapter
from app.adapters.ses.adapter import SesEmailAdapter
from app.adapters.whatsapp.adapter import WhatsAppCloudAdapter
from app.ports.email import EmailMessage
from app.ports.geo import GeoPoint
from app.ports.oauth import OAuthVerificationError
from app.ports.payment import PaymentOrderRequest, RefundRequest
from app.ports.push import PushMessage
from app.ports.sms import SmsMessage
from app.ports.whatsapp import WhatsAppMessage


class _FakePipe:
    def __init__(self, store: dict[str, str]) -> None:
        self._store = store
        self._ops: list[tuple[str, str]] = []

    def incr(self, key: str) -> None:
        self._ops.append(("incr", key))

    def expire(self, key: str, _ttl: int, nx: bool = False) -> None:
        self._ops.append(("expire", key))

    async def execute(self) -> list[int]:
        out: list[int] = []
        for op, key in self._ops:
            if op == "incr":
                nxt = int(self._store.get(key, "0")) + 1
                self._store[key] = str(nxt)
                out.append(nxt)
            else:
                out.append(1)
        return out


class _FakePubSub:
    def __init__(self, queue: asyncio.Queue[dict[str, object]]) -> None:
        self._queue = queue
        self.subscribed: set[str] = set()
        self.closed = False

    async def subscribe(self, channel: str) -> None:
        self.subscribed.add(channel)

    async def unsubscribe(self, channel: str) -> None:
        self.subscribed.discard(channel)

    async def get_message(
        self, *, ignore_subscribe_messages: bool = True, timeout: float = 0.5
    ) -> dict[str, object] | None:
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=min(timeout, 0.05))
        except TimeoutError:
            return None

    async def aclose(self) -> None:
        self.closed = True


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.pub_queue: asyncio.Queue[dict[str, object]] = asyncio.Queue()
        self.ps = _FakePubSub(self.pub_queue)
        self.closed = False

    def pipeline(self) -> _FakePipe:
        return _FakePipe(self.store)

    async def ping(self) -> bool:
        return True

    async def set(self, key: str, val: str, ex: int | None = None) -> None:
        self.store[key] = val

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def delete(self, *keys: str) -> int:
        cnt = 0
        for k in keys:
            if k in self.store:
                del self.store[k]
                cnt += 1
        return cnt

    async def publish(self, channel: str, data: str) -> int:
        await self.pub_queue.put({"type": "message", "channel": channel, "data": data})
        return 1

    def pubsub(self) -> _FakePubSub:
        return self.ps

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_redis_shared_state_and_pubsub_adapters(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeRedis()
    monkeypatch.setattr(redis_mod, "_make_redis", lambda _url: fake)

    rl = redis_mod.RedisRateLimiter("redis://localhost:6379/0")
    assert await rl.ping() is True
    assert await rl.allow("ip1", 2, 60) is True
    assert await rl.allow("ip1", 2, 60) is True
    assert await rl.allow("ip1", 2, 60) is False
    await rl.close()
    assert fake.closed is True

    jti = redis_mod.RedisJtiDenylist("redis://localhost:6379/0")
    assert await jti.is_revoked("j1") is False
    await jti.revoke("j1", 300)
    assert await jti.is_revoked("j1") is True
    await jti.close()

    otp = redis_mod.RedisOtpStore("redis://localhost:6379/0")
    await otp.save_challenge("+919876543210", '{"otp":"hash"}', 300)
    assert await otp.get_challenge("+919876543210") == '{"otp":"hash"}'
    assert await otp.check_and_record_send("+919876543210", 1, 60) is True
    assert await otp.check_and_record_send("+919876543210", 1, 60) is False
    assert await otp.get_failed_attempts("req-1") == 0
    assert await otp.increment_failed_attempts("req-1", 300) == 1
    assert await otp.get_failed_attempts("req-1") == 1
    await otp.delete_challenge("+919876543210")
    assert await otp.get_challenge("+919876543210") is None
    await otp.close()

    ps = redis_mod.RedisRealtimePubSub("redis://localhost:6379/0")
    q1 = await ps.subscribe("tenant:t1:dispatch")
    q2 = await ps.subscribe("tenant:t1:dispatch")
    await ps.publish("tenant:t1:dispatch", {"event": "trip.assigned"})
    # Also exercise malformed JSON & non-dict payloads in pump
    await fake.pub_queue.put(
        {"type": "message", "channel": "av:ws:tenant:t1:dispatch", "data": "{bad-json"}
    )
    await fake.pub_queue.put(
        {"type": "message", "channel": "av:ws:tenant:t1:dispatch", "data": "[1,2,3]"}
    )
    msg1 = await asyncio.wait_for(q1.get(), timeout=1.0)
    msg2 = await asyncio.wait_for(q2.get(), timeout=1.0)
    assert msg1 == {"event": "trip.assigned"}
    assert msg2 == {"event": "trip.assigned"}
    await ps.unsubscribe("tenant:t1:dispatch", q1)
    await ps.unsubscribe("tenant:t1:dispatch", q2)
    await ps.close()


@pytest.mark.asyncio
async def test_inmemory_shared_state_edge_cases() -> None:
    rl = InMemoryRateLimiter(max_buckets=1)
    assert await rl.allow("k1", 1, 60) is True
    assert await rl.allow("k1", 1, 60) is False
    assert await rl.allow("k2", 1, 60) is True

    jti = InMemoryJtiDenylist()
    await jti.revoke("j-exp", ttl_seconds=1)
    assert await jti.is_revoked("j-exp") is True
    jti._revoked["j-exp"] = 0.0
    assert await jti.is_revoked("j-exp") is False

    otp = InMemoryOtpStore()
    await otp.save_challenge("+911", "{}", ttl_seconds=60)
    assert await otp.get_challenge("+911") == "{}"
    assert await otp.check_and_record_send("+911", 1, 60) is True
    assert await otp.check_and_record_send("+911", 1, 60) is False
    assert await otp.increment_failed_attempts("r1", 60) == 1
    assert await otp.get_failed_attempts("r1") == 1
    await otp.delete_challenge("+911")
    assert await otp.get_challenge("+911") is None


@pytest.mark.asyncio
async def test_razorpay_adapter_all_paths() -> None:
    with pytest.raises(ValueError):
        RazorpayPaymentAdapter(key_id="", key_secret="sec")
    with pytest.raises(ValueError):
        RazorpayPaymentAdapter(key_id="k", key_secret="sec", base_url="http://insecure")

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/orders"):
            return httpx.Response(
                200, json={"id": "order_1", "amount": 50000, "currency": "INR", "status": "created"}
            )
        if req.url.path.endswith("/payments/pay_ok/refund"):
            return httpx.Response(
                200, json={"id": "rfnd_1", "amount": 50000, "status": "processed"}
            )
        if req.url.path.endswith("/payments/pay_ok"):
            return httpx.Response(
                200, json={"id": "pay_ok", "amount": 50000, "currency": "INR", "status": "captured"}
            )
        if req.url.path.endswith("/payments/pay_missing"):
            return httpx.Response(404, json={"error": "not found"})
        if req.url.path.endswith("/payments/pay_500"):
            return httpx.Response(500, text="server error")
        if req.url.path.endswith("/payments/pay_bad"):
            return httpx.Response(200, json={"bad": True})
        return httpx.Response(500, text="unexpected")

    client = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    adapter = RazorpayPaymentAdapter(key_id="rzp_test_1", key_secret="sec_1", http_client=client)

    with pytest.raises(ValueError):
        await adapter.create_order(
            PaymentOrderRequest(
                amount_paise=0, currency="INR", receipt_id="r1", idempotency_key="k1"
            )
        )
    order = await adapter.create_order(
        PaymentOrderRequest(
            amount_paise=50000, currency="INR", receipt_id="r1", idempotency_key="k1"
        )
    )
    assert order.provider_order_id == "order_1"

    with pytest.raises(ValueError):
        await adapter.create_refund(
            RefundRequest(
                provider_payment_id="pay_ok", amount_paise=0, reason="x", idempotency_key="k"
            )
        )
    with pytest.raises(ValueError):
        await adapter.fetch_payment("bad/id/../x")

    rf = await adapter.create_refund(
        RefundRequest(
            provider_payment_id="pay_ok", amount_paise=50000, reason="dup", idempotency_key="k2"
        )
    )
    assert rf.provider_refund_id == "rfnd_1"

    rec = await adapter.fetch_payment("pay_ok")
    assert rec is not None and rec.status == "captured"
    assert await adapter.fetch_payment("pay_missing") is None
    with pytest.raises(RazorpayGatewayError):
        await adapter.fetch_payment("pay_500")
    with pytest.raises(RazorpayGatewayError):
        await adapter.fetch_payment("pay_bad")

    raw = b'{"event":"payment.captured"}'
    sig = hmac.new(b"wh_sec", raw, hashlib.sha256).hexdigest()
    assert adapter.verify_webhook_signature(raw, sig, "wh_sec") is True
    assert adapter.verify_webhook_signature(raw, "", "wh_sec") is False
    await client.aclose()


@pytest.mark.asyncio
async def test_google_oauth_msg91_fcm_whatsapp_maps_adapters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    future_exp = str(int(time.time()) + 3600)
    past_exp = str(int(time.time()) - 60)
    orig_async_client = httpx.AsyncClient

    def _make_client_factory(handler: object) -> object:
        class _Client(orig_async_client):  # type: ignore[valid-type,misc]
            def __init__(self, *args: object, **kwargs: object) -> None:
                kwargs["transport"] = httpx.MockTransport(handler)  # type: ignore[arg-type]
                super().__init__(*args, **kwargs)

        return _Client

    # 1. Google OAuth
    with pytest.raises(ValueError):
        GoogleOAuthAdapter(client_id="")
    with pytest.raises(ValueError):
        GoogleOAuthAdapter(client_id="cid", tokeninfo_url="http://bad")

    oauth = GoogleOAuthAdapter(client_id="cid-123")
    with pytest.raises(OAuthVerificationError):
        await oauth.verify_id_token("short")

    def _oauth_ok(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "iss": "https://accounts.google.com",
                "aud": "cid-123",
                "sub": "sub-1",
                "email": "doc@hospital.in",
                "email_verified": "true",
                "name": "Dr. Kaur",
                "exp": future_exp,
            },
        )

    monkeypatch.setattr(httpx, "AsyncClient", _make_client_factory(_oauth_ok))
    ident = await oauth.verify_id_token("x" * 30)
    assert ident.email == "doc@hospital.in" and ident.email_verified is True

    for bad_resp in (
        httpx.Response(400, json={"error": "bad"}),
        httpx.Response(200, text="not-json"),
        httpx.Response(200, json=["list"]),
        httpx.Response(200, json={"iss": "evil", "aud": "cid-123", "exp": future_exp}),
        httpx.Response(
            200, json={"iss": "https://accounts.google.com", "aud": "wrong", "exp": future_exp}
        ),
        httpx.Response(
            200, json={"iss": "https://accounts.google.com", "aud": "cid-123", "exp": "nan"}
        ),
        httpx.Response(
            200, json={"iss": "https://accounts.google.com", "aud": "cid-123", "exp": past_exp}
        ),
        httpx.Response(
            200,
            json={"iss": "https://accounts.google.com", "aud": "cid-123", "exp": future_exp},
        ),
    ):

        def _bad_handler(_r: httpx.Request, br: httpx.Response = bad_resp) -> httpx.Response:
            return br

        monkeypatch.setattr(httpx, "AsyncClient", _make_client_factory(_bad_handler))
        with pytest.raises(OAuthVerificationError):
            await oauth.verify_id_token("x" * 30)

    # 2. MSG91 SMS
    with pytest.raises(ValueError):
        Msg91SmsAdapter(auth_key="")
    sms = Msg91SmsAdapter(auth_key="k1", max_retries=1)
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_client_factory(lambda _r: httpx.Response(200, json={"request_id": "m1"})),
    )
    r_sms = await sms.send_sms(
        SmsMessage(phone_e164="+919876543210", template_id="t1", variables={})
    )
    assert r_sms.accepted is True and r_sms.provider_message_id == "m1"

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_client_factory(lambda _r: httpx.Response(503, text="down")),
    )
    with pytest.raises(RuntimeError):
        await sms.send_sms(SmsMessage(phone_e164="+919876543210", template_id="t1", variables={}))

    # 3. FCM Push
    with pytest.raises(ValueError):
        FcmPushAdapter(project_id="", bearer_token="")
    fcm = FcmPushAdapter(project_id="p1", bearer_token="tok")
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_client_factory(lambda _r: httpx.Response(200, json={"name": "projects/p1/m1"})),
    )
    r_fcm = await fcm.send_push(PushMessage(device_token="dt1", title="Alert", body="Go", data={}))
    assert r_fcm.accepted is True and r_fcm.message_id == "projects/p1/m1"

    # 4. WhatsApp Cloud
    with pytest.raises(ValueError):
        WhatsAppCloudAdapter(phone_number_id="", access_token="")
    wa = WhatsAppCloudAdapter(phone_number_id="123", access_token="tok")
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_client_factory(
            lambda _r: httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})
        ),
    )
    r_wa = await wa.send_template(
        WhatsAppMessage(
            phone_e164="+919876543210", template_name="vitals", locale="en", parameters={"a": "1"}
        )
    )
    assert r_wa.accepted is True and r_wa.message_id == "wamid.1"

    # 5. Google Maps Geo
    with pytest.raises(ValueError):
        GoogleMapsGeoAdapter(api_key="")
    gmaps = GoogleMapsGeoAdapter(api_key="k1")
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        _make_client_factory(
            lambda _r: httpx.Response(
                200,
                json={
                    "status": "OK",
                    "rows": [
                        {
                            "elements": [
                                {
                                    "status": "OK",
                                    "distance": {"value": 4500},
                                    "duration": {"value": 600},
                                }
                            ]
                        }
                    ],
                },
            )
        ),
    )
    est = await gmaps.estimate_route(GeoPoint(lat=30.74, lng=76.78), GeoPoint(lat=30.76, lng=76.77))
    assert est.distance_meters == 4500 and est.duration_seconds == 600


@pytest.mark.asyncio
async def test_s3_ses_and_hybrid_transport_partner_adapters(monkeypatch: pytest.MonkeyPatch) -> None:
    import boto3
    from uuid import uuid4

    fake_s3 = MagicMock()
    fake_s3.generate_presigned_url.return_value = "https://s3.ap-south-1.amazonaws.com/signed"
    fake_ses = MagicMock()
    fake_ses.send_email.return_value = {"MessageId": "ses-99"}

    def _fake_boto(service: str, **_kwargs: object) -> MagicMock:
        return fake_s3 if service == "s3" else fake_ses

    monkeypatch.setattr(boto3, "client", _fake_boto)

    with pytest.raises(ValueError):
        S3ObjectStorageAdapter(bucket_name="")
    s3 = S3ObjectStorageAdapter(bucket_name="sc-docs", region_name="ap-south-1")
    up = await s3.create_presigned_upload(
        object_key="kyc/doc.pdf", content_type="application/pdf", expires_in_seconds=300
    )
    assert up.upload_url.startswith("https://s3.")
    assert (await s3.create_presigned_download(object_key="kyc/doc.pdf")).startswith("https://s3.")

    with pytest.raises(ValueError):
        SesEmailAdapter(sender_email="")
    ses = SesEmailAdapter(region_name="ap-south-1", sender_email="noreply@shravncare.in")
    r_em = await ses.send_email(
        EmailMessage(
            to_address="admin@hosp.in",
            subject="Invoice",
            body_text="Paid",
            body_html="<p>Paid</p>",
        )
    )
    assert r_em.accepted is True and r_em.message_id == "ses-99"

    # HybridTransportPartnerAdapter (REST/Webhook + WhatsApp/Phone fallback)
    from app.adapters.fake.adapters import FakeSmsProviderAdapter, FakeWhatsAppProviderAdapter

    wa_fake = FakeWhatsAppProviderAdapter()
    sms_fake = FakeSmsProviderAdapter()

    class _MockAsyncClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> _MockAsyncClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            pass

        async def post(self, url: str, **_kwargs: object) -> httpx.Response:
            if "fail" in url:
                return httpx.Response(503, text="down")
            return httpx.Response(
                200,
                json={
                    "dispatch_ref": "PARTNER-101",
                    "confirmed": True,
                    "eta_minutes": 9,
                    "tracking_url": "https://track.partner.in/live/101",
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", _MockAsyncClient)
    adapter = HybridTransportPartnerAdapter(
        whatsapp_port=wa_fake,
        sms_port=sms_fake,
        api_key="test-key",
    )
    req = TransportDispatchRequest(
        escalation_id=uuid4(),
        tenant_id=uuid4(),
        patient_name="Smt. Kamla",
        pickup_address="Sector 15, Chandigarh",
        pickup_lat=30.73,
        pickup_lng=76.78,
        drop_address="PGIMER ER",
        drop_lat=30.76,
        drop_lng=76.77,
        clinical_summary="SpO2 88%",
        family_whatsapp_e164="+919876543210",
        routing_mode="after_hours_automated_dual_vendor",
    )
    cfg_rest = TransportPartnerConfig(
        vendor_code="vendor_a",
        vendor_name="Vendor A",
        tier="primary",
        channel=TransportDispatchChannel.REST_WEBHOOK,
        endpoint_url="https://partner.example/dispatch",
        whatsapp_e164="+919900000001",
    )
    ack_ok = await adapter.request_dispatch(partner=cfg_rest, req=req)
    assert ack_ok.confirmed is True
    assert ack_ok.reported_eta_minutes == 9
    assert ack_ok.live_tracking_url == "https://track.partner.in/live/101"

    # REST failure falls back cleanly to WhatsApp/Phone channel
    cfg_fail = TransportPartnerConfig(
        vendor_code="vendor_fail",
        vendor_name="Vendor Fail",
        tier="primary",
        channel=TransportDispatchChannel.REST_WEBHOOK,
        endpoint_url="https://partner.example/fail",
        whatsapp_e164="+919900000002",
        phone_e164="+919900000002",
    )
    ack_fb = await adapter.request_dispatch(partner=cfg_fail, req=req)
    assert ack_fb.confirmed is False
    assert ack_fb.channel_used == TransportDispatchChannel.REST_WEBHOOK

    cfg_wa = TransportPartnerConfig(
        vendor_code="vendor_wa",
        vendor_name="Vendor WA",
        tier="secondary",
        channel=TransportDispatchChannel.WHATSAPP_PHONE_FALLBACK,
        endpoint_url=None,
        whatsapp_e164="+919900000002",
        phone_e164="+919900000002",
    )
    ack_wa = await adapter.request_dispatch(partner=cfg_wa, req=req)
    assert ack_wa.confirmed is True
    assert ack_wa.channel_used == TransportDispatchChannel.WHATSAPP_PHONE_FALLBACK

    # Direct WhatsApp fallback partner
    cfg_wa = TransportPartnerConfig(
        vendor_code="vendor_wa",
        vendor_name="Vendor WA",
        tier="secondary",
        channel=TransportDispatchChannel.WHATSAPP_PHONE_FALLBACK,
        whatsapp_e164="+919900000003",
        phone_e164="+919900000003",
    )
    ack_wa = await adapter.request_dispatch(partner=cfg_wa, req=req)
    assert ack_wa.confirmed is True
    assert await adapter.ingest_tracking_update(
        vendor_code="vendor_a",
        partner_dispatch_ref="PARTNER-101",
        live_tracking_url="https://track.partner.in/live/updated",
    ) is True
    assert await adapter.ingest_tracking_update(
        vendor_code="vendor_a",
        partner_dispatch_ref="PARTNER-101",
        live_tracking_url="ftp://invalid",
    ) is False
    assert adapter._tracking_urls["vendor_a:PARTNER-101"] == (
        "https://track.partner.in/live/updated"
    )
