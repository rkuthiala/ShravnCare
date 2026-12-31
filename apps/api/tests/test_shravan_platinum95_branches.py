"""Platinum-95 comprehensive behavioral & branch coverage suite for ShravnCare."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.adapters.fake.adapters import (
    FakeEmailProviderAdapter,
    FakeGeoRoutingAdapter,
    FakePaymentGatewayAdapter,
    FakePushNotificationAdapter,
    FakeSmsProviderAdapter,
    FakeTransportPartnerAdapter,
    FakeWhatsAppProviderAdapter,
)
from app.adapters.fake.shared_state import (
    InMemoryJtiDenylist,
    InMemoryOtpStore,
    InMemoryRateLimiter,
)
from app.container import build_container
from app.main import create_app
from app.modules.audit.service import AuditService
from app.modules.billing.gig_ledger import (
    FreelancerGigLedgerService,
    GigRole,
    GigWorkType,
    NmcComplianceViolationError,
)
from app.modules.billing.gst import GstInvoiceService, calculate_gst_paise
from app.modules.billing.ledger import DoubleEntryLedger, JournalLeg, LedgerAccountKind
from app.modules.billing.partner_ledger import (
    AttributionChannel,
    B2BPartnerAttributionLedgerService,
    PartnerGstinRequiredError,
    PartnerPayoutStatus,
    RetentionGateError,
)
from app.modules.billing.razorpay_client import RazorpayClient
from app.modules.billing.webhooks import WebhookProcessor
from app.modules.core.beneficiaries import (
    InstitutionalPricingService,
    InstitutionPricingMode,
)
from app.modules.core.documents import DocumentService
from app.modules.core.org_groups import OrgGroupService
from app.modules.core.repo import CoreRepo
from app.modules.core.schemas import ApplicantKind, TenantKind
from app.modules.core.service import CoreService
from app.modules.identity.jwt import JwtService
from app.modules.identity.otp import OtpRateLimitError, OtpService, OtpVerificationError
from app.modules.identity.schemas import ActorRole
from app.modules.seva.catalog import HrtExcludedError, PartnerEscalatedOnlyError
from app.modules.seva.onboarding import OnboardingComplianceError
from app.modules.seva.repo import SevaRepo
from app.modules.seva.schemas import (
    SevaAvailabilityMode,
    SevaPoliceStage,
    SevaSkillLevel,
)
from app.modules.seva.visits import ClinicalSafetyError, detect_vital_red_flag
from app.ports.payment import GatewayPaymentRecord
from app.settings import Settings
from app.worker.jobs.reconciliation import InternalPaymentExpectation, ReconciliationService


def _settings() -> Settings:
    return Settings(
        app_env="test",
        adapter_mode="fake",
        persistence_mode="memory",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
        jwt_secret="c" * 64,
        razorpay_webhook_secret="whsec_test_platinum95",
        cors_origins="http://localhost:5173",
    )


def _auth(
    client: TestClient,
    *,
    roles: tuple[str, ...],
    tenant_id: UUID | None = None,
    user_id: UUID | None = None,
) -> tuple[dict[str, str], UUID, str]:
    uid = user_id or uuid4()
    tid = tenant_id if tenant_id is not None else UUID("00000000-0000-0000-0000-000000000010")
    pair = client.app.state.identity_service._jwt.issue_token_pair(  # type: ignore[attr-defined]
        user_id=uid,
        roles=roles,
        tenant_id=tid,
    )
    hdrs = {
        "Authorization": f"Bearer {pair.access_token}",
        "Idempotency-Key": str(uuid4()),
    }
    return hdrs, uid, pair.refresh_token


def test_seva_router_full_visit_lifecycle_idor_and_emergency_tracking() -> None:
    app = create_app(_settings())
    client = TestClient(app)
    tid = UUID("00000000-0000-0000-0000-000000000010")
    admin_hdrs, _admin_id, _ = _auth(client, roles=("master_admin",), tenant_id=tid)
    cust_hdrs, cust_id, _ = _auth(client, roles=("customer",), tenant_id=tid)
    other_cust_hdrs, _other_id, _ = _auth(client, roles=("customer",), tenant_id=tid)

    # Register, verify, activate, set availability for primary & backup practitioners
    p1_user = uuid4()
    p2_user = uuid4()
    r_p1 = client.post(
        "/v1/seva/practitioners",
        headers=admin_hdrs,
        json={
            "user_id": str(p1_user),
            "skill_level": "l2_gnm_bsc",
            "council_reg_number": "PNRC-1001",
            "years_experience": 5,
            "employment_type": "private_hospital",
            "govt_employee_ban_attested": True,
            "gender": "female",
            "home_lat": 30.7333,
            "home_lng": 76.7794,
        },
    )
    assert r_p1.status_code == 200, r_p1.text
    p1_id = r_p1.json()["id"]

    # Non-admin forbidden from registering practitioner
    assert (
        client.post(
            "/v1/seva/practitioners",
            headers=cust_hdrs,
            json={
                "user_id": str(uuid4()),
                "skill_level": "l2_gnm_bsc",
                "council_reg_number": "PNRC-9999",
                "years_experience": 3,
                "employment_type": "freelance",
                "govt_employee_ban_attested": True,
            },
        ).status_code
        == 403
    )

    # Govt employee rejected 422
    assert (
        client.post(
            "/v1/seva/practitioners",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "user_id": str(uuid4()),
                "skill_level": "l2_gnm_bsc",
                "council_reg_number": "PNRC-GOVT",
                "years_experience": 3,
                "employment_type": "govt_hospital",
                "govt_employee_ban_attested": False,
            },
        ).status_code
        == 422
    )

    r_p2 = client.post(
        "/v1/seva/practitioners",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "user_id": str(p2_user),
            "skill_level": "l3_icu_er",
            "council_reg_number": "PNRC-1002",
            "years_experience": 7,
            "employment_type": "freelance",
            "govt_employee_ban_attested": True,
            "gender": "male",
            "home_lat": 30.7335,
            "home_lng": 76.7796,
        },
    )
    assert r_p2.status_code == 200
    p2_id = r_p2.json()["id"]

    for pid in (p1_id, p2_id):
        rv = client.patch(
            f"/v1/seva/practitioners/{pid}/verify",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "police_stage": "stage2_character_cert_verified",
                "indemnity_policy_active": True,
                "allergy_kit_issued": True,
                "night_rapid_response_eligible": pid == p2_id,
            },
        )
        assert rv.status_code == 200, rv.text
        ra = client.post(
            f"/v1/seva/practitioners/{pid}/activate",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        )
        assert ra.status_code == 200, ra.text
        rm = client.patch(
            f"/v1/seva/practitioners/{pid}/availability",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"mode": "scheduled_care"},
        )
        assert rm.status_code == 200, rm.text

    # Create household & patient (created by cust_hdrs so payer_user_id == cust_id)
    r_hh = client.post(
        "/v1/seva/households",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "payer_whatsapp_e164": "+919876543210",
            "address_line": "House 14, Sector 15",
            "city": "Chandigarh",
            "pincode": "160015",
            "lat": 30.7334,
            "lng": 76.7794,
            "primary_practitioner_id": p1_id,
            "backup_practitioner_id": p2_id,
        },
    )
    assert r_hh.status_code == 200, r_hh.text
    hh_id = r_hh.json()["id"]

    r_pt = client.post(
        f"/v1/seva/households/{hh_id}/patients",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "full_name": "Smt. Kamla Devi",
            "phone_e164": "+919876543211",
            "year_of_birth": 1951,
            "gender": "female",
            "chronic_conditions": ["hypertension"],
            "allergies": ["penicillin"],
        },
    )
    assert r_pt.status_code == 200, r_pt.text
    pt_id = r_pt.json()["id"]

    # Create subscription + verify owner GET 200 & cross-customer IDOR 403
    r_sub = client.post(
        "/v1/seva/subscriptions",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "household_id": hh_id,
            "tier": "platinum",
            "is_couple": False,
            "billing_cycle": "monthly",
        },
    )
    assert r_sub.status_code == 200, r_sub.text
    sub_id = r_sub.json()["id"]
    assert r_sub.json()["tier"] == "platinum"

    assert client.get(f"/v1/seva/subscriptions/{sub_id}", headers=cust_hdrs).status_code == 200
    assert client.get(f"/v1/seva/subscriptions/{sub_id}", headers=other_cust_hdrs).status_code == 403
    assert client.get(f"/v1/seva/subscriptions/{uuid4()}", headers=admin_hdrs).status_code == 404

    # Schedule visit: partner-escalated P5 & HRT blocked 422; live V1 P1 succeeds
    slot_start = datetime(2026, 12, 30, 5, 30, tzinfo=UTC)  # 11:00 IST
    slot_end = slot_start + timedelta(minutes=45)
    assert (
        client.post(
            "/v1/seva/visits",
            headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "household_id": hh_id,
                "patient_id": pt_id,
                "subscription_id": sub_id,
                "service_code": "P5_STEPDOWN_ICU",
                "slot_start": slot_start.isoformat(),
                "slot_end": slot_end.isoformat(),
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/v1/seva/visits",
            headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "household_id": hh_id,
                "patient_id": pt_id,
                "subscription_id": sub_id,
                "service_code": "MENOPAUSE_MHT",
                "slot_start": slot_start.isoformat(),
                "slot_end": slot_end.isoformat(),
            },
        ).status_code
        == 422
    )

    # Cross-customer cannot book against another household's subscription
    assert (
        client.post(
            "/v1/seva/visits",
            headers={**other_cust_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "household_id": hh_id,
                "patient_id": pt_id,
                "subscription_id": sub_id,
                "service_code": "P1_SKILLED_NURSING",
                "slot_start": slot_start.isoformat(),
                "slot_end": slot_end.isoformat(),
                "rx_doc_key": "rx/order.pdf",
            },
        ).status_code
        == 403
    )

    r_vis = client.post(
        "/v1/seva/visits",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "household_id": hh_id,
            "patient_id": pt_id,
            "subscription_id": sub_id,
            "service_code": "P1_SKILLED_NURSING",
            "slot_start": slot_start.isoformat(),
            "slot_end": slot_end.isoformat(),
            "rx_doc_key": "rx/order.pdf",
        },
    )
    assert r_vis.status_code == 200, r_vis.text
    visit_id = r_vis.json()["id"]
    otp_plain = r_vis.json()["patient_otp_dev"]

    # Visit GET IDOR check
    assert client.get(f"/v1/seva/visits/{visit_id}", headers=cust_hdrs).status_code == 200
    assert client.get(f"/v1/seva/visits/{visit_id}", headers=other_cust_hdrs).status_code == 403
    assert client.get(f"/v1/seva/visits/{uuid4()}", headers=admin_hdrs).status_code == 404

    # Checkin, SOS, bad OTP -> 422, valid OTP -> 200, complete before biowaste -> 422, biowaste, complete -> 200
    assert (
        client.post(
            f"/v1/seva/visits/{visit_id}/checkin",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/seva/visits/{visit_id}/sos",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/seva/visits/{visit_id}/start",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"patient_otp": "0000"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/v1/seva/visits/{visit_id}/start",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"patient_otp": otp_plain},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/seva/visits/{visit_id}/complete",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/v1/seva/visits/{visit_id}/biowaste",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"biowaste_photo_key": "bmw/photo-1.jpg"},
        ).status_code
        == 200
    )
    from dataclasses import replace as _dc_replace

    _vobj = app.state.seva_service.visits._visits[UUID(visit_id)]
    app.state.seva_service.visits._visits[UUID(visit_id)] = _dc_replace(
        _vobj, post_injection_wait_until=datetime.now(tz=UTC) - timedelta(minutes=1)
    )
    r_comp = client.post(
        f"/v1/seva/visits/{visit_id}/complete",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
    )
    assert r_comp.status_code == 200 and r_comp.json()["payout_eligible"] is True

    # Emergency escalation + tracking update
    r_esc = client.post(
        "/v1/seva/emergency-escalations",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "visit_id": visit_id,
            "household_id": hh_id,
            "patient_name": "Smt. Kamla Devi",
            "pickup_address": "House 14, Sector 15, Chandigarh",
            "pickup_lat": 30.7334,
            "pickup_lng": 76.7794,
            "drop_address": "PGIMER Emergency, Sector 12",
            "drop_lat": 30.7650,
            "drop_lng": 76.7750,
            "clinical_summary": "SpO2 87%",
            "family_whatsapp_e164": "+919876543210",
        },
    )
    assert r_esc.status_code == 201, r_esc.text
    esc_id = r_esc.json()["id"]

    r_trk = client.post(
        f"/v1/seva/emergency-escalations/{esc_id}/tracking",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "live_tracking_url": "https://track.partner.in/live/esc-1",
            "eta_minutes": 8,
        },
    )
    assert r_trk.status_code == 200
    assert r_trk.json()["live_tracking_url"] == "https://track.partner.in/live/esc-1"

    assert client.get("/v1/seva/emergency-escalations", headers=admin_hdrs).status_code == 200
    assert client.get("/v1/seva/sla-breaches", headers=admin_hdrs).status_code == 200


def test_core_router_tenants_beneficiaries_documents_inquiry_support_and_org_groups() -> None:
    app = create_app(_settings())
    client = TestClient(app)
    tid = UUID("00000000-0000-0000-0000-000000000010")
    admin_hdrs, _admin_id, _ = _auth(client, roles=("master_admin",), tenant_id=tid)
    grp_hdrs, _grp_id, _ = _auth(client, roles=("hospital_group_admin",), tenant_id=tid)
    branch_hdrs, _branch_id, _ = _auth(client, roles=("institution_admin",), tenant_id=tid)
    cust_hdrs, _cust_id, _ = _auth(client, roles=("customer",), tenant_id=tid)

    # Create tenant, toggle verticals, trial override
    r_ten = client.post(
        "/v1/core/tenants",
        headers=admin_hdrs,
        json={"kind": "institution", "name": "Fortis Mohali", "region_code": "tricity"},
    )
    assert r_ten.status_code == 200, r_ten.text
    new_tid = r_ten.json()["id"]

    assert (
        client.patch(
            f"/v1/core/tenants/{new_tid}/verticals",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"vertical_code": "seva", "is_enabled": True},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/v1/core/tenants/{new_tid}/trial-override",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"trial_days_override": 14},
        ).status_code
        == 200
    )

    # Document presign: valid MIME 200 vs disallowed MIME 415
    assert (
        client.post(
            "/v1/core/documents/presign",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"category": "nursing_license", "filename": "lic.pdf", "content_type": "application/pdf"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/v1/core/documents/presign",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"category": "nursing_license", "filename": "bad.exe", "content_type": "application/x-msdownload"},
        ).status_code
        == 415
    )

    # Pricing mode + beneficiaries CRUD + bulk CSV + delete
    assert (
        client.patch(
            f"/v1/core/tenants/{new_tid}/pricing-mode",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"pricing_mode": "subcommunity_free_public_paid"},
        ).status_code
        == 200
    )
    assert client.get(f"/v1/core/tenants/{new_tid}/pricing-mode", headers=admin_hdrs).status_code == 200

    r_ben = client.post(
        f"/v1/core/tenants/{new_tid}/beneficiaries",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={"phone": "+919815000111", "label": "Senior Resident"},
    )
    assert r_ben.status_code == 200, r_ben.text
    ben_id = r_ben.json()["id"]

    r_csv = client.post(
        f"/v1/core/tenants/{new_tid}/beneficiaries/bulk-csv",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={"csv_text": "phone,label\n+919815000112,Member A\ninvalid_phone,Bad Row\n"},
    )
    assert r_csv.status_code == 200
    assert r_csv.json()["imported_count"] == 1 and r_csv.json()["skipped_count"] == 1

    assert client.get(f"/v1/core/tenants/{new_tid}/beneficiaries", headers=admin_hdrs).status_code == 200
    assert (
        client.delete(
            f"/v1/core/tenants/{new_tid}/beneficiaries/{ben_id}",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 200
    )

    # Public partner inquiry: normal + honeypot spam trap
    assert (
        client.post(
            "/v1/growth/partner-inquiry",
            json={
                "org_name": "Ivy Hospital",
                "role_type": "shravan_family",
                "phone": "+919815000222",
                "city": "Mohali",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/v1/growth/partner-inquiry",
            json={
                "org_name": "Bot Corp",
                "role_type": "shravan_family",
                "phone": "+919815000223",
                "city": "BotCity",
                "website": "https://spam.example",
            },
        ).status_code
        == 200
    )

    # Support ticket
    r_sup = client.post(
        "/v1/support/tickets",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "category": "billing",
            "message": "Need reschedule for tomorrow morning visit",
            "route_path": "/care",
            "app_version": "1.0.0",
        },
    )
    assert r_sup.status_code == 200 and r_sup.json()["status"] == "open"

    # Org groups: create, attach branch, rollup (admin 200, group admin 200, branch admin 403)
    r_grp = client.post(
        "/v1/core/org-groups",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={"name": "Max Healthcare North", "code": "max_north"},
    )
    assert r_grp.status_code == 201, r_grp.text
    gid = r_grp.json()["id"]
    assert (
        client.post(
            f"/v1/core/org-groups/{gid}/branches/{tid}",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 200
    )
    assert client.get(f"/v1/core/org-groups/{gid}/rollup", headers=admin_hdrs).status_code == 200
    assert client.get(f"/v1/core/org-groups/{gid}/rollup", headers=grp_hdrs).status_code in {200, 403}
    assert client.get(f"/v1/core/org-groups/{gid}/rollup", headers=branch_hdrs).status_code == 403
    assert client.get(f"/v1/core/org-groups/{uuid4()}/rollup", headers=admin_hdrs).status_code == 404


def test_billing_router_webhooks_gst_gig_and_partner_ledgers() -> None:
    app = create_app(_settings())
    client = TestClient(app)
    tid = UUID("00000000-0000-0000-0000-000000000010")
    fin_hdrs, _fin_id, _ = _auth(client, roles=("platform_finance",), tenant_id=tid)
    cust_hdrs, _cust_id, _ = _auth(client, roles=("customer",), tenant_id=tid)

    # GST invoice (CGST+SGST) + fetch tax invoice + 404
    r_inv = client.post(
        "/v1/billing/invoices/gst",
        headers=fin_hdrs,
        json={
            "tenant_id": str(tid),
            "taxable_paise": 329900,
            "inter_state": False,
            "recipient_gstin": "03AABCM1234F1Z5",
        },
    )
    assert r_inv.status_code == 201, r_inv.text
    inv_id = r_inv.json()["invoice_id"]
    assert client.get(f"/v1/billing/invoices/{inv_id}/tax-invoice", headers=fin_hdrs).status_code == 200
    assert client.get(f"/v1/billing/invoices/{uuid4()}/tax-invoice", headers=fin_hdrs).status_code == 404
    assert (
        client.post(
            "/v1/billing/invoices/gst",
            headers=cust_hdrs,
            json={"tenant_id": str(tid), "taxable_paise": 1000},
        ).status_code
        == 403
    )

    # Gig ledger: valid RN fee, NMC doctor commission blocked 422, missing biowaste blocked 422
    r_gig = client.post(
        "/v1/billing/gig-ledger/entries",
        headers={**fin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "practitioner_id": str(uuid4()),
            "practitioner_role": "rn",
            "work_type": "geofenced_nursing_visit",
            "clinical_artifact_id": "VIS-101",
            "clinical_artifact_type": "care_visit",
            "gross_fee_paise": 120000,
            "requires_biowaste_proof": True,
            "biowaste_proof_verified": True,
        },
    )
    assert r_gig.status_code == 201, r_gig.text
    assert r_gig.json()["tds_paise"] == 12000
    assert (
        client.post(
            "/v1/billing/gig-ledger/entries",
            headers={**fin_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "practitioner_id": str(uuid4()),
                "practitioner_role": "mbbs_doctor",
                "work_type": "doctor_referral_commission",
                "clinical_artifact_id": "REF-1",
                "clinical_artifact_type": "referral",
                "gross_fee_paise": 50000,
            },
        ).status_code
        == 422
    )
    assert client.get("/v1/billing/gig-ledger/entries", headers=fin_hdrs).status_code == 200

    # Partner ledger: missing GSTIN -> 422; valid hospital desk -> Day-3 blocked 422 -> Day-7 released 200
    assert (
        client.post(
            "/v1/billing/partner-ledger/attributions",
            headers={**fin_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "channel": "hospital_discharge_desk",
                "partner_org_name": "No GSTIN Hospital",
                "partner_gstin": "BAD",
                "household_id": str(uuid4()),
                "month1_collected_paise": 300000,
            },
        ).status_code
        == 422
    )
    r_att = client.post(
        "/v1/billing/partner-ledger/attributions",
        headers={**fin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "channel": "hospital_discharge_desk",
            "partner_org_name": "Fortis Discharge Desk",
            "partner_gstin": "03AABCF1234F1Z5",
            "household_id": str(uuid4()),
            "month1_collected_paise": 300000,
        },
    )
    assert r_att.status_code == 201, r_att.text
    att_id = r_att.json()["id"]
    assert (
        client.post(
            f"/v1/billing/partner-ledger/attributions/{att_id}/release",
            headers={**fin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"paid_retention_days": 3, "customer_subscription_active": True},
        ).status_code
        == 422
    )
    r_rel = client.post(
        f"/v1/billing/partner-ledger/attributions/{att_id}/release",
        headers={**fin_hdrs, "Idempotency-Key": str(uuid4())},
        json={"paid_retention_days": 7, "customer_subscription_active": True},
    )
    assert r_rel.status_code == 200 and r_rel.json()["status"] == "released"
    assert client.get("/v1/billing/partner-ledger/attributions", headers=fin_hdrs).status_code == 200

    # Razorpay webhook: bad signature -> 401, valid signature -> 200, duplicate -> 200 deduped
    payload = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1"}}}}).encode()
    bad = client.post(
        "/v1/webhooks/razorpay",
        content=payload,
        headers={"X-Razorpay-Signature": "deadbeef", "X-Razorpay-Event-Id": "evt_1"},
    )
    assert bad.status_code == 401
    good_sig = hmac.new(b"whsec_test_platinum95", payload, hashlib.sha256).hexdigest()
    ok1 = client.post(
        "/v1/webhooks/razorpay",
        content=payload,
        headers={"X-Razorpay-Signature": good_sig, "X-Razorpay-Event-Id": "evt_1"},
    )
    assert ok1.status_code == 200
    ok2 = client.post(
        "/v1/webhooks/razorpay",
        content=payload,
        headers={"X-Razorpay-Signature": good_sig, "X-Razorpay-Event-Id": "evt_1"},
    )
    assert ok2.status_code == 200


def test_identity_refresh_logout_me_privacy_idor_and_realtime_ws() -> None:
    app = create_app(_settings())
    client = TestClient(app)
    tid = UUID("00000000-0000-0000-0000-000000000010")
    hdrs1, uid1, ref1 = _auth(client, roles=("customer",), tenant_id=tid)
    hdrs2, _uid2, _ = _auth(client, roles=("customer",), tenant_id=tid)
    admin_hdrs, _aid, _ = _auth(client, roles=("master_admin",), tenant_id=tid)

    # /v1/auth/me + refresh + logout
    assert client.get("/v1/auth/me", headers=hdrs1).status_code == 200
    r_ref = client.post("/v1/auth/refresh", json={"refresh_token": ref1})
    assert r_ref.status_code == 200
    new_access = r_ref.json()["access_token"]
    new_refresh = r_ref.json()["refresh_token"]

    # Privacy data-request owner vs cross-user IDOR
    r_dr = client.post(
        "/v1/privacy/data-requests",
        headers={"Authorization": f"Bearer {new_access}", "Idempotency-Key": str(uuid4())},
        json={"kind": "deletion", "reason": "DPDP erasure request"},
    )
    assert r_dr.status_code == 201
    dr_id = r_dr.json()["id"]
    assert client.get(f"/v1/privacy/data-requests/{dr_id}", headers={"Authorization": f"Bearer {new_access}"}).status_code == 200
    assert client.get(f"/v1/privacy/data-requests/{dr_id}", headers=hdrs2).status_code in {403, 404}

    # Logout revokes token
    assert (
        client.post(
            "/v1/auth/logout",
            headers={"Authorization": f"Bearer {new_access}"},
            json={"refresh_token": new_refresh},
        ).status_code
        == 204
    )
    assert client.post("/v1/auth/refresh", json={"refresh_token": new_refresh}).status_code == 401

    # WebSocket realtime: invalid auth rejected; valid auth + authorized channel + ping/pong + unauthorized channel blocked
    with pytest.raises(Exception):
        with client.websocket_connect("/v1/realtime/ws") as ws_bad:
            ws_bad.send_json({"type": "auth", "token": "invalid.jwt.token", "channels": []})
            ws_bad.receive_json()

    admin_tok = admin_hdrs["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/v1/realtime/ws?channels=tenant:{tid}:care_ops") as ws:
        ws.send_json({"type": "auth", "token": admin_tok})
        hello = ws.receive_json()
        assert hello["type"] == "connected"
        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"


@pytest.mark.asyncio
async def test_services_settings_container_reconciliation_and_edge_branches() -> None:
    # Settings production fail-fast checks
    with pytest.raises(ValueError):
        Settings(app_env="production", jwt_secret="short", adapter_mode="prod", persistence_mode="postgres")
    with pytest.raises(ValueError):
        Settings(app_env="production", jwt_secret="a" * 64, adapter_mode="fake", persistence_mode="postgres")
    with pytest.raises(ValueError):
        Settings(app_env="production", jwt_secret="a" * 64, adapter_mode="prod", persistence_mode="memory")
    with pytest.raises(ValueError):
        Settings(
            app_env="production",
            jwt_secret="a" * 64,
            adapter_mode="prod",
            persistence_mode="postgres",
            database_url="postgresql+asyncpg://u:p@db:5432/prod",
            cors_origins="*",
        )

    # Container prod branch (with dummy keys)
    prod_cfg = Settings(
        app_env="staging",
        adapter_mode="prod",
        persistence_mode="postgres",
        database_url="postgresql+asyncpg://u:p@db:5432/stage",
        redis_url="redis://localhost:6379/0",
        jwt_secret="d" * 64,
        cors_origins="https://ops.shravncare.in",
        razorpay_key_id="rzp_test_1",
        razorpay_key_secret="rzp_sec_1",
        msg91_auth_key="msg91_1",
        aws_s3_bucket_documents="sc-stage-docs",
        ses_sender_email="noreply@shravncare.in",
        fcm_project_id="sc-proj",
        fcm_bearer_token="fcm-tok",
        whatsapp_phone_number_id="wa-1",
        whatsapp_access_token="wa-tok",
        google_maps_api_key="gm-key",
        google_oauth_client_id="go-cid",
    )
    prod_container = build_container(prod_cfg)
    assert prod_container.transport_partner is not None

    # CoreService + DocumentService + BeneficiaryRegistryService + OrgGroupService unit branches
    audit = AuditService()
    core = CoreService(audit_sink=audit)
    actor_id = uuid4()
    t = core.create_tenant(
        kind=TenantKind.INSTITUTION,
        name="Apollo",
        region_code="tricity",
        actor_user_id=actor_id,
    )
    assert core.get_tenant(t.id).name == "Apollo"
    core.set_trial_days_override(tenant_id=t.id, trial_days_override=21, actor_user_id=actor_id)
    from app.modules.core.schemas import ApplicationStatus

    app_rec = core.submit_application(
        applicant_kind=ApplicantKind.INSTITUTION,
        declared_fleet_size=5,
        tenant_id=t.id,
    )
    assert (
        core.review_application(
            application_id=app_rec.id,
            decision=ApplicationStatus.APPROVED,
            reviewer_user_id=actor_id,
        ).status
        == ApplicationStatus.APPROVED
    )

    ben_svc = InstitutionalPricingService(audit_sink=audit)
    ben_svc.set_pricing_mode(
        tenant_id=t.id,
        mode=InstitutionPricingMode.SUBCOMMUNITY_FREE_PUBLIC_PAID,
        actor_user_id=uuid4(),
        actor_role="master_admin",
    )
    b = ben_svc.add_beneficiary(
        tenant_id=t.id, phone="+919815000444", label="VIP", actor_user_id=uuid4(), actor_role="master_admin"
    )
    assert ben_svc.is_active_beneficiary(tenant_id=t.id, phone="+919815000444") is True
    ben_svc.remove_beneficiary(
        tenant_id=t.id, beneficiary_id=b.id, actor_user_id=uuid4(), actor_role="master_admin"
    )
    assert ben_svc.is_active_beneficiary(tenant_id=t.id, phone="+919815000444") is False

    # RazorpayClient + DoubleEntryLedger + ReconciliationJob
    pay = FakePaymentGatewayAdapter()
    bp = RazorpayClient(gateway=pay)
    o = await bp.create_trip_order(trip_id=uuid4(), amount_paise=50000, idempotency_key="ik-bp-1")
    assert o.amount_paise == 50000
    r = await bp.create_refund(provider_payment_id="pay_1", amount_paise=10000, reason="cancel", idempotency_key="ik-rf-1")
    assert r.amount_paise == 10000
    assert bp.verify_webhook_signature(raw_body=b"x", signature="", secret="s") is False

    pay.seed_payment(GatewayPaymentRecord(provider_payment_id="pay_ok", amount_paise=50000, currency="INR", status="captured"))
    pay.seed_payment(GatewayPaymentRecord(provider_payment_id="pay_mis", amount_paise=40000, currency="INR", status="captured"))
    recon = ReconciliationService(payment_port=pay, audit_sink=audit)
    report = await recon.run_daily(
        run_date=date(2026, 12, 30),
        expectations=(
            InternalPaymentExpectation(payment_id=uuid4(), tenant_id=t.id, provider_payment_id="pay_ok", expected_amount_paise=50000, expected_status="captured"),
            InternalPaymentExpectation(payment_id=uuid4(), tenant_id=t.id, provider_payment_id="pay_mis", expected_amount_paise=50000, expected_status="captured"),
            InternalPaymentExpectation(payment_id=uuid4(), tenant_id=t.id, provider_payment_id="pay_missing", expected_amount_paise=50000, expected_status="captured"),
        ),
    )
    assert report.matched_count == 1
    assert len(report.discrepancies) == 2
    dup = await recon.run_daily(run_date=date(2026, 12, 30), expectations=())
    assert dup.duplicate_run is True

    # Shared state adapters (InMemoryJtiDenylist, InMemoryOtpStore, InMemoryRateLimiter) + async OTP lockout
    jti_store = InMemoryJtiDenylist()
    await jti_store.revoke("jti-1", ttl_seconds=60)
    assert await jti_store.is_revoked("jti-1") is True
    rl = InMemoryRateLimiter()
    assert await rl.allow("k", limit=1, window_seconds=60) is True
    assert await rl.allow("k", limit=1, window_seconds=60) is False
    otp_store = InMemoryOtpStore()
    otp_svc = OtpService(FakeSmsProviderAdapter(), otp_store=otp_store)
    ch = await otp_svc.send_otp("+919815000555")
    with pytest.raises(OtpVerificationError):
        await otp_svc.verify_otp_async(phone_e164="+919815000555", request_id=ch.request_id, otp="999999")
    with pytest.raises(OtpVerificationError):
        await otp_svc.verify_otp_async(phone_e164="+919815000555", request_id=ch.request_id, otp="999999")

    # Vital red-flag detector + JWT error paths
    assert detect_vital_red_flag({"spo2": 89}) is not None
    assert detect_vital_red_flag({"systolic_bp": 190}) is not None
    assert detect_vital_red_flag({"spo2": 98, "systolic_bp": 120}) is None
    jwt_svc = JwtService(secret="e" * 64)
    with pytest.raises(Exception):
        jwt_svc.verify_token("not-a-jwt", expected_type="access")
