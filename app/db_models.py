from datetime import UTC, date, datetime

from geoalchemy2 import Geography
from geoalchemy2.elements import WKTElement
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB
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


class AlertSent(Base):
    """One message we tried to send to a subscriber."""

    __tablename__ = "alerts_sent"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(
        ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    level: Mapped[str | None] = mapped_column(String(20))  # empty for test messages
    risk_date: Mapped[date | None] = mapped_column(Date)  # empty for test messages
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # "alert", "all_clear" or "test"
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # "sent" or "failed"
    error: Mapped[str | None] = mapped_column(String)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class JobRun(Base):
    """One run of a background job, scheduled or started by an admin."""

    __tablename__ = "job_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_name: Mapped[str] = mapped_column(String(50), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # "running", "success", "failed" or "skipped_locked"
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    summary: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(String)


class LocationRisk(Base):
    """The latest risk score of a location, saved by each alert check."""

    __tablename__ = "location_risk"

    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True
    )
    level: Mapped[str] = mapped_column(String(20), nullable=False)  # Low, Watch, Warning, Severe
    risk_date: Mapped[date] = mapped_column(Date, nullable=False)
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TelegramChat(Base):
    """A chat that has written to the bot, filled in by the bot worker.

    The admin endpoint reads this instead of calling getUpdates, because only one
    process may read the bot's updates.
    """

    __tablename__ = "telegram_chats"

    chat_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_text: Mapped[str | None] = mapped_column(String(200))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class BotState(Base):
    """Small values the bot worker keeps across restarts, such as the next update offset."""

    __tablename__ = "bot_state"

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[int] = mapped_column(BigInteger, nullable=False)


class RiskSnapshot(Base):
    """One alert check's 7 day forecast for a confirmed location, for the public dashboard.

    Saved on every check, so page views never call the forecast API. The flood levels
    are copied in, so a snapshot shows exactly what the forecast was compared against.
    `days` holds, per day: date, p2, p5, p20, level, closest_approach_pct and the
    ensemble's discharge mean, max, p25 and p75 (m³/s).
    """

    __tablename__ = "risk_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(
        ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    highest_level: Mapped[str] = mapped_column(String(20), nullable=False)
    highest_level_date: Mapped[date] = mapped_column(Date, nullable=False)
    level_2y: Mapped[float] = mapped_column(Float, nullable=False)
    level_5y: Mapped[float] = mapped_column(Float, nullable=False)
    level_20y: Mapped[float] = mapped_column(Float, nullable=False)
    days: Mapped[list] = mapped_column(JSONB, nullable=False)
