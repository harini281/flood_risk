from datetime import UTC, datetime

from geoalchemy2 import Geography
from geoalchemy2.elements import WKTElement
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(UTC)


def geog_point(lat: float, lon: float) -> WKTElement:
    """PostGIS geography point. Note WKT order is longitude first."""
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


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


class Location(Base):
    """A place someone watches, and the river grid cell chosen to represent it."""

    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    requested_lat: Mapped[float] = mapped_column(Float, nullable=False)
    requested_lon: Mapped[float] = mapped_column(Float, nullable=False)
    requested_point = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    river_lat: Mapped[float] = mapped_column(Float, nullable=False)
    river_lon: Mapped[float] = mapped_column(Float, nullable=False)
    river_point = mapped_column(Geography(geometry_type="POINT", srid=4326), nullable=False)
    # False when the nearest cell was used automatically although a much larger river is close by.
    river_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Subscriber(Base):
    """Someone who wants alerts for a location on one channel."""

    __tablename__ = "subscribers"
    __table_args__ = (
        UniqueConstraint("location_id", "channel", "contact", name="uq_subscribers_location_channel_contact"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # "telegram" or "email"
    contact: Mapped[str] = mapped_column(String(320), nullable=False)  # chat id or email address
    language: Mapped[str] = mapped_column(String(2), nullable=False, default="en")  # en, ta, si
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    unsubscribe_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
