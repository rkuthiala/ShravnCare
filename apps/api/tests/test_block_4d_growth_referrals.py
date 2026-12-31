"""Block 4D tests: Unserviced demand tracker & anti-spam operator referral engine."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.adapters.fake.adapters import (
    FakeEmailProviderAdapter,
    FakePushNotificationAdapter,
    FakeSmsProviderAdapter,
    FakeWhatsAppProviderAdapter,
)
from app.main import create_app
from app.modules.audit.service import AuditService
from app.modules.core.expansion import ExpansionService, OperatorReferralStatus
from app.modules.notifications.consumers import NotificationOutboxConsumer, OutboxRecordDTO
from app.modules.notifications.service import NotificationsService
from app.settings import Settings


def _test_settings() -> Settings:
    return Settings(
        app_env="test",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
        jwt_secret="b" * 64,
        cors_origins="http://localhost:5173",
    )


def _auth_header(
    app_client: TestClient, *, roles: tuple[str, ...], user_id: UUID | None = None
) -> dict[str, str]:
    identity = app_client.app.state.identity_service  # type: ignore[attr-defined]
    uid = user_id or uuid4()
    pair = identity._jwt.issue_token_pair(
        user_id=uid,
        roles=roles,
        tenant_id=UUID("00000000-0000-0000-0000-000000000010"),
    )
    return {"Authorization": f"Bearer {pair.access_token}", "Idempotency-Key": str(uuid4())}


def test_anti_spam_invariants_default_off_30d_cooldown_and_permanent_opt_out() -> None:
    """Proves all 3 anti-spam conditions: toggle OFF, 30-day dedup cooldown, and permanent STOP."""
    audit = AuditService()
    expansion = ExpansionService(audit_sink=audit, auto_outreach_enabled=False)
    wa_adapter = FakeWhatsAppProviderAdapter()
    notifications = NotificationsService(
        sms_port=FakeSmsProviderAdapter(),
        push_port=FakePushNotificationAdapter(),
        email_port=FakeEmailProviderAdapter(),
        whatsapp_port=wa_adapter,
    )
    consumer = NotificationOutboxConsumer(notifications_service=notifications)

    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    admin_id = uuid4()

    # 1. Default auto_outreach_enabled=False -> saved in queue, ZERO outreach emitted
    r1 = expansion.submit_operator_referral(
        operator_name="Shivalik Ambulance",
        operator_phone="9876543210",
        city="Ambala",
        pincode="134003",
        vertical_code="seva",
        now=t0,
    )
    assert r1.referral.operator_phone == "+919876543210"
    assert r1.referral.referral_count == 1
    assert r1.referral.status == OperatorReferralStatus.NEW
    assert r1.outreach_queued is False
    assert r1.suppression_reason == "auto_outreach_disabled"
    assert r1.outbox_event is None
    assert len(expansion.list_outbox_events()) == 0

    # 2. Flip auto_outreach_enabled=True -> emits 1 outbox event & sends WA via port
    expansion.set_auto_outreach_enabled(
        enabled=True,
        actor_user_id=admin_id,
        audit_note="TRAI DLT and Meta WhatsApp template approved",
    )
    r2 = expansion.submit_operator_referral(
        operator_name="Shivalik Ambulance",
        operator_phone="+91 98765-43210",
        city="Ambala",
        pincode="134003",
        vertical_code="seva",
        now=t0 + timedelta(hours=1),
    )
    assert r2.referral.referral_count == 2
    assert r2.referral.status == OperatorReferralStatus.INVITED
    assert r2.outreach_queued is True
    assert r2.outbox_event is not None

    handled = asyncio.run(
        consumer.handle_event(
            OutboxRecordDTO(
                id=r2.outbox_event.id,
                tenant_id=r2.outbox_event.tenant_id,
                event_type=r2.outbox_event.event_type,
                payload=dict(r2.outbox_event.payload),
                created_at=t0,
            )
        )
    )
    assert handled is True

    # 3. 30-day deduplication: another user recommends same phone 5 days later -> count=3, ZERO spam
    r3 = expansion.submit_operator_referral(
        operator_name="Shivalik Ambulance",
        operator_phone="9876543210",
        city="Ambala",
        pincode="134003",
        vertical_code="seva",
        now=t0 + timedelta(days=5),
    )
    assert r3.referral.referral_count == 3
    assert r3.outreach_queued is False
    assert r3.suppression_reason == "cooldown_30d_active"
    assert r3.outbox_event is None
    assert len(expansion.list_outbox_events()) == 1

    # 3b. Cross-vertical 30-day cooldown: same phone on 'seva' 6 days later -> ZERO spam
    r3_seva = expansion.submit_operator_referral(
        operator_name="Shivalik Home Care",
        operator_phone="9876543210",
        city="Ambala",
        pincode="134003",
        vertical_code="homecare",
        now=t0 + timedelta(days=6),
    )
    assert r3_seva.outreach_queued is False
    assert r3_seva.suppression_reason == "cooldown_30d_active"

    # 4. After 30+ days, re-invite is allowed again; once ONBOARDED, never regressed to INVITED
    r4 = expansion.submit_operator_referral(
        operator_name="Shivalik Ambulance",
        operator_phone="9876543210",
        city="Ambala",
        pincode="134003",
        vertical_code="seva",
        now=t0 + timedelta(days=32),
    )
    assert r4.referral.referral_count == 4
    assert r4.outreach_queued is True
    assert r4.outbox_event is not None

    expansion.update_referral_status(
        referral_id=r4.referral.id,
        new_status=OperatorReferralStatus.ONBOARDED,
        actor_user_id=admin_id,
        actor_role="sales_executive",
        now=t0 + timedelta(days=33),
    )
    r_onboarded = expansion.submit_operator_referral(
        operator_name="Shivalik Ambulance",
        operator_phone="9876543210",
        city="Ambala",
        pincode="134003",
        vertical_code="seva",
        now=t0 + timedelta(days=70),
    )
    assert r_onboarded.referral.status == OperatorReferralStatus.ONBOARDED
    assert r_onboarded.outreach_queued is False
    assert r_onboarded.suppression_reason == "already_onboarded"

    # 5. Permanent STOP opt-out suppresses outreach forever, even after 60+ days
    expansion.record_outreach_opt_out(
        phone="9876543210",
        reason="STOP",
        actor_user_id=admin_id,
        actor_role="operator_owner",
        now=t0 + timedelta(days=71),
    )
    r5 = expansion.submit_operator_referral(
        operator_name="Shivalik Ambulance",
        operator_phone="9876543210",
        city="Ambala",
        pincode="134003",
        vertical_code="seva",
        now=t0 + timedelta(days=120),
    )
    assert r5.referral.referral_count == 6
    assert r5.referral.status == OperatorReferralStatus.OPTED_OUT
    assert r5.outreach_queued is False
    assert r5.suppression_reason == "opted_out"
    assert r5.outbox_event is None


def test_growth_and_reporting_http_endpoints_rbac_and_helplines() -> None:
    """Verifies HTTP contracts, 108/112 helplines, Sales/Master Admin RBAC, and sorting."""
    app = create_app(_test_settings())
    client = TestClient(app)

    customer_hdrs = _auth_header(client, roles=("customer",))
    sales_hdrs = _auth_header(client, roles=("sales_executive",))
    admin_hdrs = _auth_header(client, roles=("master_admin",))

    # 1. Customer logs unserviced demand -> mandatory 108/112 helplines returned
    d_res = client.post(
        "/v1/growth/unserviced-demand",
        headers=customer_hdrs,
        json={
            "vertical_code": "seva",
            "service_pillar": "skilled_nursing",
            "lat": 30.3782,
            "lng": 76.7767,
            "city": "Ambala",
            "pincode": "134003",
        },
    )
    assert d_res.status_code == 200
    body = d_res.json()
    assert body["emergency_helplines"] == ["108", "112"]
    assert "108" in body["message_en"]
    assert "108" in body["message_hi"]

    # 2. Customer submits two referrals; one gets 2 recommendations so it sorts first
    r_a1 = client.post(
        "/v1/growth/operator-referrals",
        headers={**customer_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "operator_name": "Ambala Rescue",
            "operator_phone": "9815000001",
            "city": "Ambala",
            "pincode": "134003",
            "vertical_code": "seva",
        },
    )
    assert r_a1.status_code == 200
    assert r_a1.json()["outreach_queued"] is False
    ref_a_id = r_a1.json()["id"]

    client.post(
        "/v1/growth/operator-referrals",
        headers={**customer_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "operator_name": "Ambala Rescue",
            "operator_phone": "9815000001",
            "city": "Ambala",
            "pincode": "134003",
            "vertical_code": "seva",
        },
    )
    client.post(
        "/v1/growth/operator-referrals",
        headers={**customer_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "operator_name": "Kharar Care",
            "operator_phone": "9815000002",
            "city": "Kharar",
            "pincode": "140301",
            "vertical_code": "seva",
        },
    )

    # 3. Customer is forbidden from Master Admin outreach config toggle
    assert (
        client.patch(
            "/v1/core/platform-config/auto-outreach",
            headers={**sales_hdrs, "Idempotency-Key": str(uuid4())},
            json={"enabled": True, "audit_note": "Trying as sales"},
        ).status_code
        == 403
    )

    # 4. Sales reads referrals via expansion service & updates status to CONTACTED
    items = app.state.expansion_service.list_referrals()
    assert len(items) == 2
    assert items[0].operator_name == "Ambala Rescue"
    assert items[0].referral_count == 2

    upd = client.patch(
        f"/v1/growth/operator-referrals/{ref_a_id}/status",
        headers={**sales_hdrs, "Idempotency-Key": str(uuid4())},
        json={"status": "CONTACTED"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "CONTACTED"

    # 5. Master Admin toggles auto_outreach_enabled ON with audit note
    tog = client.patch(
        "/v1/core/platform-config/auto-outreach",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={"enabled": True, "audit_note": "TRAI DLT template approved"},
    )
    assert tog.status_code == 200
    assert tog.json()["auto_outreach_enabled"] is True

    # 6. Customer cannot opt out arbitrary phone (403); Sales/Admin succeeds & locks OPTED_OUT
    opt_forbidden = client.post(
        "/v1/growth/outreach-opt-out",
        headers={**customer_hdrs, "Idempotency-Key": str(uuid4())},
        json={"phone": "9815000002", "reason": "STOP"},
    )
    assert opt_forbidden.status_code == 403

    opt = client.post(
        "/v1/growth/outreach-opt-out",
        headers={**sales_hdrs, "Idempotency-Key": str(uuid4())},
        json={"phone": "9815000002", "reason": "STOP"},
    )
    assert opt.status_code == 200
    assert opt.json()["phone"] == "+919815000002"

    # OPTED_OUT referral cannot be transitioned back to CONTACTED (422)
    ref_b_id = str([i.id for i in items if i.operator_name == "Kharar Care"][0])
    reopen = client.patch(
        f"/v1/growth/operator-referrals/{ref_b_id}/status",
        headers={**sales_hdrs, "Idempotency-Key": str(uuid4())},
        json={"status": "CONTACTED"},
    )
    assert reopen.status_code == 422
