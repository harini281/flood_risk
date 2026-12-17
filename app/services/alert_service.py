"""Check the flood risk of every watched location and message its Telegram subscribers."""

import asyncio
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.rules import decide
from app.alerts.telegram import TelegramError, require_token, send_message
from app.alerts.templates import (
    build_alert_message,
    build_all_clear_message,
    build_test_message,
    country_hint_for,
)
from app.data_sources.openmeteo import OpenMeteoError
from app.db_models import AlertSent, Location, Subscriber, utcnow
from app.services.risk_service import RiverPointMismatchError, compute_risk
from app.services.thresholds_service import NoUsableHistoryError

FORECAST_DAYS = 7

# Two checks at the same time could both send the same alert.
_check_lock = asyncio.Lock()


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
    try:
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


async def _check_location(
    session: AsyncSession, loc: Location, subscribers: list[Subscriber]
) -> dict[str, Any]:
    result: dict[str, Any] = {"location_id": loc.id, "name": loc.name}
    try:
        risk = await compute_risk(session, loc.river_lat, loc.river_lon, FORECAST_DAYS)
    except (OpenMeteoError, NoUsableHistoryError, RiverPointMismatchError) as exc:
        return {**result, "error": str(exc), "subscribers": []}
    if risk["highest"] is None:
        return {**result, "error": "The forecast has no days", "subscribers": []}

    level, day_text = risk["highest"]["level"], risk["highest"]["date"]
    day = next(d for d in risk["days"] if d["date"] == day_text)
    hint = country_hint_for(loc.requested_lat, loc.requested_lon)

    outcomes = []
    for sub in subscribers:
        last = await _last_sent(session, sub)
        decision = decide(
            last.level if last else None, level, last.sent_at if last else None, utcnow()
        )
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
    """Check all confirmed locations with active Telegram subscribers; returns a summary.

    A failed forecast or send is reported and does not stop the others.
    Raises TelegramNotConfiguredError if there is no bot token.
    """
    require_token()
    async with _check_lock:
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
        watched: dict[int, tuple[Location, list[Subscriber]]] = {}
        for loc, sub in rows:
            watched.setdefault(loc.id, (loc, []))[1].append(sub)
        locations = [await _check_location(session, loc, subs) for loc, subs in watched.values()]

    outcomes = [o for loc in locations for o in loc["subscribers"]]

    def sent(decision: str) -> int:
        return sum(o["decision"] == decision and o.get("status") == "sent" for o in outcomes)

    return {
        "locations_checked": len(locations),
        "location_errors": sum("error" in loc for loc in locations),
        "alerts_sent": sent("send"),
        "all_clears_sent": sent("all_clear"),
        "skipped": sum(o["decision"] == "skip" for o in outcomes),
        "failed": sum(o.get("status") == "failed" for o in outcomes),
        "locations": locations,
    }
