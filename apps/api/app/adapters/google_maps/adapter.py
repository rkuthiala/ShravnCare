"""Google Maps Distance Matrix adapter implementing GeoRoutingPort (ADR-007)."""

from __future__ import annotations

import httpx

from app.ports.geo import GeoPoint, RouteEstimate


class GoogleMapsGeoAdapter:
    """Production GeoRoutingPort adapter backed by Google Maps Distance Matrix API."""

    def __init__(self, *, api_key: str, timeout_seconds: float = 5.0) -> None:
        if not api_key:
            raise ValueError("Google Maps api_key is required")
        self._api_key = api_key
        self._timeout = timeout_seconds

    async def estimate_route(self, origin: GeoPoint, destination: GeoPoint) -> RouteEstimate:
        url = "https://maps.googleapis.com/maps/api/distancematrix/json"
        params = {
            "origins": f"{origin.lat},{origin.lng}",
            "destinations": f"{destination.lat},{destination.lng}",
            "mode": "driving",
            "key": self._api_key,
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.get(url, params=params)
        except httpx.HTTPError as exc:
            # Never propagate raw httpx exception containing `?key=...` query param
            raise RuntimeError("Google Maps routing network error") from exc
        if resp.status_code != 200:
            raise RuntimeError(f"Google Maps routing HTTP status={resp.status_code}")
        data = resp.json()
        rows = data.get("rows", [])
        if data.get("status") != "OK" or not rows or not rows[0].get("elements"):
            raise RuntimeError(f"Google Maps routing error: {data.get('status')}")
        element = rows[0]["elements"][0]
        if element.get("status") != "OK":
            raise RuntimeError(f"Google Maps element error: {element.get('status')}")
        return RouteEstimate(
            distance_meters=int(element["distance"]["value"]),
            duration_seconds=int(element["duration"]["value"]),
            provider="google_maps",
        )
