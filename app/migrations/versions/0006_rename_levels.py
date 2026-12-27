"""Rename the risk levels: Watch becomes Elevated, Warning becomes High

Watch and Warning are official National Weather Service terms. The rules do not change.
Saved levels are renamed too: the send rules compare a new level with the last one sent,
so old names left behind could cause repeat alerts.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-27 07:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RENAMES = (("Watch", "Elevated"), ("Warning", "High"))
COLUMNS = (
    ("alerts_sent", "level"),
    ("location_risk", "level"),
    ("risk_snapshots", "highest_level"),
    ("trips", "alert_level"),
    ("trip_alerts_sent", "level"),
    ("place_alerts_sent", "level"),
)
# JSON holding {"level": "..."} for each forecast day.
JSON_COLUMNS = (("risk_snapshots", "days"), ("api_cache", "value"))


def _rename(old: str, new: str) -> None:
    for table, column in COLUMNS:
        op.execute(f"UPDATE {table} SET {column} = '{new}' WHERE {column} = '{old}'")
    for table, column in JSON_COLUMNS:
        before, after = f'"level": "{old}"', f'"level": "{new}"'
        op.execute(
            f"UPDATE {table} SET {column} = replace({column}::text, '{before}', '{after}')::jsonb "
            f"WHERE strpos({column}::text, '{before}') > 0"
        )


def upgrade() -> None:
    for old, new in RENAMES:
        _rename(old, new)


def downgrade() -> None:
    for old, new in RENAMES:
        _rename(new, old)
