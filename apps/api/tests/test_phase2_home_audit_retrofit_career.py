"""Platinum-95 test suite for Phase 2: Home Safety Audit, Turnkey Retrofit & Career Ladder."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.seva.career_ladder import (
    AccreditationBody,
    CaregiverTier,
    CertificationSnapshot,
    SopModuleCode,
    UpskillingCreditError,
    build_off_platform_forfeiture_entry,
    build_partner_redemption_entry,
    build_visit_accrual_entry,
    compute_tier_payout_paise,
    evaluate_career_progression,
)
from app.modules.seva.home_audit import (
    HOME_AUDIT_FEE_PAISE,
    AuditCreditError,
    HazardSeverity,
    HomeAuditHazardInput,
    HssatDomain,
    InvalidPhotoMagicBytesError,
    InvalidReportTokenError,
    SteadiRiskBand,
    apply_retainer_credit,
    detect_image_magic_bytes,
    issue_nri_report_token,
    score_hssat_and_safety,
    score_steadi,
    validate_and_key_private_photo,
    verify_nri_report_token,
)
from app.modules.seva.phase2_repo import SevaPhase2Repo
from app.modules.seva.retrofit import (
    AnchorLoadTestProofRequiredError,
    RetrofitPackCode,
    RetrofitProofKind,
    RetrofitStateTransitionError,
    RetrofitStatus,
    assert_valid_retrofit_transition,
    build_retrofit_quote,
    validate_retrofit_completion,
)
from app.settings import Settings

_TEST_SECRET = "a" * 64
_JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 64
_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
_WEBP_BYTES = b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 64


def _steadi_answers(*, high_risk: bool = True) -> dict[str, bool]:
    base = {
        "fallen_past_year": high_risk,
        "use_cane_or_walker": high_risk,
        "sometimes_unsteady": high_risk,
        "steady_self_on_furniture": False,
        "worried_about_falling": False,
        "push_with_hands_to_stand": False,
        "trouble_stepping_onto_curb": False,
        "rush_to_toilet": False,
        "lost_feeling_in_feet": False,
        "medicine_makes_lightheaded": False,
        "medicine_for_sleep_or_mood": False,
        "often_feel_sad_or_depressed": False,
    }
    return base


def _make_client() -> tuple[TestClient, Any, UUID, dict[str, str], dict[str, str]]:
    cfg = Settings(
        app_env="development",
        jwt_secret=_TEST_SECRET,
        persistence_mode="memory",
        adapter_mode="fake",
        cors_origins="http://localhost:3000",
    )
    app = create_app(cfg)
    client = TestClient(app)
    tid = next(iter(app.state.core_service._tenants.keys()))
    ops_uid = uuid4()
    cust_uid = uuid4()
    ops_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=ops_uid, tenant_id=tid, roles=("master_admin",)
    ).access_token
    cust_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=cust_uid, tenant_id=tid, roles=("customer",)
    ).access_token
    ops_headers = {"Authorization": f"Bearer {ops_tok}", "Idempotency-Key": str(uuid4())}
    cust_headers = {"Authorization": f"Bearer {cust_tok}", "Idempotency-Key": str(uuid4())}
    return client, app, tid, ops_headers, cust_headers


# ── 1. Pure Domain Core Unit Tests ───────────────────────────────────────────


def test_home_audit_steadi_hssat_credit_photos_and_hmac() -> None:
    low = score_steadi(_steadi_answers(high_risk=False))
    assert low.score == 0
    assert low.risk_band == SteadiRiskBand.LOW_FALL_RISK

    high = score_steadi(_steadi_answers(high_risk=True))
    assert high.score == 5  # 2 + 2 + 1
    assert high.risk_band == SteadiRiskBand.HIGH_FALL_RISK

    with pytest.raises(ValueError, match="Missing CDC STEADI"):
        score_steadi({"fallen_past_year": True})
    with pytest.raises(ValueError, match="Unknown CDC STEADI"):
        score_steadi({**_steadi_answers(high_risk=False), "extra_key": True})

    hazards = (
        HomeAuditHazardInput(
            domain=HssatDomain.BATHROOM,
            room_label="Master Bathroom",
            severity=HazardSeverity.RED,
            hazard_code="WET_MARBLE_NO_BAR",
            summary="Wet marble floor with no grab bars",
            recommended_fix="Install Grade-304 SS grab bar + anti-skid nano coating",
            estimated_cost_paise=450000,
            requires_wall_anchor=True,
        ),
        HomeAuditHazardInput(
            domain=HssatDomain.HALLWAY_THRESHOLDS,
            room_label="Bedroom Doorway",
            severity=HazardSeverity.AMBER,
            hazard_code="RAISED_SILL",
            summary="Raised marble door threshold",
            recommended_fix="Install beveled anti-trip threshold ramp",
            estimated_cost_paise=175000,
            requires_wall_anchor=False,
        ),
    )
    res = score_hssat_and_safety(_steadi_answers(high_risk=True), hazards)
    assert res.red_hazard_count == 1
    assert res.amber_hazard_count == 1
    assert res.green_domain_count == 6
    assert 0 <= res.safety_score <= 100
    assert res.domain_scores["BATHROOM"] == 65
    assert res.domain_scores["HALLWAY_THRESHOLDS"] == 85

    with pytest.raises(ValueError, match="non-negative"):
        score_hssat_and_safety(
            _steadi_answers(high_risk=False),
            (
                HomeAuditHazardInput(
                    domain=HssatDomain.BEDROOM,
                    room_label="Bed",
                    severity=HazardSeverity.AMBER,
                    hazard_code="BAD",
                    summary="Bad",
                    recommended_fix="Fix",
                    estimated_cost_paise=-1,
                ),
            ),
        )

    # ₹999 single-use 30-day credit
    now = datetime.now(UTC)
    cred = apply_retainer_credit(
        audit_completed_at=now,
        subscribed_at=now + timedelta(days=10),
        already_credited=False,
        retainer_month1_paise=499900,
    )
    assert cred.credit_paise == HOME_AUDIT_FEE_PAISE == 99900
    assert cred.net_month1_paise == 400000

    with pytest.raises(AuditCreditError, match="AUDIT_CREDIT_ALREADY_USED"):
        apply_retainer_credit(
            audit_completed_at=now,
            subscribed_at=now + timedelta(days=5),
            already_credited=True,
            retainer_month1_paise=499900,
        )
    with pytest.raises(AuditCreditError, match="AUDIT_CREDIT_WINDOW_EXPIRED"):
        apply_retainer_credit(
            audit_completed_at=now,
            subscribed_at=now + timedelta(days=31),
            already_credited=False,
            retainer_month1_paise=499900,
        )
    with pytest.raises(AuditCreditError, match="INVALID_RETAINER_AMOUNT"):
        apply_retainer_credit(
            audit_completed_at=now,
            subscribed_at=now + timedelta(days=1),
            already_credited=False,
            retainer_month1_paise=0,
        )

    # Magic bytes validation
    assert detect_image_magic_bytes(_JPEG_BYTES) == ("image/jpeg", "jpg")
    assert detect_image_magic_bytes(_PNG_BYTES) == ("image/png", "png")
    assert detect_image_magic_bytes(_WEBP_BYTES) == ("image/webp", "webp")
    with pytest.raises(InvalidPhotoMagicBytesError, match="PHOTO_EMPTY"):
        detect_image_magic_bytes(b"")
    with pytest.raises(InvalidPhotoMagicBytesError, match="PHOTO_EXCEEDS_5MB_LIMIT"):
        detect_image_magic_bytes(b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024))
    with pytest.raises(InvalidPhotoMagicBytesError, match="UNSUPPORTED_IMAGE_MAGIC_BYTES"):
        detect_image_magic_bytes(b"<svg><script>alert(1)</script></svg>")
    with pytest.raises(InvalidPhotoMagicBytesError, match="EXTERNAL_URL"):
        validate_and_key_private_photo(
            tenant_id=uuid4(),
            scope="home-audits",
            entity_id=uuid4(),
            raw_bytes=_JPEG_BYTES,
            original_filename="https://evil.example/x.jpg",
        )

    # HMAC report token
    aid, tid, hid = uuid4(), uuid4(), uuid4()
    tok, _ = issue_nri_report_token(
        audit_id=aid, tenant_id=tid, household_id=hid, secret=_TEST_SECRET, now=now
    )
    claims = verify_nri_report_token(token=tok, secret=_TEST_SECRET, now=now + timedelta(days=6))
    assert claims.audit_id == aid and claims.tenant_id == tid and claims.household_id == hid

    with pytest.raises(InvalidReportTokenError, match="REPORT_TOKEN_EXPIRED"):
        verify_nri_report_token(token=tok, secret=_TEST_SECRET, now=now + timedelta(days=8))
    with pytest.raises(InvalidReportTokenError, match="INVALID_REPORT_TOKEN_SIGNATURE"):
        verify_nri_report_token(token=tok + "tampered", secret=_TEST_SECRET, now=now)
    with pytest.raises(InvalidReportTokenError, match="MALFORMED_REPORT_TOKEN"):
        verify_nri_report_token(token="not-a-valid-token", secret=_TEST_SECRET, now=now)
    with pytest.raises(InvalidReportTokenError, match="MALFORMED_REPORT_TOKEN"):
        verify_nri_report_token(token="a.b.c", secret=_TEST_SECRET, now=now)
    with pytest.raises(ValueError, match="Signing secret"):
        issue_nri_report_token(audit_id=aid, tenant_id=tid, household_id=hid, secret="short")
    with pytest.raises(ValueError, match="ttl_seconds"):
        issue_nri_report_token(
            audit_id=aid, tenant_id=tid, household_id=hid, secret=_TEST_SECRET, ttl_seconds=0
        )


def test_retrofit_packs_and_anchor_bolt_liability_guard() -> None:
    q1 = build_retrofit_quote(pack_code=RetrofitPackCode.BATHROOM_FALL_PROOF)
    assert 999900 <= q1.subtotal_paise <= 1499900
    assert q1.contains_wall_mounted_rails is True
    assert q1.gst_paise == (q1.subtotal_paise * 1800) // 10000
    assert q1.total_paise == q1.subtotal_paise + q1.gst_paise

    q2 = build_retrofit_quote(pack_code=RetrofitPackCode.WHOLE_HOME_MOBILITY_NIGHT)
    assert 1699900 <= q2.subtotal_paise <= 2499900
    assert q2.contains_wall_mounted_rails is True

    with pytest.raises(ValueError, match="at least one RED or AMBER"):
        build_retrofit_quote(pack_code=RetrofitPackCode.CUSTOM_OT_RETROFIT, hazards=())

    custom_hazards = (
        HomeAuditHazardInput(
            domain=HssatDomain.BATHROOM,
            room_label="Bath",
            severity=HazardSeverity.RED,
            hazard_code="BAR1",
            summary="No bar",
            recommended_fix="Add SS304 bar",
            estimated_cost_paise=350000,
            requires_wall_anchor=True,
        ),
    )
    q3 = build_retrofit_quote(pack_code=RetrofitPackCode.CUSTOM_OT_RETROFIT, hazards=custom_hazards)
    assert q3.contains_wall_mounted_rails is True
    assert q3.subtotal_paise == 350000 + 199900

    with pytest.raises(RetrofitStateTransitionError):
        assert_valid_retrofit_transition(RetrofitStatus.QUOTED, RetrofitStatus.COMPLETED_VERIFIED)

    with pytest.raises(AnchorLoadTestProofRequiredError):
        validate_retrofit_completion(
            current_status=RetrofitStatus.PARTNER_DISPATCHED,
            contains_wall_mounted_rails=True,
            attached_proof_kinds={RetrofitProofKind.BEFORE},
        )
    with pytest.raises(AnchorLoadTestProofRequiredError):
        validate_retrofit_completion(
            current_status=RetrofitStatus.PARTNER_DISPATCHED,
            contains_wall_mounted_rails=True,
            attached_proof_kinds={RetrofitProofKind.BEFORE, RetrofitProofKind.AFTER},
        )
    # Passes with BEFORE + AFTER + ANCHOR_BOLT_LOAD_TEST
    validate_retrofit_completion(
        current_status=RetrofitStatus.PARTNER_DISPATCHED,
        contains_wall_mounted_rails=True,
        attached_proof_kinds={
            RetrofitProofKind.BEFORE,
            RetrofitProofKind.AFTER,
            RetrofitProofKind.ANCHOR_BOLT_LOAD_TEST,
        },
    )


def test_career_ladder_tiers_expiry_pause_and_upskilling_ledger() -> None:
    now = datetime.now(UTC)
    future = now + timedelta(days=180)
    past = now - timedelta(days=2)

    assert compute_tier_payout_paise(base_payout_paise=100000, tier=CaregiverTier.TIER_1_AIDE) == 100000
    assert compute_tier_payout_paise(base_payout_paise=100000, tier=CaregiverTier.TIER_2_GERIATRIC_SPECIALIST) == 115000
    assert compute_tier_payout_paise(base_payout_paise=100000, tier=CaregiverTier.TIER_3_SKILLED_RN) == 125000
    assert compute_tier_payout_paise(base_payout_paise=100000, tier=CaregiverTier.TIER_4_LEAD_COORDINATOR) == 140000
    with pytest.raises(ValueError, match="non-negative"):
        compute_tier_payout_paise(base_payout_paise=-10, tier=CaregiverTier.TIER_1_AIDE)

    with pytest.raises(ValueError, match="non-negative"):
        evaluate_career_progression(verified_visits_count=-1, certifications=())

    # Tier 1 -> Tier 2 -> Tier 3 -> Tier 4
    ev1 = evaluate_career_progression(verified_visits_count=5, certifications=(), now=now)
    assert ev1.tier == CaregiverTier.TIER_1_AIDE and ev1.pay_multiplier_bp == 10000

    c_t2 = (
        CertificationSnapshot(SopModuleCode.WOUND_CARE, "W1", now - timedelta(days=10), future, True),
        CertificationSnapshot(SopModuleCode.DEMENTIA_CARE, "D1", now - timedelta(days=10), future, True),
    )
    ev2 = evaluate_career_progression(verified_visits_count=25, certifications=c_t2, now=now)
    assert ev2.tier == CaregiverTier.TIER_2_GERIATRIC_SPECIALIST and ev2.pay_multiplier_bp == 11500

    c_t3 = c_t2 + (
        CertificationSnapshot(SopModuleCode.CATHETER_RYLES, "C1", now - timedelta(days=10), future, True),
        CertificationSnapshot(SopModuleCode.RN_CLINICAL_LEAD, "RN1", now - timedelta(days=10), future, True),
    )
    ev3 = evaluate_career_progression(verified_visits_count=60, certifications=c_t3, now=now)
    assert ev3.tier == CaregiverTier.TIER_3_SKILLED_RN and ev3.pay_multiplier_bp == 12500

    c_t4 = c_t3 + (
        CertificationSnapshot(SopModuleCode.VITALS_RPM, "V1", now - timedelta(days=10), future, True),
    )
    ev4 = evaluate_career_progression(verified_visits_count=110, certifications=c_t4, now=now)
    assert ev4.tier == CaregiverTier.TIER_4_LEAD_COORDINATOR and ev4.pay_multiplier_bp == 14000
    assert ev4.dispatch_paused_cert_expiry is False

    # Expired cert triggers automated dispatch pause
    c_expired = (
        CertificationSnapshot(SopModuleCode.WOUND_CARE, "W-OLD", now - timedelta(days=400), past, True),
        CertificationSnapshot(SopModuleCode.DEMENTIA_CARE, "D-UNVER", now - timedelta(days=10), future, False),
    )
    ev_exp = evaluate_career_progression(verified_visits_count=30, certifications=c_expired, now=now)
    assert ev_exp.dispatch_paused_cert_expiry is True
    assert SopModuleCode.WOUND_CARE in ev_exp.expired_modules

    # Off-platform forfeiture locks tier to TIER_1_AIDE (10000 bp)
    ev_forf = evaluate_career_progression(
        verified_visits_count=120, certifications=c_t4, off_platform_forfeited=True, now=now
    )
    assert ev_forf.tier == CaregiverTier.TIER_1_AIDE and ev_forf.pay_multiplier_bp == 10000

    # Upskilling credit ledger guards
    acc = build_visit_accrual_entry(visit_id=uuid4(), off_platform_forfeited=False)
    assert acc.amount_paise == 5000
    with pytest.raises(UpskillingCreditError, match="OFF_PLATFORM_FORFEITED"):
        build_visit_accrual_entry(visit_id=uuid4(), off_platform_forfeited=True)
    with pytest.raises(UpskillingCreditError, match="POSITIVE"):
        build_visit_accrual_entry(visit_id=uuid4(), off_platform_forfeited=False, credit_paise=0)
    with pytest.raises(UpskillingCreditError, match="ACCREDITED_TRAINING_PARTNER_REQUIRED"):
        build_partner_redemption_entry(
            current_balance_paise=10000,
            amount_paise=5000,
            training_partner_id=None,
            partner_active=False,
            enrollment_ref="CASH-OUT",
        )
    with pytest.raises(UpskillingCreditError, match="INSUFFICIENT"):
        build_partner_redemption_entry(
            current_balance_paise=1000,
            amount_paise=5000,
            training_partner_id=uuid4(),
            partner_active=True,
            enrollment_ref="ENR-1",
        )
    with pytest.raises(UpskillingCreditError, match="POSITIVE"):
        build_partner_redemption_entry(
            current_balance_paise=5000,
            amount_paise=0,
            training_partner_id=uuid4(),
            partner_active=True,
            enrollment_ref="ENR-2",
        )
    forf_entry = build_off_platform_forfeiture_entry(
        current_balance_paise=15000, incident_ref="INC-42"
    )
    assert forf_entry.amount_paise == -15000


# ── 2. Full FastAPI E2E Router & Security Tests ──────────────────────────────


def test_phase2_api_e2e_audit_retrofit_career_and_rbac() -> None:
    client, app, tid, ops_h, cust_h = _make_client()
    household_id = uuid4()
    sub_id = uuid4()

    # Customer cannot create home audit (ops RBAC)
    r_forb = client.post(
        "/v1/seva/home-audits",
        headers={**cust_h, "Idempotency-Key": str(uuid4())},
        json={"household_id": str(household_id), "steadi_answers": _steadi_answers()},
    )
    assert r_forb.status_code == 403

    # Create Home Audit
    r_audit = client.post(
        "/v1/seva/home-audits",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={
            "household_id": str(household_id),
            "steadi_answers": _steadi_answers(high_risk=True),
            "hazards": [
                {
                    "domain": "BATHROOM",
                    "room_label": "Master Bath",
                    "severity": "RED",
                    "hazard_code": "WET_FLOOR_BAR",
                    "summary": "Wet marble floor without grab bars",
                    "recommended_fix": "Install Grade-304 SS grab bars + anti-skid nano coating",
                    "estimated_cost_paise": 650000,
                    "requires_wall_anchor": True,
                }
            ],
        },
    )
    assert r_audit.status_code == 201
    audit_data = r_audit.json()
    audit_id = audit_data["id"]
    assert audit_data["audit_fee_paise"] == 99900
    assert audit_data["steadi_risk_band"] == "HIGH_FALL_RISK"

    # List & Get Audit
    assert client.get("/v1/seva/home-audits", headers=ops_h).status_code == 200
    assert client.get(f"/v1/seva/home-audits/{audit_id}", headers=ops_h).status_code == 200
    assert client.get(f"/v1/seva/home-audits/{uuid4()}", headers=ops_h).status_code == 404

    # Upload hazard photo: reject fake SVG (415), accept valid JPEG (201)
    r_bad_photo = client.post(
        f"/v1/seva/home-audits/{audit_id}/photos",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        data={"domain": "BATHROOM", "label": "Wet tiles"},
        files={"file": ("evil.jpg", b"<html>not a jpeg</html>", "image/jpeg")},
    )
    assert r_bad_photo.status_code == 415

    r_good_photo = client.post(
        f"/v1/seva/home-audits/{audit_id}/photos",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        data={"domain": "BATHROOM", "label": "Wet marble near shower"},
        files={"file": ("bath.jpg", _JPEG_BYTES, "image/jpeg")},
    )
    assert r_good_photo.status_code == 201
    assert r_good_photo.json()["storage_key"].startswith("private/tenants/")

    # Share token & Public DPDP-safe NRI Report
    r_tok = client.post(
        f"/v1/seva/home-audits/{audit_id}/share-token",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"ttl_seconds": 86400},
    )
    assert r_tok.status_code == 200
    share_token = r_tok.json()["share_token"]

    r_pub = client.get(f"/v1/seva/home-audits/report/{share_token}")
    assert r_pub.status_code == 200
    assert r_pub.json()["report"]["id"] == audit_id

    r_bad_tok = client.get("/v1/seva/home-audits/report/forged.token")
    assert r_bad_tok.status_code == 401

    # Apply ₹999 Retainer Credit once -> 200 (server-derived Gold single ₹3,299 - ₹999 = ₹2,300); second time -> 409
    r_cred1 = client.post(
        f"/v1/seva/home-audits/{audit_id}/apply-retainer-credit",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"subscription_id": str(sub_id), "plan_tier": "gold"},
    )
    assert r_cred1.status_code == 200
    assert r_cred1.json()["credit_paise"] == 99900
    assert r_cred1.json()["net_month1_paise"] == 230000

    r_cred2 = client.post(
        f"/v1/seva/home-audits/{audit_id}/apply-retainer-credit",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"subscription_id": str(uuid4()), "retainer_month1_paise": 549900},
    )
    assert r_cred2.status_code == 409

    # Turnkey Retrofit Lifecycle + Hard Anchor-Bolt 422 Gate
    r_ret = client.post(
        "/v1/seva/retrofits",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"audit_id": audit_id, "pack_code": "BATHROOM_FALL_PROOF"},
    )
    assert r_ret.status_code == 201
    order_id = r_ret.json()["id"]
    assert client.get("/v1/seva/retrofits", headers=ops_h).status_code == 200

    # Approve -> Dispatch
    r_app = client.post(
        f"/v1/seva/retrofits/{order_id}/approve",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"payment_ref": "rzp_pay_nri_001"},
    )
    assert r_app.status_code == 200 and r_app.json()["status"] == "APPROVED_PAID"

    r_disp = client.post(
        f"/v1/seva/retrofits/{order_id}/dispatch",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"partner_vendor_name": "Tricity OT-Certified Retrofit Crew"},
    )
    assert r_disp.status_code == 200 and r_disp.json()["status"] == "PARTNER_DISPATCHED"

    # Attempt completion WITHOUT anchor-bolt proof -> HTTP 422 ANCHOR_LOAD_TEST_PROOF_REQUIRED
    for kind, fname, content in [
        ("BEFORE", "before.png", _PNG_BYTES),
        ("AFTER", "after.webp", _WEBP_BYTES),
    ]:
        r_up = client.post(
            f"/v1/seva/retrofits/{order_id}/proof-photos",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            data={"proof_kind": kind, "caption": f"{kind} bathroom view"},
            files={"file": (fname, content, "image/png")},
        )
        assert r_up.status_code == 201

    r_block = client.post(
        f"/v1/seva/retrofits/{order_id}/complete",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
    )
    assert r_block.status_code == 422
    assert r_block.json()["detail"]["code"] == "ANCHOR_LOAD_TEST_PROOF_REQUIRED"

    # Upload ANCHOR_BOLT_LOAD_TEST photo -> Completion succeeds!
    r_anchor = client.post(
        f"/v1/seva/retrofits/{order_id}/proof-photos",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        data={"proof_kind": "ANCHOR_BOLT_LOAD_TEST", "caption": "120kg pull-test on SS304 anchor"},
        files={"file": ("anchor.jpg", _JPEG_BYTES, "image/jpeg")},
    )
    assert r_anchor.status_code == 201

    r_done = client.post(
        f"/v1/seva/retrofits/{order_id}/complete",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
    )
    assert r_done.status_code == 200
    assert r_done.json()["status"] == "COMPLETED_VERIFIED"

    # Caregiver Career Ladder & Partner Academy E2E
    r_tp = client.post(
        "/v1/seva/career/partners",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={
            "partner_name": "Chandigarh HSSC Geriatric Skills Institute",
            "accreditation_body": "HSSC",
            "accreditation_code": "HSSC-CHD-2026",
            "city": "Chandigarh",
        },
    )
    assert r_tp.status_code == 201
    partner_id = r_tp.json()["id"]
    assert client.get("/v1/seva/career/partners", headers=ops_h).status_code == 200

    prac_id = uuid4()
    now = datetime.now(UTC)
    r_cert = client.post(
        f"/v1/seva/career/practitioners/{prac_id}/certifications",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={
            "training_partner_id": partner_id,
            "module_code": "WOUND_CARE",
            "certificate_number": "HSSC-WC-101",
            "issued_at": (now - timedelta(days=5)).isoformat(),
            "expires_at": (now + timedelta(days=360)).isoformat(),
        },
    )
    assert r_cert.status_code == 201

    r_acc = client.post(
        f"/v1/seva/career/practitioners/{prac_id}/credits/accrue",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"visit_id": str(uuid4())},
    )
    assert r_acc.status_code == 200
    assert r_acc.json()["upskilling_credit_balance_paise"] == 5000

    # Cash redemption (no training_partner_id) -> 422
    r_cash = client.post(
        f"/v1/seva/career/practitioners/{prac_id}/credits/redeem",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"amount_paise": 2500, "enrollment_ref": "CASH-TRY"},
    )
    assert r_cash.status_code == 422

    # Valid partner redemption -> 200
    r_red = client.post(
        f"/v1/seva/career/practitioners/{prac_id}/credits/redeem",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={
            "training_partner_id": partner_id,
            "amount_paise": 2500,
            "enrollment_ref": "HSSC-DEMENTIA-BATCH-4",
        },
    )
    assert r_red.status_code == 200
    assert r_red.json()["upskilling_credit_balance_paise"] == 2500

    # Off-platform forfeiture -> zeroes balance & locks multiplier to 10000 bp
    r_forf = client.post(
        f"/v1/seva/career/practitioners/{prac_id}/forfeit",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"incident_ref": "OFF-PLATFORM-009"},
    )
    assert r_forf.status_code == 200
    assert r_forf.json()["upskilling_credit_balance_paise"] == 0
    assert r_forf.json()["pay_multiplier_bp"] == 10000
    assert r_forf.json()["off_platform_forfeited"] is True

    # Subsequent accrual blocked after forfeiture
    r_acc_blocked = client.post(
        f"/v1/seva/career/practitioners/{prac_id}/credits/accrue",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"visit_id": str(uuid4())},
    )
    assert r_acc_blocked.status_code == 409

    assert client.get(f"/v1/seva/career/practitioners/{prac_id}", headers=ops_h).status_code == 200

    # Cross-tenant isolation check
    other_tid = uuid4()
    other_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=uuid4(), tenant_id=other_tid, roles=("master_admin",)
    ).access_token
    other_h = {"Authorization": f"Bearer {other_tok}", "Idempotency-Key": str(uuid4())}
    assert client.get(f"/v1/seva/home-audits/{audit_id}", headers=other_h).status_code == 403
    assert (
        client.post(
            f"/v1/seva/home-audits/{audit_id}/share-token",
            headers={**other_h, "Idempotency-Key": str(uuid4())},
            json={"ttl_seconds": 3600},
        ).status_code
        == 403
    )


# ── 3. Postgres Repository Parameterized SQL & RLS Context Coverage ──────────


class _EmptyResult:
    def mappings(self) -> "_EmptyResult":
        return self

    def first(self) -> None:
        return None

    def all(self) -> list[Any]:
        return []

    def scalars(self) -> "_EmptyResult":
        return self

    def scalar_one_or_none(self) -> None:
        return None


class _RecordingSession:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def execute(self, stmt: Any, params: dict[str, Any] | None = None) -> _EmptyResult:
        self.queries.append(str(stmt))
        return _EmptyResult()


@pytest.mark.asyncio
async def test_phase2_repo_sets_rls_and_executes_parameterized_sql() -> None:
    from app.modules.seva.phase2_service import SevaPhase2Service

    svc = SevaPhase2Service(signing_secret=_TEST_SECRET)
    repo = SevaPhase2Repo()
    sess = _RecordingSession()
    tid, hid, uid, sub_id, prac_id = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()

    audit = svc.create_home_audit(
        tenant_id=tid,
        household_id=hid,
        patient_id=None,
        auditor_user_id=uid,
        steadi_answers=_steadi_answers(high_risk=True),
        hazards=(
            HomeAuditHazardInput(
                domain=HssatDomain.BATHROOM,
                room_label="Bath",
                severity=HazardSeverity.RED,
                hazard_code="BAR",
                summary="Wet floor",
                recommended_fix="Add bar",
                estimated_cost_paise=300000,
                requires_wall_anchor=True,
            ),
        ),
    )
    _, photo = svc.attach_audit_photo(
        audit_id=audit.id,
        tenant_id=tid,
        uploaded_by=uid,
        domain="BATHROOM",
        label="Bath",
        raw_bytes=_JPEG_BYTES,
        original_filename="b.jpg",
    )
    order = svc.create_retrofit_order(
        tenant_id=tid, audit_id=audit.id, pack_code=RetrofitPackCode.BATHROOM_FALL_PROOF
    )
    _, proof = svc.attach_retrofit_proof(
        order_id=order.id,
        tenant_id=tid,
        uploaded_by=uid,
        proof_kind=RetrofitProofKind.ANCHOR_BOLT_LOAD_TEST,
        caption="Pull test",
        raw_bytes=_PNG_BYTES,
        original_filename="p.png",
    )
    tp = svc.register_training_partner(
        tenant_id=tid,
        partner_name="HSSC Partner",
        accreditation_body=AccreditationBody.HSSC,
        accreditation_code="HSSC-1",
        city="Chandigarh",
    )
    now = datetime.now(UTC)
    cert = svc.add_certification(
        tenant_id=tid,
        practitioner_id=prac_id,
        training_partner_id=tp.id,
        module_code=SopModuleCode.WOUND_CARE,
        certificate_number="WC-1",
        issued_at=now,
        expires_at=now + timedelta(days=365),
    )
    entry = svc.accrue_visit_credit(tenant_id=tid, practitioner_id=prac_id, visit_id=uuid4())
    summary = svc.evaluate_practitioner(tenant_id=tid, practitioner_id=prac_id)

    await repo.insert_home_audit(sess, audit=audit)  # type: ignore[arg-type]
    await repo.insert_audit_photo(sess, tenant_id=tid, photo=photo)  # type: ignore[arg-type]
    await repo.insert_retainer_credit(
        sess, tenant_id=tid, audit_id=audit.id, subscription_id=sub_id, credit_paise=99900
    )  # type: ignore[arg-type]
    await repo.upsert_retrofit_order(sess, order=order)  # type: ignore[arg-type]
    await repo.insert_retrofit_proof(sess, tenant_id=tid, proof=proof)  # type: ignore[arg-type]
    await repo.insert_training_partner(sess, partner=tp)  # type: ignore[arg-type]
    await repo.insert_certification(sess, cert=cert)  # type: ignore[arg-type]
    await repo.upsert_career_profile(sess, summary=summary)  # type: ignore[arg-type]
    await repo.insert_upskilling_ledger_entry(sess, entry=entry)  # type: ignore[arg-type]

    rls_calls = [q for q in sess.queries if "app.tenant_context" in q]
    assert len(rls_calls) == 9
    assert any("home_safety_audits" in q for q in sess.queries)
    assert any("retrofit_orders" in q for q in sess.queries)
    assert any("upskilling_credit_ledger" in q for q in sess.queries)


class _AsyncFakeSessionCtx:
    def __init__(self, sess: _RecordingSession) -> None:
        self._sess = sess
        self.committed = False

    async def __aenter__(self) -> _RecordingSession:
        return self._sess

    async def __aexit__(self, *args: Any) -> None:
        return None


class _CommittingRecordingSession(_RecordingSession):
    def __init__(self) -> None:
        super().__init__()
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1


def test_phase2_router_error_branches_and_postgres_wiring() -> None:
    client, app, tid, ops_h, _ = _make_client()
    missing_id = uuid4()
    other_tid = uuid4()
    other_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=uuid4(), tenant_id=other_tid, roles=("master_admin",)
    ).access_token
    other_h = {"Authorization": f"Bearer {other_tok}", "Idempotency-Key": str(uuid4())}

    # 422 on invalid STEADI payload
    r_bad_steadi = client.post(
        "/v1/seva/home-audits",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"household_id": str(uuid4()), "steadi_answers": {"fallen_past_year": True}},
    )
    assert r_bad_steadi.status_code == 422

    # 404s on missing audit / retrofit
    assert (
        client.post(
            f"/v1/seva/home-audits/{missing_id}/photos",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            data={"domain": "BATHROOM", "label": "x"},
            files={"file": ("a.jpg", _JPEG_BYTES, "image/jpeg")},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/v1/seva/home-audits/{missing_id}/share-token",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"ttl_seconds": 3600},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/v1/seva/home-audits/{missing_id}/apply-retainer-credit",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"subscription_id": str(uuid4()), "retainer_month1_paise": 329900},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/v1/seva/retrofits",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"audit_id": str(missing_id), "pack_code": "BATHROOM_FALL_PROOF"},
        ).status_code
        == 404
    )
    for path, payload in [
        (f"/v1/seva/retrofits/{missing_id}/approve", {"payment_ref": "pay_1"}),
        (f"/v1/seva/retrofits/{missing_id}/dispatch", {"partner_vendor_name": "Crew"}),
        (f"/v1/seva/retrofits/{missing_id}/complete", None),
    ]:
        r = (
            client.post(path, headers={**ops_h, "Idempotency-Key": str(uuid4())}, json=payload)
            if payload is not None
            else client.post(path, headers={**ops_h, "Idempotency-Key": str(uuid4())})
        )
        assert r.status_code == 404
    assert (
        client.post(
            f"/v1/seva/retrofits/{missing_id}/proof-photos",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            data={"proof_kind": "BEFORE", "caption": "x"},
            files={"file": ("a.jpg", _JPEG_BYTES, "image/jpeg")},
        ).status_code
        == 404
    )

    # Switch app to postgres persistence_mode with a recording fake session_factory
    fake_sess = _CommittingRecordingSession()
    app.state.settings = Settings(
        app_env="development",
        jwt_secret=_TEST_SECRET,
        persistence_mode="postgres",
        adapter_mode="fake",
        cors_origins="http://localhost:3000",
    )
    app.state.session_factory = lambda: _AsyncFakeSessionCtx(fake_sess)

    r_audit = client.post(
        "/v1/seva/home-audits",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"household_id": str(uuid4()), "steadi_answers": _steadi_answers(high_risk=False)},
    )
    assert r_audit.status_code == 201
    aid = r_audit.json()["id"]

    # Cross-tenant 403 on photo, credit, retrofit create
    assert (
        client.post(
            f"/v1/seva/home-audits/{aid}/photos",
            headers={**other_h, "Idempotency-Key": str(uuid4())},
            data={"domain": "BATHROOM", "label": "x"},
            files={"file": ("a.jpg", _JPEG_BYTES, "image/jpeg")},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/seva/home-audits/{aid}/apply-retainer-credit",
            headers={**other_h, "Idempotency-Key": str(uuid4())},
            json={"subscription_id": str(uuid4()), "retainer_month1_paise": 329900},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/v1/seva/retrofits",
            headers={**other_h, "Idempotency-Key": str(uuid4())},
            json={"audit_id": aid, "pack_code": "BATHROOM_FALL_PROOF"},
        ).status_code
        == 403
    )
    # CUSTOM_OT_RETROFIT with 0 hazards -> 422
    assert (
        client.post(
            "/v1/seva/retrofits",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"audit_id": aid, "pack_code": "CUSTOM_OT_RETROFIT"},
        ).status_code
        == 422
    )

    # Postgres-persisted photo + credit + retrofit full lifecycle + cross-tenant 403 + 409 transitions
    assert (
        client.post(
            f"/v1/seva/home-audits/{aid}/photos",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            data={"domain": "BATHROOM", "label": "Floor"},
            files={"file": ("a.jpg", _JPEG_BYTES, "image/jpeg")},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/v1/seva/home-audits/{aid}/apply-retainer-credit",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"subscription_id": str(uuid4()), "retainer_month1_paise": 329900},
        ).status_code
        == 200
    )

    oid = client.post(
        "/v1/seva/retrofits",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={"audit_id": aid, "pack_code": "WHOLE_HOME_MOBILITY_NIGHT"},
    ).json()["id"]

    # Invalid transitions (409) & cross-tenant 403s
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/dispatch",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"partner_vendor_name": "Too Early"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/complete",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/approve",
            headers={**other_h, "Idempotency-Key": str(uuid4())},
            json={"payment_ref": "pay_x"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/dispatch",
            headers={**other_h, "Idempotency-Key": str(uuid4())},
            json={"partner_vendor_name": "Crew X"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/proof-photos",
            headers={**other_h, "Idempotency-Key": str(uuid4())},
            data={"proof_kind": "BEFORE", "caption": "x"},
            files={"file": ("a.jpg", _JPEG_BYTES, "image/jpeg")},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/complete",
            headers={**other_h, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/proof-photos",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            data={"proof_kind": "BEFORE", "caption": "bad"},
            files={"file": ("bad.jpg", b"not-an-image", "image/jpeg")},
        ).status_code
        == 415
    )

    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/approve",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"payment_ref": "rzp_pg_1"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/approve",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"payment_ref": "rzp_pg_dup"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/dispatch",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"partner_vendor_name": "Crew PG"},
        ).status_code
        == 200
    )
    for kind in ("BEFORE", "AFTER", "ANCHOR_BOLT_LOAD_TEST"):
        assert (
            client.post(
                f"/v1/seva/retrofits/{oid}/proof-photos",
                headers={**ops_h, "Idempotency-Key": str(uuid4())},
                data={"proof_kind": kind, "caption": kind},
                files={"file": (f"{kind}.png", _PNG_BYTES, "image/png")},
            ).status_code
            == 201
        )
    assert (
        client.post(
            f"/v1/seva/retrofits/{oid}/complete",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 200
    )

    # Postgres-persisted career endpoints + 422 invalid cert
    tp_id = client.post(
        "/v1/seva/career/partners",
        headers={**ops_h, "Idempotency-Key": str(uuid4())},
        json={
            "partner_name": "NSDC Care Academy",
            "accreditation_body": "NSDC",
            "accreditation_code": "NSDC-9",
            "city": "Mohali",
        },
    ).json()["id"]
    prac_id = uuid4()
    now = datetime.now(UTC)
    assert (
        client.post(
            f"/v1/seva/career/practitioners/{prac_id}/certifications",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={
                "training_partner_id": str(uuid4()),
                "module_code": "WOUND_CARE",
                "certificate_number": "BAD",
                "issued_at": now.isoformat(),
                "expires_at": (now + timedelta(days=30)).isoformat(),
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/v1/seva/career/practitioners/{prac_id}/certifications",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={
                "training_partner_id": tp_id,
                "module_code": "DEMENTIA_CARE",
                "certificate_number": "NSDC-DC-1",
                "issued_at": now.isoformat(),
                "expires_at": (now + timedelta(days=365)).isoformat(),
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/v1/seva/career/practitioners/{prac_id}/credits/accrue",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"visit_id": str(uuid4())},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/seva/career/practitioners/{prac_id}/credits/redeem",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"training_partner_id": tp_id, "amount_paise": 1000, "enrollment_ref": "E1"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/seva/career/practitioners/{prac_id}/forfeit",
            headers={**ops_h, "Idempotency-Key": str(uuid4())},
            json={"incident_ref": "INC-PG"},
        ).status_code
        == 200
    )
    assert fake_sess.commits >= 12

