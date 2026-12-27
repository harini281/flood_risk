"""Past US floods, day by day, from the river model's own record (GloFAS reanalysis).

Built from Open-Meteo the first time someone opens a replay, then kept in the cache. The
river cell is chosen like a showcase river's: of the 9 cells around the gauge, the one that
carries the most water. The crest dates and heights are the National Weather Service's; every
flow, rain amount and level is worked out from the model, whatever it shows.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.data_sources.openmeteo import OpenMeteoBusyError, OpenMeteoError, fetch_discharge_history
from app.risk.levels import ELEVATED, HIGH, LOW, SEVERE
from app.services import trip_data
from app.services.cache import cached
from app.services.thresholds_service import get_or_compute_thresholds

KEEP = timedelta(days=365)  # the past does not change


@dataclass(frozen=True)
class PastFlood:
    id: str
    name: str
    river: str
    place: str
    lat: float
    lon: float
    start: date
    end: date
    crest: date
    crest_ft: float
    crest_source: str


FLOODS: tuple[PastFlood, ...] = (
    PastFlood("memphis-2011", "Mississippi flood, spring 2011", "Mississippi", "Memphis, Tennessee", 35.15, -90.07,
              date(2011, 4, 10), date(2011, 6, 10), date(2011, 5, 10), 48.03, "https://water.noaa.gov/gauges/MEMT1"),
    PastFlood("wilkes-barre-2011", "Tropical Storm Lee, September 2011", "Susquehanna", "Wilkes-Barre, Pennsylvania", 41.251, -75.881,
              date(2011, 8, 25), date(2011, 9, 25), date(2011, 9, 9), 42.66,
              "https://www.weather.gov/media/marfc/Top20/MSU/WilkesBarre.pdf"),
)


def flood_by_id(flood_id: str) -> PastFlood | None:
    return next((f for f in FLOODS if f.id == flood_id), None)


def level_for(flow: float | None, level_2y: float, level_5y: float, level_20y: float) -> str | None:
    """One value a day: the highest flood level it passes (the backtest's rule)."""
    if flow is None:
        return None
    return SEVERE if flow > level_20y else HIGH if flow > level_5y else ELEVATED if flow > level_2y else LOW


async def _rain(flood: PastFlood) -> dict[str, float | None]:
    params = {"latitude": flood.lat, "longitude": flood.lon, "daily": "precipitation_sum", "timezone": "auto",
              "start_date": flood.start.isoformat(), "end_date": flood.end.isoformat()}
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
            response = await client.get(settings.weather_archive_url, params=params)
            response.raise_for_status()
            daily = response.json()["daily"]
    except httpx.HTTPStatusError as exc:
        error = OpenMeteoBusyError if exc.response.status_code == 429 else OpenMeteoError
        raise error(f"Past rain failed: {exc.response.status_code}") from exc
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise OpenMeteoError(f"Past rain failed: {type(exc).__name__}") from exc
    return dict(zip(daily["time"], daily["precipitation_sum"], strict=False))


async def _build(db: AsyncSession, flood: PastFlood) -> dict[str, Any]:
    candidates = (await trip_data.river_candidates(db, flood.lat, flood.lon))["candidates"]
    if not candidates:
        raise OpenMeteoError("no river cell near the gauge")
    cell = candidates[0]  # sorted by flow, most water first
    levels, _ = await get_or_compute_thresholds(db, cell["river_lat"], cell["river_lon"])
    l2, l5, l20, years = levels.level_2y, levels.level_5y, levels.level_20y, levels.years_used
    history = await fetch_discharge_history(cell["river_lat"], cell["river_lon"])
    flows = dict(zip(history["dates"], history["values"], strict=False))
    rain = await _rain(flood)
    days = []
    for i in range((flood.end - flood.start).days + 1):
        day = (flood.start + timedelta(days=i)).isoformat()
        flow = flows.get(day)
        days.append({
            "date": day,
            "discharge": None if flow is None else round(flow, 1),
            "pct_2y": None if flow is None else round(flow / l2 * 100, 1),
            "level": level_for(flow, l2, l5, l20),
            "rain_mm": rain.get(day),
        })
    return {
        "id": flood.id, "label": "REPLAY: historical model data", "name": flood.name, "river": flood.river,
        "place": flood.place, "cell": {"lat": cell["river_lat"], "lon": cell["river_lon"]},
        "flood_levels": {"level_2y": round(l2, 1), "level_5y": round(l5, 1), "level_20y": round(l20, 1)},
        "years_used": years, "known_flood_periods": [[flood.crest.isoformat(), flood.crest.isoformat()]],
        "crest": {"date": flood.crest.isoformat(), "feet": flood.crest_ft, "source": flood.crest_source},
        "source": "GloFAS river model record and Open-Meteo past rain. Model estimates, not gauge readings and not the forecasts issued then.",
        "days": days,
    }


async def replay(db: AsyncSession, flood: PastFlood) -> dict[str, Any]:
    return await cached(db, f"replay:{flood.id}", KEEP, lambda: _build(db, flood))


def catalogue() -> list[dict[str, str]]:
    return [{"id": f.id, "name": f.name, "river": f.river, "place": f.place} for f in FLOODS]
