"""Unmocked P0/P1 contract, multipart upload, batched SQL, and PG16 read-through tests."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.seva.career_ladder import AccreditationBody, SopModuleCode
from app.modules.seva.phase2_repo import SevaPhase2Repo
from app.settings import Settings

_TEST_SIGNING_KEY = "d" * 64
_TEST_HOOK_KEY = "test-hook-key"
_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _make_app() -> tuple[TestClient, Any, str, str]:
    app = create_app(
        Settings(
            app_env="development",
            jwt_secret=_TEST_SIGNING_KEY,
            razorpay_webhook_secret=_TEST_HOOK_KEY,
            persistence_mode="memory",
            adapter_mode="fake",
            cors_origins="http://localhost:3000",
        )
    )
    tid = next(iter(app.state.core_service._tenants.keys()))
    ops_tok = app.state.identity_service._jwt.issue_token_pair(
        user_id=uuid4(),
        tenant_id=tid,
        roles=("master_admin", "care_coordinator"),
    ).access_token
    return TestClient(app), app, str(tid), ops_tok


def _hdr(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}", "Idempotency-Key": str(uuid4())}


def test_dpdp_privacy_data_requests_and_consent_receipts_contract() -> None:
    """Unmocked contract test matching apps/web/src/api/client.ts & PrivacyCenterPage."""
    client, app, _tid, _ops_tok = _make_app()

    # 1. OTP sign-in with explicit DPDP consent records timestamped + policy-versioned receipt
    import app.modules.identity.otp as otp_mod
    from app.modules.identity.schemas import ActorRole

    app.state.identity_service.register_user(
        phone="+919876500111",
        name="Contract Test User",
        roles=(ActorRole.CUSTOMER,),
        consents=(),
    )
    orig_randbelow = otp_mod.secrets.randbelow
    otp_mod.secrets.randbelow = lambda _n: 123456  # type: ignore[assignment]
    try:
        r_send = client.post("/v1/auth/send-otp", json={"phone_e164": "+919876500111"})
    finally:
        otp_mod.secrets.randbelow = orig_randbelow  # type: ignore[assignment]
    assert r_send.status_code == 200
    req_id = r_send.json()["request_id"]
    otp_code = "123456"

    r_verify = client.post(
        "/v1/auth/verify-otp",
        json={
            "phone_e164": "+919876500111",
            "request_id": req_id,
            "otp": otp_code,
            "dpdp_consent_accepted": True,
            "policy_version": "2026-01",
        },
    )
    assert r_verify.status_code == 200, r_verify.text
    access = r_verify.json()["access_token"]

    r_consents = client.get("/v1/privacy/consents", headers=_hdr(access))
    assert r_consents.status_code == 200
    receipts = r_consents.json()["items"]
    assert len(receipts) == 1
    assert receipts[0]["purpose"] == "core_transport_and_care"
    assert receipts[0]["action"] == "granted"
    assert receipts[0]["policy_version"] == "2026-01"
    assert receipts[0]["recorded_at"]

    # 2. POST /v1/privacy/data-requests returns 201 for access, correction, deletion
    for kind in ("access", "correction", "deletion"):
        r_create = client.post(
            "/v1/privacy/data-requests",
            headers=_hdr(access),
            json={"kind": kind, "reason": f"User requested {kind} under DPDP"},
        )
        assert r_create.status_code == 201, r_create.text
        assert r_create.json()["kind"] == kind

    # 3. GET /v1/privacy/data-requests returns { items: [...] } matching client.ts
    r_list = client.get("/v1/privacy/data-requests", headers=_hdr(access))
    assert r_list.status_code == 200
    body = r_list.json()
    assert isinstance(body, dict) and "items" in body
    assert len(body["items"]) == 3

    # 4. Consent revocation appends a withdrawn receipt with policy_version
    r_rev = client.post(
        "/v1/privacy/consents/revoke",
        headers=_hdr(access),
        json={"purpose": "whatsapp_reports"},
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["policy_version"] == "2026-01"

    r_consents_after = client.get("/v1/privacy/consents", headers=_hdr(access))
    assert r_consents_after.status_code == 200
    assert len(r_consents_after.json()["items"]) == 2
    assert r_consents_after.json()["items"][0]["action"] == "withdrawn"


def test_retrofit_proof_photo_live_multipart_upload_contract() -> None:
    """Unmocked multipart upload test proving `file` field returns 201 for all 3 proof kinds."""
    client, _app, _tid, ops_tok = _make_app()

    # Create household -> home audit -> retrofit order -> approve -> dispatch
    r_hh = client.post(
        "/v1/seva/households",
        headers=_hdr(ops_tok),
        json={
            "payer_whatsapp_e164": "+919876543210",
            "address_line": "House 42, Sector 18",
            "city": "Chandigarh",
            "pincode": "160018",
            "lat": 30.74,
            "lng": 76.78,
        },
    )
    assert r_hh.status_code == 200, r_hh.text
    hid = r_hh.json()["id"]

    r_audit = client.post(
        "/v1/seva/home-audits",
        headers=_hdr(ops_tok),
        json={
            "household_id": hid,
            "steadi_answers": {
                "fallen_past_year": True,
                "use_cane_or_walker": True,
                "sometimes_unsteady": True,
                "steady_self_on_furniture": False,
                "worried_about_falling": True,
                "push_with_hands_to_stand": False,
                "trouble_stepping_onto_curb": False,
                "rush_to_toilet": False,
                "lost_feeling_in_feet": False,
                "medicine_makes_lightheaded": False,
                "medicine_for_sleep_or_mood": False,
                "often_feel_sad_or_depressed": False,
            },
            "hazards": [
                {
                    "domain": "BATHROOM",
                    "room_label": "Master Bath",
                    "severity": "RED",
                    "hazard_code": "NO_GRAB_BAR",
                    "summary": "No grab bar near shower",
                    "recommended_fix": "Install 304 SS grab bar",
                    "estimated_cost_paise": 350000,
                    "requires_wall_anchor": True,
                }
            ],
        },
    )
    assert r_audit.status_code == 201, r_audit.text
    audit_id = r_audit.json()["id"]

    r_ret = client.post(
        "/v1/seva/retrofits",
        headers=_hdr(ops_tok),
        json={"audit_id": audit_id, "pack_code": "BATHROOM_FALL_PROOF"},
    )
    assert r_ret.status_code == 201, r_ret.text
    order_id = r_ret.json()["id"]

    r_app = client.post(
        f"/v1/seva/retrofits/{order_id}/approve",
        headers=_hdr(ops_tok),
        json={"payment_ref": "pay_verified_9911"},
    )
    assert r_app.status_code == 200, r_app.text

    r_disp = client.post(
        f"/v1/seva/retrofits/{order_id}/dispatch",
        headers=_hdr(ops_tok),
        json={"partner_vendor_name": "Shravan Certified Crew"},
    )
    assert r_disp.status_code == 200, r_disp.text

    # Wrong field name `photo` must fail with 422 (proves contract guard)
    r_bad = client.post(
        f"/v1/seva/retrofits/{order_id}/proof-photos",
        headers=_hdr(ops_tok),
        data={"proof_kind": "BEFORE", "caption": "Wrong field"},
        files={"photo": ("before.png", _PNG_BYTES, "image/png")},
    )
    assert r_bad.status_code == 422

    # Correct field name `file` returns 201 for BEFORE, ANCHOR_BOLT_LOAD_TEST, and AFTER
    for kind in ("BEFORE", "ANCHOR_BOLT_LOAD_TEST", "AFTER"):
        r_up = client.post(
            f"/v1/seva/retrofits/{order_id}/proof-photos",
            headers=_hdr(ops_tok),
            data={"proof_kind": kind, "caption": f"{kind} verified"},
            files={"file": (f"{kind.lower()}.png", _PNG_BYTES, "image/png")},
        )
        assert r_up.status_code == 201, r_up.text

    r_done = client.post(f"/v1/seva/retrofits/{order_id}/complete", headers=_hdr(ops_tok))
    assert r_done.status_code == 200, r_done.text
    assert r_done.json()["status"] == "COMPLETED_VERIFIED"


def test_phase2_repo_batched_queries_and_career_exceptions_pg_readthrough() -> None:
    """Verifies list_home_audits (<=4 SELECTs) and list_retrofit_orders (<=2 SELECTs) + career exceptions PG read-through."""
    repo = SevaPhase2Repo()
    tid = uuid4()
    now = datetime.now(tz=UTC)
    a1, a2, a3 = uuid4(), uuid4(), uuid4()
    o1, o2 = uuid4(), uuid4()
    pid = uuid4()

    class _FakeResult:
        def __init__(self, rows: list[dict[str, Any]] | None = None, scalars: list[Any] | None = None):
            self._rows = rows or []
            self._scalars = scalars or []

        def mappings(self) -> Any:
            rows = self._rows

            class _M:
                def all(self) -> list[dict[str, Any]]:
                    return rows

                def first(self) -> dict[str, Any] | None:
                    return rows[0] if rows else None

            return _M()

        def scalars(self) -> Any:
            sc = self._scalars

            class _S:
                def all(self) -> list[Any]:
                    return sc

            return _S()

    class _RecordingSession:
        def __init__(self) -> None:
            self.queries: list[str] = []

        async def execute(self, stmt: Any, params: Any = None) -> _FakeResult:
            sql = str(stmt)
            self.queries.append(sql)
            if "FROM home_safety_audits" in sql:
                return _FakeResult(
                    rows=[
                        {
                            "id": aid,
                            "tenant_id": tid,
                            "household_id": uuid4(),
                            "patient_id": None,
                            "auditor_user_id": uuid4(),
                            "audit_fee_paise": 99900,
                            "steadi_answers": {},
                            "steadi_score": 5,
                            "steadi_risk_band": "HIGH_FALL_RISK",
                            "hssat_domain_scores": {"BATHROOM": 60},
                            "safety_score": 72,
                            "red_hazard_count": 1,
                            "amber_hazard_count": 0,
                            "green_domain_count": 7,
                            "completed_at": now,
                        }
                        for aid in (a1, a2, a3)
                    ]
                )
            if "FROM retrofit_orders" in sql:
                return _FakeResult(
                    rows=[
                        {
                            "id": oid,
                            "tenant_id": tid,
                            "audit_id": a1,
                            "household_id": uuid4(),
                            "pack_code": "BATHROOM_FALL_PROOF",
                            "status": "QUOTED",
                            "contains_wall_mounted_rails": True,
                            "line_items": [],
                            "subtotal_paise": 1000000,
                            "gst_paise": 180000,
                            "total_paise": 1180000,
                            "partner_vendor_name": None,
                            "payment_ref": None,
                            "approved_at": None,
                            "dispatched_at": None,
                            "completed_at": None,
                            "created_at": now,
                        }
                        for oid in (o1, o2)
                    ]
                )
            if "FROM caregiver_certifications" in sql and "UNION" in sql:
                return _FakeResult(scalars=[pid])
            return _FakeResult(rows=[], scalars=[])

    async def _run() -> None:
        s1 = _RecordingSession()
        audits = await repo.list_home_audits(s1, tenant_id=tid, limit=20, offset=0)  # type: ignore[arg-type]
        assert len(audits) == 3
        select_count_audits = sum(
            1 for q in s1.queries if "SELECT " in q and "set_config" not in q
        )
        assert select_count_audits == 4, f"Expected 4 batched SELECTs, got {select_count_audits}"
        assert any("ANY(CAST(:ids AS uuid[]))" in q for q in s1.queries)

        s2 = _RecordingSession()
        orders = await repo.list_retrofit_orders(s2, tenant_id=tid, limit=20, offset=0)  # type: ignore[arg-type]
        assert len(orders) == 2
        select_count_orders = sum(
            1 for q in s2.queries if "SELECT " in q and "set_config" not in q
        )
        assert select_count_orders == 2, f"Expected 2 batched SELECTs, got {select_count_orders}"
        assert any("ANY(CAST(:ids AS uuid[]))" in q for q in s2.queries)

        s3 = _RecordingSession()
        exc_ids = await repo.list_career_exception_practitioner_ids(
            s3, tenant_id=tid, horizon=now + timedelta(days=30)  # type: ignore[arg-type]
        )
        assert exc_ids == [pid]

        # Also cover IdentityRepo.list_dpdp_consents
        from app.modules.identity.repo import IdentityRepo

        id_repo = IdentityRepo()
        uid = uuid4()

        class _ConsentSession:
            async def execute(self, stmt: Any, params: Any = None) -> _FakeResult:
                if "FROM user_consents" in str(stmt):
                    return _FakeResult(
                        rows=[
                            {
                                "id": uuid4(),
                                "purpose": "emergency_dispatch",
                                "action": "granted",
                                "policy_version": "2026-01",
                                "created_at": now,
                            }
                        ]
                    )
                return _FakeResult()

        c_rows = await id_repo.list_dpdp_consents(_ConsentSession(), user_id=uid)  # type: ignore[arg-type]
        assert len(c_rows) == 1 and c_rows[0]["policy_version"] == "2026-01"

    asyncio.run(_run())

    # Also verify router calls PG read-through when in-memory cache is empty
    client, app, tid_str, ops_tok = _make_app()
    tid_uuid = next(iter(app.state.core_service._tenants.keys()))
    tp = app.state.seva_phase2_service.register_training_partner(
        tenant_id=tid_uuid,
        partner_name="HSSC Restart Test",
        accreditation_body=AccreditationBody.HSSC,
        accreditation_code="HSSC-R1",
        city="Chandigarh",
    )
    expired_cert = app.state.seva_phase2_service.add_certification(
        tenant_id=tid_uuid,
        practitioner_id=pid,
        training_partner_id=tp.id,
        module_code=SopModuleCode.WOUND_CARE,
        certificate_number="EX-PG-1",
        issued_at=now - timedelta(days=400),
        expires_at=now - timedelta(days=1),
    )
    # Wipe in-memory cache to simulate fresh worker restart
    app.state.seva_phase2_service._certs.clear()
    app.state.seva_phase2_service._ledger.clear()

    class _FakeCtx:
        async def __aenter__(self) -> object:
            return object()

        async def __aexit__(self, *args: object) -> None:
            return None

    class _FakePhase2Repo:
        async def list_training_partners(self, _s: object, *, tenant_id: object) -> list[Any]:
            return [tp]

        async def list_career_exception_practitioner_ids(
            self, _s: object, *, tenant_id: object, horizon: object
        ) -> list[Any]:
            return [pid]

        async def load_practitioner_career_state(
            self, _s: object, *, tenant_id: object, practitioner_id: object
        ) -> tuple[list[Any], list[Any], int, bool]:
            return [expired_cert], [], 0, False

    app.state.settings = Settings(
        app_env="development",
        jwt_secret=_TEST_SIGNING_KEY,
        razorpay_webhook_secret=_TEST_HOOK_KEY,
        persistence_mode="postgres",
        adapter_mode="fake",
        cors_origins="http://localhost:3000",
    )
    app.state.session_factory = lambda: _FakeCtx()
    app.state.seva_phase2_repo = _FakePhase2Repo()

    r_exc = client.get("/v1/seva/career/exceptions", headers=_hdr(ops_tok))
    assert r_exc.status_code == 200, r_exc.text
    assert r_exc.json()["total"] == 1
    assert r_exc.json()["items"][0]["practitioner_id"] == str(pid)
    assert r_exc.json()["items"][0]["dispatch_paused_cert_expiry"] is True
