"""Bring the database schema up to date at startup, with Alembic. Never drops data.

- A new, empty database gets every migration.
- A database made before migrations existed (by create_all) is checked: missing tables
  and the river_confirmed column are added, nothing is removed, and it is then marked
  as being at the first migration ("stamped"), so later migrations apply normally.
- A database already under Alembic gets any migrations it has not had yet.

The API and the bot worker both call this; a PostgreSQL advisory lock makes the second
one wait, so migrations never run twice at once.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from geoalchemy2 import alembic_helpers
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db_models import Base

logger = logging.getLogger(__name__)

MIGRATION_LOCK_ID = 727_002
BASELINE = "0001"
MIGRATIONS = Path(__file__).with_name("migrations")


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    """What migrations manage: only the tables our models define.

    The PostGIS image also installs extension tables (spatial_ref_sys, and the tiger
    geocoder and topology tables in some databases). They are never ours to change, so a
    table found in the database but not in the models, and its indexes, are ignored;
    autogenerate will never propose dropping them.
    """
    ours = Base.metadata.tables
    if type_ == "table" and name not in ours:
        return False
    if type_ in ("index", "unique_constraint", "foreign_key_constraint", "column"):
        table = getattr(getattr(obj, "table", None), "name", None)
        if table is not None and table not in ours:
            return False
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)


def alembic_config(connection: Connection | None = None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def head_revision() -> str:
    """The newest migration in app/migrations/versions."""
    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def _migrate(connection: Connection) -> str:
    tables = set(inspect(connection).get_table_names())
    cfg = alembic_config(connection)
    if "alembic_version" not in tables and "locations" in tables:
        # Made by create_all before migrations: add what is missing, keep everything.
        Base.metadata.create_all(connection)
        connection.execute(
            text("ALTER TABLE locations ADD COLUMN IF NOT EXISTS river_confirmed boolean NOT NULL DEFAULT false")
        )
        command.stamp(cfg, BASELINE)
        logger.warning("Existing database marked as migration %s; no data changed", BASELINE)
    command.upgrade(cfg, "head")
    return connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


async def migrate(engine: AsyncEngine) -> str:
    """Run migrations up to the latest; returns the database's migration version."""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": MIGRATION_LOCK_ID})
        try:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
            await conn.commit()
            version = await conn.run_sync(_migrate)
            await conn.commit()
        finally:
            await conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": MIGRATION_LOCK_ID})
            await conn.commit()
    return version
