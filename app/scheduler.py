"""Runs the alert check on a timer inside the API process."""

import asyncio
from datetime import UTC, datetime
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.db import SessionLocal
from app.services.job_service import SCHEDULED_ALERT_CHECK, run_recorded_alert_check

ALERT_CHECK_JOB_ID = "alert_check"
SHUTDOWN_GRACE_SECONDS = 10

# Runs in progress, so shutdown can let them record that they were cancelled.
_running: set[asyncio.Task] = set()


async def scheduled_alert_check(
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> None:
    task = asyncio.current_task()
    _running.add(task)
    try:
        async with session_factory() as session:
            await run_recorded_alert_check(session, SCHEDULED_ALERT_CHECK)
    finally:
        _running.discard(task)


def create_scheduler(
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    options: dict[str, Any] = {}
    if settings.run_check_on_startup:
        options["next_run_time"] = datetime.now(UTC)
    scheduler.add_job(
        scheduled_alert_check,
        IntervalTrigger(hours=settings.alert_check_interval_hours),
        kwargs={"session_factory": session_factory},
        id=ALERT_CHECK_JOB_ID,
        max_instances=1,  # never two runs at once in this process
        coalesce=True,  # runs missed while the computer slept happen once, not many times
        misfire_grace_time=None,  # a late run still runs
        **options,
    )
    return scheduler


def next_run_at(scheduler: AsyncIOScheduler | None) -> datetime | None:
    job = scheduler.get_job(ALERT_CHECK_JOB_ID) if scheduler else None
    return job.next_run_time if job else None


async def stop_scheduler(scheduler: AsyncIOScheduler) -> None:
    """Stop the timer. A run in progress is cancelled and records itself as failed."""
    scheduler.shutdown(wait=False)
    if _running:
        await asyncio.wait(set(_running), timeout=SHUTDOWN_GRACE_SECONDS)
