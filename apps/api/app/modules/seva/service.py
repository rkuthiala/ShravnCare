"""Public SevaService facade composing 6-pillar catalog, visits, onboarding & escalations."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.modules.seva.catalog import SIX_PILLAR_CATALOG, ClinicalPillarItemDTO
from app.modules.seva.emergency_escalation import (
    EmergencyEscalationDTO,
    EmergencyEscalationService,
    SlaBreachAuditDTO,
)
from app.modules.seva.onboarding import PractitionerOnboardingService
from app.modules.seva.schemas import (
    CareHouseholdDTO,
    CarePatientDTO,
    SevaAuditSink,
)
from app.modules.seva.subscriptions import ShravanSubscriptionService
from app.modules.seva.visits import CareVisitService
from app.ports.transport_partner import (
    ExternalTransportPartnerPort,
    TransportDispatchChannel,
    TransportPartnerConfig,
)
from app.ports.whatsapp import WhatsAppProviderPort


class SevaService:
    """Unified public interface for ShravnCare Pure Home & Elderly Care Platform (ADR-009)."""

    def __init__(
        self,
        *,
        transport_port: ExternalTransportPartnerPort,
        whatsapp_port: WhatsAppProviderPort,
        primary_partner: TransportPartnerConfig | None = None,
        secondary_partner: TransportPartnerConfig | None = None,
        audit_sink: SevaAuditSink | None = None,
        otp_secret: str | None = None,
    ) -> None:
        self._audit = audit_sink
        self.onboarding = PractitionerOnboardingService(audit_sink=audit_sink)
        self.subscriptions = ShravanSubscriptionService(audit_sink=audit_sink)
        self.visits = CareVisitService(
            onboarding=self.onboarding,
            whatsapp_port=whatsapp_port,
            audit_sink=audit_sink,
            otp_secret=otp_secret,
        )
        self.emergency = EmergencyEscalationService(
            transport_port=transport_port,
            whatsapp_port=whatsapp_port,
            primary_partner=primary_partner
            or TransportPartnerConfig(
                vendor_code="red_health_tricity",
                vendor_name="RED.Health Tricity ALS Desk",
                tier="primary",
                channel=TransportDispatchChannel.REST_WEBHOOK,
                endpoint_url="https://api.redhealth.example/v1/dispatch",
                phone_e164="+9118001219102",
            ),
            secondary_partner=secondary_partner
            or TransportPartnerConfig(
                vendor_code="tricity_als_backup",
                vendor_name="Tricity Hospital-Backed ALS Backup",
                tier="secondary",
                channel=TransportDispatchChannel.WHATSAPP_PHONE_FALLBACK,
                whatsapp_e164="+919876500108",
                phone_e164="+919876500108",
            ),
        )
        self._households: dict[UUID, CareHouseholdDTO] = {}
        self._patients: dict[UUID, CarePatientDTO] = {}

    def list_six_pillar_catalog(self) -> tuple[ClinicalPillarItemDTO, ...]:
        return SIX_PILLAR_CATALOG

    def create_household(
        self,
        *,
        tenant_id: UUID,
        payer_user_id: UUID,
        payer_whatsapp_e164: str,
        address_line: str,
        city: str,
        pincode: str,
        lat: float,
        lng: float,
        primary_practitioner_id: UUID | None = None,
        backup_practitioner_id: UUID | None = None,
        household_kyc_verified: bool = True,
        household_id: UUID | None = None,
    ) -> CareHouseholdDTO:
        hid = household_id or uuid4()
        dto = CareHouseholdDTO(
            id=hid,
            tenant_id=tenant_id,
            payer_user_id=payer_user_id,
            payer_whatsapp_e164=payer_whatsapp_e164.strip(),
            whatsapp_report_opt_in=True,
            address_line=address_line.strip(),
            city=city.strip(),
            pincode=pincode.strip(),
            lat=lat,
            lng=lng,
            primary_practitioner_id=primary_practitioner_id,
            backup_practitioner_id=backup_practitioner_id,
            household_kyc_verified=household_kyc_verified,
        )
        self._households[hid] = dto
        return dto

    def get_household(self, household_id: UUID) -> CareHouseholdDTO:
        h = self._households.get(household_id)
        if h is None:
            raise KeyError(f"Care household not found: {household_id}")
        return h

    def cache_household(self, household: CareHouseholdDTO) -> None:
        self._households[household.id] = household

    def cache_patient(self, patient: CarePatientDTO) -> None:
        self._patients[patient.id] = patient

    def add_patient(
        self,
        *,
        tenant_id: UUID,
        household_id: UUID,
        full_name: str,
        phone_e164: str | None = None,
        year_of_birth: int | None = None,
        gender: str | None = None,
        aadhaar_kyc_verified: bool = True,
        dpdp_family_consent_id: UUID | None = None,
        chronic_conditions: tuple[str, ...] = (),
        allergies: tuple[str, ...] = (),
        patient_id: UUID | None = None,
    ) -> CarePatientDTO:
        _ = self.get_household(household_id)
        pid = patient_id or uuid4()
        dto = CarePatientDTO(
            id=pid,
            tenant_id=tenant_id,
            household_id=household_id,
            full_name=full_name.strip(),
            phone_e164=phone_e164,
            year_of_birth=year_of_birth,
            gender=gender,
            aadhaar_kyc_verified=aadhaar_kyc_verified,
            dpdp_family_consent_id=dpdp_family_consent_id,
            chronic_conditions=chronic_conditions,
            allergies=allergies,
        )
        self._patients[pid] = dto
        return dto

    def get_patient(self, patient_id: UUID) -> CarePatientDTO:
        pt = self._patients.get(patient_id)
        if pt is None:
            raise KeyError(f"Care patient not found: {patient_id}")
        return pt

    async def escalate_to_external_transport(
        self,
        *,
        tenant_id: UUID,
        household_id: UUID,
        patient_name: str,
        drop_address: str,
        drop_lat: float,
        drop_lng: float,
        clinical_summary: str,
        visit_id: UUID | None = None,
        now: datetime | None = None,
    ) -> tuple[EmergencyEscalationDTO, SlaBreachAuditDTO | None]:
        """Trigger hexagonal dual-vendor emergency escalation via ExternalTransportPartnerPort."""
        household = self.get_household(household_id)
        if household.tenant_id != tenant_id:
            raise KeyError(f"Care household not found: {household_id}")
        return await self.emergency.trigger_escalation(
            tenant_id=tenant_id,
            household_id=household.id,
            patient_name=patient_name,
            pickup_address=f"{household.address_line}, {household.city} {household.pincode}",
            pickup_lat=household.lat,
            pickup_lng=household.lng,
            drop_address=drop_address,
            drop_lat=drop_lat,
            drop_lng=drop_lng,
            clinical_summary=clinical_summary,
            family_whatsapp_e164=household.payer_whatsapp_e164,
            visit_id=visit_id,
            now=now or datetime.now(tz=UTC),
        )
