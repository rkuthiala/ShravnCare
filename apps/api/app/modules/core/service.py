"""Core tenancy, onboarding applications, vertical entitlements, and trial overrides."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.modules.core.schemas import (
    ApplicantKind,
    ApplicationStatus,
    AuditSink,
    CoreModuleStatus,
    OnboardingApplicationDTO,
    TenantDTO,
    TenantKind,
    TenantStatus,
    VerticalEntitlementDTO,
)

_VALID_VERTICAL_CODES = frozenset({"vahan", "seva", "doot", "homecare"})
_VALID_APP_TRANSITIONS: dict[ApplicationStatus, frozenset[ApplicationStatus]] = {
    ApplicationStatus.DRAFT: frozenset({ApplicationStatus.SUBMITTED}),
    ApplicationStatus.SUBMITTED: frozenset(
        {
            ApplicationStatus.UNDER_REVIEW,
            ApplicationStatus.CLARIFICATION_REQUESTED,
            ApplicationStatus.APPROVED,
            ApplicationStatus.REJECTED,
        }
    ),
    ApplicationStatus.UNDER_REVIEW: frozenset(
        {
            ApplicationStatus.CLARIFICATION_REQUESTED,
            ApplicationStatus.APPROVED,
            ApplicationStatus.REJECTED,
        }
    ),
    ApplicationStatus.CLARIFICATION_REQUESTED: frozenset({ApplicationStatus.SUBMITTED}),
    ApplicationStatus.APPROVED: frozenset(),
    ApplicationStatus.REJECTED: frozenset(),
}


class CoreService:
    """Manages tenants, onboarding workflow, vertical entitlements, and trial overrides."""

    def __init__(self, audit_sink: AuditSink | None = None) -> None:
        self._audit = audit_sink
        self._tenants: dict[UUID, TenantDTO] = {}
        self._entitlements: dict[tuple[UUID, str], VerticalEntitlementDTO] = {}
        self._applications: dict[UUID, OnboardingApplicationDTO] = {}

    def get_status(self) -> CoreModuleStatus:
        return CoreModuleStatus(module="core", implemented=True)

    def create_tenant(
        self,
        *,
        name: str,
        kind: TenantKind,
        region_code: str,
        actor_user_id: UUID,
        actor_role: str = "master_admin",
        tenant_id: UUID | None = None,
    ) -> TenantDTO:
        if not name.strip():
            raise ValueError("Tenant name must not be empty")
        tenant = TenantDTO(
            id=tenant_id or uuid4(),
            kind=kind,
            name=name.strip(),
            status=TenantStatus.ACTIVE if kind == TenantKind.PLATFORM else TenantStatus.PENDING,
            region_code=region_code.strip().lower(),
        )
        self._tenants[tenant.id] = tenant
        # Default 'vahan' vertical entitlement (ADR-006)
        self._entitlements[(tenant.id, "vahan")] = VerticalEntitlementDTO(
            tenant_id=tenant.id,
            vertical_code="vahan",
            is_enabled=True,
            updated_by=actor_user_id,
            updated_at=datetime.now(tz=UTC),
        )
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant.id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="tenant.created",
                resource_type="tenant",
                resource_id=tenant.id,
                metadata={"kind": kind.value, "region_code": tenant.region_code},
            )
        return tenant

    def get_tenant(self, tenant_id: UUID) -> TenantDTO:
        if tenant_id not in self._tenants:
            raise KeyError(f"Tenant not found: {tenant_id}")
        return self._tenants[tenant_id]

    def set_vertical_entitlement(
        self,
        *,
        tenant_id: UUID,
        vertical_code: str,
        is_enabled: bool,
        actor_user_id: UUID,
        actor_role: str = "master_admin",
    ) -> VerticalEntitlementDTO:
        self.get_tenant(tenant_id)
        code = vertical_code.strip().lower()
        if code not in _VALID_VERTICAL_CODES:
            raise ValueError(f"Invalid vertical_code: {vertical_code}")
        dto = VerticalEntitlementDTO(
            tenant_id=tenant_id,
            vertical_code=code,
            is_enabled=is_enabled,
            updated_by=actor_user_id,
            updated_at=datetime.now(tz=UTC),
        )
        self._entitlements[(tenant_id, code)] = dto
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="tenant.vertical_entitlement_updated",
                resource_type="tenant_vertical_entitlement",
                resource_id=tenant_id,
                metadata={"vertical_code": code, "is_enabled": is_enabled},
            )
        return dto

    def is_vertical_enabled(self, tenant_id: UUID, vertical_code: str) -> bool:
        ent = self._entitlements.get((tenant_id, vertical_code.strip().lower()))
        return ent.is_enabled if ent is not None else False

    def set_trial_days_override(
        self,
        *,
        tenant_id: UUID,
        trial_days_override: int | None,
        actor_user_id: UUID,
        actor_role: str = "master_admin",
    ) -> TenantDTO:
        if trial_days_override is not None and trial_days_override < 0:
            raise ValueError("trial_days_override must be >= 0 or None")
        tenant = self.get_tenant(tenant_id)
        previous = tenant.trial_days_override
        updated = replace(tenant, trial_days_override=trial_days_override)
        self._tenants[tenant_id] = updated
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="tenant.trial_days_override_updated",
                resource_type="tenant",
                resource_id=tenant_id,
                metadata={
                    "previous_override": previous,
                    "new_override": trial_days_override,
                },
            )
        return updated

    def submit_application(
        self,
        *,
        applicant_kind: ApplicantKind,
        declared_fleet_size: int,
        tenant_id: UUID | None = None,
    ) -> OnboardingApplicationDTO:
        if declared_fleet_size < 1:
            raise ValueError("declared_fleet_size must be >= 1")
        app_dto = OnboardingApplicationDTO(
            id=uuid4(),
            applicant_kind=applicant_kind,
            tenant_id=tenant_id,
            declared_fleet_size=declared_fleet_size,
            status=ApplicationStatus.SUBMITTED,
        )
        self._applications[app_dto.id] = app_dto
        return app_dto

    def review_application(
        self,
        *,
        application_id: UUID,
        decision: ApplicationStatus,
        reviewer_user_id: UUID,
        actor_role: str = "platform_approvals",
        clarification_note: str | None = None,
    ) -> OnboardingApplicationDTO:
        if application_id not in self._applications:
            raise KeyError(f"Application not found: {application_id}")
        current = self._applications[application_id]
        if decision not in _VALID_APP_TRANSITIONS[current.status]:
            raise ValueError(f"Invalid transition {current.status.value} -> {decision.value}")
        decided_at = (
            datetime.now(tz=UTC)
            if decision in (ApplicationStatus.APPROVED, ApplicationStatus.REJECTED)
            else None
        )
        updated = replace(
            current,
            status=decision,
            clarification_note=clarification_note,
            decided_at=decided_at,
        )
        self._applications[application_id] = updated
        if decision == ApplicationStatus.APPROVED and current.tenant_id in self._tenants:
            t = self._tenants[current.tenant_id]
            self._tenants[t.id] = replace(t, status=TenantStatus.ACTIVE)
        if self._audit is not None:
            self._audit.record_audit(
                tenant_id=current.tenant_id,
                actor_user_id=reviewer_user_id,
                actor_role=actor_role,
                action=f"application.{decision.value}",
                resource_type="onboarding_application",
                resource_id=application_id,
                metadata={"note": clarification_note},
            )
        return updated
