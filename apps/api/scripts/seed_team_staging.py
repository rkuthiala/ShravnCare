"""Idempotent Team QA Staging Seed Script for ShravnCare Tricity Staging.

HARD FAIL-CLOSED GUARD: Refuses to run when APP_ENV == "production".
Run once inside Render Shell after deploying the staging Blueprint:
    python scripts/seed_team_staging.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_DNS, UUID, uuid5

# Ensure `apps/api` is on sys.path when invoked as `python scripts/seed_team_staging.py`
_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.database import (  # noqa: E402
    create_engine_from_settings,
    create_session_factory,
    set_platform_bypass,
    set_tenant_context,
)
from app.modules.billing.partner_ledger import AttributionChannel, PartnerPayoutStatus  # noqa: E402
from app.modules.core.beneficiaries import InstitutionPricingMode  # noqa: E402
from app.modules.core.repo import CoreRepo  # noqa: E402
from app.modules.core.schemas import TenantDTO, TenantKind, TenantStatus  # noqa: E402
from app.modules.identity.repo import IdentityRepo  # noqa: E402
from app.modules.seva.career_ladder import AccreditationBody, SopModuleCode  # noqa: E402
from app.modules.seva.home_audit import (  # noqa: E402
    HazardSeverity,
    HomeAuditHazardInput,
    HssatDomain,
    issue_nri_report_token,
)
from app.modules.seva.phase2_repo import SevaPhase2Repo  # noqa: E402
from app.modules.seva.phase2_service import (  # noqa: E402
    SevaPhase2Service,
)
from app.modules.seva.repo import SevaRepo  # noqa: E402
from app.modules.seva.retrofit import RetrofitPackCode  # noqa: E402
from app.modules.seva.schemas import (  # noqa: E402
    CareHouseholdDTO,
    CarePatientDTO,
    CarePractitionerDTO,
    SevaAvailabilityMode,
    SevaPoliceStage,
    SevaSkillLevel,
    ShravanCycle,
    ShravanSubscriptionDTO,
    ShravanTier,
)
from app.settings import Settings, get_settings  # noqa: E402


class ProductionSeedBlockedError(RuntimeError):
    """Raised whenever the staging seed script is invoked against production."""


def _sid(label: str) -> UUID:
    return uuid5(NAMESPACE_DNS, f"staging.shravncare.in/{label}")


TENANT_ID = _sid("tenant/tricity-staging")
ADMIN_USER_ID = _sid("user/master-admin")
OPS_USER_ID = _sid("user/care-ops")
FINANCE_USER_ID = _sid("user/finance-reviewer")
NURSE_USER_ID = _sid("user/nurse-practitioner")
FAMILY_USER_ID = _sid("user/nri-family")
PRACTITIONER_ID = _sid("practitioner/priya-sharma")
HOUSEHOLD_ID = _sid("household/kapoor-sec18")
PATIENT_ID = _sid("patient/kamla-kapoor")
SUBSCRIPTION_ID = _sid("subscription/kapoor-gold")
TRAINING_PARTNER_ID = _sid("partner/hssc-chandigarh")
AUDIT_ID = _sid("audit/kapoor-home-safety")
RETROFIT_ID = _sid("retrofit/kapoor-bathroom-pack")
ATTRIBUTION_ID = _sid("attribution/max-mohali-day9")
ESCALATION_ID = _sid("escalation/kapoor-als-sample")


@dataclass(frozen=True, slots=True)
class SeedAccount:
    user_id: UUID
    phone: str
    email: str
    name: str
    roles: tuple[str, ...]


STAGING_ACCOUNTS: tuple[SeedAccount, ...] = (
    SeedAccount(
        user_id=ADMIN_USER_ID,
        phone="+919900000001",
        email="admin.staging@shravncare.in",
        name="Rohit Admin (Staging)",
        roles=("master_admin",),
    ),
    SeedAccount(
        user_id=OPS_USER_ID,
        phone="+919900000002",
        email="ops.staging@shravncare.in",
        name="Meera Ops Coordinator (Staging)",
        roles=("care_coordinator", "dispatcher"),
    ),
    SeedAccount(
        user_id=FINANCE_USER_ID,
        phone="+919900000003",
        email="finance.staging@shravncare.in",
        name="Arjun Finance Reviewer (Staging)",
        roles=("platform_finance",),
    ),
    SeedAccount(
        user_id=NURSE_USER_ID,
        phone="+919900000004",
        email="nurse.staging@shravncare.in",
        name="Priya Sharma RN (Staging)",
        roles=("clinician",),
    ),
    SeedAccount(
        user_id=FAMILY_USER_ID,
        phone="+919900000005",
        email="family.staging@shravncare.in",
        name="Vikram Kapoor NRI Family (Staging)",
        roles=("customer",),
    ),
)


def assert_not_production(app_env: str) -> None:
    """Fail closed if APP_ENV is production (case-insensitive)."""
    if app_env.strip().lower() == "production":
        raise ProductionSeedBlockedError(
            "REFUSED: seed_team_staging.py cannot run when APP_ENV=production."
        )


async def _upsert_user_role(
    session: AsyncSession, *, user_id: UUID, tenant_id: UUID, role: str
) -> None:
    await set_platform_bypass(session, True)
    await session.execute(
        text(
            """
            INSERT INTO user_roles (user_id, tenant_id, role)
            VALUES (:uid, :tid, CAST(:role AS user_role))
            ON CONFLICT DO NOTHING
            """
        ),
        {"uid": str(user_id), "tid": str(tenant_id), "role": role},
    )


async def seed_database(session: AsyncSession, settings: Settings) -> dict[str, str]:
    """Idempotently populate Tricity QA staging records in PostgreSQL 16."""
    assert_not_production(settings.app_env)
    now = datetime.now(tz=UTC)

    core_repo = CoreRepo()
    id_repo = IdentityRepo()
    seva_repo = SevaRepo()
    p2_repo = SevaPhase2Repo()

    # 1. Tricity Staging Tenant
    await core_repo.upsert_tenant(
        session,
        tenant=TenantDTO(
            id=TENANT_ID,
            kind=TenantKind.HOSPITAL,
            name="ShravnCare Tricity Staging",
            status=TenantStatus.ACTIVE,
            region_code="IN-CH",
        ),
        pricing_mode=InstitutionPricingMode.GOVT_MANDATED_ALL,
    )

    # 2. Staging Accounts across all roles
    for acct in STAGING_ACCOUNTS:
        await id_repo.upsert_user(
            session,
            user_id=acct.user_id,
            phone=acct.phone,
            email=acct.email,
            name=acct.name,
            email_verified=True,
        )
        for role in acct.roles:
            await _upsert_user_role(
                session, user_id=acct.user_id, tenant_id=TENANT_ID, role=role
            )

    # 3. Nurse Practitioner with 1 active cert + 1 expiring cert (<= 14 days)
    await seva_repo.upsert_practitioner(
        session,
        prac=CarePractitionerDTO(
            id=PRACTITIONER_ID,
            tenant_id=TENANT_ID,
            user_id=NURSE_USER_ID,
            skill_level=SevaSkillLevel.L2_GNM_BSC,
            council_reg_number="PNRC-STG-2026-01",
            years_experience=6,
            employment_type="private_hospital",
            govt_employee_ban_attested=True,
            police_stage=SevaPoliceStage.STAGE1_DIGITAL_VERIFIED,
            completed_visits_count=18,
            home_lat=30.7333,
            home_lng=76.7794,
            work_lat=30.7046,
            work_lng=76.7179,
            commute_corridor_radius_m=8000,
            shift_end_buffer_min=30,
            gender="female",
            night_rapid_response_eligible=False,
            availability_mode=SevaAvailabilityMode.SCHEDULED_CARE,
            indemnity_policy_active=True,
            allergy_kit_issued=True,
            active=True,
        ),
    )

    # 4. NRI / Family Household, Patient & Gold Subscription
    await seva_repo.upsert_household(
        session,
        hh=CareHouseholdDTO(
            id=HOUSEHOLD_ID,
            tenant_id=TENANT_ID,
            payer_user_id=FAMILY_USER_ID,
            payer_whatsapp_e164="+919900000005",
            address_line="House 42, Sector 18-B",
            city="Chandigarh",
            pincode="160018",
            lat=30.7412,
            lng=76.7834,
        ),
    )
    await seva_repo.upsert_patient(
        session,
        patient=CarePatientDTO(
            id=PATIENT_ID,
            tenant_id=TENANT_ID,
            household_id=HOUSEHOLD_ID,
            full_name="Smt. Kamla Kapoor",
            phone_e164="+919900000006",
            chronic_conditions=("hypertension", "post_tkr_mobility"),
            allergies=("penicillin",),
            preferred_gender="female",
        ),
    )
    await seva_repo.upsert_subscription(
        session,
        sub=ShravanSubscriptionDTO(
            id=SUBSCRIPTION_ID,
            tenant_id=TENANT_ID,
            household_id=HOUSEHOLD_ID,
            tier=ShravanTier.GOLD,
            is_couple=False,
            billing_cycle=ShravanCycle.MONTHLY,
            billed_amount_paise=329900,
            billed_amount_display="₹3,299",
            remaining_visits=4,
            status="active",
        ),
    )

    # 5. Phase 2: Training Partner, Certifications (1 active + 1 expiring), Home Audit & Retrofit
    p2_svc = SevaPhase2Service(jwt_secret=settings.jwt_secret)
    await set_tenant_context(session, TENANT_ID)
    existing_tp = (
        await session.execute(
            text("SELECT id FROM training_partners WHERE id = :id"),
            {"id": str(TRAINING_PARTNER_ID)},
        )
    ).scalar_one_or_none()
    if existing_tp is None:
        tp = p2_svc.register_training_partner(
            tenant_id=TENANT_ID,
            partner_name="HSSC Chandigarh Geriatric Academy",
            accreditation_body=AccreditationBody.HSSC,
            accreditation_code="HSSC-CHD-2026",
            city="Chandigarh",
        )
        # Override deterministic ID via direct insert for idempotency
        await session.execute(
            text(
                """
                INSERT INTO training_partners (
                    id, tenant_id, partner_name, accreditation_body,
                    accreditation_code, city, active
                ) VALUES (:id, :tid, :name, :body, :code, :city, TRUE)
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {
                "id": str(TRAINING_PARTNER_ID),
                "tid": str(TENANT_ID),
                "name": tp.partner_name,
                "body": tp.accreditation_body.value,
                "code": tp.accreditation_code,
                "city": tp.city,
            },
        )

    for cert_id, mod_code, cert_num, days_left in (
        (_sid("cert/wound-active"), SopModuleCode.WOUND_CARE.value, "HSSC-WC-2026-01", 300),
        (_sid("cert/dementia-expiring"), SopModuleCode.DEMENTIA_CARE.value, "HSSC-DC-2026-02", 14),
    ):
        await session.execute(
            text(
                """
                INSERT INTO caregiver_certifications (
                    id, tenant_id, practitioner_id, training_partner_id,
                    module_code, certificate_number, issued_at, expires_at, verified
                ) VALUES (:id, :tid, :pid, :tpid, :mod, :cnum, :iss, :exp, TRUE)
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {
                "id": str(cert_id),
                "tid": str(TENANT_ID),
                "pid": str(PRACTITIONER_ID),
                "tpid": str(TRAINING_PARTNER_ID),
                "mod": mod_code,
                "cnum": cert_num,
                "iss": now - timedelta(days=350),
                "exp": now + timedelta(days=days_left),
            },
        )

    existing_audit = (
        await session.execute(
            text("SELECT id FROM home_safety_audits WHERE id = :id"),
            {"id": str(AUDIT_ID)},
        )
    ).scalar_one_or_none()
    if existing_audit is None:
        audit_dto = p2_svc.create_home_audit(
            tenant_id=TENANT_ID,
            household_id=HOUSEHOLD_ID,
            patient_id=PATIENT_ID,
            auditor_user_id=OPS_USER_ID,
            steadi_answers={
                "fallen_past_year": True,
                "use_cane_or_walker": True,
                "sometimes_unsteady": True,
                "steady_self_on_furniture": True,
                "worried_about_falling": True,
                "push_with_hands_to_stand": False,
                "trouble_stepping_onto_curb": False,
                "rush_to_toilet": False,
                "lost_feeling_in_feet": False,
                "medicine_makes_lightheaded": False,
                "medicine_for_sleep_or_mood": False,
                "often_feel_sad_or_depressed": False,
            },
            hazards=(
                HomeAuditHazardInput(
                    domain=HssatDomain.BATHROOM,
                    room_label="Master Bathroom",
                    severity=HazardSeverity.RED,
                    hazard_code="WET_MARBLE_NO_GRAB_BAR",
                    summary="Wet marble floor near shower with no solid-wall grab bar",
                    recommended_fix="Install Grade-304 SS grab bar + anti-skid nano coating",
                    estimated_cost_paise=450000,
                    requires_wall_anchor=True,
                ),
                HomeAuditHazardInput(
                    domain=HssatDomain.BEDROOM,
                    room_label="Ground-Floor Bedroom",
                    severity=HazardSeverity.AMBER,
                    hazard_code="DIM_NIGHT_PATH",
                    summary="Unlit corridor between bed and bathroom at night",
                    recommended_fix="Install motion-activated warm night path lights",
                    estimated_cost_paise=220000,
                    requires_wall_anchor=False,
                ),
            ),
        )
        # Re-bind deterministic AUDIT_ID for idempotency
        from dataclasses import replace

        seeded_hazards = tuple(replace(h, audit_id=AUDIT_ID) for h in audit_dto.hazards)
        seeded_audit = replace(audit_dto, id=AUDIT_ID, hazards=seeded_hazards)
        await p2_repo.insert_home_audit(session, audit=seeded_audit)

        retrofit_dto = p2_svc.create_retrofit_quote(
            tenant_id=TENANT_ID,
            audit_id=audit_dto.id,
            pack_code=RetrofitPackCode.BATHROOM_FALL_PROOF,
        )
        seeded_retrofit = replace(retrofit_dto, id=RETROFIT_ID, audit_id=AUDIT_ID)
        await p2_repo.upsert_retrofit_order(session, order=seeded_retrofit)

    # 6. Sample B2B Partner Attribution (Day-9 ready for 1-click Bulk Release)
    await session.execute(
        text(
            """
            INSERT INTO b2b_partner_attributions (
                id, tenant_id, channel, partner_org_name, partner_gstin,
                household_id, month1_collected_paise, payout_eligible,
                payout_paise, paid_retention_days, status, created_at
            ) VALUES (
                :id, :tid, :ch, :org, :gstin,
                :hid, 329900, TRUE,
                23093, 9, :st, :cat
            )
            ON CONFLICT (id) DO NOTHING
            """
        ),
        {
            "id": str(ATTRIBUTION_ID),
            "tid": str(TENANT_ID),
            "ch": AttributionChannel.HOSPITAL_DISCHARGE_DESK.value,
            "org": "Max Mohali Discharge Desk (Staging)",
            "gstin": "03AABCM1234F1Z5",
            "hid": str(HOUSEHOLD_ID),
            "st": PartnerPayoutStatus.PENDING_DAY7_RETENTION.value,
            "cat": now - timedelta(days=9),
        },
    )

    # 7. Sample Emergency Escalation
    await session.execute(
        text(
            """
            INSERT INTO emergency_escalations (
                id, tenant_id, household_id, patient_name,
                routing_mode, status, assigned_vendor_code,
                reported_eta_minutes, failover_triggered, family_notified,
                live_tracking_url, vendor_booking_ref, created_at
            ) VALUES (
                :id, :tid, :hid, 'Smt. Kamla Kapoor',
                'daytime_clinical_desk', 'dispatched_primary', 'red_health_tricity',
                9, FALSE, TRUE,
                'https://staging.shravncare.in/track/sample-als-01',
                'RED-STG-001', :cat
            )
            ON CONFLICT (id) DO NOTHING
            """
        ),
        {
            "id": str(ESCALATION_ID),
            "tid": str(TENANT_ID),
            "hid": str(HOUSEHOLD_ID),
            "cat": now,
        },
    )

    await session.commit()

    share_token, expires_at = issue_nri_report_token(
        audit_id=AUDIT_ID,
        tenant_id=TENANT_ID,
        household_id=HOUSEHOLD_ID,
        secret=settings.jwt_secret,
        ttl_seconds=7 * 86400,
        now=now,
    )
    return {
        "tenant_id": str(TENANT_ID),
        "tenant_name": "ShravnCare Tricity Staging",
        "audit_id": str(AUDIT_ID),
        "retrofit_id": str(RETROFIT_ID),
        "report_path": f"/report/{share_token}",
        "report_expires_at": expires_at.isoformat(),
    }


async def run_seed(settings: Settings | None = None) -> dict[str, str]:
    """Entrypoint: enforces production guard, connects to PG16, and seeds idempotently."""
    cfg = settings or get_settings()
    assert_not_production(cfg.app_env)
    engine = create_engine_from_settings(cfg)
    factory = create_session_factory(engine)
    try:
        async with factory() as session:
            return await seed_database(session, cfg)
    finally:
        await engine.dispose()


def main() -> None:
    summary = asyncio.run(run_seed())
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
