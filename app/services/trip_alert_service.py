"""Telegram alerts for trips: "alert me if risk rises for my stops during my trip".

Runs inside the scheduled alert check. A trip gets alerts only if its owner turned
them on and linked Telegram, and only while the trip is on (between its first arrival
and last leave date). Each stop uses the same send rules as place subscriptions:
an alert when its level rises above the last one sent, an all clear when it drops
back to Low.
"""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.rules import decide, note_level
from app.alerts.telegram import TelegramError, alert_buttons, send_message
from app.alerts.templates import build_alert_message, build_all_clear_message, country_hint_for
from app.data_sources.openmeteo import OpenMeteoError
from app.db_models import Trip, TripAlertSent, TripStop, User, utcnow
from app.services import trip_data
from app.services.risk_service import RiverPointMismatchError
from app.services.thresholds_service import NoUsableHistoryError
from app.services.trip_outlook import forecast_days, forecast_end, stop_highest, stop_mode
from app.services.trip_plan import RouteTooLongError, route_crossings, route_points
from app.services.trip_route import alerts_active, at_or_above, travel_window, window_days

TRIP_PREFIX = "Trip: "


def trip_is_on(stops: list[TripStop], today: date) -> bool:
    """True between the trip's first arrival and last leave date, inclusive."""
    return bool(stops) and min(s.arrive for s in stops) <= today <= max(s.leave for s in stops)


async def _last_sent(session: AsyncSession, stop: TripStop) -> TripAlertSent | None:
    """The last message that told the owner a level for this stop; failed sends do not count."""
    stmt = (
        select(TripAlertSent)
        .where(TripAlertSent.stop_id == stop.id, TripAlertSent.status == "sent")
        .order_by(TripAlertSent.sent_at.desc(), TripAlertSent.id.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


def _hint(stop: TripStop) -> str | None:
    return country_hint_for(stop.lat, stop.lon, stop.country_code)


async def _check_stop(
    session: AsyncSession, trip: Trip, stop: TripStop, chat_id: str, today: date
) -> dict[str, Any] | None:
    if stop_mode(stop.arrive, stop.leave, today) != "forecast":
        return None
    out: dict[str, Any] = {"trip_id": trip.id, "stop_id": stop.id}
    try:
        risk = await trip_data.cell_risk(session, stop.river_lat, stop.river_lon)
    except (OpenMeteoError, NoUsableHistoryError, RiverPointMismatchError) as exc:
        return {**out, "decision": "error", "error": type(exc).__name__}
    days = forecast_days(stop.arrive, stop.leave, today, risk["days"], {})
    highest = stop_highest(days)
    if highest is None:
        return None
    last = await _last_sent(session, stop)
    decision = decide(last.level if last else None, highest["level"], last.sent_at if last else None, utcnow(), last.lowest_since if last else None)
    if note_level(last, highest["level"]):
        await session.commit()
    out |= {"level": highest["level"], "date": highest["date"], "decision": decision}
    if decision == "skip":
        return out
    name = f"{stop.name} (your trip: {trip.name})"
    if decision == "send":
        kind = "alert"
        text = build_alert_message(
            name, highest["level"], highest["date"], highest["p2"], highest["p5"],
            highest["closest_approach_pct"], _hint(stop), "en",
        )
    else:
        kind = "all_clear"
        text = build_all_clear_message(name, _hint(stop), "en")
    try:
        await send_message(chat_id, text, buttons=alert_buttons(highest["level"], explore=(stop.lat, stop.lon)))
        error = None
    except TelegramError as exc:
        error = str(exc)
    session.add(
        TripAlertSent(
            trip_id=trip.id, stop_id=stop.id, level=highest["level"],
            risk_date=date.fromisoformat(highest["date"]), kind=kind,
            status="failed" if error else "sent", error=error, sent_at=utcnow(),
        )
    )
    await session.commit()
    return out | {"status": "failed" if error else "sent"}


def route_highest(
    crossing_days: list[tuple[dict[str, Any], list[dict[str, Any]]]], window: list[str], threshold: str
) -> dict[str, Any] | None:
    """The highest level on the route over the trip's forecast days, as the alerts see it.

    Levels below the trip's chosen warning level count as Low. Earliest day wins a tie,
    then the earlier crossing. Returns None when no crossing has a forecast. Pure.
    """
    rank = {"Low": 0, "Elevated": 1, "High": 2, "Severe": 3}
    found = [
        ((-rank[at_or_above(d["level"], threshold)], d["date"], crossing["km"]), crossing, d)
        for crossing, days in crossing_days
        for d in days
        if d["date"] in window and d.get("level") is not None
    ]
    if not found:
        return None
    _, crossing, day = min(found, key=lambda f: f[0])
    return {**day, "level": at_or_above(day["level"], threshold), "crossing": crossing}


async def _last_trip_sent(session: AsyncSession, trip: Trip) -> TripAlertSent | None:
    stmt = (
        select(TripAlertSent)
        .where(TripAlertSent.trip_id == trip.id, TripAlertSent.stop_id.is_(None), TripAlertSent.status == "sent")
        .order_by(TripAlertSent.sent_at.desc(), TripAlertSent.id.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def _check_plan(session: AsyncSession, trip: Trip, stops: list[TripStop], chat_id: str, today: date) -> dict[str, Any] | None:
    """One message per trip: the worst river crossing on the route, with the send rules."""
    out: dict[str, Any] = {"trip_id": trip.id}
    start, end = travel_window(trip.start_date, trip.end_date, trip.regular, today)
    window = [d.isoformat() for d in window_days(start, min(end, forecast_end(today)))] if start <= end else []
    if not window:
        return None
    try:
        route = await route_crossings(session, route_points(stops), trip.travel_mode)
        crossing_days = []
        for c in route["crossings"]:
            risk = await trip_data.cell_risk(session, c["river_lat"], c["river_lon"])
            crossing_days.append((c, risk["days"]))
    except (OpenMeteoError, NoUsableHistoryError, RiverPointMismatchError, RouteTooLongError) as exc:
        return {**out, "decision": "error", "error": type(exc).__name__}
    highest = route_highest(crossing_days, window, trip.alert_level or "High")
    if highest is None:
        return None
    last = await _last_trip_sent(session, trip)
    decision = decide(last.level if last else None, highest["level"], last.sent_at if last else None, utcnow(), last.lowest_since if last else None)
    # With rivers left unchecked, a lower level may only mean the worst one is missing.
    if not route.get("unchecked", 0) and note_level(last, highest["level"]):
        await session.commit()
    if decision == "all_clear" and route.get("unchecked", 0):
        # An all clear says the route is back to normal. With rivers left unchecked we
        # cannot say that, so it waits until the whole route can be checked.
        decision = "skip"
    out |= {"level": highest["level"], "date": highest["date"], "decision": decision}
    if decision == "skip":
        return out
    crossing = highest["crossing"]
    place = f"the river at km {crossing['km']:g} of your route"
    hint = _hint(stops[0]) if stops else None
    if decision == "send":
        kind = "alert"
        body = build_alert_message(
            place, highest["level"], highest["date"], highest["p2"], highest["p5"],
            highest.get("closest_approach_pct"), hint, "en",
        )
    else:
        kind = "all_clear"
        body = build_all_clear_message(place, hint, "en")
    text = f"{TRIP_PREFIX}{trip.name}\n\n{body}"
    try:
        await send_message(
            chat_id, text, buttons=alert_buttons(highest["level"], explore=(crossing["river_lat"], crossing["river_lon"]))
        )
        error = None
    except TelegramError as exc:
        error = str(exc)
    session.add(
        TripAlertSent(
            trip_id=trip.id, stop_id=None, level=highest["level"], risk_date=date.fromisoformat(highest["date"]),
            kind=kind, status="failed" if error else "sent", error=error, sent_at=utcnow(),
        )
    )
    await session.commit()
    return out | {"status": "failed" if error else "sent"}


async def run_trip_alerts(session: AsyncSession, today: date) -> dict[str, Any]:
    rows = await session.execute(
        select(Trip, User.telegram_chat_id)
        .join(User, User.id == Trip.user_id)
        .where(Trip.alerts_enabled.is_(True), User.telegram_chat_id.is_not(None))
        .order_by(Trip.id)
    )
    outcomes = []
    trips_on = 0
    for trip, chat_id in rows.all():
        stops = list(
            (await session.execute(select(TripStop).where(TripStop.trip_id == trip.id).order_by(TripStop.position))).scalars()
        )
        if trip.start_date is not None:
            # Planner trip: from when its days enter the forecast until it ends, then off.
            if not trip.regular and trip.end_date is not None and today > trip.end_date:
                trip.alerts_enabled = False
                await session.commit()
                continue
            if not alerts_active(trip.start_date, trip.end_date, trip.regular, today):
                continue
            trips_on += 1
            result = await _check_plan(session, trip, stops, chat_id, today)
            if result is not None:
                outcomes.append(result)
            continue
        if not trip_is_on(stops, today):
            continue
        trips_on += 1
        for stop in stops:
            result = await _check_stop(session, trip, stop, chat_id, today)
            if result is not None:
                outcomes.append(result)

    def count(decision: str, status: str) -> int:
        return sum(o.get("decision") == decision and o.get("status") == status for o in outcomes)

    return {
        "trips_checked": trips_on,
        "trip_alerts_sent": count("send", "sent"),
        "trip_all_clears_sent": count("all_clear", "sent"),
        "trip_alerts_failed": sum(o.get("status") == "failed" for o in outcomes),
        "trip_errors": sum(o.get("decision") == "error" for o in outcomes),
    }
