"""risk snapshots keep rain and river series for the hydrograph

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-23 09:30:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nullable, so existing snapshots stay valid and simply have no series. IF NOT EXISTS:
    # a database from before migrations gets missing tables from create_all first
    # (app.schema), which may already include this column.
    op.execute("ALTER TABLE risk_snapshots ADD COLUMN IF NOT EXISTS series JSONB")


def downgrade() -> None:
    op.drop_column("risk_snapshots", "series")
