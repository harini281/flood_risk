"""Cached data for places and trips: place search, river cells, forecast risk,
rainfall and the discharge history per month."""

from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.authorities import US_CODES
from app.config import settings
from app.data_sources.openmeteo import OpenMeteoBusyError, OpenMeteoError, fetch_discharge_history, fetch_weather
from app.services.cache import cached
from app.services.risk_service import compute_risk
from app.services.river_candidates import find_river_candidates
from app.services.series import fetch_series
from app.services.thresholds_service import get_or_compute_thresholds

GEOCODE_MAX_AGE = timedelta(days=30)
CANDIDATES_MAX_AGE = timedelta(days=7)
MAX_PLACES = 10
RISK_MAX_AGE = timedelta(hours=3)
RAIN_MAX_AGE = timedelta(hours=3)
HISTORY_MAX_AGE = timedelta(days=365)
# A month counts only with this many days of discharge.
MIN_DAYS_PER_MONTH = 20


def _cell(lat: float, lon: float) -> str:
    return f"{lat:.3f},{lon:.3f}"


async def _geocode(query: str) -> list[dict[str, Any]]:
    params = {"name": query, "count": 50, "language": "en", "format": "json"}
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
            response = await client.get(settings.geocoding_api_url, params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        error = OpenMeteoBusyError if exc.response.status_code == 429 else OpenMeteoError
        raise error(f"Place search failed: {exc.response.status_code}") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenMeteoError(f"Place search failed: {type(exc).__name__}") from exc
    places = []
    for r in data.get("results") or []:
        if r.get("latitude") is None or r.get("longitude") is None:
            continue
        places.append(
            {
                "name": r.get("name"),
                "region": r.get("admin1"),
                "subregion": r.get("admin2"),
                "country": r.get("country"),
                "country_code": r.get("country_code"),
                "lat": r["latitude"],
                "lon": r["longitude"],
            }
        )
    return places


async def search_places(db: AsyncSession, query: str) -> list[dict[str, Any]]:
    key = "geocode50:" + " ".join(query.lower().split())
    places = await cached(db, key[:300], GEOCODE_MAX_AGE, lambda: _geocode(query))
    if settings.us_only:
        places = [p for p in places if (p["country_code"] or "").upper() in US_CODES]
    return places[:MAX_PLACES]


async def river_candidates(db: AsyncSession, lat: float, lon: float) -> dict[str, Any]:
    return await cached(db, f"candidates:{_cell(lat, lon)}", CANDIDATES_MAX_AGE, lambda: find_river_candidates(lat, lon))


async def cell_risk(db: AsyncSession, river_lat: float, river_lon: float) -> dict[str, Any]:
    """The 7 day forecast risk for a river cell, at most 3 hours old."""
    return await cached(
        db, f"risk:{_cell(river_lat, river_lon)}", RISK_MAX_AGE, lambda: compute_risk(db, river_lat, river_lon)
    )


async def cell_series(db: AsyncSession, river_lat: float, river_lon: float) -> dict[str, Any]:
    """Past and forecast rain and river flow for a river cell, at most 3 hours old."""
    return await cached(
        db, f"series:{_cell(river_lat, river_lon)}", RISK_MAX_AGE, lambda: fetch_series(river_lat, river_lon)
    )


async def _rain(lat: float, lon: float) -> dict[str, float | None]:
    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        data = await fetch_weather(client, lat, lon, 7)
    daily = data["daily"]
    return dict(zip(daily.get("time", []), daily.get("precipitation_sum", [])))


async def rainfall(db: AsyncSession, lat: float, lon: float) -> dict[str, float | None]:
    """Forecast rainfall in mm per local date, for the next 7 days."""
    return await cached(db, f"rain:{lat:.2f},{lon:.2f}", RAIN_MAX_AGE, lambda: _rain(round(lat, 2), round(lon, 2)))


def monthly_maxima(dates: list[str], values: list[float | None]) -> dict[str, float]:
    """Highest daily discharge per month ("YYYY-MM"), for months with enough days."""
    by_month: dict[str, list[float]] = {}
    for d, v in zip(dates, values):
        if v is not None and v == v:  # skip None and NaN
            by_month.setdefault(d[:7], []).append(float(v))
    return {m: max(vs) for m, vs in by_month.items() if len(vs) >= MIN_DAYS_PER_MONTH}


async def cell_history(db: AsyncSession, river_lat: float, river_lon: float) -> dict[str, Any]:
    """Monthly discharge maxima for a river cell and its 2 year flood level."""

    async def fetch() -> dict[str, Any]:
        history = await fetch_discharge_history(river_lat, river_lon)
        return {"monthly_max": monthly_maxima(history["dates"], history["values"])}

    data = await cached(db, f"history:{_cell(river_lat, river_lon)}", HISTORY_MAX_AGE, fetch)
    row, _ = await get_or_compute_thresholds(db, river_lat, river_lon)
    return {**data, "level_2y": row.level_2y}
