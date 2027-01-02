"""Check the flood risk of every watched location and message its Telegram subscribers."""

import asyncio
import logging
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.rules import decide, note_level
from app.alerts.telegram import TelegramError, is_configured, require_token, send_message, alert_buttons
from app.alerts.templates import (
    build_alert_message,
    build_all_clear_message,
    build_test_message,
    country_hint_for,
)
from app.config import settings
from app.data_sources.openmeteo import OpenMeteoError
from app.db_models import AlertSent, Location, LocationRisk, RiskSnapshot, Subscriber, utcnow
from app.services import trip_data
from app.services.risk_service import RiverPointMismatchError, compute_risk
from app.services.series import fetch_series
from app.services.thresholds_service import NoUsableHistoryError
from app.services.place_service import run_place_alerts
from app.services.trip_alert_service import run_trip_alerts

FORECAST_DAYS = 7

logger = logging.getLogger(__name__)


async def _last_sent(session: AsyncSession, sub: Subscriber) -> AlertSent | None:
    """The last message that told this subscriber a level.

    Failed sends do not count, so they are retried on the next check. Tests do not
    count either, nor does anything from before the subscriber (re)subscribed.
    """
    stmt = (
        select(AlertSent)
        .where(
            AlertSent.subscriber_id == sub.id,
            AlertSent.status == "sent",
            AlertSent.kind != "test",
            AlertSent.sent_at >= sub.created_at,
        )
        .order_by(AlertSent.sent_at.desc(), AlertSent.id.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def _send_and_record(
    session: AsyncSession,
    sub: Subscriber,
    text: str,
    kind: str,
    level: str | None = None,
    risk_date: date | None = None,
) -> AlertSent:
    """Send one message and save the result, whether or not it worked."""
    buttons = alert_buttons(level or "Low", location_id=sub.location_id) if kind in ("alert", "all_clear") else None
    try:
        if buttons:
            await send_message(sub.contact, text, buttons=buttons)
        else:
            await send_message(sub.contact, text)
        error = None
    except TelegramError as exc:
        error = str(exc)
    row = AlertSent(
        subscriber_id=sub.id,
        location_id=sub.location_id,
        level=level,
        risk_date=risk_date,
        kind=kind,
        status="failed" if error else "sent",
        error=error,
        sent_at=utcnow(),
    )
    session.add(row)
    # Saved per message, so a crash later in the check does not repeat earlier ones.
    await session.commit()
    return row


async def send_test_alert(session: AsyncSession, sub: Subscriber, loc: Location) -> AlertSent:
    """Send the TEST message to one subscriber. Raises TelegramNotConfiguredError."""
    require_token()
    hint = country_hint_for(loc.requested_lat, loc.requested_lon)
    text = build_test_message(loc.name, hint, sub.language)
    return await _send_and_record(session, sub, text, "test")


async def _score_location(
    session: AsyncSession, loc: Location
) -> tuple[dict[str, Any] | None, str | None]:
    """Compute the 7 day risk and save it as the location's latest score.

    Confirmed locations also get a risk snapshot for the public dashboard.
    Returns (risk, None), or (None, error) and keeps the previous score and snapshot.
    """
    try:
        risk = await compute_risk(session, loc.river_lat, loc.river_lon, FORECAST_DAYS)
    except (OpenMeteoError, NoUsableHistoryError, RiverPointMismatchError) as exc:
        return None, str(exc)
    if risk["highest"] is None:
        return None, "The forecast has no days"

    values = {
        "location_id": loc.id,
        "level": risk["highest"]["level"],
        "risk_date": date.fromisoformat(risk["highest"]["date"]),
        "scored_at": utcnow(),
    }
    stmt = insert(LocationRisk).values(**values)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[LocationRisk.location_id],
            set_={k: stmt.excluded[k] for k in values if k != "location_id"},
        )
    )
    if loc.river_confirmed:
        series = await snapshot_extras(session, loc) if settings.snapshot_extras_enabled else None
        session.add(snapshot_from_risk(loc.id, risk, values["scored_at"], series))
    await session.commit()
    return risk, None


async def snapshot_extras(session: AsyncSession, loc: Location) -> dict[str, Any] | None:
    """Rain and river series for the river cell, and the nearby cells for the map.

    None if Open-Meteo fails: the snapshot is still saved, just without a hydrograph.
    Candidate cells are cached for a week, so most checks fetch only the series.
    """
    try:
        series = await fetch_series(loc.river_lat, loc.river_lon)
        nearby = await trip_data.river_candidates(session, loc.requested_lat, loc.requested_lon)
    except OpenMeteoError as exc:
        logger.warning("No series for location %s: %s", loc.id, type(exc).__name__)
        return None
    return {**series, "candidates": nearby["candidates"]}


SNAPSHOT_DAY_FIELDS = ("date", "p2", "p5", "p20", "level", "closest_approach_pct", "discharge")


def snapshot_from_risk(
    location_id: int, risk: dict[str, Any], computed_at, series: dict[str, Any] | None = None
) -> RiskSnapshot:
    """A risk snapshot from compute_risk()'s result, keeping only the public fields."""
    levels = risk["flood_levels"]
    return RiskSnapshot(
        location_id=location_id,
        computed_at=computed_at,
        highest_level=risk["highest"]["level"],
        highest_level_date=date.fromisoformat(risk["highest"]["date"]),
        level_2y=levels["level_2y"],
        level_5y=levels["level_5y"],
        level_20y=levels["level_20y"],
        days=[{k: day.get(k) for k in SNAPSHOT_DAY_FIELDS} for day in risk["days"]],
        series=series,
    )


async def _check_location(
    session: AsyncSession,
    loc: Location,
    subscribers: list[Subscriber],
    risk: dict[str, Any] | None,
    error: str | None,
) -> dict[str, Any]:
    result: dict[str, Any] = {"location_id": loc.id, "name": loc.name}
    if risk is None:
        return {**result, "error": error, "subscribers": []}

    level, day_text = risk["highest"]["level"], risk["highest"]["date"]
    day = next(d for d in risk["days"] if d["date"] == day_text)
    hint = country_hint_for(loc.requested_lat, loc.requested_lon)

    outcomes = []
    for sub in subscribers:
        last = await _last_sent(session, sub)
        decision = decide(
            last.level if last else None, level, last.sent_at if last else None, utcnow(),
            last.lowest_since if last else None,
        )
        if note_level(last, level):
            await session.commit()
        outcome: dict[str, Any] = {"subscriber_id": sub.id, "decision": decision}
        if decision != "skip":
            if decision == "send":
                kind = "alert"
                text = build_alert_message(
                    loc.name,
                    level,
                    day_text,
                    day["p2"],
                    day["p5"],
                    day["closest_approach_pct"],
                    hint,
                    sub.language,
                )
            else:
                kind = "all_clear"
                text = build_all_clear_message(loc.name, hint, sub.language)
            row = await _send_and_record(
                session, sub, text, kind, level, date.fromisoformat(day_text)
            )
            outcome |= {"status": row.status, "error": row.error}
        outcomes.append(outcome)
    return {
        **result,
        "highest": risk["highest"],
        "closest_approach_pct": day["closest_approach_pct"],
        "subscribers": outcomes,
    }


async def run_alert_check(session: AsyncSession) -> dict[str, Any]:
    """Score every location, then alert subscribers of confirmed locations; returns a summary.

    Every location gets a fresh risk score for the map. Alerts go only to active
    Telegram subscribers of locations whose river is confirmed; "locations" in the
    summary lists those. A failed forecast or send is reported and does not stop
    the others. Callers run
    it through job_service, which makes sure only one check runs at a time.
    Without a bot token the forecasts are still scored and saved, so the map works; only
    the messages are left out, and "telegram_ready" in the summary is false.
    """
    ready = is_configured()
    rows = await session.execute(
        select(Location, Subscriber)
        .join(Subscriber, Subscriber.location_id == Location.id)
        .where(
            Location.river_confirmed,
            Subscriber.active,
            Subscriber.channel == "telegram",
        )
        .order_by(Location.id, Subscriber.id)
    )
    subscribers: dict[int, list[Subscriber]] = {}
    for loc, sub in rows:
        subscribers.setdefault(loc.id, []).append(sub)

    all_locations = (await session.execute(select(Location).order_by(Location.id))).scalars().all()
    locations, scored, score_errors, first_error = [], 0, 0, None
    for i, loc in enumerate(all_locations):
        if i and settings.score_spacing_seconds > 0:
            # Spread the calls out, so a check with many places stays inside the free limits.
            await asyncio.sleep(settings.score_spacing_seconds)
        risk, error = await _score_location(session, loc)
        scored += risk is not None
        score_errors += error is not None
        first_error = first_error or error
        if ready and loc.id in subscribers:
            locations.append(
                await _check_location(session, loc, subscribers[loc.id], risk, error)
            )

    outcomes = [o for loc in locations for o in loc["subscribers"]]

    trips = await run_trip_alerts(session, utcnow().date()) if ready else {}
    places = await run_place_alerts(session) if ready else {}

    def sent(decision: str) -> int:
        return sum(o["decision"] == decision and o.get("status") == "sent" for o in outcomes)

    return {
        "telegram_ready": ready,
        "locations_scored": scored,
        "score_errors": score_errors,
        "first_score_error": first_error,
        "locations_checked": len(locations),
        "location_errors": sum("error" in loc for loc in locations),
        "alerts_sent": sent("send"),
        "all_clears_sent": sent("all_clear"),
        "skipped": sum(o["decision"] == "skip" for o in outcomes),
        "failed": sum(o.get("status") == "failed" for o in outcomes),
        **trips,
        **places,
        "locations": locations,
    }
