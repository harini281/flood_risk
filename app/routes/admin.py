from collections import Counter
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.security import mask_email
from app.alerts.telegram import TelegramNotConfiguredError, is_configured
from app.auth import require_admin, require_server_key
from app.config import settings
from app.db import get_session
from app.db_models import (
    AlertSent,
    JobRun,
    Location,
    LocationRisk,
    PlaceAlertSent,
    PropertyReport,
    SavedProperty,
    Subscriber,
    TelegramChat,
    Trip,
    TripAlertSent,
    TripStop,
    User,
    UserPlace,
    UserSession,
    utcnow,
)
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


@router.get("/telegram/chats", dependencies=[Depends(require_server_key)])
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
    run, _ = await run_recorded_alert_check(session, MANUAL_ALERT_CHECK)
    if run.status == "skipped_locked":
        raise HTTPException(
            status_code=409, detail="Another alert check is running; nothing was sent"
        )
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


# --- the admin dashboard ----------------------------------------------------------------

ALERT_DAYS = 14
LEVEL_ORDER = ("Severe", "High", "Elevated", "Low")
# Where alerts come from: the shared rivers, people's saved places, and their trips.
ALERT_TABLES = (("River", AlertSent), ("Saved place", PlaceAlertSent), ("Trip", TripAlertSent))


@router.get("/overview")
async def overview(request: Request, session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Totals for the admin dashboard. Counts only: no emails, addresses or places people saved."""
    now = utcnow()
    week = now - timedelta(days=7)

    async def count(model, *where) -> int:
        return int(await session.scalar(select(func.count()).select_from(model).where(*where)) or 0)

    levels = dict((await session.execute(select(LocationRisk.level, func.count()).group_by(LocationRisk.level))).all())
    locations = await count(Location)

    first = (now - timedelta(days=ALERT_DAYS - 1)).date()
    per_day: Counter[tuple[str, str]] = Counter()
    for _, table in ALERT_TABLES:
        day = func.date(func.timezone("UTC", table.sent_at))
        rows = await session.execute(
            select(day, table.status, func.count()).where(day >= first, table.kind != "test").group_by(day, table.status)
        )
        for when, status, n in rows:
            per_day[(when.isoformat(), status)] += n
    dates = [(first + timedelta(days=i)).isoformat() for i in range(ALERT_DAYS)]

    last = (await session.scalars(select(JobRun).order_by(JobRun.started_at.desc()).limit(1))).first()
    checks = JobRun.started_at >= week
    scheduler = getattr(request.app.state, "scheduler", None)
    next_run = next_run_at(scheduler)
    return {
        "computed_at": now.isoformat(),
        "locations": {
            "total": locations,
            "confirmed": await count(Location, Location.river_confirmed.is_(True)),
            "levels": {**{name: levels.get(name, 0) for name in LEVEL_ORDER}, "Not checked": locations - sum(levels.values())},
        },
        "users": {
            "total": await count(User),
            "new_7d": await count(User, User.created_at >= week),
            "verified": await count(User, User.email_verified_at.is_not(None)),
            "telegram_linked": await count(User, User.telegram_chat_id.is_not(None)),
            "admins": await count(User, User.is_admin.is_(True)),
            "signed_in": int(await session.scalar(
                select(func.count(func.distinct(UserSession.user_id))).where(UserSession.expires_at > now)) or 0),
        },
        "saved": {
            "properties": await count(SavedProperty),
            "reports": await count(PropertyReport),
            "places": await count(UserPlace),
            "trips": await count(Trip),
        },
        "alerts": {
            "days": [{"date": d, "sent": per_day[(d, "sent")], "failed": per_day[(d, "failed")]} for d in dates],
        },
        "system": {
            "scheduler_enabled": scheduler is not None,
            "next_check_at": next_run.isoformat() if next_run else None,
            "last_check": job_run_out(last) if last else None,
            "checks_7d": await count(JobRun, checks),
            "failed_checks_7d": await count(JobRun, checks, JobRun.status == "failed"),
            "telegram_ready": is_configured(),
            "email_ready": bool(settings.smtp_host),
        },
    }


@router.get("/watchlist")
async def watchlist(session: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    """Every place on the shared map: its latest level, when it was checked, and its subscribers."""
    subscribers = (
        select(Subscriber.location_id, func.count().label("n"))
        .where(Subscriber.active.is_(True)).group_by(Subscriber.location_id).subquery()
    )
    rows = await session.execute(
        select(Location, LocationRisk, subscribers.c.n)
        .outerjoin(LocationRisk, LocationRisk.location_id == Location.id)
        .outerjoin(subscribers, subscribers.c.location_id == Location.id)
        .order_by(Location.name, Location.id)
    )
    return [
        {
            "id": loc.id, "name": " ".join(loc.name.split()), "river_confirmed": loc.river_confirmed,
            "on_map": loc.river_confirmed and loc.kind == "showcase",
            "lat": loc.requested_lat, "lon": loc.requested_lon,
            "level": risk.level if risk else None, "risk_date": risk.risk_date.isoformat() if risk else None,
            "checked_at": risk.scored_at.isoformat() if risk else None, "subscribers": n or 0,
        }
        for loc, risk, n in rows
    ]


@router.get("/alerts")
async def alerts(session: AsyncSession = Depends(get_session)) -> list[dict[str, Any]]:
    """The last 50 alerts of every kind, newest first. Never says who received one, or names a
    place or trip that belongs to someone."""
    names = dict((await session.execute(select(Location.id, Location.name))).all())
    out = []
    for source, table in ALERT_TABLES:
        rows = await session.scalars(select(table).order_by(table.sent_at.desc()).limit(50))
        out += [
            {
                "source": source, "name": names.get(a.location_id) if table is AlertSent else None, "kind": a.kind,
                "level": a.level, "risk_date": a.risk_date.isoformat() if a.risk_date else None, "status": a.status,
                "sent_at": a.sent_at.isoformat(),
            }
            for a in rows
        ]
    return sorted(out, key=lambda a: a["sent_at"], reverse=True)[:50]


@router.get("/users")
async def users(
    page: int = Query(1, ge=1, le=10_000), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    """Accounts, newest first, 25 a page. Emails are masked, and what people saved is only counted."""
    size = 25

    def owned(model):
        return select(func.count()).select_from(model).where(model.user_id == User.id).correlate(User).scalar_subquery()

    last_sign_in = (
        select(func.max(UserSession.created_at)).where(UserSession.user_id == User.id).correlate(User).scalar_subquery()
    )
    rows = await session.execute(
        select(User, owned(SavedProperty), owned(UserPlace), owned(Trip), last_sign_in)
        .order_by(User.id.desc()).limit(size).offset((page - 1) * size)
    )
    return {
        "total": int(await session.scalar(select(func.count()).select_from(User)) or 0),
        "page": page,
        "page_size": size,
        "users": [
            {
                "id": u.id, "email": mask_email(u.email), "is_admin": u.is_admin,
                "verified": u.email_verified_at is not None, "telegram_linked": u.telegram_chat_id is not None,
                "properties": properties, "places": places, "trips": trips, "created_at": u.created_at.isoformat(),
                "last_sign_in": seen.isoformat() if seen else None,
            }
            for u, properties, places, trips, seen in rows
        ],
    }
