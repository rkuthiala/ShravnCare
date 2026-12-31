"""Multi-branch Hospital Chain Org Group hierarchy & cross-branch rollup (Layer 3 P2).

Strictly respects ADR-001: core never imports booking/fleet/seva directly; read metrics
are supplied via typed callables wired in app/main.py.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, slots=True)
class OrgGroupDTO:
    id: UUID
    name: str
    code: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class BranchMetricsSnapshot:
    tenant_id: UUID
    total_bookings: int
    completed_bookings: int
    active_sanitization_holds: int
    seva_enrollments: int


@dataclass(frozen=True, slots=True)
class OrgGroupRollupDTO:
    org_group_id: UUID
    org_group_name: str
    branch_count: int
    total_bookings: int
    completed_bookings: int
    sla_compliance_pct: int
    active_sanitization_holds: int
    seva_enrollments: int
    branches: tuple[BranchMetricsSnapshot, ...]


class OrgGroupService:
    """Manages multi-branch hospital chain groups and aggregates branch KPIs."""

    def __init__(
        self,
        *,
        branch_metrics_provider: Callable[[UUID], BranchMetricsSnapshot] | None = None,
    ) -> None:
        self._groups: dict[UUID, OrgGroupDTO] = {}
        self._branch_to_group: dict[UUID, UUID] = {}
        self._provider = branch_metrics_provider

    def create_group(self, *, name: str, code: str) -> OrgGroupDTO:
        clean_name = name.strip()
        clean_code = code.strip().lower()
        if len(clean_name) < 2 or len(clean_code) < 2:
            raise ValueError("Group name and code must be at least 2 characters")
        if any(g.code == clean_code for g in self._groups.values()):
            raise ValueError(f"Org group code already exists: {clean_code}")
        dto = OrgGroupDTO(
            id=uuid4(),
            name=clean_name,
            code=clean_code,
            created_at=datetime.now(tz=UTC),
        )
        self._groups[dto.id] = dto
        return dto

    def get_group(self, group_id: UUID) -> OrgGroupDTO:
        grp = self._groups.get(group_id)
        if grp is None:
            raise KeyError(f"Org group not found: {group_id}")
        return grp

    def attach_branch(self, *, group_id: UUID, tenant_id: UUID) -> None:
        self.get_group(group_id)
        self._branch_to_group[tenant_id] = group_id

    def list_branch_ids(self, group_id: UUID) -> tuple[UUID, ...]:
        self.get_group(group_id)
        return tuple(tid for tid, gid in self._branch_to_group.items() if gid == group_id)

    def compute_rollup(self, group_id: UUID) -> OrgGroupRollupDTO:
        grp = self.get_group(group_id)
        branch_ids = self.list_branch_ids(group_id)
        snapshots: list[BranchMetricsSnapshot] = []
        for tid in branch_ids:
            if self._provider is not None:
                snapshots.append(self._provider(tid))
            else:
                snapshots.append(
                    BranchMetricsSnapshot(
                        tenant_id=tid,
                        total_bookings=0,
                        completed_bookings=0,
                        active_sanitization_holds=0,
                        seva_enrollments=0,
                    )
                )

        total_b = sum(s.total_bookings for s in snapshots)
        comp_b = sum(s.completed_bookings for s in snapshots)
        holds = sum(s.active_sanitization_holds for s in snapshots)
        seva_enr = sum(s.seva_enrollments for s in snapshots)
        sla_pct = (comp_b * 100 // total_b) if total_b > 0 else 100

        return OrgGroupRollupDTO(
            org_group_id=grp.id,
            org_group_name=grp.name,
            branch_count=len(snapshots),
            total_bookings=total_b,
            completed_bookings=comp_b,
            sla_compliance_pct=sla_pct,
            active_sanitization_holds=holds,
            seva_enrollments=seva_enr,
            branches=tuple(snapshots),
        )
