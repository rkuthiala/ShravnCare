"""Pass B backend tests: HITL queues, 1-click bulk actions, server-side Day-7, and self-service subscriptions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.billing.partner_ledger import AttributionChannel
from app.modules.seva.career_ladder import AccreditationBody, SopModuleCode
from app.settings import Settings

_SECRET = "c" * 64
_WH_SECRET = "whsec_passb_test"


def _make_app() -> tuple[TestClient, object, str, str, str]:
    app = create_app(
        Settings(
            app_env="development",
            jwt_secret=_SECRET,
            razorpay_webhook_secret=_WH_SECRET,
            persistence_mode="memory",
            adapter_mode="fake",
            cors_origins="http://localhost:3000",
        )
    )
    tid = next(iter(app.state.core_service._tenants.keys()))
    ops_uid = uuid4()
    cust_uid = uuid4()
    ops_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=ops_uid,
        tenant_id=tid,
        roles=("master_admin", "ops_coordinator", "platform_finance"),
    ).access_token
    cust_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=cust_uid,
        tenant_id=tid,
        roles=("customer",),
    ).access_token
    return TestClient(app), app, str(tid), ops_tok, cust_tok


def _hdr(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}", "Idempotency-Key": str(uuid4())}


def test_pass_b_hitl_queues_bulk_actions_and_subscription_status() -> None:
    client, app, tid, ops_tok, cust_tok = _make_app()

    # 1. Master admin paginated tenants list (zero raw UUID pasting)
    r_ten = client.get("/v1/core/tenants?limit=10&offset=0", headers=_hdr(ops_tok))
    assert r_ten.status_code == 200
    assert r_ten.json()["total"] >= 1
    assert client.get("/v1/core/tenants", headers=_hdr(cust_tok)).status_code == 403

    # 2. Practitioners queue + 1-click bulk-verify-clean
    r_p1 = client.post(
        "/v1/seva/practitioners",
        headers=_hdr(ops_tok),
        json={
            "user_id": str(uuid4()),
            "skill_level": "l2_gnm_bsc",
            "council_reg_number": "PNRC-B1",
            "years_experience": 5,
            "employment_type": "private_hospital",
            "govt_employee_ban_attested": True,
            "indemnity_policy_active": True,
            "allergy_kit_issued": True,
        },
    )
    assert r_p1.status_code == 200
    r_p2 = client.post(
        "/v1/seva/practitioners",
        headers=_hdr(ops_tok),
        json={
            "user_id": str(uuid4()),
            "skill_level": "l2_gnm_bsc",
            "council_reg_number": "PNRC-B2",
            "years_experience": 3,
            "employment_type": "private_hospital",
            "govt_employee_ban_attested": True,
            "indemnity_policy_active": False,
            "allergy_kit_issued": False,
        },
    )
    assert r_p2.status_code == 200

    q_pracs = client.get("/v1/seva/practitioners?limit=20&offset=0", headers=_hdr(ops_tok))
    assert q_pracs.status_code == 200
    assert q_pracs.json()["total"] == 2

    bulk_p = client.post("/v1/seva/practitioners/bulk-verify-clean", headers=_hdr(ops_tok))
    assert bulk_p.status_code == 200
    assert bulk_p.json()["verified_count"] == 1
    assert bulk_p.json()["skipped_count"] == 1

    # 3. Household + Subscription list + self-service pause/cancel/resume
    h_resp = client.post(
        "/v1/seva/households",
        headers=_hdr(cust_tok),
        json={
            "payer_whatsapp_e164": "+919876543210",
            "address_line": "Sec 15, Chandigarh",
            "city": "Chandigarh",
            "pincode": "160015",
            "lat": 30.75,
            "lng": 76.78,
        },
    )
    assert h_resp.status_code == 200
    hid = h_resp.json()["id"]

    sub_resp = client.post(
        "/v1/seva/subscriptions",
        headers=_hdr(cust_tok),
        json={"household_id": hid, "tier": "gold", "is_couple": False, "billing_cycle": "monthly"},
    )
    assert sub_resp.status_code == 200
    sid = sub_resp.json()["id"]

    list_subs = client.get("/v1/seva/subscriptions", headers=_hdr(cust_tok))
    assert list_subs.status_code == 200
    assert list_subs.json()["total"] == 1

    pause_r = client.patch(
        f"/v1/seva/subscriptions/{sid}/status",
        headers=_hdr(cust_tok),
        json={"status": "paused", "reason": "Travelling with parents"},
    )
    assert pause_r.status_code == 200
    assert pause_r.json()["status"] == "paused"

    # Cross-customer cannot pause another user's subscription
    other_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=uuid4(), tenant_id=next(iter(app.state.core_service._tenants.keys())), roles=("customer",)
    ).access_token
    assert (
        client.patch(
            f"/v1/seva/subscriptions/{sid}/status",
            headers=_hdr(other_tok),
            json={"status": "cancelled"},
        ).status_code
        == 403
    )

    # 4. Visits queue
    v_q = client.get("/v1/seva/visits", headers=_hdr(ops_tok))
    assert v_q.status_code == 200
    assert v_q.json()["total"] == 0

    # 5. Server-side Day-7 computation & 1-click bulk-release-clean
    tid_uuid = next(iter(app.state.core_service._tenants.keys()))
    now = datetime.now(tz=UTC)
    rec_old = app.state.billing_service.partner_ledger.record_attribution(
        tenant_id=tid_uuid,
        channel=AttributionChannel.HOSPITAL_DISCHARGE_DESK,
        partner_org_name="PGI Clean",
        partner_gstin="04BBBBB1111B1Z2",
        household_id=uuid4(),
        month1_collected_paise=329900,
        now=now - timedelta(days=9),
    )
    rec_new = app.state.billing_service.partner_ledger.record_attribution(
        tenant_id=tid_uuid,
        channel=AttributionChannel.HOSPITAL_DISCHARGE_DESK,
        partner_org_name="Max Fresh",
        partner_gstin="03CCCCC1111C1Z9",
        household_id=uuid4(),
        month1_collected_paise=329900,
        now=now - timedelta(days=2),
    )
    # Omitting paid_retention_days computes server-side (< 7 days -> 422)
    r_early = client.post(
        f"/v1/billing/partner-ledger/attributions/{rec_new.id}/release",
        headers=_hdr(ops_tok),
        json={"customer_subscription_active": True},
    )
    assert r_early.status_code == 422

    bulk_rel = client.post("/v1/billing/partner-ledger/bulk-release-clean", headers=_hdr(ops_tok))
    assert bulk_rel.status_code == 200
    assert bulk_rel.json()["released_count"] == 1
    assert str(rec_old.id) in bulk_rel.json()["released_ids"]
    assert bulk_rel.json()["skipped_count"] == 1

    # 6. Career exceptions queue (expired cert + forfeiture)
    tp = app.state.seva_phase2_service.register_training_partner(
        tenant_id=tid_uuid,
        partner_name="HSSC Hub",
        accreditation_body=AccreditationBody.HSSC,
        accreditation_code="HSSC-9",
        city="Chandigarh",
    )
    pid = uuid4()
    app.state.seva_phase2_service.add_certification(
        tenant_id=tid_uuid,
        practitioner_id=pid,
        training_partner_id=tp.id,
        module_code=SopModuleCode.WOUND_CARE,
        certificate_number="EX-1",
        issued_at=now - timedelta(days=400),
        expires_at=now - timedelta(days=2),
    )
    exc_q = client.get("/v1/seva/career/exceptions", headers=_hdr(ops_tok))
    assert exc_q.status_code == 200
    assert exc_q.json()["total"] == 1
    assert exc_q.json()["items"][0]["dispatch_paused_cert_expiry"] is True

    # 7. RBAC 403 guards + customer-scoped visits + bulk-release-clean skipping non-pending
    assert client.get("/v1/seva/practitioners", headers=_hdr(cust_tok)).status_code == 403
    assert client.post("/v1/seva/practitioners/bulk-verify-clean", headers=_hdr(cust_tok)).status_code == 403
    assert client.get("/v1/seva/visits", headers=_hdr(cust_tok)).status_code == 200
    assert client.get("/v1/seva/subscriptions", headers=_hdr(ops_tok)).status_code == 200
    assert (
        client.patch(
            f"/v1/seva/subscriptions/{uuid4()}/status",
            headers=_hdr(ops_tok),
            json={"status": "paused"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/v1/billing/partner-ledger/attributions/{uuid4()}/release",
            headers=_hdr(ops_tok),
            json={"customer_subscription_active": True},
        ).status_code
        == 404
    )
    # Re-run bulk-release-clean when already released (skips released + <7d)
    bulk_rel2 = client.post("/v1/billing/partner-ledger/bulk-release-clean", headers=_hdr(ops_tok))
    assert bulk_rel2.status_code == 200
    assert bulk_rel2.json()["released_count"] == 0
    # Exercise forfeiture branch in career/exceptions
    pid2 = uuid4()
    app.state.seva_phase2_service.accrue_visit_credit(
        tenant_id=tid_uuid, practitioner_id=pid2, visit_id=uuid4()
    )
    app.state.seva_phase2_service.forfeit_off_platform(
        tenant_id=tid_uuid, practitioner_id=pid2, incident_ref="INC-B"
    )
    exc_q2 = client.get("/v1/seva/career/exceptions", headers=_hdr(ops_tok))
    assert exc_q2.status_code == 200 and exc_q2.json()["total"] == 2
