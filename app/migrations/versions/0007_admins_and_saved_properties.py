"""users.is_admin, saved_properties and property_reports

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-28 07:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A database from before migrations gets missing tables from create_all first.
    insp = sa.inspect(op.get_bind())
    if "is_admin" not in {c["name"] for c in insp.get_columns("users")}:
        op.add_column("users", sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    if not insp.has_table("saved_properties"):
        op.create_table(
            "saved_properties",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("address", sa.String(200), nullable=False),
            sa.Column("lat", sa.Float(), nullable=False),
            sa.Column("lon", sa.Float(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", "lat", "lon", name="uq_saved_properties_user_point"),
        )
        op.create_index("ix_saved_properties_user_id", "saved_properties", ["user_id"])
    if not insp.has_table("property_reports"):
        op.create_table(
            "property_reports",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "property_id", sa.Integer(), sa.ForeignKey("saved_properties.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column("score", sa.Integer(), nullable=True),
            sa.Column("band", sa.String(40), nullable=True),
            sa.Column("zone", sa.String(40), nullable=True),
            sa.Column("result", JSONB(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_property_reports_property_id", "property_reports", ["property_id"])


def downgrade() -> None:
    op.drop_table("property_reports")
    op.drop_table("saved_properties")
    op.drop_column("users", "is_admin")
