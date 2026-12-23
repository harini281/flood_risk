"""Public data for the dashboard: no token, rate limited, read only from saved snapshots.

Page views never call the forecast API: every number comes from the latest risk
snapshot that the alert check saved. Only confirmed locations are shown, and the
response models below are the only fields ever returned: no subscribers, contacts,
tokens or admin data.
"""

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.db_models import Location, RiskSnapshot, utcnow
from app.alerts import prepare
from app.ratelimit import RateLimit
from app.services.continents import continent_for

STALE_AFTER = timedelta(hours=12)

# 60 requests a minute per visitor: a page needs one or two.
public_rate_limit = RateLimit(limit=60, window=60.0)

router = APIRouter(prefix="/public", tags=["public"], dependencies=[Depends(public_rate_limit)])


class Discharge(BaseModel):
    """The forecast ensemble's discharge on one day (m³/s)."""

    mean: float
    max: float
    p25: float
    p75: float


class ForecastDay(BaseModel):
    date: date
    p2: float  # share of ensemble members above the 2 year level, 0 to 1
    p5: float
    p20: float
    level: str
    closest_approach_pct: float | None  # the wettest member as % of the 2 year level
    discharge: Discharge | None


class StripDay(BaseModel):
    """One day of the 7 day risk strip."""

    date: date
    level: str


class FlowPoint(BaseModel):
    date: date
    m3s: float | None  # GloFAS model estimate, not a gauge reading


class RainDay(BaseModel):
    date: date  # a day in the place's own time zone
    mm: float | None


class RainHour(BaseModel):
    time: str  # local time at the place, YYYY-MM-DDTHH:MM (see utc_offset_seconds)
    mm: float | None


class Series(BaseModel):
    """Model estimates and forecasts for the hydrograph; none of it is measured."""

    timezone: str
    utc_offset_seconds: int
    past_discharge: list[FlowPoint]
    past_rain: list[RainDay]
    forecast_rain: list[RainDay]
    rain_last_24h_mm: float | None
    hourly_rain: list[RainHour]


class Cell(BaseModel):
    """A nearby 5 km river cell and its recent mean flow."""

    river_lat: float
    river_lon: float
    mean_discharge_m3s: float
    distance_km: float
    is_nearest: bool


class FloodLevels(BaseModel):
    level_2y: float
    level_5y: float
    level_20y: float


class PublicLocation(BaseModel):
    id: int
    name: str
    latitude: float  # the place itself
    longitude: float
    river_latitude: float  # the river grid cell its forecast is for
    river_longitude: float
    highest_level: str | None  # highest level in the 7 day forecast; None before the first check
    highest_level_date: date | None
    computed_at: datetime | None
    stale: bool  # no snapshot, or the latest is over 12 hours old
    strip: list[StripDay]  # the level on each forecast day, for the 7 day strip
    kind: str  # "pilot" or "showcase" (a well known river on the world map)
    river_name: str | None
    continent: str  # stored for showcase rivers, otherwise a rough guess from the position
    timezone: str | None  # the place's time zone, from its latest snapshot


class PublicLocationDetail(PublicLocation):
    flood_levels: FloodLevels | None
    days: list[ForecastDay]
    series: Series | None  # None for snapshots saved before series existed
    candidates: list[Cell]  # nearby river cells, for the map


# The public map shows the showcase rivers only. Other places (test and pilot places,
# places people follow on Telegram) never appear here.
PUBLIC_KIND = "showcase"


def is_stale(computed_at: datetime | None, now: datetime | None = None) -> bool:
    return computed_at is None or (now or utcnow()) - computed_at > STALE_AFTER


def _summary(loc: Location, snap: RiskSnapshot | None) -> dict:
    return {
        "id": loc.id,
        "name": " ".join(loc.name.split()),
        "latitude": loc.requested_lat,
        "longitude": loc.requested_lon,
        "river_latitude": loc.river_lat,
        "river_longitude": loc.river_lon,
        "highest_level": snap.highest_level if snap else None,
        "highest_level_date": snap.highest_level_date if snap else None,
        "computed_at": snap.computed_at if snap else None,
        "stale": is_stale(snap.computed_at if snap else None),
        "strip": [{"date": d["date"], "level": d["level"]} for d in snap.days] if snap else [],
        "kind": loc.kind,
        "river_name": loc.river_name,
        "continent": loc.continent or continent_for(loc.requested_lat, loc.requested_lon),
        "timezone": (snap.series or {}).get("timezone") if snap else None,
    }


async def _latest_snapshots(session: AsyncSession, location_ids: list[int]) -> dict[int, RiskSnapshot]:
    if not location_ids:
        return {}
    rows = (
        await session.execute(
            select(RiskSnapshot)
            .where(RiskSnapshot.location_id.in_(location_ids))
            .distinct(RiskSnapshot.location_id)
            .order_by(RiskSnapshot.location_id, RiskSnapshot.computed_at.desc(), RiskSnapshot.id.desc())
        )
    ).scalars()
    return {s.location_id: s for s in rows}


@router.get("/locations", response_model=list[PublicLocation])
async def public_locations(session: AsyncSession = Depends(get_session)) -> list[dict]:
    """The showcase rivers, with their river point and latest highest risk level."""
    locations = (
        await session.execute(
            select(Location)
            .where(Location.river_confirmed.is_(True), Location.kind == PUBLIC_KIND)
            .order_by(Location.id)
        )
    ).scalars().all()
    latest = await _latest_snapshots(session, [loc.id for loc in locations])
    return [_summary(loc, latest.get(loc.id)) for loc in locations]


@router.get("/locations/{location_id}", response_model=PublicLocationDetail)
async def public_location(location_id: int, session: AsyncSession = Depends(get_session)) -> dict:
    """The latest snapshot of one confirmed location: 7 days and its 2, 5 and 20 year levels."""
    loc = await session.get(Location, location_id)
    if loc is None or not loc.river_confirmed or loc.kind != PUBLIC_KIND:
        raise HTTPException(status_code=404, detail="Location not found")
    snap = (await _latest_snapshots(session, [loc.id])).get(loc.id)
    return {
        **_summary(loc, snap),
        "flood_levels": (
            {"level_2y": snap.level_2y, "level_5y": snap.level_5y, "level_20y": snap.level_20y}
            if snap else None
        ),
        "days": snap.days if snap else [],
        "series": _series(snap),
        "candidates": (snap.series or {}).get("candidates", []) if snap else [],
    }


def _series(snap: RiskSnapshot | None) -> dict | None:
    if snap is None or not snap.series:
        return None
    return {k: v for k, v in snap.series.items() if k != "candidates"}


@router.get("/prepare")
async def what_to_prepare() -> dict:
    """The fixed "what to do" checklist per level, and whether an expert has reviewed it."""
    data = prepare.load()
    return {
        "levels": {level: list(steps) for level, steps in data["levels"].items()},
        "reviewed_by": data.get("reviewed_by"),
        "reviewed_on": data.get("reviewed_on"),
    }
