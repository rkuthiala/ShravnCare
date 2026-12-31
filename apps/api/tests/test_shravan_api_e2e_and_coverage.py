"""Full ShravnCare API E2E, RBAC, anti-IDOR, WebSocket, Worker, and Adapter tests."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.billing.gst import GstInvoiceService
from app.modules.billing.ledger import DoubleEntryLedger
from app.modules.billing.schemas import JournalLeg, LedgerAccountKind
from app.modules.notifications.consumers import NotificationOutboxConsumer, OutboxRecordDTO
from app.modules.seva.matching import haversine_meters
from app.modules.seva.schemas import SevaSkillLevel
from app.settings import Settings
from app.worker.beat_schedule import BEAT_JOB_SPECS, build_celery_beat_schedule
from app.worker.celery_app import celery_app
from app.worker.jobs.reconciliation import InternalPaymentExpectation
from app.worker.jobs.seva_sla import run_seva_sla_sweep


def _make_settings() -> Settings:
    return Settings(
        app_env="development",
        persistence_mode="memory",
        adapter_mode="fake",
        jwt_secret="a" * 64,
        razorpay_webhook_secret="test_wh_secret_12345",
        cors_origins="http://localhost:3000",
    )


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": str(uuid4()),
    }


def _issue_token(app: object, *, roles: tuple[str, ...], tenant_id: object | None = None, org_group_id: object | None = None) -> tuple[str, str]:
    ident = app.state.identity_service  # type: ignore[attr-defined]
    tid = tenant_id or uuid4()
    uid = uuid4()
    pair = ident._jwt.issue_token_pair(
        user_id=uid,
        tenant_id=tid,
        roles=roles,
        org_group_id=org_group_id,
    )
    return pair.access_token, str(uid)


def test_health_headers_idempotency_and_zero_vahan_routes() -> None:
    app = create_app(_make_settings())
    client = TestClient(app)

    r_health = client.get("/healthz")
    assert r_health.status_code == 200
    assert r_health.headers["X-Content-Type-Options"] == "nosniff"
    assert r_health.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in r_health.headers

    r_ready = client.get("/readyz")
    assert r_ready.status_code == 200
    assert r_ready.json()["platform"] == "shravan_care"

    r_v1 = client.get("/v1/health")
    assert r_v1.status_code == 200
    assert r_v1.json()["platform"] == "shravan_care"

    # Zero ambulance/fleet/dispatch routes in OpenAPI
    paths = list(app.openapi()["paths"].keys())
    for forbidden in ("/v1/fleet", "/v1/dispatch", "/v1/booking", "/v1/public/track"):
        assert not any(p.startswith(forbidden) for p in paths)

    # Missing Idempotency-Key on mutating /v1/ route -> 400
    r_no_idem = client.post("/v1/support/tickets", json={"message": "hello world", "route_path": "/care"})
    assert r_no_idem.status_code == 400
    assert r_no_idem.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_auth_otp_google_and_dpdp_privacy_flow() -> None:
    app = create_app(_make_settings())
    client = TestClient(app)

    import app.modules.identity.otp as otp_mod
    from app.modules.identity.schemas import ActorRole

    app.state.identity_service.register_user(
        phone="+919876543210",
        name="Test Senior Care User",
        roles=(ActorRole.CUSTOMER,),
        consents=(),
    )
    # Send OTP
    orig_randbelow = otp_mod.secrets.randbelow
    otp_mod.secrets.randbelow = lambda _n: 123456  # type: ignore[assignment]
    try:
        r_send = client.post("/v1/auth/send-otp", json={"phone_e164": "+919876543210"})
    finally:
        otp_mod.secrets.randbelow = orig_randbelow  # type: ignore[assignment]
    assert r_send.status_code == 200
    req_id = r_send.json()["request_id"]
    otp_code = "123456"
    # Verify OTP
    r_ver = client.post(
        "/v1/auth/verify-otp",
        json={"phone_e164": "+919876543210", "request_id": req_id, "otp": otp_code},
    )
    assert r_ver.status_code == 200, r_ver.text
    access = r_ver.json()["access_token"]
    refresh = r_ver.json()["refresh_token"]

    # Privacy consent revoke & data request
    r_rev = client.post(
        "/v1/privacy/consents/revoke",
        headers=_headers(access),
        json={"purpose": "marketing"},
    )
    assert r_rev.status_code == 200

    r_dr = client.post(
        "/v1/privacy/data-requests",
        headers=_headers(access),
        json={"kind": "access", "reason": "DPDP export"},
    )
    assert r_dr.status_code == 201
    r_list = client.get("/v1/privacy/data-requests", headers=_headers(access))
    assert r_list.status_code == 200
    assert len(r_list.json()["items"]) == 1

    # Refresh & Logout JTI revocation
    r_ref = client.post("/v1/auth/refresh", json={"refresh_token": refresh})
    assert r_ref.status_code == 200
    new_refresh = r_ref.json()["refresh_token"]
    r_out = client.post("/v1/auth/logout", headers=_headers(access), json={"refresh_token": new_refresh})
    assert r_out.status_code == 204


def test_seva_catalog_plans_practitioners_visits_escalations_and_ledgers_e2e() -> None:
    app = create_app(_make_settings())
    client = TestClient(app)
    tenant_id = uuid4()
    admin_tok, admin_uid = _issue_token(app, roles=("master_admin", "platform_finance"), tenant_id=tenant_id)
    cust_tok, cust_uid = _issue_token(app, roles=("customer",), tenant_id=tenant_id)
    other_cust_tok, _ = _issue_token(app, roles=("customer",), tenant_id=tenant_id)

    # 1. Public catalog & plans
    r_cat = client.get("/v1/seva/catalog")
    assert r_cat.status_code == 200
    assert r_cat.json()["live_v1_count"] == 4
    assert r_cat.json()["partner_escalated_count"] == 2

    r_plans = client.get("/v1/seva/plans")
    assert r_plans.status_code == 200
    plat = [p for p in r_plans.json()["plans"] if p["tier"] == "platinum"][0]
    assert plat["monthly_visits"] == 8

    # 2. Register, verify, activate L2 nurse
    r_prac = client.post(
        "/v1/seva/practitioners",
        headers=_headers(admin_tok),
        json={
            "user_id": str(uuid4()),
            "skill_level": "l2_gnm_bsc",
            "council_reg_number": "PNRC-2026-1001",
            "years_experience": 5,
            "employment_type": "private_hospital",
            "govt_employee_ban_attested": True,
            "indemnity_policy_active": True,
            "allergy_kit_issued": True,
        },
    )
    assert r_prac.status_code == 200
    prac_id = r_prac.json()["id"]

    r_ver = client.patch(
        f"/v1/seva/practitioners/{prac_id}/verify",
        headers=_headers(admin_tok),
        json={
            "police_stage": "stage2_character_cert_verified",
            "indemnity_policy_active": True,
            "allergy_kit_issued": True,
            "night_rapid_response_eligible": False,
        },
    )
    assert r_ver.status_code == 200

    r_act = client.post(f"/v1/seva/practitioners/{prac_id}/activate", headers=_headers(admin_tok))
    assert r_act.status_code == 200
    assert r_act.json()["active"] is True

    # 3. Household, Patient, Subscription & Anti-IDOR check
    r_hh = client.post(
        "/v1/seva/households",
        headers=_headers(cust_tok),
        json={
            "payer_whatsapp_e164": "+919876543210",
            "address_line": "House 12, Sector 15",
            "city": "Chandigarh",
            "pincode": "160015",
            "lat": 30.7333,
            "lng": 76.7794,
            "primary_practitioner_id": prac_id,
        },
    )
    assert r_hh.status_code == 200
    hh_id = r_hh.json()["id"]

    r_sub = client.post(
        "/v1/seva/subscriptions",
        headers=_headers(cust_tok),
        json={"household_id": hh_id, "tier": "gold", "is_couple": False, "billing_cycle": "monthly"},
    )
    assert r_sub.status_code == 200
    sub_id = r_sub.json()["id"]

    # Cross-customer IDOR blocked (403)
    r_idor = client.get(f"/v1/seva/subscriptions/{sub_id}", headers=_headers(other_cust_tok))
    assert r_idor.status_code == 403

    # 4. Emergency Escalation + Dual-Vendor Failover + SLA Breach Audit Log
    app.state.container.transport_partner.configure_vendor(
        "red_health_tricity", confirmed=True, elapsed_seconds=220, eta_minutes=10
    )
    app.state.container.transport_partner.configure_vendor(
        "tricity_als_backup",
        confirmed=True,
        elapsed_seconds=20,
        eta_minutes=11,
        live_tracking_url="https://track.partner-b.in/live/888",
    )
    r_esc = client.post(
        "/v1/seva/emergency-escalations",
        headers=_headers(admin_tok),
        json={
            "household_id": hh_id,
            "patient_name": "Smt. Kamla Sharma",
            "pickup_address": "House 12, Sector 15, Chandigarh",
            "pickup_lat": 30.7333,
            "pickup_lng": 76.7794,
            "drop_address": "PGIMER Emergency",
            "drop_lat": 30.765,
            "drop_lng": 76.775,
            "clinical_summary": "SpO2 87%, oxygen support needed",
            "family_whatsapp_e164": "+919876543210",
        },
    )
    assert r_esc.status_code == 201, r_esc.text
    esc_body = r_esc.json()
    assert esc_body["failover_triggered"] is True
    assert esc_body["assigned_vendor_code"] == "tricity_als_backup"

    r_breaches = client.get("/v1/seva/sla-breaches", headers=_headers(admin_tok))
    assert r_breaches.status_code == 200
    assert len(r_breaches.json()["items"]) == 1

    # 5. NMC Dual Ledgers (Gig Service Fee + B2B Day-7 Partner Attribution)
    r_gig = client.post(
        "/v1/billing/gig-ledger/entries",
        headers=_headers(admin_tok),
        json={
            "practitioner_id": prac_id,
            "practitioner_role": "rn",
            "work_type": "geofenced_nursing_visit",
            "clinical_artifact_id": "VISIT-2026-881",
            "clinical_artifact_type": "visit_record",
            "gross_fee_paise": 150000,
            "requires_biowaste_proof": True,
            "biowaste_proof_verified": True,
        },
    )
    assert r_gig.status_code == 201, r_gig.text
    assert r_gig.json()["net_payable_paise"] == 135000

    r_part = client.post(
        "/v1/billing/partner-ledger/attributions",
        headers=_headers(admin_tok),
        json={
            "channel": "hospital_discharge_desk",
            "partner_org_name": "Max Mohali",
            "partner_gstin": "03AABCM1234F1Z5",
            "household_id": hh_id,
            "month1_collected_paise": 499900,
        },
    )
    assert r_part.status_code == 201, r_part.text
    attr_id = r_part.json()["id"]
    assert r_part.json()["status"] == "pending_day7_retention"

    r_day7 = client.post(
        f"/v1/billing/partner-ledger/attributions/{attr_id}/release",
        headers=_headers(admin_tok),
        json={"paid_retention_days": 7, "customer_subscription_active": True},
    )
    assert r_day7.status_code == 200, r_day7.text
    assert r_day7.json()["status"] == "released"

    # 6. Reporting Care Ops, Financials & CSV Export
    r_ops = client.get("/v1/reporting/care-ops", headers=_headers(admin_tok))
    assert r_ops.status_code == 200
    assert r_ops.json()["emergency_escalations"] == 1

    r_fin = client.get("/v1/reporting/financials", headers=_headers(admin_tok))
    assert r_fin.status_code == 200
    assert r_fin.json()["gig_fee_entries_count"] == 1

    r_csv = client.get(f"/v1/reporting/statements/{tenant_id}/export.csv", headers=_headers(admin_tok))
    assert r_csv.status_code == 200
    assert "gig_service_fee" in r_csv.text


def test_core_org_groups_growth_webhooks_worker_and_realtime() -> None:
    app = create_app(_make_settings())
    client = TestClient(app)
    tenant_id = uuid4()
    admin_tok, _ = _issue_token(app, roles=("master_admin", "platform_finance"), tenant_id=tenant_id)
    branch_tok, _ = _issue_token(app, roles=("institution_admin",), tenant_id=tenant_id)

    # Org group creation & branch-admin 403 isolation
    r_grp = client.post(
        "/v1/core/org-groups",
        headers=_headers(admin_tok),
        json={"name": "Tricity Care Group", "code": "tricity-care"},
    )
    assert r_grp.status_code == 201
    gid = r_grp.json()["id"]
    r_att = client.post(f"/v1/core/org-groups/{gid}/branches/{tenant_id}", headers=_headers(admin_tok))
    assert r_att.status_code == 200

    assert client.get(f"/v1/core/org-groups/{gid}/rollup", headers=_headers(branch_tok)).status_code == 403
    r_roll = client.get(f"/v1/core/org-groups/{gid}/rollup", headers=_headers(admin_tok))
    assert r_roll.status_code == 200
    assert r_roll.json()["branch_count"] == 1

    # Public Partner Inquiry (normal + silent honeypot)
    r_inq = client.post(
        "/v1/growth/partner-inquiry",
        json={
            "org_name": "Sharma Family",
            "role_type": "shravan_family",
            "phone": "+919876543210",
            "city": "Chandigarh",
        },
    )
    assert r_inq.status_code == 200
    r_bot = client.post(
        "/v1/growth/partner-inquiry",
        json={
            "org_name": "Bot Co",
            "role_type": "shravan_family",
            "phone": "+919876543210",
            "city": "Chandigarh",
            "website": "https://spam.example",
        },
    )
    assert r_bot.status_code == 200
    assert r_bot.json()["status"] == "received"

    # Support ticket + disallowed MIME 415
    r_tick = client.post(
        "/v1/support/tickets",
        headers=_headers(admin_tok),
        json={"category": "clinical", "message": "Need help with schedule", "route_path": "/care"},
    )
    assert r_tick.status_code == 200

    r_415 = client.post(
        "/v1/core/documents/presign",
        headers=_headers(admin_tok),
        json={"category": "kyc", "filename": "bad.exe", "content_type": "application/x-msdownload"},
    )
    assert r_415.status_code == 415

    # Razorpay webhook HMAC verification & idempotency
    payload = json.dumps(
        {
            "id": "evt_shravan_001",
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "amount": 329900,
                        "notes": {"tenant_id": str(tenant_id)},
                    }
                }
            },
        }
    ).encode("utf-8")
    sig = hmac.new(b"test_wh_secret_12345", payload, hashlib.sha256).hexdigest()
    r_wh_bad = client.post("/v1/webhooks/razorpay", content=payload, headers={"X-Razorpay-Signature": "bad"})
    assert r_wh_bad.status_code == 401
    r_wh_ok = client.post("/v1/webhooks/razorpay", content=payload, headers={"X-Razorpay-Signature": sig})
    assert r_wh_ok.status_code == 200
    assert r_wh_ok.json()["duplicate"] is False
    r_wh_dup = client.post("/v1/webhooks/razorpay", content=payload, headers={"X-Razorpay-Signature": sig})
    assert r_wh_dup.status_code == 200
    assert r_wh_dup.json()["duplicate"] is True

    # Celery beat schedule 100% task registration check
    import app.worker.jobs.tasks  # noqa: F401

    sched = build_celery_beat_schedule()
    assert len(sched) == len(BEAT_JOB_SPECS)
    for spec in BEAT_JOB_SPECS:
        assert spec.task in celery_app.tasks

    # Realtime WebSocket first-frame auth + ping/pong
    with client.websocket_connect(
        f"/v1/realtime/ws?channels=tenant:{tenant_id}:care_ops"
    ) as ws:
        ws.send_json({"type": "auth", "token": admin_tok})
        connected = ws.receive_json()
        assert connected["type"] == "connected"
        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"


@pytest.mark.asyncio
async def test_helpers_gst_ledger_reconciliation_and_notifications() -> None:
    app = create_app(_make_settings())
    tenant_id = uuid4()

    # GST invoice service (integer paise, SAC 999312)
    gst = GstInvoiceService(supplier_gstin="03AABCS1429B1Z5")
    inv = gst.issue_tax_invoice(
        tenant_id=tenant_id,
        taxable_paise=329900,
        cgst_bp=900,
        sgst_bp=900,
        igst_bp=0,
        recipient_gstin=None,
    )
    assert inv.sac_code == "999312"
    assert inv.gst_invoice_number.startswith("SC-")
    assert gst.get_invoice(inv.invoice_id, tenant_id=tenant_id).total_paise == inv.total_paise

    # Double-entry ledger balance invariant
    ledger = DoubleEntryLedger()
    ledger.post_journal(
        source_type="subscription",
        source_id=uuid4(),
        legs=(
            JournalLeg(account=LedgerAccountKind.PLATFORM_ESCROW, tenant_id=tenant_id, debit_paise=10000),
            JournalLeg(account=LedgerAccountKind.PLATFORM_REVENUE, tenant_id=tenant_id, credit_paise=10000),
        ),
    )
    assert ledger.net_balance_paise() == 0

    # Notification outbox consumer
    consumer = NotificationOutboxConsumer(notifications_service=app.state.notifications_service)
    ev = OutboxRecordDTO(
        id=uuid4(),
        tenant_id=tenant_id,
        event_type="seva.visit_confirmed",
        payload={"phone_e164": "+919876543210", "visit_id": "v1"},
        created_at=datetime.now(tz=UTC),
    )
    assert await consumer.handle_event(ev) is True
    assert await consumer.handle_event(ev) is False

    # Reconciliation & Seva SLA sweep
    rec_report = await app.state.reconciliation_service.run_daily(
        run_date=date(2026, 12, 30),
        expectations=(
            InternalPaymentExpectation(
                payment_id=uuid4(),
                tenant_id=tenant_id,
                provider_payment_id="pay_missing_001",
                expected_amount_paise=10000,
                expected_status="captured",
            ),
        ),
    )
    assert len(rec_report.discrepancies) == 1
    sla_res = run_seva_sla_sweep(visit_service=app.state.seva_service.visits, tenant_id=tenant_id)
    assert sla_res.flipped_to_backup_ids == ()

    # Commute matcher smoke
    dist_m = haversine_meters(30.73, 76.78, 30.72, 76.75)
    assert dist_m > 0.0
