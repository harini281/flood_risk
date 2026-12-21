from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal, engine
from app.db_models import Base
from app.scheduler import create_scheduler, stop_scheduler
from app.services.job_service import mark_interrupted_runs
from app.routes import admin, forecast, locations, public, risk, rivers, subscribers, thresholds


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Alembic migrations will replace this later.
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        await conn.run_sync(Base.metadata.create_all)
        # create_all does not add columns to tables that already exist.
        await conn.execute(
            text(
                "ALTER TABLE locations ADD COLUMN IF NOT EXISTS "
                "river_confirmed boolean NOT NULL DEFAULT false"
            )
        )
    async with SessionLocal() as session:
        await mark_interrupted_runs(session)
    scheduler = create_scheduler() if settings.scheduler_enabled else None
    if scheduler:
        scheduler.start()
    app.state.scheduler = scheduler
    try:
        yield
    finally:
        if scheduler:
            await stop_scheduler(scheduler)
        await engine.dispose()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    # GET for the public pages; POST and the admin header for the dashboard's admin page.
    allow_methods=["GET", "POST"],
    allow_headers=["X-Admin-Token", "Content-Type"],
)
app.include_router(forecast.router)
app.include_router(thresholds.router)
app.include_router(risk.router)
app.include_router(rivers.router)
app.include_router(locations.router)
app.include_router(subscribers.router)
app.include_router(admin.router)
app.include_router(public.router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Liveness check that also reports whether the database is reachable."""
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception:
        db_status = "unavailable"
    return {"status": "ok", "database": db_status}
