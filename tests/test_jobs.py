import asyncio
from datetime import UTC, datetime, timedelta

import pytest
import respx
from pydantic import SecretStr
from sqlalchemy import select, text

from app import scheduler as scheduler_module
from app.config import settings
from app.db_models import AlertSent, JobRun, utcnow
from app.main import app
from app.services import job_service
from app.services.job_service import (
    ALERT_CHECK_LOCK_ID,
    INTERRUPTED_ERROR,
    STALE_RUN_AFTER,
    mark_interrupted_runs,
    run_recorded_alert_check,
)
from tests.test_alert_service import (  # noqa: F401  (fixtures are found by name)
    ADMIN,
    _mock_flood,
    _mock_send,
    _subscribe,
    tokens,
    watched,
)


async def _runs(session_factory) -> list[JobRun]:
    async with session_factory() as session:
        return list((await session.execute(select(JobRun).order_by(JobRun.id))).scalars())


async def _sent(session_factory) -> list[AlertSent]:
    async with session_factory() as session:
        return list((await session.execute(select(AlertSent))).scalars())


# --- recording runs -------------------------------------------------------------


@pytest.mark.asyncio
async def test_manual_run_is_recorded_with_success_and_summary(client, session_factory, watched):
    await _subscribe(session_factory, watched, "111")
    with respx.mock(assert_all_called=False) as mock:
        _mock_flood(mock, 150.0)
        _mock_send(mock)
        resp = await client.post("/admin/alerts/run", headers=ADMIN)

    assert resp.status_code == 200
    [run] = await _runs(session_factory)
    assert resp.json()["job_run_id"] == run.id
    assert (run.job_name, run.status, run.error) == ("manual_alert_check", "success", None)
    assert run.finished_at >= run.started_at
    assert run.summary["alerts_sent"] == 1
    assert run.summary["locations"][0]["highest"]["level"] == "High"


@pytest.mark.asyncio
async def test_failing_run_is_recorded_as_failed_with_error(client, session_factory, monkeypatch):
    async def boom(session):
        raise RuntimeError("forecast store exploded")

    monkeypatch.setattr(job_service, "run_alert_check", boom)
    resp = await client.post("/admin/alerts/run", headers=ADMIN)

    assert resp.status_code == 500
    [run] = await _runs(session_factory)
    assert run.status == "failed"
    assert run.error == "RuntimeError: forecast store exploded"
    assert run.summary is None
    assert run.finished_at is not None


@pytest.mark.parametrize(
    ("summary", "status"),
    [
        ({"locations_scored": 16, "score_errors": 0}, "success"),
        ({"locations_scored": 0, "score_errors": 0}, "success"),  # nothing to check yet
        ({"locations_scored": 15, "score_errors": 1}, "partial"),
        ({"locations_scored": 0, "score_errors": 16, "first_score_error": "timeout"}, "failed"),
        ({"locations_scored": 16, "failed": 1}, "partial"),  # a message could not be sent
        ({"locations_scored": 16, "place_errors": 2}, "partial"),
    ],
)
def test_a_check_is_a_success_only_if_everything_worked(summary, status):
    got, error = job_service.outcome_of(summary)
    assert got == status and (error is not None) == (status == "failed")


@pytest.mark.asyncio
async def test_run_without_telegram_token_still_scores_and_is_recorded(
    client, session_factory, monkeypatch
):
    monkeypatch.setattr(settings, "telegram_bot_token", type(settings.telegram_bot_token)(""))
    resp = await client.post("/admin/alerts/run", headers=ADMIN)
    assert resp.status_code == 200
    [run] = await _runs(session_factory)
    assert run.status == "success"
    assert run.summary["telegram_ready"] is False


@pytest.mark.asyncio
async def test_run_is_skipped_while_another_holds_the_lock(client, session_factory, watched):
    await _subscribe(session_factory, watched, "111")
    async with session_factory() as other_container:
        conn = await other_container.connection()
        await conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": ALERT_CHECK_LOCK_ID})
        with respx.mock(assert_all_called=False) as mock:
            _mock_flood(mock, 400.0)
            send = _mock_send(mock)
            resp = await client.post("/admin/alerts/run", headers=ADMIN)
            assert not send.called
        await conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": ALERT_CHECK_LOCK_ID})

    assert resp.status_code == 409
    [run] = await _runs(session_factory)
    assert (run.status, run.summary, run.error) == ("skipped_locked", None, None)
    assert await _sent(session_factory) == []


@pytest.mark.asyncio
async def test_lock_is_released_after_success_and_failure(session_factory, monkeypatch):
    async def boom(session):
        raise RuntimeError("boom")

    async def ok(session):
        return {"alerts_sent": 0}

    for check in (boom, ok, ok):
        monkeypatch.setattr(job_service, "run_alert_check", check)
        async with session_factory() as session:
            await run_recorded_alert_check(session, "manual_alert_check")
    assert [r.status for r in await _runs(session_factory)] == ["failed", "success", "success"]


@pytest.mark.asyncio
async def test_scheduled_run_is_recorded_under_its_own_name(session_factory, monkeypatch):
    async def ok(session):
        return {"alerts_sent": 0}

    monkeypatch.setattr(job_service, "run_alert_check", ok)
    await scheduler_module.scheduled_alert_check(session_factory)
    [run] = await _runs(session_factory)
    assert (run.job_name, run.status, run.summary) == (
        "scheduled_alert_check",
        "success",
        {"alerts_sent": 0},
    )


@pytest.mark.asyncio
async def test_run_cancelled_at_shutdown_is_recorded_and_unlocks(session_factory, monkeypatch):
    started = asyncio.Event()

    async def slow(session):
        started.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(job_service, "run_alert_check", slow)
    task = asyncio.create_task(scheduler_module.scheduled_alert_check(session_factory))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    [run] = await _runs(session_factory)
    assert run.status == "failed"
    assert "Cancelled" in run.error
    async with session_factory() as session:
        free = await session.scalar(
            text("SELECT pg_try_advisory_lock(:id)"), {"id": ALERT_CHECK_LOCK_ID}
        )
        await session.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": ALERT_CHECK_LOCK_ID})
    assert free is True


# --- GET /admin/jobs ------------------------------------------------------------


@pytest.mark.asyncio
async def test_jobs_lists_last_20_newest_first(client, session_factory):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    async with session_factory() as session:
        for i in range(25):
            session.add(
                JobRun(
                    job_name="scheduled_alert_check",
                    started_at=start + timedelta(hours=6 * i),
                    finished_at=start + timedelta(hours=6 * i, minutes=1),
                    status="success",
                    summary={"n": i},
                )
            )
        await session.commit()

    resp = await client.get("/admin/jobs", headers=ADMIN)
    assert resp.status_code == 200
    body = resp.json()
    assert [r["summary"]["n"] for r in body["runs"]] == list(range(24, 4, -1))
    assert body["scheduler_enabled"] is False
    assert body["next_run_at"] is None


@pytest.mark.asyncio
async def test_jobs_shows_next_scheduled_run(client, monkeypatch):
    monkeypatch.setattr(settings, "alert_check_interval_hours", 6)
    scheduler = scheduler_module.create_scheduler()
    scheduler.start(paused=True)
    monkeypatch.setattr(app.state, "scheduler", scheduler, raising=False)
    try:
        body = (await client.get("/admin/jobs", headers=ADMIN)).json()
    finally:
        scheduler.shutdown(wait=False)

    next_run = datetime.fromisoformat(body["next_run_at"])
    assert body["scheduler_enabled"] is True
    assert abs(next_run - (utcnow() + timedelta(hours=6))) < timedelta(minutes=1)


@pytest.mark.asyncio
@pytest.mark.parametrize(("headers", "expected"), [({}, 401), ({"X-Admin-Token": "wrong"}, 403)])
async def test_jobs_needs_admin_token(client, headers, expected):
    assert (await client.get("/admin/jobs", headers=headers)).status_code == expected


# --- scheduler setup ------------------------------------------------------------


def test_tests_run_with_the_scheduler_and_startup_check_disabled():
    assert settings.scheduler_enabled is False
    assert settings.run_check_on_startup is False


@pytest.mark.asyncio
@pytest.mark.parametrize("on_startup", [False, True])
async def test_scheduler_job_settings(monkeypatch, on_startup):
    monkeypatch.setattr(settings, "alert_check_interval_hours", 3)
    monkeypatch.setattr(settings, "run_check_on_startup", on_startup)
    scheduler = scheduler_module.create_scheduler()
    scheduler.start(paused=True)
    try:
        job = scheduler.get_job(scheduler_module.ALERT_CHECK_JOB_ID)
        assert (job.max_instances, job.coalesce) == (1, True)
        assert job.trigger.interval == timedelta(hours=3)
        expected = utcnow() + (timedelta(0) if on_startup else timedelta(hours=3))
        assert abs(job.next_run_time - expected) < timedelta(minutes=1)
    finally:
        scheduler.shutdown(wait=False)


# --- failures: no secrets, and the schedule carries on --------------------------


@pytest.mark.asyncio
async def test_failed_run_error_has_no_secrets(session_factory, monkeypatch):
    token = "1234567890:AAFake-secret-telegram-token-abcdefghij"
    monkeypatch.setattr(settings, "telegram_bot_token", SecretStr(token))
    monkeypatch.setattr(settings, "admin_token", "admin-secret-value-123")

    async def leaky(session):
        raise RuntimeError(
            f"POST https://api.telegram.org/bot{token}/sendMessage failed; "
            "admin token admin-secret-value-123; "
            "db postgresql+asyncpg://flood:hunter2@db:5432/flood; "
            "other bot 987654321:BBanother-token-that-is-long-enough"
        )

    monkeypatch.setattr(job_service, "run_alert_check", leaky)
    async with session_factory() as session:
        run, exc = await run_recorded_alert_check(session, "manual_alert_check")

    assert run.status == "failed"
    assert run.finished_at is not None
    assert run.error.startswith("RuntimeError: POST https://api.telegram.org/bot***/sendMessage")
    for secret in (token, "admin-secret-value-123", "hunter2", "BBanother-token"):
        assert secret not in run.error
    [saved] = await _runs(session_factory)
    assert saved.error == run.error


@pytest.mark.asyncio
async def test_next_scheduled_run_still_happens_after_a_failure(session_factory, monkeypatch):
    calls = 0

    async def fail_then_succeed(session):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("first run fails")
        return {"alerts_sent": 0}

    monkeypatch.setattr(job_service, "run_alert_check", fail_then_succeed)
    monkeypatch.setattr(settings, "alert_check_interval_hours", 0.5 / 3600)  # every 0.5 s
    monkeypatch.setattr(settings, "run_check_on_startup", True)
    scheduler = scheduler_module.create_scheduler(session_factory)
    scheduler.start()
    try:
        for _ in range(100):
            done = [r for r in await _runs(session_factory) if r.status != "running"]
            if len(done) >= 2:
                break
            await asyncio.sleep(0.1)
        assert scheduler.get_job(scheduler_module.ALERT_CHECK_JOB_ID).next_run_time is not None
    finally:
        await scheduler_module.stop_scheduler(scheduler)

    runs = await _runs(session_factory)
    assert [r.status for r in runs[:2]] == ["failed", "success"]
    assert all(r.job_name == "scheduled_alert_check" for r in runs)


# --- startup cleanup ------------------------------------------------------------


async def _add_run(session_factory, status: str, age: timedelta) -> int:
    async with session_factory() as session:
        run = JobRun(job_name="scheduled_alert_check", status=status, started_at=utcnow() - age)
        session.add(run)
        await session.commit()
        return run.id


@pytest.mark.asyncio
async def test_startup_marks_old_running_rows_as_interrupted(session_factory):
    stale = await _add_run(session_factory, "running", STALE_RUN_AFTER + timedelta(minutes=1))
    fresh = await _add_run(session_factory, "running", timedelta(minutes=1))
    done = await _add_run(session_factory, "success", timedelta(hours=3))

    async with session_factory() as session:
        assert await mark_interrupted_runs(session) == 1

    runs = {r.id: r for r in await _runs(session_factory)}
    assert (runs[stale].status, runs[stale].error) == ("failed", "interrupted (process killed)")
    assert runs[stale].error == INTERRUPTED_ERROR
    assert runs[stale].finished_at is not None
    assert (runs[fresh].status, runs[fresh].error) == ("running", None)
    assert (runs[done].status, runs[done].error) == ("success", None)


@pytest.mark.asyncio
async def test_startup_leaves_a_run_alone_while_another_container_holds_the_lock(session_factory):
    stale = await _add_run(session_factory, "running", timedelta(hours=2))
    async with session_factory() as other_container:
        conn = await other_container.connection()
        await conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": ALERT_CHECK_LOCK_ID})
        async with session_factory() as session:
            assert await mark_interrupted_runs(session) == 0
        await conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": ALERT_CHECK_LOCK_ID})

    [run] = await _runs(session_factory)
    assert (run.id, run.status, run.error) == (stale, "running", None)


@pytest.mark.asyncio
async def test_run_cancelled_while_saving_its_result_is_not_left_running(
    session_factory, monkeypatch
):
    async def ok(session):
        return {"alerts_sent": 0}

    real_finish = job_service._finish
    calls = 0

    async def cancelled_on_success(session, run, status, **kwargs):
        nonlocal calls
        calls += 1
        if status == "success" and calls == 1:
            raise asyncio.CancelledError
        await real_finish(session, run, status, **kwargs)

    monkeypatch.setattr(job_service, "run_alert_check", ok)
    monkeypatch.setattr(job_service, "_finish", cancelled_on_success)
    with pytest.raises(asyncio.CancelledError):
        await scheduler_module.scheduled_alert_check(session_factory)

    [run] = await _runs(session_factory)
    assert (run.status, run.error) == ("failed", "Cancelled because the app was stopping")


# --- missed runs after sleep or restart -------------------------------------------


NOW = datetime(2026, 12, 24, 3, 0, tzinfo=UTC)
SIX_HOURS = timedelta(hours=6)


@pytest.mark.parametrize(
    ("last_check_at", "on_startup", "expected"),
    [
        (None, False, NOW + SIX_HOURS),  # nothing recorded yet: wait a full interval, as before
        (NOW - timedelta(hours=2), False, NOW + timedelta(hours=4)),  # a restart keeps the schedule
        (NOW - timedelta(hours=12), False, NOW),  # overdue: run now, once
        (NOW - timedelta(days=3), False, NOW),  # many runs missed: still one run now
        (NOW - timedelta(hours=2), True, NOW),  # RUN_CHECK_ON_STARTUP still forces a run
    ],
)
def test_first_run_follows_the_last_recorded_check(last_check_at, on_startup, expected):
    assert scheduler_module.first_run_time(NOW, SIX_HOURS, last_check_at, on_startup) == expected


@pytest.mark.asyncio
async def test_last_check_counts_scheduled_and_manual_runs_only(session_factory):
    async with session_factory() as session:
        assert await scheduler_module.last_check_started_at(session) is None
        session.add_all(
            [
                JobRun(job_name="scheduled_alert_check", status="success", started_at=NOW - timedelta(hours=9)),
                JobRun(job_name="manual_alert_check", status="failed", started_at=NOW - timedelta(hours=3)),
                JobRun(job_name="something_else", status="success", started_at=NOW),
            ]
        )
        await session.commit()
        assert await scheduler_module.last_check_started_at(session) == NOW - timedelta(hours=3)


async def _scheduler_with_frozen_timer(session_factory, monkeypatch, watchdog_seconds):
    """A check due in half a second, with APScheduler's own timer switched off.

    That is what a sleeping computer looks like to the scheduler: asyncio's clock stopped,
    so its timer will not fire until long after the run was due by the wall clock.
    """
    monkeypatch.setattr(job_service, "run_alert_check", lambda session: _ok())
    monkeypatch.setattr(settings, "alert_check_interval_hours", 1)
    monkeypatch.setattr(settings, "run_check_on_startup", False)
    due_soon = utcnow() - timedelta(hours=1) + timedelta(seconds=0.5)
    scheduler = scheduler_module.create_scheduler(session_factory, last_check_at=due_soon)
    scheduler._start_timer = lambda wait_seconds: None
    if watchdog_seconds is None:
        scheduler.start()
    else:
        scheduler_module.start_scheduler(scheduler, watchdog_seconds=watchdog_seconds)
    return scheduler


async def _ok():
    return {"alerts_sent": 0}


async def _finished_runs(session_factory, wait: float) -> list[JobRun]:
    await asyncio.sleep(wait)
    return [r for r in await _runs(session_factory) if r.status != "running"]


@pytest.mark.asyncio
async def test_without_the_watchdog_a_frozen_timer_misses_the_run(session_factory, monkeypatch):
    # Control: shows the test reproduces the bug.
    scheduler = await _scheduler_with_frozen_timer(session_factory, monkeypatch, watchdog_seconds=None)
    try:
        assert await _finished_runs(session_factory, wait=1.5) == []
    finally:
        await scheduler_module.stop_scheduler(scheduler)


@pytest.mark.asyncio
async def test_watchdog_runs_a_missed_check_once_after_waking(session_factory, monkeypatch):
    scheduler = await _scheduler_with_frozen_timer(session_factory, monkeypatch, watchdog_seconds=0.1)
    try:
        runs = await _finished_runs(session_factory, wait=1.5)
        next_run = scheduler.get_job(scheduler_module.ALERT_CHECK_JOB_ID).next_run_time
    finally:
        await scheduler_module.stop_scheduler(scheduler)

    assert [(r.job_name, r.status) for r in runs] == [("scheduled_alert_check", "success")]  # once, not several
    assert abs(next_run - (utcnow() + timedelta(hours=1))) < timedelta(minutes=1)  # back on schedule


@pytest.mark.asyncio
async def test_stopping_the_scheduler_stops_the_watchdog(monkeypatch):
    monkeypatch.setattr(settings, "alert_check_interval_hours", 1)
    scheduler = scheduler_module.create_scheduler()
    scheduler_module.start_scheduler(scheduler, watchdog_seconds=0.05)
    watchdog = scheduler._flood_watchdog
    await scheduler_module.stop_scheduler(scheduler)
    await asyncio.sleep(0.1)
    assert watchdog.cancelled() or watchdog.done()
