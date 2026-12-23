from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.telegram import TelegramNotConfiguredError
from app.auth import require_admin
from app.db import get_session
from app.db_models import Location, Subscriber, TelegramChat, Trip, TripStop, User
from app.scheduler import next_run_at
from app.services.alert_service import send_test_alert
from app.services.job_service import (
    MANUAL_ALERT_CHECK,
    job_run_out,
    recent_runs,
    run_recorded_alert_check,
)

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class TestAlertRequest(BaseModel):
    subscriber_id: int


@router.get("/telegram/chats")
async def telegram_chats(session: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    """Chats that have written to the bot, newest first, to find a chat id.

    The bot worker records them; this endpoint never calls Telegram, because only the
    worker may read the bot's updates.
    """
    rows = (
        await session.execute(select(TelegramChat).order_by(TelegramChat.last_seen_at.desc()).limit(50))
    ).scalars()
    return [
        {"chat_id": int(c.chat_id) if c.chat_id.lstrip("-").isdigit() else c.chat_id,
         "first_name": c.first_name, "text": c.last_text, "last_seen_at": c.last_seen_at.isoformat()}
        for c in rows
    ]


@router.get("/usage")
async def usage(session: AsyncSession = Depends(get_session)) -> dict[str, int]:
    """Accounts and trips: counts only, never emails, places or dates."""

    async def count(query) -> int:
        return int((await session.execute(query)).scalar_one())

    return {
        "users": await count(select(func.count()).select_from(User)),
        "users_verified": await count(select(func.count()).select_from(User).where(User.email_verified_at.is_not(None))),
        "users_telegram_linked": await count(select(func.count()).select_from(User).where(User.telegram_chat_id.is_not(None))),
        "trips": await count(select(func.count()).select_from(Trip)),
        "trips_with_alerts": await count(select(func.count()).select_from(Trip).where(Trip.alerts_enabled.is_(True))),
        "trip_stops": await count(select(func.count()).select_from(TripStop)),
    }


@router.get("/subscriber-counts")
async def subscriber_counts(session: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    """How many subscribers each location has: counts only, never contacts."""
    active = Subscriber.active.is_(True)
    rows = await session.execute(
        select(
            Location.id,
            Location.name,
            Location.river_confirmed,
            func.count(case((active & (Subscriber.channel == "telegram"), 1))),
            func.count(case((active & (Subscriber.channel == "email"), 1))),
            func.count(case((Subscriber.active.is_(False), 1))),
        )
        .outerjoin(Subscriber, Subscriber.location_id == Location.id)
        .group_by(Location.id)
        .order_by(Location.id)
    )
    return [
        {"location_id": loc_id, "name": " ".join(name.split()), "river_confirmed": confirmed,
         "active_telegram": telegram, "active_email": email, "stopped": stopped}
        for loc_id, name, confirmed, telegram, email, stopped in rows
    ]


@router.post("/alerts/run")
async def run_alerts(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Check every watched location now and send any alerts that are due.

    Recorded in job_runs like a scheduled run.
    """
    run, exc = await run_recorded_alert_check(session, MANUAL_ALERT_CHECK)
    if run.status == "skipped_locked":
        raise HTTPException(
            status_code=409, detail="Another alert check is running; nothing was sent"
        )
    if isinstance(exc, TelegramNotConfiguredError):
        raise HTTPException(status_code=503, detail=str(exc))
    if run.status == "failed":
        raise HTTPException(status_code=500, detail=f"Alert check failed: {run.error}")
    return {"job_run_id": run.id, **run.summary}


@router.get("/jobs")
async def jobs(request: Request, session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """The last 20 job runs, newest first, and when the next scheduled check runs."""
    scheduler = getattr(request.app.state, "scheduler", None)
    next_run = next_run_at(scheduler)
    return {
        "scheduler_enabled": scheduler is not None,
        "next_run_at": next_run.isoformat() if next_run else None,
        "runs": [job_run_out(r) for r in await recent_runs(session)],
    }


@router.post("/alerts/test")
async def test_alert(
    body: TestAlertRequest, session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Send a clearly marked test message to one subscriber."""
    sub = await session.get(Subscriber, body.subscriber_id)
    if sub is None:
        raise HTTPException(status_code=404, detail=f"Subscriber {body.subscriber_id} not found")
    if sub.channel != "telegram" or not sub.active:
        raise HTTPException(status_code=409, detail="Not an active Telegram subscriber")
    loc = await session.get(Location, sub.location_id)
    try:
        row = await send_test_alert(session, sub, loc)
    except TelegramNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if row.status == "failed":
        raise HTTPException(status_code=502, detail=row.error)
    return {"subscriber_id": sub.id, "kind": row.kind, "status": row.status}
