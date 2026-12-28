"""Alembic migrations: an empty database, a pre-migration database, and reruns.

Each test gets its own fresh database (MIGRATION_DB_NAME), never the real one.
"""

import os

import asyncpg
import pytest
import pytest_asyncio
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.db_models import Base
from app.schema import BASELINE, head_revision, include_object, migrate

DB_NAME = os.environ.get("MIGRATION_DB_NAME", "flood_migrate_test")


async def _admin(sql: str) -> None:
    url = make_url(settings.database_url)
    conn = await asyncpg.connect(host=url.host, port=url.port or 5432, user=url.username, password=url.password, database="postgres")
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


@pytest_asyncio.fixture
async def engine():
    await _admin(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)')
    await _admin(f'CREATE DATABASE "{DB_NAME}"')
    eng = create_async_engine(make_url(settings.database_url).set(database=DB_NAME), poolclass=NullPool)
    yield eng
    await eng.dispose()
    await _admin(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)')


def _differences(connection) -> list:
    ctx = MigrationContext.configure(
        connection, opts={"include_object": include_object, "compare_type": True, "compare_server_default": True}
    )
    return compare_metadata(ctx, Base.metadata)


def _indexes(connection) -> set[tuple[str, str]]:
    insp = inspect(connection)
    out = set()
    for table in insp.get_table_names():
        if table in ("spatial_ref_sys", "alembic_version"):
            continue
        out |= {(table, ix["name"]) for ix in insp.get_indexes(table)}
    return out


@pytest.mark.asyncio
async def test_migrations_build_the_schema_on_an_empty_database(engine):
    assert await migrate(engine) == head_revision()
    async with engine.connect() as conn:
        assert await conn.run_sync(_differences) == []
        migrated = await conn.run_sync(_indexes)
        tables = set(await conn.run_sync(lambda c: inspect(c).get_table_names()))
    assert set(Base.metadata.tables) <= tables

    # The same indexes as the models create (including the two spatial ones).
    other = create_async_engine(make_url(settings.database_url).set(database="postgres"), poolclass=NullPool)
    await _admin(f'DROP DATABASE IF EXISTS "{DB_NAME}_ref" WITH (FORCE)')
    await _admin(f'CREATE DATABASE "{DB_NAME}_ref"')
    ref = create_async_engine(make_url(settings.database_url).set(database=f"{DB_NAME}_ref"), poolclass=NullPool)
    try:
        async with ref.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
            await conn.run_sync(Base.metadata.create_all)
        async with ref.connect() as conn:
            expected = await conn.run_sync(_indexes)
    finally:
        await ref.dispose()
        await other.dispose()
        await _admin(f'DROP DATABASE IF EXISTS "{DB_NAME}_ref" WITH (FORCE)')
    assert migrated == expected
    assert ("locations", "idx_locations_river_point") in migrated


@pytest.mark.asyncio
async def test_running_migrations_again_changes_nothing(engine):
    await migrate(engine)
    async with engine.begin() as conn:
        await conn.execute(text(
            "INSERT INTO api_cache (key, value, fetched_at) VALUES ('k', '1', now())"
        ))
    assert await migrate(engine) == head_revision()
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM api_cache"))).scalar_one() == 1


@pytest.mark.asyncio
async def test_a_database_from_before_migrations_keeps_its_data(engine):
    # An older database made by create_all: no users table yet, no river_confirmed column.
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        await conn.run_sync(Base.metadata.create_all)
        for table in (
            "property_reports", "saved_properties", "place_alerts_sent", "user_places", "trip_alerts_sent", "trip_stops", "trips",
            "user_tokens", "user_sessions", "users",
        ):
            await conn.execute(text(f"DROP TABLE {table}"))
        await conn.execute(text("ALTER TABLE locations DROP COLUMN river_confirmed"))
        await conn.execute(text(
            "INSERT INTO locations (name, requested_lat, requested_lon, requested_point, river_lat, river_lon, "
            "river_point, created_at) VALUES ('Hanwella', 6.91, 80.08, 'SRID=4326;POINT(80.08 6.91)', 6.925, "
            "80.025, 'SRID=4326;POINT(80.025 6.925)', now())"
        ))

    assert await migrate(engine) == head_revision()
    async with engine.connect() as conn:
        names = (await conn.execute(text("SELECT name, river_confirmed FROM locations"))).all()
        assert names == [("Hanwella", False)]
        assert await conn.run_sync(_differences) == []


@pytest.mark.asyncio
async def test_tables_that_are_not_ours_are_left_alone(engine):
    # The PostGIS image can add extension tables (e.g. the tiger geocoder's) to a database.
    await migrate(engine)
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TABLE pagc_gaz (id integer PRIMARY KEY, word text)"))
        await conn.execute(text("CREATE INDEX pagc_gaz_word_idx ON pagc_gaz (word)"))
    async with engine.connect() as conn:
        assert await conn.run_sync(_differences) == []  # autogenerate would not drop it
    await migrate(engine)
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT to_regclass('pagc_gaz') IS NOT NULL"))).scalar_one()


def test_baseline_is_the_first_of_a_single_chain_of_migrations():
    assert BASELINE == "0001"
    assert head_revision() != BASELINE  # 0002 and later follow it


@pytest.mark.asyncio
async def test_snapshots_from_before_series_keep_their_rows(engine):
    """Upgrading 0001 -> head adds risk_snapshots.series and keeps existing snapshots."""
    from alembic import command

    from app.schema import alembic_config

    def to_baseline(connection) -> None:
        command.upgrade(alembic_config(connection), BASELINE)

    async with engine.begin() as conn:
        await conn.run_sync(to_baseline)
        await conn.execute(text(
            "INSERT INTO locations (name, requested_lat, requested_lon, requested_point, river_lat, river_lon, "
            "river_point, river_confirmed, created_at) VALUES ('Hanwella', 6.91, 80.08, "
            "'SRID=4326;POINT(80.08 6.91)', 6.925, 80.025, 'SRID=4326;POINT(80.025 6.925)', true, now())"
        ))
        await conn.execute(text(
            "INSERT INTO risk_snapshots (location_id, computed_at, highest_level, highest_level_date, level_2y, "
            "level_5y, level_20y, days) SELECT id, now(), 'Low', current_date, 1, 2, 3, '[]' FROM locations"
        ))
        cols = await conn.run_sync(lambda c: [col["name"] for col in inspect(c).get_columns("risk_snapshots")])
        assert "series" not in cols

    assert await migrate(engine) == head_revision()
    async with engine.connect() as conn:
        rows = (await conn.execute(text("SELECT highest_level, series FROM risk_snapshots"))).all()
        assert rows == [("Low", None)]
        assert await conn.run_sync(_differences) == []


@pytest.mark.asyncio
async def test_0006_renames_saved_levels_and_can_be_undone(engine):
    """Watch and Warning become Elevated and High everywhere they are saved."""
    from alembic import command

    from app.schema import alembic_config

    def run(step, revision):
        return lambda connection: step(alembic_config(connection), revision)

    levels = text(
        "SELECT (SELECT highest_level FROM risk_snapshots), (SELECT days->0->>'level' FROM risk_snapshots), "
        "(SELECT days->1->>'level' FROM risk_snapshots), (SELECT level FROM location_risk), "
        "(SELECT level FROM alerts_sent), (SELECT value->'days'->0->>'level' FROM api_cache), "
        "(SELECT name FROM locations)"
    )
    async with engine.begin() as conn:
        await conn.run_sync(run(command.upgrade, "0005"))
        for sql in (
            "INSERT INTO locations (id, name, requested_lat, requested_lon, requested_point, river_lat, river_lon, "
            "river_point, river_confirmed, created_at) VALUES (1, 'Warning Creek', 1, 2, "
            "'SRID=4326;POINT(2 1)', 1, 2, 'SRID=4326;POINT(2 1)', true, now())",
            "INSERT INTO risk_snapshots (location_id, computed_at, highest_level, highest_level_date, level_2y, "
            "level_5y, level_20y, days) VALUES (1, now(), 'Warning', current_date, 1, 2, 3, "
            "'[{\"level\": \"Watch\"}, {\"level\": \"Warning\"}]')",
            "INSERT INTO location_risk (location_id, level, risk_date, scored_at) VALUES (1, 'Warning', current_date, now())",
            "INSERT INTO subscribers (id, location_id, channel, contact, language, active, unsubscribe_token, created_at) "
            "VALUES (1, 1, 'telegram', '1', 'en', true, 'tok', now())",
            "INSERT INTO alerts_sent (subscriber_id, location_id, level, kind, status, sent_at) "
            "VALUES (1, 1, 'Watch', 'alert', 'sent', now())",
            "INSERT INTO api_cache (key, value, fetched_at) VALUES ('risk:1', '{\"days\": [{\"level\": \"Watch\"}]}', now())",
        ):
            await conn.exec_driver_sql(sql)
        await conn.run_sync(run(command.upgrade, "0006"))
        row = tuple((await conn.execute(levels)).one())
        assert row == ("High", "Elevated", "High", "High", "Elevated", "Elevated", "Warning Creek")
        await conn.run_sync(run(command.downgrade, "0005"))
        row = tuple((await conn.execute(levels)).one())
        assert row == ("Warning", "Watch", "Warning", "Warning", "Watch", "Watch", "Warning Creek")
