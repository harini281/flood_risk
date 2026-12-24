"""Road routes from OpenRouteService, for finding the rivers a trip crosses.

Called only from the backend. The key is sent in the Authorization header and never
appears in errors, logs or responses. Any failure (no key, timeout, rate limit, no route)
raises RoutingUnavailable with a short reason, and the trip falls back to a straight line.
"""

import logging
from typing import Any

import httpx

from app.config import settings

log = logging.getLogger(__name__)

# The ORS profile for each travel mode. Buses and trains are routed by road: the
# nearest thing ORS offers, and close to where a bus goes.
PROFILES = {"car": "driving-car", "bus_train": "driving-car", "walking": "foot-walking", "bike": "cycling-regular"}
ATTRIBUTION = "Route © openrouteservice.org by HeiGIT | Map data © OpenStreetMap contributors"

REASONS = {
    "no_key": "Road routing is not set up.",
    "timeout": "The routing service did not answer in time.",
    "rate_limited": "The routing service is busy.",
    "no_route": "No road route was found between these places.",
    "failed": "The routing service could not give a route.",
}


class RoutingUnavailable(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def profile_for(mode: str | None) -> str:
    return PROFILES.get(mode or "car", "driving-car")


async def road_route(points: list[tuple[float, float]], mode: str | None) -> dict[str, Any]:
    """The road route through the stops: path as (lat, lon) points and its length in km."""
    key = settings.ors_api_key.get_secret_value().strip()
    if not key:
        raise RoutingUnavailable("no_key")
    profile = profile_for(mode)
    url = f"{settings.ors_api_url.rstrip('/')}/v2/directions/{profile}/geojson"
    body = {"coordinates": [[lon, lat] for lat, lon in points]}
    try:
        async with httpx.AsyncClient(timeout=settings.ors_timeout_seconds) as client:
            response = await client.post(url, json=body, headers={"Authorization": key, "Accept": "application/geo+json"})
    except httpx.TimeoutException:
        log.warning("Road routing timed out")
        raise RoutingUnavailable("timeout") from None
    except httpx.HTTPError as exc:
        log.warning("Road routing failed: %s", type(exc).__name__)
        raise RoutingUnavailable("failed") from None
    if response.status_code == 429:
        log.warning("Road routing rate limited")
        raise RoutingUnavailable("rate_limited")
    if response.status_code == 404:
        raise RoutingUnavailable("no_route")
    if response.status_code != 200:
        log.warning("Road routing failed: HTTP %s", response.status_code)
        raise RoutingUnavailable("failed")
    try:
        feature = response.json()["features"][0]
        coords = feature["geometry"]["coordinates"]
        distance_m = float(feature["properties"]["summary"]["distance"])
        path = [(float(c[1]), float(c[0])) for c in coords]
    except (ValueError, KeyError, IndexError, TypeError):
        log.warning("Road routing gave an answer we could not read")
        raise RoutingUnavailable("failed") from None
    if len(path) < 2:
        raise RoutingUnavailable("no_route")
    return {"path": path, "length_km": round(distance_m / 1000, 1), "profile": profile}
