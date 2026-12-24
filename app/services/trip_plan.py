"""Planner trips (v2): the rivers on the route and what they look like over the trip.

Used by the trip page, the read-only share link and the trip alerts. Within the 7 day
forecast each river crossing gets a level per day; days further ahead get history only
("how often these rivers flooded in this month"), clearly labelled as not a forecast.
"""

import asyncio
import hashlib
import time
from datetime import date
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.data_sources.openmeteo import OpenMeteoBusyError, OpenMeteoError
from app.db_models import Trip, TripStop
from app.services import trip_data
from app.services.cache import cached
from app.services.ors import ATTRIBUTION, REASONS, RoutingUnavailable, road_route
from app.services.risk_service import RiverPointMismatchError
from app.services.thresholds_service import NoUsableHistoryError
from app.services.trip_outlook import HISTORY_NOTE, forecast_end, month_history
from app.services.trip_route import (
    MAX_ROUTE_KM,
    ROAD_LABEL,
    ROUTE_LABEL,
    best_day,
    day_worst,
    pick_crossings,
    resample_path,
    route_cells,
    route_length_km,
    sample_route,
    thin_path,
    travel_window,
    window_days,
    worst_day,
)

ROUTE_MAX_AGE = trip_data.CANDIDATES_MAX_AGE
BATCH = 25
MAX_CONCURRENT_BATCHES = 2
HISTORY_TITLE = "How often these rivers flooded in this month"
# Road routes are longer than the straight line between the same stops.
MAX_ROAD_KM = MAX_ROUTE_KM * 1.5
# Points kept from a road route in the cache: enough for 5 km sampling.
STORED_PATH_POINTS = 2000
# After a routing failure (timeout, rate limit) the same route waits this long before
# trying again, so a busy service is not asked again on every page view.
RETRY_AFTER_FAILURE_S = 600
_recent_failures: dict[str, tuple[float, str]] = {}


class RouteTooLongError(ValueError):
    pass


def _mean(values: list[float | None] | None) -> float | None:
    vals = [v for v in values or [] if v is not None]
    return sum(vals) / len(vals) if vals else None


async def _fetch_means(cells: list[tuple[float, float]]) -> dict[tuple[float, float], float | None]:
    """30 day mean river flow per cell, several cells per request (Open-Meteo allows lists)."""
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_BATCHES)

    async def batch(client: httpx.AsyncClient, part: list[tuple[float, float]]) -> list[float | None]:
        params = {
            "latitude": ",".join(f"{c[0]:.3f}" for c in part),
            "longitude": ",".join(f"{c[1]:.3f}" for c in part),
            "daily": "river_discharge",
            "past_days": 30,
            "forecast_days": 0,
        }
        async with semaphore:
            try:
                response = await client.get(settings.flood_api_url, params=params)
                response.raise_for_status()
                data = response.json()
            except httpx.HTTPStatusError as exc:
                error = OpenMeteoBusyError if exc.response.status_code == 429 else OpenMeteoError
                raise error(f"River flow lookup failed: {exc.response.status_code}") from exc
            except (httpx.HTTPError, ValueError) as exc:
                raise OpenMeteoError(f"River flow lookup failed: {type(exc).__name__}") from exc
        rows = data if isinstance(data, list) else [data]
        if len(rows) != len(part):
            raise OpenMeteoError("River flow lookup returned the wrong number of places")
        return [_mean((r.get("daily") or {}).get("river_discharge")) for r in rows]

    parts = [cells[i : i + BATCH] for i in range(0, len(cells), BATCH)]
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        results = await asyncio.gather(*(batch(client, p) for p in parts))
    return {cell: mean for part, means in zip(parts, results) for cell, mean in zip(part, means)}


def route_points(stops: list[TripStop]) -> list[tuple[float, float]]:
    return [(s.lat, s.lon) for s in sorted(stops, key=lambda s: (s.position, s.id))]


def _digest(points: list[tuple[float, float]]) -> str:
    return hashlib.sha256(";".join(f"{a:.3f},{b:.3f}" for a, b in points).encode()).hexdigest()


async def _road(db: AsyncSession, points: list[tuple[float, float]], mode: str | None, digest: str) -> dict[str, Any]:
    """The cached road route, or RoutingUnavailable. Failures are not cached, but the
    same route is not tried again for RETRY_AFTER_FAILURE_S."""
    key = f"road:{mode or 'car'}:{digest}"
    failed = _recent_failures.get(key)
    if failed and time.monotonic() - failed[0] < RETRY_AFTER_FAILURE_S:
        raise RoutingUnavailable(failed[1])

    async def fetch() -> dict[str, Any]:
        route = await road_route(points, mode)
        return {"path": thin_path(route["path"], STORED_PATH_POINTS), "length_km": route["length_km"], "profile": route["profile"]}

    try:
        return await cached(db, key, ROUTE_MAX_AGE, fetch)
    except RoutingUnavailable as exc:
        if exc.reason != "no_key":
            _recent_failures[key] = (time.monotonic(), exc.reason)
        raise


async def route_crossings(db: AsyncSession, points: list[tuple[float, float]], mode: str | None = None) -> dict[str, Any]:
    """The river crossings on the trip's road route, or on a straight line if routing is
    not available. Cached for a week. 'unchecked' counts crossings beyond MAX_CROSSINGS."""
    length = route_length_km(points)
    if length > MAX_ROUTE_KM:
        raise RouteTooLongError(f"Routes can be at most {MAX_ROUTE_KM:.0f} km for now.")
    digest = _digest(points)
    try:
        road = await _road(db, points, mode, digest)
    except RoutingUnavailable as exc:
        road, reason = None, exc.reason
    if road is not None:
        if road["length_km"] > MAX_ROAD_KM:
            raise RouteTooLongError(f"Routes can be at most {MAX_ROAD_KM:.0f} km by road for now.")
        path = [(p[0], p[1]) for p in road["path"]]
        samples = resample_path(path)
        key = f"route2:road:{road['profile']}:{digest}"
        info = {
            "source": "road",
            "label": ROAD_LABEL,
            "note": None,
            "attribution": ATTRIBUTION,
            "profile": road["profile"],
            "path": thin_path(path),
        }
        route_km = road["length_km"]
    else:
        samples = sample_route(points)
        key = f"route2:line:{digest}"
        info = {
            "source": "straight",
            "label": ROUTE_LABEL,
            "note": REASONS.get(reason, REASONS["failed"]),
            "attribution": None,
            "profile": None,
            "path": [list(p) for p in points],
        }
        route_km = round(length, 1)

    async def fetch() -> dict[str, Any]:
        cells = route_cells(samples)
        means = await _fetch_means(cells)
        every = pick_crossings(samples, means, None)
        kept = pick_crossings(samples, means)
        return {"cells_checked": len(cells), "crossings": kept, "unchecked": len(every) - len(kept)}

    data = await cached(db, key, ROUTE_MAX_AGE, fetch)
    return {**data, **info, "length_km": route_km}


def _crossing_name(km: float, stop_names: list[str]) -> str:
    return f"River at km {km:g} from {stop_names[0]}" if stop_names else f"River at km {km:g}"


def _error_text(exc: Exception) -> str:
    if isinstance(exc, NoUsableHistoryError):
        return "Too little history to judge flood levels for this river."
    if isinstance(exc, RiverPointMismatchError):
        return "The forecast and flood levels disagree on this river cell."
    return "The forecast service did not answer. Try again in a minute."


async def plan_outlook(db: AsyncSession, trip: Trip, stops: list[TripStop], today: date) -> dict[str, Any]:
    """Everything the trip page shows, without any account details."""
    points = route_points(stops)
    names = [s.name for s in sorted(stops, key=lambda s: (s.position, s.id))]
    start, end = travel_window(trip.start_date, trip.end_date, trip.regular, today)
    days = [d for d in window_days(start, end)] if start <= end else []
    last_forecast = forecast_end(today)
    forecast = [d.isoformat() for d in days if d <= last_forecast]
    later = [d for d in days if d > last_forecast]
    later_months = sorted({d.month for d in later}, key=lambda m: [d.month for d in later].index(m))

    out: dict[str, Any] = {
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "forecast_days": forecast,
        "days_beyond_forecast": len(later),
        "route": None,
        "crossings": [],
        "error": None,
    }
    try:
        route = await route_crossings(db, points, trip.travel_mode)
    except RouteTooLongError as exc:
        out["error"] = str(exc)
        return out
    except OpenMeteoError as exc:
        out["error"] = _error_text(exc)
        return out
    out["route"] = {
        "label": route["label"],
        "source": route["source"],
        "note": route["note"],
        "attribution": route["attribution"],
        "length_km": route["length_km"],
        "points": route["path"],
    }

    crossings = []
    # One crossing at a time: they share the database session, and the cache keeps it cheap.
    for c in route["crossings"]:
        item = {
            **c,
            "name": _crossing_name(c["km"], names),
            "days": {},
            "history": None,
            "error": None,
        }
        try:
            if forecast:
                risk = await trip_data.cell_risk(db, c["river_lat"], c["river_lon"])
                by_date = {d["date"]: d["level"] for d in risk["days"]}
                item["days"] = {d: by_date.get(d) for d in forecast}
                item["flood_levels"] = risk.get("flood_levels")
            if later_months:
                hist = await trip_data.cell_history(db, c["river_lat"], c["river_lon"])
                item["history"] = [month_history(hist["monthly_max"], hist["level_2y"], m) for m in later_months]
        except (OpenMeteoError, NoUsableHistoryError, RiverPointMismatchError) as exc:
            item["error"] = _error_text(exc)
        crossings.append(item)
    out["crossings"] = crossings

    levels = {d: day_worst(crossings, d) for d in forecast}
    unchecked = int(route.get("unchecked", 0))
    failed = sum(1 for c in crossings if c["error"] or (forecast and any(c["days"].get(d) is None for d in forecast)))
    complete = unchecked == 0 and failed == 0
    worst = worst_day(levels)
    out["day_levels"] = levels
    out["unchecked_count"] = unchecked
    out["failed_count"] = failed
    out["complete"] = complete
    # Never an overall Low while some river is unchecked or failed: it could be the one
    # that is high. A higher level found among the checked rivers still shows.
    out["worst"] = worst if complete or (worst and worst["level"] != "Low") else None
    out["best_day"] = best_day(levels) if len(forecast) > 1 and complete else None
    out["history_title"] = HISTORY_TITLE if later_months else None
    out["history_note"] = HISTORY_NOTE if later_months else None
    return out
