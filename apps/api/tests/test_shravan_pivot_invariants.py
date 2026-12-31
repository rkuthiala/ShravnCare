"""Core ShravnCare pivot invariants: 6-pillar catalog, Dual-Vendor SLA failover, NMC Dual Ledgers."""

from __future__ import annotations

import ast
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest

from app.adapters.fake.adapters import FakeTransportPartnerAdapter, FakeWhatsAppProviderAdapter
from app.modules.billing.gig_ledger import (
    ClinicalArtifactRequiredError,
    FreelancerGigLedgerService,
    GigRole,
    GigWorkType,
    NmcComplianceViolationError,
)
from app.modules.billing.partner_ledger import (
    AttributionChannel,
    B2BPartnerAttributionLedgerService,
    PartnerGstinRequiredError,
    PartnerPayoutStatus,
    RetentionGateError,
)
from app.modules.seva.catalog import (
    SIX_PILLAR_CATALOG,
    ClinicalPillarStatus,
    HrtExcludedError,
    PartnerEscalatedOnlyError,
    assert_not_excluded_hrt,
    resolve_bookable_pillar,
)
from app.modules.seva.emergency_escalation import (
    CONFIRM_TIMEOUT_SECONDS,
    MAX_ACCEPTABLE_ETA_MINUTES,
    EmergencyEscalationService,
    EscalationRoutingMode,
    EscalationStatus,
    determine_ist_routing_mode,
    evaluate_primary_sla_breach,
)
from app.ports.transport_partner import TransportDispatchChannel, TransportPartnerConfig


def _partners() -> tuple[TransportPartnerConfig, TransportPartnerConfig]:
    p1 = TransportPartnerConfig(
        vendor_code="vendor_a_primary",
        vendor_name="Primary EMS Partner",
        tier="primary",
        channel=TransportDispatchChannel.REST_WEBHOOK,
        endpoint_url="https://partner-a.example/dispatch",
        whatsapp_e164="+919900000001",
        phone_e164="+911800100001",
    )
    p2 = TransportPartnerConfig(
        vendor_code="vendor_b_secondary",
        vendor_name="Secondary EMS Partner",
        tier="secondary",
        channel=TransportDispatchChannel.WHATSAPP_PHONE_FALLBACK,
        endpoint_url="https://partner-b.example/dispatch",
        whatsapp_e164="+919900000002",
        phone_e164="+911800100002",
    )
    return p1, p2


def test_six_pillar_catalog_structure_and_hrt_exclusion() -> None:
    assert len(SIX_PILLAR_CATALOG) == 6
    live = [p for p in SIX_PILLAR_CATALOG if p.status == ClinicalPillarStatus.LIVE_V1]
    partner = [
        p
        for p in SIX_PILLAR_CATALOG
        if p.status == ClinicalPillarStatus.PARTNER_ESCALATED_PHASE2
    ]
    assert len(live) == 4
    assert len(partner) == 2

    for p in live:
        resolved = resolve_bookable_pillar(p.code)
        assert resolved.code == p.code

    for p in partner:
        with pytest.raises(PartnerEscalatedOnlyError):
            resolve_bookable_pillar(p.code)

    for forbidden in ("hrt_menopause", "male_trt_shot", "mht_consult", "ivf_hormone_pack"):
        with pytest.raises(HrtExcludedError):
            assert_not_excluded_hrt(forbidden)
        with pytest.raises(HrtExcludedError):
            resolve_bookable_pillar(forbidden)

    with pytest.raises(KeyError, match="Unknown clinical service pillar"):
        resolve_bookable_pillar("unknown_pillar_xyz")


def test_ist_routing_mode_boundaries() -> None:
    assert (
        determine_ist_routing_mode(datetime(2026, 12, 30, 1, 29, tzinfo=UTC))
        == EscalationRoutingMode.AFTER_HOURS_AUTOMATED_DUAL_VENDOR
    )
    assert (
        determine_ist_routing_mode(datetime(2026, 12, 30, 1, 30, tzinfo=UTC))
        == EscalationRoutingMode.DAYTIME_CLINICAL_DESK
    )
    assert (
        determine_ist_routing_mode(datetime(2026, 12, 30, 13, 29, tzinfo=UTC))
        == EscalationRoutingMode.DAYTIME_CLINICAL_DESK
    )
    assert (
        determine_ist_routing_mode(datetime(2026, 12, 30, 13, 30, tzinfo=UTC))
        == EscalationRoutingMode.AFTER_HOURS_AUTOMATED_DUAL_VENDOR
    )


def test_sla_breach_evaluator_exact_thresholds() -> None:
    assert (
        evaluate_primary_sla_breach(
            confirmed=True,
            elapsed_seconds=CONFIRM_TIMEOUT_SECONDS,
            reported_eta_minutes=MAX_ACCEPTABLE_ETA_MINUTES,
        )
        is None
    )
    assert (
        evaluate_primary_sla_breach(
            confirmed=True,
            elapsed_seconds=CONFIRM_TIMEOUT_SECONDS + 1,
            reported_eta_minutes=10,
        )
        == "confirm_timeout_exceeded_181s"
    )
    assert (
        evaluate_primary_sla_breach(
            confirmed=True,
            elapsed_seconds=30,
            reported_eta_minutes=MAX_ACCEPTABLE_ETA_MINUTES + 1,
        )
        == "eta_exceeded_16min"
    )
    assert (
        evaluate_primary_sla_breach(
            confirmed=False,
            elapsed_seconds=10,
            reported_eta_minutes=None,
        )
        == "primary_vendor_unconfirmed"
    )


@pytest.mark.asyncio
async def test_dual_vendor_primary_success_and_failover_audit_logs() -> None:
    tenant_id = uuid4()
    hh_id = uuid4()
    port = FakeTransportPartnerAdapter()
    wa = FakeWhatsAppProviderAdapter()
    p1, p2 = _partners()
    svc = EmergencyEscalationService(
        transport_port=port,
        whatsapp_port=wa,
        primary_partner=p1,
        secondary_partner=p2,
    )

    # 1. Primary succeeds within SLA (daytime IST)
    port.configure_vendor(
        "vendor_a_primary",
        confirmed=True,
        elapsed_seconds=45,
        eta_minutes=10,
        live_tracking_url="https://track.partner-a.in/live/101",
    )
    esc1, breach1 = await svc.trigger_escalation(
        tenant_id=tenant_id,
        household_id=hh_id,
        patient_name="Smt. Kamla Devi",
        pickup_address="Sector 15, Chandigarh",
        pickup_lat=30.7333,
        pickup_lng=76.7794,
        drop_address="PGIMER Emergency",
        drop_lat=30.765,
        drop_lng=76.775,
        clinical_summary="SpO2 88%, oxygen support",
        family_whatsapp_e164="+919876543210",
        now=datetime(2026, 12, 30, 5, 0, tzinfo=UTC),
    )
    assert esc1.routing_mode == EscalationRoutingMode.DAYTIME_CLINICAL_DESK
    assert esc1.status == EscalationStatus.CONFIRMED_PRIMARY
    assert esc1.assigned_vendor_code == "vendor_a_primary"
    assert esc1.failover_triggered is False
    assert esc1.family_notified is True
    assert breach1 is None
    assert len(svc.list_sla_breaches(tenant_id=tenant_id)) == 0

    # 2. Primary exceeds 180s -> automatic failover to Vendor B + immutable SLA breach log
    port.configure_vendor("vendor_a_primary", confirmed=True, elapsed_seconds=210, eta_minutes=9)
    port.configure_vendor(
        "vendor_b_secondary",
        confirmed=True,
        elapsed_seconds=25,
        eta_minutes=11,
        live_tracking_url="https://track.partner-b.in/live/202",
    )
    esc2, breach2 = await svc.trigger_escalation(
        tenant_id=tenant_id,
        household_id=hh_id,
        patient_name="Shri Harish Kumar",
        pickup_address="Phase 7, Mohali",
        pickup_lat=30.7046,
        pickup_lng=76.7179,
        drop_address="Fortis Mohali ER",
        drop_lat=30.695,
        drop_lng=76.731,
        clinical_summary="Chest pain, ECG uploaded",
        family_whatsapp_e164="+919876543211",
        now=datetime(2026, 12, 30, 16, 0, tzinfo=UTC),
    )
    assert esc2.routing_mode == EscalationRoutingMode.AFTER_HOURS_AUTOMATED_DUAL_VENDOR
    assert esc2.status == EscalationStatus.FAILED_OVER_SECONDARY
    assert esc2.assigned_vendor_code == "vendor_b_secondary"
    assert esc2.failover_triggered is True
    assert esc2.sla_breach_reason == "confirm_timeout_exceeded_210s"
    assert breach2 is not None
    assert len(svc.list_sla_breaches(tenant_id=tenant_id)) == 1

    # 3. Primary ETA > 15 min -> automatic failover to Vendor B + 2nd SLA breach log
    port.configure_vendor("vendor_a_primary", confirmed=True, elapsed_seconds=20, eta_minutes=22)
    esc3, breach3 = await svc.trigger_escalation(
        tenant_id=tenant_id,
        household_id=hh_id,
        patient_name="Smt. Sunita Rani",
        pickup_address="Sector 8, Panchkula",
        pickup_lat=30.6942,
        pickup_lng=76.8606,
        drop_address="Alchemist ER",
        drop_lat=30.68,
        drop_lng=76.85,
        clinical_summary="Hypoglycemia",
        family_whatsapp_e164="+919876543212",
    )
    assert esc3.failover_triggered is True
    assert esc3.sla_breach_reason == "eta_exceeded_22min"
    assert breach3 is not None
    assert len(svc.list_sla_breaches(tenant_id=tenant_id)) == 2

    # 4. Both vendors fail -> manual_desk_fallback + live tracking URL ingestion
    port.configure_vendor("vendor_a_primary", confirmed=False, elapsed_seconds=10, eta_minutes=None)
    port.configure_vendor("vendor_b_secondary", confirmed=False, elapsed_seconds=10, eta_minutes=None)
    esc4, _ = await svc.trigger_escalation(
        tenant_id=tenant_id,
        household_id=hh_id,
        patient_name="Shri Mohan Lal",
        pickup_address="Sector 22, Chandigarh",
        pickup_lat=30.73,
        pickup_lng=76.77,
        drop_address="GMCH 32",
        drop_lat=30.71,
        drop_lng=76.78,
        clinical_summary="Acute dyspnea",
        family_whatsapp_e164="+919876543213",
    )
    assert esc4.status == EscalationStatus.UNFULFILLED_FALLBACK_108
    updated = await svc.ingest_live_tracking(
        tenant_id=tenant_id,
        escalation_id=esc4.id,
        live_tracking_url="https://track.partner-c.in/manual/404",
        eta_minutes=8,
    )
    assert updated.live_tracking_url == "https://track.partner-c.in/manual/404"
    assert updated.reported_eta_minutes == 8


def test_nmc_gig_service_fee_ledger_and_hard_guards() -> None:
    tenant_id = uuid4()
    prac_id = uuid4()
    svc = FreelancerGigLedgerService()

    entry = svc.record_service_fee(
        tenant_id=tenant_id,
        practitioner_id=prac_id,
        practitioner_role=GigRole.RN,
        work_type=GigWorkType.GEOFENCED_NURSING_VISIT,
        clinical_artifact_id="VISIT-2026-001",
        clinical_artifact_type="visit_record",
        gross_fee_paise=150_000,
        requires_biowaste_proof=True,
        biowaste_proof_verified=True,
        practitioner_gstin="03AABCS1429B1Z5",
    )
    assert entry.tds_paise == 15_000
    assert entry.gst_paise == 27_000
    assert entry.net_payable_paise == 162_000
    assert entry.t0_payout_eligible is True

    # NMC Guard: Doctor referral commission / fee-splitting rejected!
    with pytest.raises(NmcComplianceViolationError):
        svc.record_service_fee(
            tenant_id=tenant_id,
            practitioner_id=prac_id,
            practitioner_role=GigRole.DOCTOR,
            work_type=GigWorkType.REFERRAL_COMMISSION,
            clinical_artifact_id="REF-99",
            clinical_artifact_type="referral_note",
            gross_fee_paise=50_000,
        )

    # Artifact Guard: Empty clinical artifact ID rejected
    with pytest.raises(ClinicalArtifactRequiredError):
        svc.record_service_fee(
            tenant_id=tenant_id,
            practitioner_id=prac_id,
            practitioner_role=GigRole.DOCTOR,
            work_type=GigWorkType.TELE_CONSULT,
            clinical_artifact_id="   ",
            clinical_artifact_type="tele_consult_note",
            gross_fee_paise=80_000,
        )

    # Bio-waste Guard: Missing bio-waste proof when required rejected
    with pytest.raises(ClinicalArtifactRequiredError):
        svc.record_service_fee(
            tenant_id=tenant_id,
            practitioner_id=prac_id,
            practitioner_role=GigRole.RN,
            work_type=GigWorkType.GEOFENCED_NURSING_VISIT,
            clinical_artifact_id="VISIT-2026-002",
            clinical_artifact_type="visit_record",
            gross_fee_paise=120_000,
            requires_biowaste_proof=True,
            biowaste_proof_verified=False,
        )


def test_b2b_partner_attribution_and_day7_retention_gate() -> None:
    tenant_id = uuid4()
    hh_id = uuid4()
    svc = B2BPartnerAttributionLedgerService()

    # 1. Doctor clinical order -> strictly analytics-only, zero payout, NMC error if payout evaluated
    doc_rec = svc.record_attribution(
        tenant_id=tenant_id,
        channel=AttributionChannel.DOCTOR_CLINICAL_ORDER,
        partner_org_name="Dr. Verma Clinic",
        partner_gstin=None,
        household_id=hh_id,
        month1_collected_paise=499_900,
    )
    assert doc_rec.payout_eligible is False
    assert doc_rec.payout_paise == 0
    assert doc_rec.status == PartnerPayoutStatus.ANALYTICS_ONLY
    with pytest.raises(NmcComplianceViolationError):
        svc.evaluate_and_release_payout(
            tenant_id=tenant_id,
            attribution_id=doc_rec.id,
            paid_retention_days=10,
            customer_subscription_active=True,
        )

    # 2. B2B Hospital Discharge Desk without valid 15-char GSTIN -> rejected
    with pytest.raises(PartnerGstinRequiredError):
        svc.record_attribution(
            tenant_id=tenant_id,
            channel=AttributionChannel.HOSPITAL_DISCHARGE_DESK,
            partner_org_name="Fortis Mohali",
            partner_gstin="INVALID",
            household_id=hh_id,
            month1_collected_paise=499_900,
        )

    # 3. Valid B2B Transport Partner Agency -> held until Day-7 retention
    b2b = svc.record_attribution(
        tenant_id=tenant_id,
        channel=AttributionChannel.TRANSPORT_AGENCY_PARTNER,
        partner_org_name="Tricity MedTransport Pvt Ltd",
        partner_gstin="03AABCT1234F1Z9",
        household_id=hh_id,
        month1_collected_paise=500_000,
    )
    assert b2b.status == PartnerPayoutStatus.PENDING_DAY7_RETENTION
    assert b2b.payout_paise == 35_000  # 7% (700 bp)

    # Day 6 -> RetentionGateError!
    with pytest.raises(RetentionGateError):
        svc.evaluate_and_release_payout(
            tenant_id=tenant_id,
            attribution_id=b2b.id,
            paid_retention_days=6,
            customer_subscription_active=True,
        )

    # Day 7 -> released!
    day7 = svc.evaluate_and_release_payout(
        tenant_id=tenant_id,
        attribution_id=b2b.id,
        paid_retention_days=7,
        customer_subscription_active=True,
    )
    assert day7.status == PartnerPayoutStatus.RELEASED

    # Early churn -> forfeited + RetentionGateError
    b2b2 = svc.record_attribution(
        tenant_id=tenant_id,
        channel=AttributionChannel.HOSPITAL_DISCHARGE_DESK,
        partner_org_name="Max Mohali",
        partner_gstin="03AABCM5678F1Z2",
        household_id=uuid4(),
        month1_collected_paise=329_900,
    )
    with pytest.raises(RetentionGateError):
        svc.evaluate_and_release_payout(
            tenant_id=tenant_id,
            attribution_id=b2b2.id,
            paid_retention_days=3,
            customer_subscription_active=False,
        )


def test_zero_float_or_decimal_in_billing_module_ast() -> None:
    billing_dir = Path(__file__).resolve().parents[1] / "app" / "modules" / "billing"
    for py_file in billing_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id in {"float", "Decimal"}:
                raise AssertionError(f"Forbidden numeric type {node.id} in {py_file.name}")
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                raise AssertionError(f"Forbidden float literal {node.value} in {py_file.name}")
