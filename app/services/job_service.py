"""Run the alert check once at a time across all API containers, and record every run."""

import asyncio
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db_models import JobRun, utcnow
from app.services.alert_service import run_alert_check

# Any fixed number works; every container must use the same one.
ALERT_CHECK_LOCK_ID = 727_001

# PostgreSQL advisory locks never time out on their own. A run still "running" after
# this long belonged to a process that died; a normal check takes seconds.
STALE_RUN_AFTER = timedelta(minutes=15)
INTERRUPTED_ERROR = "interrupted (process killed)"

SCHEDULED_ALERT_CHECK = "scheduled_alert_check"
MANUAL_ALERT_CHECK = "manual_alert_check"
RECENT_RUNS = 20

BOT_TOKEN_PATTERN = re.compile(r"\d{6,}:[\w-]{30,}")
URL_CREDENTIALS_PATTERN = re.compile(r"://[^/\s:@]+:[^/\s@]+@")


def redact(message: str) -> str:
    """Remove secrets from an error message before it is stored or returned."""
    for secret in (settings.telegram_bot_token.get_secret_value(), settings.admin_token):
        if len(secret) >= 8:
            message = message.replace(secret, "***")
    message = BOT_TOKEN_PATTERN.sub("***", message)
    return URL_CREDENTIALS_PATTERN.sub("://***@", message)


# Counts in the summary that mean something in the check did not work.
PROBLEM_COUNTS = ("score_errors", "failed", "trip_errors", "trip_alerts_failed", "place_errors", "place_alerts_failed")


def outcome_of(summary: dict[str, Any]) -> tuple[str, str | None]:
    """(status, error) for a check that ran to its end.

    "failed" when not one forecast could be read: nobody was being watched. "partial" when
    some forecasts or messages failed. Having no places to check is a success.
    """
    missed, scored = summary.get("score_errors", 0), summary.get("locations_scored", 0)
    if missed and not scored:
        return "failed", f"No forecast could be read for any of the {missed} places. First error: {summary.get('first_score_error')}"
    if any(summary.get(key) for key in PROBLEM_COUNTS):
        return "partial", None
    return "success", None


@asynccontextmanager
async def _alert_check_lock(session: AsyncSession) -> AsyncIterator[bool]:
    """Try to take the alert check lock; yields whether we got it.

    A session-level lock on a connection of its own: the check commits after each
    message, and every commit hands the session's connection back to the pool.
    If this process dies, PostgreSQL drops the connection and with it the lock.
    """
    async with session.bind.connect() as conn:
        got_lock = await conn.scalar(
            text("SELECT pg_try_advisory_lock(:id)"), {"id": ALERT_CHECK_LOCK_ID}
        )
        await conn.commit()
        try:
            yield bool(got_lock)
        finally:
            if got_lock:
                await conn.execute(
                    text("SELECT pg_advisory_unlock(:id)"), {"id": ALERT_CHECK_LOCK_ID}
                )
                await conn.commit()


async def _finish(
    session: AsyncSession,
    run: JobRun,
    status: str,
    summary: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    run.status = status
    run.summary = summary
    run.error = redact(error) if error else None
    run.finished_at = utcnow()
    await session.commit()


async def run_recorded_alert_check(
    session: AsyncSession, job_name: str
) -> tuple[JobRun, Exception | None]:
    """Run the alert check under a PostgreSQL advisory lock and record it in job_runs.

    Returns the job_runs row and, if the run crashed, the exception. When another run
    holds the lock, in this container or another, nothing is sent and the run is
    recorded as skipped_locked.
    """
    run = JobRun(job_name=job_name, status="running", started_at=utcnow())
    session.add(run)
    await session.commit()

    try:
        async with _alert_check_lock(session) as got_lock:
            if not got_lock:
                await _finish(session, run, "skipped_locked")
                return run, None
            try:
                summary = await run_alert_check(session)
            except Exception as exc:
                await session.rollback()
                await _finish(session, run, "failed", error=f"{type(exc).__name__}: {exc}")
                return run, exc
        status, error = outcome_of(summary)
        await _finish(session, run, status, summary=summary, error=error)
        return run, None
    except asyncio.CancelledError:
        await _record_cancelled(session, run)
        raise


async def _record_cancelled(session: AsyncSession, run: JobRun) -> None:
    """Best effort: if this fails, the startup cleanup marks the run later."""
    try:
        await session.rollback()
        await session.refresh(run)
        if run.status == "running":  # its result may have been saved just before
            await _finish(session, run, "failed", error="Cancelled because the app was stopping")
    except Exception:
        pass


async def mark_interrupted_runs(session: AsyncSession) -> int:
    """Mark runs left "running" by a killed process as failed; returns how many.

    Done only while holding the alert check lock, so a run another container is
    working on right now is never touched, and only for runs older than
    STALE_RUN_AFTER, so a run that has not reached the lock yet is left alone too.
    """
    async with _alert_check_lock(session) as got_lock:
        if not got_lock:
            return 0
        result = await session.execute(
            update(JobRun)
            .where(JobRun.status == "running", JobRun.started_at < utcnow() - STALE_RUN_AFTER)
            .values(status="failed", error=INTERRUPTED_ERROR, finished_at=utcnow())
        )
        await session.commit()
        return result.rowcount


async def recent_runs(session: AsyncSession, limit: int = RECENT_RUNS) -> list[JobRun]:
    stmt = select(JobRun).order_by(JobRun.started_at.desc(), JobRun.id.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars())


def job_run_out(run: JobRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "job_name": run.job_name,
        "status": run.status,
        "started_at": run.started_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "summary": run.summary,
        "error": run.error,
    }
