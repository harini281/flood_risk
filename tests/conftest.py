"""Shared fixtures for API tests.

API tests run against a separate "flood_test" database on the same Postgres
server, so they never touch real data. Run them inside the api container:
    docker compose exec api python -m pytest
"""

import os
from collections.abc import AsyncIterator

# Before the app settings load: tests never start the background scheduler.
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["RUN_CHECK_ON_STARTUP"] = "false"
os.environ["SNAPSHOT_EXTRAS_ENABLED"] = "false"
os.environ["SCORE_SPACING_SECONDS"] = "0"
# Most tests use places in several countries; test_us_region.py covers MAP_REGION=US.
os.environ["MAP_REGION"] = "WORLD"
os.environ["AUTO_PLACE_RIVERS"] = "false"

import asyncpg
import httpx
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.db import get_session
from app.db_models import Base, Location, geog_point
from app.main import app, raw_rate_limit

# Set TEST_DB_NAME to run database test files in parallel, one database each.
TEST_DB_NAME = os.environ.get("TEST_DB_NAME", "flood_test")


async def _ensure_test_database() -> None:
    url = make_url(settings.database_url)
    conn = await asyncpg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        database="postgres",
    )
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB_NAME)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{TEST_DB_NAME}"')
    finally:
        await conn.close()


@pytest_asyncio.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Fresh, empty tables in the test database for each test."""
    await _ensure_test_database()
    engine = create_async_engine(
        make_url(settings.database_url).set(database=TEST_DB_NAME), poolclass=NullPool
    )
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest_asyncio.fixture
async def client(session_factory) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client that calls the app in-process, using the test database."""

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    raw_rate_limit.reset()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def location_id(session_factory) -> int:
    """A saved location, inserted directly so no river lookup is needed."""
    async with session_factory() as session:
        loc = Location(
            name="Test town",
            requested_lat=6.91,
            requested_lon=80.08,
            requested_point=geog_point(6.91, 80.08),
            river_lat=6.975006,
            river_lon=80.07501,
            river_point=geog_point(6.975006, 80.07501),
        )
        session.add(loc)
        await session.commit()
        return loc.id
