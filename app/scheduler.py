"""Runs the alert check on a timer inside the API process."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.db import SessionLocal
from app.db_models import JobRun
from app.showcase import place_missing
from app.services.job_service import MANUAL_ALERT_CHECK, SCHEDULED_ALERT_CHECK, run_recorded_alert_check

logger = logging.getLogger(__name__)

ALERT_CHECK_JOB_ID = "alert_check"
SHUTDOWN_GRACE_SECONDS = 10

# APScheduler waits for the next run with one asyncio timer, and asyncio measures time with
# a monotonic clock that stops while the computer sleeps. After a night asleep the timer
# would fire hours late. This watchdog nudges the scheduler every minute so it compares the
# due time with the real clock and starts a missed run soon after waking. coalesce=True
# makes several missed runs happen once.
WATCHDOG_SECONDS = 60.0

# Runs in progress, so shutdown can let them record that they were cancelled.
_running: set[asyncio.Task] = set()


async def scheduled_alert_check(
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
) -> None:
    task = asyncio.current_task()
    _running.add(task)
    try:
        if settings.auto_place_rivers:
            try:
                async with session_factory() as session:
                    await place_missing(session)
            except Exception:  # the check below must still run
                logger.exception("Could not place the region's rivers")
        async with session_factory() as session:
            await run_recorded_alert_check(session, SCHEDULED_ALERT_CHECK)
    finally:
        _running.discard(task)


async def last_check_started_at(session: AsyncSession) -> datetime | None:
    """When the latest alert check started, scheduled or manual, in any container."""
    return await session.scalar(
        select(func.max(JobRun.started_at)).where(JobRun.job_name.in_([SCHEDULED_ALERT_CHECK, MANUAL_ALERT_CHECK]))
    )


def first_run_time(
    now: datetime, interval: timedelta, last_check_at: datetime | None, run_on_startup: bool
) -> datetime:
    """When the first check after start-up should run.

    It follows the last recorded check, so a restart never pushes the schedule back: if a
    check is overdue (for example the API was down or restarted after a sleep), it runs now,
    once. With no recorded check, the first one waits a full interval, as before.
    """
    if run_on_startup:
        return now
    if last_check_at is None:
        return now + interval
    return max(now, last_check_at + interval)


def create_scheduler(
    session_factory: async_sessionmaker[AsyncSession] = SessionLocal,
    last_check_at: datetime | None = None,
) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    interval = timedelta(hours=settings.alert_check_interval_hours)
    scheduler.add_job(
        scheduled_alert_check,
        IntervalTrigger(hours=settings.alert_check_interval_hours),
        kwargs={"session_factory": session_factory},
        id=ALERT_CHECK_JOB_ID,
        max_instances=1,  # never two runs at once in this process
        coalesce=True,  # runs missed while the computer slept happen once, not many times
        misfire_grace_time=None,  # a late run still runs
        next_run_time=first_run_time(datetime.now(UTC), interval, last_check_at, settings.run_check_on_startup),
    )
    return scheduler


async def _watchdog(scheduler: AsyncIOScheduler, every: float) -> None:
    while True:
        await asyncio.sleep(every)
        if scheduler.running:
            scheduler.wakeup()


def start_scheduler(scheduler: AsyncIOScheduler, watchdog_seconds: float = WATCHDOG_SECONDS) -> None:
    """Start the timer and the watchdog that catches up after the computer sleeps."""
    scheduler.start()
    scheduler._flood_watchdog = asyncio.create_task(_watchdog(scheduler, watchdog_seconds))


def next_run_at(scheduler: AsyncIOScheduler | None) -> datetime | None:
    job = scheduler.get_job(ALERT_CHECK_JOB_ID) if scheduler else None
    return job.next_run_time if job else None


async def stop_scheduler(scheduler: AsyncIOScheduler) -> None:
    """Stop the timer. A run in progress is cancelled and records itself as failed."""
    watchdog = getattr(scheduler, "_flood_watchdog", None)
    if watchdog:
        watchdog.cancel()
    scheduler.shutdown(wait=False)
    if _running:
        await asyncio.wait(set(_running), timeout=SHUTDOWN_GRACE_SECONDS)
