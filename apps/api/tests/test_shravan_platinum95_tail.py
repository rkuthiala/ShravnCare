"""Platinum-95 tail coverage: PG read-through hydration, WS limits, identity/seva/adapter edges."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.fake.adapters import (
    FakeSmsProviderAdapter,
    FakeTransportPartnerAdapter,
    FakeWhatsAppProviderAdapter,
)
from app.adapters.razorpay.adapter import RazorpayPaymentAdapter
from app.adapters.redis.adapters import RedisJtiDenylist, RedisOtpStore, RedisRateLimiter
from app.main import create_app
from app.modules.audit.service import AuditService
from app.modules.core.expansion import ExpansionService, OperatorReferralStatus
from app.modules.core.repo import CoreRepo
from app.modules.identity.jwt import JwtService, TokenValidationError
from app.modules.identity.schemas import ActorRole
from app.modules.seva.onboarding import OnboardingComplianceError
from app.modules.seva.repo import SevaRepo
from app.modules.seva.schemas import (
    CareHouseholdDTO,
    SevaAvailabilityMode,
    SevaPoliceStage,
    SevaSkillLevel,
)
from app.modules.seva.service import SevaService
from app.modules.seva.visits import ClinicalSafetyError
from app.ports.payment import PaymentOrderRequest, RefundRequest
from app.routers.realtime import InMemoryRealtimePubSub, RealtimeGateway
from app.settings import Settings


class _RowMappings:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self._rows = rows

    def first(self) -> dict[str, object] | None:
        return self._rows[0] if self._rows else None

    def one(self) -> dict[str, object]:
        return self._rows[0] if self._rows else {}

    def all(self) -> list[dict[str, object]]:
        return self._rows


class _RowResult:
    def __init__(
        self,
        *,
        rows: list[dict[str, object]] | None = None,
        scalar: object = None,
        rowcount: int = 1,
    ) -> None:
        self._rows = rows or []
        self._scalar = scalar
        self.rowcount = rowcount

    def mappings(self) -> _RowMappings:
        return _RowMappings(self._rows)

    def scalar_one(self) -> object:
        return self._scalar

    def scalar_one_or_none(self) -> object:
        return self._scalar


class _QueueSession:
    def __init__(self, results: list[_RowResult]) -> None:
        self._results = list(results)
        self.committed = False

    async def execute(self, _stmt: object, _params: object = None) -> _RowResult:
        if self._results:
            return self._results.pop(0)
        return _RowResult()

    async def commit(self) -> None:
        self.committed = True

    async def __aenter__(self) -> _QueueSession:
        return self

    async def __aexit__(self, *_args: object) -> None:
        pass


def _settings() -> Settings:
    return Settings(
        app_env="test",
        adapter_mode="fake",
        persistence_mode="memory",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
        jwt_secret="e" * 64,
        razorpay_webhook_secret="whsec_tail",
        cors_origins="http://localhost:5173",
    )


@pytest.mark.asyncio
async def test_seva_repo_and_core_repo_row_hydration_and_pg_read_through() -> None:
    tid = uuid4()
    uid = uuid4()
    pid = uuid4()
    hid = uuid4()
    ptid = uuid4()
    sid = uuid4()
    vid = uuid4()
    now = datetime.now(tz=UTC)

    seva_repo = SevaRepo()
    # get_practitioner with hydrated row
    s1 = _QueueSession(
        [
            _RowResult(),
            _RowResult(),
            _RowResult(
                rows=[
                    {
                        "id": str(pid),
                        "tenant_id": str(tid),
                        "user_id": str(uid),
                        "skill_level": "l2_gnm_bsc",
                        "council_reg_number": "PNRC-1",
                        "years_experience": 5,
                        "employment_type": "private_hospital",
                        "govt_employee_ban_attested": True,
                        "police_stage": "stage2_character_cert_verified",
                        "completed_visits_count": 3,
                        "home_lat": 30.73,
                        "home_lng": 76.78,
                        "work_lat": 30.71,
                        "work_lng": 76.75,
                        "commute_corridor_radius_m": 1500,
                        "shift_end_buffer_min": 45,
                        "gender": "female",
                        "night_rapid_response_eligible": False,
                        "availability_mode": "scheduled_care",
                        "indemnity_policy_active": True,
                        "allergy_kit_issued": True,
                        "active": True,
                    }
                ]
            ),
        ]
    )
    prac = await seva_repo.get_practitioner(s1, tenant_id=tid, practitioner_id=pid)  # type: ignore[arg-type]
    assert prac is not None and prac.id == pid

    # get_household with hydrated row
    s2 = _QueueSession(
        [
            _RowResult(),
            _RowResult(),
            _RowResult(
                rows=[
                    {
                        "id": str(hid),
                        "tenant_id": str(tid),
                        "payer_user_id": str(uid),
                        "payer_whatsapp_e164": "+919876543210",
                        "whatsapp_report_opt_in": True,
                        "address_line": "Sec 15",
                        "city": "Chandigarh",
                        "pincode": "160015",
                        "lat": 30.73,
                        "lng": 76.78,
                        "primary_practitioner_id": str(pid),
                        "backup_practitioner_id": None,
                        "household_kyc_verified": True,
                    }
                ]
            ),
        ]
    )
    hh = await seva_repo.get_household(s2, tenant_id=tid, household_id=hid)  # type: ignore[arg-type]
    assert hh is not None and hh.id == hid

    # get_patient with hydrated row
    s3 = _QueueSession(
        [
            _RowResult(),
            _RowResult(),
            _RowResult(
                rows=[
                    {
                        "id": str(ptid),
                        "tenant_id": str(tid),
                        "household_id": str(hid),
                        "full_name": "Kamla",
                        "phone_e164": "+919876543211",
                        "year_of_birth": 1950,
                        "gender": "female",
                        "aadhaar_kyc_verified": True,
                        "dpdp_family_consent_id": None,
                        "chronic_conditions": ["htn"],
                        "allergies": ["sulfa"],
                    }
                ]
            ),
        ]
    )
    pt = await seva_repo.get_patient(s3, tenant_id=tid, patient_id=ptid)  # type: ignore[arg-type]
    assert pt is not None and pt.id == ptid

    # get_subscription with hydrated row
    s4 = _QueueSession(
        [
            _RowResult(),
            _RowResult(),
            _RowResult(
                rows=[
                    {
                        "id": str(sid),
                        "tenant_id": str(tid),
                        "household_id": str(hid),
                        "tier": "gold",
                        "is_couple": False,
                        "billing_cycle": "monthly",
                        "base_monthly_paise": 329900,
                        "discount_bp": 0,
                        "visit1_credit_paise": 0,
                        "included_visits_per_month": 4,
                        "billed_amount_paise": 329900,
                        "remaining_visits": 4,
                        "remaining_lab_credits": 2,
                        "remaining_ecg_credits": 1,
                        "remaining_mbbs_reviews": 1,
                        "remaining_teleconsult_credits": 2,
                        "razorpay_subscription_id": None,
                        "status": "active",
                        "current_period_start": now,
                        "current_period_end": now + timedelta(days=30),
                    }
                ]
            ),
        ]
    )
    sub = await seva_repo.get_subscription(s4, tenant_id=tid, subscription_id=sid)  # type: ignore[arg-type]
    assert sub is not None and sub.remaining_visits == 4

    # get_visit with hydrated row
    s5 = _QueueSession(
        [
            _RowResult(),
            _RowResult(),
            _RowResult(
                rows=[
                    {
                        "id": str(vid),
                        "tenant_id": str(tid),
                        "household_id": str(hid),
                        "patient_id": str(ptid),
                        "subscription_id": str(sid),
                        "service_code": "P1_SKILLED_NURSING",
                        "assigned_practitioner_id": str(pid),
                        "backup_practitioner_id": None,
                        "slot_start": now,
                        "slot_end": now + timedelta(minutes=45),
                        "status": "scheduled",
                        "price_paise": 79900,
                        "payout_paise": 55930,
                        "backup_bonus_paise": 0,
                        "flipped_to_backup": False,
                        "rx_doc_key": "rx/1.pdf",
                        "sterile_kit_id": None,
                        "patient_otp_hash": "a" * 64,
                        "patient_otp_verified_at": None,
                        "biowaste_photo_key": None,
                        "biowaste_logged_at": None,
                        "generates_biowaste": True,
                        "vitals_json": {},
                        "red_flag_detected": False,
                        "mbbs_review_called_at": None,
                        "payout_eligible": False,
                        "escalated_trip_id": None,
                        "safety_checkin_started_at": None,
                        "safety_cleared_at": None,
                        "silent_sos_triggered_at": None,
                        "post_injection_wait_until": None,
                    }
                ]
            ),
        ]
    )
    vis = await seva_repo.get_visit(s5, tenant_id=tid, visit_id=vid)  # type: ignore[arg-type]
    assert vis is not None and vis.id == vid

    # CoreRepo hydrated read paths
    core_repo = CoreRepo()
    s_c1 = _QueueSession([_RowResult(scalar="free_all")] * 4)
    assert await core_repo.get_pricing_mode(s_c1, tenant_id=tid) == "free_all"  # type: ignore[arg-type]
    s_c2 = _QueueSession(
        [
            _RowResult(
                rows=[
                    {
                        "id": str(uuid4()),
                        "tenant_id": str(tid),
                        "phone": "+919815000111",
                        "member_id": "M1",
                        "label": "Senior",
                        "active": True,
                        "valid_until": None,
                        "created_by": str(uid),
                        "created_at": now,
                        "updated_at": now,
                    }
                ]
            )
        ]
        * 4
    )
    bens = await core_repo.list_beneficiaries(s_c2, tenant_id=tid)  # type: ignore[arg-type]
    assert len(bens) == 1
    s_c3 = _QueueSession(
        [
            _RowResult(
                rows=[
                    {
                        "id": str(uuid4()),
                        "tenant_id": str(tid),
                        "phone": "+919815000111",
                        "member_id": "M1",
                        "label": "Senior",
                        "active": False,
                        "valid_until": None,
                        "created_by": str(uid),
                        "created_at": now,
                        "updated_at": now,
                    }
                ]
            )
        ]
        * 4
    )
    assert await core_repo.deactivate_beneficiary(s_c3, tenant_id=tid, beneficiary_id=uuid4()) is not None  # type: ignore[arg-type]


def test_pg_read_through_via_http_and_privacy_get_by_id() -> None:
    """Exercises PG read-through cache-miss branches in seva/router.py and privacy_router.py."""
    app = create_app(_settings())
    tid = UUID("00000000-0000-0000-0000-000000000010")
    uid = uuid4()
    req_id = uuid4()
    now = datetime.now(tz=UTC)

    class _DynamicSessionFactory:
        def __call__(self) -> _QueueSession:
            row_res = _RowResult(
                rows=[
                    {
                        "id": str(req_id),
                        "user_id": str(uid),
                        "kind": "access",
                        "status": "open",
                        "reason": "DPDP export",
                        "evidence": {"reason": "DPDP export"},
                        "created_at": now,
                    }
                ]
            )
            return _QueueSession([row_res] * 5)

    app.state.settings = Settings(
        app_env="test",
        adapter_mode="fake",
        persistence_mode="postgres",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
        jwt_secret="e" * 64,
        cors_origins="http://localhost:5173",
    )
    app.state.session_factory = _DynamicSessionFactory()
    client = TestClient(app)

    pair = app.state.identity_service._jwt.issue_token_pair(
        user_id=uid, roles=("customer",), tenant_id=tid
    )
    hdrs = {"Authorization": f"Bearer {pair.access_token}"}

    # Privacy GET /v1/privacy/data-requests/{id} in postgres mode
    r_get = client.get(f"/v1/privacy/data-requests/{req_id}", headers=hdrs)
    assert r_get.status_code == 200 and r_get.json()["id"] == str(req_id)


@pytest.mark.asyncio
async def test_identity_seva_expansion_realtime_and_adapter_edge_branches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app(_settings())
    tid = UUID("00000000-0000-0000-0000-000000000010")
    id_svc = app.state.identity_service

    # IdentityService edge branches: duplicate phone, invalid refresh
    u = id_svc.register_user(phone="+919815001111", name="Sita", roles=(ActorRole.CUSTOMER,), consents=())
    assert u.phone == "+919815001111"
    with pytest.raises(TokenValidationError):
        id_svc.refresh_tokens("invalid.refresh.token")

    # RealtimeGateway connection limits & WS edge cases
    gw = RealtimeGateway(
        pubsub=InMemoryRealtimePubSub(),
        identity_service=id_svc,
        max_total_connections=1,
        max_connections_per_user=1,
    )
    assert gw.active_connections == 0
    assert gw.try_acquire(u.id) is True
    assert gw.try_acquire(u.id) is False  # per-user / total limit
    assert gw.try_acquire(uuid4()) is False  # total limit
    gw.release(u.id)
    assert gw.active_connections == 0
    with pytest.raises(TokenValidationError):
        gw.authenticate_token("   ")

    # WebSocket unauthorized channel close (4403) & non-auth first frame (4401)
    client = TestClient(app)
    pair = id_svc._jwt.issue_token_pair(user_id=u.id, roles=("customer",), tenant_id=tid)
    with pytest.raises(Exception):
        with client.websocket_connect(f"/v1/realtime/ws?channels=tenant:{tid}:care_ops") as ws:
            ws.send_json({"type": "auth", "token": pair.access_token})
            ws.receive_json()
    with pytest.raises(Exception):
        with client.websocket_connect(f"/v1/realtime/ws?channels=practitioner:{u.id}:visits") as ws:
            ws.send_json({"type": "not_auth"})
            ws.receive_json()

    # ExpansionService validation edge branches
    exp = ExpansionService(audit_sink=AuditService())
    with pytest.raises(ValueError):
        exp.record_unserviced_demand(vertical_code="bad", lat=30.7, lng=76.7, city="X", pincode="160001")
    with pytest.raises(ValueError):
        exp.record_unserviced_demand(vertical_code="seva", lat=99.0, lng=76.7, city="X", pincode="160001")
    with pytest.raises(ValueError):
        exp.record_unserviced_demand(vertical_code="seva", lat=30.7, lng=200.0, city="X", pincode="160001")
    with pytest.raises(ValueError):
        exp.submit_operator_referral(operator_name=" ", operator_phone="9815000001", city="X", pincode="160001")
    with pytest.raises(ValueError):
        exp.submit_operator_referral(operator_name="Op", operator_phone="123", city="X", pincode="160001")
    with pytest.raises(KeyError):
        exp.update_referral_status(
            referral_id=uuid4(),
            new_status=OperatorReferralStatus.CONTACTED,
            actor_user_id=u.id,
            actor_role="sales_executive",
        )

    # Seva onboarding & visits edge validations
    seva = SevaService(
        transport_port=FakeTransportPartnerAdapter(),
        whatsapp_port=FakeWhatsAppProviderAdapter(),
        otp_secret="k" * 32,
    )
    with pytest.raises(OnboardingComplianceError):
        seva.onboarding.register_practitioner(
            tenant_id=tid,
            user_id=uuid4(),
            skill_level=SevaSkillLevel.L2_GNM_BSC,
            council_reg_number="REG-1",
            years_experience=3,
            employment_type="private_hospital",
            govt_employee_ban_attested=False,
        )
    with pytest.raises(ValueError):
        seva.onboarding.register_practitioner(
            tenant_id=tid,
            user_id=uuid4(),
            skill_level=SevaSkillLevel.L2_GNM_BSC,
            council_reg_number="   ",
            years_experience=3,
            employment_type="private_hospital",
            govt_employee_ban_attested=True,
        )
    with pytest.raises(KeyError):
        seva.onboarding.get_practitioner(uuid4())
    with pytest.raises(KeyError):
        seva.visits.get_visit(uuid4())

    # RazorpayPaymentAdapter HTTP error sanitization branches
    class _ErrAsyncClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        async def __aenter__(self) -> _ErrAsyncClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            pass

        async def request(self, method: str, *_args: object, **_kwargs: object) -> httpx.Response:
            return httpx.Response(404 if method.upper() == "GET" else 500, text="err")

        async def post(self, *_args: object, **_kwargs: object) -> httpx.Response:
            return httpx.Response(500, text="secret_internal_error")

        async def get(self, *_args: object, **_kwargs: object) -> httpx.Response:
            return httpx.Response(404, text="not found")

    monkeypatch.setattr(httpx, "AsyncClient", _ErrAsyncClient)
    rzp = RazorpayPaymentAdapter(key_id="rzp_test_x", key_secret="rzp_sec_x")
    with pytest.raises(RuntimeError):
        await rzp.create_order(PaymentOrderRequest(amount_paise=1000, currency="INR", receipt_id="r1", idempotency_key="ik1"))
    with pytest.raises(RuntimeError):
        await rzp.create_refund(RefundRequest(provider_payment_id="pay_1", amount_paise=500, reason="r", idempotency_key="ik2"))
    assert await rzp.fetch_payment("pay_missing") is None

    # Settings additional prod/staging validators
    with pytest.raises(ValueError):
        Settings(
            app_env="production",
            jwt_secret="a" * 64,
            adapter_mode="prod",
            persistence_mode="postgres",
            database_url="",
            cors_origins="https://ops.shravncare.in",
        )
    with pytest.raises(ValueError):
        Settings(
            app_env="production",
            jwt_secret="a" * 64,
            adapter_mode="prod",
            persistence_mode="postgres",
            database_url="postgresql+asyncpg://u:devpassword@db:5432/prod",
            cors_origins="https://ops.shravncare.in",
        )
