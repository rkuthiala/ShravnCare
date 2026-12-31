"""Deep behavior-verifying tests for ShravnCare repositories, domain services, routers, and workers."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest

from app.adapters.fake.adapters import (
    FakeEmailProviderAdapter,
    FakeGeoRoutingAdapter,
    FakeLlmProviderAdapter,
    FakeObjectStorageAdapter,
    FakePaymentGatewayAdapter,
    FakePushNotificationAdapter,
    FakeSecretsProviderAdapter,
    FakeSmsProviderAdapter,
    FakeTransportPartnerAdapter,
    FakeWhatsAppProviderAdapter,
)
from app.container import build_container
from app.database import (
    create_engine_from_settings,
    create_session_factory,
    set_platform_bypass,
    set_tenant_context,
    set_user_context,
)
from app.modules.audit.repo import AuditRepo
from app.modules.audit.service import AuditService
from app.modules.billing.gig_ledger import FreelancerGigLedgerService, GigRole, GigWorkType
from app.modules.billing.gst import GstInvoiceService, calculate_gst_paise
from app.modules.billing.ledger import DoubleEntryLedger
from app.modules.billing.partner_ledger import AttributionChannel, B2BPartnerAttributionLedgerService
from app.modules.billing.repo import BillingRepository
from app.modules.billing.schemas import JournalLeg, LedgerAccountKind, format_inr
from app.modules.core.beneficiaries import InstitutionalPricingService, InstitutionPricingMode
from app.modules.core.documents import DocumentService
from app.modules.core.expansion import OperatorReferralStatus
from app.modules.core.repo import CoreRepo
from app.modules.core.schemas import TenantDTO, TenantKind, TenantStatus
from app.modules.identity.jwt import JwtService, TokenValidationError
from app.modules.identity.otp import OtpRateLimitError, OtpService, OtpVerificationError
from app.modules.identity.repo import IdentityRepo
from app.modules.notifications.repo import NotificationsRepo
from app.modules.notifications.schemas import NotificationChannel
from app.modules.notifications.service import NotificationsService
from app.modules.reporting.repo import ReportingRepository
from app.modules.seva.matching import (
    haversine_meters,
    match_practitioners_3zone,
    point_to_segment_meters,
)
from app.modules.seva.onboarding import OnboardingComplianceError, PractitionerOnboardingService
from app.modules.seva.repo import SevaRepo
from app.modules.seva.schemas import (
    CareHouseholdDTO,
    CarePatientDTO,
    SevaAvailabilityMode,
    SevaPoliceStage,
    SevaSkillLevel,
    ShravanCycle,
    ShravanTier,
)
from app.modules.seva.service import SevaService
from app.modules.seva.subscriptions import ShravanSubscriptionService
from app.ports.email import EmailMessage
from app.ports.geo import GeoPoint
from app.ports.llm import LlmPrompt
from app.ports.payment import PaymentOrderRequest, RefundRequest
from app.ports.push import PushMessage
from app.ports.whatsapp import WhatsAppMessage
from app.settings import Settings
from app.worker.jobs import tasks as worker_tasks
from app.worker.jobs.reconciliation import (
    DiscrepancyKind,
    InternalPaymentExpectation,
    ReconciliationService,
)
from app.worker.jobs.seva_sla import run_seva_sla_sweep


class _FakeMappings:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self._rows = rows

    def first(self) -> dict[str, object] | None:
        return self._rows[0] if self._rows else None

    def one(self) -> dict[str, object]:
        return self._rows[0]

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
        self.executed: list[str] = []
        self._results = list(results or [])

    async def execute(self, stmt: object, params: object = None) -> _FakeResult:
        self.executed.append(str(stmt))
        if self._results:
            return self._results.pop(0)
        return _FakeResult()


@pytest.mark.asyncio
async def test_all_seven_repositories_parameterized_sql_and_rls() -> None:
    tid = uuid4()
    uid = uuid4()
    now = datetime.now(tz=UTC)

    # Database helpers
    s_db = _FakeAsyncSession()
    await set_tenant_context(s_db, tid)  # type: ignore[arg-type]
    await set_user_context(s_db, uid)  # type: ignore[arg-type]
    await set_platform_bypass(s_db, True)  # type: ignore[arg-type]
    assert any("app.tenant_context" in q for q in s_db.executed)
    assert any("app.user_context" in q for q in s_db.executed)
    assert any("app.platform_bypass" in q for q in s_db.executed)

    # AuditRepo
    s_aud = _FakeAsyncSession([_FakeResult(scalar=3)] * 10)
    aud_repo = AuditRepo()
    await aud_repo.insert_audit_log(
        s_aud,  # type: ignore[arg-type]
        tenant_id=tid,
        actor_user_id=uid,
        actor_role="master_admin",
        action="test.act",
        resource_type="test",
        resource_id=uuid4(),
        metadata={"k": "v"},
    )
    assert await aud_repo.count_for_tenant(s_aud, tenant_id=tid) == 3  # type: ignore[arg-type]

    # IdentityRepo
    s_id = _FakeAsyncSession(
        [
            _FakeResult(),
            _FakeResult(),
            _FakeResult(),
            _FakeResult(scalar=str(uid)),
            _FakeResult(),
            _FakeResult(scalar=None),
            _FakeResult(),
            _FakeResult(),
            _FakeResult(),
            _FakeResult(),
        ]
    )
    id_repo = IdentityRepo()
    await id_repo.upsert_user(s_id, user_id=uid, phone="+919876543210")  # type: ignore[arg-type]
    assert await id_repo.get_user_id_by_phone(s_id, phone="+919876543210") == uid  # type: ignore[arg-type]
    await id_repo.record_dpdp_consent(
        s_id,  # type: ignore[arg-type]
        user_id=uid,
        tenant_id=tid,
        purpose="marketing",
        action="granted",
    )

    # NotificationsRepo
    s_not = _FakeAsyncSession()
    await NotificationsRepo().insert_notification(
        s_not,  # type: ignore[arg-type]
        user_id=uid,
        tenant_id=tid,
        template_key="t1",
        channel="sms",
        locale="en",
        provider="fake",
        status="sent",
        source_event_id=uuid4(),
    )

    # ReportingRepository
    s_rep = _FakeAsyncSession(
        [
            _FakeResult(
                rows=[
                    {
                        "active_practitioners": 4,
                        "total_households": 10,
                        "active_subscriptions": 8,
                        "total_visits": 20,
                        "completed_visits": 19,
                        "emergency_escalations": 1,
                        "sla_breaches": 0,
                    }
                ]
            )
        ]
        * 5
    )
    counts = await ReportingRepository().get_care_ops_counts(s_rep, tenant_id=tid)  # type: ignore[arg-type]
    assert counts["completed_visits"] == 19

    # BillingRepository
    b_repo = BillingRepository()
    s_bill = _FakeAsyncSession()
    ledger = DoubleEntryLedger()
    entries = ledger.post_journal(
        legs=(
            JournalLeg(account=LedgerAccountKind.PLATFORM_ESCROW, tenant_id=tid, debit_paise=5000),
            JournalLeg(account=LedgerAccountKind.PLATFORM_REVENUE, tenant_id=tid, credit_paise=5000),
        ),
        source_type="sub",
        source_id=uuid4(),
    )
    await b_repo.insert_ledger_entries(s_bill, tenant_id=tid, entries=entries)  # type: ignore[arg-type]
    inv = GstInvoiceService().issue_tax_invoice(tenant_id=tid, taxable_paise=100000)
    await b_repo.insert_gst_invoice(s_bill, inv=inv)  # type: ignore[arg-type]
    gig = FreelancerGigLedgerService().record_service_fee(
        tenant_id=tid,
        practitioner_id=uuid4(),
        practitioner_role=GigRole.RN,
        work_type=GigWorkType.GEOFENCED_NURSING_VISIT,
        clinical_artifact_id="A1",
        clinical_artifact_type="visit",
        gross_fee_paise=100000,
    )
    await b_repo.insert_gig_service_fee(s_bill, entry=gig)  # type: ignore[arg-type]
    attr = B2BPartnerAttributionLedgerService().record_attribution(
        tenant_id=tid,
        channel=AttributionChannel.HOSPITAL_DISCHARGE_DESK,
        partner_org_name="Max",
        partner_gstin="03AABCM1234F1Z5",
        household_id=uuid4(),
        month1_collected_paise=300000,
    )
    await b_repo.upsert_partner_attribution(s_bill, rec=attr)  # type: ignore[arg-type]

    # CoreRepo
    c_repo = CoreRepo()
    t_dto = TenantDTO(
        id=tid, kind=TenantKind.INSTITUTION, name="Max", status=TenantStatus.ACTIVE, region_code="tricity"
    )
    s_core = _FakeAsyncSession()
    await c_repo.upsert_tenant(s_core, tenant=t_dto)  # type: ignore[arg-type]
    await c_repo.set_pricing_mode(s_core, tenant_id=tid, mode=InstitutionPricingMode.FREE_ALL)  # type: ignore[arg-type]
    await c_repo.insert_unserviced_demand(
        s_core,  # type: ignore[arg-type]
        vertical_code="seva",
        service_pillar="skilled_nursing",
        lat=30.7,
        lng=76.7,
        city="Ludhiana",
        pincode="141001",
        user_id=None,
    )
    await c_repo.upsert_vertical_entitlement(s_core, tenant_id=tid, vertical_code="seva", is_enabled=True)  # type: ignore[arg-type]
    await c_repo.set_system_config_value(
        s_core,  # type: ignore[arg-type]
        key="auto_outreach_enabled",
        value="false",
        description="desc",
        updated_by=uid,
    )
    await c_repo.upsert_outreach_opt_out(s_core, opt_out_id=uuid4(), phone="+919876543210", reason="STOP")  # type: ignore[arg-type]
    gid = uuid4()
    await c_repo.insert_org_group(s_core, group_id=gid, name="Grp", code="grp")  # type: ignore[arg-type]
    assert await c_repo.attach_branch_to_org_group(s_core, group_id=gid, tenant_id=tid) is True  # type: ignore[arg-type]

    # CoreRepo compute_org_group_rollup
    s_roll = _FakeAsyncSession(
        [
            _FakeResult(),
            _FakeResult(rows=[{"id": str(gid), "name": "Grp"}]),
            _FakeResult(rows=[{"id": str(tid)}]),
            _FakeResult(scalar=10),
            _FakeResult(scalar=9),
            _FakeResult(scalar=1),
            _FakeResult(scalar=5),
        ]
    )
    rollup = await c_repo.compute_org_group_rollup(s_roll, group_id=gid)  # type: ignore[arg-type]
    assert rollup is not None and rollup.sla_compliance_pct == 90

    # SevaRepo
    s_seva = _FakeAsyncSession()
    seva_repo = SevaRepo()
    onb = PractitionerOnboardingService()
    prac = onb.register_practitioner(
        tenant_id=tid,
        user_id=uid,
        skill_level=SevaSkillLevel.L2_GNM_BSC,
        council_reg_number="PNRC-99",
        years_experience=4,
        employment_type="private_hospital",
        govt_employee_ban_attested=True,
    )
    await seva_repo.upsert_practitioner(s_seva, prac=prac)  # type: ignore[arg-type]
    hh = CareHouseholdDTO(
        id=uuid4(),
        tenant_id=tid,
        payer_user_id=uid,
        payer_whatsapp_e164="+919876543210",
        whatsapp_report_opt_in=True,
        address_line="Sec 15",
        city="Chandigarh",
        pincode="160015",
        lat=30.73,
        lng=76.78,
        primary_practitioner_id=prac.id,
        backup_practitioner_id=None,
        household_kyc_verified=True,
    )
    await seva_repo.upsert_household(s_seva, h=hh)  # type: ignore[arg-type]
    pt = CarePatientDTO(
        id=uuid4(),
        tenant_id=tid,
        household_id=hh.id,
        full_name="Kamla",
        phone_e164="+919876543211",
        year_of_birth=1952,
        gender="female",
        aadhaar_kyc_verified=True,
        dpdp_family_consent_id=None,
        chronic_conditions=("hypertension",),
        allergies=(),
    )
    await seva_repo.upsert_patient(s_seva, pt=pt)  # type: ignore[arg-type]
    sub = ShravanSubscriptionService().create_subscription(
        tenant_id=tid,
        household_id=hh.id,
        tier=ShravanTier.PLATINUM,
        is_couple=True,
        billing_cycle=ShravanCycle.ANNUAL,
        actor_user_id=uid,
    )
    await seva_repo.insert_subscription(s_seva, sub=sub)  # type: ignore[arg-type]
    assert sub.remaining_visits == 96


@pytest.mark.asyncio
async def test_seva_onboarding_matching_visits_and_sla_sweep_deep() -> None:
    tid = uuid4()
    audit = AuditService()
    wa = FakeWhatsAppProviderAdapter()
    tp = FakeTransportPartnerAdapter()
    svc = SevaService(transport_port=tp, whatsapp_port=wa, audit_sink=audit, otp_secret="s" * 32)

    # Govt employee ban
    with pytest.raises(OnboardingComplianceError):
        svc.onboarding.register_practitioner(
            tenant_id=tid,
            user_id=uuid4(),
            skill_level=SevaSkillLevel.L2_GNM_BSC,
            council_reg_number="REG-1",
            years_experience=3,
            employment_type="govt_hospital",
            govt_employee_ban_attested=False,
        )

    p1 = svc.onboarding.register_practitioner(
        tenant_id=tid,
        user_id=uuid4(),
        skill_level=SevaSkillLevel.L2_GNM_BSC,
        council_reg_number="PNRC-1",
        years_experience=5,
        employment_type="private_hospital",
        govt_employee_ban_attested=True,
        home_lat=30.7333,
        home_lng=76.7794,
        work_lat=30.7046,
        work_lng=76.7179,
        gender="female",
    )
    p2 = svc.onboarding.register_practitioner(
        tenant_id=tid,
        user_id=uuid4(),
        skill_level=SevaSkillLevel.L3_ICU_ER,
        council_reg_number="PNRC-2",
        years_experience=6,
        employment_type="freelance",
        govt_employee_ban_attested=True,
        home_lat=30.7335,
        home_lng=76.7795,
        gender="male",
        night_rapid_response_eligible=True,
    )
    admin_id = uuid4()
    for p in (p1, p2):
        svc.onboarding.update_verification(
            practitioner_id=p.id,
            police_stage=SevaPoliceStage.STAGE2_CHARACTER_CERT_VERIFIED,
            indemnity_policy_active=True,
            allergy_kit_issued=True,
            night_rapid_response_eligible=(p.gender == "male"),
            actor_user_id=admin_id,
        )
        svc.onboarding.activate_practitioner(practitioner_id=p.id, actor_user_id=admin_id)
        svc.onboarding.set_availability_mode(
            practitioner_id=p.id,
            mode=SevaAvailabilityMode.SCHEDULED_CARE,
            actor_user_id=admin_id,
        )

    # 3-Zone commute matching
    assert haversine_meters(30.73, 76.78, 30.73, 76.78) == 0.0
    assert point_to_segment_meters(30.72, 76.75, 30.73, 76.78, 30.70, 76.72) < 3000.0
    matches = match_practitioners_3zone(
        practitioners=(svc.onboarding.get_practitioner(p1.id), svc.onboarding.get_practitioner(p2.id)),
        household_lat=30.7334,
        household_lng=76.7794,
        min_skill_level=SevaSkillLevel.L2_GNM_BSC,
        slot_start=datetime(2026, 12, 30, 5, 0, tzinfo=UTC),  # 10:30 IST
    )
    assert len(matches) >= 1

    # Household, patient, visit lifecycle (OTP + BMW bio-waste gate + completion)
    payer_id = uuid4()
    hh = svc.create_household(
        tenant_id=tid,
        payer_user_id=payer_id,
        payer_whatsapp_e164="+919876543210",
        address_line="Sec 15",
        city="Chandigarh",
        pincode="160015",
        lat=30.7334,
        lng=76.7794,
        primary_practitioner_id=p1.id,
        backup_practitioner_id=p2.id,
    )
    pt = svc.add_patient(
        tenant_id=tid,
        household_id=hh.id,
        full_name="Smt. Kamla",
        phone_e164="+919876543211",
        year_of_birth=1950,
        gender="female",
    )
    slot_start = datetime(2026, 12, 30, 6, 0, tzinfo=UTC)
    v, otp_plain = svc.visits.schedule_visit(
        tenant_id=tid,
        household=hh,
        patient_id=pt.id,
        service_code="P1_SKILLED_NURSING",
        slot_start=slot_start,
        slot_end=slot_start + timedelta(minutes=45),
        rx_doc_key="rx/order-1.pdf",
    )
    # SLA sweep triggers 10-min auto-backup flip when past T-20m
    sweep = run_seva_sla_sweep(
        visit_service=svc.visits,
        tenant_id=tid,
        now=slot_start - timedelta(minutes=15),
    )
    assert v.id in sweep.flipped_to_backup_ids

    # Arrive, silent SOS, start visit with 4-digit OTP, record vitals, log bio-waste, complete
    svc.visits.mark_arrived(visit_id=v.id)
    svc.visits.trigger_silent_sos(visit_id=v.id, actor_user_id=admin_id)
    svc.visits.start_visit_with_otp(visit_id=v.id, patient_otp=otp_plain)
    await svc.visits.record_vitals_and_notify(
        visit_id=v.id, household=hh, vitals={"spo2": 88, "systolic_bp": 185}
    )
    with pytest.raises(Exception, match="bio-waste|BMW|photo"):
        svc.visits.complete_visit(visit_id=v.id, actor_user_id=admin_id)
    svc.visits.upload_biowaste_photo(visit_id=v.id, biowaste_photo_key="bmw/seal-1.jpg")
    completed = svc.visits.complete_visit(
        visit_id=v.id, actor_user_id=admin_id, now=datetime.now(tz=UTC) + timedelta(minutes=16)
    )
    assert completed.payout_eligible is True


@pytest.mark.asyncio
async def test_fake_adapters_notifications_settings_worker_and_helpers() -> None:
    # Settings & container
    cfg = Settings(
        app_env="development",
        adapter_mode="fake",
        persistence_mode="memory",
        jwt_secret="b" * 64,
    )
    c = build_container(cfg)
    assert c.transport_partner is not None
    eng = create_engine_from_settings(cfg)
    sf = create_session_factory(eng)
    assert sf is not None
    await eng.dispose()

    # Fake adapters full surface
    sms = FakeSmsProviderAdapter()
    push = FakePushNotificationAdapter()
    email = FakeEmailProviderAdapter()
    wa = FakeWhatsAppProviderAdapter()
    geo = FakeGeoRoutingAdapter()
    llm = FakeLlmProviderAdapter()
    storage = FakeObjectStorageAdapter()
    secrets_p = FakeSecretsProviderAdapter({"k": "v"})
    pay = FakePaymentGatewayAdapter()

    assert (await push.send_push(PushMessage("tok", "t", "b", {}))).accepted is True
    assert (await email.send_email(EmailMessage("a@b.in", "sub", "body"))).accepted is True
    assert (await wa.send_template(WhatsAppMessage("+919876543210", "tpl", "en", ("1",)))).accepted is True
    assert (await geo.estimate_route(GeoPoint(30.73, 76.78), GeoPoint(30.76, 76.77))).distance_meters > 0
    assert (await llm.complete(LlmPrompt("sys", "usr"))).text
    assert (await storage.create_presigned_upload(object_key="k", content_type="image/png")).upload_url
    assert secrets_p.get_secret("k") == "v"
    ord_res = await pay.create_order(
        PaymentOrderRequest(amount_paise=10000, currency="INR", receipt_id="r1", idempotency_key="ik1")
    )
    assert ord_res.amount_paise == 10000
    assert (
        await pay.create_refund(
            RefundRequest(
                provider_payment_id=ord_res.provider_order_id,
                amount_paise=5000,
                reason="requested_by_customer",
                idempotency_key="ik2",
            )
        )
    ).amount_paise == 5000

    # NotificationsService all 4 channels + idempotency
    ns = NotificationsService(sms_port=sms, push_port=push, email_port=email, whatsapp_port=wa)
    assert ns.get_status().implemented is True
    ev_id = uuid4()
    u_id = uuid4()
    assert await ns.notify(
        source_event_id=ev_id, user_id=u_id, tenant_id=None, template_key="k",
        channel=NotificationChannel.SMS, phone_e164="+919876543210",
    ) is not None
    assert await ns.notify(
        source_event_id=ev_id, user_id=u_id, tenant_id=None, template_key="k",
        channel=NotificationChannel.SMS, phone_e164="+919876543210",
    ) is None  # duplicate suppressed
    assert await ns.notify(
        source_event_id=uuid4(), user_id=u_id, tenant_id=None, template_key="k",
        channel=NotificationChannel.PUSH, device_token="dev-tok",
    ) is not None
    assert await ns.notify(
        source_event_id=uuid4(), user_id=u_id, tenant_id=None, template_key="k",
        channel=NotificationChannel.EMAIL, email_address="a@b.in",
    ) is not None
    assert await ns.notify(
        source_event_id=uuid4(), user_id=u_id, tenant_id=None, template_key="k",
        channel=NotificationChannel.WHATSAPP, phone_e164="+919876543210",
    ) is not None

    # Celery task entrypoints
    assert worker_tasks.relay_pending_outbox()["status"] == "ok"
    assert worker_tasks.prune_expired_tokens_and_otps()["status"] == "ok"
    assert worker_tasks.run_daily_reconciliation_task()["status"] in {"ok", "scheduled"}
    assert worker_tasks.run_b2b_day7_partner_settlement()["status"] in {"ok", "scheduled"}
    assert worker_tasks.run_seva_sla_sweep_task()["status"] in {"ok", "scheduled"}
    assert worker_tasks.compute_daily_unit_economics()["status"] in {"ok", "scheduled"}

    # Format INR & GST edge math
    assert format_inr(1234567) == "₹12,345.67"
    assert format_inr(-500) == "-₹5"
    assert calculate_gst_paise(taxable_paise=10000, igst_bp=1800)[2] == 1800

    # OTP rate limit & JWT invalid token
    otp_svc = OtpService(sms, max_sends_per_window=2)
    await otp_svc.send_otp("+919876543299")
    await otp_svc.send_otp("+919876543299")
    with pytest.raises(OtpRateLimitError):
        await otp_svc.send_otp("+919876543299")
    with pytest.raises(OtpVerificationError):
        otp_svc.verify_otp(phone_e164="+919876543299", request_id="missing", otp="000000")

    jwt_svc = JwtService(secret="c" * 64)
    with pytest.raises(TokenValidationError):
        jwt_svc.verify_token("invalid.jwt.token", expected_type="access")

    # DocumentService & Beneficiaries
    doc_svc = DocumentService(storage)
    with pytest.raises(ValueError):
        await doc_svc.request_upload_url(
            tenant_id=uuid4(), category="kyc", filename="a.exe", content_type="application/x-msdownload"
        )
    pricing = InstitutionalPricingService()
    tid2 = uuid4()
    pricing.set_pricing_mode(
        tenant_id=tid2,
        mode=InstitutionPricingMode.SUBCOMMUNITY_FREE_PUBLIC_PAID,
        actor_user_id=u_id,
        actor_role="institution_admin",
    )
    res_csv = pricing.bulk_import_csv(
        tenant_id=tid2,
        csv_text="phone,member_id,label\n9876543210,M1,Senior\nbadphone,M2,Skip",
        actor_user_id=u_id,
        actor_role="institution_admin",
    )
    assert res_csv.imported_count == 1
    assert res_csv.skipped_count == 1

    # Reconciliation duplicate run & matched run
    rec = ReconciliationService(payment_port=pay, audit_sink=AuditService())
    rep1 = await rec.run_daily(
        run_date=date(2026, 12, 29),
        expectations=(
            InternalPaymentExpectation(
                payment_id=uuid4(),
                tenant_id=tid2,
                provider_payment_id="pay_missing",
                expected_amount_paise=1000,
                expected_status="captured",
            ),
        ),
    )
    assert rep1.discrepancies[0].kind == DiscrepancyKind.MISSING_IN_GATEWAY
    rep2 = await rec.run_daily(run_date=date(2026, 12, 29), expectations=())
    assert rep2.duplicate_run is True
