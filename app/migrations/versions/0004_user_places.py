"""user_places and place_alerts_sent: places users save, and the alerts sent for them

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-23 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _exists(table: str) -> bool:
    # A database from before migrations gets missing tables from create_all first.
    return sa.inspect(op.get_bind()).has_table(table)


def upgrade() -> None:
    if not _exists("user_places"):
        op.create_table(
            "user_places",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("label", sa.String(60), nullable=False),
            sa.Column("lat", sa.Float(), nullable=False),
            sa.Column("lon", sa.Float(), nullable=False),
            sa.Column("river_lat", sa.Float(), nullable=True),
            sa.Column("river_lon", sa.Float(), nullable=True),
            sa.Column("alerts_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_user_places_user_id", "user_places", ["user_id"])
    if not _exists("place_alerts_sent"):
        op.create_table(
            "place_alerts_sent",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("place_id", sa.Integer(), sa.ForeignKey("user_places.id", ondelete="CASCADE"), nullable=False),
            sa.Column("level", sa.String(20), nullable=False),
            sa.Column("risk_date", sa.Date(), nullable=False),
            sa.Column("kind", sa.String(20), nullable=False),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("error", sa.String(), nullable=True),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_place_alerts_sent_place_id", "place_alerts_sent", ["place_id"])


def downgrade() -> None:
    op.drop_table("place_alerts_sent")
    op.drop_table("user_places")
