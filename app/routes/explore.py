"""Explore any point on Earth: its river cells, forecast, rain and flow, on demand.

Nothing here is saved as a location. Answers come from the shared cache: river cells
for a week, and each cell's risk and series for 3 hours, so many visitors looking at the
same river cause one set of Open-Meteo calls. Each visitor is rate limited, and when
Open-Meteo itself is busy (429) the answer is a friendly 503 asking to try again in a
minute, never a raw error.
"""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.authorities import authority_line, country_hint_for
from app.data_sources.openmeteo import OpenMeteoBusyError, OpenMeteoError
from app.db import get_session
from app.db_models import utcnow
from app.ratelimit import RateLimit
from app.routes.public import Cell, FloodLevels, ForecastDay, Series, StripDay
from app.services import trip_data
from app.services.risk_service import RiverPointMismatchError
from app.services.river_candidates import match_candidate, small_stream_hint
from app.services.thresholds_service import NoUsableHistoryError

# A new point can cost a dozen Open-Meteo calls, so each visitor gets a few a minute.
explore_rate_limit = RateLimit(limit=8, window=60.0)
search_rate_limit = RateLimit(limit=20, window=60.0)

router = APIRouter(prefix="/public", tags=["explore"])

BUSY = "The forecast service is busy right now. Please try again in a minute."


class SmallStream(BaseModel):
    message: str
    larger: Cell | None


class Explore(BaseModel):
    requested_latitude: float
    requested_longitude: float
    river_latitude: float  # the 5 km river cell followed
    river_longitude: float
    candidates: list[Cell]
    small_stream: SmallStream | None  # the gentle hint, with a larger river to switch to
    warning: str | None  # a much larger river (10 times) is next to the nearest cell
    highest_level: str | None
    highest_level_date: str | None
    computed_at: datetime  # when this answer was put together (parts may be cached)
    flood_levels: FloodLevels
    days: list[ForecastDay]
    strip: list[StripDay]
    series: Series | None
    authority_line: str | None  # names the official warning service, where we know it


class Place(BaseModel):
    name: str | None
    region: str | None
    subregion: str | None
    country: str | None
    country_code: str | None
    lat: float
    lon: float


def _busy() -> HTTPException:
    return HTTPException(status_code=503, detail=BUSY, headers={"Retry-After": "60"})


@router.get("/places/search", response_model=list[Place], dependencies=[Depends(search_rate_limit)])
async def search(q: str = Query(min_length=2, max_length=100), db: AsyncSession = Depends(get_session)) -> list[dict]:
    """Places by name, with region and country so people pick the right one."""
    try:
        return await trip_data.search_places(db, q.strip())
    except OpenMeteoBusyError as exc:
        raise _busy() from exc
    except OpenMeteoError as exc:
        raise HTTPException(status_code=502, detail="Place search did not answer. Try again in a minute.") from exc


@router.get("/explore", response_model=Explore, dependencies=[Depends(explore_rate_limit)])
async def explore(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    river_lat: float | None = Query(default=None, ge=-90, le=90),
    river_lon: float | None = Query(default=None, ge=-180, le=180),
    db: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """The forecast for any point. Follows the nearest river cell unless river_lat and
    river_lon pick another of its nearby cells."""
    try:
        found = await trip_data.river_candidates(db, lat, lon)
        candidates = found["candidates"]
        if not candidates:
            raise HTTPException(status_code=404, detail="There is no river data near this point. Try a point on or near a river.")
        if (river_lat is None) != (river_lon is None):
            raise HTTPException(status_code=422, detail="Give both river_lat and river_lon, or neither.")
        if river_lat is not None:
            chosen = match_candidate(candidates, river_lat, river_lon)
            if chosen is None:
                raise HTTPException(status_code=422, detail="That river cell is not one of this point's nearby cells.")
        else:
            chosen = next((c for c in candidates if c["is_nearest"]), candidates[0])
        cell = (chosen["river_lat"], chosen["river_lon"])
        risk = await trip_data.cell_risk(db, *cell)
        try:
            series = await trip_data.cell_series(db, *cell)
        except OpenMeteoBusyError:
            series = None  # the forecast is still worth showing without the chart's past
    except OpenMeteoBusyError as exc:
        raise _busy() from exc
    except NoUsableHistoryError as exc:
        raise HTTPException(
            status_code=404, detail="This river cell has no flow history to set flood levels. Try a larger river nearby."
        ) from exc
    except (OpenMeteoError, RiverPointMismatchError) as exc:
        raise HTTPException(status_code=502, detail="The forecast service did not answer. Try again in a minute.") from exc

    highest = risk.get("highest") or {}
    return {
        "requested_latitude": lat,
        "requested_longitude": lon,
        "river_latitude": cell[0],
        "river_longitude": cell[1],
        "candidates": candidates,
        "small_stream": small_stream_hint(candidates, *cell),
        "warning": found.get("warning"),
        "highest_level": highest.get("level"),
        "highest_level_date": highest.get("date"),
        "computed_at": utcnow(),
        "flood_levels": risk["flood_levels"],
        "days": risk["days"],
        "strip": [{"date": d["date"], "level": d["level"]} for d in risk["days"]],
        "series": series,
        "authority_line": authority_line([country_hint_for(lat, lon)]),
    }
