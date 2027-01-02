"""Saved places: their river risk, the warnings banner, and Telegram alerts for them.

A saved place follows the river cell chosen in the explorer, or the nearest cell. Risk
comes from the same cached forecast as trips (one set of Open-Meteo calls per river cell
every 3 hours, however many people save places on it).
"""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.rules import decide, note_level
from app.alerts.telegram import TelegramError, alert_buttons, send_message
from app.alerts.templates import build_alert_message, build_all_clear_message, country_hint_for
from app.data_sources.openmeteo import OpenMeteoError
from app.db_models import PlaceAlertSent, Trip, TripStop, User, UserPlace, utcnow
from app.services import trip_data
from app.services.river_candidates import match_candidate
from app.services.risk_service import RiverPointMismatchError
from app.services.thresholds_service import NoUsableHistoryError
from app.services.trip_outlook import LEVEL_ORDER, forecast_days, stop_highest, stop_mode

# Positions are stored to 2 decimal places: about 1.1 km north to south.
COORD_DECIMALS = 2
MAX_PLACES_PER_USER = 10
# The banner shows places at Elevated or above.
BANNER_FROM = "Elevated"
PROVIDER_ERRORS = (OpenMeteoError, NoUsableHistoryError, RiverPointMismatchError)


def round_coord(value: float) -> float:
    """About 1 km: enough to find the river, not enough to find a house. Pure function."""
    return round(value, COORD_DECIMALS)


def at_or_above(level: str | None, floor: str = BANNER_FROM) -> bool:
    return level in LEVEL_ORDER and LEVEL_ORDER.index(level) >= LEVEL_ORDER.index(floor)


def sort_warnings(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Worst level first, then the soonest date. Only Elevated and above. Pure function."""
    kept = [i for i in items if at_or_above(i.get("level"))]
    return sorted(kept, key=lambda i: (-LEVEL_ORDER.index(i["level"]), i["date"], i["name"]))


async def place_cell(db: AsyncSession, place: UserPlace) -> tuple[float, float]:
    """The river cell a saved place follows: the chosen one if still a candidate, else the nearest."""
    found = await trip_data.river_candidates(db, place.lat, place.lon)
    candidates = found["candidates"]
    chosen = None
    if place.river_lat is not None and place.river_lon is not None:
        chosen = match_candidate(candidates, place.river_lat, place.river_lon)
    if chosen is None:
        chosen = next((c for c in candidates if c["is_nearest"]), None) or (candidates[0] if candidates else None)
    if chosen is None:
        raise NoUsableHistoryError(place.lat, place.lon, "no river cells nearby")
    return chosen["river_lat"], chosen["river_lon"]


async def place_highest(db: AsyncSession, place: UserPlace) -> dict[str, Any] | None:
    """The worst forecast day for a saved place in the next 7 days."""
    river_lat, river_lon = await place_cell(db, place)
    risk = await trip_data.cell_risk(db, river_lat, river_lon)
    best = stop_highest(risk["days"])
    return best and {**best, "river_lat": river_lat, "river_lon": river_lon}


async def user_warnings(db: AsyncSession, user: User, today: date) -> dict[str, Any]:
    """What the banner shows: saved places and trip stops at Elevated or above in the next 7 days.

    A place or stop whose forecast cannot be fetched right now is counted in `unchecked`
    and left out, never guessed.
    """
    items: list[dict[str, Any]] = []
    unchecked = 0
    places = (await db.execute(select(UserPlace).where(UserPlace.user_id == user.id).order_by(UserPlace.id))).scalars()
    for place in places:
        try:
            best = await place_highest(db, place)
        except PROVIDER_ERRORS:
            unchecked += 1
            continue
        if best:
            items.append({
                "source": "place", "id": place.id, "name": place.label, "level": best["level"], "date": best["date"],
                "lat": place.lat, "lon": place.lon, "river_lat": best["river_lat"], "river_lon": best["river_lon"],
            })
    trips = (await db.execute(select(Trip).where(Trip.user_id == user.id).order_by(Trip.id))).scalars().all()
    for trip in trips:
        stops = (await db.execute(select(TripStop).where(TripStop.trip_id == trip.id).order_by(TripStop.position))).scalars()
        for stop in stops:
            if stop_mode(stop.arrive, stop.leave, today) != "forecast":
                continue
            try:
                risk = await trip_data.cell_risk(db, stop.river_lat, stop.river_lon)
            except PROVIDER_ERRORS:
                unchecked += 1
                continue
            best = stop_highest(forecast_days(stop.arrive, stop.leave, today, risk["days"], {}))
            if best:
                items.append({
                    "source": "trip", "id": trip.id, "name": f"{stop.name} ({trip.name})", "level": best["level"],
                    "date": best["date"], "lat": stop.lat, "lon": stop.lon,
                    "river_lat": stop.river_lat, "river_lon": stop.river_lon,
                })
    return {"items": sort_warnings(items), "unchecked": unchecked, "checked_at": utcnow()}


async def _last_sent(db: AsyncSession, place: UserPlace) -> PlaceAlertSent | None:
    stmt = (
        select(PlaceAlertSent)
        .where(PlaceAlertSent.place_id == place.id, PlaceAlertSent.status == "sent", PlaceAlertSent.kind != "test")
        .order_by(PlaceAlertSent.sent_at.desc(), PlaceAlertSent.id.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _check_place(db: AsyncSession, place: UserPlace, chat_id: str) -> dict[str, Any] | None:
    out: dict[str, Any] = {"place_id": place.id}
    try:
        best = await place_highest(db, place)
    except PROVIDER_ERRORS as exc:
        return {**out, "decision": "error", "error": type(exc).__name__}
    if best is None:
        return None
    last = await _last_sent(db, place)
    decision = decide(last.level if last else None, best["level"], last.sent_at if last else None, utcnow(), last.lowest_since if last else None)
    if note_level(last, best["level"]):
        await db.commit()
    out |= {"level": best["level"], "date": best["date"], "decision": decision}
    if decision == "skip":
        return out
    hint = country_hint_for(place.lat, place.lon)
    name = f"{place.label} (your saved place)"
    if decision == "send":
        kind = "alert"
        text = build_alert_message(
            name, best["level"], best["date"], best["p2"], best["p5"], best["closest_approach_pct"], hint, "en"
        )
    else:
        kind = "all_clear"
        text = build_all_clear_message(name, hint, "en")
    try:
        await send_message(chat_id, text, buttons=alert_buttons(best["level"], explore=(place.lat, place.lon)))
        error = None
    except TelegramError as exc:
        error = str(exc)
    db.add(PlaceAlertSent(
        place_id=place.id, level=best["level"], risk_date=date.fromisoformat(best["date"]), kind=kind,
        status="failed" if error else "sent", error=error, sent_at=utcnow(),
    ))
    await db.commit()
    return out | {"status": "failed" if error else "sent"}


async def run_place_alerts(db: AsyncSession) -> dict[str, Any]:
    """Telegram alerts for saved places whose owner linked Telegram and left alerts on.

    One failed send never stops the others.
    """
    rows = await db.execute(
        select(UserPlace, User.telegram_chat_id)
        .join(User, User.id == UserPlace.user_id)
        .where(UserPlace.alerts_enabled.is_(True), User.telegram_chat_id.is_not(None))
        .order_by(UserPlace.id)
    )
    outcomes = [o for place, chat_id in rows.all() if (o := await _check_place(db, place, chat_id)) is not None]
    return {
        "places_checked": len(outcomes),
        "place_alerts_sent": sum(o.get("decision") == "send" and o.get("status") == "sent" for o in outcomes),
        "place_all_clears_sent": sum(o.get("decision") == "all_clear" and o.get("status") == "sent" for o in outcomes),
        "place_alerts_failed": sum(o.get("status") == "failed" for o in outcomes),
        "place_errors": sum(o.get("decision") == "error" for o in outcomes),
    }
