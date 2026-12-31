"""PostgreSQL 16 AsyncSession repository for AarogyaSeva & ShravnCare (ADR-008, FORCE RLS)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import set_tenant_context
from app.modules.billing.schemas import format_inr
from app.modules.seva.schemas import (
    CareHouseholdDTO,
    CarePatientDTO,
    CarePractitionerDTO,
    CareVisitDTO,
    CareVisitStatus,
    SevaAvailabilityMode,
    SevaPoliceStage,
    SevaSkillLevel,
    ShravanCycle,
    ShravanSubscriptionDTO,
    ShravanTier,
)


class SevaRepo:
    """Parameterized async Postgres repository enforcing tenant RLS on all seva tables."""

    async def upsert_practitioner(
        self, session: AsyncSession, *, prac: CarePractitionerDTO
    ) -> CarePractitionerDTO:
        await set_tenant_context(session, prac.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO care_practitioners (
                    id, tenant_id, user_id, vertical_code, skill_level,
                    council_reg_number, years_experience, employment_type,
                    govt_employee_ban_attested, police_stage, completed_visits_count,
                    home_lat, home_lng, work_lat, work_lng,
                    commute_corridor_radius_m, shift_end_buffer_min, gender,
                    night_rapid_response_eligible, availability_mode,
                    indemnity_policy_active, allergy_kit_issued, active
                ) VALUES (
                    :id, :tid, :uid, 'seva', CAST(:skill AS seva_skill_level_enum),
                    :reg, :exp, :emp,
                    :ban, CAST(:pstage AS seva_police_stage_enum), :cvc,
                    :hlat, :hlng, :wlat, :wlng,
                    :rad, :buf, :gender,
                    :night, CAST(:avail AS seva_availability_enum),
                    :indem, :akit, :active
                )
                ON CONFLICT (id) DO UPDATE SET
                    police_stage = EXCLUDED.police_stage,
                    completed_visits_count = EXCLUDED.completed_visits_count,
                    availability_mode = EXCLUDED.availability_mode,
                    indemnity_policy_active = EXCLUDED.indemnity_policy_active,
                    allergy_kit_issued = EXCLUDED.allergy_kit_issued,
                    night_rapid_response_eligible = EXCLUDED.night_rapid_response_eligible,
                    active = EXCLUDED.active
                """
            ),
            {
                "id": str(prac.id),
                "tid": str(prac.tenant_id),
                "uid": str(prac.user_id),
                "skill": prac.skill_level.value,
                "reg": prac.council_reg_number,
                "exp": prac.years_experience,
                "emp": prac.employment_type,
                "ban": prac.govt_employee_ban_attested,
                "pstage": prac.police_stage.value,
                "cvc": prac.completed_visits_count,
                "hlat": prac.home_lat,
                "hlng": prac.home_lng,
                "wlat": prac.work_lat,
                "wlng": prac.work_lng,
                "rad": prac.commute_corridor_radius_m,
                "buf": prac.shift_end_buffer_min,
                "gender": prac.gender,
                "night": prac.night_rapid_response_eligible,
                "avail": prac.availability_mode.value,
                "indem": prac.indemnity_policy_active,
                "akit": prac.allergy_kit_issued,
                "active": prac.active,
            },
        )
        return prac

    async def get_practitioner(
        self, session: AsyncSession, *, tenant_id: UUID, practitioner_id: UUID
    ) -> CarePractitionerDTO | None:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                """
                SELECT id, tenant_id, user_id, skill_level::text AS skill_level,
                       council_reg_number, years_experience, employment_type,
                       govt_employee_ban_attested, police_stage::text AS police_stage,
                       completed_visits_count, home_lat, home_lng, work_lat, work_lng,
                       commute_corridor_radius_m, shift_end_buffer_min, gender,
                       night_rapid_response_eligible, availability_mode::text AS availability_mode,
                       indemnity_policy_active, allergy_kit_issued, active
                FROM care_practitioners
                WHERE id = :pid AND tenant_id = :tid
                """
            ),
            {"pid": str(practitioner_id), "tid": str(tenant_id)},
        )
        r = res.mappings().first()
        if r is None:
            return None
        return CarePractitionerDTO(
            id=UUID(str(r["id"])),
            tenant_id=UUID(str(r["tenant_id"])),
            user_id=UUID(str(r["user_id"])),
            skill_level=SevaSkillLevel(str(r["skill_level"])),
            council_reg_number=str(r["council_reg_number"]),
            years_experience=int(r["years_experience"]),
            employment_type=str(r["employment_type"]),
            govt_employee_ban_attested=bool(r["govt_employee_ban_attested"]),
            police_stage=SevaPoliceStage(str(r["police_stage"])),
            completed_visits_count=int(r["completed_visits_count"]),
            home_lat=float(r["home_lat"]) if r["home_lat"] is not None else None,
            home_lng=float(r["home_lng"]) if r["home_lng"] is not None else None,
            work_lat=float(r["work_lat"]) if r["work_lat"] is not None else None,
            work_lng=float(r["work_lng"]) if r["work_lng"] is not None else None,
            commute_corridor_radius_m=int(r["commute_corridor_radius_m"]),
            shift_end_buffer_min=int(r["shift_end_buffer_min"]),
            gender=str(r["gender"]),
            night_rapid_response_eligible=bool(r["night_rapid_response_eligible"]),
            availability_mode=SevaAvailabilityMode(str(r["availability_mode"])),
            indemnity_policy_active=bool(r["indemnity_policy_active"]),
            allergy_kit_issued=bool(r["allergy_kit_issued"]),
            active=bool(r["active"]),
        )

    async def upsert_household(
        self, session: AsyncSession, *, h: CareHouseholdDTO
    ) -> CareHouseholdDTO:
        await set_tenant_context(session, h.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO care_households (
                    id, tenant_id, payer_user_id, payer_whatsapp_e164,
                    whatsapp_report_opt_in, address_line, city, pincode, lat, lng,
                    primary_practitioner_id, backup_practitioner_id, household_kyc_verified
                ) VALUES (
                    :id, :tid, :puid, :wa,
                    :optin, :addr, :city, :pin, :lat, :lng,
                    :ppid, :bpid, :kyc
                )
                ON CONFLICT (id) DO UPDATE SET
                    primary_practitioner_id = EXCLUDED.primary_practitioner_id,
                    backup_practitioner_id = EXCLUDED.backup_practitioner_id,
                    household_kyc_verified = EXCLUDED.household_kyc_verified
                """
            ),
            {
                "id": str(h.id),
                "tid": str(h.tenant_id),
                "puid": str(h.payer_user_id),
                "wa": h.payer_whatsapp_e164,
                "optin": h.whatsapp_report_opt_in,
                "addr": h.address_line,
                "city": h.city,
                "pin": h.pincode,
                "lat": h.lat,
                "lng": h.lng,
                "ppid": str(h.primary_practitioner_id) if h.primary_practitioner_id else None,
                "bpid": str(h.backup_practitioner_id) if h.backup_practitioner_id else None,
                "kyc": h.household_kyc_verified,
            },
        )
        return h

    async def get_household(
        self, session: AsyncSession, *, tenant_id: UUID, household_id: UUID
    ) -> CareHouseholdDTO | None:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                """
                SELECT id, tenant_id, payer_user_id, payer_whatsapp_e164,
                       whatsapp_report_opt_in, address_line, city, pincode, lat, lng,
                       primary_practitioner_id, backup_practitioner_id, household_kyc_verified
                FROM care_households
                WHERE id = :hid AND tenant_id = :tid
                """
            ),
            {"hid": str(household_id), "tid": str(tenant_id)},
        )
        r = res.mappings().first()
        if r is None:
            return None
        return CareHouseholdDTO(
            id=UUID(str(r["id"])),
            tenant_id=UUID(str(r["tenant_id"])),
            payer_user_id=UUID(str(r["payer_user_id"])),
            payer_whatsapp_e164=str(r["payer_whatsapp_e164"]),
            whatsapp_report_opt_in=bool(r["whatsapp_report_opt_in"]),
            address_line=str(r["address_line"]),
            city=str(r["city"]),
            pincode=str(r["pincode"]),
            lat=float(r["lat"]),
            lng=float(r["lng"]),
            primary_practitioner_id=(
                UUID(str(r["primary_practitioner_id"])) if r["primary_practitioner_id"] else None
            ),
            backup_practitioner_id=(
                UUID(str(r["backup_practitioner_id"])) if r["backup_practitioner_id"] else None
            ),
            household_kyc_verified=bool(r["household_kyc_verified"]),
        )

    async def upsert_patient(self, session: AsyncSession, *, pt: CarePatientDTO) -> CarePatientDTO:
        await set_tenant_context(session, pt.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO care_patients (
                    id, tenant_id, household_id, full_name, phone_e164,
                    year_of_birth, gender, aadhaar_kyc_verified,
                    dpdp_family_consent_id, chronic_conditions, allergies
                ) VALUES (
                    :id, :tid, :hid, :name, :phone,
                    :yob, :gender, :kyc,
                    :consent_id, CAST(:cond AS jsonb), CAST(:alg AS jsonb)
                )
                ON CONFLICT (id) DO NOTHING
                """
            ),
            {
                "id": str(pt.id),
                "tid": str(pt.tenant_id),
                "hid": str(pt.household_id),
                "name": pt.full_name,
                "phone": pt.phone_e164,
                "yob": pt.year_of_birth,
                "gender": pt.gender,
                "kyc": pt.aadhaar_kyc_verified,
                "consent_id": str(pt.dpdp_family_consent_id) if pt.dpdp_family_consent_id else None,
                "cond": json.dumps(list(pt.chronic_conditions)),
                "alg": json.dumps(list(pt.allergies)),
            },
        )
        return pt

    async def get_patient(
        self, session: AsyncSession, *, tenant_id: UUID, patient_id: UUID
    ) -> CarePatientDTO | None:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                """
                SELECT id, tenant_id, household_id, full_name, phone_e164,
                       year_of_birth, gender, aadhaar_kyc_verified,
                       dpdp_family_consent_id, chronic_conditions, allergies
                FROM care_patients
                WHERE id = :pid AND tenant_id = :tid
                """
            ),
            {"pid": str(patient_id), "tid": str(tenant_id)},
        )
        r = res.mappings().first()
        if r is None:
            return None
        cond_raw = r["chronic_conditions"]
        alg_raw = r["allergies"]
        conds = tuple(str(x) for x in cond_raw) if isinstance(cond_raw, list) else ()
        algs = tuple(str(x) for x in alg_raw) if isinstance(alg_raw, list) else ()
        return CarePatientDTO(
            id=UUID(str(r["id"])),
            tenant_id=UUID(str(r["tenant_id"])),
            household_id=UUID(str(r["household_id"])),
            full_name=str(r["full_name"]),
            phone_e164=str(r["phone_e164"]) if r["phone_e164"] else None,
            year_of_birth=int(r["year_of_birth"]) if r["year_of_birth"] is not None else None,
            gender=str(r["gender"]) if r["gender"] else None,
            aadhaar_kyc_verified=bool(r["aadhaar_kyc_verified"]),
            dpdp_family_consent_id=(
                UUID(str(r["dpdp_family_consent_id"])) if r["dpdp_family_consent_id"] else None
            ),
            chronic_conditions=conds,
            allergies=algs,
        )

    async def insert_subscription(
        self, session: AsyncSession, *, sub: ShravanSubscriptionDTO
    ) -> ShravanSubscriptionDTO:
        await set_tenant_context(session, sub.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO shravan_subscriptions (
                    id, tenant_id, household_id, tier, is_couple, billing_cycle,
                    base_monthly_paise, discount_bp, visit1_credit_paise, billed_amount_paise,
                    remaining_visits, remaining_lab_credits, remaining_ecg_credits,
                    remaining_mbbs_reviews, status, current_period_start, current_period_end
                ) VALUES (
                    :id, :tid, :hid, CAST(:tier AS shravan_tier_enum), :couple,
                    CAST(:cycle AS shravan_cycle_enum),
                    :base_p, :disc_bp, :v1c, :billed_p,
                    :rv, :rl, :re, :rm, :status, :pstart, :pend
                )
                """
            ),
            {
                "id": str(sub.id),
                "tid": str(sub.tenant_id),
                "hid": str(sub.household_id),
                "tier": sub.tier.value,
                "couple": sub.is_couple,
                "cycle": sub.billing_cycle.value,
                "base_p": sub.base_monthly_paise,
                "disc_bp": sub.discount_bp,
                "v1c": sub.visit1_credit_paise,
                "billed_p": sub.billed_amount_paise,
                "rv": sub.remaining_visits,
                "rl": sub.remaining_lab_credits,
                "re": sub.remaining_ecg_credits,
                "rm": sub.remaining_mbbs_reviews,
                "status": sub.status,
                "pstart": sub.current_period_start,
                "pend": sub.current_period_end,
            },
        )
        return sub

    async def get_subscription(
        self, session: AsyncSession, *, tenant_id: UUID, subscription_id: UUID
    ) -> ShravanSubscriptionDTO | None:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                """
                SELECT id, tenant_id, household_id, tier::text AS tier, is_couple,
                       billing_cycle::text AS billing_cycle, base_monthly_paise, discount_bp,
                       visit1_credit_paise, billed_amount_paise, remaining_visits,
                       remaining_lab_credits, remaining_ecg_credits, remaining_mbbs_reviews,
                       status, current_period_start, current_period_end
                FROM shravan_subscriptions
                WHERE id = :sid AND tenant_id = :tid
                """
            ),
            {"sid": str(subscription_id), "tid": str(tenant_id)},
        )
        r = res.mappings().first()
        if r is None:
            return None
        billed_p = int(r["billed_amount_paise"])
        return ShravanSubscriptionDTO(
            id=UUID(str(r["id"])),
            tenant_id=UUID(str(r["tenant_id"])),
            household_id=UUID(str(r["household_id"])),
            tier=ShravanTier(str(r["tier"])),
            is_couple=bool(r["is_couple"]),
            billing_cycle=ShravanCycle(str(r["billing_cycle"])),
            base_monthly_paise=int(r["base_monthly_paise"]),
            discount_bp=int(r["discount_bp"]),
            visit1_credit_paise=int(r["visit1_credit_paise"]),
            billed_amount_paise=billed_p,
            billed_amount_display=format_inr(billed_p),
            remaining_visits=int(r["remaining_visits"]),
            remaining_lab_credits=int(r["remaining_lab_credits"]),
            remaining_ecg_credits=int(r["remaining_ecg_credits"]),
            remaining_mbbs_reviews=int(r["remaining_mbbs_reviews"]),
            status=str(r["status"]),
            current_period_start=r["current_period_start"] or datetime.now(tz=UTC),
            current_period_end=r["current_period_end"] or datetime.now(tz=UTC),
        )

    async def upsert_visit(
        self,
        session: AsyncSession,
        *,
        v: CareVisitDTO,
        patient_otp_hash: str | None = None,
    ) -> CareVisitDTO:
        await set_tenant_context(session, v.tenant_id)
        await session.execute(
            text(
                """
                INSERT INTO care_visits (
                    id, tenant_id, household_id, patient_id, subscription_id, service_code,
                    assigned_practitioner_id, backup_practitioner_id,
                    flipped_to_backup, backup_bonus_paise,
                    slot_start, slot_end, status, rx_doc_key,
                    patient_otp_hash, patient_otp_verified_at,
                    sterile_kit_id, safety_checkin_started_at, safety_cleared_at,
                    silent_sos_triggered_at, post_injection_wait_until,
                    vitals_json, red_flag_detected, mbbs_review_called_at,
                    escalated_trip_id, generates_biowaste, biowaste_photo_key,
                    price_paise, payout_paise, payout_eligible
                ) VALUES (
                    :id, :tid, :hid, :pid, :sid, :scode,
                    :apid, :bpid,
                    :flipped, :bonus,
                    :sstart, :send, CAST(:status AS care_visit_status_enum), :rx,
                    :otp_hash, :otp_at,
                    :skit, :scheck, :sclear,
                    :ssos, :pinj,
                    CAST(:vitals AS jsonb), :rf, :mbbs_at,
                    :etid, :gen_bw, :bw_photo,
                    :price, :payout, :pelig
                )
                ON CONFLICT (id) DO UPDATE SET
                    assigned_practitioner_id = EXCLUDED.assigned_practitioner_id,
                    flipped_to_backup = EXCLUDED.flipped_to_backup,
                    backup_bonus_paise = EXCLUDED.backup_bonus_paise,
                    status = EXCLUDED.status,
                    patient_otp_hash = COALESCE(
                        EXCLUDED.patient_otp_hash, care_visits.patient_otp_hash
                    ),
                    patient_otp_verified_at = EXCLUDED.patient_otp_verified_at,
                    sterile_kit_id = EXCLUDED.sterile_kit_id,
                    safety_checkin_started_at = EXCLUDED.safety_checkin_started_at,
                    safety_cleared_at = EXCLUDED.safety_cleared_at,
                    silent_sos_triggered_at = EXCLUDED.silent_sos_triggered_at,
                    post_injection_wait_until = EXCLUDED.post_injection_wait_until,
                    vitals_json = EXCLUDED.vitals_json,
                    red_flag_detected = EXCLUDED.red_flag_detected,
                    mbbs_review_called_at = EXCLUDED.mbbs_review_called_at,
                    escalated_trip_id = EXCLUDED.escalated_trip_id,
                    biowaste_photo_key = EXCLUDED.biowaste_photo_key,
                    payout_paise = EXCLUDED.payout_paise,
                    payout_eligible = EXCLUDED.payout_eligible
                """
            ),
            {
                "id": str(v.id),
                "tid": str(v.tenant_id),
                "hid": str(v.household_id),
                "pid": str(v.patient_id),
                "sid": str(v.subscription_id) if v.subscription_id else None,
                "scode": v.service_code,
                "apid": str(v.assigned_practitioner_id) if v.assigned_practitioner_id else None,
                "bpid": str(v.backup_practitioner_id) if v.backup_practitioner_id else None,
                "flipped": v.flipped_to_backup,
                "bonus": v.backup_bonus_paise,
                "sstart": v.slot_start,
                "send": v.slot_end,
                "status": v.status.value,
                "rx": v.rx_doc_key,
                "otp_hash": patient_otp_hash,
                "otp_at": v.patient_otp_verified_at,
                "skit": str(v.sterile_kit_id) if v.sterile_kit_id else None,
                "scheck": v.safety_checkin_started_at,
                "sclear": v.safety_cleared_at,
                "ssos": v.silent_sos_triggered_at,
                "pinj": v.post_injection_wait_until,
                "vitals": json.dumps(v.vitals_json) if v.vitals_json is not None else None,
                "rf": v.red_flag_detected,
                "mbbs_at": v.mbbs_review_called_at,
                "etid": str(v.escalated_trip_id) if v.escalated_trip_id else None,
                "gen_bw": v.generates_biowaste,
                "bw_photo": v.biowaste_photo_key,
                "price": v.price_paise,
                "payout": v.payout_paise,
                "pelig": v.payout_eligible,
            },
        )
        return v

    async def get_visit(
        self, session: AsyncSession, *, tenant_id: UUID, visit_id: UUID
    ) -> CareVisitDTO | None:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                """
                SELECT id, tenant_id, household_id, patient_id, subscription_id, service_code,
                       assigned_practitioner_id, backup_practitioner_id,
                       flipped_to_backup, backup_bonus_paise, slot_start, slot_end,
                       status::text AS status, rx_doc_key, patient_otp_verified_at,
                       sterile_kit_id, safety_checkin_started_at, safety_cleared_at,
                       silent_sos_triggered_at, post_injection_wait_until,
                       vitals_json, red_flag_detected, mbbs_review_called_at,
                       escalated_trip_id, generates_biowaste, biowaste_photo_key,
                       price_paise, payout_paise, payout_eligible
                FROM care_visits
                WHERE id = :vid AND tenant_id = :tid
                """
            ),
            {"vid": str(visit_id), "tid": str(tenant_id)},
        )
        r = res.mappings().first()
        if r is None:
            return None
        price_p = int(r["price_paise"])
        payout_p = int(r["payout_paise"])
        return CareVisitDTO(
            id=UUID(str(r["id"])),
            tenant_id=UUID(str(r["tenant_id"])),
            household_id=UUID(str(r["household_id"])),
            patient_id=UUID(str(r["patient_id"])),
            subscription_id=UUID(str(r["subscription_id"])) if r["subscription_id"] else None,
            service_code=str(r["service_code"]),
            assigned_practitioner_id=(
                UUID(str(r["assigned_practitioner_id"])) if r["assigned_practitioner_id"] else None
            ),
            backup_practitioner_id=(
                UUID(str(r["backup_practitioner_id"])) if r["backup_practitioner_id"] else None
            ),
            flipped_to_backup=bool(r["flipped_to_backup"]),
            backup_bonus_paise=int(r["backup_bonus_paise"]),
            slot_start=r["slot_start"],
            slot_end=r["slot_end"],
            status=CareVisitStatus(str(r["status"])),
            rx_doc_key=str(r["rx_doc_key"]) if r["rx_doc_key"] else None,
            patient_otp_verified_at=r["patient_otp_verified_at"],
            sterile_kit_id=UUID(str(r["sterile_kit_id"])) if r["sterile_kit_id"] else None,
            safety_checkin_started_at=r["safety_checkin_started_at"],
            safety_cleared_at=r["safety_cleared_at"],
            silent_sos_triggered_at=r["silent_sos_triggered_at"],
            post_injection_wait_until=r["post_injection_wait_until"],
            vitals_json=dict(r["vitals_json"]) if isinstance(r["vitals_json"], dict) else None,
            red_flag_detected=bool(r["red_flag_detected"]),
            mbbs_review_called_at=r["mbbs_review_called_at"],
            escalated_trip_id=UUID(str(r["escalated_trip_id"])) if r["escalated_trip_id"] else None,
            generates_biowaste=bool(r["generates_biowaste"]),
            biowaste_photo_key=str(r["biowaste_photo_key"]) if r["biowaste_photo_key"] else None,
            price_paise=price_p,
            price_display=format_inr(price_p),
            payout_paise=payout_p,
            payout_display=format_inr(payout_p),
            payout_eligible=bool(r["payout_eligible"]),
        )

    async def get_visit_otp_hash(
        self, session: AsyncSession, *, tenant_id: UUID, visit_id: UUID
    ) -> str | None:
        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text("SELECT patient_otp_hash FROM care_visits WHERE id = :vid AND tenant_id = :tid"),
            {"vid": str(visit_id), "tid": str(tenant_id)},
        )
        r = res.mappings().first()
        if r is None or not r["patient_otp_hash"]:
            return None
        return str(r["patient_otp_hash"])

    async def upsert_emergency_escalation(self, session: AsyncSession, *, esc: object) -> None:
        from app.modules.seva.emergency_escalation import EmergencyEscalationDTO

        if not isinstance(esc, EmergencyEscalationDTO):
            raise TypeError("Expected EmergencyEscalationDTO")
        await set_tenant_context(session, esc.tenant_id)
        await session.execute(
            text(
                "INSERT INTO emergency_escalations "
                "(id, tenant_id, visit_id, household_id, patient_name, routing_mode, status, "
                "primary_vendor_code, assigned_vendor_code, partner_dispatch_ref, channel_used, "
                "reported_eta_minutes, live_tracking_url, failover_triggered, sla_breach_reason, "
                "family_notified, created_at) "
                "VALUES (:id, :tid, :vid, :hid, :pname, :rmode, :st, :pvc, :avc, :ref, :ch, "
                ":eta, :url, :fo, :br, :fn, :cat) "
                "ON CONFLICT (id) DO UPDATE SET "
                "status = EXCLUDED.status, assigned_vendor_code = EXCLUDED.assigned_vendor_code, "
                "live_tracking_url = EXCLUDED.live_tracking_url, "
                "reported_eta_minutes = EXCLUDED.reported_eta_minutes"
            ),
            {
                "id": esc.id,
                "tid": esc.tenant_id,
                "vid": esc.visit_id,
                "hid": esc.household_id,
                "pname": esc.patient_name,
                "rmode": esc.routing_mode.value,
                "st": esc.status.value,
                "pvc": esc.primary_vendor_code,
                "avc": esc.assigned_vendor_code,
                "ref": esc.partner_dispatch_ref,
                "ch": esc.channel_used.value if esc.channel_used else None,
                "eta": esc.reported_eta_minutes,
                "url": esc.live_tracking_url,
                "fo": esc.failover_triggered,
                "br": esc.sla_breach_reason,
                "fn": esc.family_notified,
                "cat": esc.created_at,
            },
        )

    async def insert_sla_breach_audit(self, session: AsyncSession, *, breach: object) -> None:
        from app.modules.seva.emergency_escalation import SlaBreachAuditDTO

        if not isinstance(breach, SlaBreachAuditDTO):
            raise TypeError("Expected SlaBreachAuditDTO")
        await set_tenant_context(session, breach.tenant_id)
        await session.execute(
            text(
                "INSERT INTO sla_breach_audit_logs "
                "(id, escalation_id, tenant_id, vendor_code, breach_reason, "
                "elapsed_seconds, reported_eta_minutes, occurred_at) "
                "VALUES (:id, :eid, :tid, :vc, :br, :es, :eta, :oat)"
            ),
            {
                "id": breach.id,
                "eid": breach.escalation_id,
                "tid": breach.tenant_id,
                "vc": breach.vendor_code,
                "br": breach.breach_reason,
                "es": breach.elapsed_seconds,
                "eta": breach.reported_eta_minutes,
                "oat": breach.occurred_at,
            },
        )

    async def list_emergency_escalations(
        self, session: AsyncSession, *, tenant_id: UUID
    ) -> list[object]:
        from app.modules.seva.emergency_escalation import (
            EmergencyEscalationDTO,
            EscalationRoutingMode,
            EscalationStatus,
        )
        from app.ports.transport_partner import TransportDispatchChannel

        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                "SELECT id, tenant_id, visit_id, household_id, patient_name, routing_mode, status, "
                "primary_vendor_code, assigned_vendor_code, partner_dispatch_ref, channel_used, "
                "reported_eta_minutes, live_tracking_url, failover_triggered, sla_breach_reason, "
                "family_notified, created_at "
                "FROM emergency_escalations WHERE tenant_id = :tid "
                "ORDER BY created_at DESC LIMIT 200"
            ),
            {"tid": str(tenant_id)},
        )
        return [
            EmergencyEscalationDTO(
                id=UUID(str(r["id"])),
                tenant_id=UUID(str(r["tenant_id"])),
                visit_id=UUID(str(r["visit_id"])) if r["visit_id"] else None,
                household_id=UUID(str(r["household_id"])),
                patient_name=str(r["patient_name"]),
                routing_mode=EscalationRoutingMode(str(r["routing_mode"])),
                status=EscalationStatus(str(r["status"])),
                primary_vendor_code=str(r["primary_vendor_code"]),
                assigned_vendor_code=str(r["assigned_vendor_code"])
                if r["assigned_vendor_code"]
                else None,
                partner_dispatch_ref=str(r["partner_dispatch_ref"])
                if r["partner_dispatch_ref"]
                else None,
                channel_used=TransportDispatchChannel(str(r["channel_used"]))
                if r["channel_used"]
                else None,
                reported_eta_minutes=int(r["reported_eta_minutes"])
                if r["reported_eta_minutes"] is not None
                else None,
                live_tracking_url=str(r["live_tracking_url"]) if r["live_tracking_url"] else None,
                failover_triggered=bool(r["failover_triggered"]),
                sla_breach_reason=str(r["sla_breach_reason"]) if r["sla_breach_reason"] else None,
                emergency_helplines=("108", "112"),
                family_notified=bool(r["family_notified"]),
                created_at=r["created_at"],
            )
            for r in res.mappings().all()
        ]

    async def list_sla_breaches(self, session: AsyncSession, *, tenant_id: UUID) -> list[object]:
        from app.modules.seva.emergency_escalation import SlaBreachAuditDTO

        await set_tenant_context(session, tenant_id)
        res = await session.execute(
            text(
                "SELECT id, escalation_id, tenant_id, vendor_code, breach_reason, "
                "elapsed_seconds, reported_eta_minutes, occurred_at "
                "FROM sla_breach_audit_logs WHERE tenant_id = :tid "
                "ORDER BY occurred_at DESC LIMIT 200"
            ),
            {"tid": str(tenant_id)},
        )
        return [
            SlaBreachAuditDTO(
                id=UUID(str(r["id"])),
                escalation_id=UUID(str(r["escalation_id"])),
                tenant_id=UUID(str(r["tenant_id"])),
                vendor_code=str(r["vendor_code"]),
                breach_reason=str(r["breach_reason"]),
                elapsed_seconds=int(r["elapsed_seconds"]),
                reported_eta_minutes=int(r["reported_eta_minutes"])
                if r["reported_eta_minutes"] is not None
                else None,
                occurred_at=r["occurred_at"],
            )
            for r in res.mappings().all()
        ]
