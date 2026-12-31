"""Geo-routing and distance estimation hexagonal port (ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class GeoPoint:
    lat: float
    lng: float


@dataclass(frozen=True, slots=True)
class RouteEstimate:
    distance_meters: int
    duration_seconds: int
    provider: str


@runtime_checkable
class GeoRoutingPort(Protocol):
    async def estimate_route(self, origin: GeoPoint, destination: GeoPoint) -> RouteEstimate: ...
