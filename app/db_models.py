from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class FloodThreshold(Base):
    """Gumbel return levels for one flood-model grid cell."""

    __tablename__ = "flood_thresholds"
    __table_args__ = (UniqueConstraint("river_lat", "river_lon", name="uq_flood_thresholds_point"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    river_lat: Mapped[float] = mapped_column(Float, nullable=False)
    river_lon: Mapped[float] = mapped_column(Float, nullable=False)
    level_2y: Mapped[float] = mapped_column(Float, nullable=False)
    level_5y: Mapped[float] = mapped_column(Float, nullable=False)
    level_20y: Mapped[float] = mapped_column(Float, nullable=False)
    gumbel_loc: Mapped[float] = mapped_column(Float, nullable=False)
    gumbel_scale: Mapped[float] = mapped_column(Float, nullable=False)
    years_used: Mapped[int] = mapped_column(Integer, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
