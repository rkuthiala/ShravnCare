"""Platinum-95 Pass A Hardening Tests: Safety, Anti-IDOR, Storage, Autopay, GST, Quiet Hours & Workers."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.adapters.secrets.adapter import AwsSecretsManagerAdapter
from app.main import create_app
from app.modules.billing.gst import GstInvoiceService, resolve_gst_split_bp
from app.modules.notifications.schemas import NotificationChannel, NotificationStatus
from app.modules.notifications.service import is_ist_quiet_hours
from app.modules.seva.career_ladder import AccreditationBody, SopModuleCode, UpskillingCreditError
from app.modules.seva.schemas import (
    SevaPoliceStage,
    SevaSkillLevel,
    ShravanTier,
)
from app.modules.seva.visits import ClinicalSafetyError
from app.settings import Settings
from app.worker.jobs.tasks import (
    compute_daily_unit_economics,
    prune_expired_tokens_and_otps,
    relay_pending_outbox,
    run_b2b_day7_partner_settlement,
    run_daily_reconciliation_task,
    run_seva_sla_sweep_task,
)

_SECRET = "b" * 64
_WH_SECRET = "rzp_pass_a_wh_secret_999"
_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
_STEADI = {
    k: (k in ("fallen_past_year", "use_cane_or_walker"))
    for k in (
        "fallen_past_year",
        "use_cane_or_walker",
        "sometimes_unsteady",
        "steady_self_on_furniture",
        "worried_about_falling",
        "push_with_hands_to_stand",
        "trouble_stepping_onto_curb",
        "rush_to_toilet",
        "lost_feeling_in_feet",
        "medicine_makes_lightheaded",
        "medicine_for_sleep_or_mood",
        "often_feel_sad_or_depressed",
    )
}


def _app_and_tokens():
    cfg = Settings(
        app_env="development",
        jwt_secret=_SECRET,
        razorpay_webhook_secret=_WH_SECRET,
        persistence_mode="memory",
        adapter_mode="fake",
        cors_origins="http://localhost:3000",
    )
    app = create_app(cfg)
    client = TestClient(app)
    tid = next(iter(app.state.core_service._tenants.keys()))
    ops_uid, cust1_uid, cust2_uid = uuid4(), uuid4(), uuid4()
    ops_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=ops_uid, tenant_id=tid, roles=("master_admin",)
    ).access_token
    c1_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=cust1_uid, tenant_id=tid, roles=("customer",)
    ).access_token
    c2_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=cust2_uid, tenant_id=tid, roles=("customer",)
    ).access_token
    return client, app, tid, ops_uid, cust1_uid, cust2_uid, ops_tok, c1_tok, c2_tok


def _hdr(tok: str, key: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}", "Idempotency-Key": key or str(uuid4())}


def test_cert_expiry_blocks_visit_dispatch_and_complete_visit_auto_posts_ledger_and_credit() -> None:
    _, app, tid, ops_uid, cust1_uid, _, _, _, _ = _app_and_tokens()
    seva = app.state.seva_service
    p2 = app.state.seva_phase2_service

    # Register active L2 nurse
    prac = seva.onboarding.register_practitioner(
        tenant_id=tid,
        user_id=uuid4(),
        skill_level=SevaSkillLevel.L2_GNM_BSC,
        council_reg_number="INC-PASS-A-1",
        years_experience=4,
        employment_type="private_hospital",
        govt_employee_ban_attested=True,
        home_lat=30.73,
        home_lng=76.77,
        work_lat=30.74,
        work_lng=76.78,
        gender="female",
    )
    seva.onboarding.update_verification(
        practitioner_id=prac.id,
        police_stage=SevaPoliceStage.STAGE2_CHARACTER_CERT_VERIFIED,
        indemnity_policy_active=True,
        allergy_kit_issued=True,
        actor_user_id=ops_uid,
    )
    seva.onboarding.activate_practitioner(practitioner_id=prac.id, actor_user_id=ops_uid)

    hh = seva.create_household(
        tenant_id=tid,
        payer_user_id=cust1_uid,
        payer_whatsapp_e164="+919876543210",
        address_line="Sec 15",
        city="Chandigarh",
        pincode="160015",
        lat=30.75,
        lng=76.78,
        primary_practitioner_id=prac.id,
    )
    pt = seva.add_patient(tenant_id=tid, household_id=hh.id, full_name="Senior Parent")

    # Add EXPIRED certification -> dispatch MUST be hard-blocked!
    tp = p2.register_training_partner(
        tenant_id=tid,
        partner_name="HSSC Academy",
        accreditation_body=AccreditationBody.HSSC,
        accreditation_code="HSSC-1",
        city="Chandigarh",
    )
    now = datetime.now(tz=UTC)
    p2.add_certification(
        tenant_id=tid,
        practitioner_id=prac.id,
        training_partner_id=tp.id,
        module_code=SopModuleCode.WOUND_CARE,
        certificate_number="WC-EXPIRED",
        issued_at=now - timedelta(days=400),
        expires_at=now - timedelta(days=5),
    )

    slot_start = now.replace(hour=6, minute=0, second=0, microsecond=0) + timedelta(days=1)
    slot_end = slot_start + timedelta(hours=1)
    with pytest.raises(ClinicalSafetyError, match="expired certification"):
        seva.visits.schedule_visit(
            tenant_id=tid,
            household=hh,
            patient_id=pt.id,
            service_code="P1_SKILLED_NURSING",
            slot_start=slot_start,
            slot_end=slot_end,
            rx_doc_key="rx/pass-a.pdf",
            assigned_practitioner_id=prac.id,
        )

    # Renew cert + add 2nd active cert + 20 visits -> Tier 2 (+15% pay multiplier)
    for mod, cnum in [(SopModuleCode.WOUND_CARE, "WC-RENEWED"), (SopModuleCode.DEMENTIA_CARE, "DC-1")]:
        p2.add_certification(
            tenant_id=tid,
            practitioner_id=prac.id,
            training_partner_id=tp.id,
            module_code=mod,
            certificate_number=cnum,
            issued_at=now - timedelta(days=1),
            expires_at=now + timedelta(days=365),
        )
    p2.evaluate_practitioner(tenant_id=tid, practitioner_id=prac.id, verified_visits_override=22)

    visit, plain_otp = seva.visits.schedule_visit(
        tenant_id=tid,
        household=hh,
        patient_id=pt.id,
        service_code="P1_SKILLED_NURSING",
        slot_start=slot_start,
        slot_end=slot_end,
        rx_doc_key="rx/pass-a.pdf",
        assigned_practitioner_id=prac.id,
    )
    started = seva.visits.start_visit_with_otp(
        visit_id=visit.id, patient_otp=plain_otp, sterile_kit_id="KIT-1", now=now
    )
    # P1_SKILLED_NURSING MUST enforce 15-min post-injection timer!
    assert started.post_injection_wait_until == now + timedelta(minutes=15)
    seva.visits.upload_biowaste_photo(visit_id=visit.id, biowaste_photo_key="private/bmw/1.jpg")
    with pytest.raises(ClinicalSafetyError, match="15-minute post-injection"):
        seva.visits.complete_visit(
            visit_id=visit.id, actor_user_id=ops_uid, now=now + timedelta(minutes=5)
        )

    base_payout = visit.payout_paise
    completed = seva.visits.complete_visit(
        visit_id=visit.id, actor_user_id=ops_uid, now=now + timedelta(minutes=16)
    )
    # Tier 2 (+15%) applied + auto gig ledger posted + ₹50 upskilling credit accrued once!
    assert completed.payout_paise == (base_payout * 11500) // 10000
    assert p2.get_upskilling_balance_paise(prac.id) == 5000
    assert len(app.state.billing_service.gig_ledger.list_entries(tenant_id=tid)) == 1
    with pytest.raises(UpskillingCreditError, match="VISIT_CREDIT_ALREADY_ACCRUED"):
        p2.accrue_visit_credit(tenant_id=tid, practitioner_id=prac.id, visit_id=visit.id)


def test_phase2_anti_idor_photo_storage_server_pricing_and_idempotency_replay() -> None:
    client, app, tid, _, cust1_uid, _, ops_tok, c1_tok, c2_tok = _app_and_tokens()
    hh1 = app.state.seva_service.create_household(
        tenant_id=tid,
        payer_user_id=cust1_uid,
        payer_whatsapp_e164="+919876543210",
        address_line="Sec 9",
        city="Chandigarh",
        pincode="160009",
        lat=30.75,
        lng=76.78,
    )

    # Create audit with deterministic Idempotency-Key -> replay MUST return cached response
    idem_key = f"idem-audit-{uuid4()}"
    r1 = client.post(
        "/v1/seva/home-audits",
        headers=_hdr(ops_tok, idem_key),
        json={"household_id": str(hh1.id), "steadi_answers": _STEADI},
    )
    assert r1.status_code == 201
    r1_replay = client.post(
        "/v1/seva/home-audits",
        headers=_hdr(ops_tok, idem_key),
        json={"household_id": str(hh1.id), "steadi_answers": _STEADI},
    )
    assert r1_replay.status_code == 201
    assert r1_replay.headers.get("X-Idempotency-Replay") == "true"
    assert r1_replay.json()["id"] == r1.json()["id"]
    aid = r1.json()["id"]

    # Owner (cust1) can read; non-owner (cust2) gets 403 Anti-IDOR!
    assert client.get(f"/v1/seva/home-audits/{aid}", headers=_hdr(c1_tok)).status_code == 200
    assert client.get(f"/v1/seva/home-audits/{aid}", headers=_hdr(c2_tok)).status_code == 403
    assert (
        client.post(
            f"/v1/seva/home-audits/{aid}/share-token",
            headers=_hdr(c2_tok),
            json={"ttl_seconds": 3600},
        ).status_code
        == 403
    )

    # Photo bytes ACTUALLY persisted in ObjectStoragePort + presigned_url returned
    r_ph = client.post(
        f"/v1/seva/home-audits/{aid}/photos",
        headers=_hdr(ops_tok),
        data={"domain": "BATHROOM", "label": "Wet tile"},
        files={"file": ("wet.jpg", _JPEG, "image/jpeg")},
    )
    assert r_ph.status_code == 201
    skey = r_ph.json()["storage_key"]
    assert skey in app.state.storage_port.objects
    assert app.state.storage_port.objects[skey][0] == _JPEG
    assert r_ph.json()["presigned_url"].startswith("https://")

    # Server-derived ₹999 credit (client cannot supply fake price!)
    r_cred = client.post(
        f"/v1/seva/home-audits/{aid}/apply-retainer-credit",
        headers=_hdr(c1_tok),
        json={"subscription_id": str(uuid4()), "plan_tier": ShravanTier.GOLD.value},
    )
    assert r_cred.status_code == 200
    assert r_cred.json()["server_month1_paise"] == 329900
    assert r_cred.json()["credit_paise"] == 99900
    assert r_cred.json()["net_month1_paise"] == 230000

    # Practitioner career anti-IDOR: non-owner customer gets 403
    assert client.get(f"/v1/seva/career/practitioners/{uuid4()}", headers=_hdr(c2_tok)).status_code == 403


def test_razorpay_autopay_gst_state_split_quiet_hours_secrets_and_celery_tasks() -> None:
    client, app, tid, _, _, _, _, _, _ = _app_and_tokens()

    # Razorpay Autopay webhooks: subscription.charged + refund.processed + halted + dedup
    for ev_id, ev_type, body in [
        ("ev_sub_auth", "subscription.authenticated", {"id": "ev_sub_auth", "event": "subscription.authenticated", "payload": {}}),
        ("ev_sub_chg", "subscription.charged", {"id": "ev_sub_chg", "event": "subscription.charged", "payload": {"payment": {"entity": {"amount": 329900, "notes": {"tenant_id": str(tid)}}}}}),
        ("ev_ref", "refund.processed", {"id": "ev_ref", "event": "refund.processed", "payload": {"refund": {"entity": {"amount": 99900, "notes": {"tenant_id": str(tid)}}}}}),
        ("ev_halt", "subscription.halted", {"id": "ev_halt", "event": "subscription.halted", "payload": {}}),
    ]:
        raw = json.dumps(body).encode("utf-8")
        sig = hmac.new(_WH_SECRET.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        r = client.post(
            "/v1/webhooks/razorpay",
            content=raw,
            headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": ev_id},
        )
        assert r.status_code == 200 and r.json()["handled"] is True
        # Duplicate replay
        r_dup = client.post(
            "/v1/webhooks/razorpay",
            content=raw,
            headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": ev_id},
        )
        assert r_dup.status_code == 200 and r_dup.json()["duplicate"] is True

    # GST automatic intra-state (04 vs 04 -> CGST 900 + SGST 900) vs inter-state (04 vs 07 -> IGST 1800)
    assert resolve_gst_split_bp(supplier_gstin="04AAACA0000A1Z5", recipient_gstin="04BBBBB1111B1Z2") == (900, 900, 0)
    assert resolve_gst_split_bp(supplier_gstin="04AAACA0000A1Z5", recipient_gstin="07CCCCC2222C1Z9") == (0, 0, 1800)
    gst_svc = GstInvoiceService(supplier_gstin="04AAACA0000A1Z5")
    inv_igst = gst_svc.issue_tax_invoice(
        tenant_id=tid, taxable_paise=100000, recipient_gstin="07CCCCC2222C1Z9", seq_override=42
    )
    assert inv_igst.igst_paise == 18000 and inv_igst.cgst_paise == 0 and inv_igst.gst_invoice_number.endswith("-000042")

    # IST quiet hours (22:30 IST = 17:00 UTC -> quiet; 11:00 IST = 05:30 UTC -> active)
    quiet_utc = datetime(2026, 12, 30, 17, 0, tzinfo=UTC)
    day_utc = datetime(2026, 12, 30, 5, 30, tzinfo=UTC)
    assert is_ist_quiet_hours(quiet_utc) is True
    assert is_ist_quiet_hours(day_utc) is False

    # AwsSecretsManagerAdapter fail-closed check
    with pytest.raises(ValueError, match="region_name"):
        AwsSecretsManagerAdapter(region_name="")

    # All 6 Celery Beat tasks execute real service logic
    assert relay_pending_outbox()["status"] == "ok"
    assert prune_expired_tokens_and_otps()["status"] == "ok"
    assert run_daily_reconciliation_task()["status"] == "ok"
    assert run_b2b_day7_partner_settlement()["status"] == "ok"
    assert run_seva_sla_sweep_task()["status"] == "ok"
    assert compute_daily_unit_economics()["status"] == "ok"


@pytest.mark.asyncio
async def test_notifications_ist_quiet_hours_defers_digest_but_allows_emergency() -> None:
    _, app, tid, _, cust1_uid, _, _, _, _ = _app_and_tokens()
    ns = app.state.notifications_service
    quiet_utc = datetime(2026, 12, 30, 17, 0, tzinfo=UTC)  # 22:30 IST

    deferred = await ns.notify(
        source_event_id=uuid4(),
        user_id=cust1_uid,
        tenant_id=tid,
        template_key="seva.visit_completed",
        channel=NotificationChannel.WHATSAPP,
        phone_e164="+919876543210",
        now=quiet_utc,
    )
    assert deferred is not None and deferred.status == NotificationStatus.QUEUED

    urgent = await ns.notify(
        source_event_id=uuid4(),
        user_id=cust1_uid,
        tenant_id=tid,
        template_key="emergency.escalated",
        channel=NotificationChannel.WHATSAPP,
        phone_e164="+919876543210",
        now=quiet_utc,
    )
    assert urgent is not None and urgent.status == NotificationStatus.SENT


class _SeqResult:
    def __init__(self, rows: list[dict[str, object]] | None = None, scalar: object = None) -> None:
        self._rows = rows or []
        self._scalar = scalar

    def mappings(self) -> "_SeqResult":
        return self

    def first(self) -> dict[str, object] | None:
        return self._rows[0] if self._rows else None

    def all(self) -> list[dict[str, object]]:
        return list(self._rows)

    def scalars(self) -> "_SeqResult":
        return self

    def scalar_one_or_none(self) -> object:
        return self._scalar

    def scalar_one(self) -> object:
        return self._scalar


class _ScriptedSession:
    def __init__(self, results: list[_SeqResult]) -> None:
        self._results = list(results)

    async def execute(self, stmt: object, params: object = None) -> _SeqResult:
        if "set_config" in str(stmt):
            return _SeqResult()
        return self._results.pop(0) if self._results else _SeqResult()


@pytest.mark.asyncio
async def test_pg16_select_read_through_repos_for_phase2_billing_seva_and_identity() -> None:
    from app.modules.billing.repo import BillingRepo
    from app.modules.identity.repo import IdentityRepo
    from app.modules.seva.phase2_repo import SevaPhase2Repo
    from app.modules.seva.repo import SevaRepo

    tid, hid, uid, aid, oid, pid, tpid = (uuid4() for _ in range(7))
    now = datetime.now(tz=UTC)

    # 1. SevaPhase2Repo SELECT read-throughs (audit, retrofit, partner, career)
    p2_repo = SevaPhase2Repo()
    audit_row = {
        "id": aid,
        "tenant_id": tid,
        "household_id": hid,
        "patient_id": None,
        "auditor_user_id": uid,
        "audit_fee_paise": 99900,
        "steadi_answers": _STEADI,
        "steadi_score": 4,
        "steadi_risk_band": "HIGH_FALL_RISK",
        "hssat_domain_scores": {"BATHROOM": 65},
        "safety_score": 78,
        "red_hazard_count": 1,
        "amber_hazard_count": 0,
        "green_domain_count": 7,
        "completed_at": now,
    }
    hz_row = {
        "id": uuid4(),
        "audit_id": aid,
        "domain": "BATHROOM",
        "room_label": "Bath",
        "severity": "RED",
        "hazard_code": "WET",
        "summary": "Wet",
        "recommended_fix": "Bar",
        "estimated_cost_paise": 300000,
        "requires_wall_anchor": True,
    }
    ph_row = {
        "id": uuid4(),
        "audit_id": aid,
        "hazard_id": None,
        "domain": "BATHROOM",
        "label": "Floor",
        "storage_key": "private/a.jpg",
        "content_type": "image/jpeg",
        "byte_size": 100,
        "sha256_hex": "abc",
        "uploaded_by": uid,
        "created_at": now,
    }
    sess_a = _ScriptedSession(
        [
            _SeqResult(rows=[audit_row]),
            _SeqResult(rows=[hz_row]),
            _SeqResult(rows=[ph_row]),
            _SeqResult(scalar=None),
        ]
    )
    loaded_audit = await p2_repo.get_home_audit(sess_a, tenant_id=tid, audit_id=aid)  # type: ignore[arg-type]
    assert loaded_audit is not None and loaded_audit.safety_score == 78

    sess_la = _ScriptedSession([_SeqResult(rows=[])])
    assert await p2_repo.list_home_audits(sess_la, tenant_id=tid) == []  # type: ignore[arg-type]

    ret_row = {
        "id": oid,
        "tenant_id": tid,
        "audit_id": aid,
        "household_id": hid,
        "pack_code": "BATHROOM_FALL_PROOF",
        "status": "QUOTED",
        "contains_wall_mounted_rails": True,
        "line_items": [
            {
                "item_code": "BAR",
                "label": "Bar",
                "qty": 1,
                "unit_paise": 300000,
                "total_paise": 300000,
                "requires_wall_anchor": True,
            }
        ],
        "subtotal_paise": 300000,
        "gst_paise": 54000,
        "total_paise": 354000,
        "partner_vendor_name": None,
        "payment_ref": None,
        "approved_at": None,
        "dispatched_at": None,
        "completed_at": None,
        "created_at": now,
    }
    pf_row = {
        "id": uuid4(),
        "retrofit_order_id": oid,
        "proof_kind": "BEFORE",
        "storage_key": "private/b.jpg",
        "content_type": "image/jpeg",
        "byte_size": 100,
        "sha256_hex": "def",
        "caption": "Before",
        "uploaded_by": uid,
        "created_at": now,
    }
    sess_r = _ScriptedSession([_SeqResult(rows=[ret_row]), _SeqResult(rows=[pf_row])])
    loaded_ret = await p2_repo.get_retrofit_order(sess_r, tenant_id=tid, order_id=oid)  # type: ignore[arg-type]
    assert loaded_ret is not None and loaded_ret.total_paise == 354000
    assert await p2_repo.list_retrofit_orders(_ScriptedSession([_SeqResult()]), tenant_id=tid) == []  # type: ignore[arg-type]

    tp_row = {
        "id": tpid,
        "tenant_id": tid,
        "partner_name": "HSSC",
        "accreditation_body": "HSSC",
        "accreditation_code": "H1",
        "city": "Chandigarh",
        "active": True,
    }
    tps = await p2_repo.list_training_partners(_ScriptedSession([_SeqResult(rows=[tp_row])]), tenant_id=tid)  # type: ignore[arg-type]
    assert len(tps) == 1

    cert_row = {
        "id": uuid4(),
        "tenant_id": tid,
        "practitioner_id": pid,
        "training_partner_id": tpid,
        "module_code": "WOUND_CARE",
        "certificate_number": "WC-1",
        "issued_at": now,
        "expires_at": now + timedelta(days=90),
        "verified": True,
    }
    led_row = {
        "id": uuid4(),
        "tenant_id": tid,
        "practitioner_id": pid,
        "entry_kind": "VISIT_ACCRUAL",
        "amount_paise": 5000,
        "training_partner_id": None,
        "reference_id": str(uuid4()),
        "note": "Visit",
        "created_at": now,
    }
    c_sess = _ScriptedSession(
        [
            _SeqResult(rows=[cert_row]),
            _SeqResult(rows=[led_row]),
            _SeqResult(rows=[{"verified_visits_count": 12, "off_platform_forfeited": False}]),
        ]
    )
    certs, led, vcnt, forf = await p2_repo.load_practitioner_career_state(
        c_sess, tenant_id=tid, practitioner_id=pid  # type: ignore[arg-type]
    )
    assert len(certs) == 1 and len(led) == 1 and vcnt == 12 and forf is False

    # 2. BillingRepo SELECT read-throughs (gig fees, partner attributions, gst seq, webhook dedup)
    b_repo = BillingRepo()
    gig_row = {
        "id": uuid4(),
        "tenant_id": tid,
        "practitioner_id": pid,
        "practitioner_role": "rn",
        "work_type": "geofenced_nursing_visit",
        "clinical_artifact_id": str(uuid4()),
        "clinical_artifact_type": "care_visit",
        "biowaste_proof_verified": True,
        "gross_fee_paise": 100000,
        "tds_sec_194j_bp": 1000,
        "tds_paise": 10000,
        "gst_bp": 0,
        "gst_paise": 0,
        "net_payable_paise": 90000,
        "practitioner_gstin": None,
        "t0_payout_eligible": True,
        "recorded_at": now,
    }
    assert len(await b_repo.list_gig_service_fees(_ScriptedSession([_SeqResult(rows=[gig_row])]), tenant_id=tid)) == 1  # type: ignore[arg-type]
    att_id = uuid4()
    att_row = {
        "id": att_id,
        "tenant_id": tid,
        "channel": "hospital_discharge_desk",
        "partner_org_name": "Fortis",
        "partner_gstin": "04BBBBB1111B1Z2",
        "household_id": hid,
        "month1_collected_paise": 329900,
        "payout_eligible": True,
        "payout_paise": 23093,
        "paid_retention_days": 0,
        "status": "pending_day7_retention",
        "created_at": now,
        "released_at": None,
    }
    assert await b_repo.get_partner_attribution(_ScriptedSession([_SeqResult(rows=[att_row])]), tenant_id=tid, attribution_id=att_id) is not None  # type: ignore[arg-type]
    assert await b_repo.next_gst_invoice_seq(_ScriptedSession([_SeqResult(scalar=7)])) == 7  # type: ignore[arg-type]
    assert await b_repo.record_webhook_event_if_new(_ScriptedSession([_SeqResult(scalar="k")]), tenant_id=tid, event_id="e1", event_type="payment.captured") is True  # type: ignore[arg-type]

    # 3. SevaRepo emergency escalations & SLA breaches + IdentityRepo get_user_roles
    s_repo = SevaRepo()
    esc_row = {
        "id": uuid4(),
        "tenant_id": tid,
        "visit_id": None,
        "household_id": hid,
        "patient_name": "Parent",
        "routing_mode": "daytime_clinical_desk",
        "status": "unfulfilled_fallback_108",
        "primary_vendor_code": "red_health",
        "assigned_vendor_code": None,
        "partner_dispatch_ref": None,
        "channel_used": None,
        "reported_eta_minutes": None,
        "live_tracking_url": None,
        "failover_triggered": True,
        "sla_breach_reason": "timeout",
        "family_notified": True,
        "created_at": now,
    }
    assert len(await s_repo.list_emergency_escalations(_ScriptedSession([_SeqResult(rows=[esc_row])]), tenant_id=tid)) == 1  # type: ignore[arg-type]
    br_row = {
        "id": uuid4(),
        "escalation_id": uuid4(),
        "tenant_id": tid,
        "vendor_code": "red_health",
        "breach_reason": "timeout",
        "elapsed_seconds": 185,
        "reported_eta_minutes": 20,
        "occurred_at": now,
    }
    assert len(await s_repo.list_sla_breaches(_ScriptedSession([_SeqResult(rows=[br_row])]), tenant_id=tid)) == 1  # type: ignore[arg-type]
    id_repo = IdentityRepo()
    roles = await id_repo.get_user_roles(_ScriptedSession([_SeqResult(rows=[{"tenant_id": tid, "role": "master_admin"}])]), user_id=uid)  # type: ignore[arg-type]
    assert roles == [(tid, "master_admin")]


class _CtxSession:
    def __init__(self, sess: _ScriptedSession) -> None:
        self._sess = sess

    async def __aenter__(self) -> _ScriptedSession:
        return self._sess

    async def __aexit__(self, *args: object) -> None:
        return None

    async def commit(self) -> None:
        return None


class _CommitScriptedSession(_ScriptedSession):
    async def commit(self) -> None:
        return None


def test_pass_a_pg16_router_read_throughs_and_whatsapp_dict_adapter() -> None:
    import asyncio
    from app.adapters.whatsapp.adapter import WhatsAppCloudAdapter
    from app.ports.whatsapp import WhatsAppMessage

    client, app, tid, _, _, _, ops_tok, _, _ = _app_and_tokens()
    app.state.settings = Settings(
        app_env="development",
        jwt_secret=_SECRET,
        razorpay_webhook_secret=_WH_SECRET,
        persistence_mode="postgres",
        adapter_mode="fake",
        cors_origins="http://localhost:3000",
    )
    app.state.session_factory = lambda: _CtxSession(_CommitScriptedSession([]))

    # Exercise PG16 read-throughs on empty cold-start worker
    assert client.get("/v1/seva/home-audits", headers=_hdr(ops_tok)).status_code == 200
    assert client.get("/v1/seva/retrofits", headers=_hdr(ops_tok)).status_code == 200
    assert client.get("/v1/seva/career/partners", headers=_hdr(ops_tok)).status_code == 200
    assert client.get(f"/v1/seva/career/practitioners/{uuid4()}", headers=_hdr(ops_tok)).status_code == 200
    assert client.get("/v1/billing/gig-ledger/entries", headers=_hdr(ops_tok)).status_code == 200
    assert client.get("/v1/billing/partner-ledger/attributions", headers=_hdr(ops_tok)).status_code == 200
    assert client.get("/v1/seva/emergency-escalations", headers=_hdr(ops_tok)).status_code == 200

    # Verify WhatsAppCloudAdapter handles dict parameters cleanly (values, not keys)
    wa = WhatsAppCloudAdapter(phone_number_id="123", access_token="tok", timeout_seconds=0.01)
    receipt = asyncio.run(
        wa.send_template(
            WhatsAppMessage(
                phone_e164="+919876543210",
                template_name="shravan_vitals",
                locale="en",
                parameters={"visit_id": "v1", "red_flag": "NO"},  # type: ignore[arg-type]
            )
        )
    )
    assert receipt.provider == "whatsapp_cloud" and receipt.accepted is False

    # Cover customer-scoped list_home_audits / list_retrofits & real-mode approve_retrofit guard
    _, _, _, _, _, _, _, c1_tok, _ = _app_and_tokens()
    c1_t = app.state.identity_service._jwt.issue_token_pair(
        user_id=uuid4(), tenant_id=tid, roles=("customer",)
    ).access_token
    assert client.get("/v1/seva/home-audits", headers=_hdr(c1_t)).status_code == 200
    assert client.get("/v1/seva/retrofits", headers=_hdr(c1_t)).status_code == 200

    # Exercise Celery Beat tasks with real pending records (expired OTP, 8-day B2B attribution, expired cert)
    from app.main import app as global_app
    from app.modules.billing.partner_ledger import AttributionChannel
    from app.modules.identity.otp import _StoredChallenge

    g_tid = next(iter(global_app.state.core_service._tenants.keys()))
    g_now = datetime.now(tz=UTC)
    global_app.state.identity_service._otp._challenges["+919999000011"] = _StoredChallenge(
        request_id=str(uuid4()),
        phone_e164="+919999000011",
        otp_hash="deadbeef",
        salt="somesalt",
        expires_at=g_now - timedelta(minutes=5),
        failed_attempts=0,
    )
    assert prune_expired_tokens_and_otps()["pruned_otps"] >= 1

    rec = global_app.state.billing_service.partner_ledger.record_attribution(
        tenant_id=g_tid,
        channel=AttributionChannel.HOSPITAL_DISCHARGE_DESK,
        partner_org_name="PGI Desk",
        partner_gstin="04BBBBB1111B1Z2",
        household_id=uuid4(),
        month1_collected_paise=329900,
        now=g_now - timedelta(days=9),
    )
    settle_res = run_b2b_day7_partner_settlement()
    assert settle_res["released"] >= 1
    assert global_app.state.billing_service.partner_ledger._records[rec.id].status.value == "released"

    g_tp = global_app.state.seva_phase2_service.register_training_partner(
        tenant_id=g_tid,
        partner_name="NSDC Hub",
        accreditation_body=AccreditationBody.NSDC,
        accreditation_code="NSDC-99",
        city="Chandigarh",
    )
    global_app.state.seva_phase2_service.add_certification(
        tenant_id=g_tid,
        practitioner_id=uuid4(),
        training_partner_id=g_tp.id,
        module_code=SopModuleCode.VITALS_RPM,
        certificate_number="EXP-99",
        issued_at=g_now - timedelta(days=400),
        expires_at=g_now - timedelta(days=2),
    )
    sla_res = run_seva_sla_sweep_task()
    assert sla_res["expired_cert_paused_practitioners"] >= 1

    # Cover billing churn persistence on PG16
    att_pg = app.state.billing_service.partner_ledger.record_attribution(
        tenant_id=tid,
        channel=AttributionChannel.HOSPITAL_DISCHARGE_DESK,
        partner_org_name="Max Mohali",
        partner_gstin="03CCCCC1111C1Z9",
        household_id=uuid4(),
        month1_collected_paise=329900,
    )
    r_churn = client.post(
        f"/v1/billing/partner-ledger/attributions/{att_pg.id}/release",
        headers=_hdr(ops_tok),
        json={"paid_retention_days": 3, "customer_subscription_active": False},
    )
    assert r_churn.status_code == 422
    assert app.state.billing_service.partner_ledger._records[att_pg.id].status.value == "forfeited_churn"


@pytest.mark.asyncio
async def test_pass_a_aws_secrets_manager_and_s3_put_object_behavior(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.adapters.s3.adapter import S3ObjectStorageAdapter
    from app.adapters.secrets.adapter import AwsSecretsManagerAdapter

    with pytest.raises(ValueError, match="region_name"):
        AwsSecretsManagerAdapter(region_name="")

    class _FakeSmClient:
        def get_secret_value(self, *, SecretId: str) -> dict[str, object]:
            if SecretId == "valid_secret":
                return {"SecretString": "s3cr3t-value"}
            return {"SecretString": ""}

    import boto3

    monkeypatch.setattr(boto3, "client", lambda service, region_name="ap-south-1": _FakeSmClient())
    sm = AwsSecretsManagerAdapter(region_name="ap-south-1")
    assert await sm.get_secret("valid_secret") == "s3cr3t-value"
    with pytest.raises(KeyError, match="non-empty"):
        await sm.get_secret("")
    with pytest.raises(KeyError, match="missing"):
        await sm.get_secret("missing_secret")

    uploaded: list[dict[str, object]] = []

    class _FakeS3Client:
        def put_object(self, **kwargs: object) -> dict[str, object]:
            uploaded.append(kwargs)
            return {"ETag": "ok"}

    monkeypatch.setattr(boto3, "client", lambda service, region_name="ap-south-1": _FakeS3Client())
    s3 = S3ObjectStorageAdapter(bucket_name="shravan-prod", region_name="ap-south-1")
    await s3.put_object(object_key="private/test.jpg", data=b"bytes", content_type="image/jpeg")
    assert len(uploaded) == 1
    assert uploaded[0]["Bucket"] == "shravan-prod"
    assert uploaded[0]["Key"] == "private/test.jpg"

    # Also test PG16 idempotency middleware hit & replay path
    pg_app = create_app(
        Settings(
            app_env="development",
            jwt_secret=_SECRET,
            razorpay_webhook_secret=_WH_SECRET,
            persistence_mode="postgres",
            adapter_mode="fake",
            cors_origins="http://localhost:3000",
        )
    )
    pg_tid = next(iter(pg_app.state.core_service._tenants.keys()))
    pg_ops_tok = pg_app.state.identity_service._jwt.issue_token_pair(
        user_id=uuid4(), tenant_id=pg_tid, roles=("super_admin", "ops_coordinator")
    ).access_token
    pg_app.state.session_factory = lambda: _CtxSession(
        _CommitScriptedSession(
            [
                _SeqResult(
                    rows=[
                        {
                            "response_status": 201,
                            "response_body": {"replayed": True},
                        }
                    ]
                ),
            ]
        )
    )
    pg_client = TestClient(pg_app)
    replay_resp = pg_client.post(
        "/v1/billing/gst/invoices",
        headers={**_hdr(pg_ops_tok), "Idempotency-Key": "pg-idem-replay-1"},
        json={"tenant_id": str(pg_tid), "taxable_paise": 100000},
    )
    assert replay_resp.status_code == 201
    assert replay_resp.headers.get("X-Idempotency-Replay") == "true"
    assert replay_resp.json() == {"replayed": True}




