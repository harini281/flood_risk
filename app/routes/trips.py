"""Place search and the trip planner, for signed-in users. Trips are private.

Another user's trip answers 404, the same as one that does not exist.
"""

import hashlib
import secrets
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.sessions import Current, require_user
from app.alerts import prepare, trip_checklist
from app.alerts.authorities import DMC_LINE, NWS_LINE, SRI_LANKA, UNITED_STATES, country_hint_for, official_line
from app.data_sources.openmeteo import OpenMeteoError
from app.db import get_session
from app.db_models import Trip, TripStop, utcnow
from app.ratelimit import RateLimit
from app.services import trip_data
from app.services.river_candidates import match_candidate, small_stream_hint
from app.services.risk_service import RiverPointMismatchError
from app.services.thresholds_service import NoUsableHistoryError
from app.services.trip_plan import plan_outlook
from app.services.trip_route import grid_cell
from app.services.trip_outlook import (
    HISTORY_NOTE,
    forecast_days,
    month_history,
    months_between,
    stop_highest,
    stop_mode,
    trip_summary,
)

router = APIRouter(tags=["trips"])

MAX_TRIPS_PER_USER = 20
MAX_STOPS_PER_TRIP = 10
MAX_STOP_DAYS = 60
MAX_DAYS_AHEAD = 366

MAX_PLAN_STOPS = 5  # From, To and up to 3 stops in between
MAX_TRIP_DAYS = 31
SHARE_DAYS = 7

search_limit = RateLimit(30, 60)
plan_limit = RateLimit(10, 60)
shared_limit = RateLimit(30, 60)
outlook_limit = RateLimit(20, 60)
stop_limit = RateLimit(20, 60)


def today_utc() -> date:
    return datetime.now(UTC).date()


def _limited(limit: RateLimit, key: str) -> None:
    wait = limit.check(key)
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests; please slow down",
            headers={"Retry-After": str(max(1, int(wait + 0.999)))},
        )


def _provider_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=502, detail="The forecast service did not answer. Try again in a minute.")


# --- place search ---------------------------------------------------------------------


@router.get("/places/search")
async def places_search(
    q: str = Query(min_length=2, max_length=100),
    current: Current = Depends(require_user),
    db: AsyncSession = Depends(get_session),
) -> list[dict[str, Any]]:
    """Places by name, with region and country so people pick the right one."""
    _limited(search_limit, str(current.user.id))
    try:
        return await trip_data.search_places(db, q.strip())
    except OpenMeteoError as exc:
        raise _provider_error(exc) from exc


# --- trips ----------------------------------------------------------------------------


class TripIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Give the trip a name")
        return v


class TripPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    alerts_enabled: bool | None = None
    regular: bool | None = None
    alert_level: Literal["Elevated", "High", "Severe"] | None = None


class PlaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    region: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, max_length=100)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class PlanIn(BaseModel):
    """A planner trip: From, To and up to 3 stops between, a travel window and who is going."""

    name: str = Field(min_length=1, max_length=100)
    places: list[PlaceIn] = Field(min_length=2, max_length=MAX_PLAN_STOPS)
    start_date: date
    end_date: date
    travel_mode: Literal["car", "bus_train", "walking", "bike"]
    travelers: list[Literal["adults", "children", "older", "pets"]] = Field(default_factory=list, max_length=4)
    alert_level: Literal["Elevated", "High", "Severe"] = "High"
    regular: bool = False

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Give the trip a name")
        return v


class StopIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    region: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, max_length=100)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    arrive: date
    leave: date
    river_lat: float | None = None
    river_lon: float | None = None


class StopPatch(BaseModel):
    arrive: date | None = None
    leave: date | None = None
    river_lat: float | None = None
    river_lon: float | None = None


def _check_dates(arrive: date, leave: date, today: date) -> None:
    if leave < arrive:
        raise HTTPException(status_code=422, detail="The leave date is before the arrival date.")
    if leave < today:
        raise HTTPException(status_code=422, detail="These dates are already over.")
    if (leave - arrive).days + 1 > MAX_STOP_DAYS:
        raise HTTPException(status_code=422, detail=f"A stop can last at most {MAX_STOP_DAYS} days.")
    if arrive > today + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(status_code=422, detail="Plan at most a year ahead.")


async def _own_trip(db: AsyncSession, current: Current, trip_id: int) -> Trip:
    trip = await db.get(Trip, trip_id)
    if trip is None or trip.user_id != current.user.id:
        raise HTTPException(status_code=404, detail="Trip not found")
    return trip


async def _stops(db: AsyncSession, trip_id: int) -> list[TripStop]:
    rows = await db.execute(select(TripStop).where(TripStop.trip_id == trip_id).order_by(TripStop.position, TripStop.id))
    return list(rows.scalars())


def _hints(stops: list[TripStop]) -> list[str | None]:
    return [country_hint_for(s.lat, s.lon, s.country_code) for s in stops]


def _authority_line(stops: list[TripStop]) -> str | None:
    """What the main line does not say: each country's service, or for the US alone, what our levels are not."""
    hints = _hints(stops)
    if hints and set(hints) == {UNITED_STATES}:
        return "The levels here are not National Weather Service watches or warnings."
    lines = [line for code, line in ((SRI_LANKA, DMC_LINE), (UNITED_STATES, NWS_LINE)) if code in hints]
    return " ".join(lines) or None


def stop_out(stop: TripStop) -> dict[str, Any]:
    chosen = match_candidate(stop.river_candidates, stop.river_lat, stop.river_lon)
    return {
        "id": stop.id,
        "position": stop.position,
        "name": stop.name,
        "region": stop.region,
        "country": stop.country,
        "country_code": stop.country_code,
        "lat": stop.lat,
        "lon": stop.lon,
        "arrive": stop.arrive.isoformat(),
        "leave": stop.leave.isoformat(),
        "river": {
            "lat": stop.river_lat,
            "lon": stop.river_lon,
            "mean_discharge_m3s": chosen["mean_discharge_m3s"] if chosen else None,
            "distance_km": chosen["distance_km"] if chosen else None,
        },
        "river_candidates": stop.river_candidates,
        "river_warning": stop.river_warning,
        "small_stream": small_stream_hint(stop.river_candidates, stop.river_lat, stop.river_lon),
    }


def is_plan(trip: Trip) -> bool:
    return trip.start_date is not None


def share_active(trip: Trip) -> bool:
    return trip.share_token_hash is not None and trip.share_expires_at is not None and trip.share_expires_at > utcnow()


def trip_out(trip: Trip, stops: list[TripStop]) -> dict[str, Any]:
    out = {
        "id": trip.id,
        "name": trip.name,
        "alerts_enabled": trip.alerts_enabled,
        "created_at": trip.created_at.isoformat(),
        "start": min(s.arrive for s in stops).isoformat() if stops else None,
        "end": max(s.leave for s in stops).isoformat() if stops else None,
        "stops": [stop_out(s) for s in stops],
        "version": 2 if is_plan(trip) else 1,
    }
    if is_plan(trip):
        out |= {
            "start": trip.start_date.isoformat(),
            "end": trip.end_date.isoformat() if trip.end_date else None,
            "travel_mode": trip.travel_mode,
            "travelers": trip.travelers or [],
            "alert_level": trip.alert_level,
            "regular": trip.regular,
            "share_expires_at": trip.share_expires_at.isoformat() if share_active(trip) else None,
        }
    return out


@router.get("/trips")
async def list_trips(current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    trips = (
        await db.execute(select(Trip).where(Trip.user_id == current.user.id).order_by(Trip.created_at.desc(), Trip.id.desc()))
    ).scalars().all()
    return [trip_out(t, await _stops(db, t.id)) for t in trips]


@router.post("/trips", status_code=201)
async def create_trip(body: TripIn, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    count = (await db.execute(select(func.count()).select_from(Trip).where(Trip.user_id == current.user.id))).scalar_one()
    if count >= MAX_TRIPS_PER_USER:
        raise HTTPException(status_code=409, detail=f"You can keep at most {MAX_TRIPS_PER_USER} trips. Delete an old one first.")
    trip = Trip(user_id=current.user.id, name=body.name)
    db.add(trip)
    await db.commit()
    return trip_out(trip, [])


@router.get("/trips/{trip_id}")
async def get_trip(trip_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    trip = await _own_trip(db, current, trip_id)
    return trip_out(trip, await _stops(db, trip.id))


@router.patch("/trips/{trip_id}")
async def update_trip(
    trip_id: int, body: TripPatch, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    trip = await _own_trip(db, current, trip_id)
    if body.name is not None:
        name = " ".join(body.name.split())
        if not name:
            raise HTTPException(status_code=422, detail="Give the trip a name")
        trip.name = name
    if body.alerts_enabled is not None:
        if body.alerts_enabled and current.user.telegram_chat_id is None:
            raise HTTPException(status_code=409, detail="Link Telegram on your account page first.")
        trip.alerts_enabled = body.alerts_enabled
    if body.regular is not None or body.alert_level is not None:
        if not is_plan(trip):
            raise HTTPException(status_code=422, detail="Only trips made with the planner have these settings.")
        if body.regular is not None:
            trip.regular = body.regular
        if body.alert_level is not None:
            trip.alert_level = body.alert_level
    await db.commit()
    return trip_out(trip, await _stops(db, trip.id))


@router.delete("/trips/{trip_id}", status_code=204)
async def delete_trip(trip_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> None:
    trip = await _own_trip(db, current, trip_id)
    await db.delete(trip)
    await db.commit()


@router.post("/trips/{trip_id}/stops", status_code=201)
async def add_stop(
    trip_id: int, body: StopIn, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Add a place; finds the river cells near it and follows the nearest unless one is chosen."""
    trip = await _own_trip(db, current, trip_id)
    stops = await _stops(db, trip.id)
    if len(stops) >= MAX_STOPS_PER_TRIP:
        raise HTTPException(status_code=409, detail=f"A trip can have at most {MAX_STOPS_PER_TRIP} stops.")
    _check_dates(body.arrive, body.leave, today_utc())
    _limited(stop_limit, str(current.user.id))
    try:
        found = await trip_data.river_candidates(db, body.lat, body.lon)
    except OpenMeteoError as exc:
        raise _provider_error(exc) from exc
    candidates = found["candidates"]
    if not candidates:
        raise HTTPException(status_code=422, detail="No river data near this place. Pick a place nearer a river.")
    if body.river_lat is not None and body.river_lon is not None:
        chosen = match_candidate(candidates, body.river_lat, body.river_lon)
        if chosen is None:
            raise HTTPException(status_code=422, detail="That river cell is not one of this place's candidates.")
    else:
        chosen = next((c for c in candidates if c["is_nearest"]), candidates[0])
    stop = TripStop(
        trip_id=trip.id,
        position=(max((s.position for s in stops), default=0) + 1),
        name=" ".join(body.name.split()),
        region=body.region,
        country=body.country,
        country_code=body.country_code.upper() if body.country_code else None,
        lat=body.lat,
        lon=body.lon,
        arrive=body.arrive,
        leave=body.leave,
        river_lat=chosen["river_lat"],
        river_lon=chosen["river_lon"],
        river_candidates=candidates,
        river_warning=found.get("warning"),
    )
    db.add(stop)
    await db.commit()
    return stop_out(stop)


async def _own_stop(db: AsyncSession, current: Current, trip_id: int, stop_id: int) -> tuple[Trip, TripStop]:
    trip = await _own_trip(db, current, trip_id)
    stop = await db.get(TripStop, stop_id)
    if stop is None or stop.trip_id != trip.id:
        raise HTTPException(status_code=404, detail="Stop not found")
    return trip, stop


@router.patch("/trips/{trip_id}/stops/{stop_id}")
async def update_stop(
    trip_id: int, stop_id: int, body: StopPatch,
    current: Current = Depends(require_user), db: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    _, stop = await _own_stop(db, current, trip_id, stop_id)
    arrive, leave = body.arrive or stop.arrive, body.leave or stop.leave
    if body.arrive or body.leave:
        _check_dates(arrive, leave, today_utc())
        stop.arrive, stop.leave = arrive, leave
    if body.river_lat is not None and body.river_lon is not None:
        chosen = match_candidate(stop.river_candidates, body.river_lat, body.river_lon)
        if chosen is None:
            raise HTTPException(status_code=422, detail="That river cell is not one of this place's candidates.")
        stop.river_lat, stop.river_lon = chosen["river_lat"], chosen["river_lon"]
    await db.commit()
    return stop_out(stop)


@router.delete("/trips/{trip_id}/stops/{stop_id}", status_code=204)
async def delete_stop(
    trip_id: int, stop_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)
) -> None:
    _, stop = await _own_stop(db, current, trip_id, stop_id)
    await db.delete(stop)
    await db.commit()


# --- outlook --------------------------------------------------------------------------


def _error_text(exc: Exception) -> str:
    if isinstance(exc, NoUsableHistoryError):
        return "This river cell has too little history to judge flood levels."
    if isinstance(exc, RiverPointMismatchError):
        return "The forecast and flood levels disagree on the river cell; try another candidate."
    return "The forecast service did not answer. Try again in a minute."


async def stop_outlook(db: AsyncSession, stop: TripStop, today: date) -> dict[str, Any]:
    out = stop_out(stop)
    mode = stop_mode(stop.arrive, stop.leave, today)
    out["mode"] = mode
    out["official_line"] = " ".join(filter(None, [official_line(_hints([stop])), _authority_line([stop])]))
    try:
        if mode == "forecast":
            # One after the other: both use the same database session.
            risk = await trip_data.cell_risk(db, stop.river_lat, stop.river_lon)
            rain = await trip_data.rainfall(db, stop.lat, stop.lon)
            out["days"] = forecast_days(stop.arrive, stop.leave, today, risk["days"], rain)
            out["flood_levels"] = risk["flood_levels"]
            highest = stop_highest(out["days"])
            out["highest"] = {"level": highest["level"], "date": highest["date"]} if highest else None
            out["prepare"] = prepare.checklist(highest["level"]) if highest else []
        elif mode == "history":
            hist = await trip_data.cell_history(db, stop.river_lat, stop.river_lon)
            out["history"] = {
                "note": HISTORY_NOTE,
                "level_2y": hist["level_2y"],
                "months": [month_history(hist["monthly_max"], hist["level_2y"], m) for m in months_between(stop.arrive, stop.leave)],
            }
    except (OpenMeteoError, NoUsableHistoryError, RiverPointMismatchError) as exc:
        out["error"] = _error_text(exc)
    return out


@router.get("/trips/{trip_id}/outlook")
async def trip_outlook(trip_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Per stop: forecast (next 7 days) or history (later), plus the trip summary and checklist."""
    trip = await _own_trip(db, current, trip_id)
    _limited(outlook_limit, str(current.user.id))
    stops = await _stops(db, trip.id)
    today = today_utc()
    # One stop at a time: they share the database session, and the cache keeps it cheap.
    outlooks = [await stop_outlook(db, s, today) for s in stops]
    summary = trip_summary(outlooks)
    level = summary["highest"]["level"] if summary["highest"] else None
    return {
        "trip": trip_out(trip, stops),
        "today": today.isoformat(),
        "stops": outlooks,
        "summary": summary,
        "prepare": {"level": level, "items": prepare.checklist(level) if level else [], **prepare.review_status()},
        "official_line": official_line(_hints(stops)),
        "authority_line": _authority_line(stops),
        "telegram_linked": current.user.telegram_chat_id is not None,
    }


# --- planner trips (v2) -------------------------------------------------------------------


def _plan_dates(start: date, end: date, today: date) -> None:
    if end < start:
        raise HTTPException(status_code=422, detail="The end date is before the start date.")
    if end < today:
        raise HTTPException(status_code=422, detail="These dates are already over.")
    if (end - start).days + 1 > MAX_TRIP_DAYS:
        raise HTTPException(status_code=422, detail=f"A trip can last at most {MAX_TRIP_DAYS} days.")
    if start > today + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(status_code=422, detail="Plan at most a year ahead.")


@router.post("/trips/plan", status_code=201)
async def create_plan(body: PlanIn, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """A trip from the planner. Its rivers are found along the route when it is opened."""
    count = (await db.execute(select(func.count()).select_from(Trip).where(Trip.user_id == current.user.id))).scalar_one()
    if count >= MAX_TRIPS_PER_USER:
        raise HTTPException(status_code=409, detail=f"You can keep at most {MAX_TRIPS_PER_USER} trips. Delete an old one first.")
    _plan_dates(body.start_date, body.end_date, today_utc())
    trip = Trip(
        user_id=current.user.id,
        name=body.name,
        start_date=body.start_date,
        end_date=body.end_date,
        travel_mode=body.travel_mode,
        travelers=list(dict.fromkeys(body.travelers)),
        alert_level=body.alert_level,
        regular=body.regular,
    )
    db.add(trip)
    await db.flush()
    stops = []
    for i, place in enumerate(body.places, start=1):
        cell = grid_cell(place.lat, place.lon)
        stops.append(
            TripStop(
                trip_id=trip.id, position=i, name=" ".join(place.name.split()), region=place.region,
                country=place.country, country_code=place.country_code.upper() if place.country_code else None,
                lat=place.lat, lon=place.lon, arrive=body.start_date, leave=body.end_date,
                river_lat=cell[0], river_lon=cell[1], river_candidates=[], river_warning=None,
            )
        )
    db.add_all(stops)
    await db.commit()
    return trip_out(trip, stops)


async def plan_view(db: AsyncSession, trip: Trip, stops: list[TripStop]) -> dict[str, Any]:
    """What a planner trip shows; the same for its owner and a share link, minus account details."""
    plan = await plan_outlook(db, trip, stops, today_utc())
    worst = plan.get("worst")
    return {
        "name": trip.name,
        "start": trip.start_date.isoformat() if trip.start_date else None,
        "end": trip.end_date.isoformat() if trip.end_date else None,
        "regular": trip.regular,
        "travel_mode": trip.travel_mode,
        "travelers": trip.travelers or [],
        "alert_level": trip.alert_level,
        "places": [
            {"name": s.name, "region": s.region, "country": s.country, "lat": s.lat, "lon": s.lon}
            for s in sorted(stops, key=lambda s: (s.position, s.id))
        ],
        "plan": plan,
        "checklist": trip_checklist.build(worst["level"] if worst else None, trip.travel_mode, trip.travelers),
        "official_line": official_line(_hints(stops)),
        "authority_line": _authority_line(stops),
        "generated_at": utcnow().isoformat(),
        "sources": ["GloFAS river model (Copernicus), via the Open-Meteo Flood API", "Open-Meteo place search", "OpenStreetMap map tiles"],
    }


@router.get("/trips/{trip_id}/plan")
async def trip_plan(trip_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    trip = await _own_trip(db, current, trip_id)
    if not is_plan(trip):
        raise HTTPException(status_code=404, detail="This trip was made before the planner; open its stops instead.")
    _limited(plan_limit, str(current.user.id))
    stops = await _stops(db, trip.id)
    return {
        **await plan_view(db, trip, stops),
        "trip": trip_out(trip, stops),
        "telegram_linked": current.user.telegram_chat_id is not None,
    }


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/trips/{trip_id}/share")
async def share_trip(trip_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """A new read-only link for 7 days. Any older link for this trip stops working."""
    trip = await _own_trip(db, current, trip_id)
    if not is_plan(trip):
        raise HTTPException(status_code=422, detail="Only trips made with the planner can be shared.")
    token = secrets.token_urlsafe(24)
    trip.share_token_hash = _token_hash(token)
    trip.share_expires_at = utcnow() + timedelta(days=SHARE_DAYS)
    await db.commit()
    return {"token": token, "expires_at": trip.share_expires_at.isoformat()}


@router.delete("/trips/{trip_id}/share", status_code=204)
async def unshare_trip(trip_id: int, current: Current = Depends(require_user), db: AsyncSession = Depends(get_session)) -> None:
    trip = await _own_trip(db, current, trip_id)
    trip.share_token_hash = None
    trip.share_expires_at = None
    await db.commit()


@router.get("/shared-trips/{token}")
async def shared_trip(token: str, db: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """A trip someone shared: read-only, no account details, and gone after 7 days."""
    _limited(shared_limit, "shared:" + _token_hash(token)[:16])
    if len(token) > 100:
        raise HTTPException(status_code=404, detail="This link does not work.")
    trip = (await db.execute(select(Trip).where(Trip.share_token_hash == _token_hash(token)))).scalar_one_or_none()
    if trip is None or not share_active(trip):
        raise HTTPException(status_code=404, detail="This link has expired or was turned off.")
    stops = await _stops(db, trip.id)
    return {**await plan_view(db, trip, stops), "expires_at": trip.share_expires_at.isoformat(), "shared": True}
