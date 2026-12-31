"""Platinum-95 postgres-mode router/repo paths, realtime pubsub, middleware, and edge branches."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.adapters.fake.adapters import (
    FakeObjectStorageAdapter,
    FakePaymentGatewayAdapter,
    FakeSmsProviderAdapter,
    FakeTransportPartnerAdapter,
    FakeWhatsAppProviderAdapter,
)
from app.main import create_app
from app.modules.audit.service import AuditService
from app.modules.billing.gst import GstInvoiceService, calculate_gst_paise
from app.modules.billing.ledger import DoubleEntryLedger, JournalLeg, LedgerAccountKind
from app.modules.core.beneficiaries import InstitutionalPricingService, InstitutionPricingMode
from app.modules.core.documents import DocumentService
from app.modules.core.org_groups import OrgGroupService
from app.modules.core.repo import CoreRepo
from app.modules.core.schemas import ApplicantKind, ApplicationStatus, TenantKind
from app.modules.core.service import CoreService
from app.modules.identity.jwt import JwtService, TokenValidationError
from app.modules.identity.schemas import ActorRole
from app.modules.identity.service import IdentityService
from app.modules.seva.onboarding import OnboardingComplianceError
from app.modules.seva.repo import SevaRepo
from app.modules.seva.schemas import (
    SevaAvailabilityMode,
    SevaPoliceStage,
    SevaSkillLevel,
)
from app.modules.seva.service import SevaService
from app.modules.seva.visits import ClinicalSafetyError
from app.ports.payment import PaymentOrderRequest, RefundRequest
from app.routers.realtime import InMemoryRealtimePubSub, RealtimeGateway
from app.settings import Settings


class _FakeMappings:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self._rows = rows

    def first(self) -> dict[str, object] | None:
        return self._rows[0] if self._rows else None

    def one(self) -> dict[str, object]:
        if self._rows:
            return self._rows[0]
        now = datetime.now(tz=UTC)
        return {
            "id": str(uuid4()),
            "tenant_id": "00000000-0000-0000-0000-000000000010",
            "phone": "+919815000888",
            "member_id": None,
            "label": "Senior",
            "active": True,
            "valid_until": None,
            "created_by": str(uuid4()),
            "vertical_code": "seva",
            "operator_name": "Patiala Care",
            "operator_phone": "+919815000777",
            "city": "Patiala",
            "pincode": "147001",
            "notes": None,
            "referral_count": 1,
            "recommended_by_user_id": None,
            "status": "NEW",
            "last_invited_at": None,
            "created_at": now,
            "updated_at": now,
        }

    def all(self) -> list[dict[str, object]]:
        return self._rows


class _FakeResult:
    def __init__(
        self,
        *,
        rows: list[dict[str, object]] | None = None,
        scalar: object = 0,
        rowcount: int = 1,
    ) -> None:
        self._rows = rows or []
        self._scalar = scalar
        self.rowcount = rowcount

    def mappings(self) -> _FakeMappings:
        return _FakeMappings(self._rows)

    def scalar_one(self) -> object:
        return self._scalar

    def scalar_one_or_none(self) -> object:
        return self._scalar


class _FakeAsyncSession:
    def __init__(self, results: list[_FakeResult] | None = None) -> None:
        self._results = list(results or [])
        self.executed: list[str] = []
        self.committed = False

    async def execute(self, stmt: object, params: object = None) -> _FakeResult:
        self.executed.append(str(stmt))
        if self._results:
            return self._results.pop(0)
        return _FakeResult()

    async def commit(self) -> None:
        self.committed = True

    async def __aenter__(self) -> _FakeAsyncSession:
        return self

    async def __aexit__(self, *_args: object) -> None:
        pass


class _FakeSessionFactory:
    def __init__(self) -> None:
        self.sessions: list[_FakeAsyncSession] = []

    def __call__(self) -> _FakeAsyncSession:
        s = _FakeAsyncSession()
        self.sessions.append(s)
        return s


def _pg_settings() -> Settings:
    return Settings(
        app_env="test",
        adapter_mode="fake",
        persistence_mode="memory",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
        jwt_secret="f" * 64,
        razorpay_webhook_secret="whsec_pg_test",
        cors_origins="http://localhost:5173",
    )


def _auth(
    client: TestClient,
    *,
    roles: tuple[str, ...],
    tenant_id: UUID,
    user_id: UUID | None = None,
) -> tuple[dict[str, str], UUID]:
    uid = user_id or uuid4()
    pair = client.app.state.identity_service._jwt.issue_token_pair(  # type: ignore[attr-defined]
        user_id=uid, roles=roles, tenant_id=tenant_id
    )
    return {"Authorization": f"Bearer {pair.access_token}", "Idempotency-Key": str(uuid4())}, uid


def test_postgres_persistence_mode_paths_across_all_routers() -> None:
    """Exercises persistence_mode='postgres' branches in core, seva, billing, and privacy routers."""
    app = create_app(_pg_settings())
    sf = _FakeSessionFactory()
    # Flip settings to postgres mode with FakeSessionFactory so every DB write branch executes cleanly
    app.state.settings = Settings(
        app_env="test",
        adapter_mode="fake",
        persistence_mode="postgres",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
        jwt_secret="f" * 64,
        razorpay_webhook_secret="whsec_pg_test",
        cors_origins="http://localhost:5173",
    )
    app.state.session_factory = sf
    client = TestClient(app)

    tid = UUID("00000000-0000-0000-0000-000000000010")
    admin_hdrs, _aid = _auth(
        client,
        roles=("master_admin", "platform_finance", "sales_executive"),
        tenant_id=tid,
    )
    cust_hdrs, _cid = _auth(client, roles=("customer",), tenant_id=tid)

    # /readyz in postgres mode
    assert client.get("/readyz").status_code == 200

    # Core router postgres write paths
    r_ten = client.post(
        "/v1/core/tenants",
        headers=admin_hdrs,
        json={"kind": "institution", "name": "PG Hospital", "region_code": "tricity"},
    )
    assert r_ten.status_code == 200
    ntid = r_ten.json()["id"]
    assert (
        client.patch(
            f"/v1/core/tenants/{ntid}/verticals",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"vertical_code": "seva", "is_enabled": True},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/v1/core/tenants/{ntid}/trial-override",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"trial_days_override": 7},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            "/v1/core/platform-config/auto-outreach",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"enabled": True, "audit_note": "Approved in PG test"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/v1/growth/unserviced-demand",
            headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "vertical_code": "seva",
                "service_pillar": "skilled_nursing",
                "lat": 30.7,
                "lng": 76.7,
                "city": "Patiala",
                "pincode": "147001",
            },
        ).status_code
        == 200
    )
    r_ref = client.post(
        "/v1/growth/operator-referrals",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "operator_name": "Patiala Care",
            "operator_phone": "+919815000777",
            "city": "Patiala",
            "pincode": "147001",
            "vertical_code": "seva",
        },
    )
    assert r_ref.status_code == 200
    assert (
        client.post(
            "/v1/growth/outreach-opt-out",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"phone": "+919815000777", "reason": "STOP"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/v1/core/tenants/{ntid}/pricing-mode",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"pricing_mode": "free_all"},
        ).status_code
        == 200
    )
    r_ben = client.post(
        f"/v1/core/tenants/{ntid}/beneficiaries",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={"phone": "+919815000888", "label": "Senior"},
    )
    assert r_ben.status_code == 200
    ben_id = r_ben.json()["id"]
    assert (
        client.delete(
            f"/v1/core/tenants/{ntid}/beneficiaries/{ben_id}",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        ).status_code
        in {200, 404}
    )
    assert (
        client.post(
            "/v1/growth/partner-inquiry",
            json={
                "org_name": "PG Clinic",
                "role_type": "shravan_family",
                "phone": "+919815000889",
                "city": "Mohali",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/v1/support/tickets",
            headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "category": "billing",
                "message": "Need GST receipt copy",
                "route_path": "/ledgers",
                "app_version": "1.0.0",
            },
        ).status_code
        == 200
    )
    r_grp = client.post(
        "/v1/core/org-groups",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={"name": "PG Group", "code": "pg_group"},
    )
    assert r_grp.status_code == 201
    gid = r_grp.json()["id"]
    assert (
        client.post(
            f"/v1/core/org-groups/{gid}/branches/{tid}",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 200
    )

    # Privacy router postgres paths
    assert (
        client.post(
            "/v1/privacy/consents/revoke",
            headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
            json={"purpose": "marketing"},
        ).status_code
        == 200
    )
    r_dr = client.post(
        "/v1/privacy/data-requests",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={"kind": "access", "reason": "DPDP export in PG"},
    )
    assert r_dr.status_code == 201
    assert client.get("/v1/privacy/data-requests", headers=cust_hdrs).status_code == 200

    # Billing router postgres paths
    assert (
        client.post(
            "/v1/billing/gig-ledger/entries",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "practitioner_id": str(uuid4()),
                "practitioner_role": "rn",
                "work_type": "geofenced_nursing_visit",
                "clinical_artifact_id": "PG-VIS-1",
                "clinical_artifact_type": "care_visit",
                "gross_fee_paise": 100000,
            },
        ).status_code
        == 201
    )
    r_att = client.post(
        "/v1/billing/partner-ledger/attributions",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "channel": "hospital_discharge_desk",
            "partner_org_name": "PG Max",
            "partner_gstin": "03AABCM1234F1Z5",
            "household_id": str(uuid4()),
            "month1_collected_paise": 300000,
        },
    )
    assert r_att.status_code == 201
    att_id = r_att.json()["id"]
    assert (
        client.post(
            f"/v1/billing/partner-ledger/attributions/{att_id}/release",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"paid_retention_days": 7, "customer_subscription_active": True},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/v1/billing/invoices/gst",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"tenant_id": str(tid), "taxable_paise": 200000},
        ).status_code
        == 201
    )

    # Seva router postgres write paths
    r_p1 = client.post(
        "/v1/seva/practitioners",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "user_id": str(uuid4()),
            "skill_level": "l2_gnm_bsc",
            "council_reg_number": "PNRC-PG1",
            "years_experience": 5,
            "employment_type": "private_hospital",
            "govt_employee_ban_attested": True,
            "gender": "male",
        },
    )
    assert r_p1.status_code == 200
    p1_id = r_p1.json()["id"]
    assert (
        client.patch(
            f"/v1/seva/practitioners/{p1_id}/verify",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={
                "police_stage": "stage2_character_cert_verified",
                "indemnity_policy_active": True,
                "allergy_kit_issued": True,
                "night_rapid_response_eligible": True,
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/seva/practitioners/{p1_id}/activate",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/v1/seva/practitioners/{p1_id}/availability",
            headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
            json={"mode": "scheduled_care"},
        ).status_code
        == 200
    )
    r_hh = client.post(
        "/v1/seva/households",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "payer_whatsapp_e164": "+919876543210",
            "address_line": "Sec 15",
            "city": "Chandigarh",
            "pincode": "160015",
            "lat": 30.73,
            "lng": 76.78,
            "primary_practitioner_id": p1_id,
        },
    )
    assert r_hh.status_code == 200
    hh_id = r_hh.json()["id"]
    r_pt = client.post(
        f"/v1/seva/households/{hh_id}/patients",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "full_name": "PG Patient",
            "phone_e164": "+919876543211",
            "year_of_birth": 1950,
            "gender": "male",
        },
    )
    assert r_pt.status_code == 200
    pt_id = r_pt.json()["id"]
    r_sub = client.post(
        "/v1/seva/subscriptions",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "household_id": hh_id,
            "tier": "gold",
            "is_couple": False,
            "billing_cycle": "monthly",
        },
    )
    assert r_sub.status_code == 200
    slot_start = datetime(2026, 12, 30, 5, 30, tzinfo=UTC)
    r_vis = client.post(
        "/v1/seva/visits",
        headers={**cust_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "household_id": hh_id,
            "patient_id": pt_id,
            "subscription_id": r_sub.json()["id"],
            "service_code": "P1_SKILLED_NURSING",
            "slot_start": slot_start.isoformat(),
            "slot_end": (slot_start + timedelta(minutes=45)).isoformat(),
            "rx_doc_key": "rx/pg.pdf",
        },
    )
    assert r_vis.status_code == 200
    vid = r_vis.json()["id"]
    otp = r_vis.json()["patient_otp_dev"]
    assert client.post(f"/v1/seva/visits/{vid}/checkin", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 200
    assert client.post(f"/v1/seva/visits/{vid}/sos", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 200
    assert client.post(f"/v1/seva/visits/{vid}/start", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"patient_otp": otp}).status_code == 200
    assert client.post(f"/v1/seva/visits/{vid}/biowaste", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"biowaste_photo_key": "bmw/pg.jpg"}).status_code == 200
    from dataclasses import replace as _dc_replace

    _vpg = app.state.seva_service.visits._visits[UUID(vid)]
    app.state.seva_service.visits._visits[UUID(vid)] = _dc_replace(
        _vpg, post_injection_wait_until=datetime.now(tz=UTC) - timedelta(minutes=1)
    )
    assert client.post(f"/v1/seva/visits/{vid}/complete", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 200
    r_esc = client.post(
        "/v1/seva/emergency-escalations",
        headers={**admin_hdrs, "Idempotency-Key": str(uuid4())},
        json={
            "visit_id": vid,
            "household_id": hh_id,
            "patient_name": "PG Patient",
            "pickup_address": "Sec 15",
            "pickup_lat": 30.73,
            "pickup_lng": 76.78,
            "drop_address": "PGIMER",
            "drop_lat": 30.76,
            "drop_lng": 76.77,
            "clinical_summary": "SpO2 86%",
        },
    )
    assert r_esc.status_code == 201
    assert len(sf.sessions) >= 15
    assert any(s.committed for s in sf.sessions)


@pytest.mark.asyncio
async def test_middleware_guards_seva_clinical_edges_repos_and_realtime_pubsub() -> None:
    app = create_app(_pg_settings())
    client = TestClient(app)
    tid = UUID("00000000-0000-0000-0000-000000000010")
    admin_hdrs, aid = _auth(client, roles=("master_admin",), tenant_id=tid)

    # Middleware: missing Idempotency-Key -> 400, oversized body -> 413, X-Request-ID echo
    r_no_idem = client.post(
        "/v1/core/tenants",
        headers={"Authorization": admin_hdrs["Authorization"]},
        json={"kind": "institution", "name": "No Idem", "region_code": "tricity"},
    )
    assert r_no_idem.status_code == 400
    r_reqid = client.get("/healthz", headers={"X-Request-ID": "req-trace-123"})
    assert r_reqid.status_code == 200 and r_reqid.headers.get("X-Request-ID") == "req-trace-123"
    r_big = client.post(
        "/v1/core/tenants",
        headers={**admin_hdrs, "Content-Length": str(2_000_000)},
        content=b"{}",
    )
    assert r_big.status_code == 413

    # Seva clinical safety edges: Visit #3 Stage 2 auto-trigger, night female ban, lab 90-min SLA, first-dose IV ban
    audit = AuditService()
    tp = FakeTransportPartnerAdapter()
    wa = FakeWhatsAppProviderAdapter()
    seva = SevaService(transport_port=tp, whatsapp_port=wa, audit_sink=audit, otp_secret="z" * 32)
    p = seva.onboarding.register_practitioner(
        tenant_id=tid,
        user_id=uuid4(),
        skill_level=SevaSkillLevel.L2_GNM_BSC,
        council_reg_number="PNRC-EDGE",
        years_experience=4,
        employment_type="private_hospital",
        govt_employee_ban_attested=True,
        gender="female",
    )
    # Activation blocked before Stage 1 + indemnity + allergy kit
    with pytest.raises(OnboardingComplianceError):
        seva.onboarding.activate_practitioner(practitioner_id=p.id, actor_user_id=aid)
    seva.onboarding.update_verification(
        practitioner_id=p.id,
        police_stage=SevaPoliceStage.STAGE1_DIGITAL_VERIFIED,
        indemnity_policy_active=True,
        allergy_kit_issued=True,
        actor_user_id=aid,
    )
    p = seva.onboarding.activate_practitioner(practitioner_id=p.id, actor_user_id=aid)

    # Night IST slot rejected for female nurse
    night_slot = datetime(2026, 12, 30, 16, 0, tzinfo=UTC)  # 21:30 IST
    with pytest.raises(OnboardingComplianceError):
        seva.onboarding.check_slot_safety(
            practitioner=p, slot_start=night_slot, slot_end=night_slot + timedelta(minutes=30)
        )

    # Visit #3 auto-triggers Stage 2 character cert requirement
    for _ in range(3):
        p, ev = seva.onboarding.record_completed_visit(practitioner_id=p.id, actor_user_id=aid)
    assert ev is not None
    assert p.completed_visits_count == 3

    hh = seva.create_household(
        tenant_id=tid,
        payer_user_id=uuid4(),
        payer_whatsapp_e164="+919876543210",
        address_line="Sec 15",
        city="Chandigarh",
        pincode="160015",
        lat=30.73,
        lng=76.78,
        primary_practitioner_id=p.id,
    )
    pt = seva.add_patient(
        tenant_id=tid,
        household_id=hh.id,
        full_name="Edge Patient",
        phone_e164="+919876543211",
        year_of_birth=1950,
        gender="female",
    )
    day_slot = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    with pytest.raises(ClinicalSafetyError):
        seva.visits.schedule_visit(
            tenant_id=tid,
            household=hh,
            patient_id=pt.id,
            service_code="P1_SKILLED_NURSING",
            slot_start=day_slot,
            slot_end=day_slot + timedelta(minutes=45),
            rx_doc_key="rx/1.pdf",
            is_first_dose_iv_antibiotic=True,
        )
    with pytest.raises(ClinicalSafetyError):
        seva.visits.schedule_visit(
            tenant_id=tid,
            household=hh,
            patient_id=pt.id,
            service_code="P1_SKILLED_NURSING",
            slot_start=day_slot,
            slot_end=day_slot + timedelta(minutes=45),
            rx_doc_key="rx/1.pdf",
            is_blood_transfusion=True,
        )
    v, _otp = seva.visits.schedule_visit(
        tenant_id=tid,
        household=hh,
        patient_id=pt.id,
        service_code="P4_HOME_DIAGNOSTICS",
        slot_start=day_slot,
        slot_end=day_slot + timedelta(minutes=30),
    )
    t_col = datetime(2026, 12, 30, 5, 10, tzinfo=UTC)
    sample = seva.visits.collect_lab_sample(
        visit_id=v.id,
        tube_barcode="NABL-TUBE-001",
        nabl_lab_partner="Dr Lal PathLabs",
        panel_code="CBC_HBA1C",
        b2b_lab_cost_paise=45000,
        now=t_col,
    )
    assert sample.sla_deadline_at == t_col + timedelta(minutes=90)

    # Remaining SevaRepo & CoreRepo methods
    s_fake = _FakeAsyncSession([_FakeResult(rows=[])] * 25)
    seva_repo = SevaRepo()
    await seva_repo.upsert_visit(s_fake, v=v, patient_otp_hash="h" * 64)  # type: ignore[arg-type]
    assert await seva_repo.get_practitioner(s_fake, tenant_id=tid, practitioner_id=p.id) is None  # type: ignore[arg-type]
    assert await seva_repo.get_household(s_fake, tenant_id=tid, household_id=hh.id) is None  # type: ignore[arg-type]
    assert await seva_repo.get_patient(s_fake, tenant_id=tid, patient_id=pt.id) is None  # type: ignore[arg-type]
    assert await seva_repo.get_visit(s_fake, tenant_id=tid, visit_id=v.id) is None  # type: ignore[arg-type]
    assert await seva_repo.get_subscription(s_fake, tenant_id=tid, subscription_id=uuid4()) is None  # type: ignore[arg-type]

    core_repo = CoreRepo()
    assert await core_repo.list_beneficiaries(s_fake, tenant_id=tid) == ()  # type: ignore[arg-type]
    assert await core_repo.get_pricing_mode(s_fake, tenant_id=tid) == InstitutionPricingMode.GOVT_MANDATED_ALL  # type: ignore[arg-type]

    # Realtime InMemoryRealtimePubSub + Gateway publish + AuditService DPDP consent
    pubsub = InMemoryRealtimePubSub()
    q = await pubsub.subscribe(f"tenant:{tid}:care_ops")
    await pubsub.publish(f"tenant:{tid}:care_ops", {"event": "visit.completed"})
    msg = await q.get()
    assert msg["event"] == "visit.completed"
    await pubsub.unsubscribe(f"tenant:{tid}:care_ops", q)

    from app.modules.audit.schemas import ConsentAction, DpdpPurpose

    audit.record_dpdp_consent(
        user_id=aid,
        tenant_id=tid,
        consent_text_id=uuid4(),
        purpose=DpdpPurpose.MARKETING,
        action=ConsentAction.GRANTED,
    )
    assert audit.has_active_consent(aid, DpdpPurpose.MARKETING) is True
    assert audit.has_active_consent(uuid4(), DpdpPurpose.MARKETING) is False

    # DocumentService download URL + invalid filename
    doc_svc = DocumentService(FakeObjectStorageAdapter())
    assert (await doc_svc.request_download_url(tenant_id=tid, object_key=f"tenants/{tid}/onboarding/a.pdf")).startswith("https://")
    with pytest.raises(PermissionError):
        await doc_svc.request_download_url(tenant_id=tid, object_key="tenants/other/a.pdf")
    with pytest.raises(ValueError):
        await doc_svc.request_upload_url(tenant_id=tid, category="onboarding", filename="../evil.pdf", content_type="application/pdf")

    # IdentityService full refresh + logout + JwtService extract_jti
    id_svc = app.state.identity_service
    u = id_svc.register_user(phone="+919815000999", name="Ravi", roles=(ActorRole.CUSTOMER,), consents=())
    pair = id_svc._jwt.issue_token_pair(user_id=u.id, roles=("customer",), tenant_id=tid)
    assert id_svc._jwt.extract_jti(pair.access_token) == pair.access_jti
    assert id_svc._jwt.extract_jti("bad.token") is None
    rotated = id_svc.refresh_tokens(pair.refresh_token)
    assert rotated.access_token != pair.access_token
    id_svc.logout(access_token=rotated.access_token, refresh_token=rotated.refresh_token)
    with pytest.raises(TokenValidationError):
        id_svc._jwt.verify_token(rotated.access_token, expected_type="access")


@pytest.mark.asyncio
async def test_platinum95_final_error_and_boundary_branches() -> None:
    """Covers remaining RBAC 403/404/422 branches, realtime authz, repo read-paths, and adapters."""
    app = create_app(_pg_settings())
    client = TestClient(app)
    tid = UUID("00000000-0000-0000-0000-000000000010")
    admin_hdrs, aid = _auth(client, roles=("master_admin", "platform_finance"), tenant_id=tid)
    cust_hdrs, cid = _auth(client, roles=("customer",), tenant_id=tid)

    # Core router 403 / 404 / 422 error paths
    assert client.post("/v1/core/tenants", headers=cust_hdrs, json={"kind": "institution", "name": "X", "region_code": "tricity"}).status_code == 403
    assert client.patch(f"/v1/core/tenants/{uuid4()}/verticals", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"vertical_code": "seva", "is_enabled": True}).status_code in {400, 404}
    assert client.patch(f"/v1/core/tenants/{uuid4()}/verticals", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"vertical_code": "seva", "is_enabled": True}).status_code == 403
    assert client.patch(f"/v1/core/tenants/{uuid4()}/trial-override", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"trial_days_override": 7}).status_code in {400, 404}
    assert client.patch(f"/v1/core/tenants/{uuid4()}/trial-override", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"trial_days_override": 7}).status_code == 403
    assert client.get("/v1/core/platform-config/auto-outreach", headers=admin_hdrs).status_code == 200
    assert client.get("/v1/core/platform-config/auto-outreach", headers=cust_hdrs).status_code == 403
    assert client.post("/v1/core/documents/presign", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"category": "badcat", "filename": "a.pdf", "content_type": "application/pdf"}).status_code == 422
    assert client.get(f"/v1/core/tenants/{tid}/pricing-mode", headers=cust_hdrs).status_code == 403
    assert client.patch(f"/v1/core/tenants/{tid}/pricing-mode", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"pricing_mode": "free_all"}).status_code == 403
    assert client.get(f"/v1/core/tenants/{tid}/beneficiaries", headers=cust_hdrs).status_code == 403
    assert client.post(f"/v1/core/tenants/{tid}/beneficiaries", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"phone": "+919815000111"}).status_code == 403
    assert client.post(f"/v1/core/tenants/{tid}/beneficiaries/bulk-csv", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"csv_text": "phone\n+919815000111"}).status_code == 403
    assert client.delete(f"/v1/core/tenants/{tid}/beneficiaries/{uuid4()}", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 404
    assert client.delete(f"/v1/core/tenants/{tid}/beneficiaries/{uuid4()}", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 403
    assert client.post("/v1/core/org-groups", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"name": "GroupX", "code": "gx"}).status_code == 403
    assert client.post(f"/v1/core/org-groups/{uuid4()}/branches/{tid}", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 403
    assert client.post(f"/v1/core/org-groups/{uuid4()}/branches/{tid}", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 404
    assert client.post("/v1/growth/unserviced-demand", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"vertical_code": "invalid_v", "lat": 30.7, "lng": 76.7, "city": "X", "pincode": "160001"}).status_code == 422
    assert client.patch(f"/v1/growth/operator-referrals/{uuid4()}/status", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"status": "CONTACTED"}).status_code == 404

    # Seva router 403 / 404 / 422 error paths
    missing_id = uuid4()
    assert client.patch(f"/v1/seva/practitioners/{missing_id}/verify", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"police_stage": "stage1_digital_verified"}).status_code == 403
    assert client.patch(f"/v1/seva/practitioners/{missing_id}/verify", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"police_stage": "stage1_digital_verified"}).status_code == 404
    assert client.post(f"/v1/seva/practitioners/{missing_id}/activate", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 403
    assert client.post(f"/v1/seva/practitioners/{missing_id}/activate", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 404
    assert client.patch(f"/v1/seva/practitioners/{missing_id}/availability", headers={**cust_hdrs, "Idempotency-Key": str(uuid4())}, json={"mode": "offline"}).status_code in {403, 404}
    assert client.patch(f"/v1/seva/practitioners/{missing_id}/availability", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"mode": "offline"}).status_code == 404
    assert client.post(f"/v1/seva/households/{missing_id}/patients", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"full_name": "Arun Kumar", "phone_e164": "+919815000111", "year_of_birth": 1950, "gender": "male"}).status_code == 404
    assert client.post("/v1/seva/subscriptions", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"household_id": str(missing_id), "tier": "essential", "is_couple": False, "billing_cycle": "monthly"}).status_code == 404
    assert client.post(f"/v1/seva/visits/{missing_id}/checkin", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 404
    assert client.post(f"/v1/seva/visits/{missing_id}/sos", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 404
    assert client.post(f"/v1/seva/visits/{missing_id}/start", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"patient_otp": "1234"}).status_code == 404
    assert client.post(f"/v1/seva/visits/{missing_id}/biowaste", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"biowaste_photo_key": "bmw/missing.jpg"}).status_code == 404
    assert client.post(f"/v1/seva/visits/{missing_id}/complete", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}).status_code == 404
    assert client.post(f"/v1/seva/emergency-escalations/{missing_id}/tracking", headers={**admin_hdrs, "Idempotency-Key": str(uuid4())}, json={"live_tracking_url": "https://track.example/1"}).status_code == 404
    assert client.get("/v1/seva/sla-breaches", headers=cust_hdrs).status_code == 403
    r_cust_esc = client.get("/v1/seva/emergency-escalations", headers=cust_hdrs)
    assert r_cust_esc.status_code == 200 and r_cust_esc.json()["total"] == 0

    # Identity router 401/422 paths
    assert client.get("/v1/auth/me").status_code == 401
    assert client.get("/v1/auth/me", headers={"Authorization": "Bearer bad.jwt"}).status_code == 401
    assert client.post("/v1/auth/refresh", json={"refresh_token": "bad.refresh"}).status_code == 401
    assert client.post("/v1/auth/verify-otp", json={"phone_e164": "+919876543210", "request_id": "missing", "otp": "123456"}).status_code == 401

    # RealtimeGateway channel authorization matrix
    from app.modules.identity.schemas import AuthContext

    gw = RealtimeGateway(pubsub=InMemoryRealtimePubSub(), identity_service=app.state.identity_service)
    ops_ctx = AuthContext(user_id=aid, tenant_id=tid, operator_id=None, roles=("master_admin",), jti="j1")
    cust_ctx = AuthContext(user_id=cid, tenant_id=tid, operator_id=None, roles=("customer",), jti="j2")
    assert gw.authorize_channel(ops_ctx, f"tenant:{tid}:care_ops") is True
    assert gw.authorize_channel(ops_ctx, f"tenant:{tid}:invalid_topic") is False
    assert gw.authorize_channel(ops_ctx, "tenant:not-a-uuid:care_ops") is False
    assert gw.authorize_channel(cust_ctx, f"tenant:{tid}:care_ops") is False
    assert gw.authorize_channel(cust_ctx, f"practitioner:{cid}:visits") is True
    assert gw.authorize_channel(cust_ctx, "practitioner:not-a-uuid:visits") is False
    assert gw.authorize_channel(cust_ctx, "malformed") is False
    assert gw.authorize_publish(ops_ctx, f"tenant:{tid}:care_ops") is True
    assert gw.authorize_publish(cust_ctx, f"tenant:{tid}:care_ops") is False
    assert gw.try_acquire(cid) is True
    gw.release(cid)
    await gw.publish_event(f"tenant:{tid}:care_ops", "visit.updated", {"id": "1"})

    # FakePaymentGatewayAdapter edge validations
    pay = FakePaymentGatewayAdapter()
    with pytest.raises(ValueError):
        await pay.create_order(PaymentOrderRequest(amount_paise=0, currency="INR", receipt_id="r", idempotency_key="ik-0"))
    await pay.create_order(PaymentOrderRequest(amount_paise=1000, currency="INR", receipt_id="r", idempotency_key="ik-dup"))
    assert (await pay.create_order(PaymentOrderRequest(amount_paise=1000, currency="INR", receipt_id="r", idempotency_key="ik-dup"))).amount_paise == 1000
    with pytest.raises(ValueError):
        await pay.create_order(PaymentOrderRequest(amount_paise=2000, currency="INR", receipt_id="r", idempotency_key="ik-dup"))
    with pytest.raises(ValueError):
        await pay.create_refund(RefundRequest(provider_payment_id="p", amount_paise=0, reason="r", idempotency_key="rf-0"))
    await pay.create_refund(RefundRequest(provider_payment_id="p", amount_paise=500, reason="r", idempotency_key="rf-dup"))
    assert (await pay.create_refund(RefundRequest(provider_payment_id="p", amount_paise=500, reason="r", idempotency_key="rf-dup"))).amount_paise == 500
    with pytest.raises(ValueError):
        await pay.create_refund(RefundRequest(provider_payment_id="p", amount_paise=600, reason="r", idempotency_key="rf-dup"))

    # DoubleEntryLedger unbalanced + GST invalid + Beneficiaries expired
    ledger = DoubleEntryLedger()
    with pytest.raises(ValueError):
        ledger.post_journal(
            legs=(JournalLeg(account=LedgerAccountKind.PLATFORM_ESCROW, tenant_id=tid, debit_paise=100),),
            source_type="t",
            source_id=uuid4(),
        )
    with pytest.raises(ValueError):
        calculate_gst_paise(taxable_paise=-1)
    ben = InstitutionalPricingService()
    ben.add_beneficiary(
        tenant_id=tid,
        phone="+919815000666",
        label="Expired",
        valid_until=datetime(2020, 1, 1, tzinfo=UTC),
        actor_user_id=aid,
        actor_role="master_admin",
    )
    assert ben.is_active_beneficiary(tenant_id=tid, phone="+919815000666") is False
    assert ben.list_beneficiaries(tenant_id=tid)

    # Seva visits confirm + attach_escalated_trip + last_paid_visit_credit
    seva = SevaService(transport_port=FakeTransportPartnerAdapter(), whatsapp_port=FakeWhatsAppProviderAdapter(), otp_secret="q" * 32)
    p = seva.onboarding.register_practitioner(
        tenant_id=tid,
        user_id=uuid4(),
        skill_level=SevaSkillLevel.L2_GNM_BSC,
        council_reg_number="PNRC-FIN",
        years_experience=4,
        employment_type="private_hospital",
        govt_employee_ban_attested=True,
        gender="male",
    )
    seva.onboarding.update_verification(
        practitioner_id=p.id,
        police_stage=SevaPoliceStage.STAGE2_CHARACTER_CERT_VERIFIED,
        indemnity_policy_active=True,
        allergy_kit_issued=True,
        actor_user_id=aid,
    )
    seva.onboarding.activate_practitioner(practitioner_id=p.id, actor_user_id=aid)
    hh = seva.create_household(
        tenant_id=tid,
        payer_user_id=cid,
        payer_whatsapp_e164="+919876543210",
        address_line="Sec 15",
        city="Chandigarh",
        pincode="160015",
        lat=30.73,
        lng=76.78,
        primary_practitioner_id=p.id,
    )
    pt = seva.add_patient(tenant_id=tid, household_id=hh.id, full_name="P", phone_e164="+919876543211", year_of_birth=1950, gender="male")
    s0 = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    v, otp = seva.visits.schedule_visit(
        tenant_id=tid,
        household=hh,
        patient_id=pt.id,
        service_code="P4_HOME_DIAGNOSTICS",
        slot_start=s0,
        slot_end=s0 + timedelta(minutes=45),
    )
    assert seva.visits.confirm_primary(visit_id=v.id, practitioner_id=p.id).status.value == "primary_confirmed"
    seva.visits.start_visit_with_otp(visit_id=v.id, patient_otp=otp)
    seva.visits.upload_biowaste_photo(visit_id=v.id, biowaste_photo_key="bmw/diag-1.jpg")
    seva.visits.complete_visit(visit_id=v.id, actor_user_id=aid)
    assert seva.visits.attach_escalated_trip(visit_id=v.id, trip_id=uuid4()).escalated_trip_id is not None
