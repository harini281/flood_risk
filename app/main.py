from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal, engine
from app import production
from app.ratelimit import RateLimit
from app.schema import migrate
from app.scheduler import create_scheduler, last_check_started_at, start_scheduler, stop_scheduler
from app.services.job_service import mark_interrupted_runs
from app.routes import accounts, admin, explore, forecast, locations, me, my_properties, property, public, risk, rivers, subscribers, thresholds, trips


@asynccontextmanager
async def lifespan(app: FastAPI):
    production.check(settings, "api")  # stops with a clear message if a secret is missing
    # Alembic migrations; never drops data (app/schema.py).
    await migrate(engine)
    async with SessionLocal() as session:
        await mark_interrupted_runs(session)
        last_check_at = await last_check_started_at(session)
    scheduler = create_scheduler(last_check_at=last_check_at) if settings.scheduler_enabled else None
    if scheduler:
        start_scheduler(scheduler)
    app.state.scheduler = scheduler
    try:
        yield
    finally:
        if scheduler:
            await stop_scheduler(scheduler)
        await engine.dispose()


# Production hides the interactive docs unless API_DOCS=true.
_docs = settings.docs_enabled
app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    # Cookies for signed-in users; the CSRF header for their changes; the admin header
    # for the admin page.
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["X-Admin-Token", "Content-Type", "X-CSRF-Token"],
)
# Each of these calls the forecast provider, so one visitor may not use up everyone's share.
raw_rate_limit = RateLimit(20, 60)
raw_limit = [Depends(raw_rate_limit)]
app.include_router(forecast.router, dependencies=raw_limit)
app.include_router(thresholds.router, dependencies=raw_limit)
app.include_router(risk.router, dependencies=raw_limit)
app.include_router(rivers.router, dependencies=raw_limit)
app.include_router(locations.router)
app.include_router(subscribers.router)
app.include_router(admin.router)
app.include_router(public.router)
app.include_router(explore.router)
app.include_router(property.router)
app.include_router(accounts.router)
app.include_router(me.router)
app.include_router(my_properties.router)
app.include_router(trips.router)


@app.get("/health", tags=["health"])
async def health() -> JSONResponse:
    """503 when the database cannot be reached, because no page or alert works without it."""
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "unavailable", "database": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ok", "database": "ok"})
