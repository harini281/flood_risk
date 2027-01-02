"""lowest_since on the three sent-message tables

Revision ID: 0008
Revises: 0007
Create Date: 2027-01-02 08:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("alerts_sent", "trip_alerts_sent", "place_alerts_sent")


def upgrade() -> None:
    # A database from before migrations gets missing tables from create_all first.
    insp = sa.inspect(op.get_bind())
    for table in TABLES:
        if "lowest_since" not in {c["name"] for c in insp.get_columns(table)}:
            op.add_column(table, sa.Column("lowest_since", sa.String(20), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "lowest_since")
