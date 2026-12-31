"""3-Zone Commute Matching (Near Home, ±1.5 km Corridor, Near Hospital) & shift buffer."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from app.modules.seva.onboarding import is_night_ist
from app.modules.seva.schemas import (
    SKILL_RANK,
    CarePractitionerDTO,
    SevaSkillLevel,
)

HOME_HOSPITAL_RADIUS_M = 3000.0


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    r = 6_371_000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def point_to_segment_meters(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> float:
    """Approximate perpendicular distance in meters from point P to commute segment A-B."""
    dx = bx - ax
    dy = by - ay
    if dx == 0.0 and dy == 0.0:
        return haversine_meters(px, py, ax, ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    proj_lat = ax + t * dx
    proj_lng = ay + t * dy
    return haversine_meters(px, py, proj_lat, proj_lng)


@dataclass(frozen=True, slots=True)
class MatchedPractitioner:
    practitioner_id: UUID
    zone: str  # "near_home" | "commute_corridor" | "near_hospital"
    distance_meters: int


def is_within_shift_buffer(
    *,
    shift_ended_at: datetime | None,
    slot_start: datetime,
    buffer_minutes: int = 45,
) -> bool:
    """Return True if slot_start respects the mandatory >=45 min post-shift buffer."""
    if shift_ended_at is None:
        return True
    return slot_start >= shift_ended_at + timedelta(minutes=max(45, buffer_minutes))


def match_practitioners_3zone(
    *,
    practitioners: tuple[CarePractitionerDTO, ...],
    household_lat: float,
    household_lng: float,
    min_skill_level: SevaSkillLevel,
    slot_start: datetime,
    shift_end_by_practitioner: dict[UUID, datetime] | None = None,
) -> tuple[MatchedPractitioner, ...]:
    """Match active, skill-qualified practitioners across the 3 commute zones."""
    matches: list[MatchedPractitioner] = []
    shift_ends = shift_end_by_practitioner or {}

    for p in practitioners:
        if not p.active:
            continue
        if p.gender == "female" and is_night_ist(slot_start):
            continue
        if SKILL_RANK[p.skill_level] < SKILL_RANK[min_skill_level]:
            continue
        if not is_within_shift_buffer(
            shift_ended_at=shift_ends.get(p.id),
            slot_start=slot_start,
            buffer_minutes=p.shift_end_buffer_min,
        ):
            continue

        best_zone: str | None = None
        best_dist: float | None = None

        if p.home_lat is not None and p.home_lng is not None:
            d_home = haversine_meters(household_lat, household_lng, p.home_lat, p.home_lng)
            if d_home <= HOME_HOSPITAL_RADIUS_M:
                best_zone, best_dist = "near_home", d_home

        if p.work_lat is not None and p.work_lng is not None:
            d_work = haversine_meters(household_lat, household_lng, p.work_lat, p.work_lng)
            if d_work <= HOME_HOSPITAL_RADIUS_M and (best_dist is None or d_work < best_dist):
                best_zone, best_dist = "near_hospital", d_work

        if (
            p.home_lat is not None
            and p.home_lng is not None
            and p.work_lat is not None
            and p.work_lng is not None
        ):
            d_corr = point_to_segment_meters(
                household_lat, household_lng, p.home_lat, p.home_lng, p.work_lat, p.work_lng
            )
            if d_corr <= float(p.commute_corridor_radius_m) and (
                best_dist is None or d_corr < best_dist
            ):
                best_zone, best_dist = "commute_corridor", d_corr

        if best_zone is not None and best_dist is not None:
            matches.append(
                MatchedPractitioner(
                    practitioner_id=p.id,
                    zone=best_zone,
                    distance_meters=int(best_dist),
                )
            )

    matches.sort(key=lambda m: m.distance_meters)
    return tuple(matches)
