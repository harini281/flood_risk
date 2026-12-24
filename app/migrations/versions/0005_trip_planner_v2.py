"""Trip planner v2: a travel window, how people travel, who is going, a warning level,
regular trips, read-only share links, and trip-wide alerts (stop_id may be empty)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24 06:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def _new_trip_columns() -> list[sa.Column]:
    return [
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("travel_mode", sa.String(20), nullable=True),
        sa.Column("travelers", JSONB(), nullable=True),
        sa.Column("alert_level", sa.String(20), nullable=True),
        sa.Column("regular", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("share_token_hash", sa.String(64), nullable=True),
        sa.Column("share_expires_at", sa.DateTime(timezone=True), nullable=True),
    ]


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # A database made by create_all may already have these columns.
    have = _columns("trips")
    for column in _new_trip_columns():
        if column.name not in have:
            op.add_column("trips", column)
    indexes = {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("trips")}
    if "ix_trips_share_token_hash" not in indexes:
        op.create_index("ix_trips_share_token_hash", "trips", ["share_token_hash"], unique=True)
    op.alter_column("trip_alerts_sent", "stop_id", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM trip_alerts_sent WHERE stop_id IS NULL")
    op.alter_column("trip_alerts_sent", "stop_id", existing_type=sa.Integer(), nullable=False)
    op.drop_index("ix_trips_share_token_hash", table_name="trips")
    for column in reversed(_new_trip_columns()):
        op.drop_column("trips", column.name)
