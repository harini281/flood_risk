"""locations: kind (pilot or showcase), river name and continent

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-23 12:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # IF NOT EXISTS for the same reason as 0002: a database from before migrations gets
    # missing tables from create_all first, which may already include these columns.
    op.execute("ALTER TABLE locations ADD COLUMN IF NOT EXISTS kind VARCHAR(20) NOT NULL DEFAULT 'pilot'")
    op.execute("ALTER TABLE locations ADD COLUMN IF NOT EXISTS river_name VARCHAR(100)")
    op.execute("ALTER TABLE locations ADD COLUMN IF NOT EXISTS continent VARCHAR(30)")
    # The two pilot places, so the continent filter has them from the start.
    op.execute("UPDATE locations SET continent = 'Asia', river_name = 'Kelani Ganga' WHERE name = 'Hanwella' AND continent IS NULL")
    op.execute("UPDATE locations SET continent = 'Europe', river_name = 'Rhine' WHERE name = 'Cologne' AND continent IS NULL")


def downgrade() -> None:
    op.drop_column("locations", "continent")
    op.drop_column("locations", "river_name")
    op.drop_column("locations", "kind")
